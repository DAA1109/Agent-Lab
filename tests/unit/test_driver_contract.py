"""The contract between drivers and the runner (Codex Stage 2 refactor).

The runner reads every agent CLI through its driver's normalised AgentReport. These tests
pin what Neon's results looked like before that generalisation (the agy command line, the
result fields) and check the parts of the contract that agy does not use (stdin transport,
a child environment).
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

from tests.helpers import Sandbox, import_lib

base = import_lib("drivers.base")
drivers = import_lib("drivers")
runner = import_lib("runner")
process = import_lib("process")
agy_mod = import_lib("drivers.agy")

# The fields of a Neon run's result before the driver contract (xagent 0.5.0, result/4).
RESULT_FIELDS_0_5 = {
    "schema", "run_id", "parent_run_id", "purpose", "root_run_id", "label", "agent", "driver", "model",
    "access", "workspace", "add_dirs", "inherited_dirs", "transport", "run_dir", "outcome", "exit_code",
    "conversation_id", "agent_status", "response", "response_truncated", "task_status", "requirements",
    "handovers", "outcome_reasons", "limitations", "error", "workspace_changes", "transcript", "usage",
    "conversation_usage", "timing", "leftover_processes", "versions", "compatibility", "warnings", "chain",
    "coordination_alerts",
}
# xagent 0.6.0 (result/5) adds only the reasoning effort, which is None for Neon (its model ids carry it).
RESULT_FIELDS_0_6 = RESULT_FIELDS_0_5 | {"effort"}
# xagent 0.7.0 (result/6) adds whether the task follows Claude's additionalDirectories (and, inside
# workspace_changes, additional_dirs when the run has additional directories).
RESULT_FIELDS_0_7 = RESULT_FIELDS_0_6 | {"inherit_dirs"}
# xagent 0.8.0 (result/7) adds no top-level field: only workspace_changes.attribution changes (attribution 2,
# the fix of H5: structured evidence, canonical paths, possible changes, concurrent runs and overlaps).
RESULT_FIELDS_0_8 = RESULT_FIELDS_0_7
# xagent 0.9.0 (result/8) adds the requirement summary per timing (H1: current and future requirements)
# and the provider-neutral token accounting (H3).
RESULT_FIELDS_0_9 = RESULT_FIELDS_0_8 | {"requirement_summary", "token_accounting"}
# xagent 0.10.0 (result/9) adds the render broker's summary (H6; null without --render). H3's subagent
# usage is inside token_accounting (xagent.tokens/2), not a top-level field.
RESULT_FIELDS_0_10 = RESULT_FIELDS_0_9 | {"render"}
# xagent 0.11.0 (result/10): the process exit status (mode, code), apart from the semantic exit_code, and the read-only
# cache diagnostics (D142)
RESULT_FIELDS_0_11 = RESULT_FIELDS_0_10 | {"process_exit", "cache_diagnostics"}
# xagent 0.12.0 (result/11): the provider brief, whether the request was dispatched, and how far it got (D168);
# the conversation asked for beside the one that answered (R-RUN-07)
RESULT_FIELDS_0_12 = RESULT_FIELDS_0_11 | {"provider_brief", "dispatched", "delivery", "requested_conversation_id"}


def spec_for(sb: Sandbox, cfg: dict, **kw) -> "runner.RunSpec":
    values = dict(agent_name="neon", cfg=cfg, model="gemini-4-neon-high", access="develop", timeout_s=60,
                  workspace=sb.ws, add_dirs=[], label=None, use_charter=False, brief_text="x")
    values.update(kw)
    return runner.RunSpec(**values)


class RegisteredDriverTests(unittest.TestCase):
    def test_every_driver_implements_the_contract(self):
        for name, driver in drivers.DRIVERS.items():
            with self.subTest(driver=name):
                self.assertIsInstance(driver, base.Driver)
                self.assertEqual(driver.name, name)
                self.assertIn(driver.prompt_transport, ("argv", "stdin"))
                self.assertIsInstance(driver.supports_effort, bool)
                for method in ("build_command", "read_output", "version", "health"):
                    self.assertIsNot(getattr(type(driver), method), getattr(base.Driver, method),
                                     f"{name} does not implement {method}")
                self.assertIsNot(type(driver).check_profile_args.__func__,
                                 base.Driver.check_profile_args.__func__)


class AgyCommandLineTests(unittest.TestCase):
    def test_argv_is_unchanged(self):
        """The command line of xagent 0.5.0, element for element, for a new conversation; a resumed one
        has, since 0.10.0 (H7), a --settings flag with write_file rules for its authorised directories."""
        sb = Sandbox(self, git=False)
        cfg = json.loads(sb.registry.read_text(encoding="utf-8"))["agents"]["neon"]
        exe = ["agy.exe"]
        spec = spec_for(sb, cfg, add_dirs=["D:\\extra"])
        argv, transport, prompt_arg = runner.plan_command(spec, exe, "the prompt", sb.dir / "run")
        self.assertEqual((transport, prompt_arg), ("argv", "the prompt"))
        self.assertEqual(argv, ["agy.exe", "-p", "the prompt", "--model", "gemini-4-neon-high",
                                "--output-format", "json", "--print-timeout", "60s",
                                "--mode", "auto", "--sandbox", "--add-dir", "D:\\extra"])
        spec = spec_for(sb, cfg, add_dirs=["D:\\extra"], conversation_id="conv-1")
        argv, _, _ = runner.plan_command(spec, exe, "the prompt", sb.dir / "run")
        workspace = str(spec.workspace).replace("\\", "/")
        rules = {"permissions": {"allow": [f"write_file({workspace})", "write_file(D:/extra)"]}}
        self.assertEqual(argv, ["agy.exe", "-p", "the prompt", "--model", "gemini-4-neon-high",
                                "--output-format", "json", "--print-timeout", "60s",
                                "--mode", "auto", "--sandbox", "--settings",
                                json.dumps(rules, separators=(",", ":")), "--add-dir", "D:\\extra",
                                "--conversation", "conv-1"])

    def test_long_prompt_still_goes_through_prompt_md(self):
        sb = Sandbox(self, git=False)
        cfg = json.loads(sb.registry.read_text(encoding="utf-8"))["agents"]["neon"]
        run_dir = sb.dir / "run"
        argv, transport, prompt_arg = runner.plan_command(spec_for(sb, cfg), ["agy.exe"], "x" * 40_000, run_dir)
        self.assertEqual(transport, "file")
        self.assertIn(str(run_dir / "prompt.md"), prompt_arg)
        self.assertEqual(argv[-2:], ["--add-dir", str(run_dir)])


class AgyReportTests(unittest.TestCase):
    def ctx(self, sb: Sandbox, **kw) -> "base.ReadContext":
        values = dict(options={"transcript_path": sb.transcript_template}, requested_model="gemini-4-neon-high",
                      requested_effort=None, conversation_id=None, before={}, run_dir=sb.dir,
                      returncode=0, timed_out=False)
        values.update(kw)
        return base.ReadContext(**values)

    def test_success_json_is_normalised(self):
        sb = Sandbox(self, git=False)
        out = json.dumps({"conversation_id": "c1", "status": "SUCCESS", "response": "hi",
                          "duration_seconds": 1.5, "num_turns": 2, "usage": {"total_tokens": 30},
                          "denied_actions": [{"action": "write_file", "display_name": "Edit"}]})
        r = agy_mod.AgyDriver().read_output(out, self.ctx(sb))
        self.assertTrue(r.parsed)
        self.assertEqual((r.status, r.agent_status, r.conversation_id, r.response),
                         (base.SUCCESS, "SUCCESS", "c1", "hi"))
        self.assertEqual((r.usage, r.usage_scope, r.agent_s, r.num_turns),
                         ({"total_tokens": 30}, "conversation", 1.5, 2))
        self.assertEqual(r.denied_actions, ["write_file (Edit)"])
        self.assertEqual([l["basis"] for l in r.limitations], ["agent_json"])  # the denied_actions field
        self.assertFalse(r.evidence_checked)                                     # no transcript file
        self.assertIn("transcript unavailable", r.evidence_gap)

    def test_failure_and_unreadable_output(self):
        sb = Sandbox(self, git=False)
        driver = agy_mod.AgyDriver()
        r = driver.read_output(json.dumps({"status": "ERROR", "response": "", "error": "boom"}),
                               self.ctx(sb, conversation_id="c0"))
        self.assertEqual((r.status, r.agent_status, r.agent_error, r.conversation_id),
                         (base.FAILED, "ERROR", "boom", "c0"))
        r = driver.read_output("not json", self.ctx(sb))
        self.assertFalse(r.parsed)
        self.assertIsNone(r.status)

    def test_transcript_is_read_from_the_offset_taken_before_the_run(self):
        sb = Sandbox(self, git=False)
        driver = agy_mod.AgyDriver()
        path = Path(sb.transcript_template.replace("{conversation_id}", "c1"))
        path.parent.mkdir(parents=True)
        old = {"step_index": 0, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "other-model"}
        path.write_text(json.dumps(old) + "\n", encoding="utf-8")
        before = driver.before_run({"transcript_path": sb.transcript_template}, "c1")
        self.assertEqual((before["transcript_offset"], before["transcript_of"]), (1, "c1"))
        new = {"step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-high"}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(new) + "\n")
        out = json.dumps({"conversation_id": "c1", "status": "SUCCESS", "response": "ok"})
        r = driver.read_output(out, self.ctx(sb, conversation_id="c1", before=before))
        self.assertTrue(r.evidence_checked)
        self.assertEqual(r.evidence_summary["steps"], 1)
        self.assertEqual(r.limitations, [])     # the earlier run's other model is not this run's


class ResultFieldTests(unittest.TestCase):
    def test_neon_result_fields_are_unchanged(self):
        sb = Sandbox(self)
        r = sb.run("Do the task.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(set(r.data), RESULT_FIELDS_0_12)
        self.assertEqual(r.data["process_exit"], {"mode": "standard", "code": 0})
        self.assertIsNone(r.data["render"])
        self.assertIsNone(r.data["effort"])
        self.assertEqual(r.data["transport"], "argv")
        self.assertEqual(r.data["timing"]["agent_s_scope"], "run")
        self.assertEqual(r.data["conversation_usage"], r.data["usage"])


class StdinDriver(base.Driver):
    """A minimal driver that takes its prompt through stdin."""
    name = "stdin-test"
    prompt_transport = "stdin"

    def build_command(self, exe, inv, prompt_arg):
        return [*exe, "--model", inv.model, *(["--continue", inv.conversation_id] if inv.conversation_id else [])]


class StdinTransportTests(unittest.TestCase):
    def test_plan_command_keeps_the_prompt_off_the_command_line(self):
        sb = Sandbox(self, git=False)
        cfg = json.loads(sb.registry.read_text(encoding="utf-8"))["agents"]["neon"]
        spec = spec_for(sb, cfg)
        driver = StdinDriver()
        with mock.patch.dict(drivers.DRIVERS, {"agy": driver}):
            argv, transport, prompt_arg = runner.plan_command(spec, ["cli.exe"], "x" * 50_000, sb.dir / "run")
        self.assertEqual((argv, transport, prompt_arg), (["cli.exe", "--model", "gemini-4-neon-high"], "stdin", None))
        self.assertEqual(runner.displayed_argv(argv, prompt_arg, transport), argv)

    def test_run_process_passes_stdin_bytes_and_the_environment(self):
        sb = Sandbox(self, git=False)
        text = 'line "one"\n\u4e2d\u6587 \u2713 \U0001F600\nback\\slash\n'
        code = ("import os, sys; data = sys.stdin.buffer.read(); sys.stdout.buffer.write(data); "
                "sys.stderr.write(os.environ.get('XAGENT_TEST_VAR', '<unset>') + '|' "
                "+ os.environ.get('XAGENT_TEST_REMOVED', '<unset>'))")
        env = {k: v for k, v in os.environ.items()}
        env["XAGENT_TEST_VAR"] = "set for the child"
        env.pop("XAGENT_TEST_REMOVED", None)
        with mock.patch.dict(os.environ, {"XAGENT_TEST_REMOVED": "parent only"}):
            r = process.run_process([sys.executable, "-I", "-c", code], sb.dir, 30,
                                    input_bytes=text.encode("utf-8"), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, text.encode("utf-8"))
        self.assertEqual(r.stderr.decode("utf-8"), "set for the child|<unset>")

    def test_without_input_stdin_is_the_null_device(self):
        sb = Sandbox(self, git=False)
        code = "import sys; print(repr(sys.stdin.read()))"
        r = process.run_process([sys.executable, "-I", "-c", code], sb.dir, 30)
        self.assertEqual(r.stdout.decode().strip(), "''")


if __name__ == "__main__":
    unittest.main()
