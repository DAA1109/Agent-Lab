"""Change attribution (attribution 2, xagent 0.8.0): which observed changes an agent's own
records show that it made. Provider-neutral: each driver turns its CLI's record of a run into
Actions; everything here is the same for every agent.

- Observed: every file that changed while the agent ran (workspace_changes.changed_paths).
- Attributed ("agent"): a successful, structured file modification of the agent names the
  file's exact path (Codex: a completed file_change; agy: a file tool such as write_file or
  edit_file whose result step succeeded).
- "possible": weaker evidence only. A state-changing command of the agent names the file, a
  folder it lies in (strictly inside the workspace or an additional directory) or a wildcard
  matching it; a file-tool call whose result is not recorded; a tool or record of a kind the
  driver does not know; or the agent's own report ("Files changed", "Commands run") names it.
  Commands and reports are text: a command that names a file may only read or test it, and a
  report may describe an earlier turn, so this is not reliable evidence. A folder named
  together with some of its subfolders (a path built from parts) stands for those subfolders
  only; of a report line, only the part naming the change counts (not its note or the outcome
  written after a command).
- "unattributed": no evidence, and the agent's record was read and covers all its actions.
  Claude, the user, another agent's concurrent run, or a command of the agent that does not name
  the file (a script that builds paths in a loop, say) may have made the change.
- "unknown": no evidence, and the agent's record is unavailable or incomplete (for example,
  its subagents' actions are not in it).

Never evidence: a bare file name, the folder an agent was assigned, file timestamps, a file the
agent only read, tool output, the agent's prose or thinking, the brief, or the fact that a file
changed during the run. Failed or declined modifications are kept as attempts, not evidence.

"agent" means that the agent's own action changed the file during the run, not that the agent
wrote all of its final contents: someone else may have changed it in the same period. Concurrent
xagent runs that also claim a file are named per file (concurrency module); Claude's and the
user's own changes leave no record that xagent can read.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

from .diagnostics import is_read_only_command
from .pathmatch import (MAX_PATTERN_CANDIDATES, PathIndex, command_parts, component_names, directory_changes, key,
                        resolve, words)

SCHEMA = "xagent.attribution/2"
FILE_EDIT, COMMAND, TOOL, RECORD, SELF_REPORT = "file_edit", "command", "tool", "record", "self_report"
SUCCEEDED, FAILED, NOT_RUN, UNKNOWN = "succeeded", "failed", "not_run", "unknown"
AGENT, POSSIBLE, UNATTRIBUTED, UNKNOWN_ORIGIN = "agent", "possible", "unattributed", "unknown"
# path_basis: the strongest kind of evidence for a file, in this order.
BASIS_ORDER = (FILE_EDIT, COMMAND, TOOL, RECORD, SELF_REPORT)
MAX_EVIDENCE_PER_FILE = 5
MAX_AMBIGUOUS = 20
MAX_NAMED = 200              # characters of the path as written, kept with each piece of evidence
DETAIL_LIMIT = 160
_NONE_LINE_RE = re.compile(r"^\s*(?:[-*+]\s*)?(?:none|n/?a|nothing|no files?(?: changed)?)\.?\s*$", re.I)
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
_NOTE_RE = re.compile(r"\s+[—–-]\s+|:\s|\s\(")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_RESULT_RE = re.compile(r"\s(?:->|→|=>|—|–)\s|\s\((?:exit|exited|passed|failed|ok)\b|:\s+(?:exit|exited|passed|failed|ok)\b", re.I)
_PATHLIKE_RE = re.compile(r"[./\\]")

METHOD = (
    "attribution 2 (xagent 0.8.0): a changed file is the agent's ('agent') when a successful, "
    "structured file modification in the agent's own record names its exact path (Codex: a completed "
    "file_change; agy: a file tool such as write_file or edit_file whose result succeeded; of a copy, only "
    "the destination). 'possible': "
    "weaker evidence only (a state-changing command naming the file, a folder strictly inside the "
    "workspace or an additional directory that contains it, or a matching wildcard; a file-tool call "
    "without a recorded result; an unknown tool or record; or the agent's own report). 'unattributed': no "
    "evidence in a complete record; 'unknown': no evidence and the record is missing or incomplete. Paths "
    "are compared as canonical absolute paths, resolved against the working directory they were written "
    "in; a bare file name, a folder assignment, a timestamp, a read, tool output or prose is never "
    "evidence, and failed or declined modifications are attempts, not evidence. 'agent' means the agent's "
    "action changed the file during the run, not that it wrote all of its final contents")
AUTHORSHIP_NOTE = (
    "'agent' shows that the agent's own action changed the file during the run. It does not establish that "
    "the agent wrote all of the file's final contents: Claude, the user or another agent may have changed "
    "the same file in the same period. concurrent_runs and the files' concurrent_claims name xagent runs "
    "that overlapped this one; Claude's and the user's own changes leave no record xagent can read")


@dataclass
class Action:
    """One action of the agent, from its CLI's own record of the run.

    kind: file_edit (a structured file modification naming its files), command (a terminal
    command, read-only ones left out), tool (another state-changing tool) or record (an entry
    of a kind the driver does not know, kept as text). outcome: succeeded, failed (a command
    that ran but failed; a file modification that was not applied), not_run (refused or
    declined before it ran) or unknown (no result recorded, or none that can be tied to it
    reliably). cwd is where relative paths in it are resolved (None: the workspace). ref locates
    it in the CLI's record. pairing says how its outcome was tied to it: "id" (an identifier the
    CLI records, Codex), "path" (the result names the action's own path), "single" (the only call
    of its step), "order" (by order, checked: see agy_transcript.pair_results), or "unpaired" /
    "ambiguous" (no reliable tie: the outcome is unknown). unresolved names what the record of a
    structured modification does not say reliably (agy: a copy's "destination"; a move's "source",
    "destination" or both); its paths are then those it may have changed, and the record does not count
    as complete (R-GOV-07).
    """
    kind: str
    outcome: str
    tool: str = ""
    paths: list[str] = field(default_factory=list)
    command: str | None = None
    cwd: str | None = None
    ref: str = ""
    actor: str | None = None
    pairing: str | None = None
    unresolved: str | None = None

    def text(self) -> str:
        if self.kind in (COMMAND, RECORD):
            return f"{self.tool} {self.command or ''}".strip()
        return f"{self.tool} {' '.join(self.paths)}".strip()

    def counts_as_evidence(self) -> bool:
        """Refused actions never ran; failed file modifications were not applied."""
        return self.outcome != NOT_RUN and not (self.kind == FILE_EDIT and self.outcome == FAILED)

    def changed_files(self) -> bool:
        """A successful structured file modification, whether or not its record says which files (unresolved)."""
        return self.outcome == SUCCEEDED and (self.kind == FILE_EDIT or self.unresolved is not None)


def evidence_text(actions: list[Action]) -> str:
    """One line per action that may have changed something (for the record and for Git and
    package-management evidence)."""
    return "\n".join(a.text() for a in actions if a.counts_as_evidence())


def action_counts(actions: list[Action]) -> dict:
    counts: dict[str, dict[str, int]] = {}
    for a in actions:
        by = counts.setdefault(a.kind, {})
        by[a.outcome] = by.get(a.outcome, 0) + 1
    return counts


@dataclass
class RunEvidence:
    """What the shared layer needs to attribute one run's changes."""
    actions: list[Action]
    complete: bool                 # the agent's record was read and covers all of its actions
    workspace: str
    roots: list[str]               # the workspace and the additional directories
    report_files: str = ""         # the reply's "Files changed" section
    report_commands: str = ""      # the reply's "Commands run" section
    gap: str | None = None         # why the record is incomplete, if it is

    def command_text(self) -> str:
        """Commands that ran or that the agent reports, for Git and package-management evidence."""
        ran = [a.command or "" for a in self.actions if a.kind in (COMMAND, RECORD) and a.counts_as_evidence()]
        return "\n".join([*ran, self.report_commands])


def _short(text: str) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= DETAIL_LIMIT else text[:DETAIL_LIMIT] + "..."


def _report_candidates(line: str) -> list[str]:
    """Path candidates of a "Files changed" line: the part that names the change, not its note.
    "- `a/b.py` (adapted from `c/b.py`)" names a/b.py only; "- Updated: a.py, b.py" names the list
    after the label."""
    stripped = _BULLET_RE.sub("", line).strip()
    parts = _NOTE_RE.split(stripped, maxsplit=1)
    head = parts[0]
    if len(parts) > 1 and not _PATHLIKE_RE.search(head):     # a label, then the list
        head = parts[1]
    return list(dict.fromkeys([*_LINK_RE.findall(head), head.strip().strip("`*_"), *words(head)]))


def _report_command(line: str) -> str:
    """The command of a "Commands run" line, without the outcome the agent wrote after it
    ("- `pytest -q` -> 2 failed in tests/x.py" names no file)."""
    stripped = _BULLET_RE.sub("", line).strip()
    span = _CODE_SPAN_RE.match(stripped)
    if span:
        return span.group(1)
    return _RESULT_RE.split(stripped, maxsplit=1)[0].strip().strip("`")


def _matches(index: PathIndex, candidates: list[str], bases: list[str]) -> list[tuple[str, str, str]]:
    """(relative path, match kind, the path as written) for the changed files the candidates name."""
    found: dict[str, tuple[str, str]] = {}
    patterns = 0
    names = component_names(candidates)
    for cand in candidates:
        for base in bases:
            k = resolve(cand, base)
            if k is None:
                continue
            hits = index.match(k, names)
            if not hits and ("*" in k or "?" in k) and patterns < MAX_PATTERN_CANDIDATES:
                patterns += 1
                hits = index.match_pattern(k)
            for rel, how in hits:
                if rel not in found or (how == "exact" and found[rel][0] != "exact"):
                    found[rel] = (how, cand[:MAX_NAMED])
    return [(rel, how, named) for rel, (how, named) in found.items()]


def collect(rel_paths: list[str], base: str, ev: RunEvidence) -> tuple[dict, dict, list[dict], list[str]]:
    """Evidence and attempts per changed path (relative to base), ambiguous report entries, and
    the commands that ran without naming any changed file."""
    index = PathIndex(base, rel_paths, ev.roots)
    evidence: dict[str, list[dict]] = {}
    attempts: dict[str, list[dict]] = {}
    ambiguous: list[dict] = []
    unnamed: list[str] = []

    def add(target: dict, rel: str, entry: dict) -> None:
        items = target.setdefault(rel, [])
        if len(items) < MAX_EVIDENCE_PER_FILE and entry not in items:
            items.append(entry)

    for a in ev.actions:
        cwd = a.cwd or ev.workspace
        entry = {"kind": a.kind, "tool": a.tool, "ref": a.ref, "outcome": a.outcome}
        if a.pairing:
            entry["pairing"] = a.pairing
        if a.actor:
            entry["actor"] = a.actor
        if a.kind in (FILE_EDIT, TOOL):
            hits = _matches(index, a.paths, [cwd])
        else:
            text = a.command or ""
            parts = command_parts(text) if a.kind == COMMAND else [text]
            parts = [p for p in parts if a.kind != COMMAND or not is_read_only_command(p)]
            cands = [w for p in parts for w in words(p)]
            hits = _matches(index, list(dict.fromkeys(cands)), [cwd, *directory_changes(text, cwd)])
            entry["detail"] = _short(text)
            if not hits and a.kind == COMMAND and a.counts_as_evidence():
                unnamed.append(_short(text))
        for rel, how, named in hits:
            item = {**entry, "match": how, "named": named}
            if a.counts_as_evidence():
                add(evidence, rel, item)
            elif how == "exact":
                add(attempts, rel, item)

    sections = (("Files changed", ev.report_files), ("Commands run", ev.report_commands))
    for section, text in sections:
        for line in (text or "").splitlines():
            if not line.strip() or _NONE_LINE_RE.match(line):
                continue
            if section == "Commands run":
                command = _report_command(line)
                if is_read_only_command(command):
                    continue
                cands = words(command)
            else:
                cands = _report_candidates(line)
            hits = _matches(index, cands, [ev.workspace])
            if not hits and section == "Files changed":
                for cand in cands:
                    tails = index.match_suffix(cand)
                    if len(tails) == 1:
                        hits = [(tails[0], "suffix", cand[:MAX_NAMED])]
                        break
                    if len(tails) > 1 and len(ambiguous) < MAX_AMBIGUOUS:
                        ambiguous.append({"section": section, "text": _short(line), "candidates": tails[:10]})
                        break
            for rel, how, named in hits:
                add(evidence, rel, {"kind": SELF_REPORT, "section": section, "match": how, "named": named,
                                    "detail": _short(line)})
    return evidence, attempts, ambiguous, unnamed


def classify(items: list[dict], complete: bool) -> str:
    if any(e["kind"] == FILE_EDIT and e["match"] == "exact" and e.get("outcome") == SUCCEEDED for e in items):
        return AGENT
    if items:
        return POSSIBLE
    return UNATTRIBUTED if complete else UNKNOWN_ORIGIN


def basis(items: list[dict]) -> str | None:
    kinds = {e["kind"] for e in items}
    return next((k for k in BASIS_ORDER if k in kinds), None)


def attribute(rel_paths: list[str], listed: list[str], base: str, ev: RunEvidence) -> tuple[dict[str, str], dict]:
    """Classify rel_paths (relative to base). Returns ({path: attribution}, the record for the
    listed paths, as workspace_changes.attribution)."""
    evidence, attempts, ambiguous, unnamed = collect(rel_paths, base, ev)
    classes = {p: classify(evidence.get(p, []), ev.complete) for p in rel_paths}
    files: dict[str, dict] = {}
    for p in listed:
        if p in evidence or p in attempts:
            entry: dict = {"attribution": classes[p], "evidence": evidence.get(p, [])}
            if p in attempts:
                entry["attempts"] = attempts[p]
            files[p] = entry
    agent = [p for p in listed if classes[p] == AGENT]
    possible = [p for p in listed if classes[p] == POSSIBLE]
    record = {
        "schema": SCHEMA,
        "method": METHOD,
        "transcript_checked": ev.complete,
        "evidence_source": {"complete": ev.complete, "gap": ev.gap, "actions": action_counts(ev.actions)},
        "agent_paths": agent,
        "possible_paths": possible,
        "other_paths": [p for p in listed if classes[p] in (UNATTRIBUTED, UNKNOWN_ORIGIN)],
        "other_paths_attribution": UNATTRIBUTED if ev.complete else UNKNOWN_ORIGIN,
        "path_basis": {p: basis(evidence[p]) for p in [*agent, *possible]},
        "files": files,
        "authorship": AUTHORSHIP_NOTE,
    }
    if ambiguous:
        record["ambiguous_report_entries"] = ambiguous
    if unnamed and record["other_paths"]:
        record["commands_naming_no_changed_file"] = {
            "count": len(unnamed), "samples": unnamed[:3],
            "note": "these commands of the agent ran but name no changed file; a script can still change "
                    "files it does not name, so some 'other_paths' may come from them"}
    return classes, record


# -- writes outside the folders the agent was given (R-GOV-01, UD-6; xagent 0.12.0, D172) --------------------

SCOPE_BASIS = (
    "the agent's own successful structured file modifications in its CLI's record (Codex: a completed "
    "file_change; agy: a file tool whose result step succeeded, of a copy only the destination), compared by "
    "where each path lies on disk "
    "(junctions, symbolic links and 8.3 short names resolved) with the agent's working folder, the additional "
    "directories and the system temporary folder. Never counted: commands (a shell write is not read from its "
    "text), failed, refused or merely proposed modifications, other tools, and actions the record does not hold "
    "(a subagent's, where its actions are not in it). It reports; it neither blocks nor undoes a write")


def _real_path(path: str) -> str:
    """Where a path is on disk: junctions, symbolic links and 8.3 short names in the part of it that exists are
    resolved (the file itself need not exist any more)."""
    try:
        return os.path.realpath(path)
    except (OSError, ValueError):
        return path


def real_key(path: str) -> str:
    return key(_real_path(path))


def _within(k: str, folder: str) -> bool:
    folder = folder.rstrip("\\/")
    return k == folder or k.startswith(folder + os.sep)


def scope_writes(actions: list[Action], roots: list[str], base: str, temp: str | None) -> dict:
    """Where the agent's own successful writes lie, inside or outside roots (its working folder and the additional
    directories): {"inside": [...], "outside": [...], "temporary": [...]}, each distinct path once, as it lies on
    disk (a path written through a junction or a short name is shown where it leads), in the order of the record.
    Writes inside the system temporary folder (temp) are informational, not outside; a path inside a root is
    ordinary even where the root lies in the temporary folder (what an ordinary write means depends on the access
    level: governance.recorded_changes). Relative paths are resolved against the folder they were written in (the
    action's cwd, else base)."""
    root_keys = {k for root in roots for k in (key(root), real_key(root))}
    temp_keys = {key(temp), real_key(temp)} if temp else set()
    inside: list[str] = []
    outside: list[str] = []
    temporary: list[str] = []
    unread: list[str] = []
    seen: set[str] = set()
    for action in actions:
        if action.kind != FILE_EDIT or action.outcome != SUCCEEDED:
            continue
        for named in action.paths:
            # A structured path is taken as recorded (never read as command text: "-x.txt" is a file name here).
            text = named.strip() if isinstance(named, str) else ""
            try:
                if not text or "\0" in text:
                    raise ValueError("no path")
                absolute = os.path.normpath(text if os.path.isabs(text) else os.path.join(action.cwd or base, text))
            except (TypeError, ValueError):
                unread.append(str(named)[:MAX_NAMED])     # reported as not interpreted, never dropped
                continue
            real = _real_path(absolute)
            k = key(real)
            if k in seen:
                continue
            seen.add(k)
            (inside if any(_within(k, r) for r in root_keys) else
             temporary if any(_within(k, t) for t in temp_keys) else outside).append(real)
    found = {"inside": inside, "outside": outside, "temporary": temporary}
    if unread:
        found["unread"] = unread
    return found


def scope_findings(found: dict) -> tuple[list[dict], list[str]]:
    """One out_of_scope_write limitation per outside path and one warning naming them; temporary-folder writes
    are left to the record (informational)."""
    paths = found["outside"]
    limitations = [{"kind": "out_of_scope_write", "basis": "agent_actions", "path": p,
                    "detail": "the agent's own record shows a successful write outside its working folder and the "
                              f"additional directories: {p}"} for p in paths]
    warnings = []
    if paths:
        shown = ", ".join(paths[:10]) + (f" (and {len(paths) - 10} more)" if len(paths) > 10 else "")
        warnings.append(f"the agent wrote {len(paths)} file(s) outside the workspace and the additional directories "
                        f"(its own record shows each write succeeded): {shown}. xagent neither blocks nor undoes "
                        "such a write: check whether it was intended (workspace_changes.outside_scope)")
    if found.get("unread"):
        warnings.append(f"{len(found['unread'])} path(s) of the agent's successful file modifications could not be "
                        "interpreted, so whether they lie outside the workspace is not known: "
                        + ", ".join(repr(p) for p in found["unread"][:5]))
    return limitations, warnings
