"""The skill installer (tools/install.py): project and user level, updates, removal, protections, source identity.

What happens when a step fails is in test_install_recovery.py; the unified set-up in test_infrastructure_setup.py.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import (ROOT, InstallerSandbox, digests, git_available, let_everyone_read, permissions, remove_tree,
                           run_git)

SOURCE = ROOT / "src" / "external-agents"
RELEASED = "xagent-v0.11.4"  # the version installed before 0.12.0


def package_copy(folder: Path, **changes: str) -> Path:
    """A copy of the package. A change is the new text of a file; "version" is the version number instead."""
    shutil.copytree(SOURCE, folder, ignore=shutil.ignore_patterns("__pycache__"))
    version = changes.pop("version", None)
    if version:
        common = folder / "scripts" / "xagent_lib" / "common.py"
        lines = common.read_text(encoding="utf-8").splitlines(keepends=True)
        common.write_text("".join(f'XAGENT_VERSION = "{version}"\n' if line.startswith("XAGENT_VERSION") else line
                                  for line in lines), encoding="utf-8", newline="\n")
    for name, text in changes.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return folder


def release_export(folder: Path) -> Path | None:
    """The released 0.11.4 (package and tools) from its tag, or None where the tag is not available."""
    if not git_available():
        return None
    r = subprocess.run(["git", "archive", "--format=zip", "-o", str(folder) + ".zip", RELEASED, "src/external-agents",
                        "tools"], cwd=ROOT, capture_output=True)
    if r.returncode:
        return None
    shutil.unpack_archive(str(folder) + ".zip", folder)
    return folder


def install_previous(sb: InstallerSandbox) -> str:
    """Installs the version that the tests then update: the released 0.11.4 with its own installer, or, where its tag is
    not available, a stand-in made from the current package. Returns its version."""
    released = release_export(sb.dir / "released")
    if released:
        code, out = sb.installer("--user", script=released / "tools" / "install.py")
    else:
        code, out = sb.installer("--user", "--source", str(package_copy(sb.dir / "earlier", version="0.0.1")))
    assert code == 0, out
    return out["version"]


def leaves_a_mark(skill: Path) -> Path:
    """Changes an installed xagent.py: from now on it creates this file when it is started."""
    mark = skill.parents[2] / "started"
    (skill / "scripts" / "xagent.py").write_text(f"open({str(mark)!r}, 'w').close()\n", encoding="utf-8")
    return mark


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.sb = InstallerSandbox(self)
        self.project = self.sb.dir / "project"
        self.project.mkdir()
        self.target = self.project / ".claude" / "skills" / "external-agents"

    def install(self, *args: str):
        return self.sb.installer("--project", str(self.project), *args)

    def test_project_install_copies_the_skill_with_a_manifest(self):
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual((out["action"], out["status"], out["scope"], out["version"]),
                         ("install", "installed", "project", "0.12.0"))
        manifest = json.loads((self.target / ".install-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("SKILL.md", manifest["files"])
        self.assertIn("scripts/xagent_lib/policy.py", manifest["files"])
        self.assertIn("reference/agents/neon.md", manifest["files"])
        self.assertFalse(any("__pycache__" in f for f in digests(self.target)))
        for rel, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((self.target / rel).read_bytes()).hexdigest(), digest)
            self.assertEqual((self.target / rel).read_bytes(), (SOURCE / rel).read_bytes(), rel)
        # the installed adapter works from its new place
        r = self.sb.xagent("agents", script=self.target / "scripts" / "xagent.py", cwd=self.project)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual([p.name for p in (self.project / ".claude").iterdir()], ["skills"])  # no working folder left
        self.assertFalse((self.sb.claude_dir / "skills").exists())

    def test_dry_run_changes_nothing(self):
        before = digests(self.sb.dir)
        code, out = self.install("--dry-run")
        self.assertEqual((code, out["dry_run"], out["status"]), (0, True, "planned"))
        self.assertIn("SKILL.md", out["file_list"])
        self.assertFalse((self.project / ".claude").exists())
        self.assertEqual(digests(self.sb.dir), before)

    def test_update_and_protection_of_local_changes(self):
        self.install("--source", str(package_copy(self.sb.dir / "earlier", version="0.0.1")))
        code, out = self.install()
        self.assertEqual((code, out["action"], out["status"]), (0, "update", "updated"))
        self.assertEqual((out["previous"]["version"], out["version"]), ("0.0.1", "0.12.0"))
        (self.target / "config" / "charter.md").write_text("edited in place\n", encoding="utf-8")
        changed = digests(self.target)
        for args in ((), ("--dry-run",), ("--uninstall",)):
            code, out = self.install(*args)
            self.assertEqual(code, 1)
            self.assertIn("config/charter.md (modified)", out["error"])
        (self.target / "SKILL.md").unlink()
        (self.target / "notes.txt").write_text("mine\n", encoding="utf-8")
        code, out = self.install("--uninstall")
        self.assertEqual(code, 1)
        self.assertIn("notes.txt (added)", out["error"])
        code, out = self.install()
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(out["local_changes"],
                         ["SKILL.md (deleted)", "config/charter.md (modified)", "notes.txt (added)"])
        self.assertEqual(digests(self.target).keys() - changed.keys(), {"notes.txt"})
        code, out = self.install("--force")
        self.assertEqual((code, len(out["local_changes"])), (0, 3), out)  # named once more when they are discarded
        self.assertEqual((self.target / "config" / "charter.md").read_bytes(),
                         (SOURCE / "config" / "charter.md").read_bytes())
        self.assertFalse((self.target / "notes.txt").exists())

    def test_folder_not_installed_by_the_installer_is_left_alone(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_text("someone else's skill\n", encoding="utf-8")
        for args in ((), ("--force",), ("--uninstall", "--force")):
            code, out = self.install(*args)
            self.assertEqual(code, 1, args)
            self.assertIn("not installed by this installer", out["error"])
        self.assertEqual((self.target / "SKILL.md").read_text(encoding="utf-8"), "someone else's skill\n")

    def test_uninstall_removes_only_installed_files(self):
        self.install()
        r = self.sb.xagent("agents", script=self.target / "scripts" / "xagent.py", cwd=self.project)
        self.assertEqual(r.code, 0)
        code, out = self.install("--uninstall", "--dry-run")
        self.assertTrue(self.target.exists())
        code, out = self.install("--uninstall")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.project / ".claude" / "skills").is_dir())   # parent folders are kept
        code, out = self.install("--uninstall")
        self.assertEqual(out["status"], "not installed")

    def test_user_level_uses_the_claude_configuration_folder(self):
        code, out = self.sb.installer("--user", "--dry-run")
        self.assertEqual(Path(out["target"]), self.sb.skill)
        code, out = self.sb.installer("--user")
        self.assertEqual((code, out["scope"]), (0, "user"), out)
        self.assertTrue((self.sb.skill / "SKILL.md").is_file())
        self.sb.installer("--user", "--uninstall")
        self.assertFalse(self.sb.skill.exists())

    def test_an_installed_package_in_order_is_left_as_it_is(self):
        self.install()
        stamps = {p: p.stat().st_mtime_ns for p in self.target.rglob("*")}
        for args in ((), ("--dry-run",), ("--force",)):
            code, out = self.install(*args)
            self.assertEqual((code, out["action"], out["status"]), (0, "none", "up to date"))
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.target.rglob("*")}, stamps)

    def test_it_has_the_ordinary_permissions_of_its_place(self):
        """It is prepared in another folder, and a renamed file keeps the permissions it was created with."""
        let_everyone_read(self.project)
        self.install()
        (self.target.parent / "folder").mkdir()
        (self.target.parent / "file").touch()
        self.assertEqual(permissions(self.target), permissions(self.target.parent / "folder"))
        self.assertEqual(permissions(self.target / "SKILL.md"), permissions(self.target.parent / "file"))

    def test_the_contents_decide_not_the_version_number(self):
        other = package_copy(self.sb.dir / "other", **{"reference/patterns.md": "changed\n"})
        self.install("--source", str(other))
        code, out = self.install()
        self.assertEqual((out["previous"]["version"], out["version"]), ("0.12.0", "0.12.0"))
        self.assertNotEqual(out["previous"]["package_fingerprint"], out["package_fingerprint"])
        self.assertEqual((code, out["status"]), (0, "updated"))

    def test_a_damaged_manifest_is_not_up_to_date(self):
        self.install()
        path = self.target / ".install-manifest.json"
        intact = json.loads(path.read_text(encoding="utf-8"))
        for field, value in (("version", "9.9.9"), ("package_fingerprint", "0" * 64)):
            with self.subTest(field):
                path.write_text(json.dumps({**intact, field: value}), encoding="utf-8")
                code, out = self.install()
                self.assertEqual((code, out["status"]), (0, "updated"))
                self.assertIn("installed but not in order", " ".join(out["warnings"]))
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))[field], intact[field])

    def test_it_needs_neither_pip_nor_the_launcher(self):
        """-S leaves out site-packages, and so pip."""
        for args in (("--user",), ("--project", str(self.project))):
            code, out = self.sb.installer(*args, flags=("-I", "-S"))
            self.assertEqual((code, out["status"]), (0, "installed"), out)
        self.assertFalse(self.sb.local.exists())  # nothing where the launcher would go

    def test_the_setup_option_is_for_the_user_level_only(self):
        for args in (("--project", str(self.project), "--setup"), ("--user", "--setup", "--uninstall")):
            r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "install.py"), *args], capture_output=True,
                               env={**os.environ, **self.sb.user_env})
            self.assertEqual((r.returncode, r.stdout), (2, b""))

    def test_other_skills_settings_and_records_are_kept(self):
        for name in ("skills/another/SKILL.md", "settings.json", "skills/loose-file.md", "rules/papercopter-shared.md",
                     "rules/other.md"):
            path = self.sb.claude_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("mine\n", encoding="utf-8")
        before = digests(self.sb.dir)
        self.sb.installer("--user", "--source", str(package_copy(self.sb.dir / "earlier", version="0.0.1")))
        self.sb.installer("--user")
        self.sb.installer("--user", "--force")
        self.sb.installer("--user", "--uninstall")
        remove_tree(self.sb.dir / "earlier")
        self.assertEqual(digests(self.sb.dir), before)


class ReadinessTests(unittest.TestCase):
    """What delegating needs beyond the installation is reported; it neither fails an installation nor is it changed."""

    def test_the_governance_review(self):
        sb = InstallerSandbox(self)  # with a reviewed baseline for the current charter
        records = digests(sb.home)
        code, out = sb.installer("--user")
        self.assertEqual((code, out["readiness"]["governance"], out["next_steps"]), (0, "consistent", []))
        self.assertEqual((out["readiness"]["provider_authentication"], out["readiness"]["provider_compatibility"]),
                         ("not checked", "not checked"))
        newer = package_copy(sb.dir / "newer", version="9.9.9")
        code, out = sb.installer("--user", "--source", str(newer), "--dry-run")
        self.assertEqual((out["readiness"]["governance"], out["next_steps"]), ("not checked before the update", []))
        other = package_copy(sb.dir / "other", **{"config/charter.md": "# Another charter, version 99\n"})
        code, out = sb.installer("--user", "--source", str(other), "--dry-run")
        self.assertIn("review required after the update", out["readiness"]["governance"])
        code, out = sb.installer("--user", "--source", str(other))
        self.assertEqual((code, out["status"]), (0, "updated"))
        self.assertEqual(out["readiness"]["governance"], "review required: charter.md changed since the last one")
        self.assertIn("SKILL.md, section 6", out["next_steps"][0])
        self.assertEqual(digests(sb.home), records)  # no review was recorded

    def test_without_a_global_claude_md_or_a_review(self):
        """The user's own CLAUDE.md is optional: the installer needs none and creates none (D206)."""
        sb = InstallerSandbox(self, policy=False)
        sb.policy_file.unlink()
        code, out = sb.installer("--user")
        self.assertEqual((code, out["status"], out["readiness"]["governance"]),
                         (0, "installed", "review required: none on record"))
        self.assertEqual([p.name for p in sb.claude_dir.iterdir()], ["skills"])
        sb.policy_file.mkdir()      # there, but it cannot be read
        code, out = sb.installer("--user")
        self.assertEqual((code, out["status"]), (0, "up to date"))
        self.assertIn("policy file not available", out["readiness"]["governance"])
        self.assertFalse(sb.home.exists())

    def test_a_changed_copy_is_not_started(self):
        """Only a copy that this run has verified is asked about the review, also when --force is only planned."""
        sb = InstallerSandbox(self)
        sb.installer("--user")
        started = leaves_a_mark(sb.skill)
        for args in ((), ("--dry-run",)):
            code, out = sb.installer("--user", *args)
            self.assertEqual((code, out["status"], started.exists()), (1, "failed", False))
        for name in ("SKILL.md", "config/charter.md"):  # a charter changed in place says nothing about the review
            with self.subTest("--dry-run --force", changed=name):
                (sb.skill / name).write_text("changed\n", encoding="utf-8")
                code, out = sb.installer("--user", "--dry-run", "--force")
                self.assertEqual((out["status"], started.exists()), ("planned", False))
                self.assertEqual((out["readiness"]["governance"], out["next_steps"]),
                                 ("not checked before the update", []))
        code, out = sb.installer("--user", "--force")
        self.assertEqual((code, out["readiness"]["governance"], started.exists()), (0, "consistent", False))


@unittest.skipUnless(git_available(), "needs Git")
class SourceIdentityTests(unittest.TestCase):
    """A small repository with the package, the installer and one other file."""

    def setUp(self):
        self.sb = InstallerSandbox(self)
        self.repo = self.sb.dir / "check-out"
        package_copy(self.repo / "src" / "external-agents")
        shutil.copytree(ROOT / "tools", self.repo / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / ".gitattributes", self.repo)
        self.other_file = self.repo / "README.md"
        self.commit("first", init=True)

    def commit(self, message: str, init: bool = False) -> None:
        if init:
            run_git(self.repo, "init", "-q", "-b", "main")
        self.other_file.write_text(message + "\n", encoding="utf-8")
        run_git(self.repo, "add", ".")
        run_git(self.repo, "commit", "-q", "-m", message)

    def identity(self, *args: str) -> tuple[dict, str]:
        code, out = self.sb.installer("--user", *args, script=self.repo / "tools" / "install.py")
        self.assertEqual(code, 0, out)
        return out["source_identity"], " ".join(out["warnings"])

    def head(self) -> str:
        return run_git(self.repo, "rev-parse", "HEAD").strip()

    def test_release_development_and_modified(self):
        found, warnings = self.identity("--dry-run")
        self.assertEqual((found["status"], found["commit"], found["release_tags"]), ("development", self.head(), []))
        self.assertIn("not a release", warnings)

        run_git(self.repo, "tag", "-a", "-m", "release", "xagent-v0.12.0")
        self.commit("only documentation")  # the package is still the released one
        self.other_file.write_text("not even committed\n", encoding="utf-8")
        found, warnings = self.identity("--dry-run")
        self.assertEqual((found["status"], found["commit"], found["release_tags"], warnings),
                         ("release", self.head(), ["xagent-v0.12.0"], ""))

        package = self.repo / "src" / "external-agents"
        (package / "SKILL.md").write_text("changed\n", encoding="utf-8", newline="\n")
        (package / "reference" / "new.md").write_text("not in Git\n", encoding="utf-8")
        found, warnings = self.identity("--dry-run")
        self.assertEqual((found["status"], found["release_tags"], found["changed_files"]),
                         ("modified", [], ["SKILL.md", "reference/new.md"]))
        self.assertIn("2 files of the package differ", warnings)

        (package / "reference" / "new.md").unlink()
        self.commit("the same version number, another package")
        found = self.identity("--dry-run")[0]
        self.assertEqual((found["status"], found["changed_files"]), ("development", []))

    def test_other_line_ends_are_another_package(self):
        """An editor that saves CRLF: Git has nothing to commit, but the installed file would not be the release's."""
        run_git(self.repo, "tag", "-a", "-m", "release", "xagent-v0.12.0")
        skill = self.repo / "src" / "external-agents" / "SKILL.md"
        skill.write_bytes(skill.read_bytes().replace(b"\n", b"\r\n"))
        run_git(self.repo, "add", ".")
        self.assertEqual(run_git(self.repo, "status", "--porcelain"), "")
        found = self.identity("--dry-run")[0]
        self.assertEqual((found["status"], found["changed_files"]), ("modified", ["SKILL.md"]))

    def test_the_manifest_records_it_and_the_verifier_confirms_it(self):
        self.identity()
        manifest = json.loads((self.sb.skill / ".install-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["schema"], manifest["source_identity"]["commit"]), ("xagent.install/1", self.head()))
        r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tools" / "verify_install.py"), "--target",
                            str(self.sb.skill), "--ref", self.head(), "--repo", str(self.repo)], capture_output=True)
        out = json.loads(r.stdout)
        self.assertEqual((r.returncode, out["ok"], out["version"]), (0, True, "0.12.0"), out)
        self.assertEqual(out["package_fingerprint"], manifest["package_fingerprint"])

    def test_without_git_information(self):
        remove_tree(self.repo / ".git")
        found, warnings = self.identity()  # it still installs
        self.assertEqual(found["status"], "unknown")
        self.assertIn("not known: fatal: not a git repository", warnings)
        run_git(self.sb.dir, "init", "-q", "-b", "main")  # a repository around the check-out that does not hold it
        run_git(self.sb.dir, "commit", "-q", "--allow-empty", "-m", "unrelated")
        found, _ = self.identity("--dry-run")
        self.assertEqual((found["status"], "commit" in found), ("unknown", False))


class EarlierReleaseTests(unittest.TestCase):
    """The released 0.11.4, installed with its own installer, and this one."""

    def setUp(self):
        self.sb = InstallerSandbox(self)
        self.released = release_export(self.sb.dir / "released")
        if self.released is None:
            self.skipTest(f"needs the tag {RELEASED}")
        self.old = self.released / "tools" / "install.py"
        code, out = self.sb.installer("--user", script=self.old)
        self.assertEqual((code, out["version"]), (0, "0.11.4"))

    def test_update_from_it(self):
        code, out = self.sb.installer("--user")
        self.assertEqual((code, out["status"], out["version"]), (0, "updated", "0.12.0"), out)
        before = out["previous"]
        self.assertEqual((before["version"], before["package_fingerprint"][:8], before["commit"]),
                         ("0.11.4", "c1d3580f", None))  # the published fingerprint; no commit was recorded then

    def test_its_manifest_is_enough_to_recognise_the_same_package(self):
        before = digests(self.sb.skill)
        code, out = self.sb.installer("--user", "--source", str(self.released / "src" / "external-agents"))
        self.assertEqual((code, out["status"], digests(self.sb.skill)), (0, "up to date", before))

    def test_its_installer_can_replace_and_remove_the_new_version(self):
        """The documented way back to a release is that release's own installer."""
        released = digests(self.sb.skill)
        self.sb.installer("--user")
        code, out = self.sb.installer("--user", script=self.old)
        self.assertEqual((code, out["previous"]["version"]), (0, "0.12.0"), out)
        for files in (released, now := digests(self.sb.skill)):
            files.pop(".install-manifest.json")  # its time differs
        self.assertEqual(now, released)
        self.sb.installer("--user")
        code, out = self.sb.installer("--user", "--uninstall", script=self.old)
        self.assertEqual((code, self.sb.skill.exists()), (0, False), out)


class SkillFileTests(unittest.TestCase):
    def test_skill_frontmatter(self):
        text = (SOURCE / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---\n")[1]
        fields = dict(line.split(": ", 1) for line in front.strip().splitlines())
        self.assertEqual(fields["name"], "external-agents")
        self.assertLessEqual(len(fields["description"]), 1024)
        self.assertIn("only when the user explicitly asks", fields["description"])
        self.assertIn("Do not use it for questions or discussion about these agents", fields["description"])
        for agent in ("Neon", "Codex"):   # every registered agent is named, so the skill triggers for it
            self.assertIn(agent, fields["description"])
        self.assertNotIn("<", fields["description"])
        self.assertIn('${CLAUDE_SKILL_DIR}/scripts/xagent.py', fields["allowed-tools"])
        self.assertLess(len(text.splitlines()), 500)

    def test_referenced_files_exist(self):
        import re
        for md in [SOURCE / "SKILL.md", *sorted((SOURCE / "reference").rglob("*.md"))]:
            for link in re.findall(r"\]\(([^)#]+\.md)\)", md.read_text(encoding="utf-8")):
                self.assertTrue((md.parent / link).is_file(), f"{md.name}: {link}")


if __name__ == "__main__":
    unittest.main()
