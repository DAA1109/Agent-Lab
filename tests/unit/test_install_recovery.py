"""When installing the skill goes wrong (tools/install.py, tools/replacement.py; finding R-INS-01).

The version that is updated here is the released 0.11.4, installed with its own installer (test_install.py). "Unchanged"
always means byte for byte, with its manifest. Where a test can, it uses the real condition: a file that is open, a
program inside the folder, a process that is killed.
"""

from __future__ import annotations

import _winapi
import errno
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, InstallerSandbox, digests, import_tool, remove_tree
from tests.unit.test_install import install_previous, package_copy

installer, replacement = import_tool("install"), import_tool("replacement")

# The installer in a process that ends at a chosen point as if it were killed: no clean-up runs.
KILLED = """
import os, shutil, sys
sys.dont_write_bytecode = True
tools, point = sys.argv[1:3]
sys.path.insert(0, tools)
import install, replacement
move, copy, rmtree = replacement.move, shutil.copyfile, shutil.rmtree
def moving(source, destination):
    move(source, destination)
    if point == {"previous": "old moved out", "skills": "new moved in"}.get(destination.parent.name):
        os._exit(9)
def copying(source, destination):
    if point == "preparing" and destination.name == "charter.md":
        os._exit(9)
    return copy(source, destination)
def deleting(path):
    if point == "deleting" and path.name == "previous":
        os.unlink(path / "external-agents" / "SKILL.md")
        os._exit(9)
    rmtree(path)
replacement.move, shutil.copyfile, shutil.rmtree = moving, copying, deleting
install.main(["--user"])
"""

HOLD_THE_LOCK = """
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import install
with install.skill_place(Path(sys.argv[2])).lock():
    print("ready", flush=True)
    sys.stdin.read()
"""


def step(source: Path, destination: Path) -> str:
    return {"previous": "old out", "new": "new out"}.get(destination.parent.name) or \
        {"previous": "old back", "new": "new in"}[source.parent.name]


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.sb = InstallerSandbox(self)
        self.skill, self.work = self.sb.skill, self.sb.claude_dir / ".external-agents-install"
        self.version = install_previous(self.sb)
        self.before = digests(self.skill)
        no_waiting = mock.patch.object(replacement, "MOVE_RETRIES_S", ())  # here a refusal does not pass by itself
        no_waiting.start()
        self.addCleanup(no_waiting.stop)

    def moves(self, refused=(), after=None):
        """Refuse some of the renames as Windows does, or do something right after one of them."""
        real = replacement.move

        def move(source, destination):
            if step(source, destination) in refused:
                raise PermissionError(errno.EACCES, "Access is denied", str(source), 5, str(destination))
            real(source, destination)
            if after and step(source, destination) == after[0]:
                after[1](destination)
        return mock.patch.object(replacement, "move", move)

    def assert_unchanged(self):
        self.assertEqual(digests(self.skill), self.before)
        self.assertFalse(self.work.exists())
        self.assertEqual([p.name for p in self.skill.parent.iterdir()], ["external-agents"])

    def assert_updated(self, code, out):
        self.assertEqual((code, out["status"], out["previous"]["version"]), (0, "updated", self.version), out)
        self.assert_in_order()

    def assert_in_order(self):
        installer.verify_installed(self.skill)
        self.assertEqual(installer.read_manifest(self.skill)["version"], "0.12.0")
        self.assertFalse(self.work.exists())


class FailedUpdateTests(RecoveryTest):
    def test_a_program_uses_the_installed_skill(self):
        """R-INS-01 as it can happen: a terminal in the skill's folder. The old installer then deleted all files."""
        program = subprocess.Popen([sys.executable, "-I", "-c", "print('ready', flush=True); input()"],
                                   cwd=self.skill / "scripts", stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        program.stdout.readline()
        with self.subTest("a terminal"):
            code, out = self.sb.call("--user")
            program.communicate(b"\n")
            self.assertEqual((code, out["status"], out["rollback"]["status"]), (1, "failed", "not needed"))
            self.assertIn("PermissionError", out["error"])
            self.assertIn("terminals", " ".join(out["next_steps"]))
            self.assert_unchanged()
        with self.subTest("an editor"), open(self.skill / "SKILL.md", "rb"):
            code, out = self.sb.call("--user")
            self.assertEqual((code, out["rollback"]["status"]), (1, "not needed"))
        self.assert_unchanged()
        self.assert_updated(*self.sb.call("--user"))

    def test_the_new_version_cannot_be_moved_into_place(self):
        with self.moves(refused=("new in",)):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"], out["rollback"]["status"]), (1, "failed", "restored"))
        self.assertIn("PermissionError: [WinError 5] Access is denied", out["error"])  # the first error is kept
        self.assertIn("The previous version is back", out["error"])
        self.assert_unchanged()

    def test_the_new_version_is_not_in_order_in_its_place(self):
        """For example when a virus scanner takes a file away."""
        with self.moves(after=("new in", lambda skill: (skill / "scripts" / "xagent.py").unlink())):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["rollback"]["status"]), (1, "restored"))
        self.assertIn("scripts/xagent.py (deleted)", out["error"])
        self.assert_unchanged()

    def test_a_package_that_does_not_work_is_found_before_anything_is_touched(self):
        broken = package_copy(self.sb.dir / "broken", **{"scripts/xagent_lib/cli.py": "raise SystemExit('broken')\n"})
        code, out = self.sb.call("--user", "--source", str(broken))
        self.assertEqual((code, out["rollback"]["status"]), (1, "not needed"))
        self.assertIn("could not be prepared: xagent --version", out["error"])
        self.assert_unchanged()
        disk_full = OSError(errno.ENOSPC, "No space left on device")
        with mock.patch.object(installer.shutil, "copyfile", side_effect=disk_full):
            code, out = self.sb.call("--user")
        self.assertEqual(code, 1)
        self.assertIn("No space left on device", out["error"])
        self.assert_unchanged()

    def test_a_forced_replacement_that_fails_brings_the_changes_back(self):
        (self.skill / "config" / "charter.md").write_text("changed by the user\n", encoding="utf-8")
        (self.skill / "notes.txt").write_text("mine\n", encoding="utf-8")
        self.before = digests(self.skill)
        with self.moves(refused=("new in",)):
            code, out = self.sb.call("--user", "--force")
        self.assertEqual((code, out["rollback"]["status"]), (1, "restored"))
        self.assertEqual(out["local_changes"], ["config/charter.md (modified)", "notes.txt (added)"])
        self.assert_unchanged()

    def test_a_first_installation_that_fails_leaves_nothing_installed(self):
        remove_tree(self.skill)
        with self.moves(after=("new in", lambda skill: (skill / "SKILL.md").unlink())):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["action"], out["rollback"]["status"]), (1, "install", "nothing to restore"))
        self.assertFalse(self.skill.exists() or self.work.exists())
        code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"]), (0, "installed"))
        self.assert_in_order()

    def test_a_failed_way_back_keeps_the_copy_and_the_next_run_uses_it(self):
        with self.moves(refused=("new in", "old back")):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["rollback"]["status"], self.skill.exists()), (1, "failed", False))
        kept = Path(out["rollback"]["recovery_copy"]) / "external-agents"
        self.assertEqual(digests(kept), self.before)
        self.assertIn(str(kept.parents[1]), out["next_steps"][0])
        everything = digests(self.sb.dir)
        code, out = self.sb.call("--user", "--dry-run")
        self.assertEqual((code, out["action"], out["previous"]["version"]), (0, "update", self.version))
        self.assertEqual(out["interrupted_operation"], "found: the previous state will be put back first")
        with self.moves(refused=("old back",)):  # still not possible
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["rollback"]["status"]), (1, "failed"))
        self.assertEqual(digests(self.sb.dir), everything)
        code, out = self.sb.call("--user")
        self.assertIn("found and undone", out["interrupted_operation"])
        self.assert_updated(code, out)

    def test_a_way_back_that_gives_other_files_has_failed(self):
        """A file is lost while the installed version is set aside."""
        with self.moves(refused=("new in",), after=("old out", lambda kept: (kept / "SKILL.md").unlink())):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["rollback"]), (1, {"status": "failed"}))  # and no copy to point to
        self.assertIn("what was put back differs from it", out["error"])
        code, out = self.sb.call("--user")  # from here on it is a local change like any other
        self.assertEqual((code, out["local_changes"]), (1, ["SKILL.md (deleted)"]))
        self.assert_updated(*self.sb.call("--user", "--force"))

    def test_a_recovery_copy_that_cannot_be_deleted_is_only_a_warning(self):
        opened = []
        with self.moves(after=("old out", lambda kept: opened.append(open(kept / "SKILL.md", "rb")))):
            code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"]), (0, "updated"))
        self.assertIn("could not be deleted; the next run tries again", " ".join(out["warnings"]))
        installer.verify_installed(self.skill)
        code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"]), (0, "up to date"))
        self.assertIn("could not be deleted", out["interrupted_operation"])
        opened[0].close()
        code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"], self.work.exists()), (0, "up to date", False))


class InterruptedUpdateTests(RecoveryTest):
    def kill_at(self, point: str) -> None:
        r = subprocess.run([sys.executable, "-I", "-c", KILLED, str(ROOT / "tools"), point], capture_output=True,
                           env={**os.environ, **self.sb.user_env}, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (9, b""), r.stderr)
        self.assertTrue(any(self.work.glob("operation-*")))

    def check(self, point: str, there: str | None, found: str, status: str) -> None:
        """Killed at this point: which version is there, what a dry run says, and that the next run mends it."""
        self.kill_at(point)
        self.assertEqual(there, installer.read_manifest(self.skill)["version"] if self.skill.exists() else None)
        everything = digests(self.sb.dir)
        code, out = self.sb.call("--user", "--dry-run")
        self.assertIn(found, out["interrupted_operation"])
        self.assertEqual(digests(self.sb.dir), everything)
        code, out = self.sb.call("--user")
        self.assertEqual((code, out["status"]), (0, status))
        self.assert_in_order()

    def test_while_the_new_version_is_prepared(self):
        self.check("preparing", self.version, "temporary files", "updated")

    def test_after_the_old_version_was_moved_out(self):
        self.check("old moved out", None, "the previous state will be put back first", "updated")

    def test_after_the_new_version_was_moved_in(self):
        self.check("new moved in", "0.12.0", "temporary files", "up to date")

    def test_while_the_recovery_copy_is_deleted(self):
        self.check("deleting", "0.12.0", "temporary files", "up to date")

    def test_removing_after_an_interruption(self):
        self.kill_at("old moved out")
        code, out = self.sb.call("--user", "--uninstall")
        self.assertEqual((code, out["removed"]), (0, len(self.before) - 1), out)  # all but the manifest are counted
        self.assertFalse(self.skill.exists() or self.work.exists())

    def test_what_is_not_clear_is_left_to_a_person(self):
        self.kill_at("old moved out")
        self.skill.mkdir()
        (self.skill / "SKILL.md").write_text("from somewhere else\n", encoding="utf-8")
        record = next(self.work.glob("operation-*/operation.json"))
        intact, everything = record.read_bytes(), digests(self.sb.dir)
        for damaged in (False, True):
            for args in ((), ("--dry-run",), ("--force",), ("--uninstall",)):
                with self.subTest(args, damaged_record=damaged):
                    code, out = self.sb.call("--user", *args)
                    self.assertEqual(code, 1)
                    self.assertIn("Nothing was changed", out["error"])
                    self.assertEqual(digests(Path(out["recovery_copy"]) / "external-agents"), self.before)
                    self.assertEqual(digests(self.sb.dir), everything)
            record.write_bytes(b"{")
            everything = digests(self.sb.dir)
        record.write_bytes(intact)
        remove_tree(self.skill)  # the person has decided: back to the previous version
        code, out = self.sb.call("--user")
        self.assertIn("found and undone", out["interrupted_operation"])
        self.assert_updated(code, out)


class PlaceTests(RecoveryTest):
    def test_two_installers_do_not_meet(self):
        other = subprocess.Popen([sys.executable, "-I", "-c", HOLD_THE_LOCK, str(ROOT / "tools"), str(self.skill)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(other.stdout.close)
        self.assertEqual(other.stdout.readline().strip(), b"ready")
        for args in ((), ("--dry-run",), ("--uninstall",)):
            code, out = self.sb.call("--user", *args)
            self.assertEqual(code, 1)
            self.assertIn("another installer is at work", out["error"])
        self.assertEqual(digests(self.skill), self.before)
        other.kill()  # not a regular end: its lock file stays, but no longer holds
        other.wait()
        other.stdin.close()
        self.assertTrue((self.work / "lock").exists())
        self.assert_updated(*self.sb.call("--user"))

    def test_a_linked_skills_folder(self):
        """The work is done beside the real folder, which may be on another volume."""
        real = self.sb.dir / "elsewhere" / "skills"
        real.parent.mkdir()
        self.skill.parent.rename(real)
        _winapi.CreateJunction(str(real), str(self.skill.parent))
        seen = []
        with self.moves(after=("new in", lambda skill: seen.append([p.name for p in real.parent.iterdir()]))):
            code, out = self.sb.call("--user")
        self.assertEqual(seen, [[".external-agents-install", "skills"]])
        self.assert_updated(code, out)
        self.assertEqual([p.name for p in real.parent.iterdir()], ["skills"])
        os.rmdir(self.skill.parent)  # the link only

    def test_a_short_refusal_is_waited_out(self):
        """A virus scanner holds new files for a moment."""
        refusals = [PermissionError(errno.EACCES, "Access is denied")] * 2
        rename = os.rename

        def sometimes(source, destination):
            if refusals and Path(source).parent.name == "new":
                raise refusals.pop()
            rename(source, destination)
        with mock.patch.object(replacement, "MOVE_RETRIES_S", (0, 0)), \
                mock.patch.object(replacement.os, "rename", sometimes):
            code, out = self.sb.call("--user")
        self.assertEqual(refusals, [])
        self.assert_updated(code, out)


if __name__ == "__main__":
    unittest.main()
