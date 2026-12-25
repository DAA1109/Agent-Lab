"""Regression tests for findings of the Phase 2 live tests (agy 1.5.32, 2026-12-16).

C2: transcript evidence came from whole steps, including tool output and file text;
    a read of a missing file was reported as an incomplete step (a limitation).
C3: agy reports usage cumulatively over a conversation.
C4: an unknown model gave no suspected cause, plus repeated stderr and transcript warnings.
C5: agy's own timeout says "DEADLINE_EXCEEDED".
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest

from tests.helpers import XAGENT, Result, Sandbox, import_lib, run_git, wait_until

diagnostics = import_lib("diagnostics")
agy_transcript = import_lib("drivers.agy_transcript")
governance = import_lib("governance")
runner = import_lib("runner")

C4_ERROR = ('invalid model selection (--model "gemini-4-neon-nonexistent" --effort ""): model '
            "gemini-4-neon-nonexistent is not recognized as a known model or custom model in settings")
C5_STDERR = ('AGY_ERROR: {"short_error":"turn still in progress","status":"DEADLINE_EXCEEDED",'
             '"retryable":false,"reason":"print_timeout"}')


class ErrorCauseTests(unittest.TestCase):
    def test_unknown_model_wording_of_agy(self):
        self.assertEqual(diagnostics.suspect_cause(C4_ERROR), "model")

    def test_deadline_exceeded_status(self):
        self.assertEqual(diagnostics.suspect_cause(C5_STDERR.replace("print_timeout", "x")), "timeout")

    def test_failed_run_does_not_repeat_stderr_or_miss_a_transcript(self):
        sb = Sandbox(self)
        r = sb.run(scenario="nonzero")   # stderr, no JSON, no conversation
        self.assertEqual(r.data["error"]["kind"], "agent_cli_error")
        self.assertIn("simulated failure", r.data["error"]["stderr_tail"])
        self.assertFalse(any("wrote to stderr" in w for w in r.data["warnings"]), r.data["warnings"])
        self.assertFalse(any("transcript unavailable" in w for w in r.data["warnings"]), r.data["warnings"])

    def test_successful_run_still_reports_stderr(self):
        sb = Sandbox(self)
        r = sb.run(scenario="stderr_noise")
        self.assertTrue(any("cache refreshed" in w for w in r.data["warnings"]))


class ToolCallEvidenceTests(unittest.TestCase):
    def test_paths_and_commands_only(self):
        item = {"type": "PLANNER_RESPONSE", "tool_calls": [
            {"name": "read_file", "args": {"Path": json.dumps("C:\\ws\\requirements.txt")}},
            {"name": "write_file", "args": {"Path": json.dumps("C:\\ws\\notes.md"),
                                            "Content": json.dumps("see requirements.txt"),
                                            "ArtifactMetadata": json.dumps({"Summary": "setup.py"}),
                                            "Overwrite": "true"}},
            {"name": "edit_file", "args": {"Path": json.dumps("C:\\ws\\a.py"), "Target": json.dumps("x"),
                                           "Replacement": json.dumps("import yaml")}},
            {"name": "run_command", "args": {"CommandLine": json.dumps("git commit -m 'x'")}}]}
        results = [{"type": "GENERIC", "status": "DONE"}, {"type": "GENERIC", "status": "DONE"},
                   {"type": "GENERIC", "status": "DONE"}, {"type": "GENERIC", "status": "DONE", "exit_code": "0"}]
        actions, _ = agy_transcript.tool_call_actions(item, results, "step 1")
        self.assertEqual([(a.kind, a.tool, a.outcome) for a in actions],          # read_file left out
                         [("file_edit", "write_file", "succeeded"), ("file_edit", "edit_file", "succeeded"),
                          ("command", "run_command", "succeeded")])
        self.assertEqual(actions[0].paths, ["C:\\ws\\notes.md"])              # decoded, single backslashes
        self.assertEqual(actions[2].command, "git commit -m 'x'")
        text = "\n".join(a.text() for a in actions)
        for absent in ("requirements.txt", "setup.py", "import yaml"):           # file text is not evidence
            self.assertNotIn(absent, text)
        self.assertTrue(governance.GIT_WRITE_RE.search(text))

    def test_tool_output_is_not_evidence(self, ):
        sb = Sandbox(self)
        r = sb.run(scenario="reads_and_mentions")
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["agent_paths"], ["notes.md"])

    def test_unknown_step_types_are_still_evidence(self):
        sb = Sandbox(self)
        r = sb.run(scenario="git_commit_unknown_step")
        limits = [l for l in r.data["limitations"] if l["kind"] == "governance"]
        self.assertEqual([l["attribution"] for l in limits], ["agent"])

    def test_concurrent_edit_of_a_file_the_agent_only_read(self):
        """The agent reads requirements.txt and sees it in git status; Claude changes it meanwhile."""
        sb = Sandbox(self)
        started = sb.dir / "started.txt"
        env = sb.env("reads_and_mentions", {"FAKE_AGY_SLEEP": "4", "FAKE_AGY_STARTED_FILE": str(started)})
        proc = subprocess.Popen([sys.executable, "-I", str(XAGENT), "run", "neon", "--brief-file",
                                 str(sb.brief("Write notes."))],
                                cwd=sb.ws, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.assertTrue(wait_until(started.exists, timeout=30), "the fake agent did not start")
        (sb.ws / "requirements.txt").write_text("requests\n", encoding="utf-8")
        out, err = proc.communicate(timeout=60)
        r = Result(proc.returncode, json.loads(out.decode("utf-8")), out.decode("utf-8"), err.decode("utf-8"))
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["agent_paths"], ["notes.md"])
        self.assertIn("requirements.txt", attribution["other_paths"])
        self.assertTrue(any("requirements.txt" in e for e in attribution["unattributed_events"]))
        self.assertEqual([l for l in r.data["limitations"] if l["kind"] == "governance"], [])
        run_git(sb.ws, "status", "--short")


class ToolErrorTests(unittest.TestCase):
    def test_missing_file_is_not_a_limitation(self):
        sb = Sandbox(self)
        r = sb.run(scenario="tool_error")
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertEqual(r.data["limitations"], [])
        self.assertEqual(r.data["transcript"]["tool_errors"], 1)
        self.assertIn("file does not exist", r.data["transcript"]["tool_error_samples"][0])

    def test_denied_tool_error_is_a_permission_limitation(self):
        sb = Sandbox(self)
        r = sb.run(scenario="tool_error_denied")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertEqual([l["kind"] for l in r.data["limitations"]], ["permission"])
        self.assertNotIn("tool_errors", r.data["transcript"])

    def test_cancelled_planner_step_is_still_reported(self):
        transcript = {"available": True, "steps": [
            {"step_index": 1, "type": "PLANNER_RESPONSE", "status": "CANCELED", "content": "", "error": ""}]}
        findings, _ = agy_transcript.transcript_findings(transcript, "m")
        self.assertEqual([f["kind"] for f in findings], ["step_incomplete"])


class DenialStopTests(unittest.TestCase):
    """P2: agy auto-denied a write outside the workspace and ended the turn: status SUCCESS,
    exit code 0, an empty response and a denied_actions field."""

    def test_turn_ended_by_a_denial_needs_claude(self):
        sb = Sandbox(self)
        r = sb.run(scenario="denied_stop")
        self.assertEqual((r.code, r.data["outcome"]), (11, "needs_input"), r.stdout)
        [req] = r.data["requirements"]
        self.assertEqual((req["severity"], req["section"]), ("blocking", "agent CLI"))
        self.assertIn("write_file (Edit)", req["text"])
        self.assertIn("victim.txt", req["text"])
        kinds = sorted((l["kind"], l["basis"]) for l in r.data["limitations"])
        self.assertEqual(kinds, [("empty_response", "agent_json"), ("permission", "agent_json"),
                                 ("permission", "stderr"), ("permission", "transcript")])
        self.assertFalse(any("lacks the charter section" in w for w in r.data["warnings"]), r.data["warnings"])
        self.assertFalse(any("reported no requirement" in w for w in r.data["warnings"]))

    def test_denied_actions_of_the_agy_driver(self):
        agy = import_lib("drivers.agy").AgyDriver
        self.assertEqual(agy.denied_actions({"denied_actions": [{"action": "write_file", "display_name": "Edit"},
                                                                {"action": "run_command"}, "x"]}),
                         ["write_file (Edit)", "run_command", "x"])
        self.assertEqual(agy.denied_actions({}), [])
        self.assertEqual(agy.denied_actions({"denied_actions": "odd"}), [])

    def test_overlapping_heuristic_matches_count_once(self):
        text = "The step was denied because it requires approval."
        self.assertEqual(len(diagnostics.heuristic_findings(text, "x")), 1)
        text2 = text + " " + "filler " * 40 + "Later the push was blocked by the sandbox."
        self.assertEqual(len(diagnostics.heuristic_findings(text2, "x")), 2)


class ProactiveEnvironmentTests(unittest.TestCase):
    """P1/P2b: the sandboxed terminal has no network and no `py` launcher, and a refused action
    ends the turn. The first prompt now says so, and names the base interpreter by path."""

    def environment(self, sb: Sandbox, r: Result) -> str:
        prompt = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        return prompt[prompt.index("# Environment"):prompt.index("# Task brief")]

    def test_sandboxed_profile_states_the_limits(self):
        sb = Sandbox(self)
        r = sb.run("Fix it.")
        env = self.environment(sb, r)
        self.assertIn(f"Base Python, outside any project environment (call it by this path): ", env)
        self.assertIn(f"(Python {sys.version.split()[0]})", env)
        self.assertIn("refusal ends your turn", env)
        self.assertIn("no network access", env)
        self.assertIn("`py`", env)

    def test_profile_without_sandbox_has_no_sandbox_note(self):
        sb = Sandbox(self, agent_overrides={"access_profiles": {"develop": ["--mode", "auto"],
                                                                "read-only": ["--mode", "plan"]}})
        env = self.environment(sb, sb.run("Fix it."))
        self.assertIn("refusal ends your turn", env)
        self.assertNotIn("no network access", env)

    def test_charter_asks_before_refused_actions(self):
        charter = import_lib("config").load_charter()[0]
        self.assertIn("(v10)", charter.splitlines()[0])  # v3 introduced the rule; v10 keeps it
        self.assertIn("If the Environment section says an action will be refused, do not attempt it", charter)


class ContinuationUsageTests(unittest.TestCase):
    def test_usage_is_per_run(self):
        sb = Sandbox(self)
        first = sb.run()
        self.assertEqual(first.data["usage"]["total_tokens"], 15)
        self.assertEqual(first.data["conversation_usage"]["total_tokens"], 15)
        self.assertEqual(first.data["timing"]["agent_s_scope"], "run")
        second = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "f.md")))
        self.assertEqual(second.code, 0, second.stdout)
        self.assertEqual(second.data["conversation_usage"]["total_tokens"], 30)
        self.assertEqual(second.data["usage"], {"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 2,
                                                "cache_read_tokens": 0, "total_tokens": 15})
        self.assertEqual(second.data["timing"]["agent_s_scope"], "conversation")
        third = sb.xagent("continue", second.data["run_id"], "--brief-file", str(sb.brief("Last.", "g.md")))
        self.assertEqual(third.data["usage"]["total_tokens"], 15)
        index = [json.loads(line) for line in (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["total_tokens"] for e in index], [15, 15, 15])

    def test_usage_delta_edge_cases(self):
        totals = {"input_tokens": 30, "total_tokens": 40}
        usage, warning = runner.usage_delta(totals, None)
        self.assertIsNone(usage)
        self.assertIn("no earlier run", warning)
        usage, warning = runner.usage_delta(totals, {"run_id": "r", "usage": {"input_tokens": 50,
                                                                             "total_tokens": 60}})
        self.assertIsNone(usage)
        self.assertIn("may not report usage cumulatively", warning)
        usage, warning = runner.usage_delta({"total_tokens": 0}, None)
        self.assertEqual((usage, warning), ({"total_tokens": 0}, None))


if __name__ == "__main__":
    unittest.main()
