"""A continuation that the agent CLI answers in another conversation than the requested one (R-RUN-07, UD-15;
xagent 0.12.0). The same rules for Neon and Codex.

SYNTHETIC: neither real CLI has been seen to do this; the stand-ins imitate it (scenarios resume_new_thread and
resume_new_thread_failed, or any scenario with the other conversation named in the environment). In the comments
R is the conversation asked for, N the one the CLI's own output names, and M the run that was answered there:

- a warning, a limitation, the compatibility break, and the hold of further continuations of that provider on that
  build; fresh starts and the other provider go on;
- an output that names no conversation proves neither continuity nor a mismatch;
- nothing that belongs to R is applied to N: the owner's acceptance, the usage totals, the transcript position;
- a follow-up of M never goes to N: continue is refused, retry asks for R again;
- a targeted recheck resolves the break only on a continuation that kept its conversation and completed its turn.
"""

from __future__ import annotations

import datetime
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from tests.compat_support import CompatSandbox, brief_of, lines_of
from tests.helpers import import_lib, run_git
from tests.unit.test_agy_file_operations import full
from tests.unit.test_b4_findings import kinds, outside_writes, plan_env, scoped
from tests.unit.test_compat_restricted import CONSULT_OK, consult, prompt_of, restricted_failure
from tests.unit.test_compat_review import active_breaks, codex_sandbox, continue_run, patched, recheck

agy_transcript = import_lib("drivers.agy_transcript")
cli = import_lib("cli")
storage = import_lib("storage")

NEON, CODEX = "neon", "codex"
# How each stand-in is told to answer a continuation in a given conversation, and to end it differently.
OTHER = {NEON: "FAKE_AGY_OTHER_CONVERSATION", CODEX: "FAKE_CODEX_OTHER_THREAD"}
RESUMED = {NEON: "FAKE_AGY_RESUME_SCENARIO", CODEX: "FAKE_CODEX_RESUME_SCENARIO"}
SECOND_TURN = {NEON: "success", CODEX: "resume"}     # reports the totals of a conversation with two turns
FAILED_TURN = {NEON: "status_error", CODEX: "turn_failed"}
NO_ID = {NEON: "badjson", CODEX: "garbage"}          # an output that names no conversation


class Continuity:
    """The tests both providers run (the concrete classes below name the agent)."""

    agent: str

    def setUp(self):
        self.sb = codex_sandbox(self, copy_fakes=True)

    def start(self, text: str = "Start.", agent: str | None = None, **kw):
        runner = self.sb.run if (agent or self.agent) == NEON else self.sb.run_codex
        r = runner(text, **kw)
        self.assertEqual(r.code, 0, r.stdout)
        return r

    def asked_for(self) -> str | None:
        """The conversation named on the CLI's last command line."""
        return self.sb.fake_argv()["parsed"].get("--conversation" if self.agent == NEON else "resume")

    def own_tokens(self, result) -> int | None:
        return ((result.data["token_accounting"] or {}).get("run") or {}).get("threshold_tokens")

    def conversation(self, result) -> dict:
        return result.data["token_accounting"]["conversation"]

    # -- the finding itself -------------------------------------------------------------------------------

    def test_a_completed_turn_elsewhere_is_reported_and_holds_further_continuations(self):
        sb, first = self.sb, self.start()
        asked = first.data["conversation_id"]
        m = continue_run(sb, first, "More.", scenario="resume_new_thread")
        d, answered = m.data, m.data["conversation_id"]
        self.assertNotEqual(asked, answered)
        # The CLI process and the turn ended normally: the limitation is the mismatch alone.
        self.assertEqual((d["delivery"]["delegation"], d["delivery"]["turn"]), ("ACKNOWLEDGED", "SUCCEEDED"), m.stdout)
        self.assertEqual((m.code, d["outcome"], kinds(m)), (10, "success_with_limitations", ["conversation_mismatch"]),
                         m.stdout)
        self.assertEqual(d["requested_conversation_id"], asked)
        for text in (d["limitations"][0]["detail"], d["delivery"]["delegation_basis"]):
            self.assertIn(asked, text)
            self.assertIn(answered, text)
        [warning] = [w for w in d["warnings"] if "not the requested" in w]
        [event] = active_breaks(sb, self.agent)
        for text in (warning, event["detail"]):     # another id shows no more than this, whatever the agent knew
            self.assertIn("cannot be confirmed", text)
        self.assertEqual((event["requirement"], event["scope"], event["run_id"]),
                         ("resume:thread_kept", {"operation": "resume"}, d["run_id"]))
        self.assertTrue(lines_of(m, self.agent)["Compatibility"].startswith("INCOMPATIBLE"), m.stdout)
        # What the provider returned stays in the run's folder.
        self.assertIn(answered, (Path(d["run_dir"]) / "stdout.raw").read_text(encoding="utf-8"))
        # Every further continuation is held before anything is sent; fresh starts and the other provider go on.
        sb.reset_calls()
        held = continue_run(sb, first, "Again.")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(self.start("A new task.").data["requested_conversation_id"], None)
        neighbour = CODEX if self.agent == NEON else NEON
        self.assertEqual(continue_run(sb, self.start("Other.", neighbour), "On.").code, 0)
        self.assertEqual(active_breaks(sb, neighbour), [])

    def test_a_failed_turn_elsewhere_records_the_same_break_and_its_retry_is_held(self):
        sb, first = self.sb, self.start()
        m = continue_run(sb, first, "More.", scenario="resume_new_thread_failed")
        self.assertEqual((m.data["outcome"], m.data["delivery"]["turn"]), ("failed", "FAILED"), m.stdout)
        self.assertIn("conversation_mismatch", kinds(m))
        self.assertEqual([e["requirement"] for e in active_breaks(sb, self.agent)], ["resume:thread_kept"])
        sb.reset_calls()
        retry = sb.xagent("retry", m.data["run_id"], "--force")
        self.assertEqual((retry.code, retry.data["error"]["kind"]), (6, "cli_incompatible"), retry.stdout)
        self.assertEqual(sb.submissions(), 0)

    def test_an_output_that_names_no_conversation_proves_nothing(self):
        sb, first = self.sb, self.start()
        m = continue_run(sb, first, "More.", scenario=NO_ID[self.agent])
        self.assertEqual(m.data["delivery"]["delegation"], "SENT", m.stdout)
        self.assertEqual(m.data["conversation_id"], first.data["conversation_id"])      # inherited, not reported
        self.assertNotIn("conversation_mismatch", kinds(m))
        self.assertEqual(active_breaks(sb, self.agent), [])
        self.assertEqual(continue_run(sb, first, "Again.").code, 0)

    # -- usage ---------------------------------------------------------------------------------------------

    def test_usage_is_the_difference_within_the_conversation_that_answered(self):
        """R has two turns, N one, and M is N's second: M used N's totals minus N's, not minus R's."""
        sb, again = self.sb, SECOND_TURN[self.agent]
        second = continue_run(sb, self.start("Start R."), "More in R.", scenario=again)
        other = self.start("Start N.")
        m = continue_run(sb, second, "More.", scenario=again,
                         env_extra={OTHER[self.agent]: other.data["conversation_id"]})
        self.assertEqual(m.data["conversation_id"], other.data["conversation_id"])
        one = self.own_tokens(other)
        self.assertEqual((self.own_tokens(m), m.data["usage"]), (one, other.data["usage"]), m.stdout)
        self.assertEqual((self.conversation(m)["threshold_tokens"], self.conversation(m)["basis"]),
                         (2 * one, "agent CLI totals"))
        # Each conversation's figure for the usage gate is its own.
        for conversation, run in ((second.data["conversation_id"], second), (other.data["conversation_id"], m)):
            figure = storage.conversation_figure(sb.home, conversation)
            self.assertEqual((figure["tokens"], figure["run_id"]), (2 * one, run.data["run_id"]))

    def test_a_new_conversations_totals_are_never_set_against_the_requested_ones(self):
        """N is unknown to xagent: M's own share is unknown, and N's figure is what the CLI reported for N."""
        sb = self.sb
        second = continue_run(sb, self.start("Start R."), "More in R.", scenario=SECOND_TURN[self.agent])
        m = continue_run(sb, second, "More.", scenario="resume_new_thread")
        self.assertIsNone(m.data["usage"], m.stdout)
        self.assertTrue(any("own usage is unknown" in w for w in m.data["warnings"]), m.data["warnings"])
        self.assertEqual(self.conversation(m)["basis"], "agent CLI totals")
        self.assertEqual(2 * self.conversation(m)["threshold_tokens"], self.conversation(second)["threshold_tokens"])

    def test_native_subagents_are_compared_within_the_conversation_that_answered(self):
        sb = self.sb
        first = self.start("Start R.")
        other = self.start("Start N.", scenario="subagents")
        m = continue_run(sb, first, "More.", scenario="subagents",
                         env_extra={OTHER[self.agent]: other.data["conversation_id"]})
        subs = m.data["token_accounting"]["subagents"]
        self.assertEqual(subs["previous_run_id"], other.data["run_id"], m.stdout)
        self.assertLess(subs["run"]["threshold_tokens"], subs["conversation"]["threshold_tokens"])

    # -- follow-ups and recovery ---------------------------------------------------------------------------

    def test_a_follow_up_never_goes_to_the_other_conversation(self):
        """On a new build, where the break holds nothing: continue is refused, retry asks for R again."""
        sb, first = self.sb, self.start()
        asked = first.data["conversation_id"]
        done = continue_run(sb, first, "More.", scenario="resume_new_thread")
        sb.rebuild(self.agent, "build two")
        sb.reset_calls()
        r = continue_run(sb, done, "And then?")
        self.assertEqual((r.code, (r.data.get("error") or {}).get("kind")), (3, "policy_refused"), r.stdout)
        self.assertIn(first.data["run_id"], r.data["error"]["message"])      # the run whose conversation is R
        self.assertEqual(sb.submissions(), 0)
        failed = continue_run(sb, first, "More.", scenario="resume_new_thread_failed")
        self.assertEqual(failed.data["outcome"], "failed", failed.stdout)
        sb.rebuild(self.agent, "build three")
        retry = sb.xagent("retry", failed.data["run_id"], "--force", scenario=SECOND_TURN[self.agent])
        self.assertEqual((self.asked_for(), retry.data["conversation_id"]), (asked, asked), retry.stdout)
        self.assertEqual((retry.code, self.own_tokens(retry)), (0, self.own_tokens(first)))

    def test_a_recheck_resolves_the_break_only_on_a_kept_and_completed_continuation(self):
        sb, first = self.sb, self.start()
        continue_run(sb, first, "More.", scenario="resume_new_thread")
        [event] = active_breaks(sb, self.agent)
        for scenario, status in (("resume_new_thread", "still_broken"), (FAILED_TURN[self.agent], "inconclusive"),
                                 (NO_ID[self.agent], "inconclusive")):
            with self.subTest(scenario=scenario):
                r = recheck(sb, self.agent, event["id"], env_extra={RESUMED[self.agent]: scenario})
                self.assertEqual((r.data["recheck"]["status"], r.code, len(r.data["recheck"]["runs"])),
                                 (status, 6, 2), r.stdout)
                self.assertEqual([e["id"] for e in active_breaks(sb, self.agent)], [event["id"]])
        fixed = recheck(sb, self.agent, event["id"])
        self.assertEqual((fixed.data["recheck"]["status"], fixed.code), ("resolved", 0), fixed.stdout)
        self.assertEqual(active_breaks(sb, self.agent), [])
        now = continue_run(sb, first, "Now.")
        self.assertEqual((now.code, now.data["conversation_id"]), (0, first.data["conversation_id"]), now.stdout)
        # The recovery needed no new check: the registry's checklists keep their size.
        self.assertEqual(brief_of(now, self.agent)["coverage"]["total"], {NEON: 6, CODEX: 8}[self.agent])


class NeonContinuityTests(Continuity, unittest.TestCase):
    agent = NEON


class CodexContinuityTests(Continuity, unittest.TestCase):
    agent = CODEX


class AcceptanceTests(unittest.TestCase):
    """The owner's acceptance of a consultation belongs to R (D168, D169): N never gets it."""

    def test_an_acceptance_is_not_carried_to_the_other_conversation(self):
        sb, _, _, _ = restricted_failure(self)
        talk = consult(sb)
        self.assertEqual(talk.code, 0, talk.stdout)
        m = continue_run(sb, talk, "Go on.", scenario="resume_new_thread")
        self.assertTrue(m.data["consultation"]["acceptance_carried"], m.stdout)      # asked for R, where it holds
        sb.reset_calls()
        r = continue_run(sb, m, "And then?")
        self.assertEqual(sb.submissions(), 0, r.stdout)
        self.assertEqual((r.data.get("error") or {}).get("kind"), "policy_refused")

    def test_a_retry_repeats_a_change_of_mode_that_the_requested_conversation_never_saw(self):
        """M began Restricted Mode in the ordinary conversation R, but its prompt went to N: R still has to be
        told. The reverse holds for a run that ended it."""
        def retried(sb, parent: dict, **kw):
            with mock.patch.dict(os.environ, sb.env("success")), sb.policy_env():
                registry, _ = cli.load_registry()
                return cli.continuation_spec(registry, parent, "Consult.", extra_dirs=None, timeout=None, label=None,
                                             purpose="retry", dry_run=True, workspace_arg=str(sb.ws), **kw)

        sb, _, first, _ = restricted_failure(self)
        m = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Consult.", "consult.md")),
                      "--accept-consultation", CONSULT_OK, scenario="resume_new_thread_failed")
        self.assertEqual((m.data["outcome"], m.data["restricted_mode_change"]), ("failed", "began"), m.stdout)
        self.assertIn("## Restricted Mode", prompt_of(m))
        spec = retried(sb, m.data)
        self.assertEqual((spec.conversation_id, spec.consultation, spec.mode_change),
                         (first.data["conversation_id"], True, "began"))
        self.assertEqual(spec.accept_consultation, m.data["consultation"]["acceptance"])      # R's, for R
        ordinary = spec.if_recovered()                  # the provider recovered: R was never restricted
        self.assertEqual((ordinary.consultation, ordinary.mode_change, ordinary.context), (False, None, None))
        sb, _, _, _ = restricted_failure(self)
        talk = consult(sb)
        run_git(sb.ws, "init", "-q", "-b", "main")      # the provider recovers
        m = continue_run(sb, talk, "Go on.", scenario="resume_new_thread_failed")
        self.assertEqual((m.data["outcome"], m.data["restricted_mode_change"]), ("failed", "ended"), m.stdout)
        spec = retried(sb, m.data)
        self.assertEqual((spec.conversation_id, spec.mode_change), (talk.data["conversation_id"], "ended"))
        self.assertIn("Restricted Mode has ended", spec.context)


def unreadable(sb, conversation: str, method: str) -> Path:
    """xagent, with the system refusing that conversation's record at this pathlib call (SIMULATED)."""
    return patched(sb, f"""
        import pathlib
        original = pathlib.Path.{method}
        def refused(path, *a, **k):
            if {conversation!r} in str(path):
                raise PermissionError(13, "Permission denied", str(path))
            return original(path, *a, **k)
        pathlib.Path.{method} = refused
        """, "xagent_unreadable.py")


class NeonTranscriptTests(unittest.TestCase):
    """agy records every step of a conversation in one file: this run's steps are found by the position
    recorded before the run in R's file, which says nothing about N's (Codex's event stream is the run's own)."""

    def test_earlier_work_in_the_other_conversation_is_not_this_runs(self):
        sb = scoped(self)
        first = sb.run("Start R.")
        old = sb.run("Start N.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "read", "path": "README.md"}, {"op": "edit", "path": str(sb.outside / "old.txt")}]))
        self.assertEqual(len(outside_writes(old)), 1, old.stdout)
        m = continue_run(sb, first, "More.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "edit", "path": str(sb.ws / "new.txt")}], **{OTHER[NEON]: old.data["conversation_id"]}))
        self.assertEqual(outside_writes(m), [], m.stdout)                    # N's earlier write, not M's
        self.assertEqual(m.data["transcript"]["steps"], 4)                  # the prompt, a call, its result, the reply
        self.assertEqual(m.data["workspace_changes"]["attribution"]["agent_paths"], ["new.txt"])

    def test_this_runs_steps_are_read_in_a_new_shorter_conversation(self):
        sb = scoped(self)
        first = sb.run("Start R.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "read", "path": "README.md"} for _ in range(4)]))
        m = continue_run(sb, first, "More.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "edit", "path": str(sb.outside / "new.txt")}], **{OTHER[NEON]: "new-conversation"}))
        self.assertTrue(m.data["transcript"]["available"], m.data["transcript"])
        [write] = outside_writes(m)
        self.assertEqual(Path(write["path"]).name, "new.txt")

    def test_only_this_runs_model_requests_are_counted_in_the_other_conversation(self):
        sb = scoped(self)
        first, old = sb.run("Start R."), sb.run("Start N.", scenario="cache")
        m = continue_run(sb, first, "More.", scenario="cache",
                         env_extra={OTHER[NEON]: old.data["conversation_id"]})
        diag = m.data["cache_diagnostics"]
        self.assertEqual((diag["run"]["requests"], diag["conversation"]["requests"]), (3, 6), m.stdout)

    def test_an_unreadable_record_erases_nothing_the_output_established(self):
        """The record only supplements the CLI's own output: the mismatch, the reply, the usage and what follows from
        them stand without it."""
        for method in ("open", "is_file"):
            with self.subTest(method=method):
                sb = CompatSandbox(self)
                first = sb.run("Start R.")
                m = continue_run(sb, first, "More.", env_extra={OTHER[NEON]: "sealed"},
                                 script=unreadable(sb, "sealed", method))
                d = m.data
                self.assertEqual((m.code, d["error"], d["conversation_id"], kinds(m)),
                                 (10, None, "sealed", ["conversation_mismatch"]), m.stdout)
                self.assertEqual((d["delivery"]["delegation"], d["delivery"]["turn"]), ("ACKNOWLEDGED", "SUCCEEDED"))
                for key in ("response", "conversation_usage"):      # as the CLI printed them, for one turn
                    self.assertTrue(d[key])
                    self.assertEqual(d[key], first.data[key])
                self.assertTrue(any("not the requested" in w for w in d["warnings"]), d["warnings"])
                # Every reader of the record says that it is unavailable, and why.
                self.assertFalse(d["transcript"]["available"])
                self.assertFalse(d["cache_diagnostics"]["available"])
                for reason in (d["transcript"]["reason"], d["cache_diagnostics"]["reason"]):
                    self.assertIn("transcript unreadable: [Errno 13] Permission denied", reason)
                self.assertTrue(any("transcript unreadable" in w for w in d["warnings"]), d["warnings"])
                # The break is recorded, and holds the next continuation.
                self.assertEqual([e["requirement"] for e in active_breaks(sb, NEON)], ["resume:thread_kept"])
                sb.reset_calls()
                held = continue_run(sb, first, "Again.")
                self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
                self.assertEqual(sb.submissions(), 0)

    def test_an_earlier_step_in_the_launchs_own_second_is_not_this_runs(self):
        sb = scoped(self)
        first = sb.run("Start R.")
        old = sb.run("Start N.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "edit", "path": str(sb.outside / "old.txt")}]))
        other = old.data["conversation_id"]
        path = Path(sb.transcript_template.replace("{conversation_id}", other))
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        # N's earlier turn is stamped ahead, so that its work counts as recorded at or after the launch's second
        # however long the launch takes; only the message that began it keeps its time.
        ahead = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        path.write_text("".join(json.dumps(row if row["type"] == "USER_INPUT" else {**row, "created_at": ahead}) + "\n"
                                for row in rows), encoding="utf-8")
        m = continue_run(sb, first, "More.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "edit", "path": str(sb.ws / "new.txt")}], **{OTHER[NEON]: other}))
        self.assertEqual(outside_writes(m), [], m.stdout)                    # N's earlier write, not M's
        self.assertEqual(m.data["workspace_changes"]["attribution"]["agent_paths"], ["new.txt"])

    def test_a_position_that_cannot_be_established_is_said_not_guessed(self):
        """A run begins with its own message, the only USER_INPUT step recorded since the launch. agy's times have whole
        seconds, so the launch's own second may hold steps of an earlier turn too."""
        folder = scoped(self).dir
        path = folder / "transcript.jsonl"

        def record(*steps) -> None:
            path.write_text("".join(json.dumps({"type": kind, **({"created_at": at} if at else {})}) + "\n"
                                    for kind, at in steps), encoding="utf-8")

        launch = datetime.datetime(2026, 12, 23, 10, 0, 5, 700000, tzinfo=datetime.timezone.utc)
        early, second, later = "2026-12-23T10:00:04Z", "2026-12-23T10:00:05Z", "2026-12-23T10:00:09Z"
        said, done = "USER_INPUT", "GENERIC"
        cases = {
            "after an earlier turn": (((said, early), (done, early), (said, later), (done, later)), 2),
            "a new conversation": (((said, later), (done, later)), 0),
            "in the launch's own second": (((said, early), (said, second), (done, second)), 1),
            "an earlier step in that second": (((said, early), (done, second), (said, second), (done, later)), 2),
            "another turn in that second": (((said, second), (done, second), (said, later), (done, later)), None),
            "only earlier turns": (((said, early), (done, early)), None),
            "no message since the launch": (((said, early), (done, later)), None),
            "no times": (((said, None), (done, None)), None),
            "an unreadable time": (((said, "yesterday"), (done, later)), None),
        }
        for name, (steps, expected) in cases.items():
            with self.subTest(name):
                record(*steps)
                self.assertEqual(agy_transcript.offset_since(path, launch), expected)
        self.assertIsNone(agy_transcript.offset_since(folder / "missing.jsonl", launch))
        # Then the record counts as unavailable: no earlier step is credited to the run, and the gap is reported.
        reading = agy_transcript.read_transcript(path, None)
        self.assertFalse(reading["available"])
        self.assertIn("another conversation", reading["reason"])

    def test_the_time_is_used_only_for_another_conversation(self):
        """The ordinary continuation keeps the position recorded before the run, whatever the steps' times."""
        sb = scoped(self)
        first = sb.run("Start.", scenario="plan", env_extra=plan_env(sb, [{"op": "read", "path": "README.md"}]))
        m = continue_run(sb, first, "More.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "edit", "path": full(sb.ws / "new.txt")}]))
        self.assertEqual((m.code, m.data["transcript"]["steps"]), (0, 4), m.stdout)
        self.assertEqual(m.data["workspace_changes"]["attribution"]["agent_paths"], ["new.txt"])

    def test_a_position_counts_newlines_only_whatever_a_steps_text_holds(self):
        """R-RUN-09, in any continuation: U+2028, U+2029 and U+0085 may stand unescaped in JSON text and end no line
        of the record. An earlier write does not become this run's, and this run's own is not lost."""
        path = scoped(self).dir / "transcript.jsonl"

        def turn(name: str) -> bytes:
            text = "a\u2028b\u2029c\u0085d"
            steps = ({"type": "USER_INPUT", "content": text},
                     {"type": "PLANNER_RESPONSE", "content": text, "tool_calls": [
                         {"name": "write_file", "args": {"TargetFile": json.dumps(name)}}]},
                     {"type": "GENERIC", "status": "DONE", "content": f"Created file {name}"})
            return "".join(json.dumps(step, ensure_ascii=False) + "\n" for step in steps).encode("utf-8")

        path.write_bytes(turn("earlier.txt"))
        position = agy_transcript.count_lines(path)
        path.write_bytes(turn("earlier.txt") + turn("now.txt"))
        reading = agy_transcript.read_transcript(path, position)
        self.assertEqual((position, len(reading["steps"]), reading["unparsed_lines"]), (3, 3, 0))
        self.assertEqual([a.paths for a in reading["actions"]], [["now.txt"]])
        self.assertTrue(agy_transcript.read_transcript(path, 6)["available"])       # nothing new, all of it known
        self.assertFalse(agy_transcript.read_transcript(path, 7)["available"])      # shorter than before the run


if __name__ == "__main__":
    unittest.main()
