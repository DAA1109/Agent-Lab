"""The warning for denied or blocked actions that no current requirement answers (0.11.4; engineering
review R-RUN-02, Razer X2 / N3).

When the adapter finds a denied or blocked action (a `permission` limitation: a declined Codex
command, a denied agy step, a refused write in a command's output, an auto-deny notice, or such a
phrase in the agent's prose) and the reply lists no requirement for the current task, the result
carries a warning to check whether the result relies on a workaround. Up to 0.11.3 its text always
said "the agent reported no requirement", which was not what xagent had found when
- the agent did list requirements, but only for a later stage (X2, N3), so Claude could suspect a
  denial was silently worked around although the agent had recorded what it needs;
- the reply had no Requirements section (for example in a run without the charter), so xagent
  could not read any requirement, which says nothing about whether the agent has one;
- the agent returned no reply text at all.

The warning stays in all of these cases (a current need may be mis-tagged as future, so it is not
suppressed); only its text now says what xagent found. Its condition, the requirement records, the
outcome and the exit code are unchanged: no warning when a current requirement exists (current only,
or current and future mixed), and none without a permission limitation.
"""

from __future__ import annotations

import unittest

from tests.helpers import Sandbox, import_lib
from tests.unit.test_reply_fences import analyse, fenced, reply

runner = import_lib("runner")

DENIED = "denied or blocked actions were detected but "
WORKAROUND = "; check whether the result relies on a workaround"
NONE_REPORTED = DENIED + "the agent reported no requirement" + WORKAROUND      # the 0.11.3 text, kept
NO_SECTION = DENIED + "the reply has no Requirements section, so xagent could read no requirement" + WORKAROUND
NO_REPLY = DENIED + "the agent returned no reply, so xagent could read no requirement" + WORKAROUND


def only_future(n: int) -> str:
    return (DENIED + f"the agent reported {n} requirement(s) for a later stage and none for the current task"
            + WORKAROUND)


# Realistic requirement lists, as agents write them under charter v8.
FUTURE_ONLY = ("- `[blocking, future]` write access to the delivery folder, for the final round\n"
               "- [quality, future] the peers' Round 1 analyses, for the review round")
CURRENT_ONLY = "- [blocking, current] commit the work: my `git commit` was declined"
MIXED = ("- **[blocking, current]** commit the work: my `git commit` was declined\n"
         "- [quality, future] a reviewer for the final report")
CURRENT_QUALITY_AND_FUTURE = ("- [quality] run the full test suite: my `python -m unittest` was not allowed\n"
                              "- [blocking, future] write access to `release/`, for the packaging stage")
UNTAGGED = "- the delivery folder must be writable before I can finish"
HANDOVER_ONLY = "- [handover] Please review and commit notes.md."
FENCED_EXAMPLE_ONLY = "none. For reference, a blocker would read:\n" + fenced("- [blocking, current] commit the work\n")
INFRASTRUCTURE_FUTURE = ("## Status\ncompleted\n\n## Summary\nDone.\n\n## Files changed\nnone\n\n"
                         "## Infrastructure requests\n- [quality, future] a GPU runner, for the benchmark stage\n\n"
                         "## Limitations\nnone\n")
PROSE_ONLY = "I updated notes.md. My commit was declined, so the work is not committed yet.\n"


def denial_warnings(data: dict) -> list[str]:
    return [w for w in data["warnings"] if w.startswith(DENIED)]


class MessageTests(unittest.TestCase):
    """runner.denial_warning says what xagent found, from the reply as the runner reads it."""

    def message(self, text: str | None) -> str:
        if text is None or not text.strip():
            return runner.denial_warning(text, {}, [])
        a = analyse(text)
        return runner.denial_warning(text, a["sections"], a["requirements"])

    def test_requirements_none(self):
        self.assertEqual(self.message(reply(requirements="none")), NONE_REPORTED)

    def test_future_only_names_the_count_and_says_none_is_current(self):
        self.assertEqual(self.message(reply(requirements=FUTURE_ONLY)), only_future(2))

    def test_one_future_requirement_in_infrastructure_requests(self):
        self.assertEqual(self.message(INFRASTRUCTURE_FUTURE), only_future(1))

    def test_no_requirements_section(self):
        self.assertEqual(self.message(PROSE_ONLY), NO_SECTION)

    def test_infrastructure_requests_alone_count_as_the_section(self):
        text = INFRASTRUCTURE_FUTURE.replace("- [quality, future] a GPU runner, for the benchmark stage", "none")
        self.assertEqual(self.message(text), NONE_REPORTED)

    def test_no_reply(self):
        self.assertEqual(self.message(None), NO_REPLY)
        self.assertEqual(self.message(" \n\n"), NO_REPLY)

    def test_handovers_are_not_requirements(self):
        """A handover is recorded separately (decide_outcome never counts it), as before."""
        self.assertEqual(self.message(reply(requirements=HANDOVER_ONLY)), NONE_REPORTED)

    def test_a_fenced_example_is_not_a_requirement(self):
        """Fenced code never makes a requirement (0.11.3, D-2)."""
        self.assertEqual(self.message(reply(requirements=FENCED_EXAMPLE_ONLY)), NONE_REPORTED)


class RecordTests(unittest.TestCase):
    """The requirement records the warning is based on, and the outcome they give (unchanged)."""

    def records(self, requirements: str) -> list[tuple]:
        return [(r["severity"], r["timing"]) for r in analyse(reply(requirements=requirements))["requirements"]]

    def test_records(self):
        cases = {
            "none": [],
            FUTURE_ONLY: [("blocking", "future"), ("quality", "future")],
            CURRENT_ONLY: [("blocking", "current")],
            MIXED: [("blocking", "current"), ("quality", "future")],
            CURRENT_QUALITY_AND_FUTURE: [("quality", "current"), ("blocking", "future")],
            UNTAGGED: [("unspecified", "current")],
            HANDOVER_ONLY: [],
            FENCED_EXAMPLE_ONLY: [],
        }
        for text, expected in cases.items():
            with self.subTest(requirements=text[:40]):
                self.assertEqual(self.records(text), expected)

    def test_outcomes_with_a_permission_limitation(self):
        denied = [{"kind": "permission", "basis": "event_stream", "detail": "git commit was declined"}]
        cases = {
            "none": ("success_with_limitations", 10),
            FUTURE_ONLY: ("success_with_limitations", 10),
            CURRENT_ONLY: ("needs_input", 11),
            MIXED: ("needs_input", 11),
            CURRENT_QUALITY_AND_FUTURE: ("success_with_limitations", 10),
            UNTAGGED: ("success_with_limitations", 10),
        }
        for text, expected in cases.items():
            with self.subTest(requirements=text[:40]):
                reqs = analyse(reply(requirements=text))["requirements"]
                outcome, code, _ = runner.decide_outcome(None, "completed", reqs, denied)
                self.assertEqual((outcome, code), expected)


class EndToEndTests(unittest.TestCase):
    """Through the adapter, for both providers, with the denial in the agent CLI's own record: a
    command Codex declined (event stream), a step agy denied (transcript)."""

    PROVIDERS = (("codex", True), ("neon", False))

    def run_denied(self, text: str, codex: bool, *extra: str):
        sb = Sandbox(self, codex=codex)
        path = sb.dir / "reply.md"
        path.write_bytes(text.encode("utf-8"))
        if codex:
            return sb.run_codex("Do the task.", *extra, scenario="declined",
                                env_extra={"FAKE_CODEX_RESPONSE_FILE": str(path)})
        return sb.run("Do the task.", *extra, scenario="transcript_denied",
                      env_extra={"FAKE_AGY_RESPONSE_FILE": str(path)})

    def check(self, text: str, warning: str | None, code: int, summary: dict, *extra: str,
              providers=PROVIDERS) -> None:
        for name, codex in providers:
            with self.subTest(provider=name):
                r = self.run_denied(text, codex, *extra)
                d = r.data
                self.assertEqual((r.code, d["exit_code"]), (code, code), r.stdout)
                basis = "event_stream" if codex else "transcript"
                self.assertTrue(any(l["kind"] == "permission" and l["basis"] == basis for l in d["limitations"]),
                                d["limitations"])
                self.assertEqual(d["requirement_summary"], summary)
                self.assertEqual(denial_warnings(d), [warning] if warning else [])

    # no requirement for the current task: the warning, with what xagent found

    def test_requirements_none(self):
        self.check(reply(requirements="none"), NONE_REPORTED, 10, {})

    def test_future_requirements_only(self):
        """X2 / N3: the agent recorded its later needs; the warning no longer says it reported none."""
        self.check(reply(requirements=FUTURE_ONLY), only_future(2), 10, {"future": {"blocking": 1, "quality": 1}})

    def test_handover_only(self):
        self.check(reply(requirements=HANDOVER_ONLY), NONE_REPORTED, 10, {})

    def test_no_requirements_section(self):
        self.check(PROSE_ONLY, NO_SECTION, 10, {})

    def test_no_requirements_section_without_the_charter(self):
        """The agent was not asked for the charter's sections, so their absence proves nothing."""
        self.check(PROSE_ONLY, NO_SECTION, 10, {}, "--no-charter")

    def test_codex_returns_no_reply(self):
        self.check("", NO_REPLY, 13, {}, providers=(("codex", True),))

    def test_neon_turn_ended_without_a_reply_needs_claude(self):
        """agy ends the turn on a denial: xagent records a current blocking requirement instead (P2)."""
        self.check("", None, 11, {"current": {"blocking": 1}}, providers=(("neon", False),))

    # a current requirement: no warning

    def test_current_requirement_only(self):
        self.check(reply(requirements=CURRENT_ONLY), None, 11, {"current": {"blocking": 1}})

    def test_current_and_future_requirements(self):
        self.check(reply(requirements=MIXED), None, 11, {"current": {"blocking": 1}, "future": {"quality": 1}})

    def test_current_quality_and_future_blocking(self):
        self.check(reply(requirements=CURRENT_QUALITY_AND_FUTURE), None, 10,
                   {"current": {"quality": 1}, "future": {"blocking": 1}})

    def test_untagged_requirement_counts_as_current(self):
        """An item without a tag is current (the charter's "if you are unsure, it is current")."""
        self.check(reply(requirements=UNTAGGED), None, 10, {"current": {"unspecified": 1}})

    def test_future_requirements_without_a_denial_give_no_warning(self):
        sb = Sandbox(self, codex=True)
        path = sb.dir / "reply.md"
        path.write_bytes(reply(requirements=FUTURE_ONLY).encode("utf-8"))
        r = sb.run_codex(scenario="response_file", env_extra={"FAKE_CODEX_RESPONSE_FILE": str(path)})
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertEqual(denial_warnings(r.data), [])


if __name__ == "__main__":
    unittest.main()
