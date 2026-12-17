"""Regression tests for the issues found in the Phase 1 review (Phase 1.5)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import Sandbox, git_available, import_lib, run_git

config = import_lib("config")
diagnostics = import_lib("diagnostics")
agy_transcript = import_lib("drivers.agy_transcript")
governance = import_lib("governance")
process = import_lib("process")
common = import_lib("common")


class DoctorAndListTests(unittest.TestCase):
    def test_doctor_rejects_an_unknown_agent(self):
        sb = Sandbox(self, git=False)
        r = sb.xagent("doctor", "nosuch")
        self.assertEqual(r.code, 3, r.stdout)
        self.assertEqual(r.data["error"]["kind"], "policy_refused")

    def test_list_reports_unreadable_index_lines(self):
        sb = Sandbox(self, git=False)
        self.assertEqual(sb.run("x").code, 0)
        index = sb.home / "runs.jsonl"
        with index.open("a", encoding="utf-8") as fh:
            fh.write("{not json\n")
        r = sb.xagent("list")
        self.assertEqual(r.code, 0)
        self.assertEqual(len(r.data), 1)
        self.assertIn("1 line(s)", r.stderr)


class EnvironmentDirectoryTests(unittest.TestCase):
    @unittest.skipUnless(git_available(), "Git not available")
    def test_only_real_environments_are_watched(self):
        sb = Sandbox(self)
        (sb.ws / ".gitignore").write_text("env/\n.venv/\n", encoding="utf-8")
        run_git(sb.ws, "add", ".gitignore")
        run_git(sb.ws, "commit", "-q", "-m", "ignore envs")
        plain = sb.ws / "env"                      # an ordinary folder called "env"
        plain.mkdir()
        venv = sb.ws / ".venv"                     # a real virtual environment
        (venv / "Lib" / "site-packages").mkdir(parents=True)
        (venv / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
        git = governance.find_git()
        before = governance.take_snapshot(git, sb.ws)
        self.assertEqual(sorted(before["env"]), [".venv"])
        (plain / "data.txt").write_text("x", encoding="utf-8")
        os.utime(plain, ns=(1, 1))
        (venv / "Lib" / "site-packages" / "pkg").mkdir()
        os.utime(venv / "Lib" / "site-packages", ns=(2, 2))
        after = governance.take_snapshot(git, sb.ws)
        _, findings = governance.diff_snapshots(before, after, "develop", sb.home)
        details = " ".join(f["detail"] for f in findings)
        self.assertIn(".venv/", details)
        self.assertNotIn("environment directory env/", details)


class CharterAndTranscriptTests(unittest.TestCase):
    def test_charter_that_is_not_utf8_is_a_clear_error(self):
        sb = Sandbox(self, git=False)
        bad = sb.dir / "charter.md"
        bad.write_bytes(b"# Charter (v1)\n\xff\xfe broken\n")
        with mock.patch.object(config, "CHARTER_FILE", bad):
            with self.assertRaises(common.XagentError) as ctx:
                config.load_charter()
        self.assertEqual(ctx.exception.kind, "registry_invalid")
        self.assertIn("not valid UTF-8", ctx.exception.message)

    def test_transcript_shorter_than_its_offset_is_reported(self):
        sb = Sandbox(self, git=False)
        path = sb.dir / "transcript.jsonl"
        path.write_text(json.dumps({"step_index": 0, "type": "USER_INPUT", "status": "DONE"}) + "\n",
                        encoding="utf-8")
        t = agy_transcript.read_transcript(path, offset=5)
        self.assertFalse(t["available"])
        self.assertIn("compacted", t["reason"])


@unittest.skipUnless(os.name == "nt", "Windows-specific process control")
class KillTreeTests(unittest.TestCase):
    def test_failed_kill_methods_are_reported(self):
        proc = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
        proc.wait(timeout=30)

        class BrokenJob:
            def terminate(self):
                raise OSError("simulated failure")

        warnings = process._kill_tree(proc, BrokenJob())
        self.assertEqual(len(warnings), 1, warnings)   # taskkill on an ended process is not a failure
        self.assertIn("simulated failure", warnings[0])

    def test_successful_job_termination_has_no_warnings(self):
        proc = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(30)"])
        job = process._WinJob()
        try:
            job.assign(proc.pid)
            self.assertEqual(process._kill_tree(proc, job), [])
            proc.wait(timeout=30)
        finally:
            job.close()
            if proc.poll() is None:
                proc.kill()


if __name__ == "__main__":
    unittest.main()
