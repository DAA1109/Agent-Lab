"""Background exit mode (xagent 0.11.0, D140-D141): the process exit status for Claude Code's
background-task notifications, kept apart from the semantic outcome in the result.

In standard mode (the default) the process exits with the semantic exit code, as before. With
--background the process exits 0 for success (0), success with limitations (10) and needs input (11);
incomplete work (13), refusals before the run (2, 3, 12) and genuine failures (1, 4-8, 130) keep their
codes. In both modes the result, run record and index keep the semantic outcome, exit code,
requirements, limitations and alerts unchanged, and record which process exit status applied."""

from __future__ import annotations

import json
import unittest

from tests.helpers import SYNTHETIC_POLICY, Sandbox, import_lib

common = import_lib("common")


def cont(sb: Sandbox, run_id: str, *extra: str, scenario: str = "success", name: str = "next.md"):
    return sb.xagent("continue", run_id, "--brief-file", str(sb.brief("Go on.", name)), *extra, scenario=scenario)


def stored(sb: Sandbox, r) -> dict:
    return json.loads((sb.run_dir(r) / "result.json").read_text(encoding="utf-8"))


class ProcessExitTableTests(unittest.TestCase):
    def test_standard_mode_is_the_semantic_code(self):
        for code in (0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 130):
            with self.subTest(code=code):
                self.assertEqual(common.process_exit(code, "standard"), {"mode": "standard", "code": code})

    def test_background_mode_zero_only_for_success_limitations_and_needs_input(self):
        for code in (0, 10, 11):
            with self.subTest(code=code):
                self.assertEqual(common.process_exit(code, "background")["code"], 0)
        for code in (1, 2, 3, 4, 5, 6, 7, 8, 12, 13, 130):
            with self.subTest(code=code):
                self.assertEqual(common.process_exit(code, "background"), {"mode": "background", "code": code})

    def test_a_changed_status_says_so(self):
        out = common.process_exit(11, "background")
        self.assertIn("semantic exit_code is 11 (needs input)", out["note"])
        self.assertNotIn("note", common.process_exit(0, "background"))


class BackgroundRunTests(unittest.TestCase):
    def check(self, scenario: str, semantic: int, outcome: str, background_code: int, *extra: str, **kw):
        """The same run in both modes: the semantic result is identical, the process status differs only
        where background mode maps it to 0."""
        sb = Sandbox(self)
        standard = sb.run("Do it.", *extra, scenario=scenario, **kw)
        background = sb.run("Do it.", *extra, "--background", scenario=scenario, **kw)
        self.assertEqual((standard.code, standard.data["exit_code"], standard.data["outcome"]),
                         (semantic, semantic, outcome), standard.stdout)
        self.assertEqual((background.code, background.data["exit_code"], background.data["outcome"]),
                         (background_code, semantic, outcome), background.stdout)
        self.assertEqual(standard.data["process_exit"], {"mode": "standard", "code": semantic})
        self.assertEqual((background.data["process_exit"]["mode"], background.data["process_exit"]["code"]),
                         ("background", background_code))
        for key in ("requirements", "requirement_summary", "outcome_reasons", "task_status", "handovers"):
            self.assertEqual(background.data[key], standard.data[key], key)
        self.assertEqual([l["kind"] for l in background.data["limitations"]],
                         [l["kind"] for l in standard.data["limitations"]])
        record = stored(sb, background)
        self.assertEqual((record["exit_code"], record["outcome"], record["process_exit"]["code"]),
                         (semantic, outcome, background_code))
        invocation = json.loads((sb.run_dir(background) / "invocation.json").read_text(encoding="utf-8"))
        self.assertEqual(invocation["process_exit_mode"], "background")
        self.assertIn("background mode", background.stderr)
        index = [json.loads(l) for l in (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(index[-1]["exit_code"], semantic)
        return sb, standard, background

    def test_success(self):
        self.check("success", 0, "success", 0)

    def test_success_with_limitations_exits_zero_and_keeps_its_limitations(self):
        _, _, bg = self.check("self_limitations", 10, "success_with_limitations", 0)
        self.assertIn("self_reported", [l["kind"] for l in bg.data["limitations"]])
        self.assertIn("semantic exit_code is 10", bg.data["process_exit"]["note"])

    def test_needs_input_exits_zero_and_keeps_its_requirement(self):
        _, _, bg = self.check("paused_blocking", 11, "needs_input", 0)
        self.assertEqual(bg.data["requirement_summary"]["current"]["blocking"], 1)
        self.assertEqual(bg.data["task_status"], "paused")

    def test_incomplete_keeps_its_code(self):
        self.check("partial", 13, "incomplete", 13)

    def test_genuine_failures_keep_their_codes(self):
        self.check("nonzero", 6, "failed", 6)              # the agent CLI exited with an error
        self.check("badjson", 7, "failed", 7)              # unreadable output
        self.check("status_error", 8, "failed", 8)         # the agent reported failure

    def test_timeout_keeps_its_code(self):
        self.check("hang", 5, "failed", 5, "--timeout", "1", timeout=60)

    def test_default_is_standard(self):
        sb = Sandbox(self)
        r = sb.run("Do it.", scenario="self_limitations")
        self.assertEqual((r.code, r.data["process_exit"]), (10, {"mode": "standard", "code": 10}))
        self.assertNotIn("background mode", r.stderr)

    def test_dry_run(self):
        sb = Sandbox(self)
        r = sb.run("Do it.", "--background", "--dry-run")
        self.assertEqual((r.code, r.data["process_exit_mode"]), (0, "background"))


class BackgroundRefusalTests(unittest.TestCase):
    def test_usage_error_keeps_its_code(self):
        sb = Sandbox(self)
        r = sb.xagent("run", "neon", "--brief-file", str(sb.dir / "missing.md"), "--background")
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertEqual(r.data["process_exit"], {"mode": "background", "code": 2})

    def test_policy_review_keeps_its_code(self):
        sb = Sandbox(self)
        first = sb.run("Do it.")
        sb.policy_file.write_text(SYNTHETIC_POLICY + "- Rule two: a new rule.\n", encoding="utf-8")
        r = cont(sb, first.data["run_id"], "--background")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
        self.assertEqual(r.data["process_exit"], {"mode": "background", "code": 12})

    def test_usage_gate_refusal_keeps_its_code(self):
        sb = Sandbox(self)
        first = sb.run("Do it.", "--usage-alert", "1")
        r = cont(sb, first.data["run_id"], "--background")
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "usage_review_required"), r.stdout)

    def test_retry_refusal_keeps_its_code(self):
        sb = Sandbox(self)
        ok = sb.run("Do it.")
        r = sb.xagent("retry", ok.data["run_id"], "--background")
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "policy_refused"), r.stdout)


class BackgroundContinuationTests(unittest.TestCase):
    def test_continue_and_retry_take_the_mode_and_do_not_inherit_it(self):
        sb = Sandbox(self)
        first = sb.run("Do it.", "--background", scenario="paused_blocking")
        self.assertEqual((first.code, first.data["exit_code"]), (0, 11))
        second = cont(sb, first.data["run_id"], "--purpose", "requirement-resolved", scenario="self_limitations")
        self.assertEqual((second.code, second.data["process_exit"]["mode"]), (10, "standard"))
        third = cont(sb, second.data["run_id"], "--background", scenario="self_limitations", name="third.md")
        self.assertEqual((third.code, third.data["exit_code"]), (0, 10))
        failed = sb.run("Do it.", scenario="status_error")
        retried = sb.xagent("retry", failed.data["run_id"], "--force", "--background", scenario="self_limitations")
        self.assertEqual((retried.code, retried.data["exit_code"], retried.data["purpose"]), (0, 10, "retry"))

    def test_coordination_alerts_are_unchanged(self):
        sb = Sandbox(self)
        first = sb.run("Do it.", "--usage-alert", "1", "--background")
        self.assertEqual(first.code, 0)
        self.assertEqual([a["kind"] for a in first.data["coordination_alerts"]], ["usage_review"])


class BackgroundCodexTests(unittest.TestCase):
    def test_codex_needs_input_and_failure(self):
        sb = Sandbox(self, codex=True)
        needs = sb.run_codex("x", "--background", scenario="declined_with_requirement")
        self.assertEqual((needs.code, needs.data["exit_code"], needs.data["outcome"]), (0, 11, "needs_input"),
                         needs.stdout)
        self.assertEqual(needs.data["requirement_summary"], {"current": {"blocking": 1}})
        self.assertIn("permission", [l["kind"] for l in needs.data["limitations"]])   # the declined commit
        failed = sb.run_codex("x", "--background", scenario="turn_failed")
        self.assertNotEqual(failed.code, 0)
        self.assertEqual(failed.code, failed.data["exit_code"])
        self.assertEqual(failed.data["outcome"], "failed")


if __name__ == "__main__":
    unittest.main()
