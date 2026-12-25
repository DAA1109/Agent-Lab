"""Confirmed breaks, their scope and recovery (xagent 0.12.0, D168), and the brief on every path:
run, continue, retry, background, doctor, dry run and historical records.

A break is recorded only from direct evidence of a dispatched run: the CLI refusing an option xagent
passed, a continuation that does not keep its conversation, a read-only run whose agent changed files.
It holds only the launches that depend on the broken interaction, of that build, and only that
provider. It is cleared only by a targeted recheck the user approved, never by a baseline match, an
unrelated success, a new revision number or a cache problem.
"""

from __future__ import annotations

import json
import unittest

from tests.compat_support import CODEX_MATCHING_CATALOG, CompatSandbox, brief_of, lines_of, stderr_brief_blocks

REJECT = {"FAKE_CODEX_REJECT_OPTION": "--strict-config"}


def codex_sandbox(test, **kw) -> CompatSandbox:
    return CompatSandbox(test, codex=True, codex_overrides=dict(CODEX_MATCHING_CATALOG), **kw)


def breaks_file(sb, agent: str):
    return sb.home / "compat" / agent / "breaks.jsonl"


def active_break_ids(sb, agent: str) -> list[str]:
    path = breaks_file(sb, agent)
    if not path.is_file():
        return []
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    resolved = {e["id"] for e in events if e["event"] == "resolved"}
    return [e["id"] for e in events if e["event"] == "break" and e["id"] not in resolved]


class LaunchRejectionTests(unittest.TestCase):
    def test_refused_option_on_a_baseline_version_is_a_break_until_rechecked(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Do it.", env_extra=REJECT)
        # The request reached the CLI: its real record is kept, never replayed.
        self.assertEqual((first.code, first.data["error"]["kind"]), (6, "agent_cli_error"), first.stdout)
        self.assertTrue((sb.run_dir(first) / "result.json").is_file())
        self.assertIs(first.data["dispatched"], True)
        entry = brief_of(first, "codex")
        self.assertTrue(entry["lines"][0].startswith("Compatibility:         INCOMPATIBLE ("), entry["lines"])
        self.assertIn("--strict-config", entry["lines"][0])
        self.assertTrue(entry["actionable_change"])
        self.assertEqual(len(active_break_ids(sb, "codex")), 1)
        # 0.178.0 is the registry's baseline: the confirmed break still holds every launch that passes the option.
        sb.reset_calls()
        second = sb.run_codex("Again.")
        self.assertEqual((second.code, second.data["error"]["kind"]), (6, "cli_incompatible"), second.stdout)
        self.assertFalse(second.data["error"]["retryable"])
        self.assertIs(second.data["dispatched"], False)
        self.assertEqual(sb.submissions(), 0)
        self.assertNotIn("help", sb.kinds())      # nothing more is run just to fill in a blocked brief
        self.assertIn("recheck", second.data["error"]["message"])

    def test_recheck_needs_approval_and_clears_only_on_a_passing_targeted_test(self):
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)
        (break_id,) = active_break_ids(sb, "codex")
        sb.reset_calls()
        plan = sb.xagent("doctor", "codex", "--recheck-break", break_id)
        self.assertEqual(plan.code, 3, plan.stdout)
        self.assertEqual(plan.data["recheck"]["status"], "approval_required")
        self.assertEqual(plan.data["recheck"]["break"]["id"], break_id)
        self.assertIn("model", plan.data["recheck"]["plan"])
        self.assertGreaterEqual(plan.data["recheck"]["plan"]["runs"], 1)
        self.assertEqual(sb.submissions(), 0)
        # Approved, but the CLI still refuses: the break stays; the approval text is not a result.
        still = sb.xagent("doctor", "codex", "--recheck-break", break_id, "--approved", "User: yes, one short run",
                          env_extra=REJECT)
        self.assertEqual(still.data["recheck"]["status"], "still_broken", still.stdout)
        self.assertEqual(active_break_ids(sb, "codex"), [break_id])
        # Approved and the CLI accepts the option again: resolved, and ordinary launches go ahead.
        fixed = sb.xagent("doctor", "codex", "--recheck-break", break_id, "--approved", "User: yes, retry it")
        self.assertEqual((fixed.code, fixed.data["recheck"]["status"]), (0, "resolved"), fixed.stdout)
        self.assertEqual(active_break_ids(sb, "codex"), [])
        self.assertEqual(len(fixed.data["recheck"]["runs"]), 1)
        self.assertEqual(sb.run_codex("Now.").code, 0)

    def test_a_new_build_is_not_held_by_an_old_builds_break(self):
        sb = codex_sandbox(self, copy_fakes=True)
        sb.run_codex("Do it.", env_extra=REJECT)
        self.assertEqual(sb.run_codex("Held.").data["error"]["kind"], "cli_incompatible")
        sb.rebuild("codex")
        r = sb.run_codex("New build.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(len(active_break_ids(sb, "codex")), 1)   # the old build's record stays


class ResumeScopeTests(unittest.TestCase):
    def test_resume_only_break_leaves_fresh_starts_available(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Start.")
        self.assertEqual(first.code, 0)
        cont = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "c.md")),
                         scenario="resume_new_thread")
        # The turn itself completed: only the conversation is wrong, so there is no failed run to retry here (the
        # retry of a failed one is held too: test_conversation_continuity).
        self.assertEqual((cont.data["error"], cont.data["delivery"]["turn"]), (None, "SUCCEEDED"), cont.stdout)
        self.assertTrue(brief_of(cont, "codex")["lines"][0].startswith("Compatibility:         INCOMPATIBLE"))
        (break_id,) = active_break_ids(sb, "codex")
        sb.reset_calls()
        held = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Again.", "d.md")))
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
        self.assertEqual(sb.submissions(), 0)
        fresh = sb.run_codex("A fresh start.")
        self.assertEqual(fresh.code, 0, fresh.stdout)
        self.assertEqual(brief_of(fresh, "codex")["launch_lines"][0], "Compatibility:         COMPATIBLE")
        # Recovery needs a fresh start and a continuation (two runs), both approved in one plan.
        plan = sb.xagent("doctor", "codex", "--recheck-break", break_id)
        self.assertEqual(plan.data["recheck"]["plan"]["runs"], 2)
        self.assertTrue(plan.data["recheck"]["plan"]["continuation"])
        fixed = sb.xagent("doctor", "codex", "--recheck-break", break_id, "--approved", "User: yes")
        self.assertEqual(fixed.data["recheck"]["status"], "resolved", fixed.stdout)
        ok = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Now.", "e.md")))
        self.assertEqual(ok.code, 0, ok.stdout)


class IsolationTests(unittest.TestCase):
    def test_a_codex_break_leaves_neon_alone(self):
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)
        neon = sb.run("Neon task.")
        self.assertEqual(neon.code, 0, neon.stdout)
        self.assertEqual(brief_of(neon, "neon")["launch_lines"][0], "Compatibility:         COMPATIBLE")
        self.assertEqual([b["agent"] for b in neon.data["provider_brief"]], ["neon"])

    def test_a_neon_read_only_violation_leaves_codex_alone(self):
        sb = codex_sandbox(self)
        bad = sb.run("Look only.", "--access", "read-only", scenario="edit_file")
        entry = brief_of(bad, "neon")
        # B2.1 case B: the boundary failed, and file changes are detected here: a warning, not a hold.
        self.assertEqual(entry["lines"][0], "Compatibility:         COMPATIBLE", entry["lines"])
        self.assertTrue(entry["lines"][3].startswith("Availability:          AVAILABLE WITH WARNING"), entry["lines"])
        self.assertEqual(len(active_break_ids(sb, "neon")), 1)
        again = sb.run("Look again.", "--access", "read-only")
        self.assertEqual(again.code, 0, again.stdout)
        self.assertTrue(brief_of(again, "neon")["launch_lines"][3].startswith("Availability:          AVAILABLE WITH "
                                                                             "WARNING"))
        # Only read-only runs depend on the broken boundary: develop runs and Codex go ahead.
        self.assertEqual(sb.run("Build it.").code, 0)
        self.assertEqual(sb.run_codex("Codex task.").code, 0)

    def test_a_correctly_refused_action_is_no_compatibility_failure(self):
        sb = CompatSandbox(self)
        r = sb.run("Do it.", scenario="denied_stop")
        self.assertEqual(r.data["exit_code"], 11, r.stdout)
        self.assertEqual(active_break_ids(sb, "neon"), [])
        self.assertEqual(brief_of(r, "neon")["lines"][0], "Compatibility:         COMPATIBLE")


class OperationalTests(unittest.TestCase):
    def test_missing_usage_unknown_events_and_failures_never_lock_out_a_cli(self):
        cases = (("neon", "drift"), ("neon", "nonzero"), ("codex", "unknown_types"), ("codex", "turn_failed"),
                 ("codex", "malformed"))
        for agent, scenario in cases:
            with self.subTest(agent=agent, scenario=scenario):
                sb = codex_sandbox(self)
                runner = sb.run_codex if agent == "codex" else sb.run
                runner("First.", scenario=scenario)
                self.assertEqual(active_break_ids(sb, agent), [])
                after = runner("Second.")
                self.assertEqual(after.code, 0, after.stdout)

    def test_partial_observation_is_not_a_pass(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", scenario="unknown_types")
        coverage = brief_of(r, "codex")["coverage"]
        self.assertNotIn("event_stream", coverage["passes"])
        self.assertIn("event_stream", coverage["partial"])


class PathTests(unittest.TestCase):
    def test_every_path_carries_one_brief_and_one_json_document(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Start.")
        cont = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "c.md")))
        failed = sb.run_codex("Fail.", scenario="turn_failed")
        retry = sb.xagent("retry", failed.data["run_id"], "--force")
        bg = sb.run_codex("Background.", "--background")
        dry = sb.run_codex("Dry.", "--dry-run")
        for r in (first, cont, failed, retry, bg, dry):
            self.assertIsNotNone(r.data, r.stdout)                       # exactly one JSON document on stdout
            self.assertEqual(len([b for b in r.data["provider_brief"] if b["agent"] == "codex"]), 1)
        for r in (first, cont, failed, retry, bg):
            self.assertEqual(len(stderr_brief_blocks(r)), 1, r.stderr)   # relayed once, at launch

    def test_background_distinguishes_submission_launch_acceptance_and_completion(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Background.", "--background")
        self.assertEqual(r.code, 0)
        delivery = r.data["delivery"]
        self.assertEqual(r.data["dispatched"], True)                       # the provider process started
        self.assertEqual(delivery["delegation"], "ACKNOWLEDGED")
        self.assertIn("thread", delivery["delegation_basis"])
        self.assertEqual((delivery["turn"], r.data["outcome"]), ("SUCCEEDED", "success"))
        self.assertIn("turn.completed", delivery["turn_basis"])
        self.assertIn("provider process started", r.stderr)
        # A process that ends without the end of the turn did not complete, whatever its exit status.
        cut = sb.run_codex("Cut.", "--background", scenario="turn_incomplete")
        self.assertEqual(cut.data["delivery"]["turn"], "UNKNOWN")
        self.assertEqual(cut.data["outcome"], "failed")

    def test_continuation_acknowledgement_needs_the_providers_own_answer(self):
        sb = CompatSandbox(self)
        first = sb.run("Start.")
        cont = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "c.md")),
                         scenario="badjson")
        delivery = cont.data["delivery"]
        self.assertIs(cont.data["dispatched"], True)                     # the provider process started
        self.assertEqual(delivery["delegation"], "SENT")       # an old conversation id proves nothing
        self.assertEqual(delivery["turn"], "UNKNOWN")

    def test_doctor_brief_and_paths(self):
        sb = codex_sandbox(self)
        r = sb.xagent("doctor")
        self.assertIsNotNone(r.data, r.stdout)
        for agent in ("neon", "codex"):
            entry = r.data["agents"][agent]
            self.assertIn("ok", entry)                                  # legacy fields kept
            self.assertIn("compatibility", entry)
            brief = brief_of(r, agent)
            self.assertEqual(len(brief["lines"]), 4)
            self.assertEqual(set(entry["paths"]), {"start/develop", "start/read-only", "resume/develop",
                                                   "resume/read-only"})
            self.assertTrue(all(p["ready"] for p in entry["paths"].values()), entry["paths"])
        self.assertEqual(lines_of(r, "codex")["Health"], "OK")
        self.assertEqual(sb.submissions(), 0)
        # A resume-only break shows the working paths beside the held ones.
        first = sb.run_codex("Start.")
        sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "c.md")),
                  scenario="resume_new_thread")
        r = sb.xagent("doctor", "codex")
        paths = r.data["agents"]["codex"]["paths"]
        self.assertTrue(paths["start/develop"]["ready"])
        self.assertFalse(paths["resume/develop"]["ready"])
        self.assertTrue(lines_of(r, "codex")["Availability"].startswith("PARTLY AVAILABLE"))
        self.assertEqual(len(r.data["agents"]["codex"]["breaks"]), 1)
        self.assertIn("recheck", r.data["agents"]["codex"]["breaks"][0]["recovery"])
        self.assertIn("last_comparable_success", r.data["agents"]["codex"]["breaks"][0])

    def test_historical_records_still_read(self):
        sb = CompatSandbox(self)
        r = sb.run("Start.")
        run_dir = sb.run_dir(r)
        old = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        for key in ("provider_brief", "dispatched", "delivery"):
            old.pop(key, None)
        old["schema"] = "xagent.result/10"
        (run_dir / "result.json").write_text(json.dumps(old), encoding="utf-8")
        shown = sb.xagent("show", r.data["run_id"])
        self.assertEqual(json.loads(shown.stdout)["schema"], "xagent.result/10")
        listed = sb.xagent("list")
        self.assertEqual(listed.data[-1]["run_id"], r.data["run_id"])
        cont = sb.xagent("continue", r.data["run_id"], "--brief-file", str(sb.brief("More.", "c.md")))
        self.assertEqual(cont.code, 0, cont.stdout)


if __name__ == "__main__":
    unittest.main()
