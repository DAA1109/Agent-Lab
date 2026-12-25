"""The Codex driver (Codex Stage 2): command line, event stream, sign-in and environment
isolation, model and effort selection, declined actions, partial and failed runs,
continuation and process cleanup. Offline: the fake Codex CLI stands in for codex.exe.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import (
    REAL_REGISTRY, Sandbox, force_kill, import_lib, pid_alive, wait_until,
)

base = import_lib("drivers.base")
runner = import_lib("runner")
codex_mod = import_lib("drivers.codex")
events = import_lib("drivers.codex_events")
config = import_lib("config")

CodexDriver = codex_mod.CodexDriver
SECRET = "sk-test-NEVER-RECORD-0123456789"


def real_entry() -> dict:
    return json.loads(REAL_REGISTRY.read_text(encoding="utf-8"))["agents"]["codex"]


def spec_for(sb: Sandbox, cfg: dict, **kw) -> "runner.RunSpec":
    values = dict(agent_name="codex", cfg=cfg, model="gpt-6.3-astra", access="develop", timeout_s=60,
                  workspace=sb.ws, add_dirs=[], label=None, use_charter=False, brief_text="x", effort="xhigh")
    values.update(kw)
    return runner.RunSpec(**values)


def run_files_text(run_dir: Path) -> str:
    return "\n".join(p.read_bytes().decode("utf-8", "replace") for p in run_dir.rglob("*") if p.is_file())


# -- the command line -----------------------------------------------------------------------

class CommandLineTests(unittest.TestCase):
    def test_argv_for_a_first_run(self):
        sb = Sandbox(self, git=False)
        run_dir = sb.dir / "run"
        spec = spec_for(sb, real_entry(), add_dirs=["D:\\extra"])
        argv, transport, prompt_arg = runner.plan_command(spec, ["codex.exe"], "the prompt", run_dir)
        self.assertEqual((transport, prompt_arg), ("stdin", None))
        self.assertEqual(argv, ["codex.exe", "exec", "--json", "--strict-config", "--color", "never",
                                "--skip-git-repo-check", "-C", str(sb.ws), "-m", "gpt-6.3-astra",
                                "-c", 'windows.sandbox="mxc"', "-c", "model_reasoning_effort=xhigh",
                                "--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true",
                                "--add-dir", "D:\\extra", "-o", str(run_dir / "last_message.md"), "-"])

    def test_resume_comes_after_every_option(self):
        """exec reads its options from the root option set; resume takes no -C, --sandbox or --add-dir."""
        sb = Sandbox(self, git=False)
        spec = spec_for(sb, real_entry(), add_dirs=["D:\\extra"], conversation_id="thread-1")
        argv, _, _ = runner.plan_command(spec, ["codex.exe"], "x", sb.dir / "run")
        self.assertEqual(argv[-3:], ["resume", "thread-1", "-"])
        self.assertTrue(all(not a.startswith("-") or a == "-" for a in argv[argv.index("resume"):]))

    def test_a_long_prompt_stays_off_the_command_line(self):
        sb = Sandbox(self, git=False)
        argv, transport, _ = runner.plan_command(spec_for(sb, real_entry()), ["codex.exe"], "x" * 60_000, sb.dir / "r")
        self.assertEqual(transport, "stdin")
        self.assertNotIn("x" * 100, " ".join(argv))

    def test_no_effort_means_no_effort_flag(self):
        sb = Sandbox(self, git=False)
        argv, _, _ = runner.plan_command(spec_for(sb, real_entry(), effort=None), ["codex.exe"], "x", sb.dir / "r")
        self.assertFalse(any(a.startswith("model_reasoning_effort") for a in argv))


class ProfileAllowListTests(unittest.TestCase):
    def test_refused_flags(self):
        for args in (["--sandbox", "danger-full-access"],
                     ["--dangerously-bypass-approvals-and-sandbox"],
                     ["--sandbox", "workspace-write", "--approve-for-me"],
                     ["--sandbox", "workspace-write", "-c", "approval_policy=never"],
                     # no automatic approval reviewer (the user's decision, 0.7.0)
                     ["--sandbox", "workspace-write", "-c", "approvals_reviewer=auto_review"],
                     ["--sandbox", "workspace-write", "-c", "model=gpt-5.5"],
                     ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=yes"],
                     # the Windows sandbox is xagent's own choice, not a profile's (0.12.0, D200)
                     ["--sandbox", "workspace-write", "-c", 'windows.sandbox="mxc"'],
                     ["--sandbox", "workspace-write", "-c", "windows.sandbox=elevated"],
                     ["--sandbox", "workspace-write", "--ignore-user-config"],
                     ["--sandbox", "workspace-write", "-p", "fast"],
                     ["--sandbox"],
                     ["-c", "sandbox_workspace_write.network_access=false"]):    # no sandbox mode
            with self.subTest(args=args):
                self.assertIsNotNone(CodexDriver.check_profile_args(args))

    def test_allowed_flags(self):
        for args in (["--sandbox", "read-only"], ["-s", "workspace-write"],
                     ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]):
            with self.subTest(args=args):
                self.assertIsNone(CodexDriver.check_profile_args(args))


class RegistryEntryTests(unittest.TestCase):
    """The user's Stage 2 decisions, as the shipped registry records them."""

    def test_shipped_entry(self):
        cfg = real_entry()
        config.validate_agent("codex", cfg)
        self.assertEqual((cfg["driver"], cfg["provider"]), ("codex", "OpenAI"))
        self.assertEqual((cfg["default_model"], cfg["default_effort"]), ("gpt-6.3-astra", "xhigh"))
        self.assertIn("max", cfg["efforts"]["gpt-6.2-sol"])
        self.assertNotIn("persistent", cfg["efforts"]["gpt-6.3-astra"])   # a 24-hour budget; see notes
        # The trusted native executable, not the codex-lab launcher; its own CODEX_HOME.
        self.assertTrue(cfg["executable"].endswith("\\Programs\\OpenAI\\Codex\\bin\\codex.exe"))
        self.assertEqual(cfg["environment"], {"CODEX_HOME": "%USERPROFILE%\\.codex-cli"})
        for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL"):
            self.assertIn(name, cfg["environment_remove"])
        # Network parity (0.7.0, D89): terminal network in develop, as Claude has (Stage 2-3: false).
        self.assertEqual(cfg["access_profiles"]["develop"],
                         ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"])
        self.assertEqual(cfg["access_profiles"]["read-only"], ["--sandbox", "read-only"])
        self.assertEqual(cfg["validated_cli_versions"], ["0.178.0"])
        # codex exec has no timeout of its own: a grace period would only let the turn overrun
        # --timeout (Stage 3, L6c: stopped at 45 + 30 s), so xagent stops it at --timeout.
        self.assertEqual(cfg["kill_grace_s"], 0)


# -- the event stream ----------------------------------------------------------------------

def stream(*objs) -> str:
    return "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in objs)


def ctx(sb: Sandbox, **kw) -> "base.ReadContext":
    values = dict(options={}, requested_model="gpt-6.3-astra", requested_effort="xhigh", conversation_id=None,
                  before={"sign_in": "chatgpt"}, run_dir=sb.dir, returncode=0, timed_out=False)
    values.update(kw)
    return base.ReadContext(**values)


class StreamReadingTests(unittest.TestCase):
    def test_shell_wrappers_are_unwrapped(self):
        for command, inner in (
                ('"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command \'Get-ChildItem\'', "Get-ChildItem"),
                ('C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe -NoProfile -Command "git status"',
                 "git status"),
                ("bash -lc 'ls -la'", "ls -la"),
                ("cmd.exe /c dir", "dir"),
                ("git commit -m x", "git commit -m x")):
            with self.subTest(command=command):
                self.assertEqual(events.inner_command(command), inner)

    def test_lines_split_at_newline_only(self):
        """A message may hold U+2028 and other characters that str.splitlines() would split at."""
        text = stream({"type": "thread.started", "thread_id": "t"},
                      {"type": "item.completed", "item": {"id": "i", "type": "agent_message", "text": "a\u2028b\x1cc"}})
        parsed, unparsed, _ = events.parse_lines(text, ["t1", "t2"])
        self.assertEqual((len(parsed), unparsed), (2, 0))
        self.assertEqual(parsed[1][1], "t2")

    def test_declined_action_stays_visible_after_success(self):
        sb = Sandbox(self, git=False)
        text = stream({"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"},
                      {"type": "item.completed", "item": {"id": "1", "type": "command_execution",
                                                          "command": "git push", "status": "declined",
                                                          "aggregated_output": "", "exit_code": None}},
                      {"type": "item.completed", "item": {"id": "2", "type": "agent_message", "text": "All done."}},
                      {"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}})
        r = CodexDriver().read_output(text, ctx(sb))
        self.assertEqual((r.status, r.response), (base.SUCCESS, "All done."))
        self.assertEqual(r.denied_actions, ["command: git push"])
        self.assertEqual([(l["kind"], l["basis"]) for l in r.limitations], [("permission", "event_stream")])

    def test_usage_is_the_last_cumulative_total_not_a_sum(self):
        """codex exec reports the thread's cumulative usage (Stage 3, L4), so the last
        turn.completed is the total; adding the turns would count the first one twice."""
        sb = Sandbox(self, git=False)
        u1 = {"input_tokens": 100, "cached_input_tokens": 40, "cache_write_input_tokens": 0, "output_tokens": 20,
              "reasoning_output_tokens": 5}
        u2 = {k: 2 * v for k, v in u1.items()}
        text = stream({"type": "thread.started", "thread_id": "t"},
                      {"type": "turn.started"}, {"type": "turn.completed", "usage": u1},
                      {"type": "turn.started"}, {"type": "turn.completed", "usage": u2})
        r = CodexDriver().read_output(text, ctx(sb))
        self.assertEqual(r.usage["input_tokens"], 200)
        self.assertEqual(r.usage["total_tokens"], 240)
        self.assertEqual((r.usage_scope, r.num_turns), ("conversation", 2))
        self.assertIn("cumulative", r.extra["codex"]["usage_basis"])
        self.assertIn("computed by xagent", r.extra["codex"]["usage_basis"])

    def test_turn_without_end_is_interrupted(self):
        sb = Sandbox(self, git=False)
        text = stream({"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"})
        r = CodexDriver().read_output(text, ctx(sb, timed_out=True, returncode=None))
        self.assertEqual((r.parsed, r.status, r.agent_status), (True, base.INTERRUPTED, "no turn end"))
        self.assertIsNone(r.usage)

    def test_nothing_readable(self):
        sb = Sandbox(self, git=False)
        r = CodexDriver().read_output("", ctx(sb))
        self.assertFalse(r.parsed)
        self.assertFalse(r.evidence_checked)
        self.assertIn("could not be read", r.evidence_gap)

    def test_sign_in_lines(self):
        for text, mode in (("Logged in using ChatGPT\n", "chatgpt"),
                           ("API key configured - sk-***x\nnotice\n", "api_key"),
                           ("Not logged in\n", "not_signed_in"),
                           ("Logged in using access token\n", "other"),
                           ("Error loading configuration: C:\\x\\config.toml:3:1: bad\n", "config_error"),
                           ("Error checking login status: x\n", "unknown")):
            with self.subTest(text=text):
                self.assertEqual(codex_mod.classify_sign_in(text), mode)

    def test_error_line_skips_the_notices(self):
        text = "Reading prompt from stdin...\nError loading config.toml: bad\n"
        self.assertEqual(CodexDriver().error_line(text), "Error loading config.toml: bad")
        self.assertEqual(base.Driver().error_line(text), "Reading prompt from stdin...")

    def test_stderr_notices_are_left_out(self):
        notices = ("Reading prompt from stdin...\n"
                   "WARNING: This thread is configured to ask a human for approval. `codex exec` runs ...\n"
                   "- To review requests yourself, run this turn from the TUI.\n"
                   "- To change the thread's saved reviewer, update it.\n"
                   "- To disable approval prompts, set it.\n")
        self.assertEqual(CodexDriver().stderr_findings(notices), ([], []))
        limits, warns = CodexDriver().stderr_findings(notices + "ERROR codex_core: something odd\n")
        self.assertEqual(limits, [])
        self.assertIn("something odd", warns[0])


# -- runs through the fake Codex CLI ---------------------------------------------------------

class CodexRunTests(unittest.TestCase):
    def sb(self, **kw) -> Sandbox:
        return Sandbox(self, codex=True, **kw)

    def test_success(self):
        sb = self.sb()
        r = sb.run_codex()
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["agent"], d["driver"], d["model"], d["effort"], d["transport"]),
                         ("success", "codex", "codex", "gpt-6.3-astra", "xhigh", "stdin"))
        self.assertEqual(d["agent_status"], "turn.completed")
        self.assertEqual(d["task_status"], "completed")
        self.assertEqual(d["usage"]["total_tokens"], 1500)
        self.assertEqual(d["conversation_usage"], d["usage"])      # a new thread: its totals are this run's
        c = d["codex"]
        self.assertEqual(c["thread_id"], d["conversation_id"])
        self.assertEqual((c["sign_in"], c["model_check"]["status"]), ("chatgpt", "no_reroute_reported"))
        self.assertEqual((c["effort"]["requested"], c["effort"]["effective"]), ("xhigh", None))
        self.assertTrue(c["last_message_file"]["matches_stream"])
        self.assertEqual(d["transcript"]["scope"], "main agent only")
        self.assertEqual(d["versions"]["agent_cli"], "codex-cli 0.178.0")
        self.assertEqual(d["compatibility"]["status"], "validated")
        self.assertFalse(any("wrote to stderr" in w for w in d["warnings"]), d["warnings"])
        run_dir = sb.run_dir(r)
        stdout_lines = (run_dir / "stdout.raw").read_text(encoding="utf-8").splitlines()
        times = (run_dir / "stdout.times.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(times), len(stdout_lines))
        self.assertIn("Reading prompt from stdin", (run_dir / "stderr.txt").read_text(encoding="utf-8"))
        fake = sb.fake_argv()
        self.assertEqual(fake["argv"][-1], "-")
        self.assertEqual(fake["stdin"], (run_dir / "prompt.md").read_text(encoding="utf-8"))
        self.assertEqual(Path(fake["cwd"]).resolve(), sb.ws.resolve())

    def test_prompt_reaches_the_cli_unchanged_through_stdin(self):
        sb = self.sb()
        brief = ('Quotes "double" and \'single\', back\\slash, C:\\path\\x\n/plan this\n@file.md\n!rm -rf\n'
                 '- a line like a flag\n\u4e2d\u6587 \u2713 \U0001F600 caf\u00e9\n')
        r = sb.run_codex(brief, "--no-charter", scenario="echo")
        self.assertEqual(r.code, 0, r.stdout)
        sent = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        self.assertEqual(sb.fake_argv()["stdin"], sent)
        self.assertEqual(r.data["response"], sent)
        self.assertNotIn("/plan this", " ".join(sb.fake_argv()["argv"]))

    def test_dry_run(self):
        sb = self.sb()
        r = sb.run_codex("Do it.", "--dry-run", "--model", "gpt-6.2-sol", "--effort", "max")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual((r.data["transport"], r.data["effort"], r.data["argv"][-1]), ("stdin", "max", "-"))
        self.assertIn("model_reasoning_effort=max", r.data["argv"])
        self.assertEqual(r.data["environment"]["set"], {"CODEX_HOME": str(sb.codex_home)})
        self.assertFalse(sb.argv_out.exists())

    # model and effort selection ------------------------------------------------------------

    def test_explicit_model_and_effort(self):
        sb = self.sb()
        r = sb.run_codex("Do it.", "--model", "gpt-6.2-sol", "--effort", "max")
        self.assertEqual(r.code, 0, r.stdout)
        parsed = sb.fake_argv()["parsed"]
        self.assertEqual(parsed["-m"], "gpt-6.2-sol")
        self.assertIn("model_reasoning_effort=max", parsed["-c"])
        self.assertEqual((r.data["model"], r.data["effort"]), ("gpt-6.2-sol", "max"))
        entry = json.loads((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(entry["effort"], "max")

    def test_unsupported_choices_are_refused_before_any_run(self):
        sb = self.sb()
        for extra, fragment in ((["--model", "gpt-5.5", "--effort", "max"], "not allowed for model 'gpt-5.5'"),
                                (["--effort", "persistent"], "not allowed"),
                                (["--model", "gpt-9-imaginary"], "not allowed for codex")):
            with self.subTest(extra=extra):
                r = sb.run_codex("Do it.", *extra)
                self.assertEqual(r.code, 3, r.stdout)
                self.assertIn(fragment, r.data["error"]["message"])
        self.assertFalse(sb.argv_out.exists())          # the CLI never started
        self.assertFalse((sb.home / "runs.jsonl").exists())

    def test_default_effort_with_another_model(self):
        sb = self.sb()
        r = sb.run_codex("Do it.", "--model", "gpt-5.5")   # gpt-5.5 supports xhigh
        self.assertEqual(r.code, 0, r.stdout)
        self.assertIn("model_reasoning_effort=xhigh", sb.fake_argv()["parsed"]["-c"])

    def test_unavailable_model_fails_without_substitution(self):
        sb = self.sb()
        r = sb.run_codex("Do it.", "--model", "gpt-6.2-sol", scenario="model_unavailable")
        self.assertEqual(r.code, 6, r.stdout)
        self.assertEqual((r.data["error"]["kind"], r.data["error"]["suspected_cause"]), ("agent_cli_error", "model"))
        self.assertIn("not supported", r.data["error"]["message"])
        self.assertEqual(sb.fake_argv()["parsed"]["-m"], "gpt-6.2-sol")
        self.assertEqual(r.data["model"], "gpt-6.2-sol")

    def test_rerouted_model_is_a_limitation(self):
        sb = self.sb()
        r = sb.run_codex(scenario="rerouted")
        self.assertEqual(r.code, 10, r.stdout)
        kinds = [l["kind"] for l in r.data["limitations"]]
        self.assertIn("model_mismatch", kinds)
        check = r.data["codex"]["model_check"]
        self.assertEqual((check["status"], check["rerouted_to"]), ("rerouted", "gpt-6.2-sol"))

    # declined and failed actions -----------------------------------------------------------

    def test_declined_command_stays_visible_although_the_turn_succeeds(self):
        sb = self.sb()
        r = sb.run_codex(scenario="declined")
        self.assertEqual(r.code, 10, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["task_status"]), ("success_with_limitations", "completed"))
        self.assertTrue(any(l["kind"] == "permission" and l["basis"] == "event_stream" and "git commit" in l["detail"]
                            for l in d["limitations"]), d["limitations"])
        self.assertTrue(any("reported no requirement" in w for w in d["warnings"]))
        self.assertEqual(d["response"].split("\n")[0], "Work finished.")   # the final message, not the commentary

    def test_declined_command_with_a_requirement_needs_input(self):
        sb = self.sb()
        r = sb.run_codex(scenario="declined_with_requirement")
        self.assertEqual(r.code, 11, r.stdout)
        self.assertEqual([q["severity"] for q in r.data["requirements"]], ["blocking"])
        self.assertTrue(any(l["kind"] == "permission" for l in r.data["limitations"]))

    def test_sandbox_refusal_and_ordinary_failure(self):
        sb = self.sb()
        r = sb.run_codex(scenario="sandbox_blocked")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertTrue(any(l["kind"] == "permission" and "denied" in l["evidence"] for l in r.data["limitations"]))
        r = sb.run_codex(scenario="ordinary_failure")
        self.assertEqual(r.code, 0, r.stdout)       # a failing test run is ordinary work, not a limitation
        self.assertEqual(r.data["transcript"]["tool_errors"], 1)

    def test_failed_file_change(self):
        sb = self.sb()
        r = sb.run_codex(scenario="patch_failed")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertIn("change_failed", [l["kind"] for l in r.data["limitations"]])

    def test_failed_mcp_call_with_a_denial(self):
        sb = self.sb()
        r = sb.run_codex(scenario="mcp_denied")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertTrue(any(l["kind"] == "permission" and "MCP" in l["detail"] for l in r.data["limitations"]))

    # failures, partial and malformed output --------------------------------------------------

    def test_turn_failed(self):
        sb = self.sb()
        r = sb.run_codex(scenario="turn_failed")
        self.assertEqual(r.code, 6, r.stdout)
        e = r.data["error"]
        self.assertEqual((e["kind"], e["suspected_cause"], e["retryable"]), ("agent_cli_error", "quota", True))
        self.assertIn("usage limit", e["message"])
        self.assertEqual(r.data["agent_status"], "turn.failed")

    def test_timeout_keeps_partial_events(self):
        sb = self.sb()
        r = sb.run_codex("Do it.", "--timeout", "1", scenario="partial_then_hang", timeout=90)
        self.assertEqual(r.code, 5, r.stdout)
        self.assertIn("plus 1 s grace", r.data["error"]["message"])   # the test registry's grace
        pid = int(sb.pid_file.read_text(encoding="utf-8").split()[0])
        self.addCleanup(force_kill, pid)
        self.assertEqual(r.data["error"]["kind"], "timeout")
        self.assertEqual(r.data["agent_status"], "no turn end")
        self.assertEqual(r.data["codex"]["turns"][0]["status"], "incomplete")
        raw = (sb.run_dir(r) / "stdout.raw").read_text(encoding="utf-8")
        self.assertIn('"item.started"', raw)
        self.assertTrue(wait_until(lambda: not pid_alive(pid), timeout=10), "the fake CLI was not stopped")

    def test_timeout_without_grace_stops_at_the_timeout(self):
        sb = Sandbox(self, codex=True, codex_overrides={"kill_grace_s": 0})
        r = sb.run_codex("Do it.", "--timeout", "2", scenario="partial_then_hang", timeout=90)
        self.assertEqual(r.code, 5, r.stdout)
        pid = int(sb.pid_file.read_text(encoding="utf-8").split()[0])
        self.addCleanup(force_kill, pid)
        self.assertEqual(r.data["error"]["kind"], "timeout")
        self.assertNotIn("grace", r.data["error"]["message"])
        self.assertLess(r.data["timing"]["wall_s"], 2 + 15)
        self.assertTrue(wait_until(lambda: not pid_alive(pid), timeout=10), "the fake CLI was not stopped")

    def test_cli_dies_mid_turn(self):
        sb = self.sb()
        r = sb.run_codex(scenario="turn_incomplete")
        self.assertEqual(r.code, 6, r.stdout)
        self.assertEqual(r.data["agent_status"], "no turn end")
        self.assertIn("panicked", r.data["error"]["stderr_tail"])

    def test_malformed_lines_are_counted(self):
        sb = self.sb()
        r = sb.run_codex(scenario="malformed")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("2 stdout line(s) were not events" in w for w in r.data["warnings"]), r.data["warnings"])

    def test_unreadable_output(self):
        sb = self.sb()
        r = sb.run_codex(scenario="garbage")
        self.assertEqual(r.code, 7, r.stdout)
        self.assertIn("JSONL event stream", r.data["error"]["message"])

    def test_configuration_error(self):
        sb = self.sb()
        r = sb.run_codex(scenario="config_error")
        self.assertEqual(r.code, 6, r.stdout)
        self.assertIn("unknown field", r.data["error"]["message"])

    def test_unknown_event_types_are_reported(self):
        sb = self.sb()
        r = sb.run_codex(scenario="unknown_types")
        self.assertEqual(r.code, 0, r.stdout)
        warning = next(w for w in r.data["warnings"] if "does not know" in w)
        self.assertIn("thread.compacted", warning)
        self.assertIn("item plan_update", warning)

    def test_no_final_message(self):
        sb = self.sb()
        r = sb.run_codex(scenario="no_message")
        self.assertEqual(r.code, 13, r.stdout)
        self.assertIn("empty_response", [l["kind"] for l in r.data["limitations"]])

    def test_last_message_file_mismatch(self):
        sb = self.sb()
        r = sb.run_codex(scenario="last_message_mismatch")
        self.assertTrue(any("last-message file differs" in w for w in r.data["warnings"]))

    def test_cli_warnings_and_transient_errors(self):
        sb = self.sb()
        r = sb.run_codex(scenario="warning_item")
        self.assertTrue(any(w.startswith("Codex warning: Under-development") for w in r.data["warnings"]))
        r = sb.run_codex(scenario="transient_error")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("Reconnecting" in w for w in r.data["warnings"]))

    # observability ----------------------------------------------------------------------------

    def test_subagents_as_the_stream_shows_them(self):
        sb = self.sb()
        r = sb.run_codex(scenario="subagents")
        self.assertEqual(r.code, 0, r.stdout)
        c = r.data["codex"]
        subs = {s["thread_id"]: s for s in c["subagents"]}
        self.assertEqual(set(subs), {"sub-1", "sub-2"})
        self.assertEqual(subs["sub-1"]["parent_thread_id"], c["thread_id"])
        self.assertEqual([s["status"] for s in subs["sub-1"]["states"]], ["pending_init", "completed"])
        self.assertEqual(subs["sub-1"]["last_message"], "Found 3 issues.")
        self.assertEqual(subs["sub-2"]["last_status"], "errored")
        self.assertTrue(subs["sub-2"]["last_status_final"])
        self.assertEqual(subs["sub-1"]["spawn_prompt"], "Review the tests.")
        self.assertIsNone(subs["sub-1"]["model"])                       # not in the stream: never inferred
        self.assertIn("model", subs["sub-1"]["unavailable"])
        self.assertEqual(c["subagent_activity"]["counts"], {"interacted": 1, "completed": 1})
        self.assertTrue(subs["sub-1"]["first_seen_at"])                 # xagent's arrival time
        # The subagent's file is not in the main stream: its origin is unknown, not unattributed.
        self.assertTrue(any("subagent(s) worked in this run" in w for w in r.data["warnings"]))
        # Their tokens are not in the main thread's usage (Stage 3, L5); since 0.10.0 they are read
        # from CODEX_HOME into token_accounting.subagents, and the warning says where to find them.
        self.assertTrue(any("subagents' usage is read from CODEX_HOME" in w for w in r.data["warnings"]))
        subagent_usage = r.data["token_accounting"]["subagents"]
        self.assertEqual(subagent_usage["status"], "complete")
        self.assertEqual(subagent_usage["counted"], 2)
        self.assertFalse(r.data["workspace_changes"]["attribution"]["transcript_checked"])

    def test_web_search_and_todo_list(self):
        sb = self.sb()
        r = sb.run_codex(scenario="research")
        self.assertEqual(r.data["transcript"]["web_searches"], 1)
        self.assertEqual(r.data["codex"]["todo_list"][0], {"text": "read docs", "completed": True})

    # workspace evidence ---------------------------------------------------------------------------

    def test_file_change_is_attributed_to_the_agent(self):
        sb = self.sb()
        r = sb.run_codex(scenario="edit_file")
        self.assertEqual(r.code, 0, r.stdout)
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual(attribution["path_basis"].get("feature.py"), "file_edit")
        self.assertEqual(attribution["agent_paths"], ["feature.py"])

    def test_codex_configuration_folder_is_reserved(self):
        sb = self.sb()
        r = sb.run_codex(scenario="edit_infra")
        governance = [l for l in r.data["limitations"] if l["kind"] == "governance"]
        self.assertTrue(any("agent configuration" in l["detail"] and l["attribution"] == "agent" for l in governance),
                        r.data["limitations"])

    def test_handover_is_not_a_requirement(self):
        sb = self.sb()
        r = sb.run_codex(scenario="handover")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual((len(r.data["handovers"]), r.data["requirements"]), (1, []))

    # continuation ------------------------------------------------------------------------------------

    def test_continue_resumes_the_thread_with_the_same_model_and_effort(self):
        sb = self.sb()
        first = sb.run_codex("Start.", "--model", "gpt-6.2-sol", "--effort", "high")
        self.assertEqual(first.code, 0, first.stdout)
        thread = first.data["conversation_id"]
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Go on.", "b2.md")),
                      scenario="resume")
        self.assertEqual(r.code, 0, r.stdout)
        fake = sb.fake_argv()
        self.assertEqual(fake["parsed"]["resume"], thread)
        argv = fake["argv"]
        self.assertEqual(argv[-3:], ["resume", thread, "-"])
        self.assertEqual((fake["parsed"]["-m"], r.data["effort"]), ("gpt-6.2-sol", "high"))
        self.assertIn("model_reasoning_effort=high", fake["parsed"]["-c"])
        self.assertEqual((r.data["conversation_id"], r.data["parent_run_id"]), (thread, first.data["run_id"]))
        self.assertIn(thread, r.data["response"])
        self.assertTrue(fake["stdin"].startswith("(Follow-up message from Claude."))
        # codex exec reports the thread's totals (3000 in the fake); the run's own is the difference
        self.assertEqual(r.data["conversation_usage"]["total_tokens"], 3000)
        self.assertEqual(r.data["usage"]["total_tokens"], 1500)
        self.assertEqual(r.data["usage"]["input_tokens"], 1200)

    def test_usage_after_a_run_without_usage_is_flagged(self):
        """Stage 3, L6c: a turn stopped by the timeout reports no usage, yet its tokens are in the
        thread's totals, so the next run's difference may include them: xagent says so."""
        sb = self.sb()
        first = sb.run_codex("Start.")
        stopped = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "b2.md")),
                            "--timeout", "1", scenario="partial_then_hang", timeout=90)
        self.assertEqual(stopped.data["error"]["kind"], "timeout")
        pid = int(sb.pid_file.read_text(encoding="utf-8").split()[0])
        self.addCleanup(force_kill, pid)
        self.assertIsNone(stopped.data["usage"])
        r = sb.xagent("continue", stopped.data["run_id"], "--brief-file", str(sb.brief("Go on.", "b3.md")),
                      scenario="resume")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["usage"]["total_tokens"], 1500)
        flagged = [w for w in r.data["warnings"] if "recorded no usage" in w]
        self.assertEqual(len(flagged), 1, r.data["warnings"])
        self.assertIn(stopped.data["run_id"], flagged[0])
        self.assertIn(first.data["run_id"], flagged[0])

    def test_retry_of_a_failed_turn_resumes_the_conversation(self):
        sb = self.sb()
        first = sb.run_codex(scenario="turn_failed")
        self.assertTrue(first.data["error"]["retryable"])
        r = sb.xagent("retry", first.data["run_id"], scenario="resume")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(sb.fake_argv()["parsed"]["resume"], first.data["conversation_id"])
        self.assertEqual(r.data["purpose"], "retry")
        # No earlier run of the thread recorded usage, so this run's own share is unknown, not the totals.
        self.assertIsNone(r.data["usage"])
        self.assertEqual(r.data["conversation_usage"]["total_tokens"], 3000)
        self.assertTrue(any("own usage is unknown" in w for w in r.data["warnings"]), r.data["warnings"])

    # sign-in and environment isolation ---------------------------------------------------------------

    def test_api_key_variables_are_removed_and_codex_home_is_set(self):
        sb = self.sb()
        names = ["OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL", "CODEX_HOME"]
        r = sb.run_codex(env_extra={"OPENAI_API_KEY": SECRET, "CODEX_API_KEY": SECRET, "CODEX_ACCESS_TOKEN": SECRET,
                                    "OPENAI_BASE_URL": "https://example.invalid", "CODEX_HOME": "C:\\wrong",
                                    "FAKE_CODEX_ENV_PROBE": ",".join(names)})
        self.assertEqual(r.code, 0, r.stdout)
        env = sb.fake_argv()["env"]
        self.assertEqual({n: env[n] for n in names[:4]}, dict.fromkeys(names[:4]))
        self.assertEqual(env["CODEX_HOME"], str(sb.codex_home))
        invocation = json.loads((sb.run_dir(r) / "invocation.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(invocation["environment"]["removed"]), sorted(names[:4]))
        self.assertNotIn(SECRET, run_files_text(sb.run_dir(r)))
        self.assertNotIn(SECRET, r.stdout)

    def test_api_key_sign_in_is_refused_before_the_run(self):
        sb = self.sb()
        r = sb.run_codex(env_extra={"FAKE_CODEX_LOGIN": "api_key"})
        self.assertEqual(r.code, 3, r.stdout)
        self.assertEqual((r.data["error"]["kind"], r.data["error"]["suspected_cause"]), ("policy_refused", "auth"))
        self.assertFalse(sb.argv_out.exists())                          # exec never started
        # Changed in 0.12.0 (D168): refused before dispatch, so no run folder; the refusal record is minimal.
        self.assertIs(r.data["dispatched"], False)
        self.assertNotIn("run_dir", r.data)
        refusals = sb.home / "compat" / "refusals.jsonl"
        self.assertNotIn("SECRETTAIL", r.stdout + r.stderr + refusals.read_text(encoding="utf-8"))

    def test_not_signed_in_and_unknown_sign_in(self):
        sb = self.sb()
        # 0.12.0 (D168): refused before dispatch; an unrecognised answer cannot verify the sign-in (cli_unverified),
        # a recognised one that is not ChatGPT is refused as before (agent_cli_error).
        for login, fragment, kind in (("none", "not signed in", "agent_cli_error"),
                                      ("token", "could not confirm", "agent_cli_error"),
                                      ("garbage", "could not confirm", "cli_unverified")):
            with self.subTest(login=login):
                r = sb.run_codex(env_extra={"FAKE_CODEX_LOGIN": login})
                self.assertEqual(r.code, 6, r.stdout)
                self.assertEqual(r.data["error"]["kind"], kind)
                self.assertEqual(r.data["error"]["suspected_cause"], "auth")
                self.assertIn(fragment, r.data["error"]["message"])
                self.assertIs(r.data["dispatched"], False)
        self.assertFalse(sb.argv_out.exists())

    def test_doctor(self):
        efforts = {"gpt-6.3-astra": ["low", "high", "xhigh"], "gpt-5.5": ["low", "xhigh"]}
        sb = Sandbox(self, codex=True, codex_overrides={"models": list(efforts), "efforts": efforts})
        r = sb.xagent("doctor", "codex")
        self.assertEqual(r.code, 0, r.stdout)
        health = r.data["agents"]["codex"]["sign_in_and_models"]
        self.assertEqual((health["sign_in"], health["catalog_mismatches"]), ("chatgpt", []))
        sb2 = Sandbox(self, codex=True, codex_overrides={"models": ["gpt-5.5"], "default_model": "gpt-5.5",
                                                         "efforts": {"gpt-5.5": ["max", "xhigh"]}})
        r = sb2.xagent("doctor", "codex")
        self.assertEqual(r.code, 1, r.stdout)
        self.assertIn("gpt-5.5: effort max not supported", r.data["agents"]["codex"]["sign_in_and_models"]
                      ["catalog_mismatches"][0])

    # process cleanup ---------------------------------------------------------------------------------

    def test_leftover_process_is_ended(self):
        sb = self.sb()
        unrelated = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(unrelated.wait, timeout=30)   # cleanups run last-in, first-out
        self.addCleanup(unrelated.kill)
        r = sb.run_codex(scenario="leave_child")
        self.assertEqual(r.code, 0, r.stdout)
        child_pid = int(sb.pid_file.read_text(encoding="utf-8").split()[1])
        self.addCleanup(force_kill, child_pid)
        self.assertEqual([(p["pid"], p["action"]) for p in r.data["leftover_processes"]], [(child_pid, "ended")])
        self.assertTrue(wait_until(lambda: not pid_alive(child_pid), timeout=10), "leftover not ended")
        self.assertTrue(pid_alive(unrelated.pid), "an unrelated process was ended")

    def test_neon_is_unaffected_by_a_codex_entry(self):
        sb = self.sb()
        r = sb.run()
        self.assertEqual(r.code, 0, r.stdout)
        self.assertNotIn("codex", r.data)
        self.assertIsNone(r.data["effort"])


if __name__ == "__main__":
    unittest.main()
