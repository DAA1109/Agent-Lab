"""Workspace parity: Claude's additional directories, the Environment section and
continue --add-dir (Phase 1.5)."""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests.helpers import Sandbox, import_lib

workspace = import_lib("workspace")


def write_settings(path: Path, dirs: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"permissions": {"additionalDirectories": dirs}}), encoding="utf-8")


def same(a: str, b: Path) -> bool:
    return Path(a).resolve() == b.resolve()


class ClaudeDirectoryInheritanceTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self)
        self.shared = self.sb.dir / "shared"
        self.shared.mkdir()
        self.docs = self.sb.dir / "docs"
        self.docs.mkdir()
        write_settings(self.sb.claude_dir / "settings.json",
                       [str(self.shared), str(self.sb.dir / "missing"), "relative/dir"])
        write_settings(self.sb.ws / ".claude" / "settings.local.json",
                       ["../docs", str(self.sb.ws / "sub"), str(self.shared)])
        (self.sb.ws / "sub").mkdir()

    def test_directories_from_claude_settings_are_given_to_the_agent(self):
        r = self.sb.run("x", "--add-dir", str(self.docs))
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        # explicit first, then inherited; repeats and folders inside the workspace dropped
        self.assertEqual(len(d["add_dirs"]), 2, d["add_dirs"])
        self.assertTrue(same(d["add_dirs"][0], self.docs))
        self.assertTrue(same(d["add_dirs"][1], self.shared))
        self.assertEqual([Path(i["source"]).name for i in d["inherited_dirs"]], ["settings.json"])
        passed = self.sb.fake_argv()["parsed"]["--add-dir"]
        self.assertEqual(len(passed), 2)
        warnings = " ".join(d["warnings"])
        self.assertIn("does not exist", warnings)
        self.assertIn("relative additional directory 'relative/dir' ignored", warnings)

    def test_relative_project_directories_resolve_against_the_project(self):
        r = self.sb.run("x")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any(same(p, self.docs) for p in r.data["add_dirs"]))

    def test_inheritance_can_be_switched_off(self):
        r = self.sb.run("x", "--no-inherit-dirs")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual((r.data["add_dirs"], r.data["inherited_dirs"]), ([], []))

    def test_unreadable_settings_are_reported(self):
        (self.sb.ws / ".claude" / "settings.json").write_text("{broken", encoding="utf-8")
        r = self.sb.run("x", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("could not read Claude settings" in w for w in r.data["warnings"]))


class EnvironmentSectionTests(unittest.TestCase):
    def test_prompt_describes_the_workspace(self):
        sb = Sandbox(self)
        venv = sb.ws / ".venv"
        exe = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"")
        (venv / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
        extra = sb.dir / "extra"
        extra.mkdir()
        r = sb.run("Fix the bug.", "--add-dir", str(extra))
        self.assertEqual(r.code, 0, r.stdout)
        prompt = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        env = prompt[prompt.index("# Environment"):prompt.index("# Task brief")]
        self.assertIn(f"Workspace (your working directory): {sb.ws.resolve()}", env)
        self.assertIn("current branch main", env)
        self.assertIn(str(extra.resolve()), env)
        self.assertIn(str(exe.resolve()), env)
        self.assertLess(prompt.index("## Your reply"), prompt.index("# Environment"))

    def test_no_git_and_no_environment(self):
        text = workspace.environment_context(Path("C:/w"), [], None, None, [])
        self.assertIn("not in a Git repository", text)
        self.assertIn("Additional directories you may use: none", text)
        self.assertIn("none found", text)

    def test_no_charter_means_no_environment_section(self):
        sb = Sandbox(self)
        r = sb.run("Exact text.", "--no-charter")
        self.assertEqual((sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8"), "Exact text.")


class ContinueAddDirTests(unittest.TestCase):
    def test_continue_can_grant_another_directory(self):
        sb = Sandbox(self)
        first, golden = sb.dir / "first", sb.dir / "golden"
        first.mkdir()
        golden.mkdir()
        r = sb.run("Start.", "--add-dir", str(first), scenario="paused_blocking")
        self.assertEqual(r.code, 11)
        r2 = sb.xagent("continue", r.data["run_id"], "--brief-file", str(sb.brief("Go on.", "b2.md")),
                       "--add-dir", str(golden), "--add-dir", str(first))
        self.assertEqual(r2.code, 0, r2.stdout)
        self.assertEqual(len(r2.data["add_dirs"]), 2)
        self.assertTrue(same(r2.data["add_dirs"][1], golden))
        parsed = sb.fake_argv()["parsed"]
        self.assertEqual(parsed["--conversation"], r.data["conversation_id"])
        self.assertEqual(len(parsed["--add-dir"]), 2)
        prompt = (sb.run_dir(r2) / "prompt.md").read_text(encoding="utf-8")
        self.assertIn("# Environment update", prompt)
        self.assertIn(str(golden.resolve()), prompt)
        self.assertNotIn(f"- {first.resolve()}", prompt)   # only the new directory is announced

    def test_continue_without_new_directories_has_no_update_note(self):
        sb = Sandbox(self)
        r = sb.run("Start.")
        r2 = sb.xagent("continue", r.data["run_id"], "--brief-file", str(sb.brief("More.", "b2.md")))
        self.assertEqual(r2.code, 0, r2.stdout)
        prompt = (sb.run_dir(r2) / "prompt.md").read_text(encoding="utf-8")
        self.assertNotIn("# Environment", prompt)


class DirectorySynchronisationTests(unittest.TestCase):
    """0.7.0: every agent of a task keeps the directories Claude is authorised to use, on
    continue and retry too (the user's instruction: synchronise authorised directories across
    participating agents, including continuation and retry operations)."""

    def setUp(self):
        self.sb = Sandbox(self)
        self.later = self.sb.dir / "authorised-later"
        self.later.mkdir()

    def prompt(self, r) -> str:
        return (self.sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")

    def test_continue_adds_directories_authorised_since_the_task_started(self):
        first = self.sb.run("x")
        self.assertEqual((first.data["add_dirs"], first.data["inherit_dirs"]), ([], True))
        write_settings(self.sb.claude_dir / "settings.json", [str(self.later)])
        r = self.sb.xagent("continue", first.data["run_id"], "--brief-file", str(self.sb.brief("Go on.", "n.md")))
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(same(r.data["add_dirs"][0], self.later))
        self.assertEqual([Path(i["source"]).name for i in r.data["inherited_dirs"]], ["settings.json"])
        self.assertIn("Claude has given you access to these additional directories", self.prompt(r))
        self.assertTrue(same(self.sb.fake_argv()["parsed"]["--add-dir"][0], self.later))
        again = self.sb.xagent("continue", r.data["run_id"], "--brief-file", str(self.sb.brief("More.", "m.md")))
        self.assertNotIn("Claude has given you access", self.prompt(again))   # announced once

    def test_not_when_the_task_started_without_inherited_directories(self):
        first = self.sb.run("x", "--no-inherit-dirs")
        self.assertFalse(first.data["inherit_dirs"])
        write_settings(self.sb.claude_dir / "settings.json", [str(self.later)])
        r = self.sb.xagent("continue", first.data["run_id"], "--brief-file", str(self.sb.brief("Go on.", "n.md")))
        self.assertEqual((r.data["add_dirs"], r.data["inherit_dirs"]), ([], False))

    def test_retry_can_add_a_directory_granted_to_another_agent(self):
        first = self.sb.run(scenario="print_timeout")
        self.assertTrue(first.data["error"]["retryable"], first.stdout)
        r = self.sb.xagent("retry", first.data["run_id"], "--add-dir", str(self.later), scenario="success")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["purpose"], "retry")
        self.assertTrue(same(r.data["add_dirs"][0], self.later))
        self.assertIn("Claude has given you access to these additional directories", self.prompt(r))


if __name__ == "__main__":
    unittest.main()
