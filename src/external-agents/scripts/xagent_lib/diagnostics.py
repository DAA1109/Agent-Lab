"""Reading the agent's reply and stderr for denied, blocked or incomplete actions, the
charter's reply sections, read-only commands, and suspected causes of agent CLI errors.
Shared by every driver; a CLI's own records (agy's transcript, for one) are
read by its driver."""

from __future__ import annotations

import json
import re
from typing import Any


AGENT_ERROR_PATTERNS = [  # order matters: first match wins
    ("conversation_not_found", r"conversation\b.{0,80}\bnot found"),
    ("timeout", r"print[- ]timeout|timed? ?out|deadline[_ ]exceeded"),
    ("auth", r"sign ?in|log ?in\b|logout|unauthenticated|not authenticated|oauth|eligibility|\b401\b"),
    ("quota", r"quota|rate[- ]limit|usage limit|\b429\b|resource[_ ]exhausted"),
    ("model", r"unknown model|invalid model|not recognized as a known model|"
              r"model\b.{0,60}\b(?:not found|unknown|unsupported|invalid|unavailable|not supported|does not exist)|"
              r"\bdo(?:es)? not have access to (?:the )?model"),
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
# Read item by item (parse_requirements); their text keeps its fence lines, so that code is told apart.
REQUIREMENT_SECTIONS = ("Requirements", "Infrastructure requests")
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


FENCE, CODE = "fence", "code"


def _fence(line: str) -> tuple[str, int, str] | None:
    """(character, length, rest of the line) if the line, after its indentation, starts with a run of
    three or more backticks or tildes; else None."""
    text = line.lstrip()
    char = text[:1]
    if char not in ("`", "~"):
        return None
    length = len(text) - len(text.lstrip(char))
    return (char, length, text[length:]) if length >= 3 else None


def fenced_code_lines(lines: list[str]) -> list[str | None]:
    """Mark each line FENCE (the opening or closing line of a fenced code block), CODE (inside one) or
    None (outside).

    The rules follow CommonMark's fenced code blocks as far as reading the reply sections needs them
    (0.11.3, Phase 4C finding D-1):
    - an opening fence is a run of at least three backticks or tildes; a backtick fence's info string
      contains no backtick, and a tilde run followed directly by "^" is a Python 3.11+ error-location
      marker in a traceback (e.g. "~~~~~~^^^^"), not a fence;
    - the block ends at the first later line that holds only a run of the opener's character, at least
      as long as the opener, so a line of the other character, a shorter run or a run followed by
      other text is part of the code.
    Two deliberate differences, because the reader does not track Markdown containers and must not
    lose the sections after a stray marker: indentation is not limited (fences inside list items are
    indented), and an opening fence that is never closed is ordinary text, not a block that runs to
    the end of the reply.
    """
    fences = [_fence(line) for line in lines]
    # The longest closing fence of each character at or after each line, so that an opening fence
    # without a closing one is recognised without scanning ahead from it.
    longest = {"`": [0] * (len(lines) + 1), "~": [0] * (len(lines) + 1)}
    for i in range(len(lines) - 1, -1, -1):
        for char in longest:
            longest[char][i] = longest[char][i + 1]
        f = fences[i]
        if f and not f[2].strip():
            longest[f[0]][i] = max(longest[f[0]][i], f[1])
    marks: list[str | None] = [None] * len(lines)
    i = 0
    while i < len(lines):
        f = fences[i]
        opens = bool(f) and (("`" not in f[2]) if f[0] == "`" else not f[2].startswith("^"))
        if not opens or longest[f[0]][i + 1] < f[1]:
            i += 1
            continue
        marks[i] = FENCE
        i += 1
        while not (fences[i] and fences[i][0] == f[0] and fences[i][1] >= f[1] and not fences[i][2].strip()):
            marks[i] = CODE
            i += 1
        marks[i] = FENCE
        i += 1
    return marks


def split_sections(text: str) -> tuple[dict[str, str], str]:
    """Return the charter report sections and the remaining prose for heuristics.

    The remaining prose excludes fenced code (fenced_code_lines), inline code, and the sections in
    NOT_PROSE_SECTIONS, which are evaluated separately. A section's text keeps the code inside it,
    without the fence lines, except in REQUIREMENT_SECTIONS, which keep them for parse_requirements;
    a heading inside fenced code does not start a section.
    """
    sections: dict[str, list[str]] = {}
    current: str | None = None
    prose: list[str] = []
    lines = text.splitlines()
    for line, mark in zip(lines, fenced_code_lines(lines)):
        if mark == FENCE:
            if current in REQUIREMENT_SECTIONS:
                sections[current].append(line)
            continue
        if mark == CODE:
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
# A bracketed tag with an importance and a timing, in either order, e.g. "[blocking, future]",
# "[future blocking]", "[quality: current]", "[blocking:next-stage]" (charter v8).
# The tag may be bare, in bold (** or __), or in inline code: one pair of single backticks around
# exactly the bracketed tag, as charter v8 itself writes the formats ("`[blocking, current]`";
# 0.11.4, engineering review R-RUN-01, Razer N5). A tag opened with a backtick must close with a
# backtick that no other follows, so a lone, doubled or mismatched backtick, or a code span that also
# holds the item's text, leaves the item untagged, which counts as current. The bare form without
# brackets (_SEVERITY_RE) is not accepted in backticks: `blocking` is also an ordinary identifier.
_TAG_RE = re.compile(r"^(?:(?P<code>`)|\*\*|__)?"
                     r"[\[(][ \t]*(?P<words>[A-Za-z][A-Za-z \t,/:;+-]*?)[ \t]*[\])]"
                     r"(?(code)`(?!`)|(?:\*\*|__)?)"
                     r"[ \t]*[:\-\u2013\u2014]?[ \t]*(?P<text>.*)$", re.S)
_TAG_PHRASES = [(re.compile(r"quality[- ]impacting"), "quality"),
                (re.compile(r"(?:next|later|subsequent)[- ]?(?:stage|phase|task)s?"), "future")]
IMPORTANCE_WORDS = {"blocking": "blocking", "quality": "quality", "optional": "optional", "handover": "handover"}
TIMING_WORDS = {"current": "current", "now": "current", "future": "future", "later": "future"}
IMPORTANCE_ORDER = ("blocking", "quality", "optional", "handover")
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


def parse_tag(item: str) -> dict | None:
    """The importance and timing of a requirement item's tag, or None if it has no tag.

    Returns {severity, timing, timing_basis, text[, tag_note]}. The timing is "future" only when
    the tag says so; a tag without a timing is "current" (timing_basis "default"), so that no
    requirement is moved to a later stage unless the agent tagged it that way. A tag that names
    two importances keeps the more severe one, and one that names both timings is "current".
    """
    m = _TAG_RE.match(item)
    if m:
        words_text = m.group("words").lower()
        for rx, word in _TAG_PHRASES:
            words_text = rx.sub(word, words_text)
        words = [w for w in re.split(r"[^a-z]+", words_text) if w]
        if words and all(w in IMPORTANCE_WORDS or w in TIMING_WORDS for w in words):
            importances = sorted({IMPORTANCE_WORDS[w] for w in words if w in IMPORTANCE_WORDS},
                                 key=IMPORTANCE_ORDER.index)
            timings = {TIMING_WORDS[w] for w in words if w in TIMING_WORDS}
            out = {"severity": importances[0] if importances else "unspecified",
                   "timing": "current" if "current" in timings or not timings else "future",
                   "timing_basis": "tag" if timings else "default", "text": m.group("text")}
            notes = []
            if len(importances) > 1:
                notes.append(f"the tag names {' and '.join(importances)}: counted as {importances[0]}")
            if len(timings) > 1:
                notes.append("the tag names both current and future: counted as current")
            if notes:
                out["tag_note"] = "; ".join(notes)
            return out
        if words and words[0] in IMPORTANCE_WORDS:
            # "[blocking, soon]": an importance followed by words xagent does not know. Keep the
            # importance (the most severe named) and count the item as current.
            importances = sorted({IMPORTANCE_WORDS[w] for w in words if w in IMPORTANCE_WORDS},
                                 key=IMPORTANCE_ORDER.index)
            unknown = sorted({w for w in words if w not in IMPORTANCE_WORDS and w not in TIMING_WORDS})
            return {"severity": importances[0], "timing": "current", "timing_basis": "default",
                    "text": m.group("text"),
                    "tag_note": f"unrecognised word(s) in the tag ({', '.join(unknown)}): counted as "
                                f"{importances[0]}, current"}
    m = _SEVERITY_RE.match(item)
    if m:
        tag = m.group(1).lower()
        return {"severity": "quality" if tag.startswith("quality") else tag, "timing": "current",
                "timing_basis": "default", "text": m.group(2)}
    return None


def parse_requirements(body: str | None, section: str) -> list[dict]:
    """Return the requirements listed in a reply section, one per list item.

    Severity (importance) is blocking, quality, optional, handover (an ordinary administrative
    handover to Claude, such as reviewing and committing finished work), or "unspecified" if the
    item has no tag. Timing is "current" (needed for the task the agent was given) or "future"
    (needed for a later stage or task); an item without a timing in its tag is current
    (timing_basis "default"), never inferred from its wording.

    Fenced code (the body keeps its fence lines, split_sections) is quoted material, such as an
    example of a requirement or a command for Claude to run: it never starts an item, it continues
    the item it follows, and code before the first item belongs to no requirement. Whether an item
    says "none", and its tag, are read from the item's own text before its first line of code.
    """
    if meaningful(body) is None:
        return []
    lines = body.splitlines()
    items: list[list] = []   # per item: [its text, the length of its own text before any code, or None]
    for line, mark in zip(lines, fenced_code_lines(lines)):
        text = line.strip()
        m = _ITEM_RE.match(line) if mark is None else None
        if m:
            items.append([m.group(1).strip(), None])
        elif text and mark != FENCE and items:
            if mark == CODE and items[-1][1] is None:
                items[-1][1] = len(items[-1][0])
            items[-1][0] += " " + text            # continuation of the previous item
        elif text and mark is None:
            items.append([text, None])
    out = []
    for item, own in items:
        head = item[:own]
        if _NONE_RE.match(head):
            continue
        tag = parse_tag(head)
        if tag is not None:
            tag["text"] = item[len(head) - len(tag["text"]):]   # the item's text after its tag, code included
        else:
            tag = {"severity": "unspecified", "timing": "current", "timing_basis": "default", "text": item}
        entry = {"severity": tag["severity"], "timing": tag["timing"], "timing_basis": tag["timing_basis"],
                 "text": tag["text"].strip()[:1000], "section": section}
        if tag.get("tag_note"):
            entry["tag_note"] = tag["tag_note"]
        out.append(entry)
    if len(out) > MAX_REQUIREMENTS:
        extra = len(out) - MAX_REQUIREMENTS
        out = out[:MAX_REQUIREMENTS] + [{"severity": "unspecified", "timing": "current", "timing_basis": "default",
                                         "section": section,
                                         "text": f"... and {extra} more (see the full response)"}]
    return out


def is_current(requirement: dict) -> bool:
    """Whether a requirement concerns the task the agent was given (records from before xagent
    0.9.0 have no timing: all current)."""
    return requirement.get("timing", "current") != "future"


def requirement_summary(requirements: list[dict]) -> dict:
    """Counts per timing and importance, e.g. {"current": {"blocking": 1}, "future": {"quality": 2}}."""
    out: dict[str, dict[str, int]] = {}
    for r in requirements:
        timing = "current" if is_current(r) else "future"
        out.setdefault(timing, {})
        out[timing][r["severity"]] = out[timing].get(r["severity"], 0) + 1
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


# A failed tool action is a denial only if its error says so; other tool errors ("file does
# not exist", a failing command) are part of ordinary work and are only counted.
DENIAL_ERROR_RE = re.compile(r"\bdenied\b|\bnot (?:allowed|permitted)\b|\bpermission\b|\bdisallowed\b|"
                             r"\bforbidden\b|\b(?:blocked|rejected) by\b|"
                             r"\brequires? (?:user |explicit )?(?:approval|confirmation)\b", re.I)


# Refused writes in the output of a command that exited with code 0 (H7). A shell runs on after a
# failed step and exits with the last step's code: observed with agy 1.5.32 and 1.6.0, where
# "Set-Content ...; Write-Output ..." printed PowerShell's PermissionDenied error record and exited 0
# (pilot run ac49; H7 tests N1, N2). Only an error's structural form counts, never a phrase: a
# PowerShell error record (CategoryInfo PermissionDenied, or an UnauthorizedAccess error id), a
# PowerShell 7 concise error ("Verb-Noun: Access to the path '...' is denied."), a Python traceback
# that ends in PermissionError [Errno 13] / [WinError 5], cmd's "Access is denied." on a line of its
# own, a POSIX tool's "tool: ...: Permission denied" line, Node's EACCES/EPERM error, and .NET's
# unhandled UnauthorizedAccessException. Mentions in prose, a file's contents shown by a read-only
# command, and an error quoted inside a line do not match. Callers skip read-only commands, whose
# output is file contents, not errors of their own.
_PS_RECORD_RE = re.compile(r"^\s*\+ CategoryInfo\s*:\s*PermissionDenied\b|"
                           r"^\s*\+ FullyQualifiedErrorId\s*:\s*[\w.,]*UnauthorizedAccess", re.M)
# PowerShell wraps long messages at the console width, inside the path too (observed: "Daniel Xianzhao \r\nXia").
_PS_PATH_RE = re.compile(r"Access to the path '(?P<path>[^']{1,1000}?)' is\s+denied", re.S)
_PS_CONCISE_RE = re.compile(r"^(?P<cmd>[A-Z][a-z]+-[A-Z][A-Za-z]+): Access to the path '(?P<path>[^'\r\n]+)' is\s+denied\.",
                            re.M)
_TRACEBACK_RE = re.compile(r"^Traceback \(most recent call last\):", re.M)
_PY_EXC_RE = re.compile(r"^(?:PermissionError|OSError|IOError): \[(?:Errno 13|WinError 5)\] [^\r\n]*?"
                        r"(?:'(?P<path>[^'\r\n]+)')?\s*$", re.M)
_CMD_DENIED_RE = re.compile(r"^Access is denied\.\s*$", re.M)
_POSIX_DENIED_RE = re.compile(r"^[\w.+-]{1,40}: (?:cannot [a-z ]{2,40}?'(?P<path>[^'\r\n]+)'|(?P<path2>[^:\r\n]{1,300})): "
                              r"(?:Permission denied|Read-only file system)\s*$", re.M)
_NODE_DENIED_RE = re.compile(r"^(?:\w*Error): (?:EACCES|EPERM): [^,\r\n]*, \w+ '(?P<path>[^'\r\n]+)'", re.M)
_DOTNET_DENIED_RE = re.compile(r"^Unhandled exception\. System\.UnauthorizedAccessException: "
                               r"(?:[^'\r\n]*'(?P<path>[^'\r\n]+)')?[^\r\n]*$", re.M)
MAX_REFUSALS = 10


def _excerpt(text: str, start: int, end: int, limit: int = 300) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    return " ".join(text[line_start:line_end if line_end != -1 else len(text)].split())[:limit]


def write_refusals(output: str) -> list[dict]:
    """Refused writes or other permission failures that a command's own output shows by their
    structural form: [{"signature", "path" (None when the error does not name one), "excerpt"}]."""
    found: list[dict] = []
    record_end = -1
    for match in _PS_RECORD_RE.finditer(output):
        if match.start() < record_end:      # the same error record's second line
            continue
        following = re.search(r"\r?\n\s*\r?\n|\r?\n(?!\s)", output[match.end():])
        record_end = match.end() + (following.start() if following else len(output))
        window = output[max(0, match.start() - 1500):match.start()]
        paths = list(_PS_PATH_RE.finditer(window))
        found.append({"signature": "powershell_error_record",
                      "path": re.sub(r"\r?\n", "", paths[-1].group("path")) if paths else None,
                      "excerpt": " ".join(window[paths[-1].start():].split())[:300] if paths
                      else _excerpt(output, match.start(), match.end())})
    if not found:   # a concise error is the same failure as a full record of it
        for match in _PS_CONCISE_RE.finditer(output):
            found.append({"signature": "powershell_error", "path": re.sub(r"\r?\n", "", match.group("path")),
                          "excerpt": _excerpt(output, match.start(), match.end())})
    first_traceback = _TRACEBACK_RE.search(output)
    if first_traceback:
        for match in _PY_EXC_RE.finditer(output, first_traceback.end()):
            found.append({"signature": "python_traceback", "path": match.group("path"),
                          "excerpt": _excerpt(output, match.start(), match.end())})
    for pattern, signature in ((_CMD_DENIED_RE, "cmd_access_denied"), (_POSIX_DENIED_RE, "posix_permission_denied"),
                               (_NODE_DENIED_RE, "node_permission_error"),
                               (_DOTNET_DENIED_RE, "dotnet_unauthorized_access")):
        for match in pattern.finditer(output):
            path = match.groupdict().get("path") or match.groupdict().get("path2")
            found.append({"signature": signature, "path": path.strip() if path else None,
                          "excerpt": _excerpt(output, match.start(), match.end())})
    return found[:MAX_REFUSALS]


def refusal_finding(refusals: list[dict], command: str, exit_code: Any, ref: str | None = None) -> dict:
    """The limitation for a command that exited normally although its output shows refused writes."""
    first = refusals[0]
    target = f" ({first['path']})" if first.get("path") else ""
    named = [r["path"] for r in refusals if r.get("path")]
    in_command = any(p and p.replace("\\", "/").lower() in command.replace("\\", "/").lower() for p in named)
    return {"kind": "permission", "basis": "command_output",
            "detail": (f"a terminal command exited with code {exit_code} but its output shows "
                       f"{len(refusals)} refused write(s) or permission failure(s){target}: the exit code does not "
                       f"show that the command did what it was meant to. Command: {command[:200]}"
                       + (f" [{ref}]" if ref else "")),
            "evidence": first["excerpt"][:300],
            "signatures": sorted({r["signature"] for r in refusals}),
            "paths": named[:MAX_REFUSALS], "path_in_command": in_command}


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
