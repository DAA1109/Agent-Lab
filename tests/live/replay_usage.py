"""Recalculate recorded token usage with provider-neutral accounting (H3, xagent 0.9.0). Read-only.

Usage:  py -3.13 -I tests/live/replay_usage.py [--home DIR] [--json OUT] [--subagents]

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

--subagents (xagent 0.10.0): for every recorded conversation, its native subagents are read now from
the agent CLI's own records with the drivers' readers (read-only; only conversations that xagent's
records name, and descendants their records link to), and the combined figure (the agent's own
plus its subagents') is set against the two thresholds of the registry: review and approval.
The subagents' usage at the time of each run cannot be reconstructed, so this is per conversation.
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

from xagent_lib.config import coordination_limits  # noqa: E402
from xagent_lib.drivers import DRIVERS  # noqa: E402
from xagent_lib.drivers.base import SubagentContext  # noqa: E402
from xagent_lib.process import child_environment  # noqa: E402
from xagent_lib.tokens import normalise, subagent_accounting  # noqa: E402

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
    home, out, with_subagents = ROOT / ".runtime", None, False
    it = iter(argv)
    for a in it:
        if a == "--home":
            home = Path(next(it))
        elif a == "--json":
            out = Path(next(it))
        elif a == "--subagents":
            with_subagents = True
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
            conv["last_raw"] = cum_raw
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
    subagent_rows = replay_subagents(convs, agents) if with_subagents else None
    if out:
        out.write_text(json.dumps({"runs": runs, "conversations": [{k: v for k, v in c.items() if k != "last_raw"}
                                                                  for c in convs],
                                   "subagents": subagent_rows}, indent=2), encoding="utf-8", newline="\n")
    return 0


def replay_subagents(convs: list[dict], agents: dict) -> list[dict]:
    rows = []
    print("\nNative subagents, read now from the agent CLIs' records (combined = the agent's own figure + its "
          "subagents'):")
    print(f"{'conversation (last run)':28} {'agent':5} {'own':>9} {'subs':>4} {'sub thr':>8} {'combined':>9} "
          f"{'status':8} {'tier':8} in-CLI-totals  notes")
    for c in convs:
        if not c["conversation_id"] or not c["last"]:
            continue
        cfg = agents[c["agent"]]
        driver = DRIVERS[cfg["driver"]]
        env, _ = child_environment(cfg.get("environment"), cfg.get("environment_remove"))
        reading = driver.read_subagents(SubagentContext(options=cfg.get("driver_options", {}),
                                                        conversation_id=c["conversation_id"], env=env,
                                                        reported_usage=c.get("last_raw")))
        if reading is None:
            continue
        acc = subagent_accounting(driver.usage_semantics, reading, None, False)
        own = c["last"]["threshold_tokens"]
        sub = acc["conversation"]["threshold_tokens"]
        combined = own + sub
        limits = coordination_limits(cfg)
        tier = ("approval" if combined >= limits["conversation_limit_tokens"]
                else "review" if combined >= limits["conversation_threshold_tokens"] else "below")
        row = {"conversation_id": c["conversation_id"], "last_run_id": c["last"]["run_id"], "agent": c["agent"],
               "own_threshold": own, "subagents": acc["count"], "subagent_threshold": sub,
               "combined_threshold": combined, "status": acc["status"], "tier": tier,
               "children_in_provider_totals": acc["children_in_provider_totals"],
               "children": [{"id": ch.get("id"), "parent_id": ch.get("parent_id"), "depth": ch.get("depth"),
                             "model": ch.get("model"), "effort": ch.get("effort"), "usage_status": ch.get("usage_status"),
                             "threshold": (ch.get("cumulative") or {}).get("threshold_tokens")}
                            for ch in acc["children"]],
               "notes": acc["notes"]}
        rows.append(row)
        print(f"{c['last']['run_id']:28} {c['agent']:5} {own:>9,} {acc['count']:>4} {sub:>8,} {combined:>9,} "
              f"{str(acc['status']):8} {tier:8} {str(acc['children_in_provider_totals']):13}  "
              + "; ".join(acc["notes"])[:160])
    statuses: dict[str, int] = {}
    for row in rows:
        statuses[row["status"]] = statuses.get(row["status"], 0) + 1
    print(f"  {len(rows)} conversations read: " + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    with_subs = [r for r in rows if r["subagents"]]
    for row in with_subs:
        share = row["subagent_threshold"] / row["combined_threshold"] if row["combined_threshold"] else 0
        print(f"  {row['agent']} {row['last_run_id']}: {row['subagents']} subagent(s), +{row['subagent_threshold']:,} "
              f"threshold tokens ({share:.0%} of the combined {row['combined_threshold']:,})")
    for tier in ("review", "approval"):
        hit = [r for r in rows if r["tier"] == tier]
        print(f"  conversations at the {tier} tier: {len(hit)}"
              + (": " + ", ".join(f"{r['agent']} {r['last_run_id']}" for r in hit) if hit else ""))
    return rows


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
