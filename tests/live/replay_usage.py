"""Recalculate recorded token usage with provider-neutral accounting (H3, xagent 0.9.0). Read-only.

Usage:  py -3.13 -I tests/live/replay_usage.py [--home DIR] [--json OUT]

For every run under the records folder (.runtime), the usage the agent CLI reported is read again
with its driver's usage semantics (xagent_lib.tokens): threshold tokens = uncached input + output,
cached input excluded, reasoning counted once. Runs are grouped by conversation. Both agent CLIs
report cumulative totals per conversation, so a conversation's figure is its latest cumulative
report, and a run's own figure is the difference to the previous report in the same conversation.

Older records hold usage in older forms, and each is read for what it is:
  - conversation_usage (agy since xagent 0.3.0, Codex since D84 in Stage 3): the CLI's cumulative totals;
  - usage in records without conversation_usage: what the CLI reported, also cumulative (for a
    continuation, the conversation's totals, not the turn's own);
  - runs without usage (a timeout, a failure before the turn): their tokens are in the next report of
    the same conversation, if there is one; otherwise unknown.

The old figure, total_tokens (input + output, with cached input inside Codex's input but outside
agy's), and the chain totals and high_usage alerts of the time are shown next to the new figures.
Nothing is written to the run records. Only run ids and counts are printed or saved.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
REGISTRY = ROOT / "src" / "external-agents" / "config" / "agents.json"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

from xagent_lib.drivers import DRIVERS  # noqa: E402
from xagent_lib.tokens import normalise  # noqa: E402

CANDIDATES = (500_000, 750_000, 1_000_000, 1_500_000, 2_000_000, 3_000_000)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def cumulative_usage(r: dict) -> tuple[dict | None, str]:
    """The conversation's cumulative usage after this run, and what it was read from."""
    if isinstance(r.get("conversation_usage"), dict):
        return r["conversation_usage"], "conversation_usage"
    usage = r.get("usage")
    if not isinstance(usage, dict) or not usage.get("total_tokens"):
        return None, "no usage recorded"
    # Before xagent recorded conversation_usage (agy before 0.3.0, Codex before D84), usage held
    # what the CLI reported: the conversation's cumulative totals, for continuations too.
    return usage, "usage as the CLI reported it (cumulative; before conversation_usage was recorded)"


def main(argv: list[str]) -> int:
    home, out = ROOT / ".runtime", None
    it = iter(argv)
    for a in it:
        if a == "--home":
            home = Path(next(it))
        elif a == "--json":
            out = Path(next(it))
    agents = load(REGISTRY)["agents"]
    records = [load(p) for p in home.glob("runs/*/*/result.json")]
    records.sort(key=lambda r: ((r.get("timing") or {}).get("started") or "", r["run_id"]))

    conversations: dict[str, dict] = {}
    runs = []
    for r in records:
        sem = DRIVERS[agents[r["agent"]]["driver"]].usage_semantics
        cum_raw, source = cumulative_usage(r)
        cum = normalise(cum_raw, sem)
        key = r.get("conversation_id") or f"(none: {r['run_id']})"
        conv = conversations.setdefault(key, {"conversation_id": r.get("conversation_id"), "agent": r["agent"],
                                              "runs": [], "last": None, "old_total": None, "unknown_runs": [],
                                              "chain_alerts": 0})
        row = {"run_id": r["run_id"], "agent": r["agent"], "purpose": r.get("purpose"), "schema": r.get("schema"),
               "outcome": r.get("outcome"), "exit_code": r.get("exit_code"), "source": source,
               "old_run_total": (r.get("usage") or {}).get("total_tokens"),
               "old_chain_total": (r.get("chain") or {}).get("total_tokens"),
               "old_alert": any(a.get("kind") == "high_usage" for a in r.get("coordination_alerts") or [])}
        if cum and cum["available"] and cum["threshold_tokens"]:
            before = conv["last"]["threshold_tokens"] if conv["last"] else 0
            row["run_threshold"] = cum["threshold_tokens"] - before
            row["conversation_threshold"] = cum["threshold_tokens"]
            row["conversation_processed"] = cum["processed_total"]
            row["cached_share"] = round(cum["input_cached"] / cum["input_total"], 3) if cum["input_total"] else None
            row["notes"] = cum["notes"]
            if row["run_threshold"] < 0:
                row["notes"] = row["notes"] + ["the CLI's totals went down: taken to restart from zero"]
                row["run_threshold"] = cum["threshold_tokens"]
                row["conversation_threshold"] = before + cum["threshold_tokens"]
            conv["last"] = {"threshold_tokens": row["conversation_threshold"], "run_id": r["run_id"],
                            "processed_total": cum["processed_total"]}
            conv["old_total"] = (cum_raw or {}).get("total_tokens")
            if conv["unknown_runs"]:
                row["includes_unreported_runs"] = list(conv["unknown_runs"])
                conv["unknown_runs"] = []
        else:
            row["run_threshold"] = None
            row["conversation_threshold"] = conv["last"]["threshold_tokens"] if conv["last"] else None
            conv["unknown_runs"].append(r["run_id"])
        conv["chain_alerts"] += row["old_alert"]
        conv["runs"].append(r["run_id"])
        runs.append(row)

    print(f"{'run':28} {'agent':5} {'purpose':20} {'old run total':>13} {'run thr':>9} {'conv thr':>9}  source")
    for row in runs:
        print(f"{row['run_id']:28} {row['agent']:5} {str(row['purpose']):20} {str(row['old_run_total']):>13} "
              f"{str(row['run_threshold']):>9} {str(row['conversation_threshold']):>9}  {row['source']}"
              + (f"  [includes {', '.join(row['includes_unreported_runs'])}]" if row.get("includes_unreported_runs") else "")
              + ("  OLD high_usage ALERT" if row["old_alert"] else ""))

    convs = sorted(conversations.values(), key=lambda c: -((c["last"] or {}).get("threshold_tokens") or 0))
    print(f"\n{'conversation (last run)':28} {'agent':5} {'runs':>4} {'old total':>10} {'threshold':>10} {'ratio':>6}  unknown")
    for c in convs:
        last = c["last"] or {}
        thr = last.get("threshold_tokens")
        ratio = f"{c['old_total'] / thr:.1f}" if thr and c["old_total"] else "-"
        print(f"{str(last.get('run_id') or c['runs'][-1]):28} {c['agent']:5} {len(c['runs']):>4} "
              f"{str(c['old_total']):>10} {str(thr):>10} {ratio:>6}  {', '.join(c['unknown_runs']) or ''}")

    print("\nConversations at or above each candidate default (threshold tokens per conversation):")
    known = [c for c in convs if c["last"]]
    for limit in CANDIDATES:
        hit = [c for c in known if c["last"]["threshold_tokens"] >= limit]
        print(f"  {limit:>9,}: {len(hit)} of {len(known)}"
              + (": " + ", ".join(f"{c['agent']} {c['last']['run_id']}" for c in hit) if hit else ""))
    old_hits = [c for c in known if c["old_total"] and c["old_total"] >= 600_000]
    print(f"  old rule (total_tokens >= 600,000 per chain): {len(old_hits)} of {len(known)} conversations"
          f" ({', '.join(c['agent'] + ' ' + c['last']['run_id'] for c in old_hits)});"
          f" high_usage alerts recorded: {sum(r['old_alert'] for r in runs)} run(s)")
    by_agent: dict[str, list[int]] = {}
    for c in known:
        by_agent.setdefault(c["agent"], []).append(c["last"]["threshold_tokens"])
    for agent, values in sorted(by_agent.items()):
        values.sort()
        print(f"  {agent}: {len(values)} conversations, threshold tokens median {values[len(values) // 2]:,}, "
              f"max {values[-1]:,}")
    run_values = sorted(r["run_threshold"] for r in runs if r["run_threshold"])
    print(f"  runs: {len(run_values)} with usage, largest single run {run_values[-1]:,}; "
          f"{sum(1 for r in runs if r['run_threshold'] is None)} without usage")
    if out:
        out.write_text(json.dumps({"runs": runs, "conversations": convs}, indent=2), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
