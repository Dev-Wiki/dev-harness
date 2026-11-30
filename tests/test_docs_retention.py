import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "dev-harness-docs" / "retention.py"


class RetentionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.org")
        for path in ("docs/plan/archive/M1/K1.md", "docs/plan/tasks/K1.md", "docs/audit/results/A01.md",
                     "docs/audit/evidence/sample.json", "docs/audit/Report.md", "docs/old.md", "docs/current.md"):
            self.write(path, "record")
        self.write(".gitignore", "scratch/\n")
        self.write("docs/plan/Dashboard.md", "[K1](tasks/K1.md#status)\n")
        self.write("README.md", "[prior][old]\n\n[old]: <docs/plan/archive/M1/K1.md>\n")
        self.git("add", "--", ".gitignore", "README.md", "docs")
        self.git("commit", "-qm", "fixture")
        self.write("scratch/export (2).json", "record")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args])

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), str(self.repo), "--docs-root", "docs", "--json", *args],
                              capture_output=True, text=True)

    def records(self, *args):
        result = self.run_tool(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return {row["path"]: row for row in json.loads(result.stdout)["files"]}

    def test_preview_preserves_closures_and_finds_incoming_links_and_verified_copies(self):
        before = self.git("status", "--porcelain")
        extra = "scratch/export (2).json"
        rows = self.records("--superseded-by", "docs/old.md", "docs/current.md",
                            "--temp-copy", extra, "docs/audit/evidence/sample.json")
        self.assertEqual(rows[extra]["action"], "review-temp-copy")
        self.assertEqual(rows["docs/old.md"]["action"], "review-archive")
        self.assertEqual(rows["docs/plan/archive/M1/K1.md"]["incoming_markdown"], ["README.md"])
        self.assertEqual(rows["docs/plan/tasks/K1.md"]["incoming_markdown"], ["docs/plan/Dashboard.md"])
        self.assertEqual(rows["docs/audit/results/A01.md"]["action"], "retain")
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual((self.repo / extra).read_text(), "record")

    def test_reference_or_uncommitted_recovery_file_prevents_temporary_classification(self):
        extra = "scratch/export (2).json"
        args = ("--temp-copy", extra, "docs/audit/evidence/sample.json")
        self.write("refs.md", "[export](scratch/export%20(2).json)\n")
        rows = self.records(*args)
        self.assertEqual(rows[extra]["action"], "review")
        self.assertEqual(rows[extra]["incoming_markdown"], ["refs.md"])
        (self.repo / "refs.md").unlink()
        self.write("docs/audit/evidence/sample.json", "new bytes")
        self.write(extra, "new bytes")
        self.assertEqual(self.records(*args)[extra]["action"], "review")
        self.git("update-index", "--assume-unchanged", "--", "docs/audit/evidence/sample.json")
        self.assertEqual(self.records(*args)[extra]["action"], "review")

    def test_private_and_escaping_paths_are_refused_and_audit_evidence_is_protected(self):
        self.write("docs/audit/results/generated.json", "record")
        for path in (".git/HEAD", "docs/../.git/HEAD"):
            self.assertNotEqual(self.run_tool("--candidate", path).returncode, 0)
        rows = self.records("--temp-copy", "docs/audit/results/generated.json", "docs/audit/evidence/sample.json")
        self.assertEqual(rows["docs/audit/results/generated.json"]["action"], "retain")
        self.assertEqual(rows["docs/audit/results/generated.json"]["owner"], "Audit")

    def test_ownership_follows_the_area_under_the_documentation_root(self):
        expectations = {
            "docs/audit/archive/run/evidence/plan/K1.md": "Audit",
            "docs/plan/archive/M1/audit/K1.md": "Planning",
            "docs/verification/plan/K1.md": "Docs",
            "doc/audit/evidence/plan/K1.md": "Audit",
            "packages/project/plan/K1.md": "项目",
        }
        options = []
        for name in expectations:
            self.write(name, "protected history")
            options.extend(["--candidate", name])
        rows = self.records(*options)
        for name, owner in expectations.items():
            with self.subTest(name=name):
                self.assertEqual((rows[name]["owner"], rows[name]["action"]), (owner, "retain"))

    def test_recovery_ref_requires_exact_raw_bytes_even_when_git_reports_clean(self):
        normal = "docs/audit/evidence/normal.md"
        folded = "docs/audit/evidence/windows.md"
        for path in (normal, folded):
            (self.repo / path).write_bytes(b"one\ntwo\n")
        self.write(".gitattributes", "*.md text eol=lf\n")
        self.git("add", ".gitattributes", normal, folded)
        self.git("commit", "-qm", "text fixtures")
        (self.repo / folded).write_bytes(b"one\r\ntwo\r\n")
        for flag, path in (("--assume-unchanged", "docs/audit/Report.md"),
                           ("--skip-worktree", "docs/audit/results/A01.md")):
            self.git("update-index", flag, "--", path)
            self.write(path, "uncommitted evidence")
        self.assertFalse(self.git("diff", "--name-only", "HEAD").strip())
        rows = self.records()
        head = self.git("rev-parse", "HEAD").decode().strip()
        self.assertEqual(rows[normal]["clean_tracked_at"], head)
        for path in (folded, "docs/audit/Report.md", "docs/audit/results/A01.md"):
            with self.subTest(path=path):
                self.assertIsNone(rows[path]["clean_tracked_at"])


if __name__ == "__main__":
    unittest.main()
