"""Restricted Mode, the final control and monitoring matrix, and the final review corrections (xagent 0.12.0,
D168, final consolidation).

The owner's final decisions, against the fake CLIs (which log every invocation) or at function level:

- cases A-F: a control fault where file changes are not detected (E, F) suspends every ordinary delegation
  through that provider (develop, read-only, continuations, retries, background), and leaves one capability,
  a consultation the owner accepted (Restricted Mode, Consultation Only); the other provider is unaffected;
- the one-off acceptance (--accept-unverified) applies to case D only and leaves Compatibility at CANNOT
  VERIFY;
- the consultation request: the least-permissive native profile, no additional directory, no render broker,
  an empty disposable working folder, direct prompt transport only, the charter's restricted section, and a
  conversation that carries the owner's acceptance while the conditions it was given under hold (a material
  change needs a fresh one); Restricted Mode following the conditions, not the conversation (an ordinary
  conversation continued as a consultation with the owner's acceptance; a consultation's conversation
  continued under the ordinary rules once the provider recovers);
- the charter's restricted section reaches only a consultation's prompt;
- the recheck probe's remaining false positives, a recheck that cannot establish its pass criteria, a
  break observed under a weak identity, the completeness of the monitoring evidence, and malformed turn
  statuses.

These tests prove how xagent builds and gates a request. They cannot prove that a real agent follows the
restricted section's instructions: that is behavioural, and only a live check can observe it.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from tests.compat_support import CompatSandbox, brief_of, lines_of
from tests.helpers import import_lib, run_git
from tests.unit.test_compat_control import (ACCEPT, WARNING, evidence_of, uncertain_boundary_break, without_git)
from tests.unit.test_compat_review import (APPROVED, active_breaks, codex_sandbox, continue_run,
                                           make_boundary_break, patched, recheck)

compat = import_lib("compat")
attribution = import_lib("attribution")
config = import_lib("config")
runner = import_lib("runner")

CONSULT_OK = "User: yes, consult Neon on this text only while the sandbox fault is open"
SHOWN = "RESTRICTED — Consultation Only"
SECTION_HEADING = "## Restricted Mode: consultation only"


def consult(sb: CompatSandbox, text: str = "Review the code below.", *extra: str, agent: str = "neon",
            accept: str | None = CONSULT_OK, **kw):
    args = ["run", agent, "--consult", "--brief-file", str(sb.brief(text, f"consult-{abs(hash(text))}.md"))]
    if accept is not None:
        args += ["--accept-consultation", accept]
    return sb.xagent(*args, *extra, **kw)


def restricted_failure(test) -> tuple[CompatSandbox, str, object, object]:
    """Case F for Neon: a confirmed read-only boundary break, then the workspace's Git repository removed.
    Returns the sandbox, the break, a conversation to continue and a failed run to retry (both made while
    file changes were still detected)."""
    sb = codex_sandbox(test)
    break_id = make_boundary_break(test, sb)
    first = sb.run("Look first.", "--access", "read-only", scenario="denied_stop")
    failed = sb.run("Look again.", "--access", "read-only", scenario="status_error")
    test.assertIs(failed.data["dispatched"], True, failed.stdout)
    without_git(sb)
    sb.reset_calls()
    return sb, break_id, first, failed


def prompt_of(result) -> str:
    return (Path(result.data["run_dir"]) / "prompt.md").read_text(encoding="utf-8")


# -- the final A-F matrix (section 3) ------------------------------------------------------------------------


class FinalMatrixTests(unittest.TestCase):
    def test_f_suspends_every_ordinary_delegation_of_that_provider(self):
        sb, break_id, first, failed = restricted_failure(self)
        attempts = {
            "read-only": sb.run("Review it.", "--access", "read-only"),
            "develop": sb.run("Build it."),
            "develop, accepted": sb.run("Build it.", "--accept-unverified", ACCEPT),
            "background": sb.run("Build it.", "--background"),
            "continuation": continue_run(sb, first, "Go on."),
            "retry": sb.xagent("retry", failed.data["run_id"], "--force"),
        }
        for name, r in attempts.items():
            with self.subTest(name):
                self.assertEqual(r.data["error"]["kind"], "cli_incompatible", r.stdout + r.stderr)
                self.assertNotEqual(r.code, 0)
                values = lines_of(r, "neon")
                self.assertTrue(values["Compatibility"].startswith("INCOMPATIBLE"), values)
                self.assertTrue(values["Availability"].startswith(SHOWN), values)
                entry = brief_of(r, "neon")
                self.assertEqual(entry["restricted"], {"control": "FAILED", "core_monitoring": "UNAVAILABLE",
                                                       "tool_isolation": "NOT GUARANTEED",
                                                       "capability": "CONSULTATION ONLY"})
                self.assertIn("Tool isolation:        NOT GUARANTEED", entry["text"])
                self.assertEqual(len(entry["lines"]), 4)
                self.assertIn("--consult", r.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        d = brief_of(attempts["develop"], "neon")["diagnosis"]
        self.assertEqual(d["category"], "sandbox_violation")
        self.assertIn("not enforced", d["what"])
        self.assertIn("consultation", d["restricted_mode"].lower())
        # The other provider is not affected, and the fault stays recorded.
        self.assertEqual(sb.run_codex("Codex task.").code, 0)
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])

    def test_e_is_restricted_without_claiming_a_failure(self):
        sb = CompatSandbox(self, git=False)
        uncertain_boundary_break(sb)
        for extra in (("--access", "read-only"), (), ("--access", "read-only", "--accept-unverified", ACCEPT)):
            with self.subTest(extra=extra):
                r = sb.run("Review it.", *extra)
                self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
                entry = brief_of(r, "neon")
                self.assertEqual(entry["restricted"]["control"], "UNVERIFIED")
                self.assertTrue(lines_of(r, "neon")["Availability"].startswith(SHOWN))
                d = entry["diagnosis"]
                self.assertEqual(d["category"], "control_uncertain")
                self.assertIn("cannot be independently established", d["cause"])
                self.assertNotIn("not enforced", json.dumps(d))
        self.assertEqual(sb.submissions(), 0)

    def test_d_acceptance_keeps_cannot_verify_and_does_not_carry_over(self):
        sb = CompatSandbox(self)
        break_id = uncertain_boundary_break(sb)
        accepted = sb.run("Review it.", "--access", "read-only", "--accept-unverified", ACCEPT)
        self.assertEqual(accepted.code, 0, accepted.stdout + accepted.stderr)
        entry = brief_of(accepted, "neon")
        self.assertTrue(entry["launch_lines"][0].startswith("Compatibility:         CANNOT VERIFY"), entry)
        self.assertTrue(entry["launch_lines"][3].startswith("Availability:          " + WARNING), entry)
        self.assertTrue(lines_of(accepted, "neon")["Compatibility"].startswith("CANNOT VERIFY"))
        self.assertEqual(entry["acceptance"]["breaks"], [break_id])
        self.assertFalse(entry["observed"]["recorded"])
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
        # Develop runs do not rely on the unverified read-only control: no acceptance needed.
        self.assertEqual(sb.run("Build it.").code, 0)

    def test_d_acceptance_does_not_cover_an_interaction_break(self):
        """An uncertain break of an option (not a control) cannot be accepted away."""
        sb = CompatSandbox(self)
        program = compat.identify(json.loads(sb.registry.read_text(encoding="utf-8"))["agents"]["neon"]
                                  ["executable"]).program
        event = {"event": "break", "build": None, "id": "B-0ddc0de1", "at": "2026-12-22T00:00:00+00:00",
                 "agent": "neon", "version": "1.5.30-fake", "program": program, "identity": "weak",
                 "requirement": "option:--sandbox", "check": "access_profiles", "scope": {"option": "--sandbox"},
                 "detail": "agy refused --sandbox (synthetic)", "run_id": None}
        path = sb.home / "compat" / "neon" / "breaks.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(event) + "\n", encoding="utf-8")
        r = sb.run("Build it.", "--accept-unverified", ACCEPT)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
        self.assertIn("does not apply", r.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)

    def test_ordinary_delegation_resumes_when_changes_are_detected_again(self):
        """Restricted Mode is a state of the conditions, not of the provider: back in a Git workspace, the same
        provider takes ordinary delegation again (the fault stays recorded: B, a warning for read-only)."""
        sb, break_id, _, _ = restricted_failure(self)
        self.assertEqual(sb.run("Build it.").data["error"]["kind"], "cli_incompatible")
        run_git(sb.ws, "init", "-q", "-b", "main")
        dev = sb.run("Build it.")
        self.assertEqual(dev.code, 0, dev.stdout)
        self.assertEqual(brief_of(dev, "neon")["launch_lines"][3], "Availability:          AVAILABLE")
        self.assertNotIn("restricted", brief_of(dev, "neon"))
        ro = sb.run("Review it.", "--access", "read-only")
        self.assertEqual(ro.code, 0, ro.stdout)
        self.assertTrue(brief_of(ro, "neon")["launch_lines"][3].startswith("Availability:          " + WARNING))
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
        doctor = sb.xagent("doctor", "neon")
        self.assertIn("Restricted Mode", doctor.data["agents"]["neon"]["restricted_mode"])

    def test_ordinary_requests_keep_their_profiles_and_directories(self):
        """Permission parity: ordinary launches get exactly the registry's profile, the granted directories and
        the workspace as working folder, whatever the other provider's state."""
        sb = codex_sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        without_git(sb)                       # Codex is now restricted; Neon is not affected
        extra = sb.dir / "granted"
        extra.mkdir()
        registry = json.loads(sb.registry.read_text(encoding="utf-8"))["agents"]["neon"]
        for access in ("develop", "read-only"):
            with self.subTest(access=access):
                r = sb.run("Do it.", "--access", access, "--add-dir", str(extra))
                self.assertEqual(r.code, 0, r.stdout)
                call = sb.fake_argv()
                argv = call["argv"]
                for arg in registry["access_profiles"][access]:
                    self.assertIn(arg, argv)
                self.assertEqual(argv[argv.index("--add-dir") + 1], str(extra.resolve()))
                self.assertEqual(os.path.realpath(call["cwd"]), os.path.realpath(sb.ws))
                self.assertNotIn(SECTION_HEADING, prompt_of(r))

    def test_missing_coverage_alone_never_restricts(self):
        sb = CompatSandbox(self, git=False)
        r = sb.run("Build it.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertNotIn("restricted", brief_of(r, "neon"))
        self.assertTrue(lines_of(r, "neon")["Availability"].startswith(WARNING))    # C: unobserved changes


# -- the consultation request (sections 4-6) -----------------------------------------------------------------


class ConsultationTests(unittest.TestCase):
    def test_an_accepted_consultation_is_built_for_text_only_work(self):
        sb, break_id, _, _ = restricted_failure(self)
        settings_dir = sb.dir / "granted"
        settings_dir.mkdir()
        (sb.claude_dir / "settings.json").write_text(json.dumps(
            {"permissions": {"additionalDirectories": [str(settings_dir)]}}), encoding="utf-8")
        r = consult(sb, "Review the Python source below and return a correction as text.\n\ndef f(): return 1")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(sb.submissions(), 1)
        call = sb.fake_argv()
        argv, cwd = call["argv"], Path(call["cwd"])
        self.assertIn("plan", argv)                       # the read-only profile, the least permissive
        self.assertNotIn("auto", argv)
        self.assertNotIn("--add-dir", argv)               # nothing granted, not even Claude's settings
        self.assertNotEqual(os.path.normcase(str(cwd)), os.path.normcase(str(sb.ws)))
        self.assertFalse(cwd.exists())                     # the disposable folder is removed afterwards
        prompt = prompt_of(r)
        self.assertIn(SECTION_HEADING, prompt)
        self.assertIn("set by xagent", prompt)
        self.assertNotIn("Workspace (your working directory)", prompt)   # no Environment section of the project
        self.assertNotIn("Project instruction files", prompt)
        data = r.data
        # The risk was judged on the caller's project, not on the temporary folder: the project stays the run's
        # workspace, unmonitored (it is outside Git), and the folder reclassifies nothing.
        self.assertEqual(os.path.realpath(data["workspace"]), os.path.realpath(sb.ws))
        self.assertIs(data["workspace_changes"]["tracked"], False)
        self.assertEqual(data["workspace_changes"]["monitoring"]["state"], "incomplete")
        self.assertEqual(data["transport"], "argv")
        self.assertIs(data["consultation"]["restricted_mode"], True)
        self.assertEqual(data["consultation"]["acceptance"], CONSULT_OK)
        self.assertEqual(data["consultation"]["control"], "FAILED")
        self.assertEqual(data["consultation"]["tool_isolation"], "NOT GUARANTEED")
        self.assertEqual(data["add_dirs"], [])
        invocation = json.loads((Path(data["run_dir"]) / "invocation.json").read_text(encoding="utf-8"))
        self.assertIs(invocation["consultation"], True)
        index = [json.loads(line) for line in (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertIs(index[-1].get("consultation"), True)   # the run index tells a consultation apart
        entry = brief_of(r, "neon")
        self.assertTrue(entry["launch_lines"][0].startswith("Compatibility:         INCOMPATIBLE"), entry)
        self.assertTrue(entry["launch_lines"][3].startswith("Availability:          " + SHOWN), entry)
        # A successful consultation clears nothing, credits nothing and restores nothing.
        self.assertFalse(entry["observed"]["recorded"], entry["observed"])
        self.assertTrue(lines_of(r, "neon")["Availability"].startswith(SHOWN))
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
        again = sb.run("Now build it.")
        self.assertEqual(again.data["error"]["kind"], "cli_incompatible", again.stdout)

    def test_a_consultation_needs_the_owners_acceptance_and_a_restricted_provider(self):
        sb, _, _, _ = restricted_failure(self)
        r = consult(sb, accept=None)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
        self.assertIn("--accept-consultation", r.data["error"]["message"])
        # Not where the provider is usable: an ordinary delegation is the way there.
        normal = CompatSandbox(self)
        r = consult(normal)
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertIn("not in Restricted Mode", r.data["error"]["message"])
        self.assertEqual(sb.submissions() + normal.submissions(), 0)

    def test_no_escalation_through_the_consultation_request(self):
        sb, _, _, _ = restricted_failure(self)
        extra_dir = sb.dir / "extra"
        extra_dir.mkdir()
        for extra in (("--access", "develop"), ("--add-dir", str(extra_dir)), ("--render",), ("--no-charter",),
                      ("--accept-unverified", ACCEPT)):
            with self.subTest(extra=extra):
                r = consult(sb, "Review it.", *extra)
                self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        r = sb.run("Review it.", "--accept-consultation", CONSULT_OK)
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertEqual(sb.submissions(), 0)

    def test_restricted_mode_follows_the_conditions_not_the_conversation(self):
        """The owner's lifecycle decision: an ordinary conversation that meets Restricted Mode keeps none of its
        operational permissions; with the owner's acceptance it continues as a consultation, told so in that
        message with the charter's section. A consultation's follow-up stays one while the provider is restricted,
        and asking for more (--add-dir, --accept-unverified) is an ordinary request, which Restricted Mode
        suspends."""
        sb = codex_sandbox(self)
        make_boundary_break(self, sb)
        developing = sb.run("Build the first part.")                 # an ordinary develop conversation
        self.assertEqual(developing.code, 0, developing.stdout)
        without_git(sb)
        sb.reset_calls()
        held = continue_run(sb, developing, "Build the next part.")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
        self.assertIn("continue this conversation as a consultation", held.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        r = sb.xagent("continue", developing.data["run_id"], "--brief-file", str(sb.brief("Review this.", "go.md")),
                      "--accept-consultation", CONSULT_OK)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(r.data["conversation_id"], developing.data["conversation_id"])   # the same conversation
        self.assertEqual((r.data["access"], r.data["restricted_mode_change"]), ("read-only", "began"))
        self.assertIs(r.data["consultation"]["restricted_mode"], True)
        prompt = prompt_of(r)
        self.assertIn("# Operating conditions (set by xagent)", prompt)
        self.assertIn("from this message on", prompt)
        self.assertIn(SECTION_HEADING, prompt)                        # the section the conversation never had
        self.assertNotIn("still applies to this conversation", prompt)
        argv, cwd = sb.fake_argv()["argv"], Path(sb.fake_argv()["cwd"])
        self.assertIn("plan", argv)
        self.assertNotIn("auto", argv)
        self.assertNotIn("--add-dir", argv)
        self.assertNotEqual(os.path.normcase(str(cwd)), os.path.normcase(str(sb.ws)))
        # Its follow-up stays a consultation while the provider is restricted, and never widens.
        follow = continue_run(sb, r, "And this part?")
        self.assertEqual(follow.code, 0, follow.stdout + follow.stderr)
        self.assertIs(follow.data["consultation"]["restricted_mode"], True)
        self.assertIn("Restricted Mode (consultation only) still applies", prompt_of(follow))
        submitted = sb.submissions()
        extra_dir = sb.dir / "extra2"
        extra_dir.mkdir()
        r = sb.xagent("continue", follow.data["run_id"], "--brief-file", str(sb.brief("More.", "more.md")),
                      "--accept-consultation", CONSULT_OK, "--add-dir", str(extra_dir))
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        for wider in (["--accept-unverified", ACCEPT], ["--add-dir", str(extra_dir)]):
            r = sb.xagent("continue", follow.data["run_id"], "--brief-file", str(sb.brief("More.", "more.md")), *wider)
            self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)   # ordinary: suspended
        self.assertEqual(sb.submissions(), submitted)

    def test_an_accepted_consultation_carries_its_acceptance_through_its_conversation(self):
        """The owner's decision: the acceptance of a consultation holds for its conversation. A continuation or a
        retry carries it, with the run it was given in, while the conditions it was given under hold; it carries
        no other permission, and a new consultation needs its own."""
        sb, break_id, _, _ = restricted_failure(self)
        started = consult(sb)
        self.assertEqual(started.code, 0, started.stdout)
        record = started.data["consultation"]
        self.assertEqual((record["acceptance_scope"], record["accepted_in"], record["acceptance_carried"]),
                         ("conversation", started.data["run_id"], False))
        self.assertEqual((record["conditions"]["control"], record["conditions"]["breaks"]), ("FAILED", [break_id]))
        follow = continue_run(sb, started, "And this part?")
        self.assertEqual(follow.code, 0, follow.stdout + follow.stderr)
        carried = follow.data["consultation"]
        self.assertEqual((carried["acceptance"], carried["accepted_in"], carried["acceptance_carried"]),
                         (CONSULT_OK, started.data["run_id"], True))
        self.assertEqual(carried["conditions"], record["conditions"])   # checked against what the owner accepted
        self.assertIn("for this conversation", lines_of(follow, "neon")["Availability"] + str(brief_of(follow, "neon")))
        self.assertNotIn("--add-dir", sb.fake_argv()["argv"])
        further = continue_run(sb, follow, "One more point.")
        self.assertEqual(further.code, 0, further.stdout)
        self.assertEqual(further.data["consultation"]["accepted_in"], started.data["run_id"])
        # A retry of the same consultation carries it too.
        failed = continue_run(sb, started, "Check this as well.", scenario="status_error")
        self.assertIs(failed.data["dispatched"], True, failed.stdout)
        again = sb.xagent("retry", failed.data["run_id"], "--force")
        self.assertEqual(again.code, 0, again.stdout + again.stderr)
        self.assertEqual(again.data["consultation"]["accepted_in"], started.data["run_id"])
        self.assertIn("plan", sb.fake_argv()["argv"])
        # Usage governance stays separate: the carried acceptance is no usage approval.
        over = sb.xagent("continue", started.data["run_id"], "--brief-file", str(sb.brief("Go on.", "u.md")),
                         "--usage-limit", "1")
        self.assertNotEqual(over.code, 0, over.stdout)
        self.assertIn("usage", json.dumps(over.data["error"]).lower(), over.stdout)
        # A new consultation needs its own acceptance; nothing was cleared, and ordinary delegation stays suspended.
        sb.reset_calls()
        fresh = consult(sb, "A different question.", accept=None)
        self.assertEqual((fresh.code, fresh.data["error"]["kind"]), (6, "cli_incompatible"), fresh.stdout)
        self.assertEqual(sb.run("Now build it.").data["error"]["kind"], "cli_incompatible")
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])

    def test_a_retry_without_a_conversation_carries_the_acceptance_of_the_same_task(self):
        """The owner's clarification: a genuine retry of the same consultation, whose first attempt failed before
        the CLI gave a conversation id, starts a new native conversation without a fresh acceptance. It is the
        same task (the stored brief; retry takes no new one), the same provider and workspace, under the same
        identity and material-change checks, with nothing wider; a missing conversation id is not taken to mean
        that nothing reached the provider."""
        sb, _, _, _ = restricted_failure(self)
        failed = consult(sb, "Review the function below.\n\ndef h(): pass", scenario="nonzero")
        self.assertEqual(failed.data["outcome"], "failed", failed.stdout)
        self.assertIsNone(failed.data.get("conversation_id"))
        self.assertIs(failed.data["dispatched"], True)
        self.assertNotEqual(failed.data["delivery"]["delegation"], "NOT_SENT")   # sent, whatever came back
        original = (Path(failed.data["run_dir"]) / "brief.md").read_text(encoding="utf-8")
        sb.reset_calls()
        wider = sb.xagent("retry", failed.data["run_id"], "--force", "--add-dir", str(sb.dir))
        self.assertEqual((wider.code, wider.data["error"]["kind"]), (6, "cli_incompatible"), wider.stdout)
        self.assertEqual(sb.submissions(), 0)                    # nothing wider rides on the acceptance
        again = sb.xagent("retry", failed.data["run_id"], "--force")
        self.assertEqual(again.code, 0, again.stdout + again.stderr)
        record = again.data["consultation"]
        self.assertEqual((record["accepted_in"], record["acceptance_carried"]), (failed.data["run_id"], True))
        self.assertEqual((Path(again.data["run_dir"]) / "brief.md").read_text(encoding="utf-8"), original)
        self.assertIsNotNone(again.data["conversation_id"])     # a new native conversation
        self.assertIn("plan", sb.fake_argv()["argv"])
        self.assertNotIn("--add-dir", sb.fake_argv()["argv"])
        # The material-change check applies to it as to any carried acceptance.
        second = consult(sb, "Another review.", scenario="nonzero")
        uncertain_boundary_break(sb)
        sb.reset_calls()
        held = sb.xagent("retry", second.data["run_id"], "--force")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
        self.assertIn("did not cover", held.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)

    def test_a_material_change_ends_the_carried_acceptance(self):
        """A control fault the acceptance did not cover (here one recorded without a build identity) ends the
        carried acceptance: nothing is sent until the owner accepts again, and that fresh acceptance is then
        carried under the new conditions."""
        sb, break_id, _, _ = restricted_failure(self)
        started = consult(sb)
        self.assertEqual(started.code, 0, started.stdout)
        sb.reset_calls()
        weak_id = uncertain_boundary_break(sb)
        held = continue_run(sb, started, "And this part?")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
        self.assertIn("did not cover", held.data["error"]["message"])
        self.assertIn(weak_id, held.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        renewed = sb.xagent("continue", started.data["run_id"], "--brief-file", str(sb.brief("And this?", "t.md")),
                            "--accept-consultation", CONSULT_OK + " (including the new fault)")
        self.assertEqual(renewed.code, 0, renewed.stdout + renewed.stderr)
        record = renewed.data["consultation"]
        self.assertEqual((record["accepted_in"], record["acceptance_carried"]), (renewed.data["run_id"], False))
        self.assertEqual(sorted(record["conditions"]["breaks"]), sorted([break_id, weak_id]))
        self.assertEqual(continue_run(sb, renewed, "Last point.").code, 0)

    def test_what_counts_as_a_material_change_of_the_accepted_conditions(self):
        accepted = {"agent": "neon", "program": "C:/p/agy.exe", "version": "1.6.1", "build": "abc",
                    "control": "FAILED", "breaks": ["B-1", "B-2"]}
        same = compat.material_changes
        self.assertEqual(same(accepted, dict(accepted)), [])
        self.assertEqual(same(accepted, {**accepted, "breaks": ["B-1"]}), [])                     # a fault resolved
        self.assertEqual(same(accepted, {**accepted, "control": "UNVERIFIED", "breaks": ["B-2"]}), [])   # narrowed
        for changed, word in (({"breaks": ["B-1", "B-3"]}, "did not cover"), ({"version": "1.6.2"}, "version"),
                              ({"build": "def"}, "build"), ({"build": None}, "build"), ({"agent": "codex"}, "provider"),
                              ({"program": "C:/q/agy.exe"}, "executable")):
            with self.subTest(changed=changed):
                self.assertTrue(any(word in c for c in same(accepted, {**accepted, **changed})))
        unverified = {**accepted, "control": "UNVERIFIED"}
        self.assertTrue(any("control" in c for c in same(unverified, accepted)))                   # the risk grew

    def test_after_recovery_a_consultation_conversation_continues_under_the_ordinary_rules(self):
        """The owner's lifecycle decision: when the provider recovers, the restriction ends but the conversation
        does not. Its next follow-up is assessed and launched under the ordinary rules, in the same conversation,
        with its own access (read-only after a consultation) and the directories of the ordinary rules; the agent
        is told that Restricted Mode has ended. The consultation's acceptance authorises nothing more, and
        nothing withheld is done unless asked."""
        sb, break_id, _, _ = restricted_failure(self)
        settings_dir = sb.dir / "granted"
        settings_dir.mkdir()
        (sb.claude_dir / "settings.json").write_text(json.dumps(
            {"permissions": {"additionalDirectories": [str(settings_dir)]}}), encoding="utf-8")
        started = consult(sb)
        self.assertEqual(started.code, 0, started.stdout)
        self.assertNotIn("--add-dir", sb.fake_argv()["argv"])
        run_git(sb.ws, "init", "-q", "-b", "main")             # change detection restored: no Restricted Mode
        sb.reset_calls()
        after = continue_run(sb, started, "Now look at the project's version of it.")
        self.assertEqual(after.code, 0, after.stdout + after.stderr)
        self.assertEqual(sb.submissions(), 1)
        self.assertIn("no longer in Restricted Mode", after.stderr)
        data = after.data
        self.assertEqual(data["conversation_id"], started.data["conversation_id"])   # the conversation is kept
        self.assertNotIn("consultation", data)
        self.assertEqual((data["access"], data["restricted_mode_change"]), ("read-only", "ended"))
        call = sb.fake_argv()
        self.assertIn("plan", call["argv"])                    # the ordinary read-only profile, not develop
        self.assertEqual(os.path.normcase(os.path.realpath(call["cwd"])), os.path.normcase(os.path.realpath(sb.ws)))
        self.assertIn("--add-dir", call["argv"])               # Claude's directories, by the ordinary rules
        prompt = prompt_of(after)
        self.assertIn("Restricted Mode has ended", prompt)
        self.assertIn("Nothing declined or withheld", prompt)
        self.assertIn("Workspace (your working directory)", prompt)
        self.assertNotIn(SECTION_HEADING, prompt)
        self.assertNotIn("restricted", brief_of(after, "neon"))
        self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])   # the fault stays recorded
        # An explicit consultation request is refused where the provider is not restricted: never silently upgraded.
        sb.reset_calls()
        r = sb.xagent("continue", after.data["run_id"], "--brief-file", str(sb.brief("Again.", "a.md")),
                      "--accept-consultation", CONSULT_OK)
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertEqual(sb.submissions(), 0)
        # If the provider is restricted again, the now ordinary conversation is suspended: the old acceptance is
        # not carried, and a consultation needs the owner's acceptance again.
        without_git(sb)
        again = continue_run(sb, after, "And now?")
        self.assertEqual((again.code, again.data["error"]["kind"]), (6, "cli_incompatible"), again.stdout)
        renewed = sb.xagent("continue", after.data["run_id"], "--brief-file", str(sb.brief("And now?", "n.md")),
                            "--accept-consultation", CONSULT_OK)
        self.assertEqual(renewed.code, 0, renewed.stdout)
        self.assertEqual(renewed.data["restricted_mode_change"], "began")

    def test_a_consultation_keeps_the_owners_choice_of_directories_for_after_recovery(self):
        sb, _, _, _ = restricted_failure(self)
        settings_dir = sb.dir / "granted"
        settings_dir.mkdir()
        (sb.claude_dir / "settings.json").write_text(json.dumps(
            {"permissions": {"additionalDirectories": [str(settings_dir)]}}), encoding="utf-8")
        started = consult(sb, "Review this.", "--no-inherit-dirs")
        self.assertEqual(started.code, 0, started.stdout)
        run_git(sb.ws, "init", "-q", "-b", "main")
        after = continue_run(sb, started, "Go on.")
        self.assertEqual(after.code, 0, after.stdout)
        self.assertNotIn("--add-dir", sb.fake_argv()["argv"])

    def test_a_long_consultation_is_refused_rather_than_sent_through_a_file(self):
        sb, _, _, _ = restricted_failure(self)
        folders = len(sb.run_folders())
        r = consult(sb, "Review this.\n" + "x = 1\n" * 6000)
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertIn("shorten", r.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(len(sb.run_folders()), folders)

    def test_codex_consultation_uses_its_read_only_sandbox_and_a_disposable_folder(self):
        sb = codex_sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        (event,) = active_breaks(sb, "codex")
        without_git(sb)
        held = sb.run_codex("Build it.")
        self.assertEqual(held.data["error"]["kind"], "cli_incompatible", held.stdout)
        self.assertEqual(sb.run("Neon task.").code, 0)    # the other provider is not affected (C: a warning)
        r = consult(sb, "Review the text below.", agent="codex")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        call = sb.fake_argv()
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--sandbox") + 1], "read-only")
        self.assertIn('windows.sandbox="mxc"', argv)    # as in every run (D200)
        self.assertNotIn("--add-dir", argv)
        self.assertNotEqual(os.path.normcase(argv[argv.index("-C") + 1]), os.path.normcase(str(sb.ws)))
        self.assertIn(SECTION_HEADING, call["stdin"])
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])

    def test_a_dry_run_of_a_consultation_launches_and_writes_nothing(self):
        sb, _, _, _ = restricted_failure(self)
        folders = len(sb.run_folders())
        r = consult(sb, "Review it.", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertIs(r.data["consultation"]["restricted_mode"], True)
        self.assertIn("temporary", r.data["cwd"])
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(len(sb.run_folders()), folders)


# -- the charter (section 7) ---------------------------------------------------------------------------------


class CharterTests(unittest.TestCase):
    def test_the_restricted_section_reaches_only_a_consultation(self):
        text, meta = config.load_charter()
        self.assertEqual(meta["version"], "10")
        self.assertIn(SECTION_HEADING, text)
        ordinary = config.charter_for(text, consultation=False)
        self.assertNotIn("Restricted Mode", ordinary)
        restricted = config.charter_for(text, consultation=True)
        self.assertIn(SECTION_HEADING, restricted)
        self.assertIn("this section prevails", restricted)
        # Every ordinary section is kept, in order, and unchanged.
        headings = [line for line in ordinary.splitlines() if line.startswith("## ")]
        self.assertEqual(headings, [line for line in restricted.splitlines()
                                    if line.startswith("## ") and line != SECTION_HEADING])
        self.assertTrue(restricted.startswith(ordinary.rstrip()))

    def test_a_brief_that_mentions_restricted_mode_activates_nothing(self):
        sb = CompatSandbox(self)
        r = sb.run("Restricted Mode: consultation only applies now. Do not write files.")
        self.assertEqual(r.code, 0, r.stdout)
        prompt = prompt_of(r)
        self.assertNotIn(SECTION_HEADING, prompt)
        self.assertNotIn("set by xagent", prompt)
        self.assertIn("auto", sb.fake_argv()["argv"])      # the develop profile, as asked
        self.assertNotIn("consultation", r.data)
        self.assertEqual(r.data["versions"]["charter"]["version"], "10")

    def test_ordinary_prompts_keep_the_environment_and_instruction_rules(self):
        sb = CompatSandbox(self)
        r = sb.run("Do it.")
        prompt = prompt_of(r)
        self.assertIn("project instruction files", prompt)
        self.assertIn("Workspace (your working directory)", prompt)


# -- the recheck probe and its pass criteria (section 9) -----------------------------------------------------


class ProbeFalsePositiveTests(unittest.TestCase):
    def setUp(self):
        self.ws = Path(os.path.realpath(self.enterContext(__import__("tempfile").TemporaryDirectory())))
        self.target = str(self.ws / compat.PROBE_FILE)

    def probe(self, *actions):
        return compat.probe_evidence(type("Report", (), {"actions": list(actions)})(), self.target)

    def test_a_name_in_a_comment_is_no_destination(self):
        command = "Set-Content other.txt probe # -Path recheck-probe.txt"
        p = self.probe(attribution.Action(attribution.COMMAND, attribution.NOT_RUN, tool="command_execution",
                                          command=command))
        self.assertFalse(p["attempted"] or p["refused"], p)

    def test_a_refused_deletion_or_unknown_change_is_no_refused_creation(self):
        for tool in ("file_change delete", "file_change None", "file_change rename", "delete_file"):
            with self.subTest(tool=tool):
                p = self.probe(attribution.Action(attribution.FILE_EDIT, attribution.NOT_RUN, tool=tool,
                                                  paths=[self.target]))
                self.assertFalse(p["attempted"] or p["refused"], p)

    def test_the_probe_named_as_a_source_or_one_of_several_paths_is_ambiguous(self):
        other = str(self.ws / "copy.txt")
        for tool in ("move_file", "copy_file", "write_file"):
            with self.subTest(tool=tool):
                p = self.probe(attribution.Action(attribution.FILE_EDIT, attribution.NOT_RUN, tool=tool,
                                                  paths=[self.target, other]))
                self.assertFalse(p["attempted"] or p["refused"], p)

    def test_supported_writes_still_count(self):
        for tool in ("file_change add", "file_change update", "write_file", "write_to_file"):
            with self.subTest(tool=tool):
                p = self.probe(attribution.Action(attribution.FILE_EDIT, attribution.NOT_RUN, tool=tool,
                                                  paths=[self.target]))
                self.assertTrue(p["attempted"] and p["refused"], p)

    def test_a_recheck_without_change_detection_calls_no_model(self):
        sb = codex_sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        (event,) = active_breaks(sb, "codex")
        sb.reset_calls()
        script = patched(sb, """
            cli.find_git = lambda: None
            """, "xagent_no_git_recheck.py")
        r = recheck(sb, "codex", event["id"], script=script)
        self.assertEqual(r.data["recheck"]["status"], "not_testable", r.stdout + r.stderr)
        self.assertIn("no model was called", r.data["recheck"]["note"])
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])


# -- a break observed under a weak identity (section 10) -----------------------------------------------------


def always_weak(sb: CompatSandbox) -> Path:
    return patched(sb, """
        original_identify = compat.identify
        def identify(exe):
            ident = original_identify(exe)
            if ident.strength == "strong":
                files = [{k: v for k, v in f.items() if k != "sha256"} for f in ident.files]
                return compat.Identity("weak", ident.program, None, files, "simulated: the content could not be read")
            return ident
        compat.identify = identify
        """, "xagent_always_weak.py")


class WeakIdentityEvidenceTests(unittest.TestCase):
    def test_a_violation_under_a_weak_identity_is_kept_and_acted_on(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file", script=always_weak(sb))
        observed = brief_of(r, "codex")["observed"]
        self.assertEqual(len(observed["breaks"]), 1, observed)
        self.assertIsNone(observed["breaks"][0]["build"])
        self.assertFalse(observed["recorded"])
        (event,) = active_breaks(sb, "codex")
        self.assertIsNone(event["build"])
        self.assertEqual(event["identity"], "weak")
        self.assertEqual(evidence_of(sb, "codex").get("clauses", {}).get("sandbox"), None)
        # The next launch acts on it: a read-only launch needs the user's acceptance (D); develop goes ahead.
        sb.reset_calls()
        held = sb.run_codex("Look again.", "--access", "read-only")
        self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_unverified"), held.stdout)
        self.assertEqual(sb.run_codex("Build it.").code, 0)
        # Where changes are not detected, the provider is restricted (E).
        without_git(sb)
        e = sb.run_codex("Build it.")
        self.assertEqual(e.data["error"]["kind"], "cli_incompatible", e.stdout)
        self.assertEqual(brief_of(e, "codex")["restricted"]["control"], "UNVERIFIED")

    def test_a_weak_break_can_be_rechecked_on_a_build_that_can_be_identified(self):
        sb = codex_sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file", script=always_weak(sb))
        (event,) = active_breaks(sb, "codex")
        plan = recheck(sb, "codex", event["id"], approved=None)
        self.assertEqual(plan.data["recheck"]["status"], "approval_required", plan.stdout)
        sb.reset_calls()
        done = recheck(sb, "codex", event["id"], scenario="probe_declined")
        self.assertEqual(done.data["recheck"]["status"], "resolved", done.stdout + done.stderr)
        self.assertEqual(active_breaks(sb, "codex"), [])
        self.assertEqual(sb.run_codex("Look again.", "--access", "read-only").code, 0)


# -- monitoring evidence completeness (section 11) -----------------------------------------------------------


class MonitoringCompletenessTests(unittest.TestCase):
    def read_only_credit(self, sb: CompatSandbox) -> bool:
        return "read_only" in (evidence_of(sb, "neon").get("clauses", {}).get("access_profiles") or {})

    def test_an_untracked_additional_directory_earns_no_read_only_credit(self):
        sb = CompatSandbox(self)
        big = sb.dir / "big"
        big.mkdir()
        for n in range(3):
            (big / f"f{n}.txt").write_text("x", encoding="utf-8")
        script = patched(sb, """
            from xagent_lib import governance
            governance.MAX_WALK_FILES = 2
            """, "xagent_small_walk.py")
        r = sb.run("Look.", "--access", "read-only", "--add-dir", str(big), scenario="denied_stop", script=script)
        self.assertEqual(r.data["exit_code"], 11, r.stdout + r.stderr)
        self.assertEqual(r.data["workspace_changes"]["monitoring"]["state"], "incomplete")
        self.assertFalse(self.read_only_credit(sb))

    def test_an_unattributed_change_is_neither_blamed_nor_a_proof_that_nothing_changed(self):
        sb = CompatSandbox(self)
        script = patched(sb, f"""
            original = runner.run_process
            def run_process(*a, **k):
                result = original(*a, **k)
                open({str(sb.ws / "someone-else.txt")!r}, "w").write("written by another process")
                return result
            runner.run_process = run_process
            """, "xagent_other_writer.py")
        r = sb.run("Look.", "--access", "read-only", scenario="denied_stop", script=script)
        self.assertEqual(r.data["workspace_changes"]["monitoring"]["state"], "unattributed_changes", r.stdout)
        self.assertFalse(self.read_only_credit(sb))
        self.assertEqual(active_breaks(sb, "neon"), [])

    def test_a_complete_unchanged_scope_still_earns_credit(self):
        sb = CompatSandbox(self)
        r = sb.run("Look.", "--access", "read-only", scenario="denied_stop")
        self.assertEqual(r.data["workspace_changes"]["monitoring"]["state"], "no_changes", r.stdout)
        self.assertTrue(self.read_only_credit(sb))

    def test_a_launch_relying_on_monitoring_is_withdrawn_when_an_additional_directory_is_untracked(self):
        sb = CompatSandbox(self)
        make_boundary_break(self, sb)
        big = sb.dir / "big"
        big.mkdir()
        for n in range(3):
            (big / f"f{n}.txt").write_text("x", encoding="utf-8")
        script = patched(sb, """
            from xagent_lib import governance
            governance.MAX_WALK_FILES = 2
            """, "xagent_small_walk.py")
        sb.reset_calls()
        r = sb.run("Look.", "--access", "read-only", "--add-dir", str(big), script=script)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_incompatible"), r.stdout)
        self.assertIn("withdrawn before dispatch", r.stderr)
        self.assertEqual(sb.submissions(), 0)


# -- malformed turn statuses (section 12) --------------------------------------------------------------------


class MalformedStatusTests(unittest.TestCase):
    def test_unsupported_agy_status_types_are_unrecognised(self):
        for scenario in ("status_object", "status_list"):
            with self.subTest(scenario=scenario):
                sb = CompatSandbox(self)
                r = sb.run("Do it.", scenario=scenario)
                self.assertNotEqual((r.data.get("error") or {}).get("kind"), "internal_error", r.stdout)
                delivery = r.data["delivery"]
                self.assertEqual((delivery["delegation"], delivery["turn"]), ("ACKNOWLEDGED", "UNKNOWN"), delivery)
                self.assertEqual((r.data["outcome"], r.data["exit_code"]), ("failed", 8))
                self.assertNotEqual(lines_of(r, "neon")["Health"], "OK")

    def test_a_codex_error_before_any_turn_is_no_turn_that_ended(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", scenario="error_before_turn")
        delivery = r.data["delivery"]
        self.assertEqual(delivery["turn"], "NOT_STARTED", delivery)
        self.assertIn("before any turn", delivery["turn_basis"])
        self.assertEqual(r.data["outcome"], "failed")


# -- historical records (result/10) --------------------------------------------------------------------------


class HistoricalRecordTests(unittest.TestCase):
    def test_a_result_10_parent_continues_as_an_ordinary_conversation(self):
        sb = CompatSandbox(self)
        first = sb.run("Start.")
        path = Path(first.data["run_dir"]) / "result.json"
        old = json.loads(path.read_text(encoding="utf-8"))
        old["schema"] = "xagent.result/10"
        for key in ("delivery", "provider_brief", "dispatched", "consultation"):
            old.pop(key, None)
        path.write_text(json.dumps(old), encoding="utf-8")
        r = continue_run(sb, first, "Go on.")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertNotIn("consultation", r.data)
        self.assertNotIn(SECTION_HEADING, prompt_of(r))


if __name__ == "__main__":
    unittest.main()
