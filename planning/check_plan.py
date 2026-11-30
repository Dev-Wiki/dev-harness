"""Read-only checks for the human-maintained Dashboard and its active task packets."""

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote


HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
FIELD = re.compile(r"\{[^{}\n]+\}")
HINT = re.compile(r"\b(?:TODO|TBD|FIXME)\b|待补|占位", re.I)
MUTABLE = re.compile(
    r"^ {0,3}(?:[-*+]\s+)?\*\*(状态|优先级|依赖|阻塞|执行顺序|status|priority|dependencies|blocker|work order)"
    r"(?:\*\*\s*[：:]|[：:]\*\*)\s*(.*)$", re.I,
)
HISTORY = re.compile(r"历史|旧版|归档|示例|history|archiv|example", re.I)
LINK_START = re.compile(r"(?<!!)\[((?:\\.|[^\]\\\n])*)\]\([ \t]*")
LINK_END = re.compile(r"""(?:[ \t]+(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))?[ \t]*\)""")
TASK_ID = re.compile(r"([\w][\w.-]*)(?=$|\s|[:：—–])")
ACTIVE = {"活跃任务", "当前任务", "活跃与暂缓任务", "active tasks"}
ORDER = {"当前工作顺序", "推荐执行顺序", "current work order", "work order"}
ACCEPTANCE = {"验收标准", "验收条件", "验收口径", "acceptance", "acceptance criteria"}
READY = {"🟢 待执行", "待执行", "ready", "🟢 ready"}
EMPTY = re.compile(r"^(?:TBD|TODO|FIXME|待补(?:充)?|占位|无|N/?A|[-–—]+)?[。.]?$", re.I)
CRITERION_COLUMNS = ACCEPTANCE | {
    "验收", "验收项", "条件", "预期", "预期结果", "预期行为", "可观察结果", "结果",
    "criterion", "criteria", "expected", "expected result", "expected outcome", "result",
}
METADATA_COLUMNS = {"id", "编号", "序号", "环境", "对象", "平台", "environment", "platform", "status", "状态"}
COLUMNS = {
    "任务": "id", "任务编号": "id", "需求项": "id", "task": "id", "task id": "id",
    "状态": "status", "status": "status", "详情": "details", "专题层 / 详情": "details",
    "details": "details", "detail": "details",
}


def headings_and_lines(lines):
    """Yield visible Markdown lines with their current section, omitting fenced examples."""
    section = {}
    fence = ""
    comment = False
    for number, line in enumerate(lines, 1):
        if fence:
            if re.fullmatch(r" {0,3}" + fence[0] + "{" + str(len(fence)) + r",}\s*", line):
                fence = ""
            continue
        trimmed = line.lstrip()
        if comment:
            if "-->" in line:
                comment = False
            continue
        if trimmed.startswith("<!--"):
            comment = "-->" not in trimmed
            continue
        start = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if start:
            fence = start[1]
            continue
        heading = HEADING.match(line)
        if heading:
            level = len(heading[1])
            section = {k: v for k, v in section.items() if k < level}
            section[level] = re.sub(r"^\d+[.)、]\s*", "", heading[2]).casefold()
        yield number, line, section


class InlineLink(NamedTuple):
    start: int
    end: int
    label: str
    destination: str


def inline_links(text):
    """Read angle-bracket or balanced bare Markdown destinations, preserving link positions."""
    for match in LINK_START.finditer(text):
        start = end = match.end()
        if text.startswith("<", start):
            end = text.find(">", start + 1)
            if end < 0:
                continue
            destination = text[start + 1:end]
            end += 1
        else:
            depth = 0
            while end < len(text) and not text[end].isspace():
                char = text[end]
                if char == "\\" and end + 1 < len(text):
                    end += 2
                    continue
                if char == "(":
                    depth += 1
                if char == ")":
                    if not depth:
                        break
                    depth -= 1
                end += 1
            if depth:
                continue
            destination = text[start:end]
        if tail := LINK_END.match(text, end):
            yield InlineLink(match.start(), tail.end(), match[1], re.sub(r"\\([()<>\\])", r"\1", destination))


def local_target(destination):
    target, _, fragment = destination.partition("#")
    if target and not re.match(r"(?:[a-zA-Z][\w+.-]*:|/)", target):
        return Path(unquote(target)), unquote(fragment)
    return None


def link_targets(text):
    for link in inline_links(text):
        if target := local_target(link.destination):
            yield target


def link_files(text):
    return (path for path, _ in link_targets(text))


def task_anchors(lines):
    anchors = set()
    for _, line, _ in headings_and_lines(lines):
        anchors.update(re.findall(r"<(?:a|span|h[1-6])\b[^>]*?\b(?:id|name)=[\"']([^\"']+)[\"']", line, re.I))
        if heading := HEADING.match(line):
            slug = re.sub(r"[^\w -]", "", heading[2].lower()).replace(" ", "-")
            candidate = slug
            index = 0
            while candidate in anchors:
                index += 1
                candidate = f"{slug}-{index}"
            anchors.add(candidate)
    return anchors


def task_id(cell):
    label = cell.strip("*` ")
    first = next(inline_links(label), None)
    if first and first.start == 0:
        label = first.label
    label = re.sub(r"^(?:task|任务)\s+", "", label, flags=re.I)
    match = TASK_ID.match(label)
    return match[1] if match else None


def cells(line):
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def criterion_filled(text):
    value = re.sub(r"^\s*(?:[-*+]\s*|\d+[.)]\s*)?(?:\[[ xX]\]\s*)?", "", text)
    # A named field or a row number alone gives a fresh worker no outcome to verify.
    value = re.sub(r"^[^:：]{1,48}[:：]\s*", "", value).strip(" *`_")
    return bool(value and not EMPTY.fullmatch(value))


def has_acceptance(lines, boilerplate):
    selected_columns = None
    for _, line, section in headings_and_lines(lines):
        if HEADING.match(line) or not ACCEPTANCE.intersection(section.values()):
            selected_columns = None
            continue
        if line.lstrip().startswith("|"):
            row = cells(line)
            if selected_columns is None:
                headers = [cell.strip(" *`").casefold() for cell in row]
                selected_columns = [i for i, h in enumerate(headers) if h in CRITERION_COLUMNS]
                if not selected_columns:
                    selected_columns = [i for i, h in enumerate(headers) if h not in METADATA_COLUMNS]
            elif not all(re.fullmatch(r":?-{2,}:?", cell) for cell in row) and any(
                i < len(row) and criterion_filled(row[i]) for i in selected_columns
            ):
                return True
            continue
        selected_columns = None
        if line.strip() not in boilerplate and criterion_filled(line):
            return True
    return False


def ordered_tasks(line, tasks_dir):
    """List a step's primary task and explicit sequence, excluding links in the explanation."""
    marker = re.match(r"^\s*(?:\d+[.)]|[-*+])\s+", line)
    if not marker:
        return
    item = line[marker.end():]
    previous_end = None
    for link in inline_links(item):
        if previous_end is not None:
            between = item[previous_end:link.start].strip(" *`")
            if between not in {"", "→", "->", "、", "和", "与", "及", "and", ",", "，", "/"}:
                break
        target = local_target(link.destination)
        if not target or not target[0].is_relative_to(tasks_dir):
            break
        yield target[0].stem
        previous_end = link.end


class PlanCheck:
    def __init__(self, root, tasks_dir, show_hints):
        self.root = root.resolve()
        self.tasks = tasks_dir
        self.dashboard = Path("Dashboard.md")
        self.show_hints = show_hints
        self.errors = []
        self.review = []
        self.rows = {}
        self.order = Counter()
        self.packet_paths = set()
        templates = Path(__file__).resolve().parent / "templates"
        # These progress fields occurred in the previous official Dashboard.
        self.fields = {"{当前阶段}", "{当前最重要阻塞}", "{已有材料和可信程度}"}
        self.acceptance_boilerplate = set()
        for name in ("Dashboard.template.md", "Task.template.md"):
            template = (templates / name).read_text(encoding="utf-8")
            self.fields.update(FIELD.findall(template))
            if name == "Task.template.md":
                self.acceptance_boilerplate.update(
                    line.strip() for _, line, section in headings_and_lines(template.splitlines())
                    if ACCEPTANCE.intersection(section.values())
                )

    def read(self, relative):
        path = self.root / relative
        if not path.resolve().is_relative_to(self.root) or not path.is_file():
            self.errors.append(f"{relative}: 缺少计划内的普通文件，或路径指向计划之外")
            return []
        return path.read_text(encoding="utf-8-sig").splitlines()

    def placeholders(self, path, lines):
        for number, line in enumerate(lines, 1):
            unfilled = sorted(self.fields.intersection(FIELD.findall(line)))
            if unfilled:
                self.errors.append(f"{path}:{number}: 未填写模板字段 {' '.join(unfilled)}")
            elif self.show_hints and HINT.search(line):
                print(f"提示 {path}:{number}: 可人工核实原文中的待办或占位说明")

    def record_row(self, line, number, columns):
        location = f"{self.dashboard}:{number}"
        row = cells(line)
        if len(row) != len(columns):
            self.errors.append(f"{location}: 活跃任务行的列数与表头不符")
            return
        values = dict(zip(columns, row))
        identity = task_id(values["id"])
        if not identity:
            self.review.append(f"{location}: 请人工核对该任务行的编号")
            return
        if identity in self.rows:
            self.errors.append(f"{location}: 活跃任务编号 {identity} 重复，首次出现于第 {self.rows[identity][0]} 行")
            return
        detail_cell = values.get("details", values["id"])
        targets = [(p, anchor) for p, anchor in link_targets(detail_cell) if p.is_relative_to(self.tasks)]
        links = {p for p, _ in targets}
        status = values["status"].strip("*` ").casefold()
        if not status or status in {"已完成", "✅ 已完成", "completed", "✅ completed"}:
            self.errors.append(f"{location}: {identity} 缺少活跃状态或已标记完成，请核对归档")
        ready = status in READY
        self.rows[identity] = (number, ready)
        if len(links) != 1:
            self.errors.append(f"{location}: {identity} 需要一个指向 {self.tasks}/ 的活跃任务文件链接")
            return
        path = links.pop()
        if ".." in path.parts or path.suffix.casefold() != ".md" or path.stem != identity:
            self.errors.append(f"{location}: {identity} 与其活跃任务文件 {path} 不对应")
            return
        resolved = (self.root / path).resolve()
        if not resolved.is_relative_to(self.root / self.tasks) or resolved.stem != identity:
            self.errors.append(f"{location}: {path} 未指向本任务的活跃正文")
            return
        self.packet_paths.add(path)
        lines = self.read(path)
        self.placeholders(path, lines)
        for line_no, content, section in headings_and_lines(lines):
            field = MUTABLE.match(content)
            if field and not any(HISTORY.search(title) for level, title in section.items() if level > 1):
                value = re.sub(r"^(?:见|参见|详见|see)\s*", "", field[2], flags=re.I).rstrip("。.")
                first = next(inline_links(value), None)
                if first and first.start == 0 and first.end == len(value) and any(p.name == "Dashboard.md" for p in link_files(value)):
                    continue
                self.errors.append(f"{path}:{line_no}: 任务正文重复维护活跃字段“{field[1]}”，由 Dashboard 维护")
        fragments = {fragment for _, fragment in targets if fragment}
        if fragments and lines:
            for missing in sorted(fragments - task_anchors(lines)):
                self.review.append(f"{location}: {path} 中未识别锚点 #{missing}，请人工核对项目渲染方式")
        if ready and not has_acceptance(lines, self.acceptance_boilerplate):
            self.errors.append(f"{path}: 就绪任务 {identity} 缺少已填写的验收标准")

    def run(self):
        lines = self.read(self.dashboard)
        if not lines:
            self.errors.append(f"{self.dashboard}: 无法读取看板内容")
            return
        self.placeholders(self.dashboard, lines)
        legacy = Path("TaskDetails.md")
        if (self.root / legacy).exists():
            old = self.read(legacy)
            targets = set(link_files("\n".join(old)))
            structural_content = any(
                any(level > 1 for level in section) or line.lstrip().startswith("|") or MUTABLE.match(line)
                for _, line, section in headings_and_lines(old)
            )
            if targets != {self.dashboard} or structural_content:
                self.review.append(f"{legacy}: 人工核对既有单体计划或重复索引（{len(old)} 行），迁移参见 references/legacy-migration.md")
                return

        found_active_table = False
        columns = []
        for number, line, section in headings_and_lines(lines):
            paths = set(link_files(line))
            for path in sorted(paths):
                if path.suffix.lower() != ".md" or not (path.is_relative_to(self.tasks) or path.is_relative_to("archive")):
                    continue
                target = self.root / path
                if ".." in path.parts or not target.resolve().is_relative_to(self.root) or not target.is_file():
                    self.errors.append(f"{self.dashboard}:{number}: 任务文件 {path} 无效")
            if ORDER.intersection(section.values()):
                self.order.update(ordered_tasks(line, self.tasks))
            if not ACTIVE.intersection(section.values()) or not line.lstrip().startswith("|"):
                columns = []
                continue
            row = cells(line)
            names = [COLUMNS.get(c.strip("*` ").casefold(), c) for c in row]
            if {"id", "status"} <= set(names):
                if any(names.count(key) > 1 for key in ("id", "status", "details")):
                    self.review.append(f"{self.dashboard}:{number}: 人工核对重复的编号、状态或详情表头")
                    columns = []
                else:
                    columns = names
                    found_active_table = True
            elif columns and not all(re.fullmatch(r":?-{2,}:?", cell) for cell in row):
                self.record_row(line, number, columns)
        if not found_active_table:
            self.review.append(f"{self.dashboard}: 人工核对活跃任务表，未识别任务和状态栏位")
            return
        tasks_root = self.root / self.tasks
        if tasks_root.resolve().is_relative_to(self.root):
            for path in sorted(tasks_root.rglob("*.md")):
                relative = path.relative_to(self.root)
                if relative in self.packet_paths or path.name.lower() == "readme.md":
                    continue
                if path.stem in self.rows:
                    self.errors.append(f"{relative}: 编号 {path.stem} 的文件未与活跃任务行唯一对应")
                else:
                    self.review.append(f"{relative}: 活跃表未引用此文件，人工核对它是任务正文还是配套资料")
        for identity, (number, ready) in self.rows.items():
            if ready and self.order[identity] != 1:
                self.errors.append(f"{self.dashboard}:{number}: 就绪任务 {identity} 应在当前工作顺序中出现一次，实际 {self.order[identity]} 次")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan_root", type=Path, help="directory containing Dashboard.md")
    parser.add_argument("--tasks-dir", type=Path, default=Path("tasks"), help="relative active packet directory")
    parser.add_argument("--hints", action="store_true", help="show advisory keyword locations")
    args = parser.parse_args()
    if args.tasks_dir.is_absolute() or ".." in args.tasks_dir.parts or args.tasks_dir == Path("."):
        parser.error("--tasks-dir must name a directory within the plan")
    try:
        check = PlanCheck(args.plan_root, args.tasks_dir, args.hints)
        check.run()
    except (OSError, ValueError, RuntimeError) as error:
        print(f"无法完成计划检查：{error}", file=sys.stderr)
        return 2
    for message in check.errors:
        print(f"错误 {message}")
    for message in check.review:
        print(f"待核对 {message}")
    print(f"活跃表中的任务 {len(check.rows)} 项，错误 {len(check.errors)} 项，待人工核对 {len(check.review)} 项。")
    return 1 if check.errors else 2 if check.review else 0


if __name__ == "__main__":
    sys.exit(main())
