"""Failure handling: every failure is classified, recorded and reported, never hidden."""

from __future__ import annotations

import json
import os
import sys
import unittest

from tests.helpers import Sandbox, force_kill, pid_alive, wait_until


class FailureTests(unittest.TestCase):
    def assert_recorded(self, sb, r):
        run_dir = sb.run_dir(r)
        self.assertTrue((run_dir / "result.json").is_file())
        self.assertTrue((run_dir / "stdout.raw").is_file())
        last = json.loads((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((last["run_id"], last["outcome"]), (r.data["run_id"], "failed"))

    def test_nonzero_exit(self):
        sb = Sandbox(self)
        r = sb.run(scenario="nonzero")
        self.assertEqual((r.code, r.data["outcome"]), (6, "failed"))
        self.assertEqual(r.data["error"]["kind"], "agent_cli_error")
        self.assertIn("simulated failure", r.data["error"]["stderr_tail"])
        self.assert_recorded(sb, r)

    def test_error_json_with_nonzero_exit(self):
        sb = Sandbox(self)
        r = sb.run(scenario="nonzero_json_error")
        self.assertEqual(r.code, 6)
        self.assertIn("not found", r.data["error"]["message"])
        self.assertEqual(r.data["error"]["suspected_cause"], "conversation_not_found")

    def test_output_that_is_not_json(self):
        sb = Sandbox(self)
        r = sb.run(scenario="badjson")
        self.assertEqual((r.code, r.data["error"]["kind"]), (7, "invalid_output"))
        self.assertEqual((sb.run_dir(r) / "stdout.raw").read_bytes().strip(), b"this is not json")
        self.assert_recorded(sb, r)

    def test_unexpected_json_shape_is_a_warning(self):
        sb = Sandbox(self)
        r = sb.run(scenario="drift")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("lacks expected fields" in w for w in r.data["warnings"]))

    def test_agent_reports_failure(self):
        sb = Sandbox(self)
        r = sb.run(scenario="status_error")
        self.assertEqual((r.code, r.data["error"]["kind"]), (8, "agent_failed"))

    def test_agent_side_timeout(self):
        sb = Sandbox(self)
        r = sb.run(scenario="print_timeout")
        self.assertEqual((r.code, r.data["error"]["kind"]), (5, "timeout"))
        self.assertEqual(r.data["error"]["basis"], "heuristic")

    def test_executable_missing(self):
        missing = "C:/nowhere/agy.exe" if os.name == "nt" else "/nowhere/agy"
        sb = Sandbox(self, agent_overrides={"executable": missing})
        r = sb.run()
        self.assertEqual((r.code, r.data["error"]["kind"]), (4, "cli_not_found"))

    def test_hard_timeout_stops_the_whole_process_tree(self):
        sb = Sandbox(self)
        r = sb.run("x", "--timeout", "1", scenario="hang", timeout=60)
        pids = [int(p) for p in sb.pid_file.read_text(encoding="utf-8").split()]
        for pid in pids:
            self.addCleanup(force_kill, pid)
        self.assertEqual((r.code, r.data["error"]["kind"]), (5, "timeout"), r.stdout)
        self.assertLess(r.data["timing"]["wall_s"], 20)
        for pid in pids:
            self.assertTrue(wait_until(lambda: not pid_alive(pid)), f"process {pid} survived")
        self.assert_recorded(sb, r)


class DetectionEndToEndTests(unittest.TestCase):
    """Soft failures: the agent says SUCCESS, but something was denied or is missing."""

    def kinds(self, r):
        return {(l["kind"], l["basis"]) for l in r.data["limitations"]}

    def test_denied_step_in_transcript(self):
        sb = Sandbox(self)
        r = sb.run(scenario="transcript_denied")
        self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"))
        self.assertIn(("permission", "transcript"), self.kinds(r))
        self.assertTrue(any("RUN_COMMAND" in l["detail"] for l in r.data["limitations"]))

    def test_model_mismatch(self):
        sb = Sandbox(self)
        r = sb.run(scenario="model_mismatch")
        self.assertEqual(r.code, 10)
        self.assertIn(("model_mismatch", "transcript"), self.kinds(r))

    def test_self_reported_limitations_and_requirements(self):
        sb = Sandbox(self)
        r = sb.run(scenario="self_limitations")
        self.assertEqual(r.code, 10)
        self.assertIn(("self_reported", "agent_report"), self.kinds(r))
        self.assertEqual([(q["severity"], "pytest" in q["text"]) for q in r.data["requirements"]],
                         [("optional", True)])

    def test_heuristic_denial_in_prose(self):
        sb = Sandbox(self)
        r = sb.run(scenario="heuristic_denial")
        self.assertEqual(r.code, 10)
        self.assertIn(("permission", "heuristic"), self.kinds(r))
        self.assertTrue(any("lacks the charter section" in w for w in r.data["warnings"]))

    def test_code_blocks_do_not_trigger_heuristics(self):
        sb = Sandbox(self)
        r = sb.run(scenario="code_block_only")
        self.assertEqual(r.code, 0, r.stdout)

    def test_denial_fields_in_agent_json(self):
        sb = Sandbox(self)
        r = sb.run(scenario="json_denials")
        self.assertEqual(r.code, 10)
        self.assertIn(("permission", "agent_json"), self.kinds(r))

    def test_empty_response(self):
        sb = Sandbox(self)
        r = sb.run(scenario="empty")
        self.assertEqual(r.code, 13)  # an empty "successful" reply is incomplete execution
        self.assertEqual(r.data["outcome"], "incomplete")
        self.assertIn(("empty_response", "agent_json"), self.kinds(r))

    def test_mode_fallback_on_stderr(self):
        sb = Sandbox(self)
        r = sb.run(scenario="mode_fallback")
        self.assertEqual(r.code, 10)
        self.assertIn(("mode_fallback", "stderr"), self.kinds(r))

    def test_other_stderr_text_is_a_warning(self):
        sb = Sandbox(self)
        r = sb.run(scenario="stderr_noise")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("stderr" in w for w in r.data["warnings"]))

    def test_missing_transcript_is_reported(self):
        sb = Sandbox(self)
        r = sb.run(scenario="no_transcript")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertFalse(r.data["transcript"]["available"])
        self.assertTrue(any("transcript unavailable" in w for w in r.data["warnings"]))


class GovernanceEndToEndTests(unittest.TestCase):
    def details(self, r):
        return " | ".join(l["detail"] for l in r.data["limitations"] if l["kind"] == "governance")

    def test_commit_by_agent_is_flagged(self):
        sb = Sandbox(self)
        r = sb.run(scenario="git_commit")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertIn("HEAD moved", self.details(r))

    def test_ordinary_edit_is_listed_not_flagged(self):
        sb = Sandbox(self)
        r = sb.run(scenario="edit_file")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["workspace_changes"]["changed_paths"], ["edited_by_agent.txt"])

    def test_edit_during_read_only_run_is_flagged(self):
        sb = Sandbox(self)
        r = sb.run("x", "--access", "read-only", scenario="edit_file")
        self.assertEqual(r.code, 10)
        self.assertIn("read-only run", self.details(r))

    def test_infrastructure_file_change_is_flagged(self):
        sb = Sandbox(self)
        r = sb.run(scenario="edit_infra")
        self.assertEqual(r.code, 10)
        self.assertIn("requirements.txt", self.details(r))

    def test_workspace_without_git_is_reported_as_untracked(self):
        sb = Sandbox(self, git=False)
        r = sb.run(scenario="edit_file")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertFalse(r.data["workspace_changes"]["tracked"])
        self.assertTrue(any("not tracked" in w for w in r.data["warnings"]))


if __name__ == "__main__":
    unittest.main()
