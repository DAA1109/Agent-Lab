"""Replay change attribution on recorded runs with the current rules (H5, xagent 0.8.0). Read-only.

Usage:  py -3.13 -I tests/live/replay_attribution.py RUN_FOLDER... [--json OUT] [--paths]

For each run folder, the agent's evidence is read again from the run's own records through the
current driver: Codex from its recorded event stream (stdout.raw, with stdout.times.jsonl); Neon
from agy's transcript of the conversation, from the line at which the run began. That line is not
recorded by xagent 0.7.0, so it is reconstructed from the step counts recorded by the earlier runs
of the same conversation, and checked (the run's first step must be the user's input). The changed
paths recorded at the time are then attributed with the current rules (attribution 2) and compared
with the attribution recorded then (bare-name matching, the defect H5).

Finally, the runs whose time windows overlapped are combined per file, as `xagent changes` does.

Nothing is written to the run folders or the transcripts. Only paths, evidence kinds, match kinds
and outcomes are printed or saved, never file contents, commands or transcript text. --json OUT
saves the comparison (machine-readable); --paths prints every changed path, not only differences.
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
REGISTRY = ROOT / "src" / "external-agents" / "config" / "agents.json"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

from xagent_lib import concurrency  # noqa: E402
from xagent_lib.attribution import RunEvidence, attribute  # noqa: E402
from xagent_lib.diagnostics import split_sections  # noqa: E402
from xagent_lib.drivers import DRIVERS  # noqa: E402
from xagent_lib.drivers.base import ReadContext  # noqa: E402


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def conversation_offsets(home: Path) -> dict[str, int]:
    """{run_id: transcript line at which the run began}, for agy runs, from all recorded runs."""
    by_conversation: dict[str, list[tuple[str, str, int]]] = {}
    for result_file in sorted(home.glob("runs/*/*/result.json")):
        r = load(result_file)
        steps = (r.get("transcript") or {}).get("steps")
        if r.get("conversation_id") and isinstance(steps, int) and r.get("agent") == "neon":
            by_conversation.setdefault(r["conversation_id"], []).append(
                ((r.get("timing") or {}).get("started") or "", r["run_id"], steps))
    offsets = {}
    for runs in by_conversation.values():
        position = 0
        for _, run_id, steps in sorted(runs):
            offsets[run_id] = position
            position += steps
    return offsets


def first_step_type(path: Path | None, offset: int) -> str | None:
    if path is None or not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh):
            if i == offset:
                try:
                    return str(json.loads(line).get("type"))
                except ValueError:
                    return "unreadable"
    return "past the end"


def line_times(run_dir: Path) -> list[str]:
    path = run_dir / "stdout.times.jsonl"
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line)["at"])
        except (ValueError, KeyError):
            pass
    return out


def replay(run_dir: Path, registry: dict, offsets: dict[str, int]) -> dict:
    result = load(run_dir / "result.json")
    agent = result["agent"]
    cfg = registry["agents"][agent]
    driver = DRIVERS[cfg["driver"]]
    options = cfg.get("driver_options") or {}
    before: dict = {}
    check = None
    if cfg["driver"] == "agy":
        offset = offsets.get(result["run_id"], 0)
        before = {"transcript_offset": offset}
        kind = first_step_type(driver.transcript_path(options, result.get("conversation_id")), offset)
        check = {"transcript_offset": offset, "first_step_type": kind, "ok": kind == "USER_INPUT"}
    stdout_text = (run_dir / "stdout.raw").read_text(encoding="utf-8", errors="replace")
    ctx = ReadContext(options=options, requested_model=result.get("model"), requested_effort=result.get("effort"),
                      conversation_id=result.get("conversation_id") if result.get("parent_run_id") else None,
                      before=before, run_dir=run_dir, returncode=0, timed_out=False, line_times=line_times(run_dir))
    report = driver.read_output(stdout_text, ctx)
    response_file = run_dir / "response.md"
    sections = split_sections(response_file.read_text(encoding="utf-8"))[0] if response_file.is_file() else {}
    workspace = result["workspace"]
    ev = RunEvidence(actions=list(report.actions), complete=report.evidence_checked, workspace=workspace,
                     roots=[workspace, *(result.get("add_dirs") or [])],
                     report_files=sections.get("Files changed") or "", report_commands=sections.get("Commands run") or "",
                     gap=None if report.evidence_checked else report.evidence_gap)
    counts: dict[str, int] = {}
    for a in report.actions:
        counts[f"{a.kind}:{a.outcome}"] = counts.get(f"{a.kind}:{a.outcome}", 0) + 1
    replayed = copy.deepcopy(result)
    sets = []
    wc = replayed.get("workspace_changes") or {}
    for label, changes in [("workspace", wc), *((d.get("directory"), d) for d in wc.get("additional_dirs") or [])]:
        if not changes.get("tracked"):
            continue
        base = changes.get("base") or changes.get("repository")
        old = changes.get("attribution") or {}
        old_basis = old.get("path_basis") or {}
        listed = list(changes.get("changed_paths") or [])
        classes, record = attribute(listed, listed, base, ev)
        changes["attribution"] = record
        rows = []
        for rel in listed:
            evidence = (record["files"].get(rel) or {}).get("evidence") or []
            attempts = (record["files"].get(rel) or {}).get("attempts") or []
            rows.append({"path": rel, "old": f"credited ({old_basis[rel]})" if rel in old_basis else "not credited",
                         "new": classes[rel],
                         "evidence": sorted({f"{e['kind']}/{e.get('match', 'exact')}" for e in evidence}),
                         "attempts": sorted({f"{a['kind']}:{a['outcome']}" for a in attempts})})
        sets.append({"set": label, "base": base, "changed": len(listed), "rows": rows,
                     "commands_naming_no_changed_file": (record.get("commands_naming_no_changed_file") or {}).get("count", 0),
                     "ambiguous_report_entries": len(record.get("ambiguous_report_entries") or [])})
    return {"run_id": result["run_id"], "agent": agent, "purpose": result.get("purpose"),
            "access": result.get("access"), "started": (result.get("timing") or {}).get("started"),
            "wall_s": (result.get("timing") or {}).get("wall_s"), "evidence_complete": report.evidence_checked,
            "evidence_gap": None if report.evidence_checked else report.evidence_gap,
            "actions": counts, "transcript_check": check, "sets": sets, "replayed_result": replayed}


def windows(runs: list[dict]) -> list[list[dict]]:
    """Groups of runs whose time windows overlap (chains of overlaps)."""
    spans = []
    for r in runs:
        start = concurrency.parse_time(r["started"])
        if start is not None:
            spans.append((start, concurrency.end_time(start, r["wall_s"]), r))
    spans.sort(key=lambda s: s[0])
    groups: list[list[dict]] = []
    end = None
    for start, stop, r in spans:
        if groups and end is not None and start <= end:
            groups[-1].append(r)
            end = max(end, stop)
        else:
            groups.append([r])
            end = stop
    return groups


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = sys.argv[1:]
    json_out = None
    if "--json" in args:
        i = args.index("--json")
        json_out = Path(args[i + 1])
        del args[i:i + 2]
    show_all = "--paths" in args
    folders = [Path(a) for a in args if a != "--paths"]
    if not folders:
        print(__doc__)
        return 2
    registry = load(REGISTRY)
    offsets = conversation_offsets(folders[0].resolve().parents[2])
    runs = [replay(f, registry, offsets) for f in folders]
    totals = {"old_credited": 0, "new_agent": 0, "new_possible": 0, "new_unknown": 0, "new_unattributed": 0,
              "credited_then_now_unattributed": 0, "credited_then_now_possible": 0,
              "not_credited_then_now_agent_or_possible": 0}
    for run in runs:
        print("=" * 100)
        print(f"{run['run_id']}  {run['agent']}  {run['purpose']}  access={run['access']}  "
              f"evidence_complete={run['evidence_complete']}  actions={run['actions']}")
        if run["transcript_check"]:
            print(f"  transcript check: {run['transcript_check']}")
        if run["evidence_gap"]:
            print(f"  evidence gap: {run['evidence_gap'][:200]}")
        for s in run["sets"]:
            print(f"  [{s['set']}] {s['changed']} changed path(s); commands naming no changed file: "
                  f"{s['commands_naming_no_changed_file']}; ambiguous report entries: {s['ambiguous_report_entries']}")
            for row in s["rows"]:
                credited = row["old"].startswith("credited")
                totals["old_credited"] += credited
                totals[f"new_{row['new']}"] += 1
                if credited and row["new"] == "unattributed":
                    totals["credited_then_now_unattributed"] += 1
                if credited and row["new"] == "possible":
                    totals["credited_then_now_possible"] += 1
                if not credited and row["new"] in ("agent", "possible"):
                    totals["not_credited_then_now_agent_or_possible"] += 1
                differs = credited != (row["new"] in ("agent", "possible")) or row["new"] == "possible"
                if show_all or differs:
                    mark = "*" if differs else " "
                    print(f"   {mark} {row['path']}: {row['old']} -> {row['new']}"
                          f"{'  evidence ' + ', '.join(row['evidence']) if row['evidence'] else ''}"
                          f"{'  attempts ' + ', '.join(row['attempts']) if row['attempts'] else ''}")
    print("=" * 100)
    print("totals:", json.dumps(totals))
    combined = []
    for group in windows(runs):
        if len(group) < 2:
            continue
        view = concurrency.combine([r["replayed_result"] for r in group], [], {r["run_id"] for r in group})
        combined.append({"runs": [r["run_id"] for r in group], "summary": view["summary"],
                         "files": [{k: f[k] for k in ("path", "status", "claims")} for f in view["files"]]})
        print(f"overlapping runs {', '.join(r['run_id'] for r in group)}: {view['summary']}")
        for f in view["files"]:
            if f["status"] in ("shared", "agent", "possible") or show_all:
                agents = ", ".join(f"{c['agent']}:{c['attribution']}" for c in f["claims"])
                print(f"    {f['status']:<12} {f['path']}  {agents}")
    if json_out:
        for run in runs:
            run.pop("replayed_result")
        json_out.write_text(json.dumps({"runs": runs, "totals": totals, "overlapping": combined},
                                       ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
