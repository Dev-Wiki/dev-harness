import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from context.cli import detect_build_bootstrap, detect_build_systems, generate_context_files, main
from context.evidence import collect_repository_evidence
from context.repo_walk import iter_walk_files, source_glob, use_source_tree
from context.semantic import SemanticAnalysisError, load_semantic_analysis


class ContextEvidenceIntegrityTests(unittest.TestCase):
    def test_profile_markers_only_match_direct_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            files = [repo / "src/package.json", repo / "src/nested.csproj", repo / "a.sln", repo / "yarn.lock"]
            match = Path.match

            def check_parent(path, pattern):
                self.assertEqual(path.parent, repo, "root markers must not scan nested source paths")
                return match(path, pattern)

            with use_source_tree(repo, files), patch.object(Path, "match", check_parent):
                self.assertEqual(detect_build_systems(repo), ["Yarn", ".NET 解决方案"])

    def test_source_tree_reuses_order_for_walks_and_nested_globs(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp).resolve()
            nested = repo / "src"
            paths = [repo / "z.pro", nested / "z.pro", nested / "sub/x.pro", nested / "a.pro", repo / "a.pro"]
            (repo / "unlisted.pro").touch()
            with patch("context.repo_walk.sorted", wraps=sorted, create=True) as sort, use_source_tree(repo, paths * 2):
                self.assertEqual(list(iter_walk_files(repo)), sorted(paths))
                self.assertEqual(list(iter_walk_files(nested)), sorted(paths[1:4]))
                self.assertEqual(list(source_glob(repo, "*.pro")), [repo / "a.pro", repo / "z.pro"])
                self.assertEqual(list(source_glob(repo, "*/*.pro")), [nested / "a.pro", nested / "z.pro"])
                self.assertEqual(list(source_glob(nested, "*.pro")), [nested / "a.pro", nested / "z.pro"])
                self.assertLessEqual(sort.call_count, 1, "sort the inventory at most once per scan")
            self.assertEqual(list(source_glob(repo, "*.pro")), [repo / "unlisted.pro"])

    def analysis(self, parent, repo, claims=None, lists=None):
        path = parent / "analysis.json"
        path.write_text(json.dumps({
            "schema_version": 1,
            "evidence_fingerprint": collect_repository_evidence(repo)["evidence_fingerprint"],
            "claims": claims or {},
            "lists": lists or {},
        }), encoding="utf-8")
        return path

    def test_git_membership_uses_current_bytes_and_ignores_local_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            repo = parent / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".gitignore").write_text("local/\npackage.json\nignored*\n!ignored-source.py\n")
            (repo / "local").mkdir()
            tracked = repo / "local/module.py"
            tracked.write_text("staged\n")
            subprocess.run(["git", "-C", str(repo), "add", "-f", "local/module.py"], check=True)
            (repo / "local/cache.py").touch()
            (repo / "package.json").write_text('{"name":"ignored-package"}')
            (repo / "ignored-source.py").touch()
            (repo / "untracked 源.py").touch()
            before = collect_repository_evidence(repo)
            self.assertEqual(set(before["fingerprint_files"]), {
                ".gitignore", "local/module.py", "ignored-source.py", "untracked 源.py",
            })
            tracked.write_text("working copy\n")
            current = collect_repository_evidence(repo)
            self.assertNotEqual(before["evidence_fingerprint"], current["evidence_fingerprint"])
            (repo / "local/cache.py").write_text("new ignored data\n")
            self.assertEqual(current["evidence_fingerprint"], collect_repository_evidence(repo)["evidence_fingerprint"])
            self.assertNotIn("ignored-package", generate_context_files(repo)["README.md"])
            tracked.unlink()
            self.assertNotIn("local/module.py", collect_repository_evidence(repo)["fingerprint_files"])

    def test_paged_evidence_requires_the_complete_current_set_to_write(self):
        with tempfile.TemporaryDirectory() as tmp, patch("context.evidence.MAX_FILES", 2):
            parent = Path(tmp)
            repo = parent / "repo"
            repo.mkdir()
            for name in ("a.txt", "b.txt", "entry.py"):
                (repo / name).write_text("source\n")
            summary = collect_repository_evidence(repo)
            self.assertTrue(summary["truncated"])
            self.assertEqual(summary["page_count"], 2)
            self.assertEqual(summary["largest_directories"], {"./": 3})
            pages = [collect_repository_evidence(repo, page=n) for n in (1, 2)]
            self.assertEqual(pages[1]["fingerprint_files"], ["entry.py"])
            self.assertEqual(main(["scan", str(repo), "--force"]), 1)
            path = parent / "analysis.json"
            raw = summary["analysis_template"]
            raw["claims"] = {"core_entry": {"value": "entry.py", "confidence": "high", "evidence": ["entry.py:1"]}}
            receipts = [page["page_fingerprint"] for page in pages]
            for incomplete in ([], receipts[:1], receipts[::-1]):
                raw["page_fingerprints"] = incomplete
                path.write_text(json.dumps(raw))
                self.assertEqual(main(["scan", str(repo), "--analysis", str(path)]), 1)
                self.assertFalse((repo / "README.md").exists())
            raw["page_fingerprints"] = receipts
            path.write_text(json.dumps(raw))
            (repo / "entry.py").write_text("changed since review\n")
            with self.assertRaisesRegex(SemanticAnalysisError, "fingerprint changed"):
                load_semantic_analysis(path, repo)
            summary = collect_repository_evidence(repo)
            raw["evidence_fingerprint"] = summary["evidence_fingerprint"]
            raw["page_fingerprints"][1] = collect_repository_evidence(repo, page=2)["page_fingerprint"]
            path.write_text(json.dumps(raw))
            self.assertEqual(main(["scan", str(repo), "--analysis", str(path)]), 0)
            self.assertTrue((repo / "README.md").is_file())

    def test_parent_tracks_gitlink_and_checkout_without_claiming_nested_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            module = root / "module"
            module.mkdir()

            def git(directory, *args):
                return subprocess.check_output(["git", "-C", str(directory),
                                                "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                                                "-c", "commit.gpgSign=false", *args], text=True).strip()

            git(root, "init", "-q")
            git(module, "init", "-q")
            source = module / "test.py"
            source.write_text("pass\n")
            git(module, "add", "test.py")
            git(module, "commit", "-qm", "initial")
            first = git(module, "rev-parse", "HEAD")
            git(root, "update-index", "--add", "--cacheinfo", f"160000,{first},module")
            before = collect_repository_evidence(root)
            self.assertNotIn("module/test.py", before["fingerprint_files"])
            self.assertEqual(before["submodules"]["module"], {"index_commit": first, "checkout_commit": first})
            source.write_text("pass\npass\n")
            self.assertEqual(before["evidence_fingerprint"], collect_repository_evidence(root)["evidence_fingerprint"])
            git(module, "commit", "-qam", "new checkout")
            second = git(module, "rev-parse", "HEAD")
            changed = collect_repository_evidence(root)
            self.assertEqual(changed["submodules"]["module"], {"index_commit": first, "checkout_commit": second})
            self.assertNotEqual(before["evidence_fingerprint"], changed["evidence_fingerprint"])
            git(root, "update-index", "--cacheinfo", f"160000,{second},module")
            updated = collect_repository_evidence(root)
            self.assertNotEqual(changed["evidence_fingerprint"], updated["evidence_fingerprint"])
            module.rename(root / "unregistered-checkout")
            uninitialized = collect_repository_evidence(root)
            self.assertEqual(uninitialized["submodules"]["module"], {"index_commit": second, "checkout_commit": None})
            self.assertNotEqual(updated["evidence_fingerprint"], uninitialized["evidence_fingerprint"])

    def test_terminal_recommendation_uses_declared_environment_or_build_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            script = repo / "build.sh"
            script.write_text("#!/usr/bin/env bash\n")
            self.assertIn("bash（见", detect_build_bootstrap(repo, "custom", "./build.sh"))
            self.assertIn("建议终端）：Unknown", detect_build_bootstrap(repo, "custom", "make"))
            (repo / "HARNESS.md").write_text(
                "## 编译与启动问题排查\n建议 PowerShell\n## 已确认命令（人工维护）\n适用环境为 Linux、Bash、Python。\n"
            )
            value = detect_build_bootstrap(repo, "custom", "make", "PowerShell")
            self.assertIn("Linux / Bash", value)
            self.assertNotIn("PowerShell", value)

    def test_workspace_sources_and_ci_changes_are_in_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            repo = parent / "repo"
            (repo / "packages/app").mkdir(parents=True)
            (repo / "packages/app/index.ts").write_text("export const version = 1;\n")
            (repo / ".github/workflows").mkdir(parents=True)
            ci = repo / ".github/workflows/ci.yml"
            ci.write_text("run: npm test\n")
            evidence = collect_repository_evidence(repo)
            self.assertIn("packages/app/index.ts", evidence["source_candidates"])
            self.assertIn(".github/workflows/ci.yml", evidence["important_files"])
            path = self.analysis(parent, repo, {"test_command": {
                "value": "npm test", "confidence": "high", "evidence": [".github/workflows/ci.yml:1"],
            }})
            ci.write_text("run: npm run integration\n")
            with self.assertRaisesRegex(SemanticAnalysisError, "fingerprint changed"):
                load_semantic_analysis(path, repo)

    def test_excluded_dependency_and_cache_evidence_is_rejected(self):
        for directory in ("node_modules", ".venv", ".git"):
            with self.subTest(directory=directory), tempfile.TemporaryDirectory() as tmp:
                parent = Path(tmp)
                repo = parent / "repo"
                (repo / directory).mkdir(parents=True)
                (repo / directory / "entry.py").write_text("print('dependency')\n")
                (repo / "app.py").write_text("print('application')\n")
                self.assertEqual(collect_repository_evidence(repo)["file_count"], 1)
                path = self.analysis(parent, repo, {"core_entry": {
                    "value": "entry", "confidence": "high", "evidence": [f"{directory}/entry.py:1"],
                }})
                with self.assertRaisesRegex(SemanticAnalysisError, "not covered by.*snapshot"):
                    load_semantic_analysis(path, repo)

    def test_directory_evidence_requires_an_included_descendant(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            repo = parent / "repo"
            (repo / "src").mkdir(parents=True)
            (repo / "src/main.py").write_text("pass\n")
            (repo / "empty").mkdir()
            path = self.analysis(parent, repo, {"core_entry": {
                "value": "source tree", "confidence": "high", "evidence": ["src"],
            }})
            self.assertEqual(load_semantic_analysis(path, repo).claims["core_entry"], "source tree")
            path = self.analysis(parent, repo, {"core_entry": {
                "value": "empty tree", "confidence": "high", "evidence": ["empty"],
            }})
            with self.assertRaisesRegex(SemanticAnalysisError, "not covered by.*snapshot"):
                load_semantic_analysis(path, repo)

    def test_fingerprint_covers_file_content_after_first_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            path = repo / "large.py"
            path.write_bytes(b"#" * 65536 + b"a\n")
            before = collect_repository_evidence(repo)["evidence_fingerprint"]
            previous = path.stat()
            path.write_bytes(b"#" * 65536 + b"b\n")
            os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))
            self.assertNotEqual(before, collect_repository_evidence(repo)["evidence_fingerprint"])

    def test_unknown_empty_and_low_confidence_do_not_restore_profile_facts(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            repo = parent / "repo"
            repo.mkdir()
            (repo / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
            (repo / "tests").mkdir()
            (repo / "tests/test_main.py").write_text("import unittest\n")
            path = self.analysis(parent, repo, {
                "test_command": {"value": "Unknown", "confidence": "high", "evidence": []},
                "style_rules": {"value": "Unknown", "confidence": "high", "evidence": []},
                "architecture_rules": {"value": "Possible routing layer", "confidence": "low", "evidence": ["main.py:1"]},
                "high_risk_files": {"value": "Unknown", "confidence": "high", "evidence": []},
            }, {"module_interfaces": [], "core_modules": []})
            analysis = load_semantic_analysis(path, repo)
            self.assertEqual(analysis.claim("style_rules", "fallback"), "Unknown")
            self.assertEqual(analysis.claim("architecture_rules", "fallback"), "Unknown")
            self.assertEqual(analysis.claim("logging_rules", "fallback"), "fallback")
            self.assertEqual(analysis.items("core_modules", ["fallback"]), [])
            documents = generate_context_files(repo, analysis)
            self.assertIn("- **test**: `Unknown`", documents["HARNESS.md"])
            self.assertIn("## 2. 命名与风格约束\n\nUnknown", documents["AGENTS.md"])
            self.assertIn("## 3. 架构边界规则\n\nUnknown", documents["AGENTS.md"])
            self.assertIn("## 5. 高风险文件标注\n\nUnknown", documents["AGENTS.md"])
            self.assertNotIn("通过 FastAPI include_router 注册路由", documents["ARCHITECTURE.md"])
            self.assertIn("Possible routing layer", documents["AGENTS.md"])

    def test_missing_analysis_fields_do_not_enable_offline_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)
            repo = parent / "repo"
            repo.mkdir()
            (repo / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n")
            path = self.analysis(parent, repo)
            documents = generate_context_files(repo, load_semantic_analysis(path, repo))
            self.assertIn("## 2. 命名与风格约束\n\nUnknown", documents["AGENTS.md"])
            self.assertNotIn("通过 FastAPI include_router 注册路由", documents["ARCHITECTURE.md"])
            offline = generate_context_files(repo)
            self.assertIn("通过 FastAPI include_router 注册路由", offline["ARCHITECTURE.md"])


if __name__ == "__main__":
    unittest.main()
