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
    ("timeout", r"print[- ]timeout|timed? ?out|deadline exceeded"),
    ("auth", r"sign ?in|log ?in\b|logout|unauthenticated|not authenticated|oauth|eligibility|\b401\b"),
    ("quota", r"quota|rate[- ]limit|\b429\b|resource[_ ]exhausted"),
    ("model", r"unknown model|model\b.{0,60}\b(?:not found|unknown|unsupported|invalid|unavailable)"),
    ("network", r"network|connection (?:refused|reset)|\bdns\b|\btls\b|proxy|unreachable|\b50[234]\b"),
]


def suspect_cause(text: str) -> str | None:
    for cause, pattern in AGENT_ERROR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return cause
    return None


CHARTER_SECTIONS = ("Summary", "Files changed", "Commands run", "Limitations",
                    "Infrastructure requests", "Open questions")
_NAMES = "|".join(re.escape(s) for s in CHARTER_SECTIONS)
_SECTION_HEADING_RES = [
    re.compile(rf"^[ \t]*#{{1,6}}[ \t]+(?:\*\*|__)?({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*$()", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)[ \t]*:?[ \t]*(.*)$", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?({_NAMES})[ \t]*:[ \t]*(.*)$", re.I),
]
_OTHER_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+\S")
_NONE_RE = re.compile(r"^(?:none|n/?a|nothing(?: to report)?|no limitations?|no issues)"
                      r"(?:\s*[.!]|\s*[-\u2013\u2014:;,]\s|\s*$)", re.I)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

DENIAL_PATTERNS = [
    ("permission", r"\bpermission (?:was |has been )?denied\b"),
    ("permission", r"\bauto[- ]?denied\b"),
    ("permission", r"\b(?:was|were|been|got|is|are) (?:automatically |auto[- ])?(?:denied|rejected|blocked)\b"),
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

    The remaining prose excludes fenced code, inline code, and the "Limitations"
    and "Infrastructure requests" sections, which are evaluated separately.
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
        if current not in ("Limitations", "Infrastructure requests"):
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


def heuristic_findings(text: str, source: str) -> list[dict]:
    findings, seen = [], set()
    for kind, pattern in DENIAL_PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            start, end = max(0, m.start() - 80), min(len(text), m.end() + 80)
            snippet = " ".join(text[start:end].split())
            if snippet in seen:
                continue
            seen.add(snippet)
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
                         r"mode\b.{0,40}\b(?:unavailable|not available)", re.I)


def stderr_findings(stderr_text: str) -> tuple[list[dict], list[str]]:
    text = stderr_text.strip()
    if not text:
        return [], []
    limitations = []
    for line in text.splitlines():
        if FALLBACK_RE.search(line):
            limitations.append({"kind": "mode_fallback", "basis": "stderr",
                                "detail": "agent CLI reported a mode or sandbox fallback: " + line.strip()[:300]})
            break
    limitations += heuristic_findings(text, "agent CLI stderr")
    warnings = [] if limitations else ["agent CLI wrote to stderr: " + text[-300:]]
    return limitations, warnings


OK_STEP_STATUSES = {"DONE"}
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)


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
    steps, unparsed = [], 0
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
            steps.append(step)
    return {"available": True, "path": str(path), "steps": steps, "unparsed_lines": unparsed}


def transcript_findings(transcript: dict, requested_model: str) -> tuple[list[dict], dict]:
    if not transcript.get("available"):
        return [], {"available": False, "reason": transcript.get("reason")}
    steps = transcript["steps"]
    findings = []
    for step in steps:
        status = str(step.get("status") or "")
        if status in OK_STEP_STATUSES:
            continue
        kind = "permission" if DENY_STATUS_RE.search(status) else "step_incomplete"
        findings.append({"kind": kind, "basis": "transcript",
                         "detail": f"step {step.get('step_index')} ({step.get('type')}) ended with "
                                   f"status {status or '(none)'}",
                         "evidence": step.get("content", "")[:200]})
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
    if transcript.get("unparsed_lines"):
        summary["unparsed_lines"] = transcript["unparsed_lines"]
    return findings, summary
