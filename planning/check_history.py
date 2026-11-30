"""Inspect task IDs and closure provenance in a plan without changing its files."""

import argparse
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# Isolated Python omits the script directory. The checker shares its parser with the
# sibling shipped in the same skill, including when run from another working tree.
if sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_plan import ACTIVE, COLUMNS, cells, headings_and_lines, inline_links, link_targets, local_target, task_id


ID = re.compile(r"[\w][\w.-]*")
NUMBERED = re.compile(r"(.+)\.closure-([0-9]+)", re.I)
EVIDENCE = {"验证证据", "verification evidence", "验收证据", "验证与证据", "验收与验证证据"}
PREVIOUS = re.compile(r"前次|上次|首次|上一次|前驱|前序|此前|previous|prior|predecessor|first closure", re.I)
ARCHIVE_COLUMNS = {"任务编号", "完成日期", "验收摘要", "详情"}


@dataclass(frozen=True)
class Closure:
    number: int
    path: Path
    predecessor: Path | None
    completed: date


class Inventory:
    def __init__(self, root, tasks, requested):
        self.root = root
        self.tasks = tasks
        self.requested = requested
        self.repo = next((p for p in (root, *root.parents) if (p / ".git").exists()), root.parent.parent)
        self.mention = re.compile(r"(?<![a-zA-Z0-9_.-])" + re.escape(requested)
                                  + r"(?![a-zA-Z0-9_.-])", re.I) if requested else None
        self.paths = defaultdict(set)
        self.active = defaultdict(set)
        self.indexed = defaultdict(list)
        self.claimed = defaultdict(set)
        self.invalid = set()
        self.legacy_previous = defaultdict(set)
        self.incoming = defaultdict(set)
        self.evidence = defaultdict(set)
        self.referenced = defaultdict(set)
        self.dependencies = defaultdict(set)
        self.mentions = set()
        self.problems = []
        self.review = []
        self.files = set()

    def scan(self):
        if not (self.root / "Dashboard.md").is_file():
            raise ValueError("需要包含 Dashboard.md 的计划目录")
        # Plan documents only. External documents, Git state and executable files are not loaded.
        for directory, folders, names in os.walk(self.root, onerror=self._raise):
            for folder in folders.copy():
                child = Path(directory, folder)
                if child.is_symlink():
                    self.review.append(f"{child.relative_to(self.root)}: 链接目录未扫描")
                    folders.remove(folder)
            for name in sorted(names):
                path = Path(directory, name)
                if path.suffix.casefold() != ".md":
                    continue
                relative = path.relative_to(self.root)
                if path.is_symlink() or not path.is_file():
                    self.review.append(f"{relative}: 非普通文档未扫描")
                    continue
                self.files.add(relative)
                self.read(relative, path.read_text(encoding="utf-8-sig").splitlines())

    @staticmethod
    def _raise(error):
        raise error

    def target(self, source, href):
        # Keep lexical names so a link and its declared snapshot have the same path identity.
        return Path(os.path.normpath(source.parent / href))

    def read(self, source, lines):
        in_archive = len(source.parts) == 3 and source.parts[0] == "archive"
        index = in_archive and source.name == "README.md"
        packet = in_archive and not index
        match = NUMBERED.fullmatch(source.stem)
        identity = match[1] if match else source.stem
        if packet and ID.fullmatch(identity):
            self.paths[identity].add(source)
        if source.is_relative_to(self.tasks) and source.name != "README.md" and ID.fullmatch(source.stem):
            self.active[source.stem].add(source)

        columns = []
        for number, line, section in headings_and_lines(lines):
            if self.mention and self.mention.search(line):
                self.mentions.add(source)
            targets = set()
            for link in inline_links(line.replace("![", " [")):
                local = local_target(link.destination)
                if local:
                    target = self.target(source, local[0])
                    targets.add(target)
                    self.incoming[target].add(source)
                    if packet and PREVIOUS.search(link.label + " " + line[max(0, link.start - 14):link.start]):
                        self.legacy_previous[source].add(target)
            self.referenced[source].update(targets)
            if packet and EVIDENCE.intersection(section.values()):
                self.evidence[source].update(targets)
            if not line.lstrip().startswith("|"):
                columns = []
                continue
            row = cells(line)
            if index and ARCHIVE_COLUMNS <= set(row):
                columns = row
                continue
            if source == Path("Dashboard.md") and ACTIVE.intersection(section.values()):
                names = [COLUMNS.get(c.strip("*` ").casefold(), c) for c in row]
                if {"id", "status"} <= set(names):
                    columns = names
                    continue
            if not columns or all(re.fullmatch(r":?-{2,}:?", v) for v in row):
                continue
            if len(row) != len(columns) or len(set(columns)) != len(columns):
                self.review.append(f"{source}:{number}: 需核实表格栏位")
                continue
            values = dict(zip(columns, row))
            if index:
                self.record(source, number, values)
            elif source == Path("Dashboard.md"):
                identity = task_id(values["id"])
                if identity:
                    self.active[identity].add(source)
                    deps = values.get("依赖", values.get("dependencies", ""))
                    for dep in re.split(r"[、,，]", deps):
                        dep_id = task_id(dep.strip())
                        if dep_id and ID.fullmatch(dep_id):
                            self.dependencies[dep_id].add(identity)

    def record(self, source, line, values):
        identity = values["任务编号"].strip("*` ")
        if self.requested and self.requested.casefold() != identity.casefold():
            return
        if not ID.fullmatch(identity):
            self.review.append(f"{source}:{line}: 需人工核对任务编号")
            return
        self.claimed[identity].add(source)
        count = values.get("关闭次数", "1")
        try:
            if not re.fullmatch(r"[1-9][0-9]*", count):
                raise ValueError("关闭次数须为正整数")
            n = int(count)
            completed = date.fromisoformat(values["完成日期"])
            if completed.isoformat() != values["完成日期"] or not values["验收摘要"]:
                raise ValueError("需要完成日期和验收摘要")
            expected = f"{identity}.md" if n == 1 else f"{identity}.closure-{n}.md"
            details = list(link_targets(values["详情"]))
            if len(details) != 1 or details[0][1] or self.target(source, details[0][0]) != source.parent / expected:
                raise ValueError("详情链接与编号或关闭次数不一致")
            previous = list(link_targets(values.get("前次", "")))
            if n > 1 and (len(previous) != 1 or previous[0][1]):
                raise ValueError("需链接紧邻的前次关闭")
            if n == 1 and values.get("前次", "无") != "无":
                raise ValueError("首次关闭的前次应为无")
            path = source.parent / expected
            self.paths[identity].add(path)
            self.indexed[identity].append(Closure(n, path, self.target(source, previous[0][0]) if previous else None, completed))
        except ValueError as error:
            self.invalid.add(identity)
            self.problems.append(f"{source}:{line}: {identity} 的归档记录无效（{error}）")

    def latest(self, identity):
        paths = self.paths.get(identity, set())
        if not paths or identity in self.invalid:
            return None
        missing = paths - self.files
        if missing:
            self.problems.extend(f"{p}: 缺少索引声明的关闭快照" for p in sorted(missing))
            return None
        records = sorted(self.indexed.get(identity, []), key=lambda r: r.number)
        if records and {r.path for r in records} == paths:
            previous = None
            for n, record in enumerate(records, 1):
                if (record.number != n or record.predecessor != (previous.path if previous else None)
                        or previous and (previous.path not in self.referenced[record.path] or previous.completed > record.completed)):
                    self.problems.append(f"{record.path}: {identity} 关闭编号、日期或前驱链不一致")
                    return None
                previous = record
            return records[-1].path

        # Human-maintained legacy indexes can use a different table or plain links.
        # A unique explicit chain is evidence of reopening, a duplicate stem alone is not.
        if records:
            self.review.append(f"{identity}: 结构化关闭链之外还有旧文件，先核对其归属和关闭序号")
            return None
        if len(paths) == 1:
            candidate = next(iter(paths))
            if candidate.parent / "README.md" not in self.incoming[candidate]:
                if self.requested or self.active.get(identity):
                    self.review.append(f"{candidate}: 同名文件未在本里程碑索引中列出，需确认其用途")
                return None
            if NUMBERED.fullmatch(candidate.stem):
                self.review.append(f"{candidate}: 单独的后续关闭快照缺少可核实的前次")
                return None
            return candidate
        if any(NUMBERED.fullmatch(p.stem) for p in paths):
            self.review.append(f"{identity}: 编号快照缺少相应的结构化关闭索引，需核对前驱与序号")
            return None
        parents = {p: (self.legacy_previous[p] & paths) - {p} for p in paths}
        ends = paths - {p for previous in parents.values() for p in previous}
        if len(ends) == 1:
            latest = next(iter(ends))
            current = latest
            visited = set()
            while current not in visited:
                visited.add(current)
                if not parents[current]:
                    if visited == paths:
                        return latest
                    break
                if len(parents[current]) != 1:
                    break
                current = next(iter(parents[current]))
        listing = "、".join(map(str, sorted(paths)))
        self.review.append(f"{identity}: 多处旧记录需核实是重开还是编号复用：{listing}")
        return None

    def report(self, identity=None):
        reserved = self.paths.keys() | self.active.keys() | self.claimed.keys()
        aliases = defaultdict(list)
        for name in reserved:
            aliases[name.casefold()].append(name)
        identities = sorted(aliases.get(identity.casefold(), [identity])) if identity else sorted(reserved)
        if identity and identity not in identities:
            self.problems.append(f"编号大小写与现有记录不一致：{identity}，现有编号为 {'、'.join(identities)}")
        for folded, names in aliases.items():
            if len(names) > 1 and (not identity or identity.casefold() == folded):
                self.problems.append(f"大小写冲突的任务编号：{'、'.join(sorted(names))}")
        for name in identities:
            latest = self.latest(name) if len(aliases[name.casefold()]) <= 1 else None
            archived = self.paths.get(name, set())
            active = self.active.get(name, set())
            if identity and active:
                print(f"{name} 活跃记录：{'、'.join(map(str, sorted(active)))}")
            for path in active - {Path("Dashboard.md")}:
                if latest and latest not in self.referenced[path]:
                    self.review.append(f"{path}: 编号已有归档，请核实重开并链接最近快照 {latest}，或为不同任务分配新编号")
            if latest and (identity or len(archived) > 1):
                print(f"{name} 最近关闭 {latest}")
            dependents = self.dependencies.get(name, set())
            for path in sorted(archived):
                if identity:
                    refs = sorted(map(str, self.incoming[path]))
                    print(f"  {path} · 计划内入链：{'、'.join(refs) or '未找到'}")
                for item in sorted(self.evidence[path]):
                    # References may point outside the plan but should stay in its repository.
                    destination = Path(os.path.normpath(self.root / item))
                    if not destination.is_relative_to(self.repo) or not destination.resolve().is_relative_to(self.repo):
                        self.review.append(f"{path}: 需人工核实项目外证据引用 {item}")
                    elif not destination.exists():
                        self.problems.append(f"{path}: 缺少引用的关闭证据 {item}")
                    elif identity:
                        print(f"    验收证据 {item}")
            if identity and dependents:
                print(f"  活跃看板依赖方：{'、'.join(sorted(dependents))}")
            if identity and name not in reserved:
                print(f"{identity}：已识别活动及归档记录中未找到该编号")
        print(f"已盘点 {len(self.files)} 份计划文档，{len(self.paths)} 个归档文件候选名称。")

    def check_new(self):
        wanted = self.requested
        for name in sorted(self.paths.keys() | self.active.keys() | self.claimed.keys()):
            if name.casefold() == wanted.casefold():
                locations = sorted(self.paths.get(name, set()) | self.active.get(name, set()) | self.claimed.get(name, set()))
                self.problems.append(f"编号已使用：{name} · {'、'.join(map(str, locations)) or '归档索引'}")
        if not self.problems and self.mentions:
            self.review.append(f"{wanted}: 既有文档提及此编号，请人工核对：{'、'.join(map(str, sorted(self.mentions)))}")
        if not self.problems and not self.review:
            print(f"{wanted} 在已扫描的计划中可用于新任务；写入前重新核对当前工作树。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_root", type=Path, help="directory containing Dashboard.md")
    parser.add_argument("--tasks-dir", type=Path, default=Path("tasks"), help="relative active packet directory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--id", help="inspect a task's closures, incoming links, evidence and dependents")
    mode.add_argument("--new-id", help="check availability for an unrelated new task")
    args = parser.parse_args()
    if args.tasks_dir.is_absolute() or ".." in args.tasks_dir.parts or args.tasks_dir == Path("."):
        parser.error("--tasks-dir must name a directory within the plan")
    requested = args.id or args.new_id
    if requested is not None and (not ID.fullmatch(requested) or NUMBERED.fullmatch(requested) or requested.casefold() == "readme"):
        parser.error("需要有效任务编号；README 和关闭次数后缀预留给索引和关闭快照")
    try:
        check = Inventory(args.plan_root.resolve(), args.tasks_dir, requested)
        check.scan()
        if args.new_id:
            check.check_new()
        else:
            check.report(requested)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"历史盘点未完成：{error}", file=sys.stderr)
        return 2
    for message in check.problems:
        print(f"错误 {message}")
    for message in check.review:
        print(f"待核对 {message}")
    return 1 if check.problems else 2 if check.review else 0


if __name__ == "__main__":
    sys.exit(main())
