"""Pruned repository walking that retains workspace sources and project config."""

from __future__ import annotations

import fnmatch
import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

# Directory names we never descend into (build outputs, tooling caches, deps).
SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        ".idea",
        ".vscode",
        ".cursor",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".cache",
        ".venv",
        "venv",
        ".tox",
        ".nox",
        ".next",
        ".nuxt",
        ".turbo",
        ".gradle",
        ".dart_tool",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
        "coverage",
        "bin",
        "obj",
        "PackageCache",
        ".vs",
        "TestResults",
        "ipch",
        "publish",
        "_ReSharper.Caches",
    }
)


def _skip_dir(name: str) -> bool:
    # Hidden project configuration (.github, .gitlab, .codex-plugin, etc.) and
    # packages/ workspaces are evidence, not implicitly dependencies or caches.
    return name in SKIP_DIR_NAMES


def _has_git_worktree(root: Path) -> bool:
    for parent in (root, *root.parents):
        marker = parent / ".git"
        if marker.is_file() or (marker / "HEAD").is_file() or (marker / "config").is_file():
            return True
    return False


@dataclass
class SourceTree:
    root: Path
    files: frozenset[Path]
    directories: frozenset[Path]
    git: bool
    ordered_files: tuple[Path, ...]
    files_by_directory: dict[Path, list[Path]]


_tree: ContextVar[SourceTree | None] = ContextVar("context_source_tree", default=None)


@contextmanager
def use_source_tree(root: Path, files: list[Path]) -> Iterator[None]:
    """Share one file inventory across the independent project profile detectors."""
    unique_files = frozenset(files)
    ordered_files = tuple(sorted(unique_files))
    files_by_directory: dict[Path, list[Path]] = {}
    directories = {root}
    for path in ordered_files:
        parent = path.parent
        files_by_directory.setdefault(parent, []).append(path)
        while parent not in directories:
            directories.add(parent)
            parent = parent.parent
    state = _tree.set(SourceTree(root, unique_files, frozenset(directories), _has_git_worktree(root),
                                 ordered_files, files_by_directory))
    try:
        yield
    finally:
        _tree.reset(state)


def source_exists(path: Path) -> bool:
    tree = _tree.get()
    if tree is None or not path.is_relative_to(tree.root):
        return path.exists()
    return path in tree.files or source_is_dir(path)


def source_is_dir(path: Path) -> bool:
    tree = _tree.get()
    if tree is None or not path.is_relative_to(tree.root):
        return path.is_dir()
    if tree.git:
        return path in tree.directories
    # Non-Git profiles historically recognize even empty project directories.
    return path.is_dir() and path.resolve().is_relative_to(tree.root) and not any(
        _skip_dir(part) for part in path.relative_to(tree.root).parts
    )


def source_glob(root: Path, pattern: str) -> Iterator[Path]:
    tree = _tree.get()
    if tree is not None and root.is_relative_to(tree.root):
        # Most markers only match files directly in the requested directory.
        if Path(pattern).name == pattern:
            return (path for path in tree.files_by_directory.get(root, ()) if path.match(pattern))
        absolute_pattern = str(root / pattern)
        return (path for path in tree.ordered_files if path.match(absolute_pattern))
    return root.glob(pattern)


def _git_output(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                            env={**os.environ, "LC_ALL": "C"}, check=False)
    if result.returncode:
        raise OSError(f"git {args[0]} failed: {os.fsdecode(result.stderr).strip()}")
    return result.stdout


def _indexed_submodules(root: Path) -> dict[str, dict[str, str | None]]:
    submodules = {}
    for entry in _git_output(root, "ls-files", "--stage", "-z", "--", ".").split(b"\0"):
        if not entry.startswith(b"160000 "):
            continue
        metadata, raw = entry.split(b"\t", 1)
        _, oid, stage = metadata.decode("ascii").split()
        name = os.fsdecode(raw)
        if stage != "0":
            raise OSError(f"unmerged submodule entry: {name}")
        directory = root / name
        checkout = None
        if not directory.is_symlink() and directory.resolve().is_relative_to(root) and (directory / ".git").exists():
            if _git_output(directory, "rev-parse", "--show-prefix").rstrip(b"\n") != b"":
                raise OSError(f"cannot identify submodule working tree: {name}")
            checkout = _git_output(directory, "rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
        submodules[name] = {"index_commit": oid, "checkout_commit": checkout}
    return submodules


def iter_candidate_files(repo_root: Path, submodules: dict[str, dict[str, str | None]] | None = None) -> Iterator[Path]:
    """Use Git's working-tree membership (including untracked source) when available."""
    root = repo_root.resolve()
    if not root.is_dir():
        return
    if _has_git_worktree(root):
        if submodules is not None:
            submodules.update(_indexed_submodules(root))
        names = _git_output(root, "ls-files", "--cached", "--others", "--exclude-standard", "--deduplicate", "-z", "--", ".")
        for raw in names.split(b"\0"):
            if raw and (submodules is None or os.fsdecode(raw) not in submodules):
                yield root / os.fsdecode(raw)
        return

    def fail(error: OSError) -> None:
        raise error

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, onerror=fail, followlinks=False):
        dirnames[:] = [d for d in dirnames if not _skip_dir(d)]
        base = Path(dirpath)
        for fname in filenames:
            yield base / fname


def iter_walk_files(repo_root: Path) -> Iterator[Path]:
    """Yield existing regular files, excluding targets outside the working tree."""
    root = repo_root.resolve()
    tree = _tree.get()
    if tree is not None and root.is_relative_to(tree.root):
        if root == tree.root:
            yield from tree.ordered_files
        else:
            yield from (path for path in tree.ordered_files if path.is_relative_to(root))
        return
    for path in iter_candidate_files(root):
        if path.is_file() and path.resolve().is_relative_to(root):
            yield path


def iter_matching_files(repo_root: Path, *patterns: str) -> Iterator[Path]:
    for path in iter_walk_files(repo_root):
        name = path.name
        if any(fnmatch.fnmatch(name, p) for p in patterns):
            yield path


def first_matching_file(repo_root: Path, *patterns: str) -> Path | None:
    """Lexicographically first path (by posix rel path) matching any basename pattern."""
    best: tuple[str, Path] | None = None
    for path in iter_matching_files(repo_root, *patterns):
        rel = path.relative_to(repo_root.resolve()).as_posix()
        if best is None or rel < best[0]:
            best = (rel, path)
    return best[1] if best else None


def find_all_matching_files(repo_root: Path, *patterns: str) -> list[Path]:
    """All files whose name matches any pattern; stable globally sorted by rel path."""
    root = repo_root.resolve()
    matches: list[Path] = []
    seen: set[str] = set()
    for path in iter_walk_files(root):
        name = path.name
        if not any(fnmatch.fnmatch(name, p) for p in patterns):
            continue
        rel = path.relative_to(root).as_posix()
        if rel in seen:
            continue
        seen.add(rel)
        matches.append(path)
    matches.sort(key=lambda p: p.relative_to(root).as_posix())
    return matches


def repo_has_suffix(repo_root: Path, suffix: str) -> bool:
    suf = suffix.lower()
    for path in iter_walk_files(repo_root):
        if path.suffix.lower() == suf:
            return True
    return False


def repo_has_any_suffix(repo_root: Path, suffixes: tuple[str, ...]) -> bool:
    targets = {s.lower() for s in suffixes}
    for path in iter_walk_files(repo_root):
        if path.suffix.lower() in targets:
            return True
    return False


def repo_contains_pattern(repo_root: Path, pattern: str) -> bool:
    for _ in iter_matching_files(repo_root, pattern):
        return True
    return False


def repo_contains_vcxproj(repo_root: Path) -> bool:
    return repo_contains_pattern(repo_root, "*.vcxproj")


def sample_matching_files(repo_root: Path, limit: int, *patterns: str) -> list[Path]:
    return list(islice(iter_matching_files(repo_root, *patterns), limit))
