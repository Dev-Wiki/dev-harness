import json
from pathlib import Path
import subprocess
from unittest.mock import patch
import sys
import unittest

import test_codebase_audit_runtime as fixtures


class MarkdownHandoffTests(unittest.TestCase):
    def test_rewrites_only_document_links_in_technical_notes(self):
        handoff = fixtures.load_runtime()._sibling("handoff")
        note = (
            r'| Windows | ["C:\\Docs\\Reports", "D:\\Projects\\Audit"] | [guide](docs/guide.md) |' "\n"
            r'[example: type \](Enter) to finish.' "\n"
            r'![view \] A](<img/a (1).png>) and `[sample](ignore.md)`' "\n"
            "  [source]: <refs/brief.md> \"title\"\n"
            '<a HREF="spec.md#part"><img src=\'chart.png\'></a>\n'
            "```text\n[sample](example.md)\n```\n"
        )
        seen = []

        def relocate(href, line):
            seen.append((line, href))
            return "archive/" + href

        output = handoff.rewrite_links(note.encode(), relocate).decode()
        links = [(1, "docs/guide.md"), (3, "img/a (1).png"), (4, "refs/brief.md"),
                 (5, "spec.md#part"), (5, "chart.png")]
        self.assertCountEqual(seen, links)
        for _, href in links:
            note = note.replace(href, "archive/" + href)
        self.assertEqual(output, note)


class AuditHandoffTests(fixtures.GitRepoCase):
    def setUp(self):
        super().setUp()
        self.write("docs/README.md", "[Audit](audit/Report.md)\n")
        self.write("docs/audit/evidence/观察 (1).txt", "original evidence")
        self.data = fixtures.BatchAndRenderingTests.document_batch(self)
        self.data["document"]["summary"] = ("[entry](../../app.py) [proof](<evidence/观察 (1).txt>) "
                                             "[task](/docs/audit/tasks/A01.md#one) "
                                             "[trace](../audit/evidence/trace.txt?raw=1#log)")
        self.old = self.init_store("first")
        self.data["findings"] = [self.confirmed_finding(self.old.load()["AuditSnapshot"])]
        self.write("docs/audit/evidence/trace.txt", "ok")
        self.data["findings"][0]["evidence_paths_lines"].append({"path": "./docs/audit/evidence/trace.txt", "lines": 1})
        self.old.batch(self.data, "ctx-1")
        self.old.checkpoint_cross_module("completed", "ctx-1", {"checked": "tasks and cross-module flows"})
        self.old.render_output("ctx-1")
        self.old.complete("ctx-1")
        self.old.render_output("ctx-1")
        self.root = self.repo / "docs/audit"
        self.archive = self.root / "archive/first"

    def test_preview_rotate_and_reuse_task_id_through_cli(self):
        args = [sys.executable, str(fixtures.RUNTIME_PATH), "handoff", "--repo", str(self.repo),
                "--run-id", "first", "--next-run-id", "second"]
        preview = subprocess.run(args, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(preview.stdout)["status"], "ready")
        self.assertFalse(self.archive.exists())
        old_state = self.old.path.read_bytes()
        apply = subprocess.run(args + ["--apply"], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(apply.stdout)["status"], "completed")
        self.assertEqual(self.old.path.read_bytes(), old_state)
        self.assertEqual((self.archive / "evidence/观察 (1).txt").read_text(), "original evidence")
        self.assertEqual((self.archive / "evidence/trace.txt").read_text(), "ok")
        report = (self.archive / "Report.md").read_text()
        self.assertIn("(<evidence/trace.txt>)", report)
        self.assertIn("[entry](../../../../app.py)", report)
        self.assertIn("[proof](<evidence/观察 (1).txt>)", report)
        self.assertIn("[task](tasks/A01.md#one)", report)
        self.assertIn("[trace](evidence/trace.txt?raw=1#log)", report)
        self.assertIn("tasks/A01.md", report)
        self.assertEqual((self.root / "Report.md").read_text(), "[first](archive/first/Report.md)\n")
        self.assertFalse((self.root / "tasks/A01.md").exists())
        with self.assertRaisesRegex(ValueError, "archival"):
            self.old.render_output("ctx-1")
        other = self.init_store("unrelated", "ctx-2")
        with self.assertRaisesRegex(ValueError, "belongs to second"):
            other.render_output("ctx-2")
        alias = self.confirmed_finding(other.load()["AuditSnapshot"])
        alias["claim"] = "Different defect"
        other.upsert_finding(alias, "ctx-2")
        new = self.init_store("second", "ctx-2")
        with self.assertRaisesRegex(self.runtime.FindingValidationError, "historical finding"):
            new.upsert_finding({"id": "AUD-001", "status": "candidate"}, "ctx-2")
        with self.assertRaisesRegex(self.runtime.FindingValidationError, "historical finding"):
            new.upsert_finding({"id": "AUD-001", "status": "stale", "source_run_id": "unrelated"}, "ctx-2")
        self.data.pop("findings")
        new.batch(self.data, "ctx-2")
        new.upsert_finding({"id": "AUD-001", "status": "stale", "source_run_id": "first"}, "ctx-2")
        new.render_output("ctx-2")
        self.assertIn("archive/first/Report.md", (self.root / "Report.md").read_text())
        self.assertIn("second", (self.root / "tasks/A01.md").read_text())
        self.assertIn("first", (self.archive / "tasks/A01.md").read_text())
        self.assertEqual(self.old.handoff("second", apply=True)["status"], "completed")

    def test_deep_inbound_links_block_until_migrated(self):
        self.write("docs/guide.md", "[history](audit/tasks/A01.md)\n[issue](audit/Findings.md#aud-001)\n")
        self.write("manual/old.md", "[old](../docs/audit/tasks/A01.md)")
        self.write("manual/root.mdx", "[old](/docs/audit/tasks/A01.md#old)")
        self.write("manual/results.markdown", "[result](../docs/audit/results/)")
        self.write("doc/audit/other.md", "[old](../../docs/audit/tasks/A01.md)")
        self.write("docs/audit/archive/earlier/info.md", "[old](../../tasks/A01.md)")
        blocked = self.old.handoff("second", apply=True)
        self.assertEqual(blocked["status"], "blocked")
        links = [item["archived_link"] for item in blocked["inbound_references"]]
        self.assertEqual(len(links), 7)
        self.assertIn("../docs/audit/archive/first/tasks/A01.md#old", links)
        self.assertIn("../docs/audit/archive/first/results", links)
        self.assertIn("audit/archive/first/tasks/A01.md", links)
        self.assertIn("audit/archive/first/Findings.md#aud-001", links)
        for item in blocked["inbound_references"]:
            path = self.repo / item["source"]
            path.write_text(path.read_text().replace(item["link"], item["archived_link"]))
        self.assertFalse(self.archive.exists())
        self.write("docs/guide.md", "[history](audit/archive/first/tasks/A01.md)\n")
        self.assertEqual(self.old.handoff("second", apply=True)["status"], "completed")

    def test_edited_predecessor_collision_and_unfinished_run_are_preserved(self):
        self.archive.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.old.handoff("second", apply=True)
        self.archive.rmdir()
        self.write("docs/audit/results/A01.md", "manual")
        with self.assertRaisesRegex(ValueError, "edited"):
            self.old.handoff("second", apply=True)
        self.assertEqual((self.root / "results/A01.md").read_text(), "manual")
        self.assertFalse(self.archive.exists())
        other = self.init_store("running")
        with self.assertRaisesRegex(ValueError, "completed source"):
            other.handoff("second", apply=True)

    def test_resume_after_first_original_was_moved(self):
        original_rename = Path.rename
        def interrupt(path, target):
            if path == self.root / "Findings.md":
                raise OSError("interrupted")
            return original_rename(path, target)
        with patch.object(Path, "rename", interrupt), self.assertRaisesRegex(OSError, "interrupted"):
            self.old.handoff("second", apply=True)
        self.assertTrue((self.archive / "tasks/A01.md").is_file())
        other = self.init_store("other")
        with self.assertRaisesRegex(ValueError, "pending"):
            other.render_output("ctx-1")
        with self.assertRaisesRegex(ValueError, "pending"):
            self.init_store("second")
        self.assertEqual(self.old.handoff("second", apply=True)["status"], "completed")
        (self.repo / "doc").mkdir()
        with self.assertRaisesRegex(ValueError, "reserved for docs"):
            self.runtime.AuditStateStore.initialize(self.repo, "second", "ctx-2", "all", "doc")
        self.assertEqual(self.init_store("second").load()["AuditSnapshot"]["docs_root"], "docs")
        self.assertEqual((self.archive / "evidence/观察 (1).txt").read_text(), "original evidence")

    def test_concurrent_lock_and_incompatible_volume_leave_outputs_in_place(self):
        handoff = self.runtime._sibling("handoff")
        with handoff.state_lock(self.old), self.assertRaisesRegex(BlockingIOError, "lock busy"):
            self.old.handoff("second", apply=True)
        with handoff.output_lock(self.old, self.old.load()), self.assertRaises(OSError):
            self.old.handoff("second", apply=True)
        original_stat = Path.stat
        def separate_device(path, *args, **kwargs):
            stat = original_stat(path, *args, **kwargs)
            if path == self.old.path.parent:
                from types import SimpleNamespace
                return SimpleNamespace(st_dev=-1, st_mode=stat.st_mode)
            return stat
        with patch.object(Path, "stat", separate_device), self.assertRaisesRegex(ValueError, "same volume"):
            self.old.handoff("second", apply=True)
        self.assertFalse((self.old.path.parent / "handoff.json").exists())
        self.assertFalse(self.archive.exists())
        self.assertTrue((self.root / "tasks/A01.md").is_file())
