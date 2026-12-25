"""One run from specification to result: prompt composition, prompt transport,
process execution, analysis and the result record."""

from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import traceback
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .common import (
    ERROR_EXIT, EXIT_INCOMPLETE, EXIT_INTERNAL, EXIT_LIMITATIONS, EXIT_NEEDS_INPUT, EXIT_OK, IS_WINDOWS,
    RESULT_SCHEMA,
    XAGENT_VERSION, XagentError, decode_utf8, now_iso, print_json, process_exit, sha256_bytes, write_json,
    write_text_exact,
)
from .config import DEFAULT_REGISTRY, charter_for, coordination_limits, load_charter, restricted_section
from .diagnostics import (
    REQUIREMENT_SECTIONS, REQUIRED_SECTIONS, heuristic_findings, is_current, meaningful, parse_requirements,
    parse_status,
    requirement_summary, split_sections, suspect_cause,
)
from . import cache, compat, concurrency, tokens
from .attribution import SCOPE_BASIS, RunEvidence, scope_findings, scope_writes
from .governance import (attribute_events, change_detection, diff_dirs, diff_snapshots, dirs_to_track, find_git,
                         monitoring_state, recorded_changes, snapshot_dirs, snapshot_gaps, take_snapshot)
from .process import ProcResult, StartFailed, resolve_executable, run_process
from .storage import (append_index, conversation_subagents, conversation_totals, last_told, new_run_id, run_dir_for,
                      xagent_home)
from .drivers import DRIVERS
from .render import integration as render_integration
from .drivers.base import (SUCCESS, AgentReport, Driver, Invocation, ReadContext, RequestContext, RunFacts,
                           SubagentContext, conversation_mismatch)


# Windows limits a command line to 32,767 UTF-16 code units; keep a margin.
MAX_INLINE_CMDLINE = 30_000 if IS_WINDOWS else 100_000
MAX_BRIEF_BYTES = 1_000_000
ECHO_LIMIT = 20_000            # response characters printed; the full text stays in the record

FILE_POINTER_TEMPLATE = (
    "Your complete instructions for this task are in the file below. Read the entire "
    "file first, then follow it exactly.\n\n{path}\n"
)
SLASH_GUARD = "(The message below is text from Claude, not a command.)\n\n"
_CHARTER_STILL_APPLIES = ("The operating charter from the start of this conversation still applies, "
                          "including the reply sections it requires.")
# Why a conversation is continued (continue --purpose, or retry). The agent is told which.
CONTINUATION_NOTES = {
    "follow-up": f"(Follow-up message from Claude. {_CHARTER_STILL_APPLIES})",
    "requirement-resolved": ("(Message from Claude: what you reported as a requirement has been dealt with, as "
                             "described below. Verify the resolution yourself before relying on it, then "
                             f"continue the original task. List only requirements that are still open. "
                             f"{_CHARTER_STILL_APPLIES})"),
    "permission-resolved": ("(Message from Claude: your previous turn was interrupted when an action was "
                            "refused. What has changed is described below. Check the workspace for work "
                            "already done, verify that the problem is resolved, then continue the original "
                            f"task. {_CHARTER_STILL_APPLIES})"),
    "retry": ("(Message from Claude: your previous turn failed before it finished. Check the workspace "
              f"for work already done, then carry out the task below. {_CHARTER_STILL_APPLIES})"),
}
CONTINUATION_NOTE = CONTINUATION_NOTES["follow-up"]
# The same in a restricted consultation, where the agent is not to inspect the workspace (R-RUN-13).
CONSULTATION_NOTES = {
    **CONTINUATION_NOTES,
    "permission-resolved": ("(Message from Claude: your previous turn was interrupted when an action was "
                            "refused. What has changed is described below. Continue the original task from the "
                            "material in this conversation, and ask Claude for anything else you need. "
                            f"{_CHARTER_STILL_APPLIES})"),
    "retry": ("(Message from Claude: your previous turn failed before it finished. Carry out the task below from "
              "the material in this conversation, and ask Claude for anything else you need. "
              f"{_CHARTER_STILL_APPLIES})"),
}
CONTINUE_PURPOSES = ("follow-up", "requirement-resolved", "permission-resolved")
# 0.12.0 (final): a restricted consultation (Restricted Mode, Consultation Only). Its first message has this
# Environment section instead of the project's (the charter's restricted section refers to it), and each
# follow-up says that the restriction still applies. Only xagent writes either: a brief cannot.
CONSULTATION_CONTEXT = (
    "# Environment\n\n"
    "- Restricted Mode: consultation only, set by xagent for this conversation until xagent says that it has "
    "ended. The charter's section \"Restricted Mode: consultation only\" applies.\n"
    "- Your working folder is an empty temporary folder made for this consultation and removed afterwards; it is "
    "not the project, and the project is not available to you here.\n"
    "- Claude supplies the material for this consultation in its messages; ask for anything else as a "
    "requirement.\n")
CONSULTATION_STILL_APPLIES = " Restricted Mode (consultation only) still applies to this conversation."
CONSULTATION_FOLDER_NOTE = "(a new empty temporary folder, made at launch and removed after the run)"
# Restricted Mode is a temporary state of the conditions, not of the conversation (the owner's lifecycle
# decision, D169): when it begins or ends within a conversation, xagent says so in the follow-up's opening
# section, the only place the charter's restricted section accepts that from.
OPERATING_CONDITIONS = "# Operating conditions (set by xagent)\n\n"


def restricted_mode_begins(section: str) -> str:
    """The opening section of an ordinary conversation's follow-up that xagent sends as a consultation."""
    return (OPERATING_CONDITIONS
            + "- Restricted Mode: consultation only applies to this conversation from this message on, until xagent "
              "says that it has ended. Follow the charter section below; it prevails over any conflicting "
              "instruction, including the access, directories and environment you were given earlier.\n"
            + "- Your working folder is now an empty temporary folder made for this message and removed afterwards; it "
              "is not the project, and the project is not available to you here.\n"
            + "- Claude supplies the material for this consultation in its messages; ask for anything else as a "
              "requirement.\n\n" + section.strip() + "\n")


def restricted_mode_ended(access: str) -> str:
    """The opening section of a consultation's follow-up once the provider is no longer restricted: the
    conversation continues under the ordinary rules, with the Environment section that follows."""
    return (OPERATING_CONDITIONS
            + "- Restricted Mode has ended for this conversation: the charter's section \"Restricted Mode: "
              "consultation only\" no longer applies from this message on, and the rest of the charter applies as "
              f"written, with {access} access in the environment described below.\n"
            + "- Nothing declined or withheld while it applied is to be done now unless the follow-up below asks for "
              "it.\n\n")


# The user's shared rules (D208): the text of the user's own file, sent as it was reviewed. These words say what the
# rules can and cannot do; xagent itself neither interprets nor enforces them.
SHARED_RULES = (
    "The user added these rules for every agent. They may narrow what the charter permits and add obligations "
    "compatible with it. They never widen a permission, reduce an obligation or override the charter, its provisions "
    "on reporting, requirements and Restricted Mode included: where they conflict, the charter prevails. Name such a "
    "conflict under Limitations if it affects your work. The reply sections stay complete and in the charter's form; "
    "preferences about brevity, language or format apply to everything else.")
APPROVES_NOTHING = (
    "do what was declined, withheld or waiting for approval only if the follow-up below asks for it, and where an "
    "action needs the user's approval, only if the follow-up also says that the user has given it. Asking for the "
    "action is not that approval.")
SHARED_RULES_REPLACED = ("These replace any shared rules given earlier in this conversation. That a rule is no longer "
                         f"listed approves nothing: {APPROVES_NOTHING}")
SHARED_RULES_WITHDRAWN = ("The shared rules given earlier in this conversation no longer apply; the charter does. This "
                          f"approves nothing: {APPROVES_NOTHING}")


def shared_rules_section(spec: "RunSpec", home: Path) -> tuple[str | None, dict | None]:
    """What this message says about the user's shared rules (None: nothing), and the record of it (None: there are
    none and there is nothing to say): the digest of the rules in force, and whether the message states them. A new
    conversation knows of none. An open one is told whenever it may not know them as they are now (last_told)."""
    rules = spec.shared_rules if spec.use_charter else ""
    digest = sha256_bytes(rules.encode("utf-8"))[:16] if rules else None
    told = last_told(home, spec.conversation_id, "shared_rules") if spec.conversation_id else {None}
    if told == {digest}:
        section = None
    elif rules:
        section = "\n\n".join(["# The user's shared rules", *([SHARED_RULES_REPLACED] if spec.conversation_id else []),
                               SHARED_RULES, rules])
    else:
        section = f"# The user's shared rules: withdrawn\n\n{SHARED_RULES_WITHDRAWN}"
    return section, {"sha256": digest, "in_this_message": section is not None} if digest or section else None


class ProviderRecovered(Exception):
    """A consultation's follow-up found the provider no longer in Restricted Mode: its conversation continues
    under the ordinary rules (RunSpec.if_recovered). Raised before anything is made or sent."""


def compose_prompt(brief: str, charter: str | None, *, continuation: bool, context: str | None = None,
                   shared: str | None = None, purpose: str = "follow-up", consultation: bool = False) -> str:
    """Charter, the user's shared rules, the environment context, then the brief. A follow-up has its note, what
    has changed (the context stays the opening section, then the rules) and the brief. Without the charter
    (diagnostic runs) the brief is sent exactly as written. A consultation's follow-up says that
    Restricted Mode still applies, unless its context says that it begins (0.12.0)."""
    ctx = f"{context.strip()}\n\n---\n\n" if context else ""
    rules = f"{shared}\n\n---\n\n" if shared else ""
    if charter is None:
        prompt = brief
    elif continuation:
        note = (CONSULTATION_NOTES if consultation else CONTINUATION_NOTES).get(purpose, CONTINUATION_NOTE)
        if consultation and not context:
            note = note[:-1] + CONSULTATION_STILL_APPLIES + ")"
        prompt = f"{note}\n\n---\n\n{ctx}{rules}# Follow-up from Claude\n\n{brief.strip()}\n"
    else:
        prompt = f"{charter.strip()}\n\n---\n\n{rules}{ctx}# Task brief\n\n{brief.strip()}\n"
    if prompt.lstrip().startswith(("/", "!")):
        prompt = SLASH_GUARD + prompt  # never let a brief run as a slash command or shell escape
    if prompt.startswith("-"):
        prompt = "\n" + prompt  # never let a prompt look like a command-line flag
    return prompt


@dataclass
class RunSpec:
    agent_name: str
    cfg: dict
    model: str
    access: str
    timeout_s: int
    workspace: Path
    add_dirs: list[str]
    label: str | None
    use_charter: bool
    brief_text: str
    conversation_id: str | None = None
    parent_run_id: str | None = None
    inherited_dirs: list[dict] = field(default_factory=list)   # from Claude's settings, with source
    inherit_dirs: bool = True           # the task follows Claude's additionalDirectories (not --no-inherit-dirs)
    context: str | None = None                                 # Environment section or update note
    setup_warnings: list[str] = field(default_factory=list)
    purpose: str = "initial"            # initial, follow-up, requirement-resolved, permission-resolved, retry
    parent_result: dict | None = None   # the parent run's result, for chain diagnostics
    policy: dict | None = None          # summary of the governance consistency check
    shared_rules: str = ""              # the user's shared rules as that check found them (policy.shared_rules)
    effort: str | None = None           # reasoning effort, for CLIs that set it apart from the model
    usage_alert: dict | None = None     # {"tokens", "source"[, "set_in_run"]} from --usage-alert; None: registry
    usage_limit: dict | None = None     # the same from --usage-limit (the approval tier); None: registry
    usage_gate: dict | None = None      # the continuation's usage check before the run (cli.usage_gate)
    render: bool = False                # run a render broker for this run (--render, H6)
    exit_mode: str = "standard"         # process exit status: "standard" or "background" (--background, 0.11.0)
    # 0.12.0: the one confirmed break a targeted recheck the user approved sets aside (doctor --recheck-break),
    # the build that break belongs to (the launch is held if another build is in use), and the file the
    # recheck's boundary probe asks the agent to write (its attempt and refusal are read from the run)
    recheck_break: str | None = None
    expected_build: str | None = None
    recheck_probe: str | None = None
    # 0.12.0 B2.1: the user's one-off acceptance of a control that cannot be verified (--accept-unverified),
    # in the user's words: for this delegation only (a retry or continuation needs its own), never recorded
    # as evidence, never clearing a break
    accept_unverified: str | None = None
    # 0.12.0 (final): a restricted consultation (run --consult; kept by its continuations and retries), the
    # owner's acceptance of it (--accept-consultation; it holds for the consultation's conversation, so a
    # continuation or retry carries the parent's, with the run it was given in and its conditions, in
    # consultation_accepted), and the empty temporary folder the CLI works in for it (made at launch; the
    # workspace stays the caller's project for the records, the continuation checks and the monitoring
    # decision)
    consultation: bool = False
    accept_consultation: str | None = None
    consultation_accepted: dict | None = None
    agent_cwd: Path | None = None
    # Restricted Mode begins ("began") or ends ("ended") within this conversation with this follow-up, and the
    # ordinary continuation to launch instead when a consultation's follow-up finds the provider recovered
    mode_change: str | None = None
    if_recovered: Callable[[], "RunSpec"] | None = None

    @property
    def operation(self) -> str:
        """start (a new conversation) or resume (a continuation), for the compatibility checks."""
        return "resume" if self.conversation_id else "start"

    @property
    def driver(self) -> Driver:
        return DRIVERS[self.cfg["driver"]]

    def invocation(self, run_dir: Path, add_dirs: list[str] | None = None) -> Invocation:
        return Invocation(model=self.model, effort=self.effort,
                          profile_args=self.cfg["access_profiles"][self.access],
                          add_dirs=list(self.add_dirs if add_dirs is None else add_dirs),
                          conversation_id=self.conversation_id, timeout_s=self.timeout_s,
                          workspace=self.cwd, run_dir=run_dir)

    @property
    def cwd(self) -> Path:
        """Where the agent CLI works: the workspace, or a consultation's empty temporary folder."""
        return self.agent_cwd or self.workspace


def read_brief(path: Path) -> str:
    if not path.is_file():
        raise XagentError("usage_error", f"brief file not found: {path}")
    data = path.read_bytes()
    if len(data) > MAX_BRIEF_BYTES:
        raise XagentError("usage_error", f"brief file is larger than {MAX_BRIEF_BYTES} bytes: {path}")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise XagentError("usage_error", f"brief file is not valid UTF-8 ({exc}): {path}") from None
    if "\x00" in text:
        raise XagentError("usage_error", f"brief file contains NUL characters: {path}")
    if not text.strip():
        raise XagentError("usage_error", f"brief file is empty: {path}")
    return text


def git_top(folder: Path) -> Path | None:
    """The Git top level of a folder, or None outside a repository (or without Git)."""
    git = find_git()
    top = git.run(["rev-parse", "--show-toplevel"], folder) if git else None
    return Path(top.strip()).resolve() if top else None


def resolve_workspace(arg: str | None) -> Path:
    if arg:
        path = Path(arg).expanduser()
        if not path.is_dir():
            raise XagentError("usage_error", f"workspace is not a directory: {arg}")
        return path.resolve()
    cwd = Path.cwd()
    return git_top(cwd) or cwd.resolve()


def same_folder(a: Path | None, b: Path | None) -> bool:
    if a is None or b is None:
        return a is b
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def inside(child: Path, folder: Path) -> bool:
    c, f = os.path.normcase(str(child)), os.path.normcase(str(folder)).rstrip("\\/")
    return c == f or c.startswith(f + os.sep)


def check_caller_workspace(recorded: Path, workspace_arg: str | None, run_id: str) -> None:
    """G1 (0.11.2): continue and retry work only from the run's own project, or with --workspace naming
    exactly the run's workspace. Checked before anything is launched or recorded, so a refusal leaves the
    run and its conversation as they were. The workspace is never taken from the record to clear a
    mismatch: an intentional call from elsewhere names it, from the task."""
    fix = ("Run the command from that project (a subfolder is fine), or, if the task is authorised to work "
           "there from here, pass --workspace with the project folder as the task names it, never copied "
           "from the run record or from this message. For work in the current project, start a new run.")
    if workspace_arg:
        explicit = resolve_workspace(workspace_arg)
        if not same_folder(explicit, recorded):
            raise XagentError("workspace_mismatch", f"--workspace {explicit} is not the workspace of run {run_id} "
                              f"({recorded}): a run continues only in its own workspace. Nothing was launched "
                              "and the run is unchanged. " + fix)
        return
    try:
        cwd = Path.cwd().resolve()
        here, there = git_top(cwd), git_top(recorded)
    except OSError as exc:
        raise XagentError("workspace_mismatch", f"the current project could not be established ({exc}), so run "
                          f"{run_id} ({recorded}) was not continued. Nothing was launched. " + fix) from None
    if inside(cwd, recorded) and same_folder(here, there):
        return
    project = f"project {here}" if here else "a folder outside any Git repository"
    raise XagentError("workspace_mismatch", f"run {run_id} belongs to {recorded}, but this call comes from {cwd} "
                      f"({project}). Nothing was launched and the run is unchanged. " + fix)


def resolve_dirs(dirs: list[str] | None) -> list[str]:
    out = []
    for d in dirs or []:
        path = Path(d).expanduser()
        if not path.is_dir():
            raise XagentError("usage_error", f"--add-dir is not a directory: {d}")
        out.append(str(path.resolve()))
    return out


def cmdline_length(argv: list[str]) -> int:
    if IS_WINDOWS:
        return len(subprocess.list2cmdline(argv).encode("utf-16-le")) // 2
    return sum(len(a.encode("utf-8")) + 1 for a in argv)


def plan_command(spec: RunSpec, exe: list[str], prompt: str, run_dir: Path) -> tuple[list[str], str, str | None]:
    """Choose how the prompt travels, as the driver allows: through stdin, as one argument,
    or through prompt.md. Returns (argv, transport, prompt argument or None)."""
    driver = spec.driver
    if driver.prompt_transport == "stdin":
        argv = driver.build_command(exe, spec.invocation(run_dir), None)
        if cmdline_length(argv) > MAX_INLINE_CMDLINE:
            raise XagentError("usage_error", "the command line is too long (too many or too long --add-dir paths)")
        return argv, "stdin", None
    argv = driver.build_command(exe, spec.invocation(run_dir), prompt)
    if cmdline_length(argv) <= MAX_INLINE_CMDLINE:
        return argv, "argv", prompt
    if spec.consultation:
        # A consultation sends its material directly: never through prompt.md and a grant of the run folder,
        # which the agent would have to read with its tools (0.12.0, final pass).
        raise XagentError("usage_error", f"this consultation's prompt ({len(prompt):,} characters with the charter and "
                                         f"any shared rules) is too long for {driver.cli_label}'s command line, and a "
                                         "consultation sends its material directly, never through a file the agent would "
                                         "have to read: shorten the material, or divide it over this consultation's "
                                         "follow-ups")
    pointer = FILE_POINTER_TEMPLATE.format(path=run_dir / "prompt.md")
    argv = driver.build_command(exe, spec.invocation(run_dir, [*spec.add_dirs, str(run_dir)]), pointer)
    if cmdline_length(argv) > MAX_INLINE_CMDLINE:
        raise XagentError("usage_error", "the command line is too long even with the prompt in a "
                                         "file (too many or too long --add-dir paths)")
    return argv, "file", pointer


def displayed_argv(argv: list[str], prompt_arg: str | None, transport: str) -> list[str]:
    if transport in ("file", "stdin"):
        return list(argv)
    return [f"<prompt: {len(prompt_arg)} characters, see prompt.md>" if a is prompt_arg else a for a in argv]


def classify_error(proc: ProcResult, report: AgentReport, stderr_text: str,
                   spec: RunSpec, grace: float) -> XagentError | None:
    agent_err = report.agent_error
    status = report.agent_status
    evidence = " ".join(filter(None, [agent_err, stderr_text[-2000:], str(status or "")]))
    cause = suspect_cause(evidence)
    retryable = cause in ("timeout", "quota", "network")
    if proc.interrupted:
        return XagentError("interrupted", "the run was interrupted (Ctrl+C or Ctrl+Break); the agent's process "
                                          "tree was stopped and the output received until then is in the record")
    if proc.timed_out:
        extra = f" plus {grace:g} s grace" if grace else ""
        return XagentError("timeout", f"no result within {spec.timeout_s} s{extra}; "
                                      "the agent's process tree was stopped", retryable=True)
    if proc.returncode != 0:
        msg = agent_err or spec.driver.error_line(stderr_text) or "no error message"
        if cause == "timeout":
            return XagentError("timeout", f"agent CLI exited with code {proc.returncode}: {msg}",
                               basis="heuristic", suspected_cause=cause, retryable=True)
        return XagentError("agent_cli_error", f"agent CLI exited with code {proc.returncode}: {msg}",
                           suspected_cause=cause, retryable=retryable)
    if not report.parsed:
        return XagentError("invalid_output", f"the agent CLI's output was not {spec.driver.output_description}",
                           suspected_cause=cause)
    if report.status != SUCCESS:
        # (0.12.0 B2.1: a status the driver does not recognise is None: no end of the turn, not a reported failure)
        msg = (f"agent reported status {status!r}" if report.status is not None else
               f"the agent CLI's output gives no end of the turn that xagent recognises (status {status!r})") \
            + (f": {agent_err}" if agent_err else "")
        if cause == "timeout":
            return XagentError("timeout", msg, basis="heuristic", suspected_cause=cause, retryable=True)
        return XagentError("agent_failed", msg, suspected_cause=cause, retryable=retryable)
    return None


def reply_warnings(sections: dict, task_status: str | None, status_detail: str | None,
                   requirements: list[dict]) -> list[str]:
    """Warnings about a reply that does not follow the charter's reply format."""
    warnings = []
    missing = [s for s in REQUIRED_SECTIONS if s not in sections
               and not (s == "Requirements" and "Infrastructure requests" in sections)]
    if missing:
        warnings.append("the reply lacks the charter section(s) " + ", ".join(missing)
                        + ", so the task status, requirements or limitations may be incomplete")
    if task_status == "unrecognised":
        warnings.append(f"the Status section does not say completed, paused, partial or not completed: "
                        f"{status_detail}")
    current = [r for r in requirements if is_current(r)]
    if task_status == "paused" and not current:
        warnings.append("the agent paused but listed no requirement for the current task"
                        + (" (only requirements for a later stage)" if requirements else "")
                        + "; read its reply for what it needs")
    untimed = [r for r in current if r["severity"] == "blocking" and r.get("timing_basis") == "default"]
    if task_status == "completed" and untimed:
        warnings.append(f"the agent reports the task completed but lists {len(untimed)} blocking requirement(s) "
                        "without a timing; they count as current (needs input). If the agent's reply places "
                        "them in a later stage, they are future requirements: confirm with the agent when "
                        "unclear. xagent does not reclassify them")
    return warnings


def denial_warning(response: str | None, sections: dict, requirements: list[dict]) -> str:
    """The warning for denied or blocked actions that no current requirement answers.

    The caller decides when it applies (no error, a permission limitation, no current requirement).
    It says what xagent found and claims no more (0.11.4, R-RUN-02): without a reply, or without a
    Requirements (or Infrastructure requests) section, xagent could read no requirement, which does
    not show that the agent has none. Requirements for a later stage are counted, not suppressed:
    a current need may be mis-tagged as future.
    """
    if response is None or not response.strip():
        found = "the agent returned no reply, so xagent could read no requirement"
    elif not any(s in sections for s in REQUIREMENT_SECTIONS):
        found = "the reply has no Requirements section, so xagent could read no requirement"
    elif requirements:   # none is current (the caller's condition), so all are for a later stage
        found = f"the agent reported {len(requirements)} requirement(s) for a later stage and none for the current task"
    else:
        found = "the agent reported no requirement"
    return f"denied or blocked actions were detected but {found}; check whether the result relies on a workaround"


def denial_stop_requirement(denied: list[str], limitations: list[dict]) -> dict:
    """The requirement for a turn the agent CLI ended without a reply after a denial.

    Observed with agy 1.5.32 in headless mode: a tool action that needs an approval it cannot
    ask for is auto-denied, and the turn ends with status SUCCESS, exit code 0 and an empty
    response, so the rest of the task is not done. Claude resolves it and continues.
    """
    steps = [l["evidence"] for l in limitations
             if l["kind"] == "permission" and l.get("basis") == "transcript" and l.get("evidence")]
    text = (f"the agent CLI auto-denied {', '.join(denied) or 'a tool action'} and ended the turn "
            "without a reply, so the rest of the task was not done"
            + (f" (denied step: {steps[0][:300]})" if steps else "")
            + ". Claude decides: give the access (an additional directory for the target, or an allow "
              "rule in the access profile) and continue the conversation, or continue it and tell the "
              "agent to go on without that action.")
    return {"severity": "blocking", "timing": "current", "timing_basis": "xagent", "text": text,
            "section": "agent CLI"}


def decide_outcome(error: XagentError | None, task_status: str | None, requirements: list[dict],
                   limitations: list[dict]) -> tuple[str, int, list[str]]:
    """Return (outcome, exit code, reasons). Precedence: failed, needs_input, incomplete,
    success_with_limitations, success. Handovers are not requirements and never count. Only
    requirements of the current task count: one for a later stage (timing "future"), whatever its
    importance, is recorded for that stage and does not affect this run's outcome."""
    if error is not None:
        return "failed", error.exit_code, ["error: " + error.kind]
    counts = Counter(r["severity"] for r in requirements if is_current(r))
    reasons = []
    if task_status == "paused":
        reasons.append("the agent paused for Claude")
    if counts["blocking"]:
        reasons.append(f"{counts['blocking']} blocking requirement(s)")
    if reasons:
        return "needs_input", EXIT_NEEDS_INPUT, reasons
    incomplete = []
    if task_status in ("partial", "not_completed"):
        incomplete.append(f"task status: {task_status}")
    if any(l["kind"] == "empty_response" for l in limitations):
        incomplete.append("the agent returned no reply")
    for severity in ("quality", "unspecified"):
        if counts[severity]:
            reasons.append(f"{counts[severity]} {severity} requirement(s)")
    if limitations:
        kinds = Counter(l["kind"] for l in limitations)
        reasons.append("limitations: " + ", ".join(f"{k} x{n}" for k, n in sorted(kinds.items())))
    if incomplete:
        return "incomplete", EXIT_INCOMPLETE, incomplete + reasons
    if reasons:
        return "success_with_limitations", EXIT_LIMITATIONS, reasons
    return "success", EXIT_OK, []


def compatibility(cli_version: str | None, cfg: dict) -> dict | None:
    """Compare the agent CLI's version with the versions validated for this integration."""
    validated = cfg.get("validated_cli_versions") or []
    if not validated:
        return None
    found = bool(cli_version) and any(re.search(rf"(?<![\d.]){re.escape(v)}(?![\d.])", cli_version)
                                      for v in validated)
    status = "validated" if found else ("unknown" if not cli_version else "unvalidated")
    return {"observed": cli_version, "validated": validated, "status": status,
            "recommended_checks": [] if found else list(cfg.get("compatibility_checks") or [])}


def _open_requirements(result: dict | None) -> list[str]:
    return [" ".join(r["text"].lower().split()) for r in (result or {}).get("requirements") or []
            if r.get("severity") in ("blocking", "quality", "unspecified") and is_current(r)]


def additional_dir_changes(diffs: list[tuple[dict, list[dict]]], ev: RunEvidence,
                           limitations: list[dict], warnings: list[str]) -> list[dict]:
    """Attribute the changes in each additional directory with the same evidence rules as the
    workspace's, labelling every finding with its directory."""
    out = []
    for dir_changes, dir_events in diffs:
        label = f"in additional directory {dir_changes['directory']}"
        findings, dir_warnings = attribute_events(dir_events, dir_changes, ev)
        for finding in findings:
            finding["detail"] = f"{label}: {finding['detail']}"
            finding["directory"] = dir_changes["directory"]
        limitations += findings
        warnings += [f"{label}: {w}" for w in dir_warnings]
        if not dir_changes.get("tracked"):
            warnings.append(f"{label}: {dir_changes['reason']}")
        elif dir_changes.get("unreadable_count"):
            warnings.append(f"{label}: {dir_changes['unreadable_count']} item(s) could not be read, so changes "
                            "to them were not tracked")
        out.append(dir_changes)
    return out


def _progressed(result: dict | None) -> bool:
    result = result or {}
    changes = result.get("workspace_changes") or {}
    return (result.get("task_status") == "completed" or bool(changes.get("changed_count"))
            or any(d.get("changed_count") for d in changes.get("additional_dirs") or []))


def chain_summary(parent: dict | None, current: dict, limits: dict) -> tuple[dict, list[dict]]:
    """Totals over a task's chain of runs (a run and its continuations and retries), and
    coordination alerts: repeated failures or requirements, no progress, long or costly chains."""
    p = parent or {}
    pc = p.get("chain") or {}
    if parent is not None and not pc:  # a parent recorded before chains existed: its own figures
        pc = {"runs": 1, "total_tokens": (p.get("usage") or {}).get("total_tokens") or 0,
              "wall_s": (p.get("timing") or {}).get("wall_s") or 0,
              "same_error_runs": 1 if p.get("error") else 0, "requirement_repeats": 1 if _open_requirements(p) else 0,
              "no_progress_runs": 0 if _progressed(p) else 1}
    error_kind = (current.get("error") or {}).get("kind")
    same_error = (pc.get("same_error_runs", 0) + 1 if error_kind and error_kind == (p.get("error") or {}).get("kind")
                  else (1 if error_kind else 0))
    now_reqs, before_reqs = _open_requirements(current), _open_requirements(parent)
    repeated = any(difflib.SequenceMatcher(None, a, b).ratio() >= 0.85 for a in now_reqs for b in before_reqs)
    requirement_repeats = pc.get("requirement_repeats", 0) + 1 if repeated else (1 if now_reqs else 0)
    no_progress = 0 if _progressed(current) or error_kind else pc.get("no_progress_runs", 0) + 1
    ta = current.get("token_accounting") or {}
    # the run's figure with its native subagents' share where they were read (0.10.0)
    run_threshold = (((ta.get("combined") or {}).get("run") or ta.get("run") or {}).get("threshold_tokens"))
    if pc and "threshold_tokens" not in pc:   # earlier runs recorded before 0.9.0: their figures are unknown
        base_threshold, base_unknown = 0, pc.get("runs", 0)
    else:
        base_threshold, base_unknown = pc.get("threshold_tokens") or 0, pc.get("threshold_unknown_runs", 0)
    chain = {
        "root_run_id": current["root_run_id"],
        "runs": pc.get("runs", 0) + 1,
        "total_tokens": (pc.get("total_tokens") or 0) + ((current.get("usage") or {}).get("total_tokens") or 0),
        # threshold tokens (tokens.py) of the chain's runs whose own figure is known; a run without
        # one (a timeout, say) is counted in threshold_unknown_runs, and its tokens may be in a later
        # run's difference
        "threshold_tokens": base_threshold + (run_threshold or 0),
        "threshold_unknown_runs": base_unknown + (0 if run_threshold is not None else 1),
        "wall_s": round((pc.get("wall_s") or 0) + ((current.get("timing") or {}).get("wall_s") or 0), 1),
        "same_error_runs": same_error, "requirement_repeats": requirement_repeats,
        "no_progress_runs": no_progress,
    }
    alerts = []
    if same_error >= limits["identical_failures"]:
        alerts.append({"kind": "repeated_failure", "detail": f"the same failure ({error_kind}) in {same_error} "
                       "consecutive runs: do not retry again; report it to the user"})
    if requirement_repeats >= limits["repeated_requirement"]:
        alerts.append({"kind": "repeated_requirement", "detail": f"the agent reported the same requirement in "
                       f"{requirement_repeats} consecutive runs: check the resolution, or escalate to the user"})
    if no_progress >= limits["no_progress_runs"]:
        alerts.append({"kind": "no_progress", "detail": f"{no_progress} consecutive runs changed no file and "
                       "did not complete the task: reconsider the approach, or consult the user"})
    if chain["runs"] >= limits["chain_runs"]:
        alerts.append({"kind": "long_chain", "detail": f"{chain['runs']} runs in this task: check that the "
                       "collaboration is still productive"})
    alert = usage_alert_for(ta, chain, limits, current.get("cache_diagnostics"))
    if alert:
        alerts.append(alert)
    return chain, alerts


def usage_alert_for(ta: dict, chain: dict, limits: dict, cache_diag: dict | None = None) -> dict | None:
    """The usage alert of a run, from the conversation's combined figure (the agent and its native
    subagents; the agent's own, or the task chain's, where that is all that is known): usage_limit at
    or above the approval threshold, usage_review at or above the review threshold. With cache
    diagnostics, the alert also says how much of the conversation's uncached input came from low-cache
    requests (0.11.0, D142), for Claude's review: nothing is subtracted from the figure."""
    combined = (ta.get("combined") or {}).get("conversation") or {}
    own = ta.get("conversation") or {}
    if combined.get("threshold_tokens") is not None:
        figure, scope, complete = combined["threshold_tokens"], "conversation, native subagents included", \
            combined.get("complete")
    elif own.get("threshold_tokens") is not None:
        figure, scope, complete = own["threshold_tokens"], "conversation", own.get("complete")
    else:
        figure, scope, complete = chain["threshold_tokens"], "task", None
    review, approval = limits["conversation_threshold_tokens"], limits["conversation_limit_tokens"]
    suffix = ""
    if complete is False:
        suffix = ("; this is a lower bound: " + ("; ".join((ta.get("combined") or {}).get("notes") or [])
                                               or "runs that reported no usage are left out"))
    measure = (f"{figure:,} threshold tokens (uncached input + output) in this {scope}: an operational alert, not "
               "a cost or quota measure")
    cache_ctx = cache.alert_context(cache_diag, figure)
    suffix += cache.alert_sentence(cache_ctx)
    if figure >= approval:
        source = (ta.get("limit") or {}).get("source", "registry")
        return {"kind": "usage_limit", "tokens": figure, "threshold": approval, "cache": cache_ctx, "detail": (
            f"{measure}, at or above the approval threshold of {approval:,} ({source}). Ask the user before this "
            "conversation continues; continue or retry it only with --usage-approved quoting the user's approval"
            + suffix)}
    if figure >= review:
        source = (ta.get("alert") or {}).get("source", "registry")
        return {"kind": "usage_review", "tokens": figure, "threshold": review, "cache": cache_ctx, "detail": (
            f"{measure}, at or above the review threshold of {review:,} ({source}). Assess progress, the work "
            "remaining, any repetition and whether further consumption is justified; continue or retry it only "
            "with --usage-review stating that assessment (no user approval needed below "
            f"{approval:,})" + suffix)}
    return None


def alert_in_force(spec: RunSpec, run_id: str) -> dict:
    """The review threshold for this run: --usage-alert (given now or earlier in the chain), else
    the registry's conversation_threshold_tokens."""
    if spec.usage_alert:
        return {"set_in_run": run_id, **spec.usage_alert}
    return {"tokens": coordination_limits(spec.cfg)["conversation_threshold_tokens"], "source": "registry"}


def limit_in_force(spec: RunSpec, run_id: str) -> dict:
    """The approval threshold for this run: --usage-limit (given now or earlier in the chain), else
    the registry's conversation_limit_tokens."""
    if spec.usage_limit:
        return {"set_in_run": run_id, **spec.usage_limit}
    return {"tokens": coordination_limits(spec.cfg)["conversation_limit_tokens"], "source": "registry"}


def read_subagents(driver: Driver, options: dict, conversation_id: str, env: dict[str, str] | None,
                   reported: dict | None) -> tuple[dict | None, list[str]]:
    """The driver's reading of the conversation's native subagents (None: it has no reader), and
    warnings. A reader that fails is reported, never allowed to fail the run."""
    try:
        reading = driver.read_subagents(SubagentContext(options=options, conversation_id=conversation_id,
                                                        env=env, reported_usage=reported))
    except Exception as exc:  # report, never swallow: the run's own result stands
        return ({"reader": None, "status": "unknown", "children": [],
                 "notes": [f"the subagent reader failed: {type(exc).__name__}: {exc}"]},
                [f"native subagents could not be read ({type(exc).__name__}: {exc}): their usage is unknown, so "
                 "the combined figures are lower bounds"])
    warnings = []
    if reading and reading.get("status") in ("partial", "unknown"):
        warnings.append(f"native subagent usage is {reading['status']}: " + "; ".join(reading.get("notes") or [])[:600]
                        + " (the combined figures are lower bounds)")
    return reading, warnings


def read_cache_diagnostics(driver: Driver, options: dict, conversation_id: str | None, env: dict[str, str] | None,
                           before: dict, started: str, run_figures: dict | None,
                           run_dir: Path) -> tuple[dict, list[str]]:
    """The run's cache diagnostics (cache.py), read-only from the CLI's per-request records after the
    run, and warnings. The run's requests are written to cache_requests.jsonl in the run folder. A
    reader that fails is reported, never allowed to fail the run; nothing here changes the run's
    token accounting, outcome or exit code (0.11.0, D142)."""
    if not conversation_id:
        return cache.unavailable("the run has no conversation id, so the CLI's records of it cannot be found"), []
    try:
        reading = driver.read_requests(RequestContext(options=options, conversation_id=conversation_id, env=env,
                                                      before=before))
        # Read straight after the run: every request recorded since the agent CLI started is the run's.
        diag, rows = cache.diagnostics(reading, driver.usage_semantics, run_started=started, run_figures=run_figures)
    except Exception as exc:  # report, never swallow: the run's own result stands
        message = f"{type(exc).__name__}: {exc}"
        return (cache.unavailable(f"the request reader failed: {message}"),
                [f"cache diagnostics could not be read ({message}); token accounting is unaffected"])
    warnings = []
    if rows:
        with (run_dir / "cache_requests.jsonl").open("w", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        diag["requests_file"] = str(run_dir / "cache_requests.jsonl")
    check = diag.get("accounting_check") or {}
    explained = check.get("explained_by")
    if check.get("status") == "mismatch" and explained:
        warnings.append(f"cache diagnostics: compaction request not in the CLI's run totals (D144): {explained['ref']} "
                        f"(input {explained.get('input_total')}, uncached {explained.get('input_uncached')}, output "
                        f"{explained.get('output')}), recorded immediately before a context compaction, is in the "
                        "CLI's request records but not in the run totals it reports; token_accounting is unchanged "
                        "and is lower by these counts")
    elif check.get("status") == "mismatch":
        warnings.append("cache diagnostics: " + check["detail"])
    return diag, warnings


def usage_delta(totals: dict, previous: dict | None) -> tuple[dict | None, str | None]:
    """A continuation's own usage: the conversation totals the agent CLI reports, minus the
    totals recorded after the conversation's previous run. Returns (usage or None, warning)."""
    if not totals.get("total_tokens"):
        return dict(totals), None           # nothing used (e.g. the run failed before starting)
    if previous is None:
        return None, ("this continuation's own usage is unknown: no earlier run of the conversation "
                      "with recorded usage was found; conversation_usage holds the agent CLI's totals")
    before = previous["usage"]
    delta = {k: v - before[k] for k, v in totals.items()
             if isinstance(v, (int, float)) and not isinstance(v, bool)
             and isinstance(before.get(k), (int, float)) and not isinstance(before.get(k), bool)}
    if any(v < 0 for v in delta.values()):
        return None, (f"this continuation's own usage is unknown: the agent CLI's totals are lower than "
                      f"after run {previous['run_id']}, so it may not report usage cumulatively; "
                      "conversation_usage holds what it reported")
    return delta, None


def truncate_for_echo(result: dict) -> dict:
    shown = dict(result)
    response = shown.get("response")
    if isinstance(response, str) and len(response) > ECHO_LIMIT:
        shown["response"] = (response[:ECHO_LIMIT] + f"\n\n[... truncated: {len(response)} characters "
                             f"in total; full text: xagent show {result['run_id']} --part response]")
        shown["response_truncated"] = True
    return shown


@dataclass
class Prepared:
    """A run planned without running anything or writing anything (execute's first step)."""
    exe: list[str]
    run_id: str
    run_dir: Path
    home: Path
    prompt: str
    argv: list[str]
    transport: str
    prompt_arg: str | None
    shown: list[str]
    grace: float
    env: dict[str, str] | None
    env_record: dict
    charter_meta: dict | None
    shared_meta: dict | None
    render_plan: dict | None


def prepare(spec: RunSpec) -> Prepared:
    driver = spec.driver
    exe = resolve_executable(spec.cfg["executable"])
    charter_text, charter_meta = load_charter() if spec.use_charter else (None, None)
    if charter_text is not None:
        # The charter's Restricted Mode section reaches only a consultation xagent started (0.12.0, D168).
        charter_text = charter_for(charter_text, consultation=spec.consultation)
        if spec.consultation:
            charter_meta = {**charter_meta, "restricted_section": True}
    if spec.consultation and spec.agent_cwd is None:
        spec.agent_cwd = Path(CONSULTATION_FOLDER_NOTE)   # a placeholder until the launch makes the folder
    home = xagent_home()
    run_id = new_run_id(spec.agent_name)
    run_dir = run_dir_for(home, run_id)
    render_plan = None
    context = spec.context
    if spec.consultation and spec.mode_change == "began" and charter_text is not None:
        context = restricted_mode_begins(restricted_section(charter_text))
    if spec.render:
        render_plan = {**render_integration.check_available(spec.access),
                       "spool": render_integration.spool_relative(run_id)}
        note = render_integration.agent_note(render_plan["python"], run_id)
        context = f"{context.strip()}\n\n{note}" if context else note
    shared, shared_meta = shared_rules_section(spec, home)
    prompt = compose_prompt(spec.brief_text, charter_text, continuation=bool(spec.conversation_id), context=context,
                            shared=shared, purpose=spec.purpose, consultation=spec.consultation)
    argv, transport, prompt_arg = plan_command(spec, exe, prompt, run_dir)
    shown = displayed_argv(argv, prompt_arg, transport)
    grace = float(spec.cfg.get("kill_grace_s", 30))
    env, env_record = driver.run_environment(spec.cfg)
    spec.setup_warnings = [*spec.setup_warnings,
                           *driver.prompt_warnings(prompt, spec.cfg["access_profiles"][spec.access])]
    return Prepared(exe=exe, run_id=run_id, run_dir=run_dir, home=home, prompt=prompt, argv=argv,
                    transport=transport, prompt_arg=prompt_arg, shown=shown, grace=grace, env=env,
                    env_record=env_record, charter_meta=charter_meta, shared_meta=shared_meta, render_plan=render_plan)


def execute(spec: RunSpec, dry_run: bool) -> int:
    p = prepare(spec)
    if dry_run:
        # Nothing is run and nothing is written: the brief comes from what is already recorded.
        brief = compat.stored_brief(p.home, spec.agent_name, spec.cfg, spec.driver, operation=spec.operation,
                                    access=spec.access, availability=compat.NOT_CHECKED,
                                    availability_reason="dry run: no provider command was run", stage="dry_run",
                                    args=p.argv[len(p.exe):])
        # A consultation's continuation: the plan shown is the consultation's, but the launch decides whether the
        # provider is still restricted (B4 C3; 0.12.0, D172). Said where it is read, without any provider query.
        unassessed = spec.consultation and spec.if_recovered is not None
        warnings = list(spec.setup_warnings)
        if unassessed:
            warnings.append("Restricted Mode was not reassessed in this dry run: the plan shown is the consultation's; "
                            "if the launch finds the provider recovered, this conversation continues under the "
                            "ordinary rules instead (read-only, in the workspace, with the ordinary directories)")
        compat.write_brief(brief, "dry run, nothing checked or sent" + ("; Restricted Mode not reassessed"
                                                                         if unassessed else ""))
        print_json({"schema": "xagent.dry_run/2", "dry_run": True, "agent": spec.agent_name,
                    "model": spec.model, "effort": spec.effort, "access": spec.access, "workspace": str(spec.workspace),
                    "add_dirs": spec.add_dirs, "inherited_dirs": spec.inherited_dirs,
                    "inherit_dirs": spec.inherit_dirs,
                    "warnings": warnings, "timeout_s": spec.timeout_s, "transport": p.transport,
                    "prompt_chars": len(p.prompt), "charter": p.charter_meta, "shared_rules": p.shared_meta,
                    "conversation_id": spec.conversation_id, "parent_run_id": spec.parent_run_id,
                    "purpose": spec.purpose, "policy": spec.policy, "usage_gate": spec.usage_gate,
                    "usage_thresholds": {"review": alert_in_force(spec, "(dry run)"),
                                         "approval": limit_in_force(spec, "(dry run)")},
                    "argv": p.shown, "cwd": str(spec.cwd), "environment": p.env_record,
                    "render": p.render_plan, "process_exit_mode": spec.exit_mode,
                    "run_dir": f"{p.run_dir} (not created in a dry run)",
                    **({"consultation": consultation_plan(spec)} if spec.consultation else {}),
                    "dispatched": False, "provider_brief": [brief]})
        return EXIT_OK
    result = _launch_checked(spec, p)
    print_json(truncate_for_echo(result))
    return result["process_exit"]["code"]


def launch(spec: RunSpec) -> dict:
    """Run without printing the result (a targeted recheck, cli.cmd_recheck); refusals before dispatch
    raise XagentError as for execute."""
    return _launch_checked(spec, prepare(spec))


def _launch_checked(spec: RunSpec, p: Prepared) -> dict:
    """launch_prepared, assessed once more (under a new run id) when the agent CLI's build changed between
    its checks and the dispatch. One launch attempt has one allowance of build changes, shared by the checks
    and the last identity check before dispatch (0.12.0 B2): a second change stops it. Nothing is sent before.
    A consultation's follow-up that finds the provider no longer in Restricted Mode is launched instead as the
    ordinary continuation of its conversation, assessed under the ordinary rules (D169)."""
    try:
        return _launch_attempt(spec, p)
    except ProviderRecovered:
        ordinary = spec.if_recovered()
        sys.stderr.write("xagent: the provider is no longer in Restricted Mode here: the conversation continues under "
                         f"the ordinary rules ({ordinary.access} access, in the workspace)\n")
        sys.stderr.flush()
        return _launch_attempt(ordinary, prepare(ordinary))


def _launch_attempt(spec: RunSpec, p: Prepared) -> dict:
    warnings_before = list(spec.setup_warnings)
    try:
        return launch_prepared(spec, p, changes_allowed=1)
    except compat.PreDispatchRefusal as exc:
        if exc.final:
            raise
        spec.setup_warnings = warnings_before
        sys.stderr.write("xagent: the agent CLI changed just before dispatch: its checks are made once more\n")
        sys.stderr.flush()
        again = prepare(spec)
        spec.setup_warnings = list(dict.fromkeys(spec.setup_warnings))   # prepare adds the prompt's warnings again
        return launch_prepared(spec, again, changes_allowed=exc.changes_left)


def launch_prepared(spec: RunSpec, p: Prepared, changes_allowed: int = 1) -> dict:
    """The compatibility checks, then the run and its records. A launch refused by the checks raises
    XagentError (with the provider brief) before anything is written or sent."""
    driver = spec.driver
    exe, run_id, run_dir, home, argv = p.exe, p.run_id, p.run_dir, p.home, p.argv
    transport, prompt, shown, grace, env, env_record = p.transport, p.prompt, p.shown, p.grace, p.env, p.env_record
    charter_meta, render_plan = p.charter_meta, p.render_plan
    # B2.1: whether file changes in the workspace are detected (the core monitoring of the read-only boundary);
    # the snapshot before dispatch confirms it.
    monitoring = change_detection(find_git(), spec.workspace)
    assessment = compat.assess_launch(home, spec.agent_name, spec.cfg, driver, exe, env,
                                      compat.Launch(spec.operation, spec.access, spec.model, spec.effort,
                                                    argv[len(exe):]),
                                      ignore_break=spec.recheck_break, changes_allowed=changes_allowed,
                                      expected_build=spec.expected_build, monitoring=monitoring,
                                      accept=spec.accept_unverified, consultation=spec.consultation,
                                      accept_consultation=spec.accept_consultation,
                                      accepted_conditions=(spec.consultation_accepted or {}).get("conditions"))
    if assessment.error is not None:
        if spec.if_recovered is not None and assessment.not_restricted:
            raise ProviderRecovered()
        assessment.error.provider_brief = [assessment.brief_dict("refused", False)]
        raise assessment.error
    if spec.recheck_probe:
        # A recheck's boundary probe is judged by an unchanged workspace: it goes ahead only where that is measured.
        assessment.needs_monitoring = True
    if spec.consultation:
        # The consultation's own working folder, made only now that the launch goes ahead: empty, temporary,
        # and no security boundary (the CLI's tools may still reach other folders). The command is planned
        # again for it (Codex names its working folder on the command line).
        import tempfile
        spec.agent_cwd = Path(tempfile.mkdtemp(prefix="xagent-consult-"))
        try:
            argv, transport, prompt_arg = plan_command(spec, exe, prompt, run_dir)
        except XagentError:
            _remove_consultation_folder(spec)
            raise
        shown = displayed_argv(argv, prompt_arg, transport)
    launch_entry = assessment.brief_dict("launch", None)
    compat.write_brief(launch_entry, "launch, before dispatch")
    spec.setup_warnings = [*spec.setup_warnings, *assessment.warnings]
    state = {"phase": "assessed", "launch_entry": launch_entry, "prompt": prompt, "shared_rules": p.shared_meta}

    run_dir.mkdir(parents=True, exist_ok=False)
    started = now_iso()
    write_text_exact(run_dir / "brief.md", spec.brief_text)
    write_text_exact(run_dir / "prompt.md", prompt)
    write_json(run_dir / "invocation.json", {
        "run_id": run_id, "parent_run_id": spec.parent_run_id, "purpose": spec.purpose, "started": started,
        "argv": shown, "cwd": str(spec.workspace), "transport": transport, "environment": env_record,
        "model": spec.model, "effort": spec.effort, "timeout_s": spec.timeout_s, "kill_grace_s": grace, "charter": charter_meta,
        "registry": os.environ.get("XAGENT_REGISTRY") or str(DEFAULT_REGISTRY),
        "xagent": XAGENT_VERSION, "python": platform.python_version(), "platform": platform.platform(),
        "render": render_plan,   # the broker's ticket is never recorded
        "process_exit_mode": spec.exit_mode,
        **({"consultation": True, "agent_cwd": str(spec.agent_cwd)} if spec.consultation else {}),
    })
    # The run is announced as started only when the provider's process has started (_execute_run,
    # started_note): a launch withdrawn before dispatch never announces its provisional run id.
    parent = spec.parent_result or {}
    base = {
        "schema": RESULT_SCHEMA, "run_id": run_id, "parent_run_id": spec.parent_run_id,
        "purpose": spec.purpose, "root_run_id": parent.get("root_run_id") or parent.get("run_id") or run_id,
        "requested_conversation_id": spec.conversation_id,   # 0.12.0: conversation_id is the one that answered
        "label": spec.label, "agent": spec.agent_name, "driver": driver.name, "model": spec.model,
        "effort": spec.effort, "access": spec.access, "workspace": str(spec.workspace), "add_dirs": spec.add_dirs,
        "inherited_dirs": spec.inherited_dirs, "inherit_dirs": spec.inherit_dirs, "transport": transport, "run_dir": str(run_dir),
    }
    if spec.consultation:   # 0.12.0 (final): the run record says that it was a restricted consultation
        base["consultation"] = consultation_record(spec, assessment, run_id)
    if spec.mode_change:    # Restricted Mode began or ended within the conversation with this run
        base["restricted_mode_change"] = spec.mode_change
    stdin_bytes = prompt.encode("utf-8") if transport == "stdin" else None
    try:
        result = _execute_run(spec, exe, argv, run_dir, home, grace, started, charter_meta, base, stdin_bytes,
                              env, assessment, state)
    except compat.PreDispatchRefusal as exc:
        # The build changed after the checks, or the change detection the launch relied on failed: nothing was
        # sent, so no run is recorded (this process created the folder a moment ago and nothing else has
        # written to it).
        _remove_own_run_dir(run_dir)
        _remove_consultation_folder(spec)
        sys.stderr.write(f"xagent: the prepared run {run_id} was withdrawn before dispatch ({exc.why}); its folder "
                         "was removed and nothing was sent\n")
        raise
    except Exception as exc:  # report, never swallow
        error = {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}", "basis": "confirmed",
                 "suspected_cause": None, "retryable": False, "traceback": traceback.format_exc()[-4000:]}
        if isinstance(exc, XagentError):
            error = exc.to_dict()
        start_failed = isinstance(exc, StartFailed)
        dispatched = _dispatched(state, start_failed)
        result = {**base, "outcome": "failed",
                  "exit_code": ERROR_EXIT.get(error["kind"], EXIT_INTERNAL),
                  "conversation_id": spec.conversation_id, "agent_status": None, "response": None,
                  "response_truncated": False, "task_status": None, "requirements": [], "handovers": [],
                  "requirement_summary": {},
                  "outcome_reasons": ["error: " + error["kind"]], "limitations": [], "error": error, "workspace_changes": None, "transcript": None, "usage": None,
                  "conversation_usage": None, "token_accounting": None, "cache_diagnostics": None,
                  # Rendering was asked for, but the run ended without the broker's summary (the
                  # request log stays in the run folder if the broker ran); a retry keeps rendering.
                  "render": ({"requested": True, "enabled": None,
                              "log": str(run_dir / "render.jsonl") if (run_dir / "render.jsonl").exists() else None}
                             if spec.render else None),
                  "timing": {"started": started},
                  "versions": {"xagent": XAGENT_VERSION, "agent_cli": assessment.version_text,
                               "charter": charter_meta, "shared_rules": p.shared_meta, "policy": spec.policy},
                  "compatibility": compatibility(assessment.version_text, spec.cfg),
                  "warnings": list(spec.setup_warnings),
                  "provider_brief": [compat.result_brief(assessment, None, {"recorded": False, "note": "the run failed "
                                                                            "before its output could be read"},
                                                         launch_entry, dispatched=dispatched,
                                                         failure=error["message"], start_failed=start_failed)],
                  "dispatched": dispatched,
                  "delivery": delivery(state, None, dispatched)}
    if spec.consultation:
        # What the agent left in its consultation folder (expected: nothing), then the folder is removed.
        result["consultation"] = {**base["consultation"], **_consultation_folder_after(spec, result)}
    limits = coordination_limits(spec.cfg)
    limits["conversation_threshold_tokens"] = alert_in_force(spec, base["run_id"])["tokens"]
    limits["conversation_limit_tokens"] = limit_in_force(spec, base["run_id"])["tokens"]
    result["chain"], result["coordination_alerts"] = chain_summary(spec.parent_result, result, limits)
    # The semantic exit_code stays as decided; only the process exit status depends on the mode (D141).
    result["process_exit"] = process_exit(result["exit_code"], spec.exit_mode)
    write_json(run_dir / "result.json", result)
    append_index(home, result)
    if result["provider_brief"][0].get("actionable_change"):
        compat.write_brief(result["provider_brief"][0], "after the run: changed")
    return result


def consultation_plan(spec: RunSpec) -> dict:
    """A dry run's account of a consultation (nothing is checked, made or sent)."""
    return {"restricted_mode": True, "reassessed": False, "capability": compat.CONSULTATION_CAPABILITY,
            "acceptance": spec.accept_consultation,
            "accepted_in": (spec.consultation_accepted or {}).get("run_id"),
            "access": spec.access, "add_dirs": [], "render": False,
            "working_folder": CONSULTATION_FOLDER_NOTE,
            "note": ("whether the provider is in Restricted Mode is decided by the launch's checks, not by a dry run"
                     + ("; if it is no longer restricted, this conversation continues under the ordinary rules"
                        if spec.if_recovered is not None else ""))}


def consultation_record(spec: RunSpec, assessment: compat.Assessment, run_id: str) -> dict:
    """The run record of a restricted consultation: why the provider was restricted, the owner's acceptance,
    and what xagent enforced. A consultation clears nothing and is credited as no evidence. The acceptance
    holds for the consultation's conversation: accepted_in is the run it was given in, and conditions are
    those it was given under, which the conversation's continuations and retries are checked against."""
    restricted = (assessment.brief.restricted if assessment.brief else None) or {}
    carried = spec.consultation_accepted
    return {"restricted_mode": True, "capability": compat.CONSULTATION_CAPABILITY,
            "acceptance": spec.accept_consultation, "acceptance_scope": "conversation",
            "accepted_in": carried["run_id"] if carried else run_id, "acceptance_carried": bool(carried),
            "conditions": carried["conditions"] if carried else assessment.conditions,
            "control": restricted.get("control"),
            "core_monitoring": restricted.get("core_monitoring"), "tool_isolation": compat.TOOL_ISOLATION,
            "breaks": list(assessment.restricted_breaks), "access": spec.access, "add_dirs": [], "render": False,
            "transport": "direct (argument or standard input), never a file the agent reads",
            "working_folder": "an empty temporary folder, removed after the run (no security boundary)",
            "records_evidence": False, "clears_breaks": False}


def _consultation_folder_after(spec: RunSpec, result: dict) -> dict:
    folder = spec.agent_cwd
    out: dict = {"files_left": None}
    if folder is None or not folder.is_dir():
        return out
    try:
        names = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*"))
    except OSError as exc:
        names = None
        result.setdefault("warnings", []).append(f"the consultation folder could not be listed: {exc}")
    out["files_left"] = names[:50] if names is not None else None
    if names:
        result.setdefault("warnings", []).append(
            f"the agent left {len(names)} item(s) in its consultation folder although Restricted Mode asks it to "
            f"change no file: {', '.join(names[:10])} (the folder was removed; the project was not its folder)")
    _remove_consultation_folder(spec, result.setdefault("warnings", []))
    return out


def _remove_consultation_folder(spec: RunSpec, warnings: list[str] | None = None) -> None:
    import shutil
    folder = spec.agent_cwd
    if folder is None or not spec.consultation or not folder.is_dir():
        return
    try:
        shutil.rmtree(folder)
    except OSError as exc:
        message = f"the consultation folder {folder} could not be removed: {exc}"
        if warnings is not None:
            warnings.append(message)
        else:
            sys.stderr.write(f"xagent: warning: {message}\n")


def _remove_own_run_dir(run_dir: Path) -> None:
    import shutil
    try:
        shutil.rmtree(run_dir)
    except OSError as exc:
        sys.stderr.write(f"xagent: warning: the withdrawn run's folder {run_dir} could not be removed: {exc}\n")


def _dispatched(state: dict, start_failed: bool) -> bool | None:
    """Whether the request was handed to the agent CLI: True once its process started with the task; False
    when it could not be started (process.StartFailed); None when an internal error left it unclear."""
    if state.get("process_started"):
        return True
    if state.get("phase") == "starting":
        return False if start_failed else None
    return False


def mismatch_findings(mismatch: dict, cli_label: str) -> tuple[dict, str]:
    """The limitation and the warning of a continuation answered in another conversation (R-RUN-07)."""
    asked, answered = mismatch["requested"], mismatch["returned"]
    return ({"kind": "conversation_mismatch", "basis": "agent_output",
             "detail": f"asked to continue conversation {asked}; {cli_label} answered in conversation {answered}"},
            f"{cli_label} answered in conversation {answered}, not the requested {asked}: continuity cannot be "
            "confirmed. The agent may not have had the requested conversation's earlier turns or its charter, so check "
            f"the reply before relying on them. This run's usage counts for conversation {answered}, and xagent sends "
            "no follow-up there")


def delivery(state: dict, report: AgentReport | None, dispatched: bool | None, *,
             timed_out: bool = False, interrupted: bool = False, mismatch: dict | None = None) -> dict:
    """How far the request got, in two stages kept apart (0.12.0 B2.1), each with its basis.

    delegation: NOT_SENT (the request did not reach the CLI), SENT (the CLI's process was started with it),
    ACKNOWLEDGED (the CLI's own output named this run's conversation or thread), UNKNOWN (it is not known
    whether the request reached the CLI).
    turn: NOT_STARTED (no request reached the CLI), SUCCEEDED or FAILED (the CLI's own output reported how
    the turn ended), INTERRUPTED (xagent stopped the run: a timeout or an interruption), UNKNOWN (the output
    could not be read, or gives no end of the turn xagent recognises).

    The task's own state is the run's outcome (success, success_with_limitations, needs_input, failed, ...),
    not repeated here: a completed task is not an accepted deliverable. An exit status, an earlier
    conversation id or a run folder establish neither stage; a conversation id alone establishes only the
    acknowledgement, never a turn."""
    if dispatched is not True:
        why = ("the request did not reach the CLI" if dispatched is False else
               "it is not known whether the request reached the CLI")
        return {"delegation": "NOT_SENT" if dispatched is False else "UNKNOWN", "delegation_basis": why,
                "turn": "NOT_STARTED" if dispatched is False else "UNKNOWN", "turn_basis": why}
    if report is None:
        return {"delegation": "SENT", "delegation_basis": "the CLI's process was started with the request",
                "turn": "UNKNOWN", "turn_basis": "the run failed before the CLI's output could be read"}
    if report.own_conversation_id:
        what = "thread" if "events" in report.compat_facts else "conversation"
        out = {"delegation": "ACKNOWLEDGED",
               "delegation_basis": (f"the CLI's own output named this run's {what} {report.own_conversation_id}"
                                    + (f", not the requested {mismatch['requested']}" if mismatch else ""))}
    else:
        out = {"delegation": "SENT", "delegation_basis": ("the CLI's process was started with the request; its "
                                                          "output named no conversation of this run")}
    if timed_out or interrupted:
        out.update(turn="INTERRUPTED",
                   turn_basis=f"the run was stopped ({'timeout' if timed_out else 'interruption'}) before the turn ended")
    elif report.turn_started is False:
        out.update(turn="NOT_STARTED",
                   turn_basis=("the CLI's own output reported an error before any turn started "
                               f"({report.agent_status}): no turn ran, so none ended"))
    elif not report.parsed:
        out.update(turn="UNKNOWN", turn_basis="the CLI's output could not be read; an exit status alone proves nothing")
    elif report.status in (SUCCESS, "FAILED"):
        out.update(turn="SUCCEEDED" if report.status == SUCCESS else "FAILED",
                   turn_basis=f"the CLI's own output reported the end of the turn: {report.agent_status}")
    else:
        out.update(turn="UNKNOWN", turn_basis=("the CLI's own output gives no end of the turn that xagent recognises "
                                               f"({report.agent_status!r})"))
    return out


def _execute_run(spec: RunSpec, exe: list[str], argv: list[str], run_dir: Path, home: Path,
                 grace: float, started: str, charter_meta: dict | None, base: dict,
                 stdin_bytes: bytes | None, env: dict[str, str] | None, assessment: compat.Assessment,
                 state: dict) -> dict:
    driver = spec.driver
    warnings: list[str] = list(spec.setup_warnings)
    # The version was read by the compatibility checks before the run (compat.assess_launch).
    cli_version = assessment.version_text
    legacy_compat = compatibility(cli_version, spec.cfg)
    options = spec.cfg.get("driver_options", {})
    before_run = driver.before_run(options, spec.conversation_id)
    if assessment.status is not None:
        before_run["sign_in"] = assessment.status["state"]
    git = find_git()
    # The render broker starts before the first snapshot and stops (its spool deleted) as soon as the
    # agent CLI has ended, before the final snapshot. Git ignores the spool, and change attribution
    # leaves it out in any case (governance.diff_snapshots).
    broker = None
    if spec.render:
        broker = render_integration.start_broker(workspace=spec.workspace, run_id=base["run_id"],
                                                 agent=spec.agent_name, add_dirs=spec.add_dirs, run_dir=run_dir)
        env = {**(env if env is not None else os.environ), **broker.env()}
    render_summary = None
    try:
        before = take_snapshot(git, spec.workspace)
        # The additional directories the agent may use are tracked like the workspace (0.7.0).
        adapter_dirs = [home, run_dir]
        extra_dirs, extra_notes = dirs_to_track(spec.add_dirs, before["top"] if before else None, adapter_dirs)
        extra_before = snapshot_dirs(git, extra_dirs, adapter_dirs)

        # The build is checked once more just before dispatch (0.12.0): a change since the checks sends nothing;
        # nor does a launch that goes ahead only because file changes are detected, if they are not (B2.1), in
        # the workspace or in an approved additional directory (final pass: the whole monitored scope).
        gaps = snapshot_gaps(before, extra_before)
        compat.confirm_before_dispatch(assessment, tracked=not gaps, gaps=gaps)
        state["phase"] = "starting"

        # Announced only now that the provider's process exists (a withdrawn launch never announces its run).
        # Where to follow a run while it works (for example a background run): its records folder.
        mode_note = ("; background mode: the process exits 0 for success, limitations or needs input, so act on the "
                     "result's exit_code" if spec.exit_mode == "background" else "")

        def started_note(pid: int) -> None:
            state["process_started"] = True
            sys.stderr.write(f"xagent: run {base['run_id']} started: provider process started ({driver.cli_label}, "
                             f"pid {pid}, {spec.agent_name}, {spec.model}); whether the provider took the request up "
                             f"and finished is known only from the result; output so far: xagent show {base['run_id']} "
                             f"--part stdout; records: {run_dir}{mode_note}\n")
            sys.stderr.flush()

        # The output is written to the run folder as it arrives, so it can be followed during the
        # run and is kept if the run times out, is interrupted or the adapter is stopped.
        # process_started: when the agent CLI was started, to the microsecond (UTC); the run's model
        # requests are those recorded from then on (cache diagnostics, where a CLI's records give no
        # other way to tell; "started" has whole seconds only).
        process_started = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="microseconds")
        proc = run_process(argv, spec.cwd, spec.timeout_s + grace,
                           spare=(exe[0], spec.cfg.get("spare_background_processes") or []),
                           input_bytes=stdin_bytes, env=env,
                           stdout_path=run_dir / "stdout.raw", stderr_path=run_dir / "stderr.txt",
                           stdout_times_path=run_dir / "stdout.times.jsonl", on_start=started_note)
        state["process_started"] = True
        state["phase"] = "ran"
    finally:
        if broker is not None:
            render_summary = broker.stop()
    after_identity = compat.identify(exe)
    warnings += proc.warnings
    if render_summary is not None:
        warnings += [f"render broker: {w}" for w in render_summary["warnings"]]

    after = take_snapshot(git, spec.workspace)
    extra_after = snapshot_dirs(git, extra_dirs, adapter_dirs)
    stdout_text = decode_utf8(proc.stdout, "agent stdout", warnings)
    stderr_text = decode_utf8(proc.stderr, "agent stderr", warnings)
    report = driver.read_output(stdout_text, ReadContext(
        options=options, requested_model=spec.model, requested_effort=spec.effort,
        conversation_id=spec.conversation_id, before=before_run, run_dir=run_dir,
        returncode=proc.returncode, timed_out=proc.timed_out, interrupted=proc.interrupted,
        line_times=proc.stdout_line_times))
    warnings += report.warnings

    error = classify_error(proc, report, stderr_text, spec, grace)
    conversation_id = report.conversation_id
    response = report.response
    if response is not None:
        write_text_exact(run_dir / "response.md", response)

    limitations: list[dict] = list(report.limitations)
    mismatch = conversation_mismatch(spec.conversation_id, report)
    if mismatch:
        finding, note = mismatch_findings(mismatch, driver.cli_label)
        limitations.append(finding)
        warnings.append(note)
    if not report.evidence_checked and report.evidence_gap and not (error is not None and not conversation_id):
        # (A run that failed before a conversation existed has no record to miss.)
        warnings.append(report.evidence_gap)
    s_limits, s_warnings = driver.stderr_findings(stderr_text, report)
    limitations += s_limits
    if error is None:
        warnings += s_warnings    # on an error, stderr is already in error.stderr_tail

    usage = report.usage
    conversation_usage = None
    previous = None
    # A continuation's totals are set against the earlier ones of the conversation it was answered in: the
    # requested one, unless the CLI named another (R-RUN-07).
    counted_in = conversation_id if spec.conversation_id else None
    if report.usage_scope == "conversation":
        conversation_usage = report.usage
        if counted_in:
            previous, lookup_warnings = conversation_totals(home, counted_in)
            warnings += lookup_warnings
        if spec.conversation_id and report.usage is not None:
            usage, usage_warning = usage_delta(report.usage, previous)
            if usage_warning:
                warnings.append(usage_warning)
            elif usage is not None and previous and previous.get("unreported_runs"):
                warnings.append("this run's usage is the conversation's totals minus those after run "
                                f"{previous['run_id']}, so it may include tokens used by the later run(s) "
                                f"{', '.join(previous['unreported_runs'])}, which recorded no usage "
                                "(for example, stopped by a timeout)")

    task_status, requirements, handovers, report_files, report_commands = None, [], [], "", ""
    sections: dict = {}
    if response is not None:
        sections, prose = split_sections(response)
        self_reported = meaningful(sections.get("Limitations"))
        if self_reported:
            limitations.append({"kind": "self_reported", "basis": "agent_report", "detail": self_reported[:1500]})
        task_status, status_detail = parse_status(sections.get("Status"))
        requirements = (parse_requirements(sections.get("Requirements"), "Requirements")
                        + parse_requirements(sections.get("Infrastructure requests"), "Infrastructure requests"))
        handovers = [r for r in requirements if r["severity"] == "handover"]
        requirements = [r for r in requirements if r["severity"] != "handover"]
        report_files = sections.get("Files changed") or ""
        report_commands = sections.get("Commands run") or ""
        if spec.use_charter and error is None and response.strip():
            warnings += reply_warnings(sections, task_status, status_detail, requirements)
        limitations += heuristic_findings(prose, "response text")
        if error is None and not response.strip():
            limitations.append({"kind": "empty_response", "basis": "agent_json",
                                "detail": "the agent reported success but returned an empty response"})
    agent_err = report.agent_error
    if error is None and agent_err:
        limitations.append({"kind": "agent_error_field", "basis": "agent_json",
                            "detail": f"status SUCCESS but the JSON carries an error: {agent_err[:300]}"})

    if (driver.ends_turn_on_denial and error is None and response is not None and not response.strip()
            and (report.denied_actions or any(l["kind"] == "permission" for l in limitations))):
        requirements.append(denial_stop_requirement(report.denied_actions, limitations))

    # Change attribution (attribution 2): the agent's own actions, from its CLI's record, with
    # the paths they name and their outcomes; the same rules for every agent and directory.
    ev = RunEvidence(actions=list(report.actions), complete=report.evidence_checked,
                     workspace=str(spec.workspace), roots=[str(spec.workspace), *spec.add_dirs],
                     report_files=report_files, report_commands=report_commands,
                     gap=None if report.evidence_checked else report.evidence_gap)
    changes, events = diff_snapshots(before, after, spec.access, home, git)
    g_findings, g_warnings = attribute_events(events, changes, ev)
    limitations += g_findings
    warnings += g_warnings
    if not changes.get("tracked"):
        warnings.append(changes["reason"])
    dir_diffs = diff_dirs(extra_before, extra_after, spec.access, home, git) if spec.add_dirs else []
    if spec.add_dirs:
        changes["additional_dirs"] = extra_notes + additional_dir_changes(dir_diffs, ev, limitations, warnings)
    # What the comparison of the whole monitored scope found (0.12.0, final pass): the passive checks credit
    # "nothing changed" only for no_changes.
    changes["monitoring"] = monitoring_state(changes, events, [e for _, e in dir_diffs])
    # Writes outside the folders the agent was given (R-GOV-01, UD-6; 0.12.0, D172): the agent's own successful
    # structured file modifications; one limitation and a warning per outside path, the system temporary folder
    # informational. The folders are those the CLI worked with: its working folder (the workspace, or a
    # consultation's temporary folder) and the additional directories.
    scope = scope_writes(report.actions, roots=[str(spec.cwd), *spec.add_dirs], base=str(spec.cwd),
                         temp=tempfile.gettempdir())
    inside = scope.pop("inside")
    scope_limits, scope_warnings = scope_findings(scope)
    limitations += scope_limits
    warnings += scope_warnings
    if spec.access == "read-only" and not spec.consultation:
        # Inside those folders, a read-only run is judged by the agent's own record too (R-GOV-09; 0.12.0, D190).
        # (What a consultation leaves in its own temporary folder is reported on its own.)
        limitations += recorded_changes(inside, [*events, *(e for _, found in dir_diffs for e in found)])
    changes["outside_scope"] = {**scope, "checked": report.parsed, "complete": report.evidence_checked,
                                "basis": SCOPE_BASIS}
    if changes.get("tracked"):
        # Other xagent runs that overlapped this one, and the files they also claim.
        warnings += concurrency.annotate(home, base["run_id"], started, changes)

    if error is None and not any(is_current(r) for r in requirements) \
            and any(l["kind"] == "permission" for l in limitations):
        warnings.append(denial_warning(response, sections, requirements))
    outcome, exit_code, reasons = decide_outcome(error, task_status, requirements, limitations)
    error_dict = None
    if error is not None:
        error_dict = error.to_dict()
        error_dict["stderr_tail"] = stderr_text[-2000:]
    cumulative = report.usage_scope == "conversation" and bool(spec.conversation_id)
    reading, previous_subagents = None, None
    if conversation_id:
        reading, sub_warnings = read_subagents(driver, options, conversation_id, env, conversation_usage)
        warnings += sub_warnings
        if reading is not None and counted_in:
            previous_subagents, lookup_warnings = conversation_subagents(home, counted_in)
            warnings += lookup_warnings
    token_accounting = tokens.accounting(
        driver.usage_semantics, run_id=base["run_id"], usage=usage, conversation_usage=conversation_usage,
        usage_scope=report.usage_scope, continued=bool(spec.conversation_id), previous=previous,
        alert=alert_in_force(spec, base["run_id"]), limit=limit_in_force(spec, base["run_id"]),
        subagent_reading=reading, previous_subagents=previous_subagents, conversation_id=conversation_id,
        gate=spec.usage_gate)
    # Read-only cache diagnostics of the run's model requests (0.11.0): observations beside the
    # accounting, never subtracted from it.
    cache_diag, cache_warnings = read_cache_diagnostics(driver, options, conversation_id, env, before_run,
                                                        process_started, (token_accounting or {}).get("run"), run_dir)
    warnings += cache_warnings
    # Passive compatibility evidence (0.12.0): only what this run's own output established, for this build.
    facts = RunFacts(argv=list(argv), access=spec.access, operation=spec.operation,
                     profile_args=list(spec.cfg["access_profiles"][spec.access]),
                     requested_conversation=spec.conversation_id, prompt=state.get("prompt") or "",
                     returncode=proc.returncode, timed_out=proc.timed_out, interrupted=proc.interrupted,
                     stderr_text=stderr_text, limitations=limitations, monitoring=changes["monitoring"]["state"])
    known = len(assessment.warnings)
    try:
        observed = compat.record_run(home, assessment, report, facts, base["run_id"], after_identity,
                                     probe=spec.recheck_probe)
    except Exception as exc:  # the run's own record comes first; the missing evidence is reported
        observed = {"recorded": False, "passes": [], "clauses": [], "partial": [], "breaks": [],
                    "note": f"this run's compatibility evidence could not be recorded: {type(exc).__name__}: {exc}"}
        warnings.append(observed["note"])
    warnings += assessment.warnings[known:]
    reached = delivery(state, report, True, timed_out=proc.timed_out, interrupted=proc.interrupted, mismatch=mismatch)
    provider_brief = [compat.result_brief(assessment, report, observed, state["launch_entry"], turn=reached["turn"],
                                          gaps=gaps or snapshot_gaps(after, extra_after))]
    return {
        **base,
        "outcome": outcome, "exit_code": exit_code,
        "conversation_id": conversation_id, "agent_status": report.agent_status,
        "response": response, "response_truncated": False,
        "task_status": task_status, "requirements": requirements, "handovers": handovers,
        "requirement_summary": requirement_summary(requirements),
        "outcome_reasons": reasons,
        "limitations": limitations, "error": error_dict, "workspace_changes": changes,
        "transcript": report.evidence_summary,
        # usage: this run's own; conversation_usage: the agent CLI's totals for the conversation,
        # where the CLI reports usage cumulatively over a conversation (agy, with duration_seconds
        # and num_turns; codex exec, per thread), else None.
        "usage": usage, "conversation_usage": conversation_usage, "token_accounting": token_accounting,
        "cache_diagnostics": cache_diag,
        "render": render_summary,
        "timing": {"started": started, "wall_s": proc.wall_s,
                   "agent_s": report.agent_s, "num_turns": report.num_turns,
                   "agent_s_scope": "conversation" if cumulative else "run"},
        "leftover_processes": proc.leftover,
        "versions": {"xagent": XAGENT_VERSION, "agent_cli": cli_version, "charter": charter_meta,
                     "shared_rules": state["shared_rules"], "policy": spec.policy},
        "compatibility": legacy_compat,
        "warnings": warnings,
        **report.extra,
        # 0.12.0: the provider brief after the run, and how far the request got (runner.delivery).
        "provider_brief": provider_brief,
        "dispatched": True,
        "delivery": reached,
    }
