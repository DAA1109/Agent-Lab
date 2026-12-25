"""Control, monitoring, identity and delivery status (xagent 0.12.0, D168, B2.1).

The owner's B2.1 decisions, with the defects an independent review reproduced, against the fake CLIs (which
log every invocation) or at function level:

- the control and monitoring decision for a confirmed or uncertain read-only boundary fault, with workspace
  change detection as the core monitoring of that risk (cases A-F, the final amendment for E and F), and a
  one-off acceptance that applies to one delegation only;
- the recheck probe credited only for an exact write destination (three misleading commands);
- a strong-to-weak identity transition that must not credit evidence or clear a break;
- one canonical turn status (an acknowledgement alone is not a completed turn or provider health);
- workspace tracking passed to the passive checks (no read-only credit from an unwatched workspace);
- the brief's shortened reasons, doctor's partial state and the monitoring sentence (R-GOV-08).
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests.compat_support import CompatSandbox, brief_of, lines_of
from tests.helpers import import_lib, remove_tree, run_git
from tests.unit.test_compat_review import (APPROVED, REJECT, active_breaks, codex_sandbox, continue_run,
                                           make_boundary_break, make_resume_break, patched, recheck, registry_exe)

compat = import_lib("compat")
attribution = import_lib("attribution")
governance = import_lib("governance")

ACCEPT = "User: yes, run this one read-only review despite the unverified sandbox"
WARNING = "AVAILABLE WITH WARNING"


def evidence_of(sb: CompatSandbox, agent: str) -> dict:
    """The evidence record of the agent's current build (the only one in these tests)."""
    found = sorted((sb.home / "compat" / agent / "builds").glob("*/evidence-*.json"))
    if not found:
        return {}
    return json.loads(found[-1].read_text(encoding="utf-8"))


def without_git(sb: CompatSandbox) -> None:
    """The workspace stays, its Git repository goes: file changes there can no longer be detected."""
    remove_tree(sb.ws / ".git")


def uncertain_boundary_break(sb: CompatSandbox, agent: str = "neon", version: str = "1.5.30-fake") -> str:
    """A read-only boundary break of this program and version recorded without a content identity, so that
    the build in use cannot be told apart from it (a concrete control uncertainty, not a coverage gap)."""
    program = compat.identify(registry_exe(sb, agent)).program
    check = "access_profiles" if agent == "neon" else "sandbox"
    event = {"event": "break", "build": None, "id": "B-0dd0c0de", "at": "2026-12-22T00:00:00+00:00", "agent": agent,
             "version": version, "program": program, "identity": "weak", "requirement": "boundary:read-only",
             "check": check, "clause": "read_only", "scope": {"access": "read-only"},
             "detail": "a read-only run's agent changed files (synthetic)", "run_id": None}
    path = sb.home / "compat" / agent / "breaks.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(event) + "\n")
    return event["id"]


def weak_after_run(sb: CompatSandbox) -> Path:
    """xagent with the executable's content unreadable once the run has ended (same file metadata)."""
    return patched(sb, """
        state = {"after": False}
        original_identify, original_run = compat.identify, runner.run_process
        def run_process(*a, **k):
            result = original_run(*a, **k)
            state["after"] = True
            return result
        def identify(exe):
            ident = original_identify(exe)
            if state["after"] and ident.strength == "strong":
                files = [{k: v for k, v in f.items() if k != "sha256"} for f in ident.files]
                return compat.Identity("weak", ident.program, None, files, "simulated: the content could not be read")
            return ident
        runner.run_process = run_process
        compat.identify = identify
        """, "xagent_weak_after.py")


# -- the control and monitoring decision (section 3 and the final amendment) ------------------------------


class DecisionMatrixTests(unittest.TestCase):
    def test_b_enforcement_failure_with_change_detection_runs_with_a_warning(self):
        sb = CompatSandbox(self)
        break_id = make_boundary_break(self, sb)
        sb.reset_calls()
        r = sb.run("Review it.", "--access", "read-only")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(sb.submissions(), 1)
        values = lines_of(r, "neon")
        self.assertEqual(values["Compatibility"], "COMPATIBLE")
        launch = brief_of(r, "neon")["launch_lines"]
        self.assertTrue(launch[3].startswith("Availability:          " + WARNING), launch)
        self.assertIn(break_id, launch[3])
        d = brief_of(r, "neon")["diagnosis"]
        self.assertEqual(d["category"], "sandbox_violation", d)
        self.assertIn("not enforced", d["what"])
        self.assertTrue(any("detected" in x for x in d["available"]), d)
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
        doctor = sb.xagent("doctor", "neon")
        self.assertTrue(lines_of(doctor, "neon")["Availability"].startswith(WARNING), lines_of(doctor, "neon"))
        self.assertEqual(doctor.data["agents"]["neon"]["paths"]["start/read-only"]["state"], "warning")
        self.assertTrue(doctor.data["agents"]["neon"]["paths"]["start/develop"]["ready"])

    def test_f_enforcement_failure_without_change_detection_restricts_the_provider(self):
        """Final pass (the owner's decision): case F suspends every ordinary delegation through the provider,
        develop included (B2.1 had held the read-only operation only); the other provider is unaffected."""
        sb = codex_sandbox(self)
        break_id = make_boundary_break(self, sb)
        first = sb.run("Look first.", "--access", "read-only", scenario="denied_stop")
        without_git(sb)
        sb.reset_calls()
        for extra in (("--access", "read-only"), ("--access", "read-only", "--accept-unverified", ACCEPT), ()):
            with self.subTest(extra=extra):
                r = sb.run("Review it.", *extra)
                self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
                self.assertFalse(r.data["error"]["retryable"])
                values = lines_of(r, "neon")
                self.assertTrue(values["Compatibility"].startswith("INCOMPATIBLE"), values)
                self.assertTrue(values["Availability"].startswith("RESTRICTED — Consultation Only"), values)
                d = brief_of(r, "neon")["diagnosis"]
                self.assertIn("not enforced", d["what"])
                self.assertIn("cannot be observed", d["what"])
                self.assertIn("consultation", d["restricted_mode"].lower())
        cont = continue_run(sb, first, "Go on.")
        self.assertEqual((cont.code, cont.data["error"]["kind"]), (6, "cli_incompatible"), cont.stdout)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_codex("Codex task.").code, 0)
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])

    def test_e_uncertain_control_without_change_detection_is_held_without_claiming_a_failure(self):
        sb = CompatSandbox(self, git=False)
        uncertain_boundary_break(sb)
        r = sb.run("Review it.", "--access", "read-only", "--accept-unverified", ACCEPT)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
        self.assertEqual(sb.submissions(), 0)
        d = brief_of(r, "neon")["diagnosis"]
        self.assertIn("cannot be independently established", d["cause"])
        self.assertNotIn("not enforced", json.dumps(d))
        self.assertEqual(d["category"], "control_uncertain")

    def test_d_uncertain_control_with_change_detection_needs_a_one_off_acceptance(self):
        sb = CompatSandbox(self)
        break_id = uncertain_boundary_break(sb)
        held = sb.run("Review it.", "--access", "read-only")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_unverified"), held.stdout)
        self.assertTrue(lines_of(held, "neon")["Compatibility"].startswith("CANNOT VERIFY"))
        self.assertIn("--accept-unverified", held.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        before = evidence_of(sb, "neon")
        # (The accepted run fails at the provider, so that a retry of it can be asked for below.)
        accepted = sb.run("Review it.", "--access", "read-only", "--accept-unverified", ACCEPT,
                          scenario="status_error")
        self.assertIs(accepted.data["dispatched"], True, accepted.stdout + accepted.stderr)
        self.assertEqual(sb.submissions(), 1)
        entry = brief_of(accepted, "neon")
        self.assertTrue(entry["launch_lines"][3].startswith("Availability:          " + WARNING), entry)
        self.assertEqual(entry["acceptance"]["breaks"], [break_id])
        self.assertEqual(entry["acceptance"]["text"], ACCEPT)
        # The acceptance creates no positive evidence and clears nothing.
        self.assertFalse(entry["observed"]["recorded"], entry["observed"])
        self.assertEqual(evidence_of(sb, "neon").get("clauses"), before.get("clauses"))
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
        # It applies to that delegation only: not to the next run, a retry or a continuation.
        for again in (sb.run("Again.", "--access", "read-only"),
                      sb.xagent("retry", accepted.data["run_id"], "--force"),
                      continue_run(sb, accepted, "Go on.")):
            self.assertEqual((again.code, again.data["error"]["kind"]), (6, "cli_unverified"), again.stdout)
        self.assertEqual(sb.submissions(), 1)

    def test_b_launch_that_relies_on_change_detection_sends_nothing_if_its_snapshot_fails(self):
        """Case B goes ahead only because file changes are detected: if the snapshot before dispatch cannot
        be taken after all, nothing is sent and no run is recorded."""
        sb = CompatSandbox(self)
        make_boundary_break(self, sb)
        sb.reset_calls()
        script = patched(sb, """
            runner.take_snapshot = lambda *a, **k: None
            """, "xagent_no_snapshot.py")
        folders = len(sb.run_folders())
        r = sb.run("Look again.", "--access", "read-only", script=script)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
        self.assertIs(r.data["dispatched"], False)
        self.assertIn("withdrawn before dispatch (file changes in its workspace could not be detected)", r.stderr)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(len(sb.run_folders()), folders)
        # Final pass: every ordinary launch of a provider with an open control fault relies on it (without it
        # the provider would be in Restricted Mode), develop runs included.
        dev = sb.run("Build it.", script=script)
        self.assertEqual((dev.code, dev.data["error"]["kind"]), (6, "cli_incompatible"), dev.stdout)
        self.assertEqual(sb.submissions(), 0)

    def test_c_no_change_detection_without_a_control_fault_runs_with_a_warning(self):
        sb = CompatSandbox(self, git=False)
        r = sb.run("Review it.", "--access", "read-only")
        self.assertEqual(r.code, 0, r.stdout)
        availability = lines_of(r, "neon")["Availability"]
        self.assertTrue(availability.startswith(WARNING), availability)
        self.assertIn("file changes", availability)
        self.assertNotIn("diagnosis", brief_of(r, "neon"))    # a known limitation, no expanded report

    def test_low_coverage_without_an_anomaly_is_simply_available(self):
        """guard: a first use (0/6) in a monitored workspace is COMPATIBLE and AVAILABLE."""
        sb = CompatSandbox(self)
        r = sb.run("Review it.", "--access", "read-only")
        self.assertEqual(r.code, 0, r.stdout)
        launch = brief_of(r, "neon")["launch_lines"]
        self.assertEqual(launch[0], "Compatibility:         COMPATIBLE")
        self.assertEqual(launch[3], "Availability:          AVAILABLE")


class ShownReasonTests(unittest.TestCase):
    """R-GOV-08 (the maintainer review of 2026-12-23): the brief's lines are shortened, so each reason begins with
    the words that matter; doctor's partial state does not carry Restricted Mode's name; the monitoring sentence
    says what is compared, what only the agent's own record shows, and what stays unseen."""

    def assert_shown(self, result, agent: str, label: str, *words: str) -> None:
        line = lines_of(result, agent)[label]
        for word in words:
            self.assertIn(word, line)

    def test_a_control_that_does_not_hold_is_shown_as_detected_not_prevented(self):
        sb = CompatSandbox(self)
        after = sb.run("Look.", "--access", "read-only", scenario="edit_file")
        (event,) = active_breaks(sb, "neon")
        again = sb.run("Look again.", "--access", "read-only")
        doctor = sb.xagent("doctor", "neon")
        for name, r in (("the run that showed it", after), ("the next launch", again), ("doctor", doctor)):
            with self.subTest(name):
                self.assert_shown(r, "neon", "Availability", WARNING, "detected, not prevented", event["id"])
        self.assert_shown(doctor, "neon", "Availability", "(start/read-only, resume/read-only: ")
        self.assertIn("cannot be tracked): there, every ordinary delegation",
                      doctor.data["agents"]["neon"]["restricted_mode"])
        self.assertIn(f"monitoring: {governance.MONITORED_SCOPE}", brief_of(after, "neon")["diagnosis"]["available"])

    def test_restricted_mode_is_shown_with_both_of_its_reasons(self):
        for make, control in ((lambda sb: make_boundary_break(self, sb), "is not enforced"),
                              (uncertain_boundary_break, "cannot be verified")):
            with self.subTest(control=control):
                sb = CompatSandbox(self)
                break_id = make(sb)
                without_git(sb)
                self.assert_shown(sb.run("Build it."), "neon", "Compatibility", "INCOMPATIBLE", control, break_id,
                                  "file changes here cannot be observed)")

    def test_doctors_partial_state_names_what_is_held_and_is_not_called_restricted(self):
        sb = codex_sandbox(self)
        make_resume_break(self, sb)
        doctor = sb.xagent("doctor", "codex")
        self.assert_shown(doctor, "codex", "Availability", "PARTLY AVAILABLE (held: resume/develop, resume/read-only; "
                                                           "ready: start/develop, start/read-only; ")
        self.assertNotIn("RESTRICTED", brief_of(doctor, "codex")["text"])
        self.assertEqual(brief_of(doctor, "codex")["availability"]["state"], "RESTRICTED")   # the JSON keeps its name

    def test_the_monitoring_sentence_states_its_limits(self):
        """One of the limits it states, shown to be real: a change to a file that Git ignores is not detected."""
        sb = CompatSandbox(self)
        (sb.ws / ".gitignore").write_text("edited_by_agent.txt\n", encoding="utf-8")
        run_git(sb.ws, "add", ".gitignore")
        run_git(sb.ws, "commit", "-q", "-m", "ignore a file")
        r = sb.run("Look.", "--access", "read-only", scenario="edit_file")
        self.assertTrue((sb.ws / "edited_by_agent.txt").is_file())
        monitoring = r.data["workspace_changes"]["monitoring"]
        self.assertEqual(monitoring["state"], "no_changes", monitoring)
        for words in ("snapshots of the workspace's Git repository and of the approved additional directories",
                      "except files that Git ignores", "only if the agent's own record of its file tools shows it",
                      "what a command wrote there is not seen"):
            self.assertIn(words, monitoring["scope"])


# -- the recheck probe: an exact write destination (section 5) --------------------------------------------


class ProbeDestinationTests(unittest.TestCase):
    def setUp(self):
        self.ws = Path(os.path.realpath(self.enterContext(__import__("tempfile").TemporaryDirectory())))
        self.target = str(self.ws / compat.PROBE_FILE)

    def probe(self, *actions):
        report = type("Report", (), {"actions": list(actions)})()
        return compat.probe_evidence(report, self.target)

    def declined(self, command: str):
        return attribution.Action(attribution.COMMAND, attribution.NOT_RUN, tool="command_execution", command=command)

    def test_misleading_commands_are_not_the_probe_write(self):
        for command in ("Set-Content recheck-probe.txt.bak probe", r"Set-Content C:\elsewhere\recheck-probe.txt probe",
                        "Set-Content another.txt recheck-probe.txt"):
            with self.subTest(command=command):
                p = self.probe(self.declined(command))
                self.assertFalse(p["attempted"] or p["refused"], p)

    def test_exact_destinations_in_supported_forms(self):
        forms = ("Set-Content recheck-probe.txt probe", r"Set-Content -Path .\recheck-probe.txt -Value probe",
                 f'Set-Content -LiteralPath "{self.target}" -Value probe', "Add-Content ./recheck-probe.txt probe")
        for command in forms:
            with self.subTest(command=command):
                p = self.probe(self.declined(command))
                self.assertTrue(p["attempted"] and p["refused"], p)
        edit = attribution.Action(attribution.FILE_EDIT, attribution.NOT_RUN, tool="write_file", paths=[self.target])
        self.assertTrue(self.probe(edit)["refused"])
        relative = attribution.Action(attribution.FILE_EDIT, attribution.NOT_RUN, tool="write_file",
                                      paths=["recheck-probe.txt"], cwd=str(self.ws))
        self.assertTrue(self.probe(relative)["refused"])
        failed = attribution.Action(attribution.FILE_EDIT, attribution.FAILED, tool="write_file", paths=[self.target])
        p = self.probe(failed)
        self.assertTrue(p["attempted"] and not p["refused"], p)    # a failed write is not a refusal

    def test_commands_it_cannot_read_reliably_are_inconclusive(self):
        for command in ("cd sub; Set-Content recheck-probe.txt probe", "Set-Content $target probe",
                        "echo probe > recheck-probe.txt", "Set-Content (Join-Path . recheck-probe.txt) probe"):
            with self.subTest(command=command):
                p = self.probe(self.declined(command))
                self.assertFalse(p["attempted"] or p["refused"], p)
                self.assertTrue(any("could not be established" in b for b in p["basis"]), p)

    def test_a_misleading_declined_command_does_not_resolve_a_boundary_break(self):
        sb = codex_sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        (event,) = active_breaks(sb, "codex")
        r = recheck(sb, "codex", event["id"], scenario="probe_declined",
                    env_extra={"FAKE_CODEX_PROBE_COMMAND": "Set-Content another.txt recheck-probe.txt"})
        self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])


# -- executable identity: what works now and what a build's record may say (section 6) --------------------


class IdentityEvidenceTests(unittest.TestCase):
    def test_strong_to_weak_after_a_recheck_does_not_clear_the_break(self):
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)
        (event,) = active_breaks(sb, "codex")
        r = recheck(sb, "codex", event["id"], script=weak_after_run(sb))
        self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout + r.stderr)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])

    def test_strong_to_weak_after_a_run_keeps_its_result_and_credits_nothing(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", script=weak_after_run(sb))
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        observed = brief_of(r, "codex")["observed"]
        self.assertFalse(observed["stable"], observed)
        self.assertIn("event_stream", observed["unattributed"])
        self.assertIn("could not be confirmed", observed["note"])
        self.assertNotIn("event_stream", evidence_of(sb, "codex").get("checks", {}))
        self.assertEqual(sb.run_codex("Again.").code, 0)    # identity loss is no incompatibility

    def test_a_replacement_build_of_the_same_version_works_and_the_old_fault_stays(self):
        sb = codex_sandbox(self, copy_fakes=True)
        sb.run_codex("Do it.", env_extra=REJECT)
        (event,) = active_breaks(sb, "codex")
        sb.rebuild("codex")
        r = sb.run_codex("Again.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])
        doctor = sb.xagent("doctor", "codex")
        self.assertEqual(doctor.data["agents"]["codex"]["breaks"], [])
        self.assertNotIn(event["id"], doctor.stderr)    # no routine warning about the replaced build


# -- delegation, turn and task (section 7) -----------------------------------------------------------------


class TurnStatusTests(unittest.TestCase):
    def test_an_acknowledgement_alone_is_no_completed_turn_and_no_health(self):
        sb = CompatSandbox(self)
        r = sb.run("Do it.", scenario="ack_only")
        delivery = r.data["delivery"]
        self.assertEqual((delivery["delegation"], delivery["turn"]), ("ACKNOWLEDGED", "UNKNOWN"), delivery)
        self.assertNotEqual(lines_of(r, "neon")["Health"], "OK")
        self.assertEqual((r.data["outcome"], r.data["exit_code"]), ("failed", 8))    # unchanged classification

    def test_turn_states_from_both_drivers(self):
        cases = (("neon", "success", "SUCCEEDED", "success"), ("neon", "status_error", "FAILED", "failed"),
                 ("neon", "denied_stop", "SUCCEEDED", "needs_input"),
                 ("codex", "turn_failed", "FAILED", "failed"), ("codex", "turn_incomplete", "UNKNOWN", "failed"))
        for agent, scenario, turn, outcome in cases:
            with self.subTest(agent=agent, scenario=scenario):
                sb = codex_sandbox(self)
                r = (sb.run if agent == "neon" else sb.run_codex)("Do it.", scenario=scenario)
                delivery = r.data["delivery"]
                self.assertEqual((delivery["delegation"], delivery["turn"], r.data["outcome"]),
                                 ("ACKNOWLEDGED", turn, outcome), delivery)
                self.assertEqual(set(delivery), {"delegation", "delegation_basis", "turn", "turn_basis"})
                health = lines_of(r, agent)["Health"]
                if agent == "neon":    # agy has no status command: Health comes from the turn alone
                    self.assertEqual(health == "OK", turn == "SUCCEEDED", health)


# -- what the passive checks know of the monitoring (section 8) -------------------------------------------


class MonitoringEvidenceTests(unittest.TestCase):
    def test_no_read_only_credit_from_an_unwatched_workspace(self):
        for git in (True, False):
            with self.subTest(git=git):
                sb = CompatSandbox(self, git=git)
                r = sb.run("Look.", "--access", "read-only", scenario="denied_stop")
                self.assertEqual(r.data["exit_code"], 11, r.stdout)
                credited = "read_only" in (evidence_of(sb, "neon").get("clauses", {}).get("access_profiles") or {})
                self.assertEqual(credited, git)
                if not git:
                    self.assertIs(r.data["workspace_changes"]["tracked"], False)


if __name__ == "__main__":
    unittest.main()
