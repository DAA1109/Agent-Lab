"""The Antigravity CLI's conversation transcript: denied or unfinished steps, the model
used, and the agent's actions with their outcomes (evidence for change attribution).

Format observed with agy 1.5.32: one JSON object per step; the agent's actions are the
tool_calls of PLANNER_RESPONSE steps, with every argument value JSON-encoded as a string;
tool results are the GENERIC steps that follow, one per call and in the calls' order (observed
in all 172 planner steps of the pilot's 15 conversations), with status DONE, RUNNING (a
command left running in the background) or ERROR with an "error" field ("file does not exist",
or "permission check failed ...: user denied permission" for a refused action). A file tool's
Path is absolute. run_command has no working-directory argument: commands run in the workspace.
Native subagents (invoke_subagent) work in conversations of their own, whose steps are not in
this transcript.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..attribution import (COMMAND, FAILED, FILE_EDIT, NOT_RUN, RECORD, SUCCEEDED, TOOL, UNKNOWN, Action,
                           action_counts, evidence_text)
from ..diagnostics import DENIAL_ERROR_RE, is_read_only_command


OK_STEP_STATUSES = {"DONE"}
MAX_EVIDENCE_CHARS = 2_000_000
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)
MAX_TOOL_ERROR_SAMPLES = 5

# Step types not listed here are kept whole as evidence (as text), in case a later agy version
# records actions differently.
KNOWN_STEP_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE"}
# Tools that only read: no evidence that the agent changed anything.
READ_ONLY_TOOL_RE = re.compile(r"^(?:read|view|list|grep|find|search|get|fetch|open)(?:_|$)", re.I)
# agy's own task-list and background-task tools: they change no project file.
INTERNAL_TOOLS = {"update_steps", "manage_task"}
SUBAGENT_TOOL = "invoke_subagent"
SUBAGENT_ID_RE = re.compile(r'"conversationId"\s*:\s*"([A-Za-z0-9-]{8,100})"')
# Tools that modify the files their path arguments name (observed: write_file, edit_file).
FILE_TOOL_RE = re.compile(r"^(?:write|edit|create|delete|remove|move|rename|copy|replace|append|insert|patch|"
                          r"apply)(?:_|$)", re.I)
PATH_ARG_RE = re.compile(r"^(?:path|paths|file|files|file_?path|target_?file|absolute_?path|destination|dest|"
                         r"new_?path|old_?path|source|src)$", re.I)
CWD_ARG_RE = re.compile(r"^(?:cwd|working_?dir(?:ectory)?)$", re.I)
# Arguments that carry file text rather than a path or a command (write_file Content,
# edit_file Target, Replacement and Edits, ArtifactMetadata). File text often names other files.
CONTENT_ARG_RE = re.compile(r"content|metadata|replacement|instruction|summary|description|edits|^target$|^steps$",
                            re.I)
_COMMAND_ARG_RE = re.compile(r"^(?:commandline|command|cmd)$", re.I)


def _decode_arg(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def outcome(result: dict | None, command: bool) -> str:
    """The outcome of a tool call from its result step (None: no result recorded)."""
    if result is None:
        return UNKNOWN
    status = str(result.get("status") or "")
    error = str(result.get("error") or "")
    if status == "DONE" and not error:
        if command:
            code = str(result.get("exit_code") or "").strip()
            return SUCCEEDED if code in ("", "0") else FAILED   # it ran; a script may still have written
        return SUCCEEDED
    if DENY_STATUS_RE.search(status) or DENIAL_ERROR_RE.search(error):
        return NOT_RUN
    if not error and status in ("RUNNING", "PENDING", ""):
        return UNKNOWN
    return FAILED


def tool_call_actions(item: dict, results: list[dict] | None, ref: str) -> tuple[list[Action], list[dict]]:
    """The state-changing actions of one PLANNER_RESPONSE step and the subagents it started.

    results are its result steps in the calls' order (None when they cannot be paired). Read-only
    tools, read-only commands and agy's internal tools are left out; file text is never read as a
    path."""
    actions: list[Action] = []
    subagents: list[dict] = []
    calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
    for n, call in enumerate(calls):
        name = str(call.get("name") or "")
        args = call.get("args")
        args = args if isinstance(args, dict) else {"args": args}
        decoded = {str(k): _decode_arg(v) for k, v in args.items()}
        result = results[n] if results is not None and n < len(results) else None
        cref = f"{ref}, call {n + 1}" if len(calls) > 1 else ref
        if name == SUBAGENT_TOOL:
            found = SUBAGENT_ID_RE.search(str((result or {}).get("content") or ""))
            subagents.append({"conversation_id": found.group(1) if found else None, "role": decoded.get("Role"),
                              "type": decoded.get("TypeName"), "ref": cref})
            continue
        if READ_ONLY_TOOL_RE.match(name) or name in INTERNAL_TOOLS:
            continue
        cwd = next((v for k, v in decoded.items() if CWD_ARG_RE.match(k) and isinstance(v, str)), None)
        command = next((v for k, v in decoded.items() if _COMMAND_ARG_RE.match(k)), None)
        if isinstance(command, str):
            if not is_read_only_command(command):
                actions.append(Action(COMMAND, outcome(result, True), tool=name, command=command, cwd=cwd, ref=cref))
            continue
        paths = [p for k, v in decoded.items() if PATH_ARG_RE.match(k) for p in _strings(v)]
        if FILE_TOOL_RE.match(name) and paths:
            actions.append(Action(FILE_EDIT, outcome(result, False), tool=name, paths=paths, cwd=cwd, ref=cref))
            continue
        # A tool this driver does not know: its non-text arguments may name what it changed (weak).
        others = [p for k, v in decoded.items() if not CONTENT_ARG_RE.search(k) for p in _strings(v)]
        actions.append(Action(TOOL, outcome(result, False), tool=name, paths=paths or others, cwd=cwd, ref=cref))
    return actions, subagents


def count_lines(path: Path | None) -> int:
    if path is None or not path.is_file():
        return 0
    with path.open("rb") as fh:
        return sum(1 for _ in fh)


def read_transcript(path: Path | None, offset: int) -> dict:
    if path is None:
        return {"available": False, "reason": "no conversation id or no transcript location configured"}
    if not path.is_file():
        return {"available": False, "reason": f"transcript not found at {path}"}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return {"available": False, "reason": f"transcript unreadable: {exc}"}
    if offset > len(lines):
        return {"available": False,
                "reason": f"transcript has {len(lines)} lines, fewer than the {offset} recorded before "
                          "the run (it may have been compacted), so this run's steps cannot be located"}
    steps, unparsed, rows = [], 0, []
    for line in lines[offset:]:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            unparsed += 1
            continue
        if isinstance(item, dict):
            step = {k: item.get(k) for k in ("step_index", "type", "status", "source", "model")}
            step["content"] = str(item.get("content") or "")[:300]
            step["error"] = str(item.get("error") or "")[:300]
            steps.append(step)
            rows.append(item)
    # Evidence of what the agent did: its state-changing tool calls, with the outcome of each from
    # its result step. Not evidence: the brief, the agent's thinking and prose (which may ask
    # Claude to run a command rather than report running it), and tool output (git status output,
    # for one, names files that Claude changed at the same time).
    actions: list[Action] = []
    subagents: list[dict] = []
    unpaired = 0
    for i, item in enumerate(rows):
        ref = f"step {item.get('step_index', offset + i)}"
        calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
        if calls:
            results = []
            for later in rows[i + 1:]:
                if later.get("type") != "GENERIC":
                    break
                results.append(later)
            if len(results) > len(calls):   # cannot tell which result belongs to which call
                unpaired += 1
                results = None
            new, started = tool_call_actions(item, results, ref)
            actions += new
            subagents += started
        elif item.get("type") not in KNOWN_STEP_TYPES:
            # A format agy 1.5.32 does not write: keep it as text, all but the thinking. It counts
            # as weak evidence only ("possible"), never as a confirmed modification.
            text = json.dumps({k: v for k, v in item.items() if k != "thinking"}, ensure_ascii=False)
            actions.append(Action(RECORD, UNKNOWN, tool=f"step type {item.get('type')}", command=text, ref=ref))
    return {"available": True, "path": str(path), "steps": steps, "unparsed_lines": unparsed,
            "actions": actions, "subagents": subagents, "unpaired_steps": unpaired,
            "evidence": evidence_text(actions)[:MAX_EVIDENCE_CHARS]}


def transcript_findings(transcript: dict, requested_model: str) -> tuple[list[dict], dict]:
    if not transcript.get("available"):
        return [], {"available": False, "reason": transcript.get("reason")}
    steps = transcript["steps"]
    findings, tool_errors = [], []
    for step in steps:
        status = str(step.get("status") or "")
        if status in OK_STEP_STATUSES:
            continue
        error_text = step.get("error") or step.get("content") or ""
        detail = f"step {step.get('step_index')} ({step.get('type')}) ended with status {status or '(none)'}"
        if DENY_STATUS_RE.search(status) or DENIAL_ERROR_RE.search(error_text):
            kind = "permission"
        elif step.get("type") == "GENERIC" and status == "ERROR":
            tool_errors.append(f"{detail}: {error_text[:200]}")
            continue
        else:
            kind = "step_incomplete"
        findings.append({"kind": kind, "basis": "transcript", "detail": detail,
                         "evidence": error_text[:200]})
    if len(findings) > 20:
        extra = len(findings) - 20
        findings = findings[:20] + [{"kind": "step_incomplete", "basis": "transcript",
                                     "detail": f"... and {extra} more steps not completed"}]
    models = sorted({str(s["model"]) for s in steps if s.get("model")})
    if models and requested_model not in models:
        findings.append({"kind": "model_mismatch", "basis": "transcript",
                         "detail": f"requested {requested_model}; transcript shows {', '.join(models)}"})
    summary = {"available": True, "steps": len(steps),
               "by_type": dict(Counter(str(s.get("type")) for s in steps)),
               "by_status": dict(Counter(str(s.get("status")) for s in steps)),
               "models": models}
    if tool_errors:
        # Tool calls that failed without a sign of denial, such as reading a file that does
        # not exist. Reported for review, not as limitations.
        summary["tool_errors"] = len(tool_errors)
        summary["tool_error_samples"] = tool_errors[:MAX_TOOL_ERROR_SAMPLES]
    if transcript.get("unparsed_lines"):
        summary["unparsed_lines"] = transcript["unparsed_lines"]
    summary["actions"] = action_counts(transcript.get("actions") or [])
    if transcript.get("subagents"):
        summary["subagents"] = transcript["subagents"]
    if transcript.get("unpaired_steps"):
        # Steps with more results than tool calls: their actions count with an unknown outcome
        # (weaker evidence), never as confirmed modifications.
        summary["unpaired_steps"] = transcript["unpaired_steps"]
    return findings, summary
