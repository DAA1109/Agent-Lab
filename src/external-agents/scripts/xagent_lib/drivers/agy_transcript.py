"""The Antigravity CLI's conversation transcript: denied or unfinished steps, the model
used, and the agent's state-changing tool calls (evidence for change attribution).

Format observed with agy 1.5.32: one JSON object per step; the agent's actions are the
tool_calls of PLANNER_RESPONSE steps, with every argument value JSON-encoded as a string;
tool results are GENERIC steps (status DONE, or ERROR with an "error" field).
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..diagnostics import DENIAL_ERROR_RE, is_read_only_command


OK_STEP_STATUSES = {"DONE"}
MAX_EVIDENCE_CHARS = 2_000_000
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)
MAX_TOOL_ERROR_SAMPLES = 5

# Step types not listed here are kept whole as evidence, in case a later agy version
# records actions differently.
KNOWN_STEP_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE"}
# Tools that only read: their arguments are no evidence that the agent changed anything.
READ_ONLY_TOOL_RE = re.compile(r"^(?:read|view|list|grep|find|search|get|fetch|open)(?:_|$)", re.I)
# Arguments that carry file text rather than a path or a command (write_file Content,
# edit_file Target and Replacement, ArtifactMetadata). File text often names other files.
CONTENT_ARG_RE = re.compile(r"content|metadata|replacement|instruction|summary|description|^target$", re.I)
_COMMAND_ARG_RE = re.compile(r"^(?:commandline|command|cmd)$", re.I)


def _decode_arg(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def tool_call_evidence(item: dict) -> list[str]:
    """One line per state-changing tool call of a transcript step: the tool name and its
    path and command arguments, with file text, read-only tools and read-only commands
    left out."""
    lines = []
    for call in item.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        name = str(call.get("name") or "")
        if READ_ONLY_TOOL_RE.match(name):
            continue
        args = call.get("args")
        args = args if isinstance(args, dict) else {"args": args}
        command = next((_decode_arg(v) for k, v in args.items() if _COMMAND_ARG_RE.match(str(k))), None)
        if isinstance(command, str) and is_read_only_command(command):
            continue
        parts = []
        for key, value in args.items():
            if CONTENT_ARG_RE.search(str(key)):
                continue
            value = _decode_arg(value)
            parts.append(f"{key}={value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
        lines.append(f"{name} " + " ".join(parts))
    return lines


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
    steps, unparsed, evidence, evidence_len = [], 0, [], 0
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
            if evidence_len >= MAX_EVIDENCE_CHARS:
                continue
            # Evidence of what the agent did: its state-changing tool calls. Not evidence:
            # the brief, the agent's thinking and prose (which may ask Claude to run a command
            # rather than report running it), and tool output (git status output, for one,
            # names files that Claude changed at the same time).
            new = tool_call_evidence(item)
            if not new and item.get("type") not in KNOWN_STEP_TYPES:
                # A format agy 1.5.32 does not write: keep all but the thinking. Too much
                # evidence errs towards reporting a change as the agent's (a limitation).
                new = [json.dumps({k: v for k, v in item.items() if k != "thinking"}, ensure_ascii=False)]
            evidence += new
            evidence_len += sum(len(t) for t in new)
    return {"available": True, "path": str(path), "steps": steps, "unparsed_lines": unparsed,
            "evidence": "\n".join(evidence)[:MAX_EVIDENCE_CHARS]}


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
    return findings, summary
