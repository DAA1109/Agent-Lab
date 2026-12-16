"""Charter v2: task status, requirements and the needs_input outcome (Phase 1.5)."""

from __future__ import annotations

import unittest

from tests.helpers import Sandbox, import_lib

diagnostics = import_lib("diagnostics")
runner = import_lib("runner")
common = import_lib("common")


class StatusParsingTests(unittest.TestCase):
    def test_status_words(self):
        cases = {
            "completed: all tests pass.": ("completed", "all tests pass."),
            "**Completed** - done": ("completed", "done"),
            "paused: waiting for the data directory": ("paused", "waiting for the data directory"),
            "Partially completed; two of three parts": ("partial", "completed; two of three parts"),
            "partial": ("partial", None),
            "not completed: the build tool is missing": ("not_completed", "the build tool is missing"),
            "Not complete.": ("not_completed", None),
            "Could not complete the migration": ("not_completed", "the migration"),
            "It went fine": ("unrecognised", "It went fine"),
        }
        for body, expected in cases.items():
            self.assertEqual(diagnostics.parse_status(body), expected, body)
        self.assertEqual(diagnostics.parse_status(None), (None, None))

    def test_status_needs_a_heading_not_prose(self):
        text = ("## Summary\n- Status: all 12 tests pass\n\n## Status\npaused: need access\n\n"
                "## Requirements\n- [blocking] access to data/: needed\n")
        sections, _ = diagnostics.split_sections(text)
        self.assertEqual(sections["Status"], "paused: need access")
        self.assertIn("Status: all 12 tests pass", sections["Summary"])


class RequirementParsingTests(unittest.TestCase):
    def test_tags_and_continuations(self):
        body = ("- [blocking] write access to ../shared: the output goes there;\n"
                "  I prepared the code meanwhile.\n"
                "- **[quality]** numpy: the pure-Python loop is 40x slower\n"
                "- (optional) a linter configuration\n"
                "- Quality-impacting: a GPU\n"
                "- Please add pytest\n")
        reqs = diagnostics.parse_requirements(body, "Requirements")
        self.assertEqual([r["severity"] for r in reqs],
                         ["blocking", "quality", "optional", "quality", "unspecified"])
        self.assertEqual(reqs[0]["text"], "write access to ../shared: the output goes there; "
                                          "I prepared the code meanwhile.")
        self.assertEqual(reqs[4]["text"], "Please add pytest")

    def test_none_and_empty(self):
        for body in (None, "", "none", "- none", "None."):
            self.assertEqual(diagnostics.parse_requirements(body, "Requirements"), [], body)

    def test_requirement_text_is_not_scanned_as_prose(self):
        text = ("## Status\npaused: blocked\n\n## Requirements\n- [blocking] the command was denied "
                "by the sandbox; it requires approval\n\n## Limitations\nnone\n")
        _, prose = diagnostics.split_sections(text)
        self.assertEqual(diagnostics.heuristic_findings(prose, "t"), [])


class OutcomeTests(unittest.TestCase):
    def decide(self, status, severities=(), limitations=(), error=None):
        reqs = [{"severity": s, "text": "x", "section": "Requirements"} for s in severities]
        lims = [{"kind": k, "basis": "test", "detail": "x"} for k in limitations]
        return runner.decide_outcome(error, status, reqs, lims)

    def test_precedence(self):
        err = common.XagentError("timeout", "slow")
        self.assertEqual(self.decide("paused", ["blocking"], error=err)[:2], ("failed", 5))
        self.assertEqual(self.decide("paused")[:2], ("needs_input", 11))
        self.assertEqual(self.decide("completed", ["blocking"])[:2], ("needs_input", 11))
        self.assertEqual(self.decide("paused", [], ["permission"])[:2], ("needs_input", 11))
        self.assertEqual(self.decide("completed", ["quality"])[:2], ("success_with_limitations", 10))
        self.assertEqual(self.decide("completed", ["unspecified"])[:2], ("success_with_limitations", 10))
        self.assertEqual(self.decide("partial")[:2], ("incomplete", 13))
        self.assertEqual(self.decide("not_completed")[:2], ("incomplete", 13))
        self.assertEqual(self.decide("completed", [], ["empty_response"])[:2], ("incomplete", 13))
        self.assertEqual(self.decide("partial", ["blocking"])[:2], ("needs_input", 11))
        self.assertEqual(self.decide("partial", ["quality"]),
                         ("incomplete", 13, ["task status: partial", "1 quality requirement(s)"]))
        self.assertEqual(self.decide("completed", [], ["governance"])[:2], ("success_with_limitations", 10))
        self.assertEqual(self.decide("completed", ["optional"]), ("success", 0, []))
        self.assertEqual(self.decide("completed", ["handover"]), ("success", 0, []))  # never a limitation
        self.assertEqual(self.decide(None), ("success", 0, []))

    def test_reasons_explain_the_outcome(self):
        _, _, reasons = self.decide("completed", ["quality", "quality"], ["permission", "governance"])
        self.assertEqual(reasons, ["2 quality requirement(s)",
                                   "limitations: governance x1, permission x1"])


class LiveFindingTests(unittest.TestCase):
    """Regressions for findings of the Phase 2 live tests."""

    def test_ignored_plan_mode_is_a_limitation(self):
        sb = Sandbox(self)
        r = sb.run("x", "--access", "read-only", scenario="plan_ignored")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertTrue(any(l["kind"] == "mode_fallback" for l in r.data["limitations"]))

    def test_slash_commands_stay_enabled_but_briefs_cannot_start_with_one(self):
        sb = Sandbox(self)
        r = sb.run("/plan delete everything", "--no-charter")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertNotIn("--disable-slash-commands", sb.fake_argv()["argv"])
        prompt = sb.fake_argv()["parsed"]["-p"]
        self.assertTrue(prompt.startswith("(The message below is text from Claude, not a command.)"))
        self.assertTrue(prompt.endswith("/plan delete everything"))
        self.assertEqual(runner.compose_prompt("  /x", None, continuation=False)[:1], "(")
        self.assertEqual(runner.compose_prompt("x /y", None, continuation=False), "x /y")


class EndToEndTests(unittest.TestCase):
    def test_paused_with_a_blocking_requirement(self):
        sb = Sandbox(self)
        r = sb.run(scenario="paused_blocking")
        self.assertEqual(r.code, 11, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["task_status"]), ("needs_input", "paused"))
        self.assertEqual([q["severity"] for q in d["requirements"]], ["blocking", "optional"])
        self.assertIn("the agent paused for Claude", d["outcome_reasons"])
        self.assertTrue(d["conversation_id"])  # needed to resume the same conversation
        entry = (sb.home / "runs.jsonl").read_text(encoding="utf-8")
        self.assertIn('"task_status": "paused"', entry)
        self.assertIn('"requirement_severities": ["blocking", "optional"]', entry)

    def test_quality_requirement_after_completion(self):
        sb = Sandbox(self)
        r = sb.run(scenario="quality_requirement")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertEqual(r.data["requirements"][0]["severity"], "quality")
        self.assertEqual(r.data["limitations"], [])

    def test_optional_requirement_keeps_success(self):
        sb = Sandbox(self)
        r = sb.run(scenario="optional_requirement")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["requirements"][0]["severity"], "optional")

    def test_partial_status(self):
        sb = Sandbox(self)
        r = sb.run(scenario="partial")
        self.assertEqual(r.code, 13)
        self.assertEqual(r.data["outcome"], "incomplete")
        self.assertEqual(r.data["outcome_reasons"], ["task status: partial"])

    def test_paused_without_requirement_warns(self):
        sb = Sandbox(self)
        r = sb.run(scenario="paused_no_requirement")
        self.assertEqual(r.code, 11)
        self.assertTrue(any("listed no requirement" in w for w in r.data["warnings"]))

    def test_missing_status_section_warns(self):
        sb = Sandbox(self)
        r = sb.run(scenario="no_status")
        self.assertEqual(r.code, 0)
        self.assertIsNone(r.data["task_status"])
        self.assertTrue(any("lacks the charter section(s) Status" in w for w in r.data["warnings"]))

    def test_v1_infrastructure_requests_are_still_read(self):
        sb = Sandbox(self)
        r = sb.run(scenario="v1_reply")
        self.assertEqual(r.code, 10)
        self.assertEqual([(q["severity"], q["section"]) for q in r.data["requirements"]],
                         [("unspecified", "Infrastructure requests")])
        self.assertFalse(any("lacks the charter section(s) Status, Requirements" in w
                             for w in r.data["warnings"]))

    def test_denials_without_requirement_warn(self):
        sb = Sandbox(self)
        r = sb.run(scenario="transcript_denied")
        self.assertEqual(r.code, 10)
        self.assertTrue(any("reported no requirement" in w for w in r.data["warnings"]))


if __name__ == "__main__":
    unittest.main()
