import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECK = Path(__file__).resolve().parents[1] / "planning/check_history.py"
TABLE = "| 任务编号 | 关闭次数 | 完成日期 | 验收摘要 | 详情 | 前次 |\n|---|---|---|---|---|---|\n"
DASH = "## 活跃任务\n| 任务 | 状态 | 依赖 | 详情 |\n|---|---|---|---|\n"


class PlanningHistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        self.plan = self.repo / "docs/plan"
        self.write("Dashboard.md", DASH)

    def write(self, path, content):
        target = self.plan / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def run_check(self, *args, status=0):
        result = subprocess.run([sys.executable, str(CHECK), str(self.plan), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout

    def first(self):
        self.write("archive/M1/README.md", TABLE + "| K1 | 1 | 2026-11-01 | 原需求已验收 | [原档](K1.md) | 无 |\n")
        self.write("archive/M1/K1.md", "# K1\n## 验证证据\n[测试结果](evidence.md)\n")
        self.write("archive/M1/evidence.md", "# 审查记录\n")

    def test_new_id_reservation_includes_legacy_text_and_case_collisions(self):
        self.first()
        self.write("tasks/A2.md", "# A2")
        self.write("TaskDetails.md", "# 旧任务 S10\n")
        self.assertIn("可用于新任务", self.run_check("--new-id", "S1"))
        for identity in ("A2", "k1"):
            with self.subTest(identity=identity):
                self.assertIn("编号已使用", self.run_check("--new-id", identity, status=1))
        self.assertIn("编号大小写", self.run_check("--id", "k1", status=1))
        for reserved in ("ReadMe", "A.CLOSURE-02", "A.closure-0"):
            self.run_check("--new-id", reserved, status=2)
        self.run_check("--new-id", "A.closure-note")
        self.assertIn("TaskDetails.md", self.run_check("--new-id", "S10", status=2))
        self.write("archive/M1/需求-一.md", "人工快照")
        self.run_check("--new-id", "需求-一", status=1)
        self.write("Dashboard.md", DASH + "| D4 | 待外部决定 | 无 | [计划](tasks/D4.md) |\n")
        self.assertIn("Dashboard.md", self.run_check("--new-id", "D4", status=1))

    def test_cross_milestone_chain_checks_sources_and_active_dependencies(self):
        self.first()
        self.write("archive/M2/README.md", TABLE +
                   "| K1 | 2 | 2026-11-30 | 已复测 | [详情](K1.closure-2.md) | [上次](../M1/K1.md) |\n")
        self.write("archive/M2/K1.closure-2.md", "# K1\n[前次](../M1/K1.md)\n")
        self.write("Dashboard.md", DASH + "| A | 规划中 | K1 | [包](tasks/A.md) |\n")
        self.write("tasks/A.md", "# A\n[参考](../archive/M1/K1.md)")
        report = self.run_check("--id", "K1")
        for expected in ("最近关闭 archive/M2/K1.closure-2.md", "依赖方：A", "验收证据 archive/M1/evidence.md", "tasks/A.md"):
            self.assertIn(expected, report)
        self.write("tasks/K1.md", "# K1\n[过期前次](../archive/M1/K1.md)\n")
        self.assertIn("核实重开", self.run_check("--id", "K1", status=2))
        self.write("tasks/K1.md", "# K1\n[最近关闭](../archive/M2/K1.closure-2.md)\n")
        self.run_check("--id", "K1")
        (self.plan / "archive/M1/evidence.md").unlink()
        self.assertIn("缺少引用的关闭证据", self.run_check("--id", "K1", status=1))

    def test_malformed_history_is_not_ranked_by_filename_or_date(self):
        self.first()
        for number, day, predecessor in [(3, "2026-11-30", "../M1/K1.md"), (2, "2026-10-01", "../M1/K1.md"),
                                         (2, "2026-11-30", "../M2/K1.md")]:
            with self.subTest(number=number, day=day, predecessor=predecessor):
                name = f"K1.closure-{number}.md"
                self.write("archive/M2/README.md", TABLE +
                           f"| K1 | {number} | {day} | 已复测 | [详情]({name}) | [前次]({predecessor}) |\n")
                self.write("archive/M2/" + name, "# K1\n[前次](../M1/K1.md)")
                output = self.run_check("--id", "K1", status=1)
                self.assertNotIn("最近关闭", output)
                (self.plan / "archive/M2" / name).unlink()

    def test_legacy_names_need_a_unique_predecessor_chain(self):
        for milestone in ("older", "other"):
            self.write(f"archive/{milestone}/README.md", "[原记录](S7.md)")
            self.write(f"archive/{milestone}/S7.md", "# S7")
        report = self.run_check("--id", "S7", status=2)
        self.assertIn("核实是重开还是编号复用", report)
        self.assertNotIn("最近关闭", report)
        self.write("archive/other/S7.md", "# 不同工作\n[相关资料](../older/S7.md)")
        self.assertNotIn("最近关闭", self.run_check("--id", "S7", status=2))
        self.write("archive/other/S7.md", "# 重新关闭\n[前次记录](../older/S7.md)")
        self.assertIn("最近关闭 archive/other/S7.md", self.run_check("--id", "S7"))
        self.assertIn("编号已使用", self.run_check("--new-id", "S7", status=1))

    def test_single_unindexed_note_still_reserves_the_path(self):
        self.write("archive/M1/Report.md", "旧摘要")
        result = self.run_check("--id", "Report", status=2)
        self.assertNotIn("最近关闭", result)
        self.run_check("--new-id", "report", status=1)

    def test_unrelated_broken_index_does_not_claim_a_different_id(self):
        self.write("archive/M1/README.md", TABLE +
                   "| ERR | 1 | 2026-11-01 | 已验收 | [空路径](incorrect.md) | 无 |\n")
        self.assertIn("详情链接", self.run_check("--id", "ERR", status=1))
        self.run_check("--new-id", "READY42")

    def test_external_document_symlink_is_not_dereferenced(self):
        self.write("../../outside.md", "sensitive")
        (self.plan / "linked.md").symlink_to(self.repo / "outside.md")
        self.assertIn("未扫描", self.run_check("--new-id", "NEW1", status=2))


if __name__ == "__main__":
    unittest.main()
