"""Coordination and diagnostics added in Phase 3: handovers, the incomplete outcome,
continuation purposes, guarded retries, chain alerts, the CLI version baseline, the
prompt guard, attribution evidence and the pilot records folder."""

from __future__ import annotations

import json
import shutil
import unittest
from pathlib import Path

from tests.helpers import ROOT, Sandbox, import_lib

runner = import_lib("runner")
diagnostics = import_lib("diagnostics")
config = import_lib("config")


def cont(sb: Sandbox, run_id: str, *extra: str, scenario: str = "success", name: str = "next.md",
         text: str = "Go on."):
    return sb.xagent("continue", run_id, "--brief-file", str(sb.brief(text, name)), *extra, scenario=scenario)


class HandoverTests(unittest.TestCase):
    def test_handover_is_not_a_limitation(self):
        sb = Sandbox(self)
        r = sb.run(scenario="handover")
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["requirements"]), ("success", []))
        self.assertEqual(len(d["handovers"]), 1)
        self.assertEqual(d["handovers"][0]["severity"], "handover")
        self.assertIn("review and commit feature.py", d["handovers"][0]["text"])
        self.assertEqual(d["workspace_changes"]["attribution"]["path_basis"], {"feature.py": "file_edit"})
        entry = json.loads((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((entry["handover_count"], entry["requirement_severities"]), (1, []))

    def test_parse_handover_tag(self):
        reqs = diagnostics.parse_requirements("- [handover] commit the work: done\n- [blocking] access: x",
                                              "Requirements")
        self.assertEqual([r["severity"] for r in reqs], ["handover", "blocking"])


class IncompleteTests(unittest.TestCase):
    def test_not_completed_status(self):
        sb = Sandbox(self)
        r = sb.run(scenario="partial")
        self.assertEqual((r.code, r.data["outcome"]), (13, "incomplete"))

    def test_soft_denial_with_empty_reply_needs_input(self):
        """A refusal that ended the turn is a blocking requirement for Claude, which outranks incomplete."""
        sb = Sandbox(self)
        r = sb.run(scenario="denied_stop")
        self.assertEqual((r.code, r.data["outcome"]), (11, "needs_input"), r.stdout)
        self.assertEqual(r.data["outcome_reasons"], ["1 blocking requirement(s)"])
        self.assertIn("auto-denied", r.data["requirements"][0]["text"])

    def test_missing_dependency_pauses_with_a_blocking_requirement(self):
        """Fake scenario of the P3 mechanics test: the agent pauses until Claude installs a package."""
        sb = Sandbox(self)
        stub = sb.dir / "stub"
        stub.mkdir()
        (stub / "tomli_w.py").write_text("raise ImportError('stub: not installed')\n", encoding="utf-8")
        import sys
        r = sb.run(scenario="toml_export",
                   env_extra={"FAKE_AGY_PROJECT_PYTHON": sys.executable, "PYTHONPATH": str(stub)})
        self.assertEqual((r.code, r.data["outcome"], r.data["task_status"]), (11, "needs_input", "paused"), r.stdout)
        self.assertEqual([q["severity"] for q in r.data["requirements"]], ["blocking"])
        self.assertIn("tomli-w", r.data["requirements"][0]["text"])
        self.assertFalse((sb.ws / "inventory").exists())

    def test_installed_dependency_lets_the_agent_finish_and_hand_over(self):
        """The completion branch with the project's own .venv and the fake's default interpreter path
        `.venv/Scripts/python.exe`, which Windows cannot start as a relative path written with forward
        slashes unless the fake makes it absolute (the P3 mechanics session crashed on it)."""
        import subprocess
        import sys
        from tests.helpers import run_git
        sb = Sandbox(self)
        stub = sb.dir / "stub"
        stub.mkdir()
        (stub / "tomli_w.py").write_text(
            "def dumps(d):\n"
            "    out = []\n"
            "    for row in d['items']:\n"
            "        out.append('[[items]]')\n"
            "        for k, v in row.items():\n"
            "            if isinstance(v, str):\n"
            "                v = '\"' + v.replace('\\\\', '\\\\\\\\').replace('\"', '\\\\\"') + '\"'\n"
            "            out.append(f'{k} = {v}')\n"
            "    return '\\n'.join(out) + '\\n'\n", encoding="utf-8")
        (sb.ws / "inventory").mkdir()
        (sb.ws / "tests").mkdir()
        (sb.ws / "inventory" / "__init__.py").write_text("", encoding="utf-8")
        (sb.ws / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (sb.ws / "inventory" / "model.py").write_text(
            "from dataclasses import dataclass\nfrom decimal import Decimal\n\n\n@dataclass(frozen=True)\n"
            "class Item:\n    sku: str\n    name: str\n    quantity: int\n    unit_price: Decimal\n",
            encoding="utf-8")
        (sb.ws / ".gitignore").write_text(".venv/\n__pycache__/\n", encoding="utf-8")
        run_git(sb.ws, "add", "-A")
        run_git(sb.ws, "commit", "-q", "-m", "inventory model")
        subprocess.run([getattr(sys, "_base_executable", sys.executable), "-m", "venv", "--without-pip",
                        str(sb.ws / ".venv")], check=True, capture_output=True)
        r = sb.run(scenario="toml_export", env_extra={"PYTHONPATH": str(stub)})
        self.assertEqual((r.code, r.data["outcome"], r.data["task_status"]), (0, "success", "completed"), r.stdout)
        self.assertEqual([h["severity"] for h in r.data["handovers"]], ["handover"])
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["path_basis"],
                         {"inventory/export.py": "file_edit", "tests/test_export.py": "file_edit"})


class PurposeTests(unittest.TestCase):
    def test_each_purpose_tells_the_agent_why(self):
        sb = Sandbox(self)
        first = sb.run()
        self.assertEqual(first.code, 0, first.stdout)
        for purpose, start in (("follow-up", "(Follow-up message from Claude."),
                               ("requirement-resolved", "(Message from Claude: what you reported as a requirement"),
                               ("permission-resolved", "(Message from Claude: your previous turn was interrupted")):
            r = cont(sb, first.data["run_id"], "--purpose", purpose, scenario="echo", name=f"{purpose}.md")
            self.assertIn(r.code, (0, 10), r.stdout)
            self.assertTrue(r.data["response"].startswith(start), (purpose, r.data["response"][:120]))
            self.assertEqual(r.data["purpose"], purpose)
            self.assertEqual(r.data["root_run_id"], first.data["run_id"])
            invocation = json.loads((sb.run_dir(r) / "invocation.json").read_text(encoding="utf-8"))
            self.assertEqual(invocation["purpose"], purpose)
        self.assertIn("List only requirements that are still open",
                      runner.CONTINUATION_NOTES["requirement-resolved"])

    def test_retry_is_not_a_continue_purpose(self):
        sb = Sandbox(self)
        first = sb.run()
        r = cont(sb, first.data["run_id"], "--purpose", "retry")
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"))

    def test_requirement_resolution_adds_a_directory(self):
        sb = Sandbox(self)
        first = sb.run(scenario="paused_blocking")
        self.assertEqual(first.code, 11, first.stdout)
        golden = sb.dir / "golden"
        golden.mkdir()
        r = cont(sb, first.data["run_id"], "--purpose", "requirement-resolved", "--add-dir", str(golden),
                 scenario="echo", text="The golden files are now in your additional directories.")
        self.assertIn(r.code, (0, 10), r.stdout)
        self.assertIn("Claude has given you access to these additional directories:", r.data["response"])
        self.assertIn(str(golden.resolve()), r.data["response"])
        self.assertTrue(any(Path(p).resolve() == golden.resolve() for p in r.data["add_dirs"]))


class RetryTests(unittest.TestCase):
    def test_retry_continues_the_conversation_and_stops_repeating_failures(self):
        sb = Sandbox(self)
        first = sb.run(scenario="print_timeout")
        self.assertEqual((first.code, first.data["error"]["kind"]), (5, "timeout"), first.stdout)
        self.assertTrue(first.data["error"]["retryable"])
        second = sb.xagent("retry", first.data["run_id"], scenario="print_timeout")
        self.assertEqual(second.code, 5, second.stdout)
        self.assertEqual(second.data["purpose"], "retry")
        self.assertEqual(sb.fake_argv()["parsed"]["--conversation"], first.data["conversation_id"])
        prompt = (sb.run_dir(second) / "prompt.md").read_text(encoding="utf-8")
        self.assertTrue(prompt.startswith("(Message from Claude: your previous turn failed"))
        self.assertIn("Do the task.", prompt)   # the original brief again
        self.assertEqual([a["kind"] for a in second.data["coordination_alerts"]], ["repeated_failure"])
        third = sb.xagent("retry", second.data["run_id"], scenario="success")
        self.assertEqual((third.code, third.data["error"]["kind"]), (3, "policy_refused"))
        self.assertIn("already repeated", third.data["error"]["message"])
        forced = sb.xagent("retry", second.data["run_id"], "--force", scenario="success")
        self.assertEqual(forced.code, 0, forced.stdout)
        self.assertEqual(forced.data["chain"]["runs"], 3)
        self.assertEqual(forced.data["coordination_alerts"], [])

    def test_retry_without_a_conversation_starts_afresh(self):
        sb = Sandbox(self)
        first = sb.run(scenario="badjson")
        self.assertEqual(first.data["error"]["retryable"], False)
        refused = sb.xagent("retry", first.data["run_id"])
        self.assertEqual((refused.code, refused.data["error"]["kind"]), (3, "policy_refused"))
        self.assertIn("not marked retryable", refused.data["error"]["message"])
        r = sb.xagent("retry", first.data["run_id"], "--force")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertNotIn("--conversation", sb.fake_argv()["parsed"])
        self.assertTrue((sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8").startswith("# Operating charter"))
        self.assertEqual((r.data["purpose"], r.data["parent_run_id"]), ("retry", first.data["run_id"]))

    def test_retry_of_a_run_that_did_not_fail_is_refused(self):
        sb = Sandbox(self)
        first = sb.run(scenario="partial")
        r = sb.xagent("retry", first.data["run_id"])
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "policy_refused"))
        self.assertIn("use continue", r.data["error"]["message"])


class ChainAlertTests(unittest.TestCase):
    def test_repeated_requirement(self):
        sb = Sandbox(self)
        first = sb.run(scenario="paused_blocking")
        self.assertEqual(first.data["coordination_alerts"], [])
        second = cont(sb, first.data["run_id"], "--purpose", "requirement-resolved", scenario="paused_blocking")
        kinds = [a["kind"] for a in second.data["coordination_alerts"]]
        self.assertIn("repeated_requirement", kinds)
        self.assertIn("no_progress", kinds)
        self.assertEqual(second.data["chain"]["runs"], 2)
        self.assertEqual(second.data["chain"]["total_tokens"], 15 + 15)  # each run's own usage

    def test_progress_resets_the_counter(self):
        sb = Sandbox(self)
        first = sb.run(scenario="partial")
        second = cont(sb, first.data["run_id"], scenario="success")
        self.assertEqual(second.data["coordination_alerts"], [])
        self.assertEqual(second.data["chain"]["no_progress_runs"], 0)

    def test_limits_for_long_and_costly_chains(self):
        # 0.9.0 (H3): the usage alert compares the conversation's threshold tokens (uncached input +
        # output), no longer the chain's total_tokens, with conversation_threshold_tokens (0.10.0:
        # usage_review, the first of two tiers; it was high_usage).
        limits = {**config.COORDINATION_DEFAULTS, "chain_runs": 3, "conversation_threshold_tokens": 100}
        parent = {"run_id": "r2", "root_run_id": "r1", "task_status": "completed",
                  "chain": {"root_run_id": "r1", "runs": 2, "total_tokens": 90, "wall_s": 5,
                            "same_error_runs": 0, "requirement_repeats": 0, "no_progress_runs": 0,
                            "threshold_tokens": 70, "threshold_unknown_runs": 0}}
        current = {"root_run_id": "r1", "task_status": "completed", "usage": {"total_tokens": 20},
                   "timing": {"wall_s": 1.25},
                   "token_accounting": {"run": {"threshold_tokens": 15},
                                        "conversation": {"threshold_tokens": 105, "complete": True}}}
        chain, alerts = runner.chain_summary(parent, current, limits)
        self.assertEqual((chain["runs"], chain["total_tokens"], chain["wall_s"]), (3, 110, 6.2))
        self.assertEqual((chain["threshold_tokens"], chain["threshold_unknown_runs"]), (85, 0))
        self.assertEqual([a["kind"] for a in alerts], ["long_chain", "usage_review"])
        # Cached input no longer counts: a large total with a small threshold figure raises no alert.
        current["token_accounting"]["conversation"]["threshold_tokens"] = 99
        current["usage"]["total_tokens"] = 10_000
        _, alerts = runner.chain_summary(parent, current, limits)
        self.assertEqual([a["kind"] for a in alerts], ["long_chain"])

    def test_a_parent_from_before_chains_counts_as_one_run(self):
        parent = {"run_id": "old", "usage": {"total_tokens": 40}, "timing": {"wall_s": 2},
                  "task_status": "completed"}
        chain, alerts = runner.chain_summary(parent, {"root_run_id": "old", "usage": {"total_tokens": 10},
                                                      "task_status": "completed"}, config.COORDINATION_DEFAULTS)
        self.assertEqual((chain["runs"], chain["total_tokens"], alerts), (2, 50, []))
        self.assertEqual((chain["threshold_tokens"], chain["threshold_unknown_runs"]), (0, 2))

    def test_registry_thresholds_are_validated(self):
        with self.assertRaises(Exception):
            config.validate_agent("neon", {**self._agent(), "coordination": {"chain_runs": 0}})
        with self.assertRaises(Exception):
            config.validate_agent("neon", {**self._agent(), "coordination": {"unknown": 1}})
        config.validate_agent("neon", {**self._agent(), "coordination": {"chain_runs": 4}})
        with self.assertRaisesRegex(Exception, "replaced in xagent 0.9.0 by conversation_threshold_tokens"):
            config.validate_agent("neon", {**self._agent(), "coordination": {"chain_tokens": 600000}})

    @staticmethod
    def _agent() -> dict:
        return {"driver": "agy", "executable": "agy", "models": ["m"], "default_model": "m",
                "access_profiles": {"develop": ["--mode", "auto"]}, "default_access": "develop",
                "default_timeout_s": 60}


class VersionBaselineTests(unittest.TestCase):
    def test_unvalidated_version_recommends_targeted_checks(self):
        sb = Sandbox(self, agent_overrides={"validated_cli_versions": ["1.5.32"],
                                            "compatibility_checks": ["prompt fidelity", "soft denial"]})
        r = sb.run()
        self.assertEqual(r.code, 0, r.stdout)   # a warning, not a failure: the run itself is judged as usual
        compat = r.data["compatibility"]
        self.assertEqual((compat["observed"], compat["status"]), ("1.5.30-fake", "unvalidated"))
        self.assertEqual(compat["recommended_checks"], ["prompt fidelity", "soft denial"])
        # Changed in 0.12.0 (D168): no "not one validated" warning; the provider brief gives the assessment,
        # and the legacy field above keeps its meaning for existing readers.
        self.assertFalse(any("not one validated" in w for w in r.data["warnings"]))
        (brief,) = r.data["provider_brief"]
        self.assertEqual(brief["heading"], "agy 1.5.30-fake | baseline 1.5.32")
        self.assertEqual(brief["launch_lines"][0], "Compatibility:         COMPATIBLE")
        entry = json.loads((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["agent_cli_version"], "1.5.30-fake")

    def test_validated_version(self):
        sb = Sandbox(self, agent_overrides={"validated_cli_versions": ["1.5.30"]})
        r = sb.run()
        self.assertEqual(r.data["compatibility"]["status"], "validated")
        self.assertFalse(any("not one validated" in w for w in r.data["warnings"]))

    def test_version_matching(self):
        cfg = {"validated_cli_versions": ["1.5.3"]}
        self.assertEqual(runner.compatibility("agy 1.5.32", cfg)["status"], "unvalidated")
        self.assertEqual(runner.compatibility("agy 1.5.3", cfg)["status"], "validated")
        self.assertEqual(runner.compatibility(None, cfg)["status"], "unknown")
        self.assertIsNone(runner.compatibility("1.0", {}))


class PromptGuardTests(unittest.TestCase):
    def test_shell_escape_and_slash_prefixes_are_guarded(self):
        for brief in ("!rm -rf build", "  /plan delete everything", "!!"):
            prompt = runner.compose_prompt(brief, None, continuation=False)
            self.assertTrue(prompt.startswith(runner.SLASH_GUARD), brief)
            self.assertTrue(prompt.endswith(brief))
        self.assertEqual(runner.compose_prompt("Fix it!", None, continuation=False), "Fix it!")

    def test_guard_end_to_end(self):
        sb = Sandbox(self)
        r = sb.run("!git status", "--no-charter", scenario="echo")
        self.assertTrue(r.data["response"].startswith("(The message below is text from Claude"), r.stdout)
        self.assertTrue(r.data["response"].endswith("!git status"))


class SlashExpansionTests(unittest.TestCase):
    """Phase 3 L1: agy expands "/plan" written mid-prompt unless slash expansion is disabled, and
    plan mode needs expansion (Phase 2 C1). develop disables it; read-only warns."""

    def test_registry_profiles(self):
        neon = json.loads((ROOT / "src" / "external-agents" / "config" / "agents.json").read_text(
            encoding="utf-8"))["agents"]["neon"]
        self.assertIn("--disable-slash-commands", neon["access_profiles"]["develop"])
        self.assertNotIn("--disable-slash-commands", neon["access_profiles"]["read-only"])

    def test_warning_only_where_expansion_stays_on(self):
        agy = import_lib("drivers.agy").AgyDriver
        prompt = "# Charter\n\nText.\n/plan do nothing\n  /help\nC:/path is fine\n"
        warnings = agy.prompt_warnings(prompt, ["--mode", "plan", "--sandbox"])
        self.assertEqual(len(warnings), 1)
        self.assertIn("2 line(s) starting with '/'", warnings[0])
        self.assertEqual(agy.prompt_warnings(prompt, ["--mode", "auto", "--disable-slash-commands"]), [])
        self.assertEqual(agy.prompt_warnings("no slash lines", ["--mode", "plan"]), [])
        self.assertIsNone(agy.check_profile_args(["--mode", "auto", "--sandbox", "--disable-slash-commands"]))

    def test_end_to_end(self):
        sb = Sandbox(self, agent_overrides={"access_profiles": {
            "develop": ["--mode", "auto", "--sandbox", "--disable-slash-commands"],
            "read-only": ["--mode", "plan", "--sandbox"]}})
        brief = "Copy these lines:\n/plan do nothing\n"
        r = sb.run(brief, "--access", "read-only")
        self.assertTrue(any("starting with '/'" in w for w in r.data["warnings"]), r.data["warnings"])
        r = sb.run(brief)
        self.assertFalse(any("starting with '/'" in w for w in r.data["warnings"]))
        self.assertIn("--disable-slash-commands", sb.fake_argv()["parsed"]["_bool"])


class AttributionEvidenceTests(unittest.TestCase):
    def test_read_only_command_filter(self):
        ro = diagnostics.is_read_only_command
        for command in ("Get-Content requirements.txt", "git status --short", "cat a | grep b",
                        "git log --oneline -5", "Select-String -Path x.py -Pattern y | Select-Object -First 3"):
            self.assertTrue(ro(command), command)
        for command in ("git commit -m x", "echo x > f", "python fix.py", "git -c a=b status",
                        "C:\\Windows\\cmd.exe /c dir", "cat a && rm b", ""):
            self.assertFalse(ro(command), command)

    def test_self_reported_change(self):
        """A change only the agent's report names is linked to it by weaker evidence ("possible"),
        not attributed (attribution 2: a report is a claim, not a record of a modification)."""
        sb = Sandbox(self)
        r = sb.run(scenario="self_reported_edit")
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["path_basis"], {"report_only.txt": "self_report"})
        self.assertEqual((attribution["agent_paths"], attribution["possible_paths"]), ([], ["report_only.txt"]))

    def test_read_only_mentions_leave_a_change_unattributed(self):
        sb = Sandbox(self)
        r = sb.run(scenario="read_only_mentions")
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["path_basis"], {})
        self.assertEqual(attribution["other_paths"], ["requirements.txt"])
        self.assertTrue(attribution["unattributed_events"])
        self.assertTrue(any("no evidence that the agent made the change" in w for w in r.data["warnings"]))
        self.assertFalse([l for l in r.data["limitations"] if l["kind"] == "governance"])


class PilotHomeTests(unittest.TestCase):
    """Pilot commands use the pilot's records folder; a deployed copy uses %LOCALAPPDATA%."""

    def setUp(self):
        self.sb = Sandbox(self)
        self.pilot = self.sb.dir / "pilot"
        self.skill = self.pilot / "src" / "external-agents"
        shutil.copytree(ROOT / "src" / "external-agents", self.skill, ignore=shutil.ignore_patterns("__pycache__"))
        self.lad = self.sb.dir / "LocalAppData"
        self.env = {"XAGENT_HOME": "", "LOCALAPPDATA": str(self.lad)}

    def xagent(self, *args, **kw):
        return self.sb.xagent(*args, script=self.skill / "scripts" / "xagent.py", env_extra=self.env, **kw)

    def test_marker_chooses_the_records_folder_for_every_command(self):
        (self.pilot / "xagent.pilot.json").write_text(json.dumps({"schema": "xagent.pilot/1", "home": ".runtime"}),
                                                     encoding="utf-8")
        accepted = self.xagent("policy", "accept", "--review-note", "pilot copy: initial consistency review")
        self.assertEqual(accepted.code, 0, accepted.stdout)
        doctor = self.xagent("doctor")
        self.assertEqual(doctor.code, 0, doctor.stdout)
        self.assertEqual(Path(doctor.data["home"]["path"]), (self.pilot / ".runtime").resolve())
        self.assertEqual(Path(doctor.data["home"]["source"]).name, "xagent.pilot.json")
        self.assertEqual(doctor.data["policy"]["status"], "consistent")
        r = self.xagent("run", "neon", "--brief-file", str(self.sb.brief("x")))
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(Path(r.data["run_dir"]).resolve().is_relative_to((self.pilot / ".runtime").resolve()))
        self.assertFalse(self.lad.exists(), "a pilot command created the deployment folder")

    def test_invalid_marker_is_an_error(self):
        (self.pilot / "xagent.pilot.json").write_text("{}", encoding="utf-8")
        r = self.xagent("doctor")
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"))
        self.assertFalse(self.lad.exists())

    def test_without_marker_the_deployment_folder_is_used(self):
        doctor = self.xagent("doctor")
        self.assertEqual(doctor.data["home"]["source"], "default")
        self.assertEqual(Path(doctor.data["home"]["path"]), self.lad / "xagent")
        self.assertEqual(doctor.data["policy"]["status"], "no_baseline")
        self.assertFalse(doctor.data["ok"])   # deployment needs its own initial review

    def test_the_pilot_marker_of_agent_lab(self):
        marker = json.loads((ROOT / "xagent.pilot.json").read_text(encoding="utf-8"))
        self.assertEqual(marker["home"], ".runtime")


if __name__ == "__main__":
    unittest.main()
