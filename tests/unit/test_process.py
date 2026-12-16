"""Process control: no shell, no current-directory lookup, no orphaned agents."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest

from tests.helpers import XAGENT, Sandbox, force_kill, pid_alive, wait_until


@unittest.skipUnless(os.name == "nt", "Windows-specific process control")
class WindowsProcessTests(unittest.TestCase):
    def test_leftover_processes_are_recorded_and_unrelated_ones_survive(self):
        """Cleanup ends only what the agent CLI started, and says what it ended."""
        sb = Sandbox(self)
        unrelated = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"])
        self.addCleanup(unrelated.wait, timeout=30)   # cleanups run last-in, first-out
        self.addCleanup(unrelated.kill)
        r = sb.run(scenario="leave_child")
        self.assertEqual(r.code, 0, r.stdout)
        child_pid = int(sb.pid_file.read_text(encoding="utf-8").split()[1])
        self.addCleanup(force_kill, child_pid)
        leftover = r.data["leftover_processes"]
        self.assertEqual([(p["pid"], p["action"]) for p in leftover], [(child_pid, "ended")])
        self.assertTrue(leftover[0]["image"].lower().endswith("python.exe"), leftover)
        self.assertIn("time.sleep(60)", leftover[0]["command_line"])
        self.assertTrue(any("still running after it finished" in w for w in r.data["warnings"]))
        self.assertTrue(wait_until(lambda: not pid_alive(child_pid), timeout=10), "leftover not ended")
        self.assertTrue(pid_alive(unrelated.pid), "an unrelated process was ended")

    def test_marked_background_process_of_the_cli_is_left_running(self):
        """agy's self-updater must not be cut off: a marked process of the CLI's own executable survives."""
        sb = Sandbox(self, agent_overrides={"spare_background_processes": ["--bg-updater"]})
        r = sb.run(scenario="leave_updater")
        self.assertEqual(r.code, 0, r.stdout)
        child_pid = int(sb.pid_file.read_text(encoding="utf-8").split()[1])
        self.addCleanup(force_kill, child_pid)
        leftover = r.data["leftover_processes"]
        self.assertEqual([(p["pid"], p["action"]) for p in leftover], [(child_pid, "left running")])
        self.assertIn("--bg-updater", leftover[0]["command_line"])
        self.assertTrue(any("left running" in w for w in r.data["warnings"]))
        time.sleep(1)
        self.assertTrue(pid_alive(child_pid), "the spared process was ended")

    def test_unmarked_leftover_is_ended_even_when_sparing_is_configured(self):
        sb = Sandbox(self, agent_overrides={"spare_background_processes": ["--bg-updater"]})
        r = sb.run(scenario="leave_child")
        self.assertEqual(r.code, 0, r.stdout)
        child_pid = int(sb.pid_file.read_text(encoding="utf-8").split()[1])
        self.addCleanup(force_kill, child_pid)
        self.assertEqual([p["action"] for p in r.data["leftover_processes"]], ["ended"])
        self.assertTrue(wait_until(lambda: not pid_alive(child_pid), timeout=10), "leftover not ended")

    def test_normal_run_has_no_leftover_processes(self):
        sb = Sandbox(self)
        r = sb.run()
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["leftover_processes"], [])

    def test_stopping_the_adapter_stops_the_agent_tree(self):
        """If Claude Code stops a background run, the agent must not keep running."""
        sb = Sandbox(self)
        brief = sb.brief("x")
        adapter = subprocess.Popen(
            [sys.executable, "-I", str(XAGENT), "run", "neon", "--brief-file", str(brief), "--timeout", "60"],
            cwd=sb.ws, env=sb.env("hang"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(force_kill, adapter.pid)
        self.assertTrue(wait_until(sb.pid_file.exists, timeout=30), "the fake agent did not start")
        time.sleep(0.2)
        pids = [int(p) for p in sb.pid_file.read_text(encoding="utf-8").split()]
        for pid in pids:
            self.addCleanup(force_kill, pid)
            self.assertTrue(pid_alive(pid))
        adapter.kill()  # TerminateProcess: no cleanup code in the adapter runs
        adapter.wait(timeout=10)
        for pid in pids:
            self.assertTrue(wait_until(lambda: not pid_alive(pid)), f"process {pid} outlived the adapter")

    def test_current_directory_is_not_searched(self):
        sb = Sandbox(self, git=False, agent_overrides={"executable": "agy"})
        (sb.ws / "agy.exe").write_bytes(b"not a real program")
        empty_path_dir = sb.dir / "emptybin"
        empty_path_dir.mkdir()
        r = sb.run("x", env_extra={"PATH": str(empty_path_dir)})
        self.assertEqual((r.code, r.data["error"]["kind"]), (4, "cli_not_found"))

    def test_batch_files_are_not_accepted(self):
        sb = Sandbox(self, git=False, agent_overrides={"executable": "agy"})
        bin_dir = sb.dir / "bin"
        bin_dir.mkdir()
        (bin_dir / "agy.cmd").write_text("@echo off\r\necho hi\r\n", encoding="ascii")
        r = sb.run("x", env_extra={"PATH": str(bin_dir)})
        self.assertEqual(r.code, 4)
        self.assertIn(".exe", r.data["error"]["message"])

    def test_relative_executable_path_is_refused(self):
        sb = Sandbox(self, git=False, agent_overrides={"executable": "bin/agy.exe"})
        self.assertEqual(sb.run("x").code, 3)


if __name__ == "__main__":
    unittest.main()
