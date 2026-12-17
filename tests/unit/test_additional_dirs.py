"""Change tracking in additional authorised directories (xagent 0.7.0).

The user's rule: record changes in the additional development directories with the same evidence
and attribution principles as the workspace; do not assume that every change observed during a
run is the delegated agent's; distinguish the environment's infrastructure from ordinary project
work wherever it is; avoid scanning unrelated directories and recording file contents."""

from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import Sandbox, import_lib, remove_tree, run_git

governance = import_lib("governance")


def temp_dir(testcase) -> Path:
    path = Path(tempfile.mkdtemp(prefix="xagent-extra-"))
    testcase.addCleanup(remove_tree, path)
    return path


class SelectionTests(unittest.TestCase):
    def test_covered_nested_and_adapter_dirs_are_not_scanned_twice(self):
        root = temp_dir(self)
        ws, outer, home = root / "ws", root / "outer", root / "home"
        for p in (ws / "sub", outer / "inner", home / "runs"):
            p.mkdir(parents=True)
        chosen, notes = governance.dirs_to_track(
            [str(ws / "sub"), str(outer / "inner"), str(outer), str(home / "runs")], str(ws), [home])
        self.assertEqual(chosen, [str(outer)])
        covered = {Path(n["directory"]).name: n["covered_by"] for n in notes}
        self.assertIn("workspace", covered["sub"])
        self.assertIn("contains it", covered["inner"])
        self.assertIn("adapter's own records", covered["runs"])


class MetadataTests(unittest.TestCase):
    """A directory outside Git: compared by path, size and modification time only."""

    def test_changes_environment_and_infrastructure(self):
        root = temp_dir(self)
        (root / "keep.txt").write_text("same\n", encoding="utf-8")
        (root / "edit.txt").write_text("before\n", encoding="utf-8")
        (root / "gone.txt").write_text("x\n", encoding="utf-8")
        venv = root / ".venv"
        (venv / "Lib" / "site-packages").mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
        # An environment exists long before a run. On Windows a folder's modification time often
        # does not change when an entry is added within milliseconds of the folder's creation
        # (measured: 181 of 200 times), so the environment is back-dated as if made earlier.
        earlier = time.time() - 3600
        for folder in (venv, venv / "Lib" / "site-packages"):
            os.utime(folder, (earlier, earlier))
        before = governance.walk_metadata(root, [])
        self.assertNotIn(".venv/pyvenv.cfg", before["files"])     # environments by fingerprint only
        (root / "edit.txt").write_text("after, longer\n", encoding="utf-8")
        (root / "gone.txt").unlink()
        (root / "new.txt").write_text("n\n", encoding="utf-8")
        (root / ".claude").mkdir()
        (root / ".claude" / "settings.json").write_text("{}", encoding="utf-8")
        (venv / "Lib" / "site-packages" / "pkg").mkdir()
        after = governance.walk_metadata(root, [])
        changes, events = governance.diff_metadata(root, before, after, "develop", root / "no-home")
        self.assertEqual(changes["changed_paths"], [".claude/settings.json", "edit.txt", "gone.txt", "new.txt"])
        self.assertIn("no file contents read", changes["basis"])
        kinds = {(e["kind"], e["detail"]) for e in events}
        self.assertIn(("environment", "environment directory .venv/ changed (possible package installation)"), kinds)
        self.assertIn(("files", "reserved infrastructure files changed (agent configuration)"), kinds)

    def test_too_many_files_is_reported_not_silent(self):
        root = temp_dir(self)
        for i in range(5):
            (root / f"f{i}.txt").write_text("x", encoding="utf-8")
        with mock.patch.object(governance, "MAX_WALK_FILES", 3):
            snaps = governance.snapshot_dirs(None, [str(root)], [])
            [(changes, events)] = governance.diff_dirs(snaps, snaps, "develop", root / "h", None)
        self.assertFalse(changes["tracked"])
        self.assertIn("not tracked", changes["reason"])


class GitDirectoryTests(unittest.TestCase):
    """A directory inside another Git repository: only changes within the directory count."""

    def test_limited_to_the_directory(self):
        repo = temp_dir(self)
        run_git(repo, "init", "-q", "-b", "main")
        (repo / "granted").mkdir()
        (repo / "granted" / "a.txt").write_text("a\n", encoding="utf-8")
        (repo / "elsewhere.txt").write_text("e\n", encoding="utf-8")
        run_git(repo, "add", ".")
        run_git(repo, "commit", "-q", "-m", "init")
        git = governance.find_git()
        granted = str(repo / "granted")
        before = governance.snapshot_dirs(git, [granted], [])
        self.assertEqual(before[granted]["kind"], "git")
        (repo / "granted" / "a.txt").write_text("changed\n", encoding="utf-8")
        (repo / "elsewhere.txt").write_text("changed too\n", encoding="utf-8")
        after = governance.snapshot_dirs(git, [granted], [])
        [(changes, events)] = governance.diff_dirs(before, after, "develop", repo / "h", git)
        self.assertEqual((changes["method"], changes["changed_paths"]), ("git", ["granted/a.txt"]))
        self.assertEqual(Path(changes["base"]).resolve(), repo.resolve())


class InfrastructureLocationTests(unittest.TestCase):
    def test_orchestration_system_files_are_infrastructure_wherever_they_are(self):
        skill = governance.orchestration_roots()[0]
        self.assertEqual(governance.infra_category(skill, "config/charter.md"), governance.ORCHESTRATION)
        self.assertEqual(governance.infra_category(Path("C:/elsewhere"), ".codex-cli/config.toml"),
                         "agent configuration")
        self.assertIsNone(governance.infra_category(Path("C:/elsewhere"), "src/app.py"))
        # A project's own infrastructure code stays an ordinary deliverable.
        self.assertIsNone(governance.infra_category(Path("C:/elsewhere"), "infra/main.tf"))


class EndToEndTests(unittest.TestCase):
    def test_changes_in_an_additional_directory_are_attributed_by_evidence(self):
        sb = Sandbox(self)
        extra = sb.dir / "shared-data-tools"
        extra.mkdir()
        (extra / "existing.txt").write_text("x\n", encoding="utf-8")
        r = sb.run("Work in the shared folder.", "--add-dir", str(extra), scenario="edit_add_dir",
                   env_extra={"FAKE_AGY_WRITE_DIR": str(extra)})
        self.assertIsNotNone(r.data, r.stderr)
        [entry] = r.data["workspace_changes"]["additional_dirs"]
        self.assertEqual((entry["method"], entry["tracked"]), ("metadata", True))
        self.assertEqual(entry["changed_paths"], ["agent_note.md", "concurrent_change.txt", "requirements.txt"])
        attribution = entry["attribution"]
        self.assertEqual(set(attribution["agent_paths"]), {"agent_note.md", "requirements.txt"})
        self.assertEqual(attribution["other_paths"], ["concurrent_change.txt"])   # not assumed the agent's
        # The dependency file is reserved infrastructure, flagged as in the workspace, with its folder.
        governance_findings = [l for l in r.data["limitations"] if l["kind"] == "governance"]
        self.assertEqual(len(governance_findings), 1, governance_findings)
        self.assertIn("in additional directory", governance_findings[0]["detail"])
        self.assertIn("dependencies", governance_findings[0]["detail"])
        self.assertEqual(governance_findings[0]["attribution"], "agent")
        self.assertEqual(r.data["outcome"], "success_with_limitations")
        # The workspace itself is unchanged and still tracked on its own.
        self.assertEqual(r.data["workspace_changes"]["changed_count"], 0)

    def test_directory_inside_the_workspace_repository_is_covered_by_it(self):
        sb = Sandbox(self)
        (sb.ws / "docs").mkdir()
        r = sb.run("Do it.", "--add-dir", str(sb.ws / "docs"))
        [entry] = r.data["workspace_changes"]["additional_dirs"]
        self.assertIn("workspace", entry["covered_by"])

    def test_no_additional_dirs_no_entry(self):
        sb = Sandbox(self)
        r = sb.run("Do it.")
        self.assertNotIn("additional_dirs", r.data["workspace_changes"])


if __name__ == "__main__":
    unittest.main()
