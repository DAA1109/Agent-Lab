"""Replay the cache diagnostics (xagent 0.11.0) on the recorded runs, and tabulate cache use against
what the records show beside each request. Read-only; no model call.

Usage:  py -3.13 -I tests/live/replay_cache.py [--home RECORDS] [--json OUT]

For every conversation named in xagent's run records (.runtime by default), the conversation's own
model requests are read again with the current readers: Neon from agy's transcript of the
conversation, Codex from the main thread's rollout (through state_5.sqlite, only within
CODEX_HOME/sessions). Only conversations that xagent's records name are opened, and only the fields
the readers document are read: usage counts, times, models, tool names, image counts, compaction and
task-start markers. Never messages, thinking, tool arguments or tool output. Nothing is written
except the optional JSON (figures only).

Each request is assigned to the run whose recorded time window contains it (from the run's start,
recorded in whole seconds, to its start plus its wall time and 5 s); the requests of a run are
compared with the run's token_accounting.run figures as recorded then.

The association tables count requests other than a conversation's first (which no cache can serve
from the conversation itself) by what the records show beside them: context size (the request's
whole input), the time since the previous request, images added since the previous request (Neon's
media items; Codex: a view_image call), the previous tool, the CLI version and model of the run, the
position in the run, a recorded compaction, and the length of runs of low-cache requests and
recovery after them. They are associations in this sample, not causes.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
REGISTRY = ROOT / "src" / "external-agents" / "config" / "agents.json"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

from xagent_lib import cache  # noqa: E402
from xagent_lib.drivers import DRIVERS  # noqa: E402
from xagent_lib.drivers.agy import AgyDriver  # noqa: E402
from xagent_lib.drivers.codex import codex_home  # noqa: E402
from xagent_lib.drivers.agy_transcript import read_requests  # noqa: E402
from xagent_lib.readers.codex_threads import read_thread_requests  # noqa: E402

WINDOW_MARGIN_S = 5
CONTEXT_BINS = [(0, 50_000, "<50k"), (50_000, 100_000, "50-100k"), (100_000, 200_000, "100-200k"),
                (200_000, 400_000, "200-400k"), (400_000, 10**12, ">=400k")]
GAP_BINS = [(0, 15, "<15 s"), (15, 60, "15-60 s"), (60, 300, "1-5 min"), (300, 900, "5-15 min"),
            (900, 10**9, ">=15 min")]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def when(text: str | None) -> _dt.datetime | None:
    return cache._time(text)


def bin_of(value: float | None, bins: list[tuple]) -> str:
    if value is None:
        return "unknown"
    return next((label for low, high, label in bins if low <= value < high), "unknown")


def runs_by_conversation(home: Path) -> dict[tuple[str, str], list[dict]]:
    out: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for result_file in sorted(home.glob("runs/*/*/result.json")):
        r = load(result_file)
        if r.get("conversation_id") and r.get("agent") in ("neon", "codex"):
            out[(r["agent"], r["conversation_id"])].append(r)
    for runs in out.values():
        runs.sort(key=lambda r: (r.get("timing") or {}).get("started") or "")
    return out


def read_conversation(agent: str, conversation_id: str, cfg: dict) -> dict:
    if agent == "neon":
        path = AgyDriver.transcript_path(cfg.get("driver_options") or {}, conversation_id)
        return read_requests(path, None)
    env = {k: os.path.expandvars(v) for k, v in (cfg.get("environment") or {}).items()}
    return read_thread_requests(codex_home(env), conversation_id)


def assign(rows: list[dict], runs: list[dict]) -> None:
    windows = []
    for r in runs:
        start = when((r.get("timing") or {}).get("started"))
        wall = (r.get("timing") or {}).get("wall_s")
        if start is None or not isinstance(wall, (int, float)):
            continue
        windows.append((start, start + _dt.timedelta(seconds=wall + WINDOW_MARGIN_S), r))
    for row in rows:
        at = when(row.get("at"))
        row["run_id"], row["cli"], row["model_cfg"] = None, None, None
        for start, end, r in windows:
            if at is not None and start <= at <= end:
                row["run_id"] = r["run_id"]
                row["cli"] = (r.get("versions") or {}).get("agent_cli")
                row["model_cfg"] = f"{r.get('model')}" + (f" {r['effort']}" if r.get("effort") else "")
                break


def run_checks(rows: list[dict], runs: list[dict]) -> list[dict]:
    out = []
    for r in runs:
        mine = [x for x in rows if x.get("run_id") == r["run_id"]]
        figures = (r.get("token_accounting") or {}).get("run")
        s = cache.summary(mine)
        check = cache.accounting_check(s, figures)
        explained = None
        if check["status"] == "mismatch":
            diff = check["differences"]
            extra_uncached = (diff.get("input_uncached") or {}).get("requests", 0) - \
                (diff.get("input_uncached") or {}).get("token_accounting", 0)
            extra_output = (diff.get("output") or {}).get("requests", 0) - (diff.get("output") or {}).get("token_accounting", 0)
            for i, x in enumerate(mine):
                if x["input_uncached"] == extra_uncached and x["output"] == extra_output:
                    following = mine[i + 1] if i + 1 < len(mine) else None
                    explained = {"seq": x["seq"], "input_total": x["input_total"], "output": x["output"],
                                 "next_after_compaction": bool(following and following.get("after_compaction"))}
                    break
        out.append({"run_id": r["run_id"], "agent": r["agent"], "started": (r.get("timing") or {}).get("started"),
                    "cli": (r.get("versions") or {}).get("agent_cli"), "exit_code": r.get("exit_code"),
                    "requests": s["requests"], "hit_rate": s["hit_rate"], "input_total": s["input_total"],
                    "input_uncached": s["input_uncached"], "output": s["output"],
                    "low_cache_requests": s["low_cache_requests"], "severe": s["severe_low_cache_requests"],
                    "low_cache_input_uncached": s["low_cache_input_uncached"],
                    "low_cache_share_of_uncached": s["low_cache_share_of_uncached"],
                    "longest_streak": s["longest_low_cache_streak"], "largest_input": s["largest_input"],
                    "check": check["status"], "differences": check.get("differences"), "explained_by": explained,
                    "run_basis": (r.get("token_accounting") or {}).get("run_basis")})
    return out


def table(rows: list[dict], key) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    out = []
    for label, items in sorted(groups.items(), key=lambda kv: str(kv[0])):
        low = [r for r in items if r["low_cache"]]
        severe = [r for r in items if r["severe"]]
        cached = sum(r["input_cached"] for r in items)
        total = sum(r["input_total"] for r in items)
        out.append({"group": label, "requests": len(items), "low": len(low), "low_pct": round(100 * len(low) / len(items), 1),
                    "severe": len(severe), "severe_pct": round(100 * len(severe) / len(items), 1),
                    "hit_rate": cache.share(cached, total),
                    "low_uncached": sum(r["input_uncached"] for r in low)})
    return out


def show(title: str, rows: list[dict]) -> None:
    print(f"\n{title}")
    print(f"  {'group':<28} {'n':>5} {'low':>5} {'low%':>6} {'sev':>5} {'sev%':>6} {'hit':>7} {'low uncached':>13}")
    for t in rows:
        hit = f"{t['hit_rate']:.1%}" if t["hit_rate"] is not None else "-"
        print(f"  {str(t['group']):<28} {t['requests']:>5} {t['low']:>5} {t['low_pct']:>6} {t['severe']:>5} "
              f"{t['severe_pct']:>6} {hit:>7} {t['low_uncached']:>13,}")


def images_before(row: dict) -> str:
    if row["agent"] == "neon":
        return "yes" if row.get("preceding_images") else "no"
    return "yes (view_image)" if "view_image" in (row.get("preceding_tools") or []) else "no view_image"


def previous_tool(row: dict) -> str:
    tools = row.get("preceding_tools")
    if tools is None:
        return "(none recorded)"
    if not tools:
        return "(no tool)"
    return tools[-1] if len(set(tools)) == 1 else f"{tools[-1]} (+{len(tools) - 1})"


def position(row: dict) -> str:
    if row["first_in_conversation"]:
        return "first in conversation"
    if row.get("first_of_run"):
        return "first of a later run"
    return "within a run"


def main(argv: list[str]) -> int:
    home, out = ROOT / ".runtime", None
    if "--home" in argv:
        home = Path(argv[argv.index("--home") + 1])
    if "--json" in argv:
        out = Path(argv[argv.index("--json") + 1])
    registry = load(REGISTRY)["agents"]
    conversations = runs_by_conversation(home)
    all_rows: list[dict] = []
    checks: list[dict] = []
    readings = []
    for (agent, cid), runs in sorted(conversations.items()):
        cfg = registry[agent]
        reading = read_conversation(agent, cid, cfg)
        readings.append({"agent": agent, "conversation": cid[:8], "reader": reading.get("reader"),
                         "status": reading.get("status"), "requests": len(reading.get("requests") or []),
                         "runs": len(runs), "notes": reading.get("notes")})
        if not reading.get("requests"):
            continue
        sem = DRIVERS[cfg["driver"]].usage_semantics
        rows = cache.annotate(reading["requests"], sem)
        assign(rows, runs)
        seen_runs = set()
        for row in rows:
            row["agent"], row["conversation"] = agent, cid[:8]
            row["first_of_run"] = row["run_id"] is not None and row["run_id"] not in seen_runs
            seen_runs.add(row["run_id"])
        checks += run_checks(rows, runs)
        all_rows += [r for r in rows if r["input_total"] is not None]

    print("Conversations read")
    for r in readings:
        print(f"  {r['agent']:<6} {r['conversation']}  {r['reader']}  {r['status']:<9} requests {r['requests']:>4}  "
              f"runs {r['runs']}" + (f"  notes: {'; '.join(r['notes'])}" if r["notes"] else ""))
    unassigned = [r for r in all_rows if r["run_id"] is None]
    print(f"\nRequests: {len(all_rows)} (Neon {sum(r['agent'] == 'neon' for r in all_rows)}, Codex "
          f"{sum(r['agent'] == 'codex' for r in all_rows)}); outside every recorded run window: {len(unassigned)}")

    print("\nRuns: the run's requests against token_accounting.run as recorded")
    for c in checks:
        if not c["requests"] and c["check"] == "not_checked":
            continue
        hit = f"{c['hit_rate']:.1%}" if c["hit_rate"] is not None else "-"
        print(f"  {c['agent']:<6} {c['run_id']}  cli {c['cli']}  exit {c['exit_code']}  req {c['requests']:>3}  "
              f"hit {hit:>6}  low {c['low_cache_requests']:>2} (severe {c['severe']})  low uncached "
              f"{c['low_cache_input_uncached']:>9,} of {c['input_uncached'] or 0:>9,}  largest {c['largest_input'] or 0:>7,}  "
              f"check {c['check']}" + (f" {c['differences']}" if c["differences"] else "")
              + (f"\n      = exactly request {c['explained_by']['seq']} (input {c['explained_by']['input_total']:,}, output "
                 f"{c['explained_by']['output']:,}); the next request follows a recorded compaction: "
                 f"{c['explained_by']['next_after_compaction']}" if c.get("explained_by") else ""))
    status = defaultdict(int)
    for c in checks:
        status[(c["agent"], c["check"])] += 1
    print("  accounting checks:", dict(status))

    later = [r for r in all_rows if not r["first_in_conversation"]]
    for agent in ("neon", "codex"):
        rows = [r for r in later if r["agent"] == agent]
        if not rows:
            continue
        name = "Neon (agy)" if agent == "neon" else "Codex"
        print(f"\n=== {name}: {len(rows)} requests after each conversation's first ===")
        show("Context size (the request's whole input)", table(rows, lambda r: bin_of(r["input_total"], CONTEXT_BINS)))
        show("Time since the previous request", table(rows, lambda r: bin_of(r["seconds_since_previous"], GAP_BINS)))
        show("Images added since the previous request", table(rows, images_before))
        show("Context >= 200k x images before", table(rows, lambda r: (
            ("long" if (r["input_total"] or 0) >= 200_000 else "short") + " / " + images_before(r))))
        show("Previous tool (most frequent shown individually)", table(rows, previous_tool))
        show("CLI version and model of the run", table(rows, lambda r: f"{r['cli']} {r['model_cfg']}"))
        show("Position", table([r for r in all_rows if r["agent"] == agent], position))
        within = [r for r in rows if position(r) == "within a run"]
        show(f"Within a run only ({len(within)}): context size", table(within, lambda r: bin_of(r["input_total"], CONTEXT_BINS)))
        show("Within a run only: time since the previous request",
             table(within, lambda r: bin_of(r["seconds_since_previous"], GAP_BINS)))
        show("Within a run only: context >= 200k x images before", table(within, lambda r: (
            ("long" if (r["input_total"] or 0) >= 200_000 else "short") + " / " + images_before(r))))
        starts = [r for r in rows if position(r) == "first of a later run"]
        show(f"First request of a later run ({len(starts)}): time since the previous request",
             table(starts, lambda r: bin_of(r["seconds_since_previous"], GAP_BINS)))
        print("\n  Low-cache requests within a run (figures only):")
        for r in [r for r in within if r["low_cache"]]:
            print(f"    {r['run_id']} {r['ref']:<12} input {r['input_total']:>8,} cached {r['cached_share']:.1%}  "
                  f"gap {r['seconds_since_previous']} s  images {r.get('preceding_images')}  prev "
                  f"{previous_tool(r)}  compaction {r.get('after_compaction')}  next {r.get('next_cached_share')}  "
                  f"cli {r['cli']}")
        if agent == "codex":
            show("After a recorded compaction", table(rows, lambda r: "after compaction" if r.get("after_compaction")
                                                      else "no compaction"))
        low = [r for r in rows if r["low_cache"]]
        streaks = defaultdict(int)
        for r in rows:
            if r["low_cache"] and not (r.get("next_cached_share") is not None and r["next_cached_share"] < 0.5):
                streaks[r["low_cache_streak"]] += 1     # the length of each completed run of low-cache requests
        recovered = sum(1 for r in low if (r.get("next_cached_share") or 0) >= 0.5)
        last = sum(1 for r in low if r.get("next_cached_share") is None)
        print(f"\n  Runs of consecutive low-cache requests (length: count): {dict(sorted(streaks.items()))}")
        print(f"  Low-cache requests followed by a request at least half cached: {recovered} of {len(low)}"
              f" ({last} were the conversation's last request)")
    if out:
        out.write_text(json.dumps({"readings": readings, "runs": checks, "tables": {
            agent: {
                "context": table([r for r in later if r["agent"] == agent],
                                 lambda r: bin_of(r["input_total"], CONTEXT_BINS)),
                "gap": table([r for r in later if r["agent"] == agent],
                             lambda r: bin_of(r["seconds_since_previous"], GAP_BINS)),
                "images": table([r for r in later if r["agent"] == agent], images_before),
                "position": table([r for r in all_rows if r["agent"] == agent], position),
            } for agent in ("neon", "codex")}}, indent=1), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
