"""CLI compatibility at launch (xagent 0.12.0, D168): the provider brief, first use of a build, the
non-model checks before dispatch, and refusals that send nothing.

Every case runs xagent end to end against the fake CLIs, which log each invocation. "Submissions" are
ordinary task requests (codex exec, agy -p); the checks are version, plain help, login status, the
bundled catalog and the model listing. A refused launch must show zero submissions; a successful one
exactly one. No check may carry a task's arguments.
"""

from __future__ import annotations

import json
import textwrap
import unittest
from pathlib import Path

from tests.compat_support import (AGY_PROBES, CODEX_MATCHING_CATALOG, CODEX_PROBES, CompatSandbox, brief_of,
                                  lines_of, stderr_brief_blocks)
from tests.helpers import SCRIPTS, SYNTHETIC_POLICY

LABELS = ["Compatibility:         ", "Validation coverage:   ", "Health:                ", "Availability:          "]


def codex_sandbox(test, **kw) -> CompatSandbox:
    overrides = dict(CODEX_MATCHING_CATALOG)
    overrides.update(kw.pop("codex_overrides", {}))
    return CompatSandbox(test, codex=True, codex_overrides=overrides, **kw)


class BriefFormatTests(unittest.TestCase):
    def test_codex_first_use_brief_shows_two_of_eight_when_both_checks_passed(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do the task.")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        entry = brief_of(r, "codex")
        self.assertEqual(entry["heading"], "Codex CLI 0.178.0 | baseline 0.178.0")
        launch = entry["launch_lines"]
        self.assertEqual([line[:23] for line in launch], LABELS)
        self.assertEqual(launch, ["Compatibility:         COMPATIBLE", "Validation coverage:   2/8",
                                  "Health:                OK", "Availability:          AVAILABLE"])
        self.assertEqual(sorted(entry["launch_coverage"]["passes"]), ["models_efforts", "sign_in"])
        # The same brief, once, on xagent's own stderr before the dispatch; never in stdout or the CLI's stderr.
        blocks = stderr_brief_blocks(r)
        self.assertEqual(len(blocks), 1, r.stderr)
        self.assertEqual(blocks[0], [entry["heading"], *launch])
        self.assertTrue(r.stdout.lstrip().startswith("{"))
        self.assertNotIn("Validation coverage", (sb.run_dir(r) / "stderr.txt").read_text(encoding="utf-8"))
        self.assertEqual(sb.submissions(), 1)
        self.assertEqual(sb.kinds(), ["version", "help", "login", "catalog", "run"])
        self.assertIs(r.data["dispatched"], True)

    def test_codex_coverage_counts_only_checks_that_passed(self):
        # The full registry has models the fake catalog lacks: "models and efforts" did not pass.
        sb = CompatSandbox(self, codex=True)
        r = sb.run_codex("Do the task.")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        entry = brief_of(r, "codex")
        self.assertEqual(entry["launch_lines"][1], "Validation coverage:   1/8")
        self.assertEqual(entry["launch_coverage"]["passes"], ["sign_in"])
        self.assertEqual(entry["launch_lines"][0], "Compatibility:         COMPATIBLE")
        # A failed catalog query alone is diagnostic: the launch goes ahead.
        sb2 = codex_sandbox(self)
        r2 = sb2.run_codex("Do the task.", env_extra={"FAKE_CODEX_CATALOG": "fail"})
        self.assertEqual(r2.code, 0, r2.stdout + r2.stderr)
        self.assertEqual(brief_of(r2, "codex")["launch_lines"][1], "Validation coverage:   1/8")
        self.assertEqual(sb2.submissions(), 1)

    def test_agy_first_use_is_zero_of_six_and_available(self):
        sb = CompatSandbox(self)
        r = sb.run("Do the task.")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        entry = brief_of(r, "neon")
        self.assertEqual(entry["heading"], "agy 1.5.30-fake | baseline 1.5.32")
        self.assertEqual(entry["launch_lines"][0], "Compatibility:         COMPATIBLE")
        self.assertEqual(entry["launch_lines"][1], "Validation coverage:   0/6")
        self.assertEqual(entry["launch_lines"][3], "Availability:          AVAILABLE")
        # agy has no status command; no remote model listing is made per task just to fill in Health.
        self.assertEqual(entry["launch_lines"][2], "Health:                NOT CHECKED")
        self.assertEqual(sb.kinds(), ["version", "help", "run"])
        # A plain successful run establishes no full check: still 0/6, with the provider's answer as Health.
        self.assertEqual(entry["lines"][1], "Validation coverage:   0/6")
        self.assertTrue(entry["lines"][2].startswith("Health:                OK"), entry["lines"])
        self.assertFalse(entry["actionable_change"])

    def test_second_run_reuses_the_build_evidence_without_new_help_or_catalog(self):
        sb = codex_sandbox(self)
        self.assertEqual(sb.run_codex("One.").code, 0)
        sb.reset_calls()
        r = sb.run_codex("Two.")
        self.assertEqual(r.code, 0, r.stdout)
        # Sign-in is checked on every launch; help and the bundled catalog are not repeated for the same build.
        self.assertEqual(sb.kinds(), ["version", "login", "run"])
        coverage = brief_of(r, "codex")["launch_coverage"]
        self.assertIn("event_stream", coverage["passes"])      # observed in the first run's own output
        self.assertIn("stderr_notices", coverage["passes"])
        self.assertNotIn("prompt_fidelity", coverage["passes"])  # never credited from a run
        self.assertNotIn("sandbox", coverage["passes"])

    def test_no_check_carries_task_arguments(self):
        sb = codex_sandbox(self)
        first = sb.run_codex("Secret task text ABC123.", "--add-dir", str(sb.dir))
        self.assertEqual(first.code, 0, first.stdout)
        cont = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Go on XYZ.", "c.md")))
        self.assertEqual(cont.code, 0, cont.stdout)
        nb = CompatSandbox(self)
        self.assertEqual(nb.run("Neon secret text DEF456.").code, 0)
        for box, probes in ((sb, CODEX_PROBES), (nb, AGY_PROBES)):
            for call in box.calls():
                if call["kind"] != "run":
                    self.assertIn(call["argv"], [list(p) for p in probes], call)
        resume_help = [c for c in sb.calls() if c["argv"] == ["exec", "resume", "--help"]]
        self.assertEqual(len(resume_help), 1, "a continuation checks the resume subcommand's own help once")


class HelpCheckTests(unittest.TestCase):
    def assert_held(self, r, sb, agent, fragment):
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout + r.stderr)
        self.assertIs(r.data["dispatched"], False)
        values = lines_of(r, agent)
        self.assertTrue(values["Compatibility"].startswith("CANNOT VERIFY ("), values)
        self.assertIn(fragment, values["Compatibility"])
        self.assertTrue(values["Availability"].startswith("UNAVAILABLE"), values)
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_folders(), [])
        self.assertEqual(sb.index_lines(), 0)
        self.assertFalse(r.data["error"]["retryable"])

    def test_missing_option_is_cannot_verify_never_incompatible(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_HELP": "missing:--strict-config"})
        self.assert_held(r, sb, "codex", "--strict-config")
        # Blocked at the interface check: no sign-in or catalog command, so no coverage and no Health from them.
        # The diagnosis may read one more plain help (the CLI's root), to see whether the option moved (B2).
        self.assertEqual(sb.kinds(), ["version", "help", "help"])
        self.assertEqual([c["argv"] for c in sb.calls()][1:], [["exec", "--help"], ["--help"]])
        values = lines_of(r, "codex")
        self.assertEqual(values["Validation coverage"], "0/8")
        self.assertEqual(values["Health"], "NOT CHECKED")

    def test_generic_help_and_short_circuit_help_are_not_evidence(self):
        for variant in ("generic", "short_circuit", "fail"):
            with self.subTest(variant=variant):
                sb = codex_sandbox(self)
                r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_HELP": variant})
                self.assert_held(r, sb, "codex", "exec")
        sb = CompatSandbox(self)
        r = sb.run("Do it.", env_extra={"FAKE_AGY_HELP": "generic"})
        self.assert_held(r, sb, "neon", "help")

    def test_agy_missing_option(self):
        sb = CompatSandbox(self)
        r = sb.run("Do it.", env_extra={"FAKE_AGY_HELP": "missing:--print-timeout"})
        self.assert_held(r, sb, "neon", "--print-timeout")
        self.assertEqual(sb.kinds(), ["version", "help"])

    def test_a_cli_that_would_launch_on_a_prompt_is_never_given_one(self):
        for agent, env in (("codex", {"FAKE_CODEX_HELP": "launch_on_prompt"}), ("neon", {"FAKE_AGY_HELP": "launch_on_prompt"})):
            with self.subTest(agent=agent):
                sb = codex_sandbox(self) if agent == "codex" else CompatSandbox(self)
                r = (sb.run_codex if agent == "codex" else sb.run)("Do it.", env_extra=env)
                self.assertEqual(r.code, 0, r.stdout + r.stderr)
                self.assertEqual(sb.submissions(), 1)   # the dispatch itself, nothing from the help check
                for call in sb.calls():
                    if call["kind"] == "help":
                        self.assertNotIn("-", call["argv"])
                        self.assertNotIn("-p", call["argv"])


class VersionAndIdentityTests(unittest.TestCase):
    def test_unreadable_version_is_cannot_verify(self):
        for value in ("codex-cli unknown", "fail"):
            with self.subTest(version=value):
                sb = codex_sandbox(self)
                r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_VERSION": value})
                self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
                self.assertEqual(sb.kinds(), ["version"])
                self.assertIn("(version unreadable)", brief_of(r, "codex")["heading"])

    def test_a_version_absent_from_the_registry_is_no_refusal(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_VERSION": "codex-cli 0.179.0"})
        self.assertEqual(r.code, 0, r.stdout)
        entry = brief_of(r, "codex")
        self.assertEqual(entry["heading"], "Codex CLI 0.179.0 | baseline 0.178.0")
        self.assertEqual(entry["launch_lines"][0], "Compatibility:         COMPATIBLE")
        # No nagging about unvalidated versions or missing checks, in the brief, the warnings or on stderr (the
        # legacy compatibility field below keeps the registry's own check texts for existing readers).
        text = json.dumps([r.data["provider_brief"], r.data["warnings"], r.stderr]).lower()
        for word in ("not one validated", "pending", "unvalidated", "accepted"):
            self.assertNotIn(word, text)
        # The legacy compatibility field keeps its old meaning for existing readers.
        self.assertEqual(r.data["compatibility"]["status"], "unvalidated")

    def test_same_version_replacement_needs_fresh_checks(self):
        sb = codex_sandbox(self, copy_fakes=True)
        self.assertEqual(sb.run_codex("One.").code, 0)
        self.assertEqual(sb.run_codex("Two.").code, 0)
        sb.rebuild("codex")
        sb.reset_calls()
        r = sb.run_codex("Three.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(sb.kinds(), ["version", "help", "login", "catalog", "run"])
        entry = brief_of(r, "codex")
        self.assertEqual(entry["launch_lines"][1], "Validation coverage:   2/8")   # not the old build's 4/8

    def test_new_build_blocked_at_interface_never_shows_old_build_coverage_or_health(self):
        sb = codex_sandbox(self, copy_fakes=True)
        self.assertEqual(sb.run_codex("One.").code, 0)
        sb.rebuild("codex")
        sb.reset_calls()
        r = sb.run_codex("Two.", env_extra={"FAKE_CODEX_HELP": "missing:--json"})
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"))
        values = lines_of(r, "codex")
        self.assertEqual(values["Validation coverage"], "0/8")
        self.assertEqual(values["Health"], "NOT CHECKED")
        self.assertNotIn("login", sb.kinds())
        self.assertNotIn("catalog", sb.kinds())

    def test_identity_change_before_dispatch_is_reassessed_once(self):
        sb = codex_sandbox(self, copy_fakes=True)
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "login"}
        r = sb.run_codex("Do it.", env_extra=env)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(sb.kinds(), ["version", "help", "login", "catalog",
                                      "version", "help", "login", "catalog", "run"])
        self.assertEqual(sb.submissions(), 1)

    def test_unstable_identity_stops_before_dispatch(self):
        sb = codex_sandbox(self, copy_fakes=True)
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "login",
               "FAKE_CODEX_MUTATE_TIMES": "-1"}
        r = sb.run_codex("Do it.", env_extra=env)
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
        self.assertIn("changed", r.data["error"]["message"])
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_folders(), [])

    def _changing_before_dispatch(self, sb: CompatSandbox, times: int) -> Path:
        """An xagent entry point whose last identity check before dispatch first changes the fake's copy
        (the first `times` calls; -1: every call), as if the CLI were replaced at that moment."""
        wrapper = sb.dir / "xagent_changing.py"
        wrapper.write_text(textwrap.dedent(f"""\
            import sys
            sys.dont_write_bytecode = True
            sys.path.insert(0, {str(SCRIPTS)!r})
            from xagent_lib import cli, compat
            original = compat.confirm_before_dispatch
            calls = []
            def changed_first(a, **kw):
                calls.append(1)
                if {times} < 0 or len(calls) <= {times}:
                    with open({str(sb.copies["codex"])!r}, "a", encoding="utf-8") as fh:
                        fh.write("\\n# replaced between the checks and dispatch\\n")
                return original(a, **kw)
            compat.confirm_before_dispatch = changed_first
            sys.exit(cli.main())
            """), encoding="utf-8")
        return wrapper

    def test_change_between_the_checks_and_dispatch_is_reassessed_once(self):
        sb = codex_sandbox(self, copy_fakes=True)
        r = sb.run_codex("Do it.", script=self._changing_before_dispatch(sb, 1))
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertIn("withdrawn before dispatch", r.stderr)
        self.assertIn("checks are made once more", r.stderr)
        self.assertEqual(sb.kinds(), ["version", "help", "login", "catalog",
                                      "version", "help", "login", "catalog", "run"])
        self.assertEqual(sb.submissions(), 1)
        self.assertEqual(len(sb.run_folders()), 1)       # the withdrawn run left no folder
        self.assertEqual(sb.index_lines(), 1)

    def test_unstable_build_at_dispatch_stops_and_sends_nothing(self):
        sb = codex_sandbox(self, copy_fakes=True)
        r = sb.run_codex("Do it.", script=self._changing_before_dispatch(sb, -1))
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
        self.assertIs(r.data["dispatched"], False)
        self.assertTrue(lines_of(r, "codex")["Compatibility"].startswith("CANNOT VERIFY"))
        self.assertEqual(sb.submissions(), 0)
        self.assertEqual(sb.run_folders(), [])
        self.assertEqual(sb.index_lines(), 0)

    def test_identity_change_during_the_run_is_credited_to_neither_build(self):
        sb = codex_sandbox(self, copy_fakes=True)
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "run"}
        r = sb.run_codex("Do it.", env_extra=env)
        self.assertEqual(r.code, 0, r.stdout)
        observed = brief_of(r, "codex")["observed"]
        self.assertFalse(observed["recorded"])
        self.assertIn("changed during the run", observed["note"])
        sb.reset_calls()
        r2 = sb.run_codex("Again.")
        self.assertEqual(r2.code, 0)
        self.assertIn("help", sb.kinds())        # the new build gets its own checks
        self.assertNotIn("event_stream", brief_of(r2, "codex")["launch_coverage"]["passes"])


class SignInTests(unittest.TestCase):
    """Codex: a recognised sign-in state passes the status-interface check, whatever it allows."""

    def test_signed_out_with_a_working_status_interface(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_LOGIN": "none"})
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "agent_cli_error"), r.stdout)
        self.assertEqual(r.data["error"]["suspected_cause"], "auth")
        values = lines_of(r, "codex")
        self.assertEqual(values["Compatibility"], "COMPATIBLE")
        self.assertEqual(values["Validation coverage"], "1/8")     # sign-in; the catalog is not run when blocked
        self.assertEqual(values["Health"], "NOT SIGNED IN")
        self.assertTrue(values["Availability"].startswith("UNAVAILABLE"), values)
        self.assertEqual(sb.kinds(), ["version", "help", "login"])
        self.assertIs(r.data["dispatched"], False)
        # Changed in 0.12.0: no run folder and no index entry for a launch refused before dispatch.
        self.assertEqual(sb.run_folders(), [])
        self.assertEqual(sb.index_lines(), 0)

    def test_api_key_sign_in_is_refused_by_policy(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_LOGIN": "api_key"})
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "policy_refused"), r.stdout)
        self.assertTrue(lines_of(r, "codex")["Health"].startswith("API KEY SIGN-IN"))
        self.assertNotIn("SECRETTAIL", r.stdout + r.stderr)
        self.assertNotIn("SECRETTAIL", json.dumps(sb.refusals()))

    def test_unrecognised_status_is_cannot_verify(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Do it.", env_extra={"FAKE_CODEX_LOGIN": "garbage"})
        self.assertEqual((r.code, r.data["error"]["kind"]), (6, "cli_unverified"), r.stdout)
        values = lines_of(r, "codex")
        self.assertTrue(values["Compatibility"].startswith("CANNOT VERIFY"), values)
        self.assertTrue(values["Health"].startswith("CANNOT CHECK"), values)
        self.assertEqual(values["Validation coverage"], "0/8")
        self.assertEqual(sb.submissions(), 0)


class GateOrderTests(unittest.TestCase):
    def test_policy_stop_runs_no_provider_command(self):
        sb = codex_sandbox(self)
        sb.policy_file.write_text(SYNTHETIC_POLICY + "- Rule two: a new rule.\n", encoding="utf-8")
        r = sb.run_codex("Do it.")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
        self.assertEqual(sb.calls(), [])
        values = lines_of(r, "codex")
        self.assertTrue(values["Availability"].startswith("UNAVAILABLE"), values)
        self.assertIn("policy", values["Availability"])
        self.assertTrue(values["Compatibility"].startswith("NOT CHECKED"), values)
        self.assertIs(r.data["dispatched"], False)

    def test_budget_stop_runs_no_provider_command_and_keeps_compatibility(self):
        sb = CompatSandbox(self)
        first = sb.run("Do it.", "--usage-alert", "1")
        self.assertEqual(first.code, 0, first.stdout)
        sb.reset_calls()
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "m.md")))
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "usage_review_required"), r.stdout)
        self.assertEqual(sb.calls(), [])
        values = lines_of(r, "neon")
        self.assertIn("usage", values["Availability"])
        # Stored evidence of this build is shown as such; the budget stop does not poison compatibility.
        self.assertFalse(values["Compatibility"].startswith(("INCOMPATIBLE", "CANNOT VERIFY")), values)

    def test_missing_executable_keeps_its_handling(self):
        sb = CompatSandbox(self)
        data = json.loads(sb.registry.read_text(encoding="utf-8"))
        data["agents"]["neon"]["executable"] = str(sb.dir / "missing" / "agy.exe")
        sb.write_registry(data)
        r = sb.run("Do it.")
        self.assertEqual((r.code, r.data["error"]["kind"]), (4, "cli_not_found"), r.stdout)
        values = lines_of(r, "neon")
        self.assertIn("UNAVAILABLE", values["Availability"])
        self.assertIn("(executable not found)", brief_of(r, "neon")["heading"])
        self.assertEqual(sb.calls(), [])


class RefusalRecordTests(unittest.TestCase):
    def test_refusal_is_logged_minimally_without_the_prompt(self):
        sb = codex_sandbox(self)
        r = sb.run_codex("Very private brief PRIVATE-XYZ.", env_extra={"FAKE_CODEX_HELP": "missing:--json"})
        self.assertEqual(r.code, 6)
        entries = sb.refusals()
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual((entry["agent"], entry["command"], entry["error"]["kind"]), ("codex", "run", "cli_unverified"))
        self.assertIn("lines", entry["brief"])
        self.assertNotIn("PRIVATE-XYZ", json.dumps(entry))

    def test_dry_run_runs_nothing_and_writes_nothing(self):
        sb = codex_sandbox(self)
        before = sorted(p.relative_to(sb.home).as_posix() for p in sb.home.rglob("*"))
        r = sb.run_codex("Do it.", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["schema"], "xagent.dry_run/2")
        self.assertEqual(sb.calls(), [])
        self.assertEqual(sorted(p.relative_to(sb.home).as_posix() for p in sb.home.rglob("*")), before)
        values = lines_of(r, "codex")
        self.assertTrue(values["Availability"].startswith("NOT CHECKED (dry run"), values)
        self.assertIs(r.data["dispatched"], False)
        # A refused dry run writes no refusal record either.
        sb.policy_file.write_text(SYNTHETIC_POLICY + "- Rule two.\n", encoding="utf-8")
        self.assertEqual(sb.run_codex("Do it.", "--dry-run").code, 0)
        self.assertEqual(sb.refusals(), [])
        self.assertEqual(sb.calls(), [])


if __name__ == "__main__":
    unittest.main()
