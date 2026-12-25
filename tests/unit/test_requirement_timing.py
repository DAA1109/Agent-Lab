"""H1 (xagent 0.9.0, charter v8): requirement importance and timing.

The DCGG LP pilot's four planning calls (17 Dec 2026) each completed their read-only task, yet three
ended with exit 11 (needs input): the agents tagged what the later build stage would need as
[blocking], and xagent counted every [blocking] item against the current run. Importance (blocking,
quality, optional) is now independent of timing: current (needed for the assigned task) or future
(needed for a later stage or task). Only current requirements affect a run's outcome; a tag without a
timing counts as current, and xagent never infers a timing from the wording.
"""

from __future__ import annotations

import unittest

from tests.helpers import ROOT, Sandbox, import_lib

diagnostics = import_lib("diagnostics")
runner = import_lib("runner")
config = import_lib("config")

# The Requirements sections of the pilot's planning replies, as recorded (C1, N1, N2; C2 listed only
# a handover). The agents stated each item's stage in words, but tagged none with a timing.
PILOT_C1 = ("For the subsequent build phase only.\n\n"
            "- [blocking] User approval and writable access to the assigned `app/variants/` folders are needed "
            "before implementation. The design work is complete.\n"
            "- [blocking] Claude should establish the shared renderer interface and provide access to `review/` "
            "for the planned continuation and evidence submission.\n"
            "- [quality] Provide repeatable native-resolution Edge captures at controlled replay ticks so that "
            "layering, legibility and motion can be refined against actual output.\n"
            "- [handover] Claude owns shared build integration, environment administration and final validation "
            "of the combined standalone page.")
PILOT_N1 = ("- [blocking] Write access to `pilot/prototype/app/variants/n1_*/`, `n2_*/` (and "
            "`pilot/prototype/review/` on continuation) plus Python 3.13 execution permission for the "
            "post-approval build phase: required to author studies and run `build.py`/`unittest`; none needed "
            "during this read-only planning round.\n"
            "- [blocking] Agreed `StudySpec` interface and shared comparison harness from Claude before parallel "
            "implementation starts: ensures A1, A2, N1, and N2 integrate cleanly without collisions or rework.\n"
            "- [quality] Headless browser screenshot capability (or Claude-run render captures in `review/`) "
            "during the build phase.\n"
            "- [optional] Exact filenames for `baseline/DCGG-LP/previews/` stills and GIFs (or directory listing) "
            "if visual review of the animated GIFs is desired before implementation.")
PILOT_N2 = ("- [blocking] Same build-phase requirements from round 1 remain open until implementation approval: "
            "write access to `pilot/prototype/app/variants/n1-garden-conservatory/`, `n2-storybook-workshop/`, "
            "Python 3.13 execution for `build.py`/`unittest`, and Claude's implemented v0 shared engine.\n"
            "- [quality] Access to Claude's headless Edge capture helper (or Claude-rendered PNGs in `review/`) "
            "during build to inspect N1 and N2 visually via `read_file`.")


def parse(body):
    return diagnostics.parse_requirements(body, "Requirements")


def outcome(status, requirements, limitations=()):
    lims = [{"kind": k, "basis": "test", "detail": "x"} for k in limitations]
    return runner.decide_outcome(None, status, [r for r in requirements if r["severity"] != "handover"], lims)


def retag(body, timing):
    """The same items with the timing their own text states, as charter v8 asks agents to tag them."""
    for importance in ("blocking", "quality", "optional"):
        body = body.replace(f"- [{importance}]", f"- [{importance}, {timing}]")
    return body


class TagParsingTests(unittest.TestCase):
    def test_importance_and_timing_in_any_order(self):
        reqs = parse("- [blocking, future] a\n- [future blocking] b\n- [quality: current] c\n"
                     "- [blocking:next-stage] d\n- **[quality, future]** e\n- (optional/later) f\n"
                     "- [blocking - current] g")
        self.assertEqual([(r["severity"], r["timing"], r["timing_basis"]) for r in reqs],
                         [("blocking", "future", "tag"), ("blocking", "future", "tag"),
                          ("quality", "current", "tag"), ("blocking", "future", "tag"),
                          ("quality", "future", "tag"), ("optional", "future", "tag"),
                          ("blocking", "current", "tag")])
        self.assertEqual([r["text"] for r in reqs], list("abcdefg"))

    def test_a_tag_without_timing_is_current(self):
        reqs = parse("- [blocking] a\n- **[quality]** b\n- Quality-impacting: c\n- (optional) d\n- [handover] e")
        self.assertEqual({(r["timing"], r["timing_basis"]) for r in reqs}, {("current", "default")})
        self.assertEqual([r["severity"] for r in reqs], ["blocking", "quality", "quality", "optional", "handover"])

    def test_wording_never_sets_the_timing(self):
        """An item that says "for the later build phase" in its text, without a timing tag, is current."""
        reqs = parse("- [blocking] write access for the subsequent build phase only; not needed now")
        self.assertEqual((reqs[0]["timing"], reqs[0]["timing_basis"]), ("current", "default"))
        reqs = parse("For the subsequent build phase only.\n\n- [blocking] write access")
        self.assertEqual([(r["severity"], r["timing"]) for r in reqs],
                         [("unspecified", "current"), ("blocking", "current")])

    def test_conflicting_tags_are_resolved_conservatively(self):
        reqs = parse("- [blocking, optional] a\n- [quality, current, future] b\n- [optional, quality, later] c")
        self.assertEqual([(r["severity"], r["timing"]) for r in reqs],
                         [("blocking", "current"), ("quality", "current"), ("quality", "future")])
        self.assertIn("counted as blocking", reqs[0]["tag_note"])
        self.assertIn("counted as current", reqs[1]["tag_note"])

    def test_timing_alone_and_unknown_words(self):
        reqs = parse("- [future] a later need\n- [see notes] not a tag\n- [blocking, soon] write access\n"
                     "- [future, maybe] not a tag either")
        self.assertEqual([(r["severity"], r["timing"]) for r in reqs],
                         [("unspecified", "future"), ("unspecified", "current"), ("blocking", "current"),
                          ("unspecified", "current")])
        self.assertEqual(reqs[1]["text"], "[see notes] not a tag")
        self.assertEqual(reqs[2]["text"], "write access")
        self.assertIn("unrecognised word(s) in the tag (soon)", reqs[2]["tag_note"])


class OutcomeTests(unittest.TestCase):
    def test_future_requirements_never_need_input(self):
        for importance in ("blocking", "quality", "optional", "unspecified"):
            reqs = [{"severity": importance, "timing": "future", "text": "x", "section": "Requirements"}]
            self.assertEqual(outcome("completed", reqs)[:2], ("success", 0), importance)

    def test_current_requirements_keep_their_effect(self):
        def req(sev, timing="current"):
            return {"severity": sev, "timing": timing, "text": sev, "section": "Requirements"}
        self.assertEqual(outcome("completed", [req("blocking")])[:2], ("needs_input", 11))
        self.assertEqual(outcome("completed", [req("quality")])[:2], ("success_with_limitations", 10))
        self.assertEqual(outcome("completed", [req("optional")])[:2], ("success", 0))
        self.assertEqual(outcome("completed", [req("blocking", "future"), req("blocking")])[2],
                         ["1 blocking requirement(s)"])
        # Genuine limitations, a pause and incomplete work still count with future requirements.
        self.assertEqual(outcome("completed", [req("blocking", "future")], ["permission"])[:2],
                         ("success_with_limitations", 10))
        self.assertEqual(outcome("paused", [req("blocking", "future")])[:2], ("needs_input", 11))
        self.assertEqual(outcome("partial", [req("quality", "future")])[:2], ("incomplete", 13))

    def test_records_without_timing_are_current(self):
        old = [{"severity": "blocking", "text": "x", "section": "Requirements"}]   # a 0.8.0 record
        self.assertEqual(outcome("completed", old)[:2], ("needs_input", 11))
        self.assertEqual(diagnostics.requirement_summary(old), {"current": {"blocking": 1}})

    def test_repeated_future_requirements_raise_no_alert(self):
        limits = dict(config.COORDINATION_DEFAULTS)

        def run(timing):
            return {"root_run_id": "r1", "task_status": "completed", "usage": None, "timing": {"wall_s": 1},
                    "requirements": [{"severity": "blocking", "timing": timing, "text": "write access to app/",
                                      "section": "Requirements"}]}
        parent = {**run("future"), "run_id": "r1", "chain": {"root_run_id": "r1", "runs": 1, "total_tokens": 0,
                                                              "wall_s": 1, "requirement_repeats": 0}}
        _, alerts = runner.chain_summary(parent, run("future"), limits)
        self.assertEqual(alerts, [])
        parent = {**run("current"), "run_id": "r1", "chain": {"root_run_id": "r1", "runs": 1, "total_tokens": 0,
                                                               "wall_s": 1, "requirement_repeats": 1}}
        _, alerts = runner.chain_summary(parent, run("current"), limits)
        self.assertEqual([a["kind"] for a in alerts], ["repeated_requirement"])


class PilotPlanningCallTests(unittest.TestCase):
    """The pilot's planning calls C1, N1 and N2 (each reply: Status completed, no file changed)."""

    def test_as_recorded_they_still_need_input(self):
        """Untagged timing stays current: the revised logic does not reinterpret recorded replies."""
        for name, body in (("C1", PILOT_C1), ("N1", PILOT_N1), ("N2", PILOT_N2)):
            reqs = parse(body)
            self.assertTrue(all(r["timing"] == "current" for r in reqs), name)
            self.assertEqual(outcome("completed", reqs)[:2], ("needs_input", 11), name)
            warnings = runner.reply_warnings({s: "x" for s in diagnostics.REQUIRED_SECTIONS}, "completed", None,
                                             [r for r in reqs if r["severity"] != "handover"])
            self.assertTrue(any("without a timing" in w for w in warnings), name)

    def test_tagged_as_their_text_states_they_complete(self):
        """Tagged future, as their own words place them (charter v8), the completed consultations are
        complete: C1 keeps its untagged lead-in line, an unspecified current item (exit 10)."""
        expected = {"C1": ("success_with_limitations", 10), "N1": ("success", 0), "N2": ("success", 0)}
        for name, body in (("C1", PILOT_C1), ("N1", PILOT_N1), ("N2", PILOT_N2)):
            reqs = parse(retag(body, "future"))
            self.assertEqual(outcome("completed", reqs)[:2], expected[name], name)
            summary = diagnostics.requirement_summary([r for r in reqs if r["severity"] != "handover"])
            self.assertIn("blocking", summary["future"], name)


class EndToEndTests(unittest.TestCase):
    def test_neon_planning_round_with_future_requirements(self):
        sb = Sandbox(self)
        r = sb.run(scenario="future_requirements")
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual([(q["severity"], q["timing"]) for q in d["requirements"]],
                         [("blocking", "future"), ("quality", "future"), ("optional", "current")])
        self.assertEqual(d["requirement_summary"],
                         {"future": {"blocking": 1, "quality": 1}, "current": {"optional": 1}})
        self.assertEqual(d["outcome_reasons"], [])
        entry = (sb.home / "runs.jsonl").read_text(encoding="utf-8")
        self.assertIn('"requirement_severities": ["optional"]', entry)
        self.assertIn('"future_requirement_severities": ["blocking", "quality"]', entry)

    def test_completed_with_untimed_blocking_requirement(self):
        sb = Sandbox(self)
        r = sb.run(scenario="completed_untimed_blocking")
        self.assertEqual(r.code, 11, r.stdout)
        self.assertTrue(any("without a timing" in w and "does not reclassify" in w for w in r.data["warnings"]))

    def test_pausing_for_a_future_requirement_still_pauses(self):
        sb = Sandbox(self)
        r = sb.run(scenario="paused_future_only")
        self.assertEqual(r.code, 11, r.stdout)
        self.assertEqual(r.data["outcome_reasons"], ["the agent paused for Claude"])
        self.assertTrue(any("only requirements for a later stage" in w for w in r.data["warnings"]))

    def test_current_and_future_blocking(self):
        sb = Sandbox(self)
        r = sb.run(scenario="current_and_future")
        self.assertEqual(r.code, 11, r.stdout)
        self.assertIn("1 blocking requirement(s)", r.data["outcome_reasons"])
        self.assertEqual(r.data["requirement_summary"], {"current": {"blocking": 1}, "future": {"blocking": 1}})

    def test_codex_planning_round_with_future_requirements(self):
        sb = Sandbox(self, codex=True)
        r = sb.run_codex(scenario="future_requirements")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["requirement_summary"], {"future": {"blocking": 1, "quality": 1}})


class CharterTests(unittest.TestCase):
    def test_charter_v8_states_timing_and_handling(self):
        charter, meta = config.load_charter()
        self.assertEqual(meta["version"], "10")   # v9 and v10 (0.12.0) left this part as it was
        for text in ("judged against the task this brief assigns you",
                     "A tag without a timing counts as current",
                     "never to avoid an interruption. If you are unsure, it is current",
                     "Current blocking: pause the affected work",
                     "Do not adopt the inferior workaround on your own, and never silently",
                     "continue the work it does not affect",
                     "Current optional: continue normally and report the suggestion",
                     "It does not stop or limit your current task: do not pause for it",
                     "`- [importance, timing] what is needed",
                     "only where the brief says the user has already authorised that trade-off",
                     "Neither you nor Claude may accept a material reduction in the agreed quality or "
                     "methodological standards otherwise"):
            self.assertIn(text, charter)
        self.assertNotIn("the brief or Claude has accepted it", charter)

    def test_skill_revisits_future_requirements_and_keeps_quality(self):
        """The user's review of H1 (2026-12-18): exit 11 is coordination with Claude; future
        requirements are revisited at the next stage; no unauthorised quality reduction."""
        skill = " ".join((ROOT / "src" / "external-agents" / "SKILL.md").read_text(encoding="utf-8").split())
        for text in ("Coordination with you, not automatically with the user",
                     "**Moving to the next stage.**", "Those the new stage needs are now current",
                     "unless the user has already authorised that trade-off",
                     "A technically equivalent alternative may be adopted where evidence shows"):
            self.assertIn(text, skill)


if __name__ == "__main__":
    unittest.main()
