"""Reading the agent's reply, stderr and transcript for denied, blocked or
incomplete actions, and suspected causes of agent CLI errors."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any


AGENT_ERROR_PATTERNS = [  # order matters: first match wins
    ("conversation_not_found", r"conversation\b.{0,80}\bnot found"),
    ("timeout", r"print[- ]timeout|timed? ?out|deadline[_ ]exceeded"),
    ("auth", r"sign ?in|log ?in\b|logout|unauthenticated|not authenticated|oauth|eligibility|\b401\b"),
    ("quota", r"quota|rate[- ]limit|\b429\b|resource[_ ]exhausted"),
    ("model", r"unknown model|invalid model|not recognized as a known model|"
              r"model\b.{0,60}\b(?:not found|unknown|unsupported|invalid|unavailable)"),
    ("network", r"network|connection (?:refused|reset)|\bdns\b|\btls\b|proxy|unreachable|\b50[234]\b"),
]


def suspect_cause(text: str) -> str | None:
    for cause, pattern in AGENT_ERROR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return cause
    return None


# Reply sections of charter v2. "Infrastructure requests" is the v1 name of
# "Requirements"; it is still read for conversations started under v1.
CHARTER_SECTIONS = ("Status", "Summary", "Files changed", "Commands run", "Requirements",
                    "Limitations", "Infrastructure requests", "Open questions")
REQUIRED_SECTIONS = ("Status", "Requirements", "Limitations")
NOT_PROSE_SECTIONS = ("Status", "Requirements", "Limitations", "Infrastructure requests")
_NAMES = "|".join(re.escape(s) for s in CHARTER_SECTIONS)
# "Status:" is common in ordinary prose, so the plain "Name: text" form is not
# accepted for it; it needs a heading or bold text.
_COLON_NAMES = "|".join(re.escape(s) for s in CHARTER_SECTIONS if s != "Status")
_SECTION_HEADING_RES = [
    re.compile(rf"^[ \t]*#{{1,6}}[ \t]+(?:\*\*|__)?({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*$()", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)[ \t]*:?[ \t]*(.*)$", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?({_COLON_NAMES})[ \t]*:[ \t]*(.*)$", re.I),
]
_OTHER_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+\S")
_NONE_RE = re.compile(r"^(?:none|n/?a|nothing(?: to report)?|no limitations?|no issues)"
                      r"(?:\s*[.!]|\s*[-\u2013\u2014:;,]\s|\s*$)", re.I)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

DENIAL_PATTERNS = [
    ("permission", r"\bpermission (?:was |has been )?denied\b"),
    ("permission", r"\bauto[- ]?denied\b"),
    # Past tense only: "invalid values are rejected" describes what the delivered code does,
    # not an action of the agent that was refused (a false alarm in the P3 end-to-end run).
    ("permission", r"\b(?:was|were|been|got) (?:automatically |auto[- ])?(?:denied|rejected|blocked)\b"),
    ("permission", r"\brequires? (?:user |explicit |manual )?(?:approval|confirmation)\b"),
    ("permission", r"\b(?:blocked|prevented|restricted) by (?:the )?(?:sandbox|policy|permissions?)\b"),
    ("permission", r"\bnot (?:allowed|permitted) to (?:run|execute|write|edit|modify|create|delete|access)\b"),
    ("permission", r"\baccess is denied\b|\boperation not permitted\b"),
    ("possibly_incomplete", r"\b(?:I|we) (?:could not|couldn't|cannot|can't|was unable to|am unable to|"
                            r"wasn't able to|was not able to) (?:run|execute|write|edit|modify|create|"
                            r"delete|access|install|commit|verify|complete|test)\b"),
]


def _canonical_section(name: str) -> str:
    for s in CHARTER_SECTIONS:
        if s.lower() == name.lower():
            return s
    return name


def split_sections(text: str) -> tuple[dict[str, str], str]:
    """Return the charter report sections and the remaining prose for heuristics.

    The remaining prose excludes fenced code, inline code, and the sections in
    NOT_PROSE_SECTIONS, which are evaluated separately.
    """
    sections: dict[str, list[str]] = {}
    current: str | None = None
    prose: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code:
            if current:
                sections[current].append(line)
            continue
        match = None
        for rx in _SECTION_HEADING_RES:
            match = rx.match(line)
            if match:
                break
        if match:
            current = _canonical_section(match.group(1))
            sections[current] = [match.group(2)] if match.group(2).strip() else []
            continue
        if current and _OTHER_HEADING_RE.match(line):
            current = None
        if current:
            sections[current].append(line)
        if current not in NOT_PROSE_SECTIONS:
            prose.append(_INLINE_CODE_RE.sub("", line))
    return {k: "\n".join(v).strip() for k, v in sections.items()}, "\n".join(prose)


def meaningful(body: str | None) -> str | None:
    """Return the section text unless it only says "none" (or is empty)."""
    if not body:
        return None
    lines = [re.sub(r"^[-*+\d.)\s]+", "", ln).strip() for ln in body.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines or all(_NONE_RE.match(ln) for ln in lines):
        return None
    return body.strip()


TASK_STATUSES = ("completed", "paused", "partial", "not_completed")
_STATUS_RES = [  # order matters: "not completed" and "partially completed" before "completed"
    ("not_completed", re.compile(r"^(?:not[ -]?completed?|incomplete|not done|failed|"
                                 r"could not (?:be )?complete[d]?)\b", re.I)),
    ("partial", re.compile(r"^partial(?:ly)?\b", re.I)),
    ("paused", re.compile(r"^(?:paused|on hold|waiting)\b", re.I)),
    ("completed", re.compile(r"^(?:completed?|done|finished)\b", re.I)),
]
_MARKUP_RE = re.compile(r"[*_`]+")
_ITEM_RE = re.compile(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+(.*)$")
_SEVERITY_RE = re.compile(r"^(?:\*\*|__)?[\[(]?[ \t]*(blocking|quality(?:[- ]impacting)?|optional|handover)[ \t]*[\])]?"
                          r"(?:\*\*|__)?[ \t]*[:\-\u2013\u2014]?[ \t]*(.*)$", re.I | re.S)
MAX_REQUIREMENTS = 20


def parse_status(body: str | None) -> tuple[str | None, str | None]:
    """Return (task status, explanation) from the reply's Status section.

    The status is one of TASK_STATUSES, "unrecognised" if the section says
    something else, or None if there is no Status section.
    """
    if body is None:
        return None, None
    text = " ".join(_MARKUP_RE.sub("", body).split())
    text = re.sub(r"^[-+]\s*", "", text)
    for status, rx in _STATUS_RES:
        m = rx.match(text)
        if m:
            return status, text[m.end():].lstrip(" .:;,\u2013\u2014-") or None
    return "unrecognised", text[:300] or None


def parse_requirements(body: str | None, section: str) -> list[dict]:
    """Return the requirements listed in a reply section, one per list item.

    Severity is blocking, quality, optional, handover (an ordinary administrative handover to
    Claude, such as reviewing and committing finished work), or "unspecified" if the item has
    no tag.
    """
    if meaningful(body) is None:
        return []
    items: list[str] = []
    for line in body.splitlines():
        m = _ITEM_RE.match(line)
        if m:
            items.append(m.group(1).strip())
        elif line.strip():
            if items:
                items[-1] += " " + line.strip()   # continuation of the previous item
            else:
                items.append(line.strip())
    out = []
    for item in items:
        if _NONE_RE.match(item):
            continue
        m = _SEVERITY_RE.match(item)
        if m:
            tag, text = m.group(1).lower(), m.group(2)
            severity = "quality" if tag.startswith("quality") else tag
        else:
            severity, text = "unspecified", item
        out.append({"severity": severity, "text": text.strip()[:1000], "section": section})
    if len(out) > MAX_REQUIREMENTS:
        extra = len(out) - MAX_REQUIREMENTS
        out = out[:MAX_REQUIREMENTS] + [{"severity": "unspecified", "section": section,
                                         "text": f"... and {extra} more (see the full response)"}]
    return out


def heuristic_findings(text: str, source: str) -> list[dict]:
    findings: list[dict] = []
    windows: list[tuple[int, int]] = []
    for kind, pattern in DENIAL_PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            start, end = max(0, m.start() - 80), min(len(text), m.end() + 80)
            if any(start < w_end and w_start < end for w_start, w_end in windows):
                continue   # the same passage, matched by another pattern
            windows.append((start, end))
            snippet = " ".join(text[start:end].split())
            findings.append({"kind": kind, "basis": "heuristic",
                             "detail": f"{source} suggests a denied or incomplete action: \u00ab{snippet}\u00bb"})
            if len(findings) >= 5:
                return findings
    return findings


DENIAL_KEY_RE = re.compile(r"denial|denied|permission|blocked|rejected", re.I)


def json_denial_findings(data: dict) -> list[dict]:
    hits: list[tuple[str, Any]] = []

    def walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                p = f"{path}.{key}" if path else str(key)
                if DENIAL_KEY_RE.search(str(key)) and value not in (None, False, "", [], {}, 0):
                    hits.append((p, value))
                else:
                    walk(value, p)
        elif isinstance(obj, list):
            for i, value in enumerate(obj):
                walk(value, f"{path}[{i}]")

    walk({k: v for k, v in data.items() if k != "response"}, "")
    return [{"kind": "permission", "basis": "agent_json",
             "detail": f"agent JSON field {p} = {json.dumps(v, ensure_ascii=False)[:300]}"}
            for p, v in hits[:10]]


FALLBACK_RE = re.compile(r"fall(?:ing|s)?[ -]?back|sandbox\b.{0,40}\b(?:unavailable|not available|disabled)|"
                         r"mode\b.{0,40}\b(?:unavailable|not available|has no effect|ignored)", re.I)
# agy 1.5.32's notice for a soft denial (observed): 'jetski: no output produced — a tool
# required the "write_file" permission that headless mode cannot prompt for, so it was
# auto-denied. Add an allow-rule ...'
AUTO_DENIED_RE = re.compile(r"auto[- ]?denied|cannot prompt for", re.I)


def stderr_findings(stderr_text: str) -> tuple[list[dict], list[str]]:
    text = stderr_text.strip()
    if not text:
        return [], []
    limitations = []
    fallback_seen = False
    other_lines = []
    for line in text.splitlines():
        if AUTO_DENIED_RE.search(line):
            limitations.append({"kind": "permission", "basis": "stderr",
                                "detail": "agent CLI auto-denied a tool action it could not ask "
                                          "approval for: " + line.strip()[:400]})
        elif FALLBACK_RE.search(line) and not fallback_seen:
            fallback_seen = True
            limitations.append({"kind": "mode_fallback", "basis": "stderr",
                                "detail": "agent CLI reported a mode or sandbox fallback: " + line.strip()[:300]})
        else:
            other_lines.append(line)
    limitations += heuristic_findings("\n".join(other_lines), "agent CLI stderr")
    warnings = [] if limitations else ["agent CLI wrote to stderr: " + text[-300:]]
    return limitations, warnings


OK_STEP_STATUSES = {"DONE"}
MAX_EVIDENCE_CHARS = 2_000_000
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)
# A failed tool step is a denial only if its error says so; other tool errors ("file does
# not exist", a failing command) are part of ordinary work and are only counted.
DENIAL_ERROR_RE = re.compile(r"\bdenied\b|\bnot (?:allowed|permitted)\b|\bpermission\b|\bdisallowed\b|"
                             r"\bforbidden\b|\b(?:blocked|rejected) by\b|"
                             r"\brequires? (?:user |explicit )?(?:approval|confirmation)\b", re.I)
MAX_TOOL_ERROR_SAMPLES = 5

# agy transcript format (observed with agy 1.5.32): the agent's actions are the tool_calls of
# PLANNER_RESPONSE steps, with every argument value JSON-encoded as a string; tool results
# are GENERIC steps. Step types not listed here are kept whole as evidence, in case a later
# agy version records actions differently.
KNOWN_STEP_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE"}
# Tools that only read: their arguments are no evidence that the agent changed anything.
READ_ONLY_TOOL_RE = re.compile(r"^(?:read|view|list|grep|find|search|get|fetch|open)(?:_|$)", re.I)
# Arguments that carry file text rather than a path or a command (write_file Content,
# edit_file Target and Replacement, ArtifactMetadata). File text often names other files.
CONTENT_ARG_RE = re.compile(r"content|metadata|replacement|instruction|summary|description|^target$", re.I)


def _decode_arg(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


# Commands that only read. A command counts as read-only only if every part of it (split at
# ; && || |) starts with one of these and nothing is redirected with ">"; anything else, a
# script or an unknown program included, may write and stays evidence.
READ_ONLY_COMMANDS = {
    "get-content", "gc", "cat", "type", "more", "head", "tail", "select-string", "sls", "findstr",
    "grep", "rg", "ls", "dir", "gci", "get-childitem", "test-path", "get-item", "gi", "resolve-path",
    "where", "where.exe", "which", "pwd", "get-location", "echo", "write-output", "select-object",
    "measure-object", "sort-object", "where-object", "format-list", "format-table", "out-string", "wc",
}
GIT_READ_ONLY = {"status", "diff", "log", "show", "blame", "ls-files", "rev-parse", "describe",
                 "shortlog", "grep", "cat-file", "ls-tree"}
_COMMAND_PART_RE = re.compile(r"\s*(?:;|&&|\|\||\|)\s*")
_COMMAND_ARG_RE = re.compile(r"^(?:commandline|command|cmd)$", re.I)


def is_read_only_command(command: str) -> bool:
    command = command.strip().strip("`")
    if not command or ">" in command:
        return False
    for part in _COMMAND_PART_RE.split(command):
        words = part.split()
        if not words:
            continue
        first = words[0].strip("&'\"").replace("\\", "/").rsplit("/", 1)[-1].lower()
        if first in ("git", "git.exe"):
            sub = next((w for w in words[1:] if not w.startswith("-")), "").lower()
            if sub not in GIT_READ_ONLY:
                return False
        elif first not in READ_ONLY_COMMANDS:
            return False
    return True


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
