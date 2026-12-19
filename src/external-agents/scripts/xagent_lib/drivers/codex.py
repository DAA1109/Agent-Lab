"""Driver for the OpenAI Codex CLI (`codex exec`), built in Stage 2 (2026-12-17) from Codex CLI
0.178.0's local help and its source at tag rust-v0.178.0, and validated live in Stage 3
(2026-12-17). What still rests on the source rather than on observation is marked SOURCE or
ASSUMED below.

xagent starts the trusted native executable directly, with the scoped CODEX_HOME and without
API-key variables (the registry's environment and environment_remove). The prompt goes
through stdin ("-"). Every option comes before "resume <thread id>", because exec reads its
options from the root option set and resume does not accept -C, --sandbox or --add-dir
(SOURCE). The stream reading is in codex_events.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from ..common import XagentError, allowed_efforts, first_line
from ..tokens import UsageSemantics
from .base import (FAILED, INTERRUPTED, SUCCESS, AgentReport, Driver, Invocation, ReadContext, RequestContext,
                   SubagentContext)
from .codex_events import MAX_SAMPLES, read_stream


VERSION_TIMEOUT_S = 20
LOGIN_TIMEOUT_S = 30
CATALOG_TIMEOUT_S = 30
STREAM_SOURCE = "codex exec --json event stream"

# `codex login status` (SOURCE: cli/src/login.rs), written to stderr. Classified by exact line
# only, and never recorded: the API-key line shows part of the key.
SIGN_IN_LINES = (
    (re.compile(r"^Logged in using ChatGPT\s*$"), "chatgpt"),
    (re.compile(r"^API key configured\b"), "api_key"),
    (re.compile(r"^Logged in using an API key\b"), "api_key"),
    (re.compile(r"^Not logged in\s*$"), "not_signed_in"),
    (re.compile(r"^Logged in using\b"), "other"),
)
# Notices that codex exec writes to stderr on every run (SOURCE): kept in stderr.txt, not reported.
STDERR_NOTICES = (
    re.compile(r"^Reading prompt from stdin\.\.\.\s*$"),
    re.compile(r"^WARNING: This thread is configured to ask a human for approval\b"),
    re.compile(r"^- To review requests yourself, run this turn from the TUI\b"),
    re.compile(r"^- To change the thread's saved reviewer\b"),
    re.compile(r"^- To disable approval prompts\b"),
)
NETWORK_KEY = "sandbox_workspace_write.network_access"


def classify_sign_in(text: str) -> str:
    for line in text.splitlines():
        for pattern, mode in SIGN_IN_LINES:
            if pattern.match(line.strip()):
                return mode
    return "unknown"


def codex_home(env: dict[str, str] | None) -> Path:
    """The CODEX_HOME the agent CLI ran with (its environment; xagent's own when None)."""
    environ = env if env is not None else os.environ
    home = environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    return Path(os.path.expandvars(home)).expanduser()


class CodexDriver(Driver):
    """Driver for the OpenAI Codex CLI's non-interactive mode, built against Codex CLI 0.178.0."""

    name = "codex"
    prompt_transport = "stdin"
    # ASSUMED (A5; not observed in Stage 3, where Codex reported known refusals as requirements
    # instead of attempting them): exec refuses an approval request (a declined command, a failed
    # file change) and the agent's turn goes on, so a refusal does not end it silently. A sandbox
    # failure did leave the turn going on (live, L5).
    ends_turn_on_denial = False
    output_description = "a readable JSONL event stream (codex exec --json)"
    supports_effort = True
    # Codex CLI 0.178.0 source, protocol.rs TokenUsage: non_cached_input() = input_tokens -
    # cached_input_tokens; blended_total() = non_cached_input + output_tokens is its "primary count for
    # display", shown with "(+ N cached)" after the input and "(reasoning N)" after the output. Cache
    # writes are not subtracted from input. total_tokens in xagent's record is input + output (D84).
    usage_semantics = UsageSemantics(
        input="input_tokens", output="output_tokens", input_includes_cached=True, cached="cached_input_tokens",
        cache_write="cache_write_input_tokens", reasoning="reasoning_output_tokens", reasoning_in_output=True,
        total="total_tokens",
        basis="Codex CLI 0.178.0 source (protocol.rs TokenUsage): input_tokens includes cached_input_tokens; "
              "non-cached input + output is Codex's own displayed total; reasoning is shown as part of output")
    SANDBOX_MODES = {"read-only", "workspace-write"}   # never danger-full-access
    CONFIG_KEYS = {NETWORK_KEY: {"true", "false"}}

    @classmethod
    def check_profile_args(cls, args: list[str]) -> str | None:
        """Allow-list of the Codex flags an access profile may set: the sandbox mode and the
        sandbox's network switch. Approval bypasses, full access, profiles, ignoring the user's
        configuration or rules, and every other flag are refused."""
        i = 0
        while i < len(args):
            tok = args[i]
            if tok in ("--sandbox", "-s"):
                if i + 1 >= len(args):
                    return f"{tok} needs a value"
                if args[i + 1] not in cls.SANDBOX_MODES:
                    return (f"{tok} {args[i + 1]!r} is not allowed (allowed: "
                            f"{', '.join(sorted(cls.SANDBOX_MODES))})")
                i += 2
                continue
            if tok in ("-c", "--config"):
                if i + 1 >= len(args):
                    return f"{tok} needs a value"
                key, sep, value = args[i + 1].partition("=")
                allowed = cls.CONFIG_KEYS.get(key.strip())
                if not sep or allowed is None:
                    return (f"{tok} {args[i + 1]!r} is not allowed (allowed keys: "
                            f"{', '.join(sorted(cls.CONFIG_KEYS))})")
                if value.strip() not in allowed:
                    return f"{tok} {key.strip()} must be one of: {', '.join(sorted(allowed))}"
                i += 2
                continue
            return (f"flag {tok!r} is not allowed in an access profile (allowed: --sandbox "
                    f"{'|'.join(sorted(cls.SANDBOX_MODES))}, -c {NETWORK_KEY}=true|false)")
        if "--sandbox" not in args and "-s" not in args:
            return "an access profile must set --sandbox (read-only or workspace-write)"
        return None

    def build_command(self, exe: list[str], inv: Invocation, prompt_arg: str | None) -> list[str]:
        argv = [*exe, "exec", "--json", "--strict-config", "--color", "never", "--skip-git-repo-check",
                "-C", str(inv.workspace), "-m", inv.model]
        if inv.effort:
            # A bare TOML-invalid value is taken as a string (SOURCE: -c parsing). xagent checks
            # the model and effort beforehand: Codex would replace an effort the model does not
            # support with another one without saying so (SOURCE: turn_context.rs).
            argv += ["-c", f"model_reasoning_effort={inv.effort}"]
        argv += inv.profile_args
        for directory in inv.add_dirs:
            argv += ["--add-dir", directory]
        argv += ["-o", str(inv.run_dir / "last_message.md")]
        if inv.conversation_id:
            argv += ["resume", inv.conversation_id]
        argv.append("-")   # the prompt comes from stdin
        return argv

    # -- before the run ------------------------------------------------------------------

    def preflight(self, exe: list[str], env: dict[str, str] | None) -> dict:
        """Check, without spending model tokens, that Codex is signed in with ChatGPT (the user's
        subscription) before the run. Refuses an API-key sign-in: it would bill the API.

        forced_login_method = "chatgpt" is not used for this: on a mismatch Codex logs out,
        deleting the saved sign-in (SOURCE: enforce_login_restrictions)."""
        mode, detail = self.sign_in(exe, env)
        if mode == "chatgpt":
            return {"sign_in": "chatgpt"}
        if mode == "api_key":
            raise XagentError("policy_refused", "Codex is signed in with an API key, not with ChatGPT; xagent uses "
                                                "Codex only through the user's ChatGPT sign-in. The user signs "
                                                "in again with: codex-lab login", suspected_cause="auth")
        if mode == "not_signed_in":
            raise XagentError("agent_cli_error", "Codex is not signed in (codex login status). The user signs "
                                                 "in with: codex-lab login", suspected_cause="auth")
        raise XagentError("agent_cli_error", f"could not confirm Codex's sign-in method ({mode}): {detail}",
                          suspected_cause="auth")

    def sign_in(self, exe: list[str], env: dict[str, str] | None) -> tuple[str, str | None]:
        """(mode, detail). mode: chatgpt, api_key, not_signed_in, other, unknown or error.
        The CLI's output is classified and dropped, never stored."""
        try:
            r = subprocess.run([*exe, "login", "status"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=LOGIN_TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return "error", f"'login status' could not be run: {type(exc).__name__}"
        text = (r.stderr + b"\n" + r.stdout).decode("utf-8", errors="replace")
        mode = classify_sign_in(text)
        return mode, (None if mode != "unknown" else f"unexpected 'login status' output (exit code {r.returncode})")

    # -- native subagents (H3) ------------------------------------------------------------

    def read_subagents(self, ctx: SubagentContext) -> dict | None:
        """Spawned threads (and their descendants) from CODEX_HOME's state database and rollouts:
        the exec stream reports the main thread's usage only."""
        from ..readers.codex_threads import read_descendants
        return read_descendants(codex_home(ctx.env), ctx.conversation_id)

    def read_requests(self, ctx: RequestContext) -> dict | None:
        """The main thread's model requests from its rollout (cache diagnostics, 0.11.0); the run's are
        found by time."""
        from ..readers.codex_threads import read_thread_requests
        return read_thread_requests(codex_home(ctx.env), ctx.conversation_id)

    # -- reading the stream --------------------------------------------------------------

    def read_output(self, stdout_text: str, ctx: ReadContext) -> AgentReport:
        reading, unparsed, samples = read_stream(stdout_text, ctx.line_times)
        warnings: list[str] = []
        if unparsed:
            warnings.append(f"{unparsed} stdout line(s) were not events of the Codex stream (samples: "
                            + " | ".join(samples) + ")")
        if reading.unknown_types:
            warnings.append("the Codex stream had event or item types this driver does not know: "
                            + ", ".join(f"{k} x{n}" for k, n in sorted(reading.unknown_types.items()))
                            + " (the CLI's output format may have changed; they are counted, not read)")
        # codex exec reports usage cumulatively over the thread (live finding, Stage 3 L4).
        report = AgentReport(parsed=reading.events > 0, warnings=warnings, usage_scope="conversation")
        report.conversation_id = (reading.thread_ids[0] if reading.thread_ids else None) or ctx.conversation_id
        if ctx.conversation_id and reading.thread_ids and reading.thread_ids[0] != ctx.conversation_id:
            warnings.append(f"Codex resumed thread {reading.thread_ids[0]}, not the requested "
                            f"{ctx.conversation_id}")
        if not report.parsed:
            report.evidence_summary = {"available": False, "source": STREAM_SOURCE,
                                       "reason": "no events could be read", "unparsed_lines": unparsed}
            report.evidence_gap = ("the Codex event stream could not be read, so declined actions, file changes "
                                   "and the model could not be checked")
            report.extra = {"codex": {"sign_in": ctx.before.get("sign_in"), "events": 0}}
            return report

        status, agent_status = reading.status()
        if status == INTERRUPTED and not (ctx.timed_out or ctx.interrupted) and ctx.returncode == 0:
            warnings.append("the Codex stream ended without the end of the turn although the CLI exited normally")
        report.status, report.agent_status = status, agent_status
        last = reading.turns[-1] if reading.turns else None
        messages = last["messages"] if last else []
        if messages:
            report.response = messages[-1]
        elif status == SUCCESS:
            report.response = ""
        if status != SUCCESS:
            report.agent_error = (last or {}).get("error") or (reading.top_errors[-1] if reading.top_errors else None)
        if reading.top_errors and status == SUCCESS:
            warnings.append(f"Codex reported {len(reading.top_errors)} error event(s) during the run (the turn "
                            "still completed): " + " | ".join(e[:200] for e in reading.top_errors[-MAX_SAMPLES:]))

        file_check = self._check_last_message_file(ctx.run_dir / "last_message.md", report, status)
        if file_check.get("warning"):
            warnings.append(file_check.pop("warning"))

        usage, usage_warnings = reading.usage()
        warnings += usage_warnings
        basis = None
        if usage:
            basis = usage.pop("basis")
            usage.pop("turns_counted")
        report.usage = usage
        report.num_turns = len([t for t in reading.turns if not t.get("implicit")])

        actions = reading.actions(final_ok=status == SUCCESS)
        report.limitations = list(actions["limitations"])
        report.denied_actions = actions["declined"]
        reroutes, cli_warnings, cli_errors = reading.error_items()
        warnings += [f"Codex warning: {w}" for w in cli_warnings]
        warnings += [f"Codex reported an error item (the run went on): {e}" for e in cli_errors]
        model_check = self._model_check(ctx.requested_model, reroutes)
        if model_check["status"] == "rerouted":
            latest = reroutes[-1]
            report.limitations.append({
                "kind": "model_mismatch", "basis": "event_stream",
                "detail": (f"Codex reported that the main agent's model was rerouted: {latest['from']} -> "
                           f"{latest['to']}" + (f" ({latest['reason']})" if latest.get("reason") else "")
                           + f"; requested {ctx.requested_model}")})

        subagents = reading.subagent_records()
        report.actions = actions["actions"]
        report.evidence = actions["evidence"]
        # The stream holds the main agent's actions only. With subagents at work, a change it
        # does not name may be theirs, so it is "unknown", not "unattributed".
        report.evidence_checked = not subagents
        if subagents:
            report.evidence_gap = (f"{len(subagents)} Codex subagent(s) worked in this run; their own actions are "
                                   "not in the codex exec stream, so a change the main agent's actions do not name "
                                   "is reported as of unknown origin. usage is the main agent's; the subagents' "
                                   "usage is read from CODEX_HOME (token_accounting.subagents, combined)")
        report.evidence_summary = {
            "available": True, "source": STREAM_SOURCE, "scope": "main agent only",
            "events": reading.events, "events_by_type": dict(reading.by_type),
            "items_by_type": dict(reading.items_by_type), "unparsed_lines": unparsed,
            **actions["summary"],
        }
        report.extra = {"codex": {
            "thread_id": report.conversation_id,
            "sign_in": ctx.before.get("sign_in"),
            "model_check": model_check,
            "effort": {"requested": ctx.requested_effort, "effective": None,
                       "basis": "checked by xagent against the registry before the run; the effective effort "
                                "is not in the codex exec stream (Codex replaces an effort the model does not "
                                "support without saying so)"},
            "usage_basis": basis,
            "turns": [{k: t.get(k) for k in ("status", "started_at", "ended_at", "error")} for t in reading.turns],
            "subagents": subagents,
            "subagent_activity": {"counts": dict(reading.activity),
                                  "note": "codex exec reports this activity without the subagent's id"},
            "todo_list": reading.todo,
            "last_message_file": file_check,
            "times": "when xagent received each line (its own clock); the stream carries no times",
        }}
        return report

    @staticmethod
    def _check_last_message_file(path: Path, report: AgentReport, status: str) -> dict:
        """Codex writes the turn's last message to the -o file at the end of the turn: a
        second record to compare the stream's final message with."""
        if not path.is_file():
            return {"present": False}
        try:
            text = path.read_bytes().decode("utf-8", errors="replace")
        except OSError as exc:
            return {"present": True, "readable": False, "warning": f"the -o last-message file is unreadable: {exc}"}
        check: dict = {"present": True, "chars": len(text)}
        if report.response is None or (report.response == "" and text.strip()):
            if status == SUCCESS and text.strip():
                report.response = text
                check["used_as_response"] = True
                check["warning"] = ("the Codex stream held no final message; the response was taken from the -o "
                                    "last-message file")
            return check
        check["matches_stream"] = text.strip() == report.response.strip()
        if text.strip() and not check["matches_stream"]:
            check["warning"] = ("the -o last-message file differs from the stream's final message; the response "
                                "is the stream's")
        return check

    @staticmethod
    def _model_check(requested: str, reroutes: list[dict]) -> dict:
        if reroutes:
            return {"requested": requested, "status": "rerouted", "rerouted_to": reroutes[-1]["to"],
                    "reroutes": reroutes,
                    "basis": "a 'model rerouted' item in the codex exec stream (main agent)"}
        return {"requested": requested, "status": "no_reroute_reported", "rerouted_to": None,
                "basis": "codex exec reports a server-side model change as a 'model rerouted' item; none came. "
                         "The stream does not name the model that answered, and subagents may use other "
                         "models natively"}

    def error_line(self, stderr_text: str) -> str:
        """The first stderr line that is not one of the notices written on every run."""
        for line in stderr_text.splitlines():
            if line.strip() and not any(p.match(line.strip()) for p in STDERR_NOTICES):
                return line.strip()[:300]
        return ""

    def stderr_findings(self, stderr_text: str) -> tuple[list[dict], list[str]]:
        """The stream is the record of the run; stderr has notices and the CLI's logs. Known
        notices are left out; anything else is a warning (never a limitation by itself)."""
        lines = [ln for ln in stderr_text.splitlines()
                 if ln.strip() and not any(p.match(ln.strip()) for p in STDERR_NOTICES)]
        if not lines:
            return [], []
        return [], ["agent CLI wrote to stderr: " + "\n".join(lines)[-300:]]

    # -- checks without model tokens -------------------------------------------------------

    def version(self, exe: list[str], env: dict[str, str] | None = None) -> tuple[str | None, str | None]:
        try:
            r = subprocess.run([*exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=VERSION_TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, f"agent CLI version check failed: {exc}"
        text = r.stdout.decode("utf-8", errors="replace")
        if r.returncode != 0 or not text.strip():
            return None, f"agent CLI version check returned exit code {r.returncode}"
        return first_line(text, 100), None

    def health(self, exe: list[str], model: str, env: dict[str, str] | None = None,
               cfg: dict | None = None) -> dict:
        """Sign-in method, and the bundled model catalog against the registry's models and efforts."""
        mode, detail = self.sign_in(exe, env)
        out: dict = {"sign_in": mode, "sign_in_ok": mode == "chatgpt"}
        if detail:
            out["detail"] = detail
        catalog, problem = self.catalog(exe, env)
        if catalog is None:
            out.update(ok=False, default_model_listed=False, catalog_detail=problem)
            return out
        out["default_model_listed"] = model in catalog
        mismatches = []
        for name in (cfg or {}).get("models") or [model]:
            if name not in catalog:
                mismatches.append(f"{name}: not in the bundled catalog")
                continue
            for effort in allowed_efforts(cfg or {}, name):
                if effort not in catalog[name]:
                    mismatches.append(f"{name}: effort {effort} not supported (catalog: {', '.join(catalog[name])})")
        out["catalog_mismatches"] = mismatches
        out["catalog_note"] = ("the CLI's bundled catalog; the models open to the account are known only from a "
                               "live run")
        out["ok"] = out["sign_in_ok"] and out["default_model_listed"] and not mismatches
        return out

    def catalog(self, exe: list[str], env: dict[str, str] | None) -> tuple[dict | None, str | None]:
        """{model: [efforts]} from `codex debug models --bundled` (no network, no tokens)."""
        try:
            r = subprocess.run([*exe, "debug", "models", "--bundled"], stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=CATALOG_TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, f"'debug models --bundled' could not be run: {type(exc).__name__}"
        if r.returncode != 0:
            return None, f"'debug models --bundled' exited with code {r.returncode}"
        try:
            data = json.loads(r.stdout.decode("utf-8-sig"))   # the catalog starts with a BOM
        except ValueError as exc:
            return None, f"'debug models --bundled' did not print JSON: {exc}"
        models = data.get("models") if isinstance(data, dict) else data
        out = {}
        for entry in models if isinstance(models, list) else []:
            if isinstance(entry, dict) and isinstance(entry.get("slug"), str):
                out[entry["slug"]] = [lvl.get("effort") if isinstance(lvl, dict) else str(lvl)
                                      for lvl in entry.get("supported_reasoning_levels") or []]
        return (out, None) if out else (None, "the bundled catalog lists no models")

    # -- the agent's environment -----------------------------------------------------------

    @staticmethod
    def environment_notes(profile_args: list[str]) -> list[str]:
        """Limits of the Codex CLI (the provider's) under an access profile. From the source and
        the help of Codex CLI 0.178.0; to be confirmed live (Stage 3)."""
        mode = None
        for flag in ("--sandbox", "-s"):
            if flag in profile_args[:-1]:
                mode = profile_args[profile_args.index(flag) + 1]
        notes = ["Limit of your CLI (Codex CLI), not a rule of the user: this session is non-interactive, so "
                 "an action that needs approval is declined automatically (codex exec cannot ask). Report a "
                 "requirement instead of retrying such an action or working around it: Claude can do that step "
                 "or arrange access."]
        if mode == "read-only":
            # The read-only sandbox has no network setting of its own (local probe, `codex sandbox
            # -P :read-only`: name resolution fails); a beta permission profile could add one.
            notes.append("Limit of your CLI, not a rule of the user: this session runs in your CLI's read-only "
                         "sandbox, so you can read files and run read-only commands but cannot change any file, "
                         "and your terminal commands have no network access (your own web search tool, if you "
                         "have one, is separate). If the task needs a change or a network command, describe it "
                         "or report a requirement.")
        else:
            network = any(a.replace(" ", "") == f"{NETWORK_KEY}=true" for a in profile_args)
            notes.append("Limit of your CLI, not a rule of the user: your commands run in its workspace-write "
                         "sandbox. They can write only in the workspace, the additional directories and the "
                         "temporary-files folder; the repository's .git folder is read-only, so Git commands that "
                         "write to it fail (commits are handed over to Claude in any case)"
                         + ("; your terminal commands have network access" if network else
                            "; your terminal commands have no network access (this is about "
                            "commands, not your own web search tool, if you have one)")
                         + ". On Windows the `py` launcher may find no Python: call interpreters by the paths in "
                           "this section. If the task needs something the sandbox prevents, report a requirement.")
        return notes
