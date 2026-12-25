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
from .base import (INTERRUPTED, SUCCESS, AgentReport, Driver, Invocation, ReadContext, RequestContext,
                   RunFacts, SubagentContext, matched_line, option_names)
from ..attribution import FAILED as ACTION_FAILED, FILE_EDIT
from . import codex_environment
from .codex_environment import CONFIG_ERROR, NO_CONFIG, NO_HOME, SANDBOX_ARGS
from .codex_events import MAX_SAMPLES, read_logs, read_stream, sandbox_missing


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
    (re.compile(r"^Error loading configuration:"), CONFIG_ERROR),   # no sign-in state: config.toml is refused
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
# The recognised sign-in states of `codex login status` (the status interface works; whether the
# state allows a run is a separate question). The registry's check "sign-in" is credited only for an
# exact line (ChatGPT, API key, not signed in); "other" is any other "Logged in using ..." line.
RECOGNISED_SIGN_IN = {"chatgpt", "api_key", "not_signed_in", "other"}
CREDITED_SIGN_IN = {"chatgpt", "api_key", "not_signed_in"}
# States of the dedicated environment in which no run is possible, so its sign-in does not matter (0.12.0, D201).
UNUSABLE = {NO_HOME: ("INCOMPLETE DEPLOYMENT", "the dedicated Codex environment is missing"),
            NO_CONFIG: ("INCOMPLETE DEPLOYMENT", "the dedicated Codex environment has no config.toml"),
            CONFIG_ERROR: ("CONFIGURATION ERROR", "the config.toml of the dedicated Codex environment cannot be used")}
# How codex exec (clap) refuses an option or a value before it does anything (SOURCE: clap's error
# format, exit code 2). Unverified against a live Codex refusal (0.12.0, A2). A refused value is told
# apart from a refused option: the option itself may still work with other values.
CLAP_UNKNOWN_OPTION_RE = re.compile(r"^error: unexpected argument '([^']+)' found", re.M)
CLAP_INVALID_VALUE_RE = re.compile(r"^error: invalid value '([^']*)' for '(-{1,2}[A-Za-z0-9][\w-]*)", re.M)
CLAP_POSSIBLE_VALUES_RE = re.compile(r"\[possible values: ([^\]]*)\]")
# The options of build_command that take a value (the value is never read as an option name).
VALUE_OPTIONS = {"-C", "--cd", "-m", "--model", "-c", "--config", "--color", "-o", "--output-last-message",
                 "--sandbox", "-s", "--add-dir"}


def classify_sign_in(text: str) -> str:
    for line in text.splitlines():
        for pattern, mode in SIGN_IN_LINES:
            if pattern.match(line.strip()):
                return mode
    return "unknown"


def catalog_efforts(levels) -> list[str] | None:
    """A catalog entry's supported_reasoning_levels as effort names, or None when the list is missing,
    null, empty, not a list, or has an entry without a string effort (incomplete: proves nothing)."""
    if not isinstance(levels, list) or not levels:
        return None
    efforts = []
    for lvl in levels:
        effort = lvl.get("effort") if isinstance(lvl, dict) else lvl
        if not isinstance(effort, str) or not effort:
            return None
        efforts.append(effort)
    return efforts


def codex_home(env: dict[str, str] | None) -> Path:
    """The CODEX_HOME the agent CLI ran with (its environment; xagent's own when None)."""
    environ = env if env is not None else os.environ
    home = environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    return Path(os.path.expandvars(home)).expanduser()


class CodexDriver(Driver):
    """Driver for the OpenAI Codex CLI's non-interactive mode, built against Codex CLI 0.178.0."""

    name = "codex"
    cli_label = "Codex CLI"
    # The registry's eight compatibility checks, in order (compat.py counts their current passes).
    CHECKLIST = (("event_stream", "event stream:"), ("prompt_fidelity", "prompt fidelity"),
                 ("resume", "resume:"), ("approvals", "approvals:"), ("sign_in", "sign-in:"),
                 ("models_efforts", "models and efforts:"), ("sandbox", "sandbox:"), ("stderr_notices", "stderr:"))
    value_options = frozenset(VALUE_OPTIONS)
    BOUNDARY_CHECK = "sandbox"
    # Where a missing exec option may have gone: the root command's options (clap's global options).
    DIAGNOSTIC_SCOPES = {"exec": ("",), "exec resume": ("exec",)}
    SIGN_IN_REMEDY = "the user signs in with: codex-lab login (xagent never signs in or changes a setting)"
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
                "-C", str(inv.workspace), "-m", inv.model, *SANDBOX_ARGS]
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

    # -- before the run (0.12.0: compat.assess_launch, before the run folder exists) --------

    def run_environment(self, cfg: dict) -> tuple[dict[str, str] | None, dict]:
        """Refused without a dedicated CODEX_HOME: Codex would use the user's default .codex (0.12.0, D203)."""
        wrong = codex_environment.home_finding(cfg)
        if wrong:
            raise XagentError("agent_cli_error", f"{wrong['detail']}. Nothing was sent. What to do: {wrong['remedy']}",
                              suspected_cause="configuration")
        return super().run_environment(cfg)

    def status_check(self, exe: list[str], env: dict[str, str] | None) -> dict:
        """The dedicated environment, then `codex login status`, classified without model tokens (the
        registry's check "sign-in"). Every recognised answer, signed out included, shows that the status
        interface works; whether the state allows a run is status_refusal's question. An unrecognised
        answer proves no break: it may be a changed format or a problem with the sign-in store.

        Without its folder or config.toml the environment is not deployed, and Codex is not asked. A file
        that xagent cannot read is an error only if Codex does not answer either (0.12.0, D201)."""
        found = codex_environment.inspect(codex_home(env))
        mode, detail = (found.state, None) if found.state in (NO_HOME, NO_CONFIG) else self.sign_in(exe, env)
        if found.state == CONFIG_ERROR and mode not in RECOGNISED_SIGN_IN:
            mode = CONFIG_ERROR
        loaded = True if mode in RECOGNISED_SIGN_IN else False if mode == CONFIG_ERROR else None
        findings = codex_environment.findings(found, loaded)
        if mode in UNUSABLE:
            return {"state": mode, "recognised": True, "credit": False, "detail": findings[0]["detail"],
                    "remedy": findings[0]["remedy"], "basis": "the dedicated Codex environment", "findings": findings}
        different = codex_environment.differences(found)
        warnings = ([f"the configuration of the dedicated Codex environment differs from the standard one "
                     f"({', '.join(different)}). The run goes ahead and asks for the MXC sandbox itself; xagent "
                     "doctor codex explains the difference"] if different else [f["detail"] for f in findings])
        return {"state": mode, "recognised": mode in RECOGNISED_SIGN_IN, "credit": mode in CREDITED_SIGN_IN,
                "detail": detail, "findings": findings, "warnings": warnings}

    @staticmethod
    def status_health(status: dict) -> tuple[str, str | None]:
        """The provider brief's Health value for a recognised state."""
        return {"chatgpt": ("OK", status.get("note")),
                "api_key": ("API KEY SIGN-IN", "xagent uses Codex only through the user's ChatGPT sign-in"),
                "not_signed_in": ("NOT SIGNED IN", None),
                "other": ("OTHER SIGN-IN", "not the user's ChatGPT sign-in"),
                **UNUSABLE}.get(status["state"], ("CANNOT CHECK", None))

    @staticmethod
    def status_refusal(status: dict) -> XagentError | None:
        """Why a recognised state refuses the run before it is dispatched (None: ChatGPT, the user's
        subscription). An API-key sign-in is refused: it would bill the API. An environment that is
        missing or unusable is refused too, never replaced by the user's default .codex.

        forced_login_method = "chatgpt" is not used for this: on a mismatch Codex logs out,
        deleting the saved sign-in (SOURCE: enforce_login_restrictions)."""
        mode = status["state"]
        if mode == "chatgpt":
            return None
        if mode in UNUSABLE:
            return XagentError("agent_cli_error", f"{status['detail']}. Nothing was sent. What to do: "
                                                  f"{status['remedy']}", suspected_cause="configuration")
        if mode == "api_key":
            return XagentError("policy_refused", "Codex is signed in with an API key, not with ChatGPT; xagent uses "
                                                 "Codex only through the user's ChatGPT sign-in. The user signs "
                                                 "in again with: codex-lab login", suspected_cause="auth")
        if mode == "not_signed_in":
            return XagentError("agent_cli_error", "Codex is not signed in (codex login status). The user signs "
                                                  "in with: codex-lab login", suspected_cause="auth")
        return XagentError("agent_cli_error", f"could not confirm Codex's sign-in method ({mode}): it is not the "
                                              "user's ChatGPT sign-in. The user signs in with: codex-lab login",
                           suspected_cause="auth")

    # The help checks: `codex exec --help` and, for continuations, `codex exec resume --help`.
    # Every option comes before "resume" (see the module docstring), so all of them belong to the exec
    # scope; clap lists an inherited global option in a subcommand's help too (ASSUMED for the real
    # help text, 0.12.0 A2).

    def help_scopes(self, args: list[str]) -> dict[str, dict]:
        if args[:1] != ["exec"]:
            return {}
        rest = args[1:]
        options = option_names(rest, VALUE_OPTIONS, stop="resume")
        resume = "resume" in rest
        scopes = {"exec": {"options": options, "subcommands": ["resume"] if resume else []}}
        if resume:
            scopes["exec resume"] = {"options": [], "subcommands": []}
        return scopes

    def help_args(self, scope: str) -> list[str]:
        return [*scope.split(), "--help"]

    def usage_matches(self, scope: str, usage: str) -> bool:
        if scope == "exec":
            return bool(re.search(r"\bcodex(?:\.exe)?\s+exec\b(?!\s+resume\b)", usage))
        if scope == "exec resume":
            return bool(re.search(r"\bcodex(?:\.exe)?\s+exec\s+resume\b", usage))
        if scope == "":   # the root command (diagnosis only: where a missing exec option may have gone)
            return bool(re.search(r"\bcodex(?:\.exe)?\s+(?!exec\b)\S", usage))
        return False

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
        report.own_conversation_id = reading.thread_ids[0] if reading.thread_ids else None
        last_turn = reading.turns[-1] if reading.turns else None
        # The approvals check needs a command declined by status (never another kind of refusal) and the
        # turn going on after it: the items that came after the last declined command.
        # (One that the missing MXC sandbox stopped was not refused an approval, whatever its status says.)
        items = [entry["item"] for entry in reading.items.values()]
        declined = [i for i, item in enumerate(items) if item.get("type") == "command_execution"
                    and item.get("status") == "declined" and not sandbox_missing(item)]
        report.compat_facts = {
            "events": reading.events, "unparsed": unparsed, "unknown_types": dict(reading.unknown_types),
            "thread_ids": list(reading.thread_ids),
            "turn_end": bool(last_turn and last_turn["status"] in ("completed", "failed")),
            "turn_completed": bool(last_turn and last_turn["status"] == "completed"),
            "final_message_in_stream": bool(last_turn and last_turn["messages"]),
            "declined_commands": len(declined),
            "items_after_declined": (len(items) - 1 - declined[-1]) if declined else 0,
        }
        report.conversation_id = report.own_conversation_id or ctx.conversation_id
        if not report.parsed:
            report.evidence_summary = {"available": False, "source": STREAM_SOURCE,
                                       "reason": "no events could be read", "unparsed_lines": unparsed}
            report.evidence_gap = ("the Codex event stream could not be read, so declined actions, file changes "
                                   "and the model could not be checked")
            report.extra = {"codex": {"sign_in": ctx.before.get("sign_in"), "events": 0}}
            return report

        status, agent_status = reading.status()
        # (final pass) An error event before any turn: the request was answered, but no turn started.
        report.turn_started = bool(reading.turns) or None
        if not reading.turns and reading.top_errors:
            report.turn_started = False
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

    # -- passive compatibility evidence (0.12.0, compat.observe_run) ------------------------

    def observe(self, report: AgentReport, facts: RunFacts) -> list[dict]:
        """What this run's own output establishes for the registry's checks. Prompt fidelity, the
        sandbox and the models are never credited from a run: the first needs the provider's record of
        the prompt (not read), the second more than the absence of writes, the third the catalog."""
        out: list[dict] = []
        cf = report.compat_facts
        if not cf.get("events"):
            return out
        stream_ok = (cf.get("thread_ids") and cf.get("turn_end") and not cf.get("unknown_types")
                     and not cf.get("unparsed") and (not cf.get("turn_completed") or cf.get("final_message_in_stream")))
        if stream_ok:
            out.append({"check": "event_stream", "result": "pass",
                        "detail": "thread.started, a turn end and (on success) the final message were read, with no "
                                  "unknown event or item type and no unreadable line"})
        else:
            out.append({"check": "event_stream", "result": "partial",
                        "detail": "the stream was read, but "
                                  + ("it had unknown types: " + ", ".join(sorted(cf["unknown_types"]))
                                     if cf.get("unknown_types") else
                                     f"{cf['unparsed']} line(s) were not events" if cf.get("unparsed") else
                                     "it had no thread id, turn end or final message")})
        # (A continuation that came back in another thread is a break for every driver: compat.generic_observations.)
        # A failed turn in the right thread is no evidence that the continuation works.
        if (facts.operation == "resume" and facts.requested_conversation and cf.get("turn_completed")
                and report.own_conversation_id == facts.requested_conversation):
            out.append({"check": "resume", "result": "pass",
                        "detail": "every option before 'resume <thread id> -' was accepted, the thread id was "
                                  "kept and the turn completed"})
        # The approvals check: a command declined by its status (never a generic denied action, such as a
        # refused file change or a requirement the agent reported) and the turn going on past it.
        if cf.get("declined_commands") and cf.get("items_after_declined") and cf.get("turn_completed"):
            out.append({"check": "approvals", "result": "pass",
                        "detail": f"{cf['declined_commands']} command(s) declined by status, and the turn went on "
                                  "after the last one to a completed end"})
        if any(STDERR_NOTICES[0].match(line.strip()) for line in facts.stderr_text.splitlines()):
            out.append({"check": "stderr_notices", "result": "pass",
                        "detail": "the notice 'Reading prompt from stdin...' was recognised"})
        return out

    def launch_rejection(self, report: AgentReport, facts: RunFacts) -> dict | None:
        """codex exec refused one of the options xagent passed, by name, before any event (exit code 2)."""
        if facts.returncode != 2 or report.compat_facts.get("events"):
            return None
        stderr = facts.stderr_text
        match = CLAP_INVALID_VALUE_RE.search(stderr)
        if match:
            value, option = match.group(1), match.group(2)
            if (option, value) in self.option_values(facts.argv):
                allowed = CLAP_POSSIBLE_VALUES_RE.search(stderr)
                return {"requirement": f"value:{option}={value}", "check": "launch interface",
                        "scope": {"option": option, "value": value},
                        "detail": f"codex exec refused the value {value!r} of {option}, which xagent passes "
                                  "(the option itself was recognised"
                                  + (f"; it lists: {allowed.group(1).strip()}" if allowed else "") + ")",
                        "evidence": matched_line(stderr, match)}
        match = CLAP_UNKNOWN_OPTION_RE.search(stderr)
        if match and match.group(1) in facts.argv:
            return {"requirement": f"option:{match.group(1)}", "check": "launch interface",
                    "scope": {"option": match.group(1)},
                    "detail": f"codex exec refused the option {match.group(1)}, which xagent passes",
                    "evidence": matched_line(stderr, match)}
        return None

    def error_line(self, stderr_text: str) -> str:
        """The first stderr line that is not one of the notices written on every run."""
        for line in stderr_text.splitlines():
            if line.strip() and not any(p.match(line.strip()) for p in STDERR_NOTICES):
                return line.strip()[:300]
        return ""

    def stderr_findings(self, stderr_text: str, report: AgentReport | None = None) -> tuple[list[dict], list[str]]:
        """The stream is the record of the run; stderr has notices and the CLI's logs. Known notices are left
        out. Two log lines are read together with the stream (R-RUN-03, B4 C1; 0.12.0, D172):

        - the native refusal of a file change ("file change approval is not supported in exec mode for thread
          <this run's thread>") is a confirmed refusal only where the stream has a failed file change in the
          same run: one permission limitation at run level. The log names no file, so the failed changes keep
          their own change_failed entries; none is said to be the refused one (not from counts, order or time);
        - an apply_patch verification failure is an ordinary tool error: a diagnostic (a warning and the
          stream summary's tool errors), never a limitation, since the agent may have recovered from it.

        Anything else on stderr is a warning (never a limitation by itself)."""
        lines = [ln for ln in stderr_text.splitlines()
                 if ln.strip() and not any(p.match(ln.strip()) for p in STDERR_NOTICES)]
        if not lines:
            return [], []
        thread = report.own_conversation_id if report is not None else None
        failed = {a.ref for a in (report.actions if report is not None else [])
                  if a.kind == FILE_EDIT and a.outcome == ACTION_FAILED}
        entries = read_logs(lines, thread)
        refusals = [line for kind, line, _ in entries if kind == "file_approval"]
        confirmed = bool(refusals and failed)
        limitations, warnings = [], []
        if confirmed:
            limitations.append({
                "kind": "permission", "basis": "stderr", "scope": "run",
                "detail": ("a file change needed a file-change approval that codex exec cannot request (not supported "
                           "in exec mode), so Codex refused it: a refusal by the CLI, not a person's decision. The "
                           "log names no file and the stream marks such a change only as failed, so which failed "
                           f"change was refused is not known ({len(failed)} failed file change(s) in this run, each "
                           "listed as change_failed)"),
                "evidence": refusals[0].strip()[:400]})
        patches = [detail for kind, _, detail in entries if kind == "patch"]
        if patches:
            warnings.append(f"Codex reported {len(patches)} patch(es) that failed verification and were not applied "
                            "(an ordinary tool error, not a refusal; the agent may have recovered from it): "
                            + " | ".join(p[:200] for p in patches[:MAX_SAMPLES]))
            summary = report.evidence_summary if report is not None else None
            if summary and summary.get("available"):
                summary["tool_errors"] = summary.get("tool_errors", 0) + len(patches)
                summary["tool_error_samples"] = ((summary.get("tool_error_samples") or [])
                                                 + [f"apply_patch verification failed: {p[:150]}" for p in patches]
                                                 )[:MAX_SAMPLES]
        consumed = {"patch"} | ({"file_approval", "approval_failed"} if confirmed else set())
        rest = [line for kind, line, _ in entries if kind not in consumed]
        if rest:
            warnings.append("agent CLI wrote to stderr: " + "\n".join(rest)[-300:])
        return limitations, warnings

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
               cfg: dict | None = None, facts: dict | None = None) -> dict:
        """Sign-in method, and the bundled model catalog against the registry's models and efforts.
        facts, if given, receives the raw results for the compatibility record (0.12.0)."""
        status = self.status_check(exe, env)
        mode = status["state"]
        if status.get("warnings"):
            status["note"] = "but see deployment about its configuration"
        out: dict = {"sign_in": "not_checked" if mode in UNUSABLE else mode, "sign_in_ok": mode == "chatgpt"}
        if status["detail"]:
            out["detail"] = status["detail"]
        if facts is not None:
            facts["status"] = status
        if mode in UNUSABLE:
            out.update(ok=False, default_model_listed=None, catalog_detail="not checked")
            return out
        checked = self.catalog_check(exe, env, cfg or {"models": [model]})
        if facts is not None:
            facts["catalog_check"] = checked
        catalog = checked["catalog"]
        if catalog is None:
            out.update(ok=False, default_model_listed=False, catalog_detail=checked["problem"])
            return out
        out["default_model_listed"] = model in catalog
        mismatches = checked["mismatches"]
        out["catalog_mismatches"] = mismatches
        if checked["incomplete"]:
            out["catalog_incomplete"] = checked["incomplete"]
        out["catalog_note"] = ("the CLI's bundled catalog; the models open to the account are known only from a "
                               "live run")
        # The legacy verdict: an incomplete entry was never a pass here (it counted as a mismatch before).
        out["ok"] = (out["sign_in_ok"] and out["default_model_listed"] and not mismatches
                     and not checked["incomplete"])
        return out

    def catalog_check(self, exe: list[str], env: dict[str, str] | None, cfg: dict) -> dict:
        """The bundled catalog against the registry's models and efforts (the registry's check "models
        and efforts"). What it proves: which models and efforts this build's own bundled catalog lists.
        Not which models the account may use, nor which model actually answers a run. A model whose
        efforts the catalog does not list completely (None) proves nothing about its efforts: it goes in
        "incomplete", never in "mismatches"."""
        catalog, problem = self.catalog(exe, env)
        mismatches: list[str] = []
        incomplete: list[str] = []
        if catalog is not None:
            for name in cfg.get("models") or []:
                if name not in catalog:
                    mismatches.append(f"{name}: not in the bundled catalog")
                    continue
                if catalog[name] is None:
                    incomplete.append(f"{name}: the catalog does not list its efforts completely")
                    continue
                for effort in allowed_efforts(cfg, name):
                    if effort not in catalog[name]:
                        mismatches.append(f"{name}: effort {effort} not supported (catalog: {', '.join(catalog[name])})")
        return {"catalog": catalog, "problem": problem, "mismatches": mismatches, "incomplete": incomplete}

    def catalog(self, exe: list[str], env: dict[str, str] | None) -> tuple[dict | None, str | None]:
        """{model: [efforts] or None} from `codex debug models --bundled` (no network, no tokens).
        None: the entry's supported_reasoning_levels is missing, null, empty, not a list, or has an
        entry without a string effort. Such an entry establishes neither support nor its absence."""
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
                out[entry["slug"]] = catalog_efforts(entry.get("supported_reasoning_levels"))
        return (out, None) if out else (None, "the bundled catalog lists no models")

    def deployment(self, cfg: dict, exe: list[str] | None, env: dict[str, str] | None,
                   status: dict | None = None) -> dict:
        return codex_environment.report(cfg, exe[0] if exe else None, codex_home(env), (status or {}).get("findings"))

    # -- the agent's environment -----------------------------------------------------------

    @staticmethod
    def environment_notes(profile_args: list[str]) -> list[str]:
        """Limits of the Codex CLI (the provider's) under an access profile. From the source and
        the help of Codex CLI 0.178.0. Stage 3 (2026-12-17) observed the writable folders, the read-only
        .git and the network limit live, and B4 (2026-12-23) a refused file-change approval. That the
        `py` launcher finds no Python is ASSUMED."""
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
