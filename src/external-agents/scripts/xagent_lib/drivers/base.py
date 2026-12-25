"""The interface every provider-specific driver implements, and the normalised report a
driver makes of one run's output (the contract between a driver and the runner)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common import first_line
from ..diagnostics import stderr_findings
from ..process import child_environment
from ..tokens import UsageSemantics


# Normalised outcome of the agent's turn, as the CLI reported it.
SUCCESS, FAILED, INTERRUPTED = "SUCCESS", "FAILED", "INTERRUPTED"

OPTION_NAME_RE = re.compile(r"^-{1,2}[A-Za-z0-9][\w-]*$")


def option_names(args: list[str], value_flags: set[str], stop: str | None = None) -> list[str]:
    """The option names in a command line's arguments (after the executable), in order, without
    repeats. The value after a value-taking option is skipped, so no value (a prompt, a path, a
    model, a session id) is ever taken for an option name. Stops at the token stop, if given."""
    names: list[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        if stop is not None and tok == stop:
            break
        if OPTION_NAME_RE.match(tok):
            if tok not in names:
                names.append(tok)
            i += 2 if tok in value_flags else 1
            continue
        i += 1
    return names


def option_pairs(args: list[str], value_flags: set[str], stop: str | None = None) -> list[tuple[str, str | None]]:
    """The options of a command line with their values ((name, value), or (name, None) for a switch),
    in order, so that a refused value can be told apart from a refused option (0.12.0). A value is read
    only as the value of its own option, never as an option name."""
    pairs: list[tuple[str, str | None]] = []
    i = 0
    while i < len(args):
        tok = args[i]
        if stop is not None and tok == stop:
            break
        if OPTION_NAME_RE.match(tok):
            takes_value = tok in value_flags and i + 1 < len(args)
            pairs.append((tok, args[i + 1] if takes_value else None))
            i += 2 if takes_value else 1
            continue
        i += 1
    return pairs


def matched_line(text: str, match: re.Match) -> str:
    """The whole line on which a match begins (at most 200 characters): the CLI's own error, as evidence."""
    start = text.rfind("\n", 0, match.start()) + 1
    end = text.find("\n", match.start())
    return text[start:None if end < 0 else end].strip()[:200]


@dataclass
class Invocation:
    """What a driver needs to build the command line of one run."""
    model: str
    effort: str | None
    profile_args: list[str]
    add_dirs: list[str]
    conversation_id: str | None
    timeout_s: int
    workspace: Path
    run_dir: Path


@dataclass
class ReadContext:
    """What a driver may consult when it reads a run's output."""
    options: dict                       # the registry's driver_options
    requested_model: str
    requested_effort: str | None
    conversation_id: str | None         # the conversation continued, if any
    before: dict                        # what before_run() recorded
    run_dir: Path
    returncode: int | None
    timed_out: bool
    interrupted: bool = False
    line_times: list[str] = field(default_factory=list)   # when each stdout line arrived (xagent's clock)


@dataclass
class SubagentContext:
    """What a driver may consult to read a conversation's native subagents after a run (H3)."""
    options: dict                       # the registry's driver_options
    conversation_id: str                # the conversation the run worked in
    env: dict[str, str] | None          # the agent CLI's environment (None: xagent's own)
    reported_usage: dict | None         # the CLI's own usage object for the conversation, if any


@dataclass
class RequestContext:
    """What a driver may consult to read a conversation's model requests after a run (cache
    diagnostics, 0.11.0)."""
    options: dict                       # the registry's driver_options
    conversation_id: str                # the conversation the run worked in
    env: dict[str, str] | None          # the agent CLI's environment (None: xagent's own)
    before: dict                        # what before_run() recorded


@dataclass
class AgentReport:
    """A driver's normalised reading of one run's output.

    status is SUCCESS, FAILED or INTERRUPTED when the CLI's output says so, and None when
    the output could not be read (parsed False) or does not say. agent_status keeps the
    CLI's own value for the record. usage_scope says whether usage counts this run only
    ("run") or the whole conversation so far ("conversation", as agy and codex exec report it); the
    runner subtracts the conversation's earlier totals in the latter case.

    limitations are findings from the CLI's own records (a transcript, an event stream,
    fields of a JSON result). actions are the agent's state-changing actions, with the paths
    they name and their outcomes, for change attribution (attribution.Action); evidence is the
    same as text, one line per action that may have changed something. evidence_checked says
    whether that source could be read and covers all of the agent's actions (False when, for
    example, subagents worked whose actions it does not hold; evidence_gap says why).
    evidence_summary is recorded as the result's "transcript" field. extra holds
    driver-specific result fields.
    """
    parsed: bool
    status: str | None = None
    agent_status: Any = None
    conversation_id: str | None = None
    response: str | None = None
    agent_error: str | None = None
    usage: dict | None = None
    usage_scope: str = "run"
    agent_s: float | None = None
    num_turns: int | None = None
    denied_actions: list[str] = field(default_factory=list)
    limitations: list[dict] = field(default_factory=list)
    actions: list = field(default_factory=list)        # attribution.Action
    evidence: str = ""
    evidence_checked: bool = False
    evidence_summary: dict = field(default_factory=dict)
    evidence_gap: str | None = None     # warning when evidence_checked is False
    warnings: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)
    # 0.12.0: the conversation id the CLI itself reported in this run's own output (None when it
    # reported none; conversation_id may then still hold the id that was asked to be continued), and
    # the facts of the output that the passive compatibility checks use (compat.py). Not recorded as such.
    own_conversation_id: str | None = None
    compat_facts: dict = field(default_factory=dict)
    # 0.12.0 (final): False when the CLI's own output shows that no turn started (Codex: an error event
    # before any turn); None when the output does not say. A turn that never started has not ended.
    turn_started: bool | None = None


def conversation_mismatch(requested: str | None, report: AgentReport) -> dict | None:
    """The requested conversation and the one the CLI's own output named instead of it (R-RUN-07), or None.
    An output that names no conversation proves nothing: report.conversation_id may then still hold the
    requested id, which is neither continuity nor a mismatch."""
    returned = report.own_conversation_id
    return {"requested": requested, "returned": returned} if requested and returned and returned != requested else None


@dataclass
class RunFacts:
    """What the passive compatibility checks of one dispatched run may use (compat.observe_run,
    0.12.0): data the adapter already holds for the run. No transcript or record is read for it."""
    argv: list[str]
    access: str
    operation: str                      # "start" (a new conversation) or "resume" (a continuation)
    profile_args: list[str]
    requested_conversation: str | None
    prompt: str
    returncode: int | None
    timed_out: bool
    interrupted: bool
    stderr_text: str
    limitations: list[dict]
    # 0.12.0 (final): what the comparison of the whole monitored scope (the workspace and the approved
    # additional directories) found: no_changes, unattributed_changes, agent_changes or incomplete (see
    # governance.monitoring_state). "Nothing changed" counts as evidence only for no_changes.
    monitoring: str | None = None


class Driver:
    """Translates between xagent and one agent CLI.

    A driver builds the command line for a run and reads the CLI's output into an
    AgentReport. It holds no state and starts no run processes itself:
    process.run_process does that, so time limits and cleanup are the same for every
    agent. The short version and health checks are the exception.

    To support another agent CLI, subclass Driver in a new module of this package and
    register an instance in drivers/__init__.py.
    """

    name: str = ""
    # How the prompt reaches the CLI: "argv" (one command-line argument, or a pointer to
    # prompt.md when the command line would be too long) or "stdin" (UTF-8 bytes).
    prompt_transport: str = "argv"
    # Whether the CLI ends the agent's turn, without a reply, when it refuses an action.
    # If so, the runner reports a blocking requirement for the unfinished task.
    ends_turn_on_denial: bool = False
    # What the CLI's stdout should be, for the invalid_output error message.
    output_description: str = "the expected output"
    # Whether build_command() passes Invocation.effort to the CLI. Only then may the registry
    # give the agent reasoning efforts.
    supports_effort: bool = False
    # How the CLI's usage object is to be read for provider-neutral token accounting (tokens.py);
    # None: usage is recorded as reported, without threshold tokens.
    usage_semantics: UsageSemantics | None = None
    # 0.12.0 (compat.py). The CLI's name in the provider brief's heading.
    cli_label: str = "agent CLI"
    # The registry's fixed compatibility checklist, in its order: (check id, the start of the registry
    # entry's text for that check). Coverage counts these checks' current passes.
    CHECKLIST: tuple[tuple[str, str], ...] = ()
    # Checks made of several clauses: a full pass needs every clause observed.
    CHECK_CLAUSES: dict[str, tuple[str, ...]] = {}
    # The options of build_command that take a value (never read as option names).
    value_options: frozenset[str] = frozenset()
    # The checklist entry a confirmed boundary violation contradicts (its clause is the access level when the
    # check has clauses).
    BOUNDARY_CHECK: str = "sandbox"
    # Other help scopes whose listing may show where a missing option went (diagnosis only, 0.12.0 B2).
    DIAGNOSTIC_SCOPES: dict[str, tuple[str, ...]] = {}
    # How the user restores a sign-in the CLI's status command reports as unusable (diagnosis only).
    SIGN_IN_REMEDY: str | None = None

    @classmethod
    def check_profile_args(cls, args: list[str]) -> str | None:
        """Return a problem description if an access profile's flags are not allowed."""
        raise NotImplementedError

    def build_command(self, exe: list[str], inv: Invocation, prompt_arg: str | None) -> list[str]:
        """Return the argument vector for one headless turn. prompt_arg is None when the
        prompt travels through stdin."""
        raise NotImplementedError

    def before_run(self, options: dict, conversation_id: str | None) -> dict:
        """Record what the output reading needs from before the run (none by default)."""
        return {}

    def read_output(self, stdout_text: str, ctx: ReadContext) -> AgentReport:
        """Read the CLI's stdout (and its own records) into the normalised report."""
        raise NotImplementedError

    def read_subagents(self, ctx: SubagentContext) -> dict | None:
        """The conversation's native subagents and their usage, from the CLI's own records, in the
        provider-neutral shape of readers/__init__.py; None when the driver has no reader. Read-only;
        called once after each run."""
        return None

    def read_requests(self, ctx: RequestContext) -> dict | None:
        """The conversation's own model requests with their usage, from the CLI's own records, in the
        provider-neutral shape of cache.py; None when the driver has no reader. Read-only; called once
        after each run, for cache diagnostics (never for accounting)."""
        return None

    def error_line(self, stderr_text: str) -> str:
        """The stderr line that best describes a failed run (by default the first non-empty one)."""
        return first_line(stderr_text)

    def stderr_findings(self, stderr_text: str, report: "AgentReport | None" = None) -> tuple[list[dict], list[str]]:
        """Limitations and warnings from the CLI's stderr. report is the driver's reading of the run's own output,
        for a driver whose stderr findings hold only together with it (Codex, R-RUN-03); others ignore it."""
        return stderr_findings(stderr_text)

    def version(self, exe: list[str], env: dict[str, str] | None = None) -> tuple[str | None, str | None]:
        """Return (version text, warning). env is the agent's environment (None: xagent's own)."""
        raise NotImplementedError

    def health(self, exe: list[str], model: str, env: dict[str, str] | None = None,
               cfg: dict | None = None, facts: dict | None = None) -> dict:
        """Check sign-in and model availability without spending model tokens. cfg is the agent's
        registry entry; facts, if given, receives raw results for the compatibility record (0.12.0)."""
        raise NotImplementedError

    # -- compatibility (0.12.0, compat.py) -------------------------------------------------
    # The help checks run plain help of a command or subcommand, never with a task's arguments.

    def help_scopes(self, args: list[str]) -> dict[str, dict]:
        """The interface a launch with these arguments (the command line after the executable) needs,
        per help scope: {scope: {"options": [...], "subcommands": [...]}}. The arguments are read only
        for the names of the options they use; none of their values reaches a help check."""
        return {}

    def help_args(self, scope: str) -> list[str]:
        """The plain help command of a scope (the arguments after the executable)."""
        raise NotImplementedError

    def usage_matches(self, scope: str, usage: str) -> bool:
        """Whether a help text's usage line names this scope's own command."""
        return False

    def status_check(self, exe: list[str], env: dict[str, str] | None) -> dict | None:
        """The CLI's own status command without model tokens: {"state", "recognised", "credit",
        "detail"} (credit: the answer is one the registry's check names exactly), or None when the
        CLI has none (the default). Optional: "warnings" for the run; and for a state that something
        other than the status command established, its "basis" and "remedy" (0.12.0, D201)."""
        return None

    def run_environment(self, cfg: dict) -> tuple[dict[str, str] | None, dict]:
        """The environment in which the CLI is started, for a check as for a run, and its record (child_environment).
        A driver refuses here, with an XagentError, what must not even be asked for its version."""
        return child_environment(cfg.get("environment"), cfg.get("environment_remove"))

    def deployment(self, cfg: dict, exe: list[str] | None, env: dict[str, str] | None,
                   status: dict | None = None) -> dict | None:
        """How the CLI is deployed on this computer (its program and its environment), with what needs attention,
        for doctor: read from files, without starting anything. exe is None when the CLI is not installed; status is
        status_check's answer, if there is one. None (the default): the driver has nothing to report."""
        return None

    @staticmethod
    def status_health(status: dict) -> tuple[str, str | None]:
        """The provider brief's Health value (and a short reason) for a recognised status."""
        return "OK", None

    @staticmethod
    def status_refusal(status: dict) -> Any:
        """The XagentError that refuses a run in this recognised status before dispatch, or None."""
        return None

    def catalog_check(self, exe: list[str], env: dict[str, str] | None, cfg: dict) -> dict | None:
        """The CLI's local model catalog against the registry, without model tokens or network:
        {"catalog": {model: [efforts] or None} or None, "problem", "mismatches": [...], "incomplete": [...]};
        a model's efforts are None when the catalog gives none that can be read (missing, empty or
        malformed: unknown, never "unsupported"). None when the driver has no local catalog (the default)."""
        return None

    def observe(self, report: AgentReport, facts: RunFacts) -> list[dict]:
        """Passive observations of the compatibility checks from one dispatched run: dicts with
        "check" and "result" ("pass", "clause" with "clause", or "partial"), or "break" (a confirmed
        break: requirement, check, scope, detail). Only what this run's own output establishes."""
        return []

    def launch_rejection(self, report: AgentReport, facts: RunFacts) -> dict | None:
        """A confirmed break when the CLI refused, by name, one of the options xagent passed or one of their
        values, before it did anything else: {"requirement", "check", "scope", "detail", "evidence"}, the
        scope {"option"} for a refused option and {"option", "value"} for a refused value (the option
        itself still works with other values); None otherwise."""
        return None

    def option_values(self, args: list[str]) -> list[tuple[str, str | None]]:
        """The (option, value) pairs of a launch's command line (after the executable)."""
        return option_pairs(args, set(self.value_options))

    @staticmethod
    def environment_notes(profile_args: list[str]) -> list[str]:
        """Limits of the agent's own CLI (the provider's, not the user's policy) under an access
        profile, for the Environment section of the first prompt, so the agent can ask before an
        action that would be refused. Label each note as a limit of the CLI."""
        return []

    @staticmethod
    def prompt_warnings(prompt: str, profile_args: list[str]) -> list[str]:
        """Warnings about text in the prompt that the CLI may interpret instead of passing on."""
        return []
