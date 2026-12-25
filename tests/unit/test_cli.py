"""Input validation, registry policy and command construction (dry runs)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import ROOT, SCRIPTS, Sandbox


def same_path(a, b) -> bool:
    return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))


class ValidationTests(unittest.TestCase):
    def test_unknown_agent_is_refused(self):
        sb = Sandbox(self, git=False)
        r = sb.xagent("run", "codex", "--brief-file", str(sb.brief("x")))
        self.assertEqual(r.code, 3)
        self.assertEqual(r.data["error"]["kind"], "policy_refused")

    def test_model_outside_registry_is_refused(self):
        sb = Sandbox(self, git=False)
        r = sb.run("x", "--model", "gemini-9-ultra")
        self.assertEqual(r.code, 3)
        self.assertIn("not allowed", r.data["error"]["message"])

    def test_missing_brief_file(self):
        sb = Sandbox(self, git=False)
        r = sb.xagent("run", "neon", "--brief-file", str(sb.dir / "missing.md"))
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"))

    def test_empty_brief(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("  \n\t").code, 2)

    def test_brief_must_be_utf8(self):
        sb = Sandbox(self, git=False)
        path = sb.dir / "latin1.md"
        path.write_bytes(b"caf\xe9")
        r = sb.xagent("run", "neon", "--brief-file", str(path))
        self.assertEqual(r.code, 2)
        self.assertIn("UTF-8", r.data["error"]["message"])

    def test_brief_with_nul_is_rejected(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("abc\x00def").code, 2)

    def test_timeout_range(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("x", "--timeout", "0").code, 2)

    def test_missing_workspace(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("x", "--workspace", str(sb.dir / "nope")).code, 2)

    def test_missing_add_dir(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("x", "--add-dir", str(sb.dir / "nope")).code, 2)

    def test_argument_errors_are_reported_as_json(self):
        sb = Sandbox(self, git=False)
        r = sb.xagent("run")
        self.assertEqual(r.code, 2)
        self.assertEqual(r.data["error"]["kind"], "usage_error")

    def test_registry_missing(self):
        sb = Sandbox(self, git=False)
        r = sb.run("x", env_extra={"XAGENT_REGISTRY": str(sb.dir / "none.json")})
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"))


class PythonVersionTests(unittest.TestCase):
    """The minimum Python version (R-MNT-03) states what the code needs, not what was tested. The real main() runs
    in a process of its own with only the reported version replaced: no other interpreter is involved, so nothing
    here says that xagent works on one."""

    def main_under(self, *version: int) -> subprocess.CompletedProcess:
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from xagent_lib.cli import main; "
                  f"sys.version_info = {(*version, 'final', 0)!r}; sys.exit(main(['no-such-command']))")
        return subprocess.run([sys.executable, "-I", "-B", "-c", script, str(SCRIPTS)], capture_output=True,
                              text=True, encoding="utf-8", timeout=60)

    def test_an_older_python_is_refused_before_anything_else(self):
        for version in ((3, 10, 14), (3, 11, 9)):
            with self.subTest(version=version):
                r = self.main_under(*version)
                self.assertEqual((r.returncode, r.stdout), (1, ""))
                self.assertIn("needs Python 3.12 or later", r.stderr)
                self.assertIn(f"this is Python {version[0]}.{version[1]}", r.stderr)
                self.assertIn("tested and recommended: 3.13", r.stderr)

    def test_the_minimum_and_later_versions_go_on(self):
        for version in ((3, 12, 0), (3, 13, 17), (3, 14, 0)):
            with self.subTest(version=version):
                r = self.main_under(*version)
                # Past the check: what is refused is the unknown command.
                self.assertEqual((r.returncode, r.stderr), (2, ""))
                self.assertEqual(json.loads(r.stdout)["error"]["kind"], "usage_error")

    def test_the_package_names_the_same_minimum_everywhere(self):
        skill = SCRIPTS.parent
        for name in ("scripts/xagent.py", "scripts/xagent_lib/__init__.py", "reference/adapter.md"):
            with self.subTest(file=name):
                text = (skill / name).read_text(encoding="utf-8")
                self.assertEqual(set(re.findall(r"Python\s+(3\.\d+)\s+or\s+later", text)), {"3.12"})


class RegistryPolicyTests(unittest.TestCase):
    def assert_profile_rejected(self, profile_args, fragment):
        sb = Sandbox(self, git=False,
                     agent_overrides={"access_profiles": {"develop": profile_args,
                                                          "read-only": ["--mode", "plan"]}})
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"), r.stdout)
        self.assertIn(fragment, r.data["error"]["message"])

    def test_skip_permissions_flag_is_never_allowed(self):
        self.assert_profile_rejected(["--dangerously-skip-permissions"], "not allowed")

    def test_continue_flag_is_never_allowed(self):
        self.assert_profile_rejected(["--continue"], "not allowed")

    def test_unknown_mode_value(self):
        self.assert_profile_rejected(["--mode", "yolo"], "not allowed")

    def test_settings_must_be_inline_json_object(self):
        self.assert_profile_rejected(["--settings", "settings.json"], "inline JSON object")

    def test_settings_json_object_is_accepted(self):
        sb = Sandbox(self, git=False, agent_overrides={"access_profiles": {
            "develop": ["--mode", "auto", "--settings", '{"permissions": {"deny": []}}'],
            "read-only": ["--mode", "plan"]}})
        self.assertEqual(sb.run("x", "--dry-run").code, 0)

    def test_default_model_must_be_listed(self):
        sb = Sandbox(self, git=False, agent_overrides={"default_model": "other"})
        self.assertEqual(sb.run("x").code, 3)

    def test_spare_markers_must_be_specific(self):
        for bad in (["x"], "--bg-updater", [""], [3]):
            sb = Sandbox(self, git=False, agent_overrides={"spare_background_processes": bad})
            self.assertEqual(sb.run("x").code, 3, bad)


class DryRunTests(unittest.TestCase):
    def test_default_command(self):
        sb = Sandbox(self)
        r = sb.run("Task text", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        argv = r.data["argv"]
        for token in ("-p", "--model", "gemini-4-neon-high", "--output-format", "json",
                      "--print-timeout", "60s", "--mode", "auto", "--sandbox"):
            self.assertIn(token, argv)
        self.assertTrue(argv[argv.index("-p") + 1].startswith("<prompt:"))
        self.assertEqual((r.data["transport"], r.data["access"]), ("argv", "develop"))
        self.assertTrue(same_path(r.data["workspace"], sb.ws))
        self.assertFalse((sb.home / "runs").exists(), "a dry run must not create records")

    def test_read_only_profile(self):
        sb = Sandbox(self)
        argv = sb.run("x", "--access", "read-only", "--dry-run").data["argv"]
        self.assertEqual(argv[argv.index("--mode") + 1], "plan")

    def test_model_and_add_dir(self):
        sb = Sandbox(self)
        extra = sb.dir / "shared"
        extra.mkdir()
        argv = sb.run("x", "--model", "gemini-4-neon-low", "--add-dir", str(extra), "--dry-run").data["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-4-neon-low")
        self.assertTrue(same_path(argv[argv.index("--add-dir") + 1], extra))

    def test_long_brief_uses_file_transport(self):
        sb = Sandbox(self)
        r = sb.run("y" * 40_000, "--dry-run")
        self.assertEqual(r.data["transport"], "file")
        argv = r.data["argv"]
        self.assertTrue(argv[argv.index("-p") + 1].startswith("Your complete instructions"))
        self.assertIn("--add-dir", argv)

    @unittest.skipUnless(os.name == "nt", "Windows command-line quoting")
    def test_quote_heavy_brief_uses_file_transport(self):
        sb = Sandbox(self)
        # 16,000 quotes stay under the character limit but double when quoted for Windows.
        self.assertEqual(sb.run('"' * 16_000, "--dry-run", "--no-charter").data["transport"], "file")

    def test_workspace_defaults_to_git_top_level(self):
        sb = Sandbox(self)
        sub = sb.ws / "sub" / "deeper"
        sub.mkdir(parents=True)
        r = sb.run("x", "--dry-run", cwd=sub)
        self.assertTrue(same_path(r.data["workspace"], sb.ws))

    def test_workspace_without_git_is_current_directory(self):
        sb = Sandbox(self, git=False)
        r = sb.run("x", "--dry-run")
        self.assertTrue(same_path(r.data["workspace"], sb.ws))

    def test_default_home_is_localappdata(self):
        """Without XAGENT_HOME and without a pilot marker (a deployed copy), records go to
        %LOCALAPPDATA%\\xagent. The source tree has a marker, so a copy is used here."""
        sb = Sandbox(self, git=False)
        copy = sb.dir / "deployed" / "external-agents"
        shutil.copytree(ROOT / "src" / "external-agents", copy, ignore=shutil.ignore_patterns("__pycache__"))
        lad = sb.dir / "LocalAppData"
        r = sb.xagent("run", "neon", "--brief-file", str(sb.brief("x")), "--dry-run",
                      script=copy / "scripts" / "xagent.py",
                      env_extra={"XAGENT_HOME": "", "LOCALAPPDATA": str(lad)})
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        if os.name == "nt":
            self.assertTrue(r.data["run_dir"].startswith(str(lad / "xagent" / "runs")), r.data["run_dir"])
        self.assertFalse(lad.exists(), "a dry run created the records folder")


if __name__ == "__main__":
    unittest.main()
