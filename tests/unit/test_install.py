"""The skill installer (tools/install.py): project and user level, updates, removal, safety."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import ROOT, Sandbox

INSTALLER = ROOT / "tools" / "install.py"
SOURCE = ROOT / "src" / "external-agents"


def install(sb: Sandbox, *args: str, env: dict | None = None):
    full_env = dict(os.environ)
    full_env["CLAUDE_CONFIG_DIR"] = str(sb.claude_dir)
    full_env.update(env or {})
    r = subprocess.run([sys.executable, "-I", str(INSTALLER), *args], capture_output=True, env=full_env, timeout=60)
    return r.returncode, json.loads(r.stdout.decode("utf-8"))


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self)
        self.project = self.sb.dir / "project"
        self.project.mkdir()
        self.target = self.project / ".claude" / "skills" / "external-agents"

    def test_project_install_copies_the_skill_with_a_manifest(self):
        code, out = install(self.sb, "--project", str(self.project))
        self.assertEqual(code, 0, out)
        self.assertEqual((out["action"], out["version"]), ("install", "0.11.3"))
        manifest = json.loads((self.target / ".install-manifest.json").read_text(encoding="utf-8"))
        self.assertIn("SKILL.md", manifest["files"])
        self.assertIn("scripts/xagent_lib/policy.py", manifest["files"])
        self.assertIn("reference/agents/neon.md", manifest["files"])
        self.assertFalse(any("__pycache__" in f for f in manifest["files"]))
        for rel, digest in manifest["files"].items():
            self.assertEqual(hashlib.sha256((self.target / rel).read_bytes()).hexdigest(), digest)
            self.assertEqual((self.target / rel).read_bytes(), (SOURCE / rel).read_bytes(), rel)
        # the installed adapter works from its new place
        r = self.sb.xagent("agents", script=self.target / "scripts" / "xagent.py")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)

    def test_dry_run_changes_nothing(self):
        code, out = install(self.sb, "--project", str(self.project), "--dry-run")
        self.assertEqual((code, out["dry_run"]), (0, True))
        self.assertIn("SKILL.md", out["file_list"])
        self.assertFalse((self.project / ".claude").exists())

    def test_update_and_protection_of_local_changes(self):
        install(self.sb, "--project", str(self.project))
        code, out = install(self.sb, "--project", str(self.project))
        self.assertEqual((code, out["action"]), (0, "update"))
        (self.target / "config" / "charter.md").write_text("edited in place\n", encoding="utf-8")
        code, out = install(self.sb, "--project", str(self.project))
        self.assertEqual(code, 1)
        self.assertIn("config/charter.md (modified)", out["error"])
        (self.target / "notes.txt").write_text("mine\n", encoding="utf-8")
        code, out = install(self.sb, "--project", str(self.project), "--uninstall")
        self.assertEqual(code, 1)
        self.assertIn("notes.txt (added)", out["error"])
        code, out = install(self.sb, "--project", str(self.project), "--force")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.target / "config" / "charter.md").read_bytes(),
                         (SOURCE / "config" / "charter.md").read_bytes())
        self.assertFalse((self.target / "notes.txt").exists())

    def test_folder_not_installed_by_the_installer_is_left_alone(self):
        self.target.mkdir(parents=True)
        (self.target / "SKILL.md").write_text("someone else's skill\n", encoding="utf-8")
        for args in ((), ("--force",), ("--uninstall", "--force")):
            code, out = install(self.sb, "--project", str(self.project), *args)
            self.assertEqual(code, 1, args)
            self.assertIn("not installed by this installer", out["error"])
        self.assertEqual((self.target / "SKILL.md").read_text(encoding="utf-8"), "someone else's skill\n")

    def test_uninstall_removes_only_installed_files(self):
        install(self.sb, "--project", str(self.project))
        r = self.sb.xagent("agents", script=self.target / "scripts" / "xagent.py")
        self.assertEqual(r.code, 0)
        code, out = install(self.sb, "--project", str(self.project), "--uninstall", "--dry-run")
        self.assertTrue(self.target.exists())
        code, out = install(self.sb, "--project", str(self.project), "--uninstall")
        self.assertEqual(code, 0, out)
        self.assertFalse(self.target.exists())
        self.assertTrue((self.project / ".claude" / "skills").is_dir())   # parent folders are kept
        code, out = install(self.sb, "--project", str(self.project), "--uninstall")
        self.assertEqual(out["status"], "not installed")

    def test_user_level_uses_the_claude_configuration_folder(self):
        code, out = install(self.sb, "--user", "--dry-run")
        self.assertEqual(Path(out["target"]), self.sb.claude_dir / "skills" / "external-agents")
        code, out = install(self.sb, "--user")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.sb.claude_dir / "skills" / "external-agents" / "SKILL.md").is_file())
        install(self.sb, "--user", "--uninstall")
        self.assertFalse((self.sb.claude_dir / "skills" / "external-agents").exists())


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
