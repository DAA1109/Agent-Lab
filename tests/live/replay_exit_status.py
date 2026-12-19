"""Replay the process exit status (xagent 0.11.0, background mode) on the recorded runs. Read-only.

Usage:  py -3.13 -I tests/live/replay_exit_status.py [--home RECORDS] [--notifications CSV]

For every run under the records folder (.runtime by default), the recorded semantic exit code is mapped
with the current rule (common.process_exit) in both modes. With --notifications, the background-task
notifications of the round 4 follow-up (process exit code and Claude Code's label per task) are mapped
too: a task labelled "failed" only because xagent exited 10 or 11 would now exit 0, while every other
non-zero code keeps its label. Nothing is written.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "src" / "external-agents" / "scripts"))

from xagent_lib.common import process_exit  # noqa: E402


def label(code: int) -> str:
    """Claude Code's background-task label for a process exit status (measured on 46 tasks, D140)."""
    return "completed" if code == 0 else "failed"


def main(argv: list[str]) -> int:
    home = Path(argv[argv.index("--home") + 1]) if "--home" in argv else ROOT / ".runtime"
    runs = Counter()
    for result_file in sorted(home.glob("runs/*/*/result.json")):
        r = json.loads(result_file.read_text(encoding="utf-8"))
        code = r.get("exit_code")
        if not isinstance(code, int):
            continue
        runs[(code, r.get("outcome"), process_exit(code, "standard")["code"], process_exit(code, "background")["code"])] += 1
    print("Recorded runs: semantic exit code, outcome -> process exit status (standard, background)")
    for (code, outcome, std, bg), n in sorted(runs.items()):
        print(f"  {code:>3} {str(outcome):<26} -> standard {std:>3} ({label(std)}), background {bg:>3} ({label(bg)}): {n}")
    changed = sum(n for (code, _, std, bg), n in runs.items() if std != bg)
    kept = sum(n for (code, _, std, bg), n in runs.items() if bg != 0)
    print(f"  {sum(runs.values())} runs; background mode changes the process status of {changed} (all semantic 10 or 11: "
          f"{all(code in (10, 11) for (code, _, std, bg) in runs if std != bg)}); non-zero in both modes: {kept}")

    if "--notifications" in argv:
        rows = list(csv.DictReader(Path(argv[argv.index("--notifications") + 1]).open(encoding="utf-8", newline="")))
        table = Counter()
        for row in rows:
            observed = int(row["process_exit_code"])
            if label(observed) != row["claude_code_status"]:
                print(f"  note: task {row['task_id']} was labelled {row['claude_code_status']} with exit {observed}")
            semantic = int(row["xagent_exit_code"]) if row["xagent_exit_code"] else observed
            now = process_exit(semantic, "background")["code"]
            table[(row["claude_code_status"], observed, label(now))] += 1
        print(f"\nBackground-task notifications ({len(rows)}): label then (process exit) -> label in background mode")
        for (then, observed, now), n in sorted(table.items()):
            print(f"  {then:<9} (exit {observed:>2}) -> {now}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
