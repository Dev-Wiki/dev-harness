import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "planning"
HEADER = "| 任务 | 状态 | 专题层 / 详情 |\n|---|---|---|\n"
ROW = "| **A1 — 示例** | 🟢 待执行 | [说明](../product.md) · [任务](tasks/A1.md) |"
TASK = "# 任务 A1：修改示例值\n\n## 验收标准\n\n- [ ] 原卡片仍可见，示例值已更新。\n"


class PlanCheckTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.plan = Path(temporary.name) / "plan"
        (self.plan / "tasks").mkdir(parents=True)
        (self.plan / "tasks/A1.md").write_text(TASK, encoding="utf-8")

    def dashboard(self, rows=ROW, order="1. [A1](tasks/A1.md)", extra=""):
        (self.plan / "Dashboard.md").write_text(
            f"# 看板\n## 1. 当前工作顺序\n{order}\n## 2. 活跃任务\n{HEADER}{rows}\n{extra}",
            encoding="utf-8",
        )

    def check(self, expected=0, *args):
        result = subprocess.run(
            [sys.executable, str(SKILL / "check_plan.py"), str(self.plan), *args],
            capture_output=True, text=True,
        )
        self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_human_blockers_fixtures_and_archives_do_not_fail(self):
        rows = ROW + "\n| B2 — 外部验收 | 已部署，待验收 | [任务](tasks/B2.md#证据) |"
        self.dashboard(rows, extra="\n## 已完成\n| A1 | 已完成 | [历史](archive/prior/A1.md) |")
        (self.plan / "tasks/B2.md").write_text("# 任务 B2\n## 证据\n.gitkeep 占位文件已生成，真机验收待补齐。")
        archive = self.plan / "archive/prior"
        archive.mkdir(parents=True)
        (archive / "A1.md").write_text("# 历史收口\n{任务编号}")
        self.check()
        self.assertIn("tasks/B2.md:3", self.check(0, "--hints"))
        (archive / "A1.md").unlink()
        self.assertIn("archive/prior/A1.md 无效", self.check(1))

    def test_full_templates_and_missing_ready_acceptance(self):
        self.dashboard()
        shutil.copyfile(SKILL / "templates/Task.template.md", self.plan / "tasks/A1.md")
        self.assertIn("{任务编号}", self.check(1))
        shutil.copyfile(SKILL / "templates/Dashboard.template.md", self.plan / "Dashboard.md")
        self.assertIn("Dashboard.md:", self.check(1))
        self.dashboard()
        for body in ["", "- [ ] ", "- [ ] TBD", "<!-- later -->", "`好`\n"]:
            with self.subTest(body=body):
                # A real criterion must belong to its section, not a later heading.
                section = "## 无关说明" if body.startswith("`") else "## 验收标准"
                (self.plan / "tasks/A1.md").write_text(f"# 任务 A1\n{section}\n{body}\n## 背景\n调研用户\n")
                self.assertIn("验收", self.check(1))

    def test_duplicate_id_missing_packet_and_order_are_reported_together(self):
        self.dashboard(ROW + "\n" + ROW + "\n| B2 | 本地待验 | [任务](tasks/B2.md) |", order="无")
        result = self.check(1)
        for error in ("重复", "B2.md", "顺序"):
            self.assertIn(error, result)

    def test_archive_only_or_mismatched_task_link_is_not_active_authority(self):
        archive = self.plan / "archive/m1"
        archive.mkdir(parents=True)
        (archive / "A1.md").write_text("历史")
        self.dashboard(ROW.replace("tasks/A1", "archive/m1/A1"))
        self.assertIn("活跃", self.check(1))
        self.dashboard(ROW.replace("A1 — 示例", "B2 — 示例"))
        self.assertIn("B2", self.check(1))

    def test_migration_redirect_and_unknown_format_are_distinct(self):
        self.dashboard()
        redirect = self.plan / "TaskDetails.md"
        shutil.copyfile(SKILL / "templates/TaskDetails.template.md", redirect)
        self.check()
        redirect.write_text("# 旧详情\n## Task A1\n正文\n")
        self.assertIn("legacy-migration", self.check(2))
        redirect.unlink()
        (self.plan / "Dashboard.md").write_text("# 本地索引\n")
        self.assertIn("人工", self.check(2))

    def test_duplicate_packet_work_order_and_unindexed_support_file(self):
        self.dashboard(order="1. [A1](tasks/A1.md)\n2. [A1](tasks/A1.md)\n3. [B2](tasks/B2.md)")
        nested = self.plan / "tasks/other"
        nested.mkdir()
        (nested / "A1.md").write_text(TASK)
        (nested / "notes.md").write_text("# Supporting notes")
        result = self.check(1)
        for diagnostic in ("other/A1.md", "B2.md 无效", "实际 2 次", "other/notes.md"):
            self.assertIn(diagnostic, result)

    def test_examples_and_default_documentation_checkbox_do_not_prove_readiness(self):
        self.dashboard()
        template = (SKILL / "templates/Task.template.md").read_text()
        unchanged_intro = template.split("## 验收标准")[1].split("- [ ]")[0]
        generic = next(line for line in template.splitlines() if line.startswith("- [ ] 功能文档"))
        (self.plan / "tasks/A1.md").write_text(
            f"# A1\n## 验收标准\n{unchanged_intro}{generic}\n| 条件 | 结果 |\n|---|---|\n"
            "\n```md\n- [ ] Example only\n```\n"
        )
        self.assertIn("验收", self.check(1))

    def test_ready_packet_requires_a_value_in_the_acceptance_field(self):
        self.dashboard()
        header = "| 编号 | 验收条件 | 平台 |\n|---|:---:|---|\n"
        for body, expected in [
            (header + "| 1 | 待补 | 桌面 |", 1),
            (header + "| 1 | | 桌面 |", 1),
            ("- [ ] **预期结果**：", 1),
            ("- [ ] **预期结果：** TBD", 1),
            (header + "| 1 | 刷新后仍可见原卡片。 | 桌面 |", 0),
            ("- [ ] **预期结果**：首页示例值为 0。", 0),
        ]:
            with self.subTest(body=body):
                (self.plan / "tasks/A1.md").write_text("# A1\n## 验收标准\n### 桌面\n" + body)
                self.check(expected)

    def test_balanced_parentheses_and_parallel_tasks_in_order(self):
        folder = self.plan / "tasks/发布(候选(v2))"
        folder.mkdir()
        (self.plan / "tasks/A1.md").rename(folder / "A1.md")
        link = "tasks/发布(候选(v2))/A1.md"
        (self.plan / "tasks/B2.md").write_text(TASK.replace("A1", "B2"))
        rows = ROW.replace("tasks/A1.md", link) + "\n" + ROW.replace("A1", "B2")
        for order in (
            f"1. [A1]({link}) → [B2](tasks/B2.md)：共同实施。",
            f"1. [B2](tasks/B2.md)\n2. [A1]({link})，依赖 [B2](tasks/B2.md)。",
        ):
            self.dashboard(rows, order=order)
            self.check()
        self.dashboard(rows, order=f"1. [A1]({link})，待 [B2](tasks/B2.md) 解除阻塞。")
        self.assertIn("B2 应在当前工作顺序中出现一次", self.check(1))

    def test_explicit_alternative_directory_and_fragment(self):
        (self.plan / "tasks").rename(self.plan / "packets")
        self.dashboard(ROW.replace("tasks/A1.md", "./packets/A1.md#验收标准"),
                       order="1. [A1](packets/A1.md)")
        self.check(0, "--tasks-dir", "packets")
        self.dashboard(ROW.replace("tasks/A1.md", "packets/A1.md#missing"),
                       order="1. [A1](packets/A1.md)")
        self.assertIn("#missing", self.check(2, "--tasks-dir", "packets"))

    def test_active_packet_repeated_fields_exclude_quotes_history_and_pointers(self):
        self.dashboard()
        path = self.plan / "tasks/A1.md"
        path.write_text(TASK + """
**依赖**：见 [当前看板](../Dashboard.md)
> **优先级**：P1
```md
**状态**：X
```
## 历史快照
- **执行顺序**：2
""")
        self.check()
        path.write_text(path.read_text() + "\n## 元数据\n- **状态**：进行中\n**优先级：** P1\n")
        result = self.check(1)
        self.assertEqual(result.count("任务正文重复维护活跃字段"), 2, result)


if __name__ == "__main__":
    unittest.main()
