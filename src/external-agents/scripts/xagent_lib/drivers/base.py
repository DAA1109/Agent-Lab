"""The interface every provider-specific driver implements, and the normalised report a
driver makes of one run's output (the contract between a driver and the runner)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..common import first_line
from ..diagnostics import stderr_findings
from ..tokens import UsageSemantics


# Normalised outcome of the agent's turn, as the CLI reported it.
SUCCESS, FAILED, INTERRUPTED = "SUCCESS", "FAILED", "INTERRUPTED"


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

    def preflight(self, exe: list[str], env: dict[str, str] | None) -> dict:
        """Checks before a run that spend no model tokens (none by default). Raise XagentError
        to refuse the run; the returned facts join before_run()'s record."""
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

    def stderr_findings(self, stderr_text: str) -> tuple[list[dict], list[str]]:
        """Limitations and warnings from the CLI's stderr."""
        return stderr_findings(stderr_text)

    def version(self, exe: list[str], env: dict[str, str] | None = None) -> tuple[str | None, str | None]:
        """Return (version text, warning). env is the agent's environment (None: xagent's own)."""
        raise NotImplementedError

    def health(self, exe: list[str], model: str, env: dict[str, str] | None = None,
               cfg: dict | None = None) -> dict:
        """Check sign-in and model availability without spending model tokens. cfg is the agent's
        registry entry."""
        raise NotImplementedError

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
