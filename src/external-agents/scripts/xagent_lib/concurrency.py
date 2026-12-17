"""Concurrent runs: the xagent runs that overlapped a run, and files that more than one claims.

Agents may work in the same workspace at the same time. Each run's record attributes changes
from that agent's own evidence only (attribution module); this module relates the records.

- At the end of a run (annotate): the runs that overlapped it are found in the records folder.
  Finished ones come from runs.jsonl, with their records; runs without a result yet are listed
  as such (still running, or stopped without writing one). A file that this run and a finished
  concurrent run both claim is "shared" when both records hold a successful structured
  modification of it ("agent"), and "ambiguous" when either holds only weaker evidence
  ("possible"); a file this run has no evidence for but a finished concurrent run claims names
  that run. A run that finishes first cannot see what a later one will claim: its record lists
  that run as having no result yet.
- Afterwards (combine, `xagent changes`): any set of finished records, plus the finished runs
  that overlapped them, combined per file.

Run windows come from the records' start times and durations (a margin of a few seconds); they
decide only which records are compared, never who changed a file. Only runs whose tracked folders
overlap (one holds the other) are related: the records folder may serve several projects. Records
written before attribution 2 (H5: bare file names were matched) are listed, but their claims are
not used.
"""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from .attribution import AGENT, POSSIBLE, SCHEMA, UNATTRIBUTED, UNKNOWN_ORIGIN
from .pathmatch import key
from .storage import RUN_ID_RE

MARGIN_S = 2
MAX_LISTED = 50
SHARED, AMBIGUOUS = "shared", "ambiguous"
LEGACY_NOTE = ("recorded before attribution 2 (xagent 0.8.0): its attribution matched bare file names "
               "(defect H5), so its claims are not used")


def parse_time(text: object) -> dt.datetime | None:
    if not isinstance(text, str) or not text:
        return None
    try:
        value = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.tzinfo else value.astimezone()


def end_time(start: dt.datetime, wall_s: object) -> dt.datetime:
    return start + dt.timedelta(seconds=float(wall_s)) if isinstance(wall_s, (int, float)) else start


def _sets(result: dict) -> list[dict]:
    """The workspace's and the additional directories' change records of a result."""
    wc = result.get("workspace_changes") or {}
    return [c for c in [wc, *(wc.get("additional_dirs") or [])] if isinstance(c, dict) and c.get("tracked")]


def _base(changes: dict) -> str | None:
    return changes.get("base") or changes.get("repository")


def folders(result: dict) -> list[str]:
    """Keys of the folders a result's changes were tracked in (its repository, additional
    directories and workspace)."""
    out = [key(b) for b in (_base(c) for c in _sets(result)) if b]
    if result.get("workspace"):
        out.append(key(str(result["workspace"])))
    return list(dict.fromkeys(out))


def related(a: list[str], b: list[str]) -> bool:
    """Whether two runs' tracked folders overlap (one folder holds the other)."""
    def holds(outer: str, inner: str) -> bool:
        return inner == outer or inner.startswith(outer.rstrip(os.sep) + os.sep)
    return any(holds(x, y) or holds(y, x) for x in a for y in b)


def uses_attribution_2(result: dict) -> bool:
    return any((c.get("attribution") or {}).get("schema") == SCHEMA for c in _sets(result))


def classes(changes: dict) -> dict[str, str]:
    """{relative path: attribution} for the listed paths of a change record (attribution 2)."""
    att = changes.get("attribution") or {}
    if att.get("schema") != SCHEMA:
        return {}
    out = {p: att.get("other_paths_attribution") or UNATTRIBUTED for p in att.get("other_paths") or []}
    out.update({p: POSSIBLE for p in att.get("possible_paths") or []})
    out.update({p: AGENT for p in att.get("agent_paths") or []})
    return out


def claims(result: dict) -> dict[str, str]:
    """{path key: "agent" or "possible"}: the files a finished run's record claims for its agent."""
    out: dict[str, str] = {}
    for changes in _sets(result):
        base = _base(changes)
        for rel, cls in classes(changes).items():
            if base and cls in (AGENT, POSSIBLE):
                out[key(os.path.join(base, rel))] = cls
    return out


def _index(home: Path) -> list[dict]:
    path = home / "runs.jsonl"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("run_id"), str):
            out.append(entry)
    return out


def overlapping(home: Path, start: dt.datetime, end: dt.datetime, exclude: set[str]) -> tuple[list[dict], list[dict]]:
    """(finished index entries, runs without a result) whose time overlapped [start, end]."""
    margin = dt.timedelta(seconds=MARGIN_S)
    finished = []
    for entry in _index(home):
        s = parse_time(entry.get("started"))
        if entry["run_id"] in exclude or s is None:
            continue
        if s <= end + margin and end_time(s, entry.get("wall_s")) >= start - margin:
            finished.append(entry)
    pending = []
    day = (start - dt.timedelta(days=1)).date()
    while day <= end.date():
        folder = home / "runs" / day.isoformat()
        for run in sorted(folder.iterdir()) if folder.is_dir() else []:
            m = RUN_ID_RE.match(run.name)
            if not m or run.name in exclude or (run / "result.json").exists():
                continue
            try:
                invocation = json.loads((run / "invocation.json").read_text(encoding="utf-8"))
                started, cwd = invocation.get("started"), invocation.get("cwd")
            except (OSError, ValueError, AttributeError):
                continue
            s = parse_time(started)
            if s is not None and s <= end + margin:
                pending.append({"run_id": run.name, "agent": m.group(3), "started": started,
                                "workspace": cwd if isinstance(cwd, str) else None})
        day += dt.timedelta(days=1)
    return finished, pending


def annotate(home: Path, run_id: str, started: str, changes: dict) -> list[str]:
    """Add concurrent_runs to changes["attribution"], and concurrent_claims to its files (and to
    those of the additional directories). Returns warnings."""
    att = changes.get("attribution")
    start = parse_time(started)
    if not isinstance(att, dict) or start is None:
        return []
    warnings: list[str] = []
    finished, pending = overlapping(home, start, dt.datetime.now().astimezone(), {run_id})
    own_sets = [c for c in [changes, *(changes.get("additional_dirs") or [])]
                if isinstance(c, dict) and isinstance(c.get("attribution"), dict) and _base(c)]
    own_folders = [key(_base(c)) for c in own_sets]
    out: list[dict] = []
    for entry in finished:
        item = {"run_id": entry["run_id"], "agent": entry.get("agent"), "state": "finished",
                "started": entry.get("started")}
        workspace = entry.get("workspace")
        try:
            other = json.loads((Path(str(entry.get("run_dir"))) / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            if isinstance(workspace, str) and not related(own_folders, [key(workspace)]):
                continue                    # another project's run
            warnings.append(f"the record of concurrent run {entry['run_id']} could not be read: {exc}")
            out.append({**item, "record": "unreadable"})
            continue
        if not related(own_folders, folders(other)):
            continue                        # another project's run
        if not uses_attribution_2(other):
            out.append({**item, "attribution_used": False, "note": LEGACY_NOTE})
            continue
        theirs = claims(other)
        shared, ambiguous, theirs_here = [], [], []
        for own in own_sets:
            base, mine = _base(own), classes(own)
            for rel, cls in mine.items():
                claim = theirs.get(key(os.path.join(base, rel)))
                if claim is None:
                    continue
                f = own["attribution"]["files"].setdefault(rel, {"attribution": cls, "evidence": []})
                f.setdefault("concurrent_claims", []).append(
                    {"run_id": entry["run_id"], "agent": entry.get("agent"), "attribution": claim})
                if cls == AGENT and claim == AGENT:
                    f["overlap"] = SHARED
                    shared.append(rel)
                elif cls in (AGENT, POSSIBLE):
                    f.setdefault("overlap", AMBIGUOUS)
                    ambiguous.append(rel)
                else:
                    theirs_here.append(rel)
        out.append({**item, "attribution_used": True, "shared_paths": shared[:MAX_LISTED],
                    "ambiguous_paths": ambiguous[:MAX_LISTED],
                    "their_paths_among_these_changes": theirs_here[:MAX_LISTED]})
    for p in pending:
        if p.get("workspace") and not related(own_folders, [key(p["workspace"])]):
            continue
        out.append({**p, "state": "no_result_yet",
                    "note": "still running, or stopped without a record; once it has finished, "
                            f"xagent changes {run_id} {p['run_id']} combines the two records"})
    att["concurrent_runs"] = out
    return warnings


def _display(path: str, top: str | None) -> str:
    if top:
        try:
            rel = os.path.relpath(path, top)
            if not rel.startswith(".."):
                return rel.replace("\\", "/")
        except ValueError:      # another drive
            pass
    return os.path.normpath(path)


def combine(results: list[dict], pending: list[dict] | None = None, requested: set[str] | None = None) -> dict:
    """One view of several finished records: per changed file, which runs observed it and which
    agents' records claim it (agent or possible)."""
    requested = requested or set()
    files: dict[str, dict] = {}
    runs = []
    top = next((r.get("workspace_changes", {}).get("repository") for r in results
                if (r.get("workspace_changes") or {}).get("repository")), None)
    for r in results:
        used = uses_attribution_2(r)
        run_id = r.get("run_id")
        start = parse_time((r.get("timing") or {}).get("started"))
        runs.append({"run_id": run_id, "agent": r.get("agent"), "access": r.get("access"),
                     "started": (r.get("timing") or {}).get("started"),
                     "ended": end_time(start, (r.get("timing") or {}).get("wall_s")).isoformat(timespec="seconds")
                     if start else None,
                     "included": "requested" if run_id in requested else "overlapping",
                     "attribution_used": used, **({} if used else {"note": LEGACY_NOTE})})
        for changes in _sets(r):
            base = _base(changes)
            if not base:
                continue
            mine = classes(changes) if used else {}
            files_att = (changes.get("attribution") or {}).get("files") or {}
            for rel in changes.get("changed_paths") or []:
                path = os.path.join(base, rel)
                f = files.setdefault(key(path), {"path": _display(path, top), "observed_by": [], "claims": [],
                                                 "unknown_in": []})
                f["observed_by"].append(run_id)
                cls = mine.get(rel)
                if cls in (AGENT, POSSIBLE):
                    kinds = sorted({e.get("kind") for e in (files_att.get(rel) or {}).get("evidence") or []})
                    f["claims"].append({"run_id": run_id, "agent": r.get("agent"), "attribution": cls,
                                        "evidence": kinds})
                elif cls == UNKNOWN_ORIGIN or not used:
                    f["unknown_in"].append(run_id)
    summary: dict[str, int] = {}
    listed = []
    for f in files.values():
        agents = {c["agent"] for c in f["claims"]}
        editors = {c["agent"] for c in f["claims"] if c["attribution"] == AGENT}
        if len(editors) >= 2:
            status = SHARED
        elif len(agents) >= 2:
            status = AMBIGUOUS
        elif editors:
            status = "agent"
        elif f["claims"]:
            status = "possible"
        elif f["unknown_in"]:
            status = "unknown"
        else:
            status = "unattributed"
        f["status"] = status
        if not f["unknown_in"]:
            del f["unknown_in"]
        summary[status] = summary.get(status, 0) + 1
        listed.append(f)
    order = {SHARED: 0, AMBIGUOUS: 1, "agent": 2, "possible": 3, "unknown": 4, "unattributed": 5}
    listed.sort(key=lambda f: (order[f["status"]], f["path"]))
    return {
        "schema": "xagent.changes/1",
        "runs": runs,
        "runs_without_result": pending or [],
        "summary": summary,
        "files": listed,
        "statuses": {
            "agent": "one agent's records claim the file, with a successful structured modification in at least one",
            "shared": "the records of two or more agents each hold a successful structured modification of the file: "
                      "each contributed, none is shown to be the sole author of its final contents",
            "ambiguous": "the records of two or more agents claim the file, but for at least one of them only weaker "
                         "evidence (a command or a report naming the file or its folder): who changed it is open",
            "possible": "only weaker evidence (a command or an agent's report naming the file) links it to an agent",
            "unknown": "no record claims it, and a record that observed it is incomplete or predates attribution 2",
            "unattributed": "no xagent record claims it: probably Claude, the user or a process outside xagent, "
                            "or an agent's command that does not name the file",
        },
        "note": "Files are combined by canonical absolute path. Only changes the records list are included "
                "(each lists at most 200 changed paths); changes made outside the runs' time windows are not "
                "covered.",
    }
