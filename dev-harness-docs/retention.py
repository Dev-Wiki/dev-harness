"""Preview retention decisions for a project's planning and audit documents (read-only)."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote


def git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, stdout=subprocess.PIPE).stdout


def names(repo: Path, *args: str) -> set[str]:
    return {os.fsdecode(name) for name in git(repo, *args, "-z").split(b"\0") if name}


def local_path(repo: Path, name: str) -> Path:
    path = Path(name)
    if not path.parts or path.is_absolute() or any(part.casefold() in {".git", ".."} for part in path.parts):
        raise ValueError(f"需要仓库内的公开相对路径：{name}")
    full = repo / path
    if full.resolve() != full or not full.is_relative_to(repo):
        raise ValueError(f"路径经符号链接或越出仓库：{name}")
    return full


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            value.update(chunk)
    return value.hexdigest()


def recoverable_paths(repo: Path, head: str, candidates: set[str]) -> set[str]:
    """Identify regular files whose raw working bytes can be recovered from this commit."""
    saved = set()
    algorithm = {40: "sha1", 64: "sha256"}.get(len(head))
    if not candidates or not algorithm:
        return saved
    for entry in git(repo, "ls-tree", "-r", "-z", head).split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        name = os.fsdecode(raw_name)
        mode, _, object_id = metadata.split()
        if name not in candidates or mode not in {b"100644", b"100755"}:
            continue
        path = repo / name
        if not path.is_file() or path.resolve() != path:
            continue
        with path.open("rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            value = hashlib.new(algorithm, f"blob {size}\0".encode("ascii"))
            for chunk in iter(lambda: stream.read(65536), b""):
                value.update(chunk)
        if value.hexdigest() == object_id.decode("ascii"):
            saved.add(name)
    return saved


# The scan reports literal Markdown destinations, including images and reference definitions.
# Dynamic references, external systems and private run state require the owner's review.
LINK_START = re.compile(r"\]\(\s*|^ {0,3}\[[^\]\n]+\]:[ \t]*", re.M)


def destinations(source: str):
    for start in LINK_START.finditer(source):
        pos = start.end()
        if source[pos:pos + 1] == "<":
            stop = source.find(">", pos + 1)
            if stop >= 0 and "\n" not in source[pos:stop]:
                yield source[pos + 1:stop]
            continue
        depth = 0
        end = pos
        while end < len(source):
            char = source[end]
            if char == "\\" and end + 1 < len(source):
                end += 2
                continue
            if char.isspace() or (char == ")" and depth == 0):
                break
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
            end += 1
        if end > pos and depth == 0:
            yield re.sub(r"\\([()\\ ])", r"\1", source[pos:end])


def inbound_links(repo: Path, inventory: set[str], targets: set[str]):
    incoming = defaultdict(set)
    for name in sorted(inventory):
        if Path(name).suffix.lower() not in {".md", ".mdx", ".markdown"}:
            continue
        path = repo / name
        if not path.is_file() or path.resolve() != path:
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for url in destinations(text):
            value = unquote(re.split(r"[?#]", url, maxsplit=1)[0])
            if not value or value.startswith("//") or re.match(r"^[A-Za-z][\w+.-]*:", value):
                continue
            target = posixpath.normpath(value.lstrip("/") if value.startswith("/") else
                                        posixpath.join(posixpath.dirname(name), value))
            if target in targets and target != name:
                incoming[target].add(name)
    return incoming


def protected_owner(path: Path, docs: Path) -> tuple[str, str] | None:
    parts = tuple(p.casefold() for p in path.parts)
    if path.is_relative_to(docs):
        area = tuple(p.casefold() for p in path.relative_to(docs).parts)
    elif parts[:1] in {("doc",), ("docs",)}:
        area = parts[1:]
    else:
        area = ()
    if area[:1] == ("plan",):
        if area[1:2] == ("archive",):
            return "Planning", "关闭快照与归档索引"
        return "Planning", "任务、当前入口或计划资料"
    if area[:1] == ("audit",):
        return "Audit", "审计入口、问题记录或验收证据"
    if any(part in {"deployment", "release", "releases", "evidence", "verification", "archive"} for part in parts):
        return "Docs", "历史、发布或验证记录"
    if any(part in {"plan", "audit"} for part in parts):
        return "项目", "名称涉及计划或审计，需核实实际归属"
    return None


def preview(repo: Path, docs_root: str, extra: list[str], copies: list[list[str]], superseded):
    repo = repo.resolve()
    if Path(os.fsdecode(git(repo, "rev-parse", "--show-toplevel")).strip()).resolve() != repo:
        raise ValueError("请指定 Git 工作树根目录")
    root = local_path(repo, docs_root)
    if not root.is_dir():
        raise ValueError(f"文档根不存在：{docs_root}")
    docs = root.relative_to(repo)
    head = git(repo, "rev-parse", "--verify", "HEAD").decode().strip()
    tracked = names(repo, "ls-files", "--cached")
    visible = tracked | names(repo, "ls-files", "--others", "--exclude-standard")
    changed = names(repo, "diff", "--no-renames", "--name-only", "HEAD")
    targets = {p for p in visible if any(Path(p).is_relative_to(docs / area) for area in ("plan", "audit"))}
    def checked_file(name):
        path = local_path(repo, name)
        if not path.is_file():
            raise ValueError(f"不是现有普通文件：{name}")
        return path.relative_to(repo).as_posix()
    targets.update(checked_file(name) for name in extra)
    replacements = {}
    for old, new in superseded:
        old, new = checked_file(old), checked_file(new)
        if old == new or old in replacements:
            raise ValueError(f"被替代文件和当前权威文件需要明确区分：{old}")
        replacements[old] = new
        targets.add(old)
    copies_by_path = {}
    for scratch, original in copies:
        scratch, original = checked_file(scratch), checked_file(original)
        if scratch == original or scratch in copies_by_path or scratch in replacements:
            raise ValueError(f"临时件需有唯一且独立的保留原件：{scratch}")
        targets.add(scratch)
        copies_by_path[scratch] = original
    incoming = inbound_links(repo, visible, targets)
    saved = recoverable_paths(repo, head, (targets | set(copies_by_path.values())) & (tracked - changed))
    rows = []
    for name in sorted(targets):
        path = repo / name
        refs = sorted(incoming[name])
        protected = protected_owner(Path(name), docs)
        owner, role = protected or ("项目", "需核实归属")
        action, reason = "retain", role
        if not path.is_file() or path.resolve() != path:
            action, reason = "review", "路径已移动、缺失或为链接，需核对工作区"
        elif name in replacements:
            if not protected:
                action, reason = "review-archive", "已指定替代文档，核实维护状态并迁移入链后归档"
            else:
                reason += "；按所属计划或审计的关闭流程核对替代关系"
        elif name in copies_by_path and not protected:
            keeper = copies_by_path[name]
            if (Path(name).is_relative_to(docs) or Path(name).parts[0].casefold() in {"doc", "docs"}
                    or name in tracked or refs or keeper not in saved
                    or os.path.samefile(path, repo / keeper) or digest(path) != digest(repo / keeper)):
                owner, action, reason = "项目", "review", "有引用、属于版本控制，或保留原件缺少已提交的等字节副本"
            else:
                owner, action, reason = "项目", "review-temp-copy", "指定的工作副本与已提交原件逐字节相同，需核实生产者及非 Markdown 引用"
        elif owner == "Planning" and Path(name).is_relative_to(docs / "plan/tasks") and not refs:
            action, reason = "review", "未发现入链，核对是否仍是活动任务、待验收项或配套材料"
        elif role == "需核实归属":
            action, reason = "review", role
        rows.append({"path": name, "owner": owner, "action": action, "reason": reason,
                     "incoming_markdown": refs, "clean_tracked_at": head if name in saved else None,
                     "recovery_copy": copies_by_path.get(name), "superseded_by": replacements.get(name)})
    return {"docs_root": docs.as_posix(), "head": head, "files": rows}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--docs-root", required=True, help="project-owned docs root, relative to repo")
    parser.add_argument("--candidate", action="append", default=[], metavar="PATH")
    parser.add_argument("--temp-copy", nargs=2, action="append", default=[], metavar=("SCRATCH", "KEPT_FILE"))
    parser.add_argument("--superseded-by", nargs=2, action="append", default=[], metavar=("OLD", "CURRENT"))
    parser.add_argument("--json", action="store_true", help="include all files, backreferences and recovery information")
    args = parser.parse_args(argv)
    try:
        report = preview(args.repo, args.docs_root, args.candidate, args.temp_copy, args.superseded_by)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"无法完成清理预览：{exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        rows = report["files"]
        print(f"{report['docs_root']} · {report['head'][:12]} · 共 {len(rows)} 项")
        for action, label in (("retain", "保留"), ("review", "待核对"), ("review-archive", "归档候选"),
                              ("review-temp-copy", "临时副本候选")):
            items = [row for row in rows if row["action"] == action]
            print(f"{label} {len(items)} 项")
            for row in items:
                if action != "retain":
                    print(f"  {row['path']} · {row['reason']}")
        print("使用 --json 查看逐项归属、工作树恢复依据与仓库 Markdown 入链。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
