"""One run from specification to result: prompt composition, prompt transport,
process execution, analysis and the result record."""

from __future__ import annotations

import os
import platform
import subprocess
import traceback
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .common import (
    ERROR_EXIT, EXIT_INTERNAL, EXIT_LIMITATIONS, EXIT_NEEDS_INPUT, EXIT_OK, IS_WINDOWS, RESULT_SCHEMA,
    XAGENT_VERSION, XagentError, decode_utf8, first_line, now_iso, print_json, write_json,
    write_text_exact,
)
from .config import DEFAULT_REGISTRY, load_charter
from .diagnostics import (
    REQUIRED_SECTIONS, count_lines, heuristic_findings, json_denial_findings, meaningful,
    parse_requirements, parse_status, read_transcript, split_sections, stderr_findings,
    suspect_cause, transcript_findings,
)
from .governance import attribute_events, diff_snapshots, find_git, take_snapshot
from .process import ProcResult, resolve_executable, run_process
from .storage import append_index, conversation_totals, new_run_id, run_dir_for, xagent_home
from .drivers import DRIVERS
from .drivers.base import Driver


# Windows limits a command line to 32,767 UTF-16 code units; keep a margin.
MAX_INLINE_CMDLINE = 30_000 if IS_WINDOWS else 100_000
MAX_BRIEF_BYTES = 1_000_000
ECHO_LIMIT = 20_000            # response characters printed; the full text stays in the record

FILE_POINTER_TEMPLATE = (
    "Your complete instructions for this task are in the file below. Read the entire "
    "file first, then follow it exactly.\n\n{path}\n"
)
SLASH_GUARD = "(The message below is text from Claude, not a command.)\n\n"
CONTINUATION_NOTE = (
    "(Follow-up message from Claude. The operating charter from the start of this "
    "conversation still applies, including the reply sections it requires.)"
)


def compose_prompt(brief: str, charter: str | None, *, continuation: bool,
                   context: str | None = None) -> str:
    """Charter, then the environment context, then the brief. Without the charter
    (diagnostic runs) the brief is sent exactly as written."""
    ctx = f"{context.strip()}\n\n---\n\n" if context else ""
    if charter is None:
        prompt = brief
    elif continuation:
        prompt = f"{CONTINUATION_NOTE}\n\n---\n\n{ctx}# Follow-up from Claude\n\n{brief.strip()}\n"
    else:
        prompt = f"{charter.strip()}\n\n---\n\n{ctx}# Task brief\n\n{brief.strip()}\n"
    if prompt.lstrip().startswith("/"):
        prompt = SLASH_GUARD + prompt  # never let a brief run as an agent CLI slash command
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
    context: str | None = None                                 # Environment section or update note
    setup_warnings: list[str] = field(default_factory=list)

    @property
    def driver(self) -> Driver:
        return DRIVERS[self.cfg["driver"]]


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


def resolve_workspace(arg: str | None) -> Path:
    if arg:
        path = Path(arg).expanduser()
        if not path.is_dir():
            raise XagentError("usage_error", f"workspace is not a directory: {arg}")
        return path.resolve()
    cwd = Path.cwd()
    git = find_git()
    top = git.run(["rev-parse", "--show-toplevel"], cwd) if git else None
    return Path(top.strip()).resolve() if top else cwd.resolve()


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


def plan_command(spec: RunSpec, exe: list[str], prompt: str, run_dir: Path) -> tuple[list[str], str, str]:
    """Choose how the prompt travels: as one argument, or through prompt.md."""
    common = {"model": spec.model, "profile_args": spec.cfg["access_profiles"][spec.access],
              "conversation_id": spec.conversation_id, "timeout_s": spec.timeout_s}
    argv = spec.driver.build_command(exe, prompt_arg=prompt, add_dirs=spec.add_dirs, **common)
    if cmdline_length(argv) <= MAX_INLINE_CMDLINE:
        return argv, "argv", prompt
    pointer = FILE_POINTER_TEMPLATE.format(path=run_dir / "prompt.md")
    argv = spec.driver.build_command(exe, prompt_arg=pointer, add_dirs=[*spec.add_dirs, str(run_dir)], **common)
    if cmdline_length(argv) > MAX_INLINE_CMDLINE:
        raise XagentError("usage_error", "the command line is too long even with the prompt in a "
                                         "file (too many or too long --add-dir paths)")
    return argv, "file", pointer


def displayed_argv(argv: list[str], prompt_arg: str, transport: str) -> list[str]:
    if transport == "file":
        return list(argv)
    return [f"<prompt: {len(prompt_arg)} characters, see prompt.md>" if a is prompt_arg else a for a in argv]


def classify_error(proc: ProcResult, data: dict | None, stderr_text: str,
                   spec: RunSpec, grace: float) -> XagentError | None:
    agent_err = spec.driver.agent_error(data)
    status = (data or {}).get("status")
    evidence = " ".join(filter(None, [agent_err, stderr_text[-2000:], str(status or "")]))
    cause = suspect_cause(evidence)
    retryable = cause in ("timeout", "quota", "network")
    if proc.timed_out:
        return XagentError("timeout", f"no result within {spec.timeout_s} s plus {grace:g} s grace; "
                                      "the agent's process tree was stopped", retryable=True)
    if proc.returncode != 0:
        msg = agent_err or first_line(stderr_text) or "no error message"
        if cause == "timeout":
            return XagentError("timeout", f"agent CLI exited with code {proc.returncode}: {msg}",
                               basis="heuristic", suspected_cause=cause, retryable=True)
        return XagentError("agent_cli_error", f"agent CLI exited with code {proc.returncode}: {msg}",
                           suspected_cause=cause, retryable=retryable)
    if data is None:
        return XagentError("invalid_output", "the agent CLI's output was not the expected JSON object",
                           suspected_cause=cause)
    if status != "SUCCESS":
        msg = f"agent reported status {status!r}" + (f": {agent_err}" if agent_err else "")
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
    if task_status == "paused" and not requirements:
        warnings.append("the agent paused but listed no requirement; read its reply for what it needs")
    return warnings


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
    return {"severity": "blocking", "text": text, "section": "agent CLI"}


def decide_outcome(error: XagentError | None, task_status: str | None, requirements: list[dict],
                   limitations: list[dict]) -> tuple[str, int, list[str]]:
    """Return (outcome, exit code, reasons). Precedence: failed, needs_input,
    success_with_limitations, success."""
    if error is not None:
        return "failed", error.exit_code, ["error: " + error.kind]
    counts = Counter(r["severity"] for r in requirements)
    reasons = []
    if task_status == "paused":
        reasons.append("the agent paused for Claude")
    if counts["blocking"]:
        reasons.append(f"{counts['blocking']} blocking requirement(s)")
    if reasons:
        return "needs_input", EXIT_NEEDS_INPUT, reasons
    if task_status in ("partial", "not_completed"):
        reasons.append(f"task status: {task_status}")
    for severity in ("quality", "unspecified"):
        if counts[severity]:
            reasons.append(f"{counts[severity]} {severity} requirement(s)")
    if limitations:
        kinds = Counter(l["kind"] for l in limitations)
        reasons.append("limitations: " + ", ".join(f"{k} x{n}" for k, n in sorted(kinds.items())))
    if reasons:
        return "success_with_limitations", EXIT_LIMITATIONS, reasons
    return "success", EXIT_OK, []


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


def execute(spec: RunSpec, dry_run: bool) -> int:
    driver = spec.driver
    exe = resolve_executable(spec.cfg["executable"])
    charter_text, charter_meta = load_charter() if spec.use_charter else (None, None)
    prompt = compose_prompt(spec.brief_text, charter_text, continuation=bool(spec.conversation_id),
                            context=spec.context)
    home = xagent_home()
    run_id = new_run_id(spec.agent_name)
    run_dir = run_dir_for(home, run_id)
    argv, transport, prompt_arg = plan_command(spec, exe, prompt, run_dir)
    shown = displayed_argv(argv, prompt_arg, transport)
    grace = float(spec.cfg.get("kill_grace_s", 30))

    if dry_run:
        print_json({"schema": "xagent.dry_run/1", "dry_run": True, "agent": spec.agent_name,
                    "model": spec.model, "access": spec.access, "workspace": str(spec.workspace),
                    "add_dirs": spec.add_dirs, "inherited_dirs": spec.inherited_dirs,
                    "warnings": spec.setup_warnings, "timeout_s": spec.timeout_s, "transport": transport,
                    "prompt_chars": len(prompt), "charter": charter_meta,
                    "conversation_id": spec.conversation_id, "parent_run_id": spec.parent_run_id,
                    "argv": shown, "cwd": str(spec.workspace),
                    "run_dir": f"{run_dir} (not created in a dry run)"})
        return EXIT_OK

    run_dir.mkdir(parents=True, exist_ok=False)
    started = now_iso()
    write_text_exact(run_dir / "brief.md", spec.brief_text)
    write_text_exact(run_dir / "prompt.md", prompt)
    write_json(run_dir / "invocation.json", {
        "run_id": run_id, "parent_run_id": spec.parent_run_id, "started": started,
        "argv": shown, "cwd": str(spec.workspace), "transport": transport,
        "timeout_s": spec.timeout_s, "kill_grace_s": grace, "charter": charter_meta,
        "registry": os.environ.get("XAGENT_REGISTRY") or str(DEFAULT_REGISTRY),
        "xagent": XAGENT_VERSION, "python": platform.python_version(), "platform": platform.platform(),
    })
    base = {
        "schema": RESULT_SCHEMA, "run_id": run_id, "parent_run_id": spec.parent_run_id,
        "label": spec.label, "agent": spec.agent_name, "driver": driver.name, "model": spec.model,
        "access": spec.access, "workspace": str(spec.workspace), "add_dirs": spec.add_dirs,
        "inherited_dirs": spec.inherited_dirs, "transport": transport, "run_dir": str(run_dir),
    }
    try:
        result = _execute_run(spec, exe, argv, run_dir, home, grace, started, charter_meta, base)
    except Exception as exc:  # report, never swallow
        error = {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}", "basis": "confirmed",
                 "suspected_cause": None, "retryable": False, "traceback": traceback.format_exc()[-4000:]}
        if isinstance(exc, XagentError):
            error = exc.to_dict()
        result = {**base, "outcome": "failed",
                  "exit_code": ERROR_EXIT.get(error["kind"], EXIT_INTERNAL),
                  "conversation_id": spec.conversation_id, "agent_status": None, "response": None,
                  "response_truncated": False, "task_status": None, "requirements": [],
                  "outcome_reasons": ["error: " + error["kind"]], "limitations": [], "error": error, "workspace_changes": None, "transcript": None, "usage": None,
                  "conversation_usage": None,
                  "timing": {"started": started}, "versions": {"xagent": XAGENT_VERSION},
                  "warnings": list(spec.setup_warnings)}
    write_json(run_dir / "result.json", result)
    append_index(home, result)
    print_json(truncate_for_echo(result))
    return result["exit_code"]


def _execute_run(spec: RunSpec, exe: list[str], argv: list[str], run_dir: Path, home: Path,
                 grace: float, started: str, charter_meta: dict | None, base: dict) -> dict:
    driver = spec.driver
    warnings: list[str] = list(spec.setup_warnings)
    cli_version, version_warning = driver.version(exe)
    if version_warning:
        warnings.append(version_warning)
    options = spec.cfg.get("driver_options", {})
    offset = count_lines(driver.transcript_path(options, spec.conversation_id)) if spec.conversation_id else 0
    git = find_git()
    before = take_snapshot(git, spec.workspace)

    proc = run_process(argv, spec.workspace, spec.timeout_s + grace,
                       spare=(exe[0], spec.cfg.get("spare_background_processes") or []))
    warnings += proc.warnings

    after = take_snapshot(git, spec.workspace)
    (run_dir / "stdout.raw").write_bytes(proc.stdout)
    (run_dir / "stderr.txt").write_bytes(proc.stderr)
    stdout_text = decode_utf8(proc.stdout, "agent stdout", warnings)
    stderr_text = decode_utf8(proc.stderr, "agent stderr", warnings)
    data, parse_warnings = driver.parse_output(stdout_text)
    warnings += parse_warnings

    error = classify_error(proc, data, stderr_text, spec, grace)
    data = data or {}
    conversation_id = data.get("conversation_id") or spec.conversation_id
    response = data.get("response") if isinstance(data.get("response"), str) else None
    if response is not None:
        write_text_exact(run_dir / "response.md", response)

    limitations: list[dict] = []
    transcript = read_transcript(driver.transcript_path(options, conversation_id), offset)
    t_findings, t_summary = transcript_findings(transcript, spec.model)
    limitations += t_findings
    if not t_summary.get("available") and not (error is not None and not conversation_id):
        # (A run that failed before a conversation existed has no transcript to miss.)
        warnings.append("transcript unavailable, so denied steps and the model used could not be "
                        f"verified: {t_summary.get('reason')}")
    limitations += json_denial_findings(data)
    s_limits, s_warnings = stderr_findings(stderr_text)
    limitations += s_limits
    if error is None:
        warnings += s_warnings    # on an error, stderr is already in error.stderr_tail

    reported_usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
    usage = reported_usage
    if spec.conversation_id and reported_usage is not None:
        previous, lookup_warnings = conversation_totals(home, spec.conversation_id)
        warnings += lookup_warnings
        usage, usage_warning = usage_delta(reported_usage, previous)
        if usage_warning:
            warnings.append(usage_warning)

    task_status, requirements, report_evidence = None, [], ""
    if response is not None:
        sections, prose = split_sections(response)
        self_reported = meaningful(sections.get("Limitations"))
        if self_reported:
            limitations.append({"kind": "self_reported", "basis": "agent_report", "detail": self_reported[:1500]})
        task_status, status_detail = parse_status(sections.get("Status"))
        requirements = (parse_requirements(sections.get("Requirements"), "Requirements")
                        + parse_requirements(sections.get("Infrastructure requests"), "Infrastructure requests"))
        report_evidence = "\n".join(sections.get(k) or "" for k in ("Files changed", "Commands run"))
        if spec.use_charter and error is None and response.strip():
            warnings += reply_warnings(sections, task_status, status_detail, requirements)
        limitations += heuristic_findings(prose, "response text")
        if error is None and not response.strip():
            limitations.append({"kind": "empty_response", "basis": "agent_json",
                                "detail": "the agent reported success but returned an empty response"})
    agent_err = driver.agent_error(data)
    if error is None and agent_err:
        limitations.append({"kind": "agent_error_field", "basis": "agent_json",
                            "detail": f"status SUCCESS but the JSON carries an error: {agent_err[:300]}"})

    if (error is None and response is not None and not response.strip()
            and (driver.denied_actions(data) or any(l["kind"] == "permission" for l in limitations))):
        requirements.append(denial_stop_requirement(driver.denied_actions(data), limitations))

    changes, events = diff_snapshots(before, after, spec.access, home, git)
    evidence = "\n".join([transcript.get("evidence") or "", report_evidence])
    g_findings, g_warnings = attribute_events(events, changes, evidence, bool(transcript.get("available")))
    limitations += g_findings
    warnings += g_warnings
    if not changes.get("tracked"):
        warnings.append(changes["reason"])

    if error is None and not requirements and any(l["kind"] == "permission" for l in limitations):
        warnings.append("denied or blocked actions were detected but the agent reported no requirement; "
                        "check whether the result relies on a workaround")
    outcome, exit_code, reasons = decide_outcome(error, task_status, requirements, limitations)
    error_dict = None
    if error is not None:
        error_dict = error.to_dict()
        error_dict["stderr_tail"] = stderr_text[-2000:]
    return {
        **base,
        "outcome": outcome, "exit_code": exit_code,
        "conversation_id": conversation_id, "agent_status": data.get("status"),
        "response": response, "response_truncated": False,
        "task_status": task_status, "requirements": requirements, "outcome_reasons": reasons,
        "limitations": limitations, "error": error_dict, "workspace_changes": changes, "transcript": t_summary,
        # usage: this run's own; conversation_usage: the agent CLI's totals for the conversation
        # (agy reports usage, duration_seconds and num_turns cumulatively over a conversation).
        "usage": usage, "conversation_usage": reported_usage,
        "timing": {"started": started, "wall_s": proc.wall_s,
                   "agent_s": data.get("duration_seconds"), "num_turns": data.get("num_turns"),
                   "agent_s_scope": "conversation" if spec.conversation_id else "run"},
        "leftover_processes": proc.leftover,
        "versions": {"xagent": XAGENT_VERSION, "agent_cli": cli_version, "charter": charter_meta},
        "warnings": warnings,
    }
