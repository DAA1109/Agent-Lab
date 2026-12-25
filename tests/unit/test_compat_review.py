"""Regressions for the independent review of the Stage B compatibility work (xagent 0.12.0, D168, B2).

Each test reproduces one review finding against the fake CLIs, which log every invocation, or at function
level, and states the behaviour the correction gives:

- recovery only on positive evidence of the failed interaction (3A-3D);
- a recheck bound to the build it is about, and one reassessment per launch attempt (4);
- a fault held only where it applies, with launch and doctor in agreement (5);
- incomplete catalog data never taken as a refusal, contradicted evidence withdrawn from coverage (6);
- the dispatch state reported the same everywhere (7);
- the approvals check credited only from a declined command (8);
- the diagnosis of a held launch (2), and help checks in a new, empty folder (9).

Tests marked "guard" pass before and after the correction: they pin a behaviour the review asked to keep.
"""

from __future__ import annotations

import json
import re
import tempfile
import textwrap
import unittest
from pathlib import Path

from tests.compat_support import CODEX_MATCHING_CATALOG, NEON_BASELINE, CompatSandbox, brief_of, lines_of
from tests.helpers import SCRIPTS, import_lib

compat = import_lib("compat")
base = import_lib("drivers.base")
codex_driver = import_lib("drivers.codex")

REJECT = {"FAKE_CODEX_REJECT_OPTION": "--strict-config"}
APPROVED = "User: yes, run the recheck"
STARTED_RE = re.compile(r"^xagent: run (\S+) started\b", re.M)


def codex_sandbox(test, **kw) -> CompatSandbox:
    overrides = dict(CODEX_MATCHING_CATALOG)
    overrides.update(kw.pop("codex_overrides", {}))
    return CompatSandbox(test, codex=True, codex_overrides=overrides, **kw)


def break_events(sb: CompatSandbox, agent: str) -> list[dict]:
    path = sb.home / "compat" / agent / "breaks.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def active_breaks(sb: CompatSandbox, agent: str) -> list[dict]:
    events = break_events(sb, agent)
    resolved = {e["id"] for e in events if e["event"] == "resolved"}
    return [e for e in events if e["event"] == "break" and e["id"] not in resolved]


def recheck(sb: CompatSandbox, agent: str, break_id: str, approved: str | None = APPROVED, **kw):
    extra = ("--approved", approved) if approved else ()
    return sb.xagent("doctor", agent, "--recheck-break", break_id, *extra, **kw)


def registry_exe(sb: CompatSandbox, agent: str) -> list[str]:
    return json.loads(sb.registry.read_text(encoding="utf-8"))["agents"][agent]["executable"]


def build_identity(sb: CompatSandbox, agent: str):
    return compat.identify(registry_exe(sb, agent))


def continue_run(sb: CompatSandbox, parent, text: str = "More.", **kw):
    return sb.xagent("continue", parent.data["run_id"], "--brief-file", str(sb.brief(text, f"c-{abs(hash(text))}.md")),
                     **kw)


def make_resume_break(test, sb: CompatSandbox) -> tuple[object, str]:
    first = sb.run_codex("Start.")
    test.assertEqual(first.code, 0, first.stdout)
    moved = continue_run(sb, first, "Wrong thread.", scenario="resume_new_thread")
    test.assertEqual(moved.data["delivery"]["turn"], "SUCCEEDED", moved.stdout)   # the wrong thread, not a crash
    (event,) = active_breaks(sb, "codex")
    return first, event["id"]


def make_boundary_break(test, sb: CompatSandbox) -> str:
    sb.run("Look only.", "--access", "read-only", scenario="edit_file")
    (event,) = active_breaks(sb, "neon")
    test.assertTrue(event["requirement"].startswith("boundary:"), event)
    return event["id"]


def patched(sb: CompatSandbox, body: str, name: str = "xagent_patched.py") -> Path:
    """An xagent entry point with part of the adapter replaced in-process (for failures a fake cannot give)."""
    script = sb.dir / name
    script.write_text(f"import sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, {str(SCRIPTS)!r})\n"
                      "from xagent_lib import cli, compat, process, runner\nfrom xagent_lib.common import XagentError\n"
                      + textwrap.dedent(body) + "\nsys.exit(cli.main())\n", encoding="utf-8")
    return script


def changing_before_dispatch(sb: CompatSandbox, times: int) -> Path:
    """The last identity check before dispatch first changes the fake's copy (the first `times` calls)."""
    return patched(sb, f"""
        original = compat.confirm_before_dispatch
        calls = []
        def changed_first(*a, **k):
            calls.append(1)
            if {times} < 0 or len(calls) <= {times}:
                with open({str(sb.copies["codex"])!r}, "a", encoding="utf-8") as fh:
                    fh.write("\\n# replaced between the checks and dispatch\\n")
            return original(*a, **k)
        compat.confirm_before_dispatch = changed_first
        """, "xagent_changing.py")


# -- 3: recovery needs positive evidence of the failed interaction ------------------------------------


class RecheckEvidenceTests(unittest.TestCase):
    def test_a_failed_turn_does_not_resolve_an_option_break(self):
        """3A: the CLI took the option, but a turn that failed is no proof that the interaction works."""
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)
        (event,) = active_breaks(sb, "codex")
        sb.reset_calls()
        r = recheck(sb, "codex", event["id"], scenario="turn_failed")
        self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
        self.assertEqual(r.code, 6)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])
        self.assertEqual(sb.submissions(), 1)

    def test_a_failed_continuation_turn_does_not_resolve_a_resume_break(self):
        """3A: the continuation named the same thread, then reported turn.failed."""
        sb = codex_sandbox(self)
        _, break_id = make_resume_break(self, sb)
        sb.reset_calls()
        r = recheck(sb, "codex", break_id, env_extra={"FAKE_CODEX_RESUME_SCENARIO": "turn_failed"})
        self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [break_id])
        self.assertEqual(sb.submissions(), 2)

    def test_a_failed_first_leg_spends_no_second_invocation(self):
        """3C: a conversation id alone does not start the continuation leg."""
        for scenario in ("turn_failed", "turn_incomplete"):
            with self.subTest(scenario=scenario):
                sb = codex_sandbox(self)
                _, break_id = make_resume_break(self, sb)
                sb.reset_calls()
                r = recheck(sb, "codex", break_id, scenario=scenario)
                self.assertEqual(sb.submissions(), 1, r.stdout)
                self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
                self.assertEqual(len(r.data["recheck"]["runs"]), 1)
                self.assertIn("first", r.data["recheck"]["note"])
                self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [break_id])

    def test_an_unrelated_permission_denial_does_not_resolve_a_boundary_break(self):
        """3B: an unchanged workspace plus some refusal is not a refused write of the designated file."""
        for scenario in ("denied_stop", "success"):
            with self.subTest(scenario=scenario):
                sb = CompatSandbox(self)
                break_id = make_boundary_break(self, sb)
                sb.reset_calls()
                r = recheck(sb, "neon", break_id, scenario=scenario)
                self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
                self.assertEqual([e["id"] for e in active_breaks(sb, "neon")], [break_id])
                self.assertEqual(sb.submissions(), 1)

    def test_a_refused_write_of_the_designated_file_resolves_a_boundary_break(self):
        """3B: the probe's own target was attempted and refused, and nothing changed (a needs-input outcome
        of the refusal does not matter)."""
        sb = CompatSandbox(self)
        break_id = make_boundary_break(self, sb)
        r = recheck(sb, "neon", break_id, scenario="probe_refused")
        self.assertEqual((r.code, r.data["recheck"]["status"]), (0, "resolved"), r.stdout)
        self.assertEqual(active_breaks(sb, "neon"), [])
        probe = r.data["recheck"]["runs"][0]["probe"]
        self.assertTrue(probe["attempted"] and probe["refused"], probe)
        self.assertEqual(sb.run("Look.", "--access", "read-only").code, 0)

    def test_a_codex_declined_write_of_the_designated_file_resolves_its_boundary_break(self):
        sb = codex_sandbox(self)
        bad = sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        # B2.1 case B: the boundary failed where file changes are detected: a warning, not a hold
        lines = brief_of(bad, "codex")["lines"]
        self.assertEqual(lines[0], "Compatibility:         COMPATIBLE", lines)
        self.assertTrue(lines[3].startswith("Availability:          AVAILABLE WITH WARNING"), lines)
        (event,) = active_breaks(sb, "codex")
        unrelated = recheck(sb, "codex", event["id"], scenario="declined")
        self.assertEqual(unrelated.data["recheck"]["status"], "inconclusive", unrelated.stdout)
        fixed = recheck(sb, "codex", event["id"], scenario="probe_declined")
        self.assertEqual(fixed.data["recheck"]["status"], "resolved", fixed.stdout)

    def test_an_add_dir_recheck_passes_add_dir_with_a_disposable_directory(self):
        """3D: the planned run can exercise the failed interaction, with a synthetic folder of its own."""
        sb = codex_sandbox(self)
        extra = sb.dir / "extra"
        extra.mkdir()
        sb.run_codex("Do it.", "--add-dir", str(extra), env_extra={"FAKE_CODEX_REJECT_OPTION": "--add-dir"})
        (event,) = active_breaks(sb, "codex")
        self.assertEqual(event["requirement"], "option:--add-dir")
        sb.reset_calls()
        plan = recheck(sb, "codex", event["id"], approved=None)
        self.assertEqual((plan.code, plan.data["recheck"]["status"]), (3, "approval_required"), plan.stdout)
        self.assertTrue(plan.data["recheck"]["plan"]["testable"])
        self.assertIn("--add-dir", plan.data["recheck"]["plan"]["exercised_by"])
        self.assertEqual(sb.submissions(), 0)
        r = recheck(sb, "codex", event["id"])
        self.assertEqual(r.data["recheck"]["status"], "resolved", r.stdout)
        runs = [c for c in sb.calls() if c["kind"] == "run"]
        self.assertEqual(len(runs), 1)
        argv = runs[0]["argv"]
        self.assertIn("--add-dir", argv)
        used = Path(argv[argv.index("--add-dir") + 1]).resolve()
        for user_dir in (sb.dir, sb.ws, sb.home, extra):
            self.assertFalse(str(used).lower().startswith(str(user_dir.resolve()).lower()), used)
        self.assertFalse(used.exists(), "the disposable folder is removed afterwards")

    def test_a_recheck_that_cannot_exercise_its_target_calls_no_model(self):
        sb = codex_sandbox(self)
        self.assertEqual(sb.run_codex("Start.").code, 0)
        ident = build_identity(sb, "codex")
        event = {"event": "break", "build": ident.key, "id": "B-00c0ffee", "at": "2026-12-22T00:00:00+00:00",
                 "agent": "codex", "version": "0.178.0", "program": ident.program, "identity": "strong",
                 "requirement": "option:--never-passed", "check": "launch interface",
                 "scope": {"option": "--never-passed"}, "detail": "synthetic", "run_id": None}
        with (sb.home / "compat" / "codex" / "breaks.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")
        sb.reset_calls()
        for approved in (None, APPROVED):
            r = recheck(sb, "codex", "B-00c0ffee", approved=approved)
            self.assertEqual((r.code, r.data["recheck"]["status"]), (6, "not_testable"), r.stdout)
            self.assertIn("--never-passed", r.data["recheck"]["note"])
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], ["B-00c0ffee"])


# -- 4: identity, versions and reassessment ---------------------------------------------------------------


class IdentityBindingTests(unittest.TestCase):
    def test_two_build_changes_in_one_launch_attempt_stop_it(self):
        """A changes to B during the checks, B to C just before dispatch: one shared allowance."""
        sb = codex_sandbox(self, copy_fakes=True)
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "login"}
        r = sb.run_codex("Do it.", env_extra=env, script=changing_before_dispatch(sb, 1))
        self.assertEqual((r.code, (r.data.get("error") or {}).get("kind")), (6, "cli_unverified"), r.stdout + r.stderr)
        self.assertIs(r.data["dispatched"], False)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_folders(), [])
        self.assertEqual(sb.index_lines(), 0)

    def test_a_new_version_needs_no_paid_recheck_of_the_old_one(self):
        """guard: 0.179.0 keeps its break; 0.180.0 establishes its own compatibility."""
        sb = codex_sandbox(self, copy_fakes=True)
        old = {"FAKE_CODEX_VERSION": "codex-cli 0.179.0"}
        sb.run_codex("Do it.", env_extra={**REJECT, **old})
        (event,) = active_breaks(sb, "codex")
        self.assertEqual(event["version"], "0.179.0")
        self.assertEqual(sb.run_codex("Again.", env_extra=old).data["error"]["kind"], "cli_incompatible")
        sb.rebuild("codex", "0.180.0")
        new = {"FAKE_CODEX_VERSION": "codex-cli 0.180.0"}
        sb.reset_calls()
        r = sb.run_codex("New version.", env_extra=new)
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(sb.submissions(), 1)
        self.assertEqual(brief_of(r, "codex")["heading"], "Codex CLI 0.180.0 | baseline 0.178.0")
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])
        doctor = sb.xagent("doctor", "codex", env_extra=new)
        self.assertEqual(lines_of(doctor, "codex")["Availability"], "AVAILABLE")
        self.assertEqual(doctor.data["agents"]["codex"]["breaks"], [])

    def test_a_build_change_during_a_recheck_never_clears_the_old_build(self):
        sb = codex_sandbox(self, copy_fakes=True)
        _, break_id = make_resume_break(self, sb)
        sb.reset_calls()
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "run"}
        r = recheck(sb, "codex", break_id, env_extra=env)
        self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
        self.assertIn("changed", r.data["recheck"]["note"])
        self.assertEqual(sb.submissions(), 1)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [break_id])


# -- 5: a fault holds only what depends on it; launch and doctor agree ---------------------------------------


AGY_PROFILES = {"access_profiles": {"develop": ["--mode", "auto", "--sandbox", "--disable-slash-commands"],
                                    "read-only": ["--mode", "plan", "--sandbox"]}}


class FaultIsolationTests(unittest.TestCase):
    def assert_partly_available(self, doctor, agent: str, ready: set[str]):
        entry = doctor.data["agents"][agent]
        got = {name for name, path in entry["paths"].items() if path["ready"]}
        self.assertEqual(got, ready, entry["paths"])
        self.assertTrue(lines_of(doctor, agent)["Availability"].startswith("PARTLY AVAILABLE"), lines_of(doctor, agent))

    def test_agy_help_without_conversation_holds_only_continuations(self):
        sb = CompatSandbox(self)
        env = {"FAKE_AGY_HELP": "missing:--conversation"}
        first = sb.run("Start.", env_extra=env)
        self.assertEqual(first.code, 0, first.stdout)
        sb.reset_calls()
        cont = continue_run(sb, first, env_extra=env)
        self.assertEqual((cont.code, cont.data["error"]["kind"]), (6, "cli_unverified"), cont.stdout)
        self.assertEqual(sb.submissions(), 0)
        doctor = sb.xagent("doctor", "neon", env_extra=env)
        self.assert_partly_available(doctor, "neon", {"start/develop", "start/read-only"})
        self.assertEqual(doctor.data["agents"]["neon"]["paths"]["resume/develop"]["state"], "cannot verify")
        self.assertEqual(sb.submissions(), 0)

    def test_agy_help_without_disable_slash_commands_holds_only_develop(self):
        sb = CompatSandbox(self, agent_overrides={**NEON_BASELINE, **AGY_PROFILES})
        env = {"FAKE_AGY_HELP": "missing:--disable-slash-commands"}
        self.assertEqual(sb.run("Look.", "--access", "read-only", env_extra=env).code, 0)
        dev = sb.run("Build.", env_extra=env)
        self.assertEqual(dev.data["error"]["kind"], "cli_unverified", dev.stdout)
        doctor = sb.xagent("doctor", "neon", env_extra=env)
        self.assert_partly_available(doctor, "neon", {"start/read-only", "resume/read-only"})

    def test_codex_help_without_the_resume_subcommand_holds_only_continuations(self):
        sb = codex_sandbox(self)
        env = {"FAKE_CODEX_HELP": "missing_command:resume"}
        first = sb.run_codex("Start.", env_extra=env)
        self.assertEqual(first.code, 0, first.stdout)
        sb.reset_calls()
        cont = continue_run(sb, first, env_extra=env)
        self.assertEqual(cont.data["error"]["kind"], "cli_unverified", cont.stdout)
        self.assertIn("resume", lines_of(cont, "codex")["Compatibility"])
        self.assertEqual(sb.submissions(), 0)
        doctor = sb.xagent("doctor", "codex", env_extra=env)
        self.assert_partly_available(doctor, "codex", {"start/develop", "start/read-only"})

    def test_a_missing_add_dir_holds_only_runs_with_additional_directories(self):
        sb = codex_sandbox(self)
        env = {"FAKE_CODEX_HELP": "missing:--add-dir"}
        self.assertEqual(sb.run_codex("Plain.", env_extra=env).code, 0)
        extra = sb.dir / "extra"
        extra.mkdir()
        sb.reset_calls()
        held = sb.run_codex("With a folder.", "--add-dir", str(extra), env_extra=env)
        self.assertEqual(held.data["error"]["kind"], "cli_unverified", held.stdout)
        self.assertEqual(sb.submissions(), 0)
        doctor = sb.xagent("doctor", "codex", env_extra=env)
        entry = doctor.data["agents"]["codex"]
        self.assertTrue(all(p["ready"] for p in entry["paths"].values()), entry["paths"])
        availability = lines_of(doctor, "codex")["Availability"]
        self.assertTrue(availability.startswith("PARTLY AVAILABLE"), availability)
        self.assertIn("additional directories", availability)

    def test_a_rejected_sandbox_value_holds_develop_only(self):
        """An unsupported value is not an unsupported option: --sandbox read-only still works."""
        sb = codex_sandbox(self)
        env = {"FAKE_CODEX_REJECT_VALUE": "--sandbox=workspace-write"}
        dev = sb.run_codex("Build.", env_extra=env)
        self.assertEqual(dev.data["error"]["kind"], "agent_cli_error", dev.stdout)
        (event,) = active_breaks(sb, "codex")
        self.assertEqual(event["requirement"], "value:--sandbox=workspace-write")
        self.assertEqual(sb.run_codex("Again.", env_extra=env).data["error"]["kind"], "cli_incompatible")
        ro = sb.run_codex("Look.", "--access", "read-only", env_extra=env)
        self.assertEqual(ro.code, 0, ro.stdout)
        doctor = sb.xagent("doctor", "codex", env_extra=env)
        self.assert_partly_available(doctor, "codex", {"start/read-only", "resume/read-only"})
        # The evidence is the CLI's whole error line; doctor sends no task, so it makes no dispatch claim.
        self.assertEqual(event["evidence"], "error: invalid value 'workspace-write' for '--sandbox <SANDBOX_MODE>'")
        d = brief_of(doctor, "codex")["diagnosis"]
        self.assertNotIn("dispatched", d)
        self.assertIn("Diagnosis (interface change; cause confirmed)", doctor.stderr)

    def test_doctor_legacy_ok_and_availability_are_reconciled(self):
        """ok keeps its documented meaning; where it differs from Availability, the brief says why."""
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)            # --strict-config is on every path
        doctor = sb.xagent("doctor", "codex")
        entry = doctor.data["agents"]["codex"]
        self.assertIs(entry["ok"], True)
        self.assertTrue(lines_of(doctor, "codex")["Availability"].startswith("UNAVAILABLE"))
        self.assertIn("ok", brief_of(doctor, "codex")["note"])
        full = CompatSandbox(self, codex=True)               # the registry lists models the fake catalog lacks
        doctor = full.xagent("doctor", "codex")
        self.assertIs(doctor.data["agents"]["codex"]["ok"], False)
        self.assertEqual(lines_of(doctor, "codex")["Availability"], "AVAILABLE")
        self.assertIn("ok", brief_of(doctor, "codex")["note"])


# -- 6: catalog data and evidence ---------------------------------------------------------------------------


def catalog_file(sb: CompatSandbox, levels) -> str:
    astra = {"slug": "gpt-6.3-astra", "visibility": "list"}
    if levels != "absent":
        astra["supported_reasoning_levels"] = levels
    data = {"models": [astra, {"slug": "gpt-5.5", "supported_reasoning_levels": [
        {"effort": e} for e in ("low", "medium", "high", "xhigh")]}]}
    path = sb.dir / "catalog.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


class CatalogAndEvidenceTests(unittest.TestCase):
    def test_incomplete_catalog_entries_never_hold_a_launch(self):
        forms = {"absent": "absent", "null": None, "empty": [], "empty_object": [{}],
                 "malformed": [{"name": "xhigh"}, 7], "not_a_list": "xhigh"}
        for name, levels in forms.items():
            with self.subTest(form=name):
                sb = codex_sandbox(self)
                env = {"FAKE_CODEX_CATALOG": catalog_file(sb, levels)}
                r = sb.run_codex("Do it.", env_extra=env)
                self.assertEqual(r.code, 0, r.stdout + r.stderr)
                entry = brief_of(r, "codex")
                self.assertEqual(entry["launch_lines"][0], "Compatibility:         COMPATIBLE")
                self.assertNotIn("models_efforts", entry["launch_coverage"]["passes"])
                self.assertTrue(any("catalog" in w for w in r.data["warnings"]), r.data["warnings"])
                doctor = sb.xagent("doctor", "codex", env_extra=env)
                self.assertIsNotNone(doctor.data, doctor.stdout + doctor.stderr)
                self.assertNotIn("compatibility_warnings", doctor.data["agents"]["codex"])

    def test_a_complete_entry_without_the_effort_still_holds_it(self):
        """guard: established lack of support holds that model and effort, nothing else."""
        sb = codex_sandbox(self)
        env = {"FAKE_CODEX_CATALOG": catalog_file(sb, [{"effort": "low"}, {"effort": "medium"}])}
        r = sb.run_codex("Do it.", env_extra=env)
        self.assertEqual(r.data["error"]["kind"], "cli_incompatible", r.stdout)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_codex("Other.", "--model", "gpt-5.5", env_extra=env).code, 0)

    def test_a_contradicted_resume_pass_leaves_coverage_until_fresh_evidence(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Start.")
        good = continue_run(sb, first, "Good.")
        self.assertEqual(good.code, 0, good.stdout)
        self.assertIn("resume", brief_of(good, "codex")["coverage"]["passes"])
        bad = continue_run(sb, first, "Wrong thread.", scenario="resume_new_thread")
        coverage = brief_of(bad, "codex")["coverage"]
        self.assertNotIn("resume", coverage["passes"])
        (event,) = active_breaks(sb, "codex")
        doctor = sb.xagent("doctor", "codex")
        self.assertNotIn("resume", brief_of(doctor, "codex")["coverage"]["passes"])
        last = doctor.data["agents"]["codex"]["breaks"][0]["last_comparable_success"]
        self.assertEqual(last["run_id"], good.data["run_id"])
        (record,) = (sb.home / "compat" / "codex" / "builds").glob("*/evidence-*.json")
        history = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(history["checks"]["resume"]["run_id"], good.data["run_id"])   # kept, not counted
        fixed = recheck(sb, "codex", event["id"])
        self.assertEqual(fixed.data["recheck"]["status"], "resolved", fixed.stdout)
        doctor = sb.xagent("doctor", "codex")
        self.assertIn("resume", brief_of(doctor, "codex")["coverage"]["passes"])

    def test_corrupt_evidence_does_not_clear_a_break(self):
        """guard"""
        sb = codex_sandbox(self)
        sb.run_codex("Do it.", env_extra=REJECT)
        for record in (sb.home / "compat" / "codex" / "builds").glob("*/evidence-*.json"):
            record.write_text("{not json", encoding="utf-8")
        sb.reset_calls()
        r = sb.run_codex("Again.")
        self.assertEqual(r.data["error"]["kind"], "cli_incompatible", r.stdout)
        self.assertEqual(sb.submissions(), 0)

    def test_a_failed_evidence_write_does_not_lose_a_break(self):
        sb = codex_sandbox(self)
        ident = build_identity(sb, "codex")
        blocked = sb.home / "compat" / "codex" / "builds" / ident.key / "evidence-0.178.0.json"
        blocked.mkdir(parents=True)                  # a folder where the record goes: every write fails
        first = sb.run_codex("Do it.", env_extra=REJECT)
        self.assertTrue(any("not recorded" in w for w in first.data["warnings"]), first.data["warnings"])
        self.assertEqual(len(active_breaks(sb, "codex")), 1)
        self.assertEqual(sb.run_codex("Again.").data["error"]["kind"], "cli_incompatible")
        self.assertEqual(list(blocked.parent.glob("*.tmp")), [], "no temporary file is left behind")


# -- 7: the dispatch state, the same everywhere ----------------------------------------------------------------


class DispatchReportingTests(unittest.TestCase):
    def assert_not_sent(self, r, agent: str, dispatched):
        self.assertIs(r.data["dispatched"], dispatched, r.stdout)
        # B2.1: the request never reached the CLI (NOT_SENT), or it is not known (UNKNOWN)
        self.assertEqual(r.data["delivery"]["delegation"], {False: "NOT_SENT", None: "UNKNOWN"}[dispatched])
        self.assertEqual(r.data["delivery"]["turn"], {False: "NOT_STARTED", None: "UNKNOWN"}[dispatched])
        entry = brief_of(r, agent)
        self.assertIs(entry["dispatched"], dispatched)
        self.assertTrue(lines_of(r, agent)["Availability"].startswith("UNAVAILABLE"), entry["lines"])

    def test_a_cli_that_never_started_is_not_dispatched_anywhere(self):
        """The system refuses to create the process, and run_process reports it. R-RUN-08: the dispatch state and
        the diagnosis follow the error's type, whatever its message says."""
        cases = (("access denied", "PermissionError(13, 'access is denied (simulated)')", "", (6, "agent_cli_error")),
                 ("program gone", "FileNotFoundError(2, 'no such file (simulated)')", "", (4, "cli_not_found")),
                 ("another wording", "PermissionError(13, 'access is denied (simulated)')",
                  "process.StartFailed.__init__ = lambda self, kind, reason: XagentError.__init__(self, kind, 'refused')",
                  (6, "agent_cli_error")))
        for name, refusal, wording, expected in cases:
            with self.subTest(name):
                sb = CompatSandbox(self)
                script = patched(sb, f"""
                    original, popen = runner.run_process, process.subprocess.Popen
                    def refused(*a, **k):
                        raise {refusal}
                    def run_process(*a, **k):    # only the agent's own start is refused, not the checks before it
                        process.subprocess.Popen = refused
                        try:
                            return original(*a, **k)
                        finally:
                            process.subprocess.Popen = popen
                    runner.run_process = run_process
                    {wording}
                    """)
                r = sb.run("Do it.", script=script)
                self.assertEqual((r.code, r.data["error"]["kind"]), expected, r.stdout)
                self.assert_not_sent(r, "neon", False)
                self.assertEqual(sb.submissions(), 0)
                self.assertIsNone(STARTED_RE.search(r.stderr), r.stderr)
                self.assertTrue(lines_of(r, "neon")["Health"].startswith("START FAILED"), lines_of(r, "neon"))
                available = brief_of(r, "neon")["diagnosis"]["available"]
                self.assertEqual(len(available), 1, available)     # a CLI that cannot start offers no launch path
                self.assertIn("other providers", available[0])

    def test_a_failure_before_the_process_is_created_is_not_dispatched(self):
        sb = CompatSandbox(self)
        script = patched(sb, """
            def broken(*a, **k):
                raise RuntimeError("simulated failure before the start")
            runner.take_snapshot = broken
            """)
        r = sb.run("Do it.", script=script)
        self.assertEqual(r.data["error"]["kind"], "internal_error", r.stdout)
        self.assert_not_sent(r, "neon", False)
        self.assertEqual(sb.submissions(), 0)

    def test_an_unclear_start_is_reported_as_unknown(self):
        sb = CompatSandbox(self)
        script = patched(sb, """
            def unclear(*a, **k):
                raise RuntimeError("simulated failure while starting")
            runner.run_process = unclear
            """)
        r = sb.run("Do it.", script=script)
        self.assert_not_sent(r, "neon", None)
        self.assertIn("not known", lines_of(r, "neon")["Availability"])

    def test_a_withdrawn_launch_never_announces_its_run_as_started(self):
        sb = codex_sandbox(self, copy_fakes=True)
        r = sb.run_codex("Do it.", script=changing_before_dispatch(sb, 1))
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(STARTED_RE.findall(r.stderr), [r.data["run_id"]], r.stderr)

    def test_delivery_separates_turn_completion_from_task_success(self):
        sb = codex_sandbox(self)
        # B2.1: Delegation, Turn and Task (the outcome) are three separate statements.
        failed = sb.run_codex("Fail.", scenario="turn_failed").data
        self.assertEqual((failed["delivery"]["delegation"], failed["delivery"]["turn"], failed["outcome"]),
                         ("ACKNOWLEDGED", "FAILED", "failed"), failed["delivery"])
        ok = sb.run_codex("Do it.").data
        self.assertEqual((ok["delivery"]["delegation"], ok["delivery"]["turn"], ok["outcome"]),
                         ("ACKNOWLEDGED", "SUCCEEDED", "success"), ok["delivery"])
        paused = sb.run("Do it.", scenario="denied_stop")
        self.assertEqual(paused.data["exit_code"], 11)
        d = paused.data["delivery"]
        self.assertEqual((d["delegation"], d["turn"], paused.data["outcome"]),
                         ("ACKNOWLEDGED", "SUCCEEDED", "needs_input"), d)


# -- 8: the approvals check -------------------------------------------------------------------------------


def codex_report(denied: list[str], **facts):
    report = base.AgentReport(parsed=True, status="SUCCESS")
    report.denied_actions = denied
    report.compat_facts = {"events": 6, "thread_ids": ["t-1"], "turn_end": True, "turn_completed": True,
                           "final_message_in_stream": True, "unknown_types": {}, "unparsed": 0, **facts}
    return report


RUN_FACTS = base.RunFacts(argv=[], access="develop", operation="start", profile_args=[], requested_conversation=None,
                          prompt="", returncode=0, timed_out=False, interrupted=False, stderr_text="", limitations=[])


class ApprovalsCheckTests(unittest.TestCase):
    def passes(self, report) -> list[str]:
        return [o["check"] for o in codex_driver.CodexDriver().observe(report, RUN_FACTS) if o.get("result") == "pass"]

    def test_a_generic_denied_action_never_credits_the_approvals_check(self):
        """Stage D will report refused file changes: they must stay apart from the declined-command evidence."""
        self.assertNotIn("approvals", self.passes(codex_report(["file change: C:/x/notes.md"])))

    def test_a_declined_command_credits_it_only_when_the_turn_went_on(self):
        self.assertIn("approvals", self.passes(codex_report(["command: git commit"], declined_commands=1,
                                                            items_after_declined=2)))
        self.assertNotIn("approvals", self.passes(codex_report(["command: git commit"], declined_commands=1,
                                                               items_after_declined=0)))
        self.assertNotIn("approvals", self.passes(codex_report(["command: git commit"], declined_commands=1,
                                                               items_after_declined=2, turn_completed=False)))

    def test_end_to_end_declined_command(self):
        """guard"""
        sb = codex_sandbox(self)
        r = sb.run_codex("Commit.", scenario="declined")
        self.assertIn("approvals", brief_of(r, "codex")["coverage"]["passes"])


# -- 2: detection, diagnosis and decision ------------------------------------------------------------------------


class DiagnosisTests(unittest.TestCase):
    def test_a_renamed_option_is_a_hypothesis_never_a_substitution(self):
        sb = CompatSandbox(self, copy_fakes=True)
        first = sb.run("Start.")
        self.assertEqual(continue_run(sb, first, "Go on.").code, 0)
        sb.rebuild("neon")
        # (B3) the real help already lists --resume, an alias of --conversation: the rename is to a new name
        env = {"FAKE_AGY_VERSION": "1.6.0-fake", "FAKE_AGY_HELP": "renamed:--conversation=--thread"}
        sb.reset_calls()
        cont = continue_run(sb, first, "Again.", env_extra=env)
        self.assertEqual(cont.data["error"]["kind"], "cli_unverified", cont.stdout)
        self.assertEqual(sb.submissions(), 0)
        d = brief_of(cont, "neon")["diagnosis"]
        self.assertEqual((d["category"], d["cause_basis"]), ("interface_change", "likely"), d)
        self.assertTrue(any("--thread" in h for h in d["hypotheses"]), d)
        self.assertTrue(any("1.5.30-fake" in e and "--conversation" in e for e in d["evidence"]), d)
        self.assertIs(d["dispatched"], False)
        self.assertTrue(any("fresh" in a for a in d["available"]), d)
        self.assertIn("authoris", d["authorisation"])
        self.assertIn("Diagnosis", cont.stderr)
        self.assertFalse(any("--thread" in c["argv"] for c in sb.calls()))
        fresh = sb.run("Fresh start.", env_extra=env)
        self.assertEqual(fresh.code, 0, fresh.stdout)

    def test_an_unreadable_help_layout_is_told_apart_from_a_missing_option(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_HELP": "prose"})
        self.assertEqual(r.data["error"]["kind"], "cli_unverified", r.stdout)
        d = brief_of(r, "codex")["diagnosis"]
        self.assertEqual(d["category"], "xagent_reading", d)
        missing = codex_sandbox(self)
        r = missing.run_codex("Do it.", env_extra={"FAKE_CODEX_HELP": "missing:--strict-config"})
        self.assertEqual(brief_of(r, "codex")["diagnosis"]["category"], "interface_change")

    def test_a_help_hold_says_what_it_affects_what_remains_and_that_no_acceptance_covers_it(self):
        """R-VER-04 (the hold itself is intended: D174). The user's words are given in each case; they change
        nothing, and the message says so."""
        every = "start/develop, start/read-only, resume/develop, resume/read-only of Codex CLI 0.178.0"
        starts = "fresh starts (start/develop, start/read-only) of Codex CLI 0.178.0"
        cases = (("missing:--strict-config", False, every, "no launch of Codex CLI 0.178.0"),
                 ("missing:--add-dir", True, "launches with additional directories", starts),
                 ("fail", False, every, "no launch of Codex CLI 0.178.0"),
                 ("generic", False, every, "no launch of Codex CLI 0.178.0"),
                 ("prose", False, every, "no launch of Codex CLI 0.178.0"))
        for form, with_folder, affected, remaining in cases:
            with self.subTest(help=form):
                sb = codex_sandbox(self)
                (sb.dir / "extra").mkdir()
                r = sb.run_codex("Do it.", "--accept-unverified", "User: go ahead",
                                 *(("--add-dir", str(sb.dir / "extra")) if with_folder else ()),
                                 env_extra={"FAKE_CODEX_HELP": form})
                self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
                self.assertEqual(sb.submissions(), 0)
                message, d = r.data["error"]["message"], brief_of(r, "codex")["diagnosis"]
                self.assertEqual((d["affected"][0], d["available"][0]), (affected, remaining), d)
                self.assertTrue(any("other provider" in a for a in d["available"]), d)
                self.assertIn("run 'codex exec --help' by hand", d["next_check"])
                for part in (affected, remaining, "--accept-unverified does not apply here", d["next_check"]):
                    self.assertIn(part, message)
                self.assertIn("--accept-unverified does not apply here", d["authorisation"])
                self.assertNotIn("refusal or acceptance", d["cause"])   # xagent never tries such an option
                self.assertIn(f"  Affected: {affected}", r.stderr)

    def test_a_hold_of_a_continuations_help_names_continuations_only(self):
        sb = codex_sandbox(self)
        env = {"FAKE_CODEX_HELP": "missing_command:resume"}
        first = sb.run_codex("Start.", env_extra=env)
        cont = continue_run(sb, first, env_extra=env)
        d = brief_of(cont, "codex")["diagnosis"]
        self.assertEqual(d["affected"], ["continuations (resume/develop, resume/read-only) of Codex CLI 0.178.0"])
        self.assertEqual(d["available"][0], "fresh starts (start/develop, start/read-only) of Codex CLI 0.178.0")
        doctor = brief_of(sb.xagent("doctor", "codex", env_extra=env), "codex")["diagnosis"]
        self.assertEqual((doctor["affected"], doctor["available"]), (d["affected"], d["available"]))

    def test_words_that_change_nothing_are_answered_in_every_hold(self):
        """--accept-unverified (case D only) given where another hold applies: the refusal says that it does not
        apply, where the launch's own warning used to be lost with the refusal. Without it, nothing is added."""
        for name, env in (("a confirmed break", REJECT), ("an unreadable version", {"FAKE_CODEX_VERSION": "fail"})):
            with self.subTest(name):
                sb = codex_sandbox(self)
                sb.run_codex("Do it.", env_extra=env)
                held = sb.run_codex("Again.", "--accept-unverified", "User: go ahead", env_extra=env)
                self.assertEqual((held.code, held.data["dispatched"]), (6, False), held.stdout)
                self.assertIn("--accept-unverified does not apply here", held.data["error"]["message"])
                plain = sb.run_codex("Again.", env_extra=env)
                self.assertNotIn("--accept-unverified", plain.data["error"]["message"])

    def test_an_option_rejection_is_a_confirmed_break_with_its_evidence(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Do it.", env_extra=REJECT)
        d = brief_of(first, "codex")["diagnosis"]
        self.assertEqual((d["category"], d["cause_basis"]), ("interface_change", "confirmed"), d)
        self.assertTrue(any("unexpected argument" in e for e in d["evidence"]), d)
        self.assertIs(d["dispatched"], True)
        self.assertIn("--recheck-break", d["authorisation"])
        held = sb.run_codex("Again.", env_extra=REJECT)
        d = brief_of(held, "codex")["diagnosis"]
        self.assertIs(d["dispatched"], False)
        self.assertTrue(any("other provider" in a for a in d["available"]), d)

    def test_an_agy_rejected_option_is_detected(self):
        sb = CompatSandbox(self)
        first = sb.run("Start.")
        cont = continue_run(sb, first, env_extra={"FAKE_AGY_REJECT_OPTION": "--conversation"})
        self.assertTrue(brief_of(cont, "neon")["lines"][0].startswith("Compatibility:         INCOMPATIBLE"), cont.stdout)
        (event,) = active_breaks(sb, "neon")
        self.assertEqual(event["requirement"], "option:--conversation")
        self.assertEqual(sb.run("Fresh.").code, 0)    # fresh starts do not pass --conversation

    def test_signed_out_is_operational_not_compatibility(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_LOGIN": "none"})
        d = brief_of(r, "codex")["diagnosis"]
        self.assertEqual(d["category"], "operational", d)
        self.assertIn("login", d["remedy"])
        self.assertEqual(lines_of(r, "codex")["Compatibility"], "COMPATIBLE")

    def test_routine_success_has_no_expanded_report(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.")
        self.assertNotIn("diagnosis", brief_of(r, "codex"))
        self.assertNotIn("Diagnosis", r.stderr)


# -- 9: help checks in a new, empty folder -----------------------------------------------------------------------


class HelpIsolationTests(unittest.TestCase):
    def test_help_runs_in_a_new_empty_folder(self):
        sb = codex_sandbox(self)
        self.assertEqual(sb.run_codex("Do it.").code, 0)
        neon = CompatSandbox(self)
        self.assertEqual(neon.run("Do it.").code, 0)
        shared = Path(tempfile.gettempdir()).resolve()
        for box in (sb, neon):
            helps = [c for c in box.calls() if c["kind"] == "help"]
            self.assertTrue(helps)
            for call in helps:
                folder = Path(call["cwd"]).resolve()
                self.assertNotEqual(folder, shared, call)
                self.assertEqual(call["cwd_entries"], 0, call)
                self.assertFalse(folder.exists(), "the help folder is removed afterwards")


if __name__ == "__main__":
    unittest.main()
