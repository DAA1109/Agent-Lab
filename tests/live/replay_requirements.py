"""Replay requirement classification on recorded runs with the current rules (H1, xagent 0.9.0). Read-only.

Usage:  py -3.13 -I tests/live/replay_requirements.py [RUN_FOLDER...] [--home DIR] [--as-future RUN_ID...]
                                                      [--json OUT]

For each run (by default every run under the records folder, .runtime), the agent's reply
(response.md) is parsed again with the current parser: importance and timing per requirement. The
outcome is then decided again from the reply's status, the re-parsed requirements, the adapter's own
agent-CLI requirement (recorded) and the run's recorded limitations, and compared with the outcome
recorded at the time. Runs that failed before a reply are listed, not replayed.

--as-future RUN_ID... also shows, for the runs named, the outcome if every importance tag without a
timing in the Requirements section had been tagged future, which is what charter v8 asks an agent to
write when its own text places an item in a later stage. That column is hypothetical: the replies were
written under charter v7 and carry no timing.

Nothing is written to the run folders. Only run ids, statuses, importance and timing counts,
outcomes and xagent's warnings are printed or saved, never reply text.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))

from xagent_lib.diagnostics import (  # noqa: E402
    parse_requirements, parse_status, requirement_summary, split_sections)
from xagent_lib.runner import decide_outcome, reply_warnings  # noqa: E402

_UNTIMED_TAG = re.compile(r"^([ \t]*(?:[-*+]|\d+[.)])[ \t]+(?:\*\*|__)?\[)(blocking|quality|optional)\]", re.M | re.I)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def classify(response: str, recorded: dict) -> dict:
    sections, _ = split_sections(response)
    status, detail = parse_status(sections.get("Status"))
    reqs = (parse_requirements(sections.get("Requirements"), "Requirements")
            + parse_requirements(sections.get("Infrastructure requests"), "Infrastructure requests"))
    reqs = [r for r in reqs if r["severity"] != "handover"]
    # The adapter's own requirement (a turn agy ended after a denial) is always current; records from
    # before 0.9.0 carry no timing.
    reqs += [{"timing": "current", "timing_basis": "xagent", **r}
             for r in recorded.get("requirements") or [] if r.get("section") == "agent CLI"]
    outcome, code, reasons = decide_outcome(None, status, reqs, recorded.get("limitations") or [])
    hints = [w for w in reply_warnings(sections, status, detail, reqs)
             if "without a timing" in w or "later stage" in w]
    return {"task_status": status, "requirements": requirement_summary(reqs),
            "timings": dict(Counter(f"{r['severity']}/{r['timing']}/{r['timing_basis']}" for r in reqs)),
            "outcome": outcome, "exit_code": code, "reasons": reasons, "hints": hints}


def as_future(response: str) -> str:
    """The reply with every untimed importance tag in its Requirements section tagged future."""
    head, sep, rest = response.partition("## Requirements")
    if not sep:
        return response
    body, nxt, tail = rest.partition("\n## ")
    return head + sep + _UNTIMED_TAG.sub(lambda m: f"{m.group(1)}{m.group(2)}, future]", body) + nxt + tail


def main(argv: list[str]) -> int:
    home, out, folders, hypothetical = ROOT / ".runtime", None, [], set()
    it, mode = iter(argv), None
    for a in it:
        if a == "--home":
            home = Path(next(it)); mode = None
        elif a == "--json":
            out = Path(next(it)); mode = None
        elif a == "--as-future":
            mode = "future"
        elif mode == "future":
            hypothetical.add(a)
        else:
            folders.append(Path(a))
    if not folders:
        folders = sorted(p.parent for p in home.glob("runs/*/*/result.json"))
    rows = []
    for folder in folders:
        r = load(folder / "result.json")
        row = {"run_id": r["run_id"], "agent": r.get("agent"), "label": r.get("label"),
               "schema": r.get("schema"),
               "recorded": {"task_status": r.get("task_status"), "outcome": r.get("outcome"),
                            "exit_code": r.get("exit_code"),
                            "requirements": dict(Counter(q["severity"] for q in r.get("requirements") or []))}}
        response_file = folder / "response.md"
        if r.get("outcome") == "failed" or not response_file.exists():
            row["replay"] = None
            row["note"] = "not replayed: " + ("the run failed" if r.get("outcome") == "failed" else "no reply recorded")
        else:
            response = response_file.read_text(encoding="utf-8")
            row["replay"] = classify(response, r)
            row["changed"] = (row["replay"]["outcome"], row["replay"]["exit_code"]) != (r.get("outcome"),
                                                                                       r.get("exit_code"))
            if r["run_id"] in hypothetical:
                row["if_tagged_future"] = classify(as_future(response), r)
        rows.append(row)

    print(f"{'run':30} {'agent':5} {'status':10} {'recorded':>8} {'replay':>6} {'if future':>9}  current / future requirements")
    for row in rows:
        rec, rep = row["recorded"], row.get("replay")
        if rep is None:
            print(f"{row['run_id']:30} {row['agent']:5} {'-':10} {str(rec['exit_code']):>8} {'-':>6} {'':>9}  {row['note']}")
            continue
        fut = row.get("if_tagged_future")
        reqs = rep["requirements"]
        text = f"{reqs.get('current', {})} / {reqs.get('future', {})}"
        print(f"{row['run_id']:30} {row['agent']:5} {str(rep['task_status']):10} {str(rec['exit_code']):>8} "
              f"{rep['exit_code']:>6} {'' if fut is None else fut['exit_code']:>9}  {text}"
              + ("   hint" if rep["hints"] else "") + ("   CHANGED" if row["changed"] else ""))
    replayed = [r for r in rows if r.get("replay")]
    print(f"\n{len(rows)} runs, {len(replayed)} replayed, {sum(r['changed'] for r in replayed)} with a different "
          f"outcome, {sum(bool(r['replay']['hints']) for r in replayed)} with a timing hint")
    if out:
        out.write_text(json.dumps(rows, indent=2), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
