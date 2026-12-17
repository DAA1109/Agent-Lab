"""Generic run behaviour added for the Codex integration (Stage 2): output recorded as it
arrives, partial output kept on a timeout or an interruption, interrupted runs, the start
notice, runs without a result, and the agent CLI's environment from the registry."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import XAGENT, Sandbox, force_kill, import_lib, pid_alive, wait_until

process = import_lib("process")
common = import_lib("common")

SLOW_CHILD = ("import sys, time, pathlib\n"
              "print('first', flush=True)\n"
              "trigger = pathlib.Path(sys.argv[1])\n"
              "while not trigger.exists(): time.sleep(0.05)\n"
              "print('second', flush=True)\n"
              "sys.stdout.write('no newline at the end')\n")
HANGING_CHILD = ("import sys, time\n"
                 "print('partial', flush=True)\n"
                 "time.sleep(60)\n")


class LiveRecordingTests(unittest.TestCase):
    def test_output_is_written_while_the_cli_runs(self):
        sb = Sandbox(self, git=False)
        out, times, trigger = sb.dir / "stdout.raw", sb.dir / "stdout.times.jsonl", sb.dir / "go"
        result = {}
        worker = threading.Thread(target=lambda: result.update(r=process.run_process(
            [sys.executable, "-I", "-c", SLOW_CHILD, str(trigger)], sb.dir, 60,
            stdout_path=out, stderr_path=sb.dir / "stderr.txt", stdout_times_path=times)))
        worker.start()
        try:
            self.assertTrue(wait_until(lambda: out.is_file() and b"first" in out.read_bytes(), timeout=20),
                            "the first line was not recorded while the CLI was still running")
            self.assertTrue(worker.is_alive())
        finally:
            trigger.write_text("go", encoding="utf-8")
            worker.join(60)
        r = result["r"]
        self.assertEqual(r.returncode, 0)
        expected = b"first\r\nsecond\r\nno newline at the end" if os.name == "nt" else \
            b"first\nsecond\nno newline at the end"
        self.assertEqual(out.read_bytes(), expected)
        self.assertEqual(r.stdout, expected)
        entries = [json.loads(line) for line in times.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["line"] for e in entries], [1, 2, 3])
        self.assertEqual([e["at"] for e in entries], r.stdout_line_times)
        self.assertLessEqual(entries[0]["at"], entries[1]["at"])

    def test_interruption_keeps_partial_output_and_ends_the_tree(self):
        sb = Sandbox(self, git=False)
        out, stop = sb.dir / "stdout.raw", threading.Event()
        result = {}
        worker = threading.Thread(target=lambda: result.update(r=process.run_process(
            [sys.executable, "-I", "-c", HANGING_CHILD], sb.dir, 60, stdout_path=out, interrupt=stop)))
        worker.start()
        self.assertTrue(wait_until(lambda: out.is_file() and b"partial" in out.read_bytes(), timeout=20))
        started = time.monotonic()
        stop.set()
        worker.join(60)
        r = result["r"]
        self.assertLess(time.monotonic() - started, 20)
        self.assertTrue(r.interrupted)
        self.assertFalse(r.timed_out)
        self.assertIn(b"partial", r.stdout)
        self.assertTrue(any("interrupted" in w for w in r.warnings), r.warnings)

    def test_a_file_that_cannot_be_written_does_not_block_the_cli(self):
        sb = Sandbox(self, git=False)
        missing = sb.dir / "no-such-folder" / "stdout.raw"
        r = process.run_process([sys.executable, "-I", "-c", "print('x' * 200000)"], sb.dir, 60,
                                stdout_path=missing)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(len(r.stdout.strip()), 200000)
        self.assertTrue(any("could not record" in w for w in r.warnings), r.warnings)


class PartialRunTests(unittest.TestCase):
    def test_timeout_keeps_the_output_received_so_far(self):
        sb = Sandbox(self)
        r = sb.run("x", "--timeout", "2", scenario="partial_then_hang")
        pid = int(sb.pid_file.read_text(encoding="utf-8"))
        self.addCleanup(force_kill, pid)
        self.assertEqual((r.code, r.data["error"]["kind"]), (5, "timeout"))
        run_dir = sb.run_dir(r)
        self.assertIn(b"output before the hang", (run_dir / "stdout.raw").read_bytes())
        self.assertIn(b"progress note", (run_dir / "stderr.txt").read_bytes())
        self.assertEqual(len((run_dir / "stdout.times.jsonl").read_text(encoding="utf-8").splitlines()), 1)
        self.assertFalse(pid_alive(pid))

    def test_start_notice_names_the_run(self):
        sb = Sandbox(self)
        r = sb.run("x")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertIn(f"xagent: run {r.data['run_id']} started", r.stderr)
        self.assertIn(f"xagent show {r.data['run_id']} --part stdout", r.stderr)

    @unittest.skipUnless(os.name == "nt", "Windows process control")
    def test_stopped_adapter_leaves_partial_output_and_show_explains(self):
        """Claude Code stopping a background run ends the adapter without cleanup code."""
        sb = Sandbox(self)
        adapter = subprocess.Popen(
            [sys.executable, "-I", str(XAGENT), "run", "neon", "--brief-file", str(sb.brief("x")), "--timeout", "60"],
            cwd=sb.ws, env=sb.env("partial_then_hang"), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(force_kill, adapter.pid)
        self.assertTrue(wait_until(sb.pid_file.exists, timeout=30), "the fake agent did not start")
        pid = int(sb.pid_file.read_text(encoding="utf-8"))
        self.addCleanup(force_kill, pid)
        run_dirs = list((sb.home / "runs").glob("*/*"))
        self.assertEqual(len(run_dirs), 1)
        out = run_dirs[0] / "stdout.raw"
        self.assertTrue(wait_until(lambda: out.is_file() and b"output before the hang" in out.read_bytes()))
        adapter.kill()
        adapter.wait(timeout=10)
        adapter.stderr.close()
        self.assertTrue(wait_until(lambda: not pid_alive(pid)), "the agent outlived the adapter")
        run_id = run_dirs[0].name
        r = sb.xagent("show", run_id)
        self.assertEqual(r.code, 2)
        self.assertIn("no result yet", r.data["error"]["message"])
        self.assertIn("stdout", r.data["error"]["message"])
        r = sb.xagent("show", run_id, "--part", "stdout")
        self.assertIn("output before the hang", r.stdout)

    @unittest.skipUnless(os.name == "nt", "Ctrl+Break is Windows-specific")
    def test_ctrl_break_writes_an_interrupted_result(self):
        sb = Sandbox(self)
        result_out = sb.dir / "adapter-stdout.json"
        with result_out.open("wb") as fh:
            adapter = subprocess.Popen(
                [sys.executable, "-I", str(XAGENT), "run", "neon", "--brief-file", str(sb.brief("x")),
                 "--timeout", "60"], cwd=sb.ws, env=sb.env("partial_then_hang"), stdout=fh,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            self.addCleanup(force_kill, adapter.pid)
            self.assertTrue(wait_until(sb.pid_file.exists, timeout=30), "the fake agent did not start")
            pid = int(sb.pid_file.read_text(encoding="utf-8"))
            self.addCleanup(force_kill, pid)
            time.sleep(0.5)
            try:
                os.kill(adapter.pid, signal.CTRL_BREAK_EVENT)
            except OSError as exc:  # no console shared with the test process
                self.skipTest(f"Ctrl+Break cannot be sent here: {exc}")
            code = adapter.wait(timeout=60)
        data = json.loads(result_out.read_text(encoding="utf-8"))
        self.assertEqual((code, data["exit_code"], data["error"]["kind"]), (130, 130, "interrupted"))
        run_dir = Path(data["run_dir"])
        self.assertTrue((run_dir / "result.json").is_file())
        self.assertIn(b"output before the hang", (run_dir / "stdout.raw").read_bytes())
        self.assertFalse(pid_alive(pid))


class ChildEnvironmentTests(unittest.TestCase):
    SECRET = "not-a-real-key-0123456789"

    def sandbox(self, **agent) -> Sandbox:
        return Sandbox(self, agent_overrides=agent)

    def test_variables_are_set_expanded_and_removed(self):
        sb = self.sandbox(environment={"XAGENT_TEST_HOME": "%XAGENT_TEST_BASE%\\sub"},
                          environment_remove=["XAGENT_TEST_SECRET"])
        base = str(sb.dir / "base")
        r = sb.run("x", env_extra={"XAGENT_TEST_BASE": base, "XAGENT_TEST_SECRET": self.SECRET,
                                   "FAKE_AGY_ENV_PROBE": "XAGENT_TEST_HOME,XAGENT_TEST_SECRET,XAGENT_TEST_BASE"})
        self.assertEqual(r.code, 0, r.stdout)
        seen = sb.fake_argv()["env"]
        self.assertEqual(seen, {"XAGENT_TEST_HOME": base + "\\sub", "XAGENT_TEST_SECRET": None,
                                "XAGENT_TEST_BASE": base})
        invocation = json.loads((sb.run_dir(r) / "invocation.json").read_text(encoding="utf-8"))
        self.assertEqual(invocation["environment"], {"set": {"XAGENT_TEST_HOME": base + "\\sub"},
                                                     "removed": ["XAGENT_TEST_SECRET"]})
        for path in sb.run_dir(r).iterdir():   # the removed value is recorded nowhere
            self.assertNotIn(self.SECRET.encode(), path.read_bytes(), path.name)

    def test_undefined_variable_is_refused_before_the_run(self):
        sb = self.sandbox(environment={"XAGENT_TEST_HOME": "%XAGENT_TEST_UNDEFINED_VAR%\\sub"})
        self.assertNotIn("XAGENT_TEST_UNDEFINED_VAR", os.environ)
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"), r.stdout)
        self.assertIn("XAGENT_TEST_UNDEFINED_VAR", r.data["error"]["message"])
        self.assertFalse(sb.argv_out.exists(), "the agent CLI was started")

    def test_executable_path_may_use_variables(self):
        sb = Sandbox(self)
        registry = json.loads(sb.registry.read_text(encoding="utf-8"))
        registry["agents"]["neon"]["executable"][0] = "%XAGENT_TEST_PYTHON%"
        sb.write_registry(registry)
        r = sb.run("x", env_extra={"XAGENT_TEST_PYTHON": sys.executable})
        self.assertEqual(r.code, 0, r.stdout)

    def test_registry_validation(self):
        for bad in ({"environment": {"1BAD": "x"}}, {"environment": {"OK": 1}},
                    {"environment_remove": ["has space"]}, {"environment_remove": "OPENAI_API_KEY"}):
            with self.subTest(bad=bad):
                sb = Sandbox(self, git=False, agent_overrides=bad)
                r = sb.xagent("agents")
                self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"), r.stdout)

    def test_expand_env_vars(self):
        with mock.patch.dict(os.environ, {"XAGENT_TEST_A": "alpha"}):
            self.assertEqual(common.expand_env_vars("%XAGENT_TEST_A%\\b", "x"), "alpha\\b")
            with self.assertRaises(common.XagentError):
                common.expand_env_vars("%XAGENT_TEST_NOT_SET_42%", "x")


if __name__ == "__main__":
    unittest.main()
