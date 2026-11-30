"""Framework-agnostic repository evidence collection for AI semantic analysis."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from context.repo_walk import iter_candidate_files

SCHEMA_VERSION = 1
MAX_FILES = 4000
IMPORTANT_NAMES = {
    "package.json",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "Pipfile",
    "go.mod",
    "Cargo.toml",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Makefile",
    "CMakeLists.txt",
    "Dockerfile",
    "docker-compose.yml",
    "compose.yml",
    "main.py",
    "app.py",
    "Program.cs",
    "App.xaml",
    "pubspec.yaml",
    "plugin.json",
}
SOURCE_SUFFIXES = {
    ".py",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".cs",
    ".cpp",
    ".cc",
    ".c",
    ".h",
    ".hpp",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".dart",
    ".swift",
}


def _relative(path: Path, repo_root: Path) -> str:
    return path.relative_to(repo_root).as_posix()


def _fingerprint(files: list[Path], repo_root: Path, receipts: dict[Path, str] | None = None) -> str:
    digest = hashlib.sha256()
    for path in files:
        stat = path.stat()
        header = b"\0".join((os.fsencode(_relative(path, repo_root)), str(stat.st_size).encode("ascii"),
                              str(stat.st_mtime_ns).encode("ascii"), b""))
        if path.is_symlink():
            header += os.fsencode(os.readlink(path)) + b"\0"
        digest.update(header)
        file_hash = hashlib.sha256(header) if receipts is not None else None
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
                if file_hash is not None:
                    file_hash.update(chunk)
        digest.update(b"\0")
        if file_hash is not None and receipts is not None:
            receipts[path] = file_hash.hexdigest()
    return digest.hexdigest()


def analysis_contract() -> dict[str, object]:
    return {
        "schema_version": SCHEMA_VERSION,
        "claim_shape": {
            "value": "non-empty string or Unknown",
            "confidence": "high | medium | low",
            "evidence": ["repository/relative/path:optional-line"],
        },
        "claims": [
            "project_type",
            "project_summary",
            "language_framework",
            "architecture_pattern",
            "core_entry",
            "core_flow",
            "dependency_graph",
            "version_marker",
            "install_command",
            "build_command",
            "run_command",
            "test_command",
            "quick_command",
            "bugfix_command",
            "full_command",
            "recommended_terminal",
            "style_rules",
            "architecture_rules",
            "forbidden_operations",
            "high_risk_files",
            "feature_paths",
            "code_safety_rules",
            "multi_version_notes",
            "logging_rules",
            "exploration_suggestions",
        ],
        "lists": [
            "core_modules",
            "module_interfaces",
            "key_module_markers",
            "high_risk_directories",
            "auto_detected_candidates",
            "manual_review_items",
        ],
        "rules": [
            "Every non-Unknown value requires at least one repository-local evidence reference.",
            "Evidence line references must exist and stay within the referenced file.",
            "Evidence paths must be covered by fingerprint_files; directory references require an included descendant.",
            "Low-confidence claims are not rendered as facts and become manual-review items.",
            "Command claims without evidence are rejected.",
            "Installation-only commands are invalid build commands; use N/A when the project has no build step.",
            "Normative claims using all/must/forbidden/only language require exact line evidence and counterexample search.",
            "evidence_fingerprint must match the current repository snapshot.",
            "For a paged inventory, provide all page_fingerprints in page order.",
        ],
    }


@dataclass
class EvidenceInventory:
    root: Path
    files: list[Path]
    rejected: list[str]
    submodules: dict[str, dict[str, str | None]]

    @classmethod
    def read(cls, repo_root: Path) -> EvidenceInventory:
        root = repo_root.resolve()
        files: list[Path] = []
        rejected: list[str] = []
        submodules: dict[str, dict[str, str | None]] = {}
        for path in iter_candidate_files(root, submodules):
            if not path.is_file():
                continue
            if not path.resolve().is_relative_to(root):
                rejected.append(_relative(path, root))
                continue
            files.append(path)
        return cls(root, sorted(set(files), key=lambda path: _relative(path, root)), sorted(rejected), submodules)

    @property
    def page_count(self) -> int:
        return max(1, (len(self.files) + MAX_FILES - 1) // MAX_FILES)

    def page(self, number: int) -> list[Path]:
        if not 1 <= number <= self.page_count:
            raise ValueError(f"page must be between 1 and {self.page_count}")
        return self.files[(number - 1) * MAX_FILES:number * MAX_FILES]

    def page_fingerprint(self, number: int, receipts: dict[Path, str] | None = None) -> str:
        value = _fingerprint(self.page(number), self.root, receipts)
        if number == 1 and self.submodules:
            metadata = json.dumps(self.submodules, sort_keys=True, ensure_ascii=True).encode("ascii")
            return hashlib.sha256(b"submodules\0" + value.encode("ascii") + b"\0" + metadata).hexdigest()
        return value

    def snapshot(self, receipts: dict[Path, str] | None = None) -> tuple[str, list[str]]:
        pages = [self.page_fingerprint(i, receipts) for i in range(1, self.page_count + 1)]
        if len(pages) == 1:
            return pages[0], pages
        return hashlib.sha256("".join(pages).encode("ascii")).hexdigest(), pages


def collect_repository_evidence(repo_root: Path, *, page: int | None = None) -> dict[str, object]:
    inventory = EvidenceInventory.read(repo_root)
    root = inventory.root
    files = inventory.page(1 if page is None else page)
    truncated = inventory.page_count > 1
    suffix_counts = Counter(path.suffix.lower() or "<none>" for path in files)
    top_level = Counter(path.relative_to(root).parts[0] for path in inventory.files)
    important = [
        _relative(path, root)
        for path in files
        if path.name in IMPORTANT_NAMES
        or path.name.startswith("requirements")
        or path.suffix.lower() in {".sln", ".csproj", ".vcxproj", ".gradle"}
        or path.relative_to(root).parts[0] in {".github", ".gitlab", ".circleci", ".devcontainer", ".codex-plugin"}
    ]
    source_candidates = [
        _relative(path, root)
        for path in files
        if path.suffix.lower() in SOURCE_SUFFIXES
        and (
            path.name.lower().startswith(("main", "app", "index", "program", "server"))
            or len(path.relative_to(root).parts) <= 2
        )
    ][:200]
    result = {
        "schema_version": SCHEMA_VERSION,
        "repository": root.name,
        "fingerprint_files": [_relative(path, root) for path in files],
        "truncated": truncated,
        "file_count": len(inventory.files),
        "page_count": inventory.page_count,
        "top_level_entries": sorted(top_level)[:300],
        "suffix_counts": dict(sorted(suffix_counts.items())),
        "important_files": important[:300],
        "source_candidates": source_candidates,
        "rejected_external_symlinks": inventory.rejected,
        "submodules": inventory.submodules,
        "analysis_contract": analysis_contract(),
    }
    if truncated:
        result["largest_directories"] = dict(Counter(
            path.relative_to(root).parts[0] if path.parent != root else "./"
            for path in inventory.files
        ).most_common(10))
    if page is not None:
        result.update(page=page, page_fingerprint=inventory.page_fingerprint(page))
        return result
    fingerprint, _ = inventory.snapshot()
    result["evidence_fingerprint"] = fingerprint
    result["analysis_template"] = {
        "schema_version": SCHEMA_VERSION, "evidence_fingerprint": fingerprint,
        "claims": {}, "lists": {}, **({"page_fingerprints": []} if truncated else {}),
    }
    return result


def evidence_json(repo_root: Path) -> str:
    return json.dumps(collect_repository_evidence(repo_root), ensure_ascii=False, indent=2, sort_keys=True)
