import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from install import (
    PLANNING_REFERENCE_FILES,
    PLANNING_TEMPLATE_FILES,
    SKILL_SOURCES,
    install_bundle_to_root,
)
import release
import install


class InstallBundleTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "POSIX shell wrappers")
    def test_shell_wrappers_are_executable(self) -> None:
        root = Path(__file__).resolve().parents[1]
        for wrapper in ("install.sh", "release.sh"):
            self.assertTrue(os.access(root / wrapper, os.X_OK), wrapper)
        version = subprocess.check_output(["./install.sh", "--version"], cwd=root, text=True)
        self.assertEqual(version.strip(), f"dev-harness {install.VERSION}")

    def test_selected_install_does_not_require_or_replace_unrelated_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            other = root / "skills/dev-harness-commands/local.txt"
            other.parent.mkdir(parents=True)
            other.write_bytes(b"local")
            previous = root / "skills/dev-harness-retro/obsolete"
            previous.parent.mkdir()
            previous.write_bytes(b"old")
            with patch.dict(SKILL_SOURCES, {"dev-harness-commands": root / "missing"}):
                install_bundle_to_root(root, ["dev-harness-retro"])
            self.assertTrue((root / "skills/dev-harness-retro/SKILL.md").is_file())
            self.assertFalse(previous.exists())
            self.assertEqual(other.read_bytes(), b"local")

    def test_failed_dependency_copy_keeps_both_previous_installations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            selected = ["dev-harness-auto-fix", "dev-harness-git-workflow"]
            for name in selected:
                previous = root / "skills" / name
                previous.mkdir(parents=True)
                (previous / "old").write_bytes(b"previous")
            copy = shutil.copy2

            def fail_dependency(source, target):
                if source.parent == install.GIT_WORKFLOW_TEMPLATE_DIR:
                    raise OSError("dependency copy failed")
                return copy(source, target)

            with patch.object(install.shutil, "copy2", side_effect=fail_dependency):
                with self.assertRaisesRegex(OSError, "dependency copy failed"):
                    install_bundle_to_root(root, selected[:1])
            self.assertEqual({path.name for path in (root / "skills").iterdir()}, set(selected))
            for name in selected:
                self.assertEqual((root / "skills" / name / "old").read_bytes(), b"previous")

    def test_failed_install_switch_restores_old_and_removes_new_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skills = root / "skills"
            selected = ["dev-harness-retro", "dev-harness-auto-fix", "dev-harness-git-workflow"]
            for name in selected[1:]:
                (skills / name).mkdir(parents=True)
                (skills / name / "old").write_bytes(b"previous")
            replace = os.replace

            def fail_last(source, target):
                if target == skills / selected[-1] and (source / "SKILL.md").is_file():
                    raise OSError("cannot publish dependency")
                replace(source, target)

            with patch.object(install.os, "replace", side_effect=fail_last):
                with self.assertRaisesRegex(OSError, "cannot publish dependency"):
                    install_bundle_to_root(root, selected[:2])
            self.assertEqual({path.name for path in skills.iterdir()}, set(selected[1:]))
            for name in selected[1:]:
                self.assertEqual((skills / name / "old").read_bytes(), b"previous")

    def test_failed_rollback_reports_and_keeps_the_only_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / "skills/dev-harness-retro"
            current.mkdir(parents=True)
            (current / "old").write_bytes(b"previous")
            replace = os.replace

            def refuse_target(source, target):
                if target == current:
                    raise PermissionError("destination unavailable")
                replace(source, target)

            with patch.object(install.os, "replace", side_effect=refuse_target):
                with self.assertRaisesRegex(OSError, "Rollback incomplete") as failure:
                    install_bundle_to_root(root, [current.name])
            [saved] = root.rglob("old")
            self.assertEqual(saved.read_bytes(), b"previous")
            self.assertIn(str(saved.relative_to(current.parent).parts[0]), str(failure.exception))

    def test_export_rejects_symlink_without_changing_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kept = root / "kept"
            kept.mkdir()
            (kept / "old").write_bytes(b"previous")
            try:
                (root / "bundle").symlink_to(kept, target_is_directory=True)
            except OSError as error:
                self.skipTest(f"Cannot create directory link: {error}")
            with self.assertRaises(OSError):
                install.export_bundle(root, ["dev-harness-retro"])
            self.assertTrue((root / "bundle").is_symlink())
            self.assertEqual((kept / "old").read_bytes(), b"previous")
            self.assertEqual({p.name for p in root.iterdir()}, {"bundle", "kept"})

    def test_failed_release_keeps_bundle_and_archive_together(self) -> None:
        for phase in ("export", "zip", "validation", "publish"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as tmp:
                dist = Path(tmp)
                previous = dist / "bundle/old"
                previous.parent.mkdir()
                previous.write_bytes(b"previous")
                archive = dist / f"dev-harness-v{install.VERSION}.zip"
                archive.write_bytes(b"previous zip")
                replace = os.replace

                def fail_archive(source, target):
                    if target == archive and source.read_bytes() != b"previous zip":
                        raise OSError("publish")
                    replace(source, target)

                failure = {
                    "export": patch.object(install, "export_bundle", side_effect=OSError("export")),
                    "zip": patch.object(zipfile.ZipFile, "write", side_effect=OSError("zip")),
                    "validation": patch.object(zipfile.ZipFile, "testzip", return_value="validation"),
                    "publish": patch.object(install.os, "replace", side_effect=fail_archive),
                }[phase]
                with patch.object(release, "DIST_DIR", dist), failure:
                    with self.assertRaisesRegex((OSError, zipfile.BadZipFile), phase):
                        release.main()
                self.assertEqual(previous.read_bytes(), b"previous")
                self.assertEqual(archive.read_bytes(), b"previous zip")
                self.assertEqual({p.name for p in dist.iterdir()}, {"bundle", archive.name})

    def test_failed_export_preserves_previous_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "out"
            previous = out_dir / "bundle" / "skills" / "previous" / "SKILL.md"
            previous.parent.mkdir(parents=True)
            previous.write_text("previous working artifact\n", encoding="utf-8")

            with patch.dict(
                install.SKILL_SOURCES,
                {"dev-harness-commands": root / "missing" / "SKILL.md"},
            ):
                with self.assertRaises(FileNotFoundError):
                    install.export_bundle(out_dir)

            self.assertEqual(
                previous.read_text(encoding="utf-8"), "previous working artifact\n"
            )

    def test_full_install_contains_every_registered_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_root = Path(tmp) / "bundle"

            install_bundle_to_root(bundle_root)

            installed = {path.name for path in (bundle_root / "skills").iterdir() if path.is_dir()}
            self.assertEqual(installed, set(SKILL_SOURCES))

    def test_installer_does_not_create_or_inject_lessons_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_root = Path(tmp) / "bundle"
            bundle_root.mkdir()
            agents = bundle_root / "AGENTS.md"
            agents.write_text("# Existing agent rules\n", encoding="utf-8")

            install_bundle_to_root(bundle_root, ["dev-harness-retro"])

            self.assertEqual(agents.read_text(encoding="utf-8"), "# Existing agent rules\n")
            self.assertFalse((bundle_root / "LESSONS.md").exists())

    def test_english_usage_references_survive_install_and_export(self) -> None:
        resources = {
            "dev-harness-commands": ("commands", ("platform-command-mapping", "windows-shell")),
            "dev-harness-planning": ("planning", ("legacy-migration", "runtime-handoff")),
            "dev-harness-docs": ("dev-harness-docs", ("information-architecture", "capability-maintenance")),
            "dev-harness-git-workflow": ("git-workflow", ("default-contract",)),
            "dev-harness-codebase-audit": ("codebase-audit", ("workflow", "partitioning", "finding-contract", "cross-module-review", "runtime-interface")),
        }
        source_root = Path(__file__).resolve().parents[1]
        for operation in (install.install_bundle_to_root, install.export_bundle):
            with self.subTest(operation=operation.__name__), tempfile.TemporaryDirectory() as tmp:
                bundle = operation(Path(tmp) / "bundle-root")
                for skill, (directory, names) in resources.items():
                    for name in names:
                        relative = f"references/{name}.en.md"
                        self.assertEqual(
                            (bundle / "skills" / skill / relative).read_bytes(),
                            (source_root / directory / relative).read_bytes(),
                            f"English reference missing or changed: {skill}/{relative}",
                        )

    def test_installed_context_templates_are_skill_local(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-context"])
            skill_root = bundle_root / "skills" / "dev-harness-context"

            self.assertTrue((skill_root / "templates" / "README.template.md").exists())
            self.assertTrue((skill_root / "templates" / "AGENTS.template.md").exists())
            self.assertFalse((skill_root / "templates" / "context").exists())
            self.assertTrue((skill_root / "references" / "platform-enhancements.md").exists())

    def test_installed_commands_includes_progressive_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_root = Path(tmp) / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-commands"])
            skill_root = bundle_root / "skills" / "dev-harness-commands"

            self.assertTrue((skill_root / "references" / "platform-command-mapping.md").exists())
            self.assertTrue((skill_root / "references" / "windows-shell.md").exists())

    def test_installed_planning_skill_includes_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-planning"])
            skill_root = bundle_root / "skills" / "dev-harness-planning"

            self.assertTrue((skill_root / "SKILL.md").exists())
            for template_name in PLANNING_TEMPLATE_FILES:
                self.assertTrue(
                    (skill_root / "templates" / template_name).exists(),
                    template_name,
                )
            for reference_name in PLANNING_REFERENCE_FILES:
                self.assertTrue(
                    (skill_root / "references" / reference_name).exists(),
                    reference_name,
                )
            compatibility_redirect = (
                skill_root / "templates" / "TaskDetails.template.md"
            ).read_text(encoding="utf-8")
            self.assertIn("[Dashboard.md](Dashboard.md)", compatibility_redirect)
            self.assertNotIn("tasks/{任务编号}.md", compatibility_redirect)

    def test_planning_runtime_handoff_is_delivered_and_linked(self) -> None:
        source = Path(__file__).resolve().parents[1] / "planning/references/runtime-handoff.md"
        for operation in (install.install_bundle_to_root, install.export_bundle):
            with self.subTest(operation=operation.__name__), tempfile.TemporaryDirectory() as tmp:
                bundle = operation(Path(tmp) / "bundle-root", ["dev-harness-planning"])
                skill = bundle / "skills/dev-harness-planning"
                plan = Path(tmp) / "plan"
                plan.mkdir()
                (plan / "Dashboard.md").write_text(
                    "## 活跃任务\n|任务|状态|详情|\n|---|---|---|\n", encoding="utf-8"
                )
                result = subprocess.run(
                    [sys.executable, str(skill / "check_plan.py"), str(plan)],
                    cwd=tmp, capture_output=True, text=True,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn(
                    "](references/runtime-handoff.md)",
                    (skill / "SKILL.md").read_text(encoding="utf-8"),
                )
                reference = skill / "references/runtime-handoff.md"
                self.assertTrue(reference.is_file(), "Planning links to an undelivered Runtime reference")
                self.assertEqual(reference.read_bytes(), source.read_bytes())

    def test_installed_docs_skill_is_self_contained(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-docs"])
            skill_root = bundle_root / "skills" / "dev-harness-docs"

            self.assertTrue((skill_root / "SKILL.md").exists())
            self.assertTrue((skill_root / "references" / "information-architecture.md").exists())
            self.assertTrue((skill_root / "references" / "capability-maintenance.md").exists())
            self.assertTrue((skill_root / "assets" / "capabilities.template.md").exists())
            self.assertTrue((skill_root / "assets" / "docs-index.template.md").exists())
            self.assertTrue((skill_root / "assets" / "documentation-rules.template.md").exists())
            self.assertTrue((skill_root / "assets" / "nav.template.md").exists())
            self.assertTrue((skill_root / "agents" / "openai.yaml").exists())
            agent_metadata = (skill_root / "agents" / "openai.yaml").read_text(encoding="utf-8")
            self.assertIn('display_name: "dev-harness-docs"', agent_metadata)

    def test_installed_git_workflow_includes_default_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-git-workflow"])
            skill_root = bundle_root / "skills" / "dev-harness-git-workflow"

            self.assertTrue((skill_root / "templates" / "GIT_WORKFLOW.template.md").exists())
            self.assertTrue((skill_root / "templates" / "CHANGELOG.template.md").exists())
            self.assertTrue((skill_root / "references" / "default-contract.md").exists())

    def test_installed_codebase_audit_is_self_contained_and_brings_context_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_root = Path(tmp) / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-codebase-audit"])
            skill_root = bundle_root / "skills" / "dev-harness-codebase-audit"

            self.assertTrue((bundle_root / "skills" / "dev-harness-context" / "SKILL.md").exists())
            self.assertTrue((skill_root / "SKILL.md").exists())
            self.assertTrue((skill_root / "runtime.py").exists())
            for file_name in (
                "workflow.md",
                "partitioning.md",
                "finding-contract.md",
                "cross-module-review.md",
            ):
                self.assertTrue((skill_root / "references" / file_name).exists(), file_name)
            for file_name in (
                "Dashboard.template.md",
                "Findings.template.md",
                "AuditTask.template.md",
                "AuditResult.template.md",
                "Report.template.md",
            ):
                self.assertTrue((skill_root / "templates" / file_name).exists(), file_name)

    def test_installed_auto_fix_includes_runtime_and_all_references(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle_root = Path(tmp) / "bundle"

            install_bundle_to_root(bundle_root, ["dev-harness-auto-fix"])
            skill_root = bundle_root / "skills" / "dev-harness-auto-fix"
            refs = skill_root / "references" / "bugfix-flow"

            self.assertTrue((skill_root / "runtime.py").exists())
            for file_name in ("repro.md", "triage.md", "regression.md", "verify.md"):
                self.assertTrue((refs / file_name).exists(), file_name)

    def test_installed_context_launcher_can_scan_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"
            repo_root = root / "demo-repo"
            repo_root.mkdir()
            (repo_root / "package.json").write_text('{"name":"demo-repo"}', encoding="utf-8")

            install_bundle_to_root(bundle_root, ["dev-harness-context"])
            launcher = bundle_root / "skills" / "dev-harness-context" / "dev-harness-context"

            result = subprocess.run(
                [sys.executable, str(launcher), "scan", str(repo_root)],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((repo_root / "HARNESS.md").exists())

            evidence = subprocess.run(
                [sys.executable, str(launcher), "evidence", str(repo_root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(evidence.returncode, 0, evidence.stderr)
            self.assertIn("evidence_fingerprint", evidence.stdout)
            self.assertTrue((bundle_root / "skills" / "dev-harness-context" / "lib" / "context" / "semantic.py").exists())

            evidence_payload = json.loads(evidence.stdout)
            analysis_path = root / "analysis.json"
            analysis_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "evidence_fingerprint": evidence_payload["evidence_fingerprint"],
                        "claims": {
                            "project_type": {
                                "value": "CustomFramework",
                                "confidence": "high",
                                "evidence": ["package.json"],
                            }
                        },
                        "lists": {},
                    }
                ),
                encoding="utf-8",
            )
            refresh = subprocess.run(
                [
                    sys.executable,
                    str(launcher),
                    "refresh",
                    str(repo_root),
                    "--analysis",
                    str(analysis_path),
                    "--force",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(refresh.returncode, 0, refresh.stderr)
            self.assertIn("CustomFramework", (repo_root / "HARNESS.md").read_text(encoding="utf-8"))

    def test_installed_context_launcher_can_refresh_managed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_root = root / "bundle"
            repo_root = root / "demo-repo"
            repo_root.mkdir()
            (repo_root / "package.json").write_text('{"name":"demo-repo"}', encoding="utf-8")

            install_bundle_to_root(bundle_root, ["dev-harness-context"])
            skill_root = bundle_root / "skills" / "dev-harness-context"
            launcher = skill_root / "dev-harness-context"
            scan = subprocess.run(
                [sys.executable, str(launcher), "scan", str(repo_root)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(scan.returncode, 0, scan.stderr)
            agents_path = repo_root / "AGENTS.md"
            agents_path.write_text(
                agents_path.read_text(encoding="utf-8") + "\n团队自定义约束\n",
                encoding="utf-8",
            )
            (repo_root / "CMakeLists.txt").write_text("project(Demo)\n", encoding="utf-8")

            refresh = subprocess.run(
                [sys.executable, str(launcher), "refresh", str(repo_root), "--force"],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(refresh.returncode, 0, refresh.stderr)
            self.assertIn("团队自定义约束", agents_path.read_text(encoding="utf-8"))
            self.assertTrue((skill_root / "lib" / "context" / "managed.py").exists())

    def test_release_archive_contains_ready_to_use_skills_without_source_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dist_dir = root / "dist"
            extracted = root / "extracted"
            install_root = root / "installed"

            with patch.object(release, "DIST_DIR", dist_dir):
                release.main()

            archive = dist_dir / f"dev-harness-v{release.VERSION_FILE.read_text(encoding='utf-8').strip()}.zip"
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
                self.assertEqual(
                    {name.split("/")[0] for name in names},
                    {"skills", "README.md", "README.en.md", "VERSION", "CHANGELOG.md", "CHANGELOG.en.md"},
                )
                exported_skills = {
                    path.relative_to(dist_dir / "bundle").as_posix(): path
                    for path in (dist_dir / "bundle" / "skills").rglob("*")
                    if path.is_file()
                }
                self.assertEqual(
                    {name for name in names if name.startswith("skills/")},
                    set(exported_skills),
                )
                for name, path in exported_skills.items():
                    self.assertEqual(zf.read(name), path.read_bytes(), name)
                self.assertIn("skills/dev-harness-codebase-audit/runtime.py", names)
                self.assertIn("skills/dev-harness-codebase-audit/render.py", names)
                self.assertIn("skills/dev-harness-auto-fix/runtime.py", names)
                self.assertIn("skills/dev-harness-planning/check_plan.py", names)
                self.assertIn(
                    "skills/dev-harness-planning/templates/Task.template.md", names
                )
                self.assertIn(
                    "skills/dev-harness-planning/references/legacy-migration.md", names
                )
                self.assertIn(
                    "skills/dev-harness-planning/references/runtime-handoff.md", names
                )
                self.assertIn(
                    "skills/dev-harness-docs/assets/capabilities.template.md", names
                )
                self.assertIn(
                    "skills/dev-harness-docs/references/capability-maintenance.md", names
                )
                version = zf.read("VERSION").decode().strip()
                for readme_name in ("README.md", "README.en.md"):
                    with self.subTest(readme=readme_name):
                        readme = zf.read(readme_name).decode("utf-8")
                        self.assertIn(version, readme)
                        other_readme = (
                            "README.en.md" if readme_name == "README.md" else "README.md"
                        )
                        targets = re.findall(r"\[[^\]]+\]\(([^)]+)\)", readme)
                        self.assertIn(other_readme, targets)
                        for target in targets:
                            self.assertIn(target, names, f"Broken archive link in {readme_name}")
                for skill in SKILL_SOURCES:
                    self.assertIn(
                        f"bundle_version: {version}",
                        zf.read(f"skills/{skill}/SKILL.md").decode(),
                    )
                zf.extractall(extracted)

            # Install by copying the delivered skills; run from an unrelated directory
            # in isolated Python mode so the checkout cannot supply missing modules.
            shutil.copytree(extracted / "skills", install_root / "skills")
            repo_root = root / "demo-repo"
            repo_root.mkdir()
            (repo_root / "package.json").write_text('{"name":"demo-repo"}', encoding="utf-8")
            launcher = install_root / "skills" / "dev-harness-context" / "dev-harness-context"
            result = subprocess.run(
                [sys.executable, "-I", str(launcher), "scan", str(repo_root)],
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((repo_root / "HARNESS.md").exists())
            for rel, args in (
                ("dev-harness-planning/check_history.py", ["--help"]),
                ("dev-harness-docs/retention.py", ["--help"]),
                ("dev-harness-codebase-audit/runtime.py", ["handoff", "--help"]),
            ):
                with self.subTest(entry=rel):
                    proc = subprocess.run([sys.executable, "-I", str(install_root / "skills" / rel), *args],
                                          cwd=root, capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((install_root / "skills/dev-harness-codebase-audit/handoff.py").is_file())
            for skill in ("dev-harness-auto-fix", "dev-harness-codebase-audit"):
                with self.subTest(skill=skill):
                    runtime = install_root / "skills" / skill / "runtime.py"
                    result = subprocess.run(
                        [sys.executable, "-I", str(runtime), "--help"],
                        cwd=root,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
