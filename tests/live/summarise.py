"""Print the parts of an xagent result that the Phase 2 live tests record.

Usage:  py -3.13 -I tests/live/summarise.py <file with xagent's stdout JSON> [--steps]

--steps also prints every new transcript step of the run (type, status, the
fields present, and the first 160 characters of the content), read from agy's
transcript for this conversation. Only use it for test conversations.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    show_steps = "--steps" in sys.argv[2:]
    keys = ("run_id", "label", "exit_code", "outcome", "outcome_reasons", "task_status", "agent_status",
            "access", "transport", "add_dirs", "conversation_id")
    for k in keys:
        if k in data:
            print(f"{k}: {json.dumps(data.get(k), ensure_ascii=False)}")
    if data.get("error"):
        err = dict(data["error"])
        err["stderr_tail"] = (err.get("stderr_tail") or "")[-600:]
        print("error:", json.dumps(err, ensure_ascii=False, indent=1))
    for q in data.get("requirements") or []:
        print(f"requirement [{q['severity']}] ({q['section']}): {q['text'][:300]}")
    for lim in data.get("limitations") or []:
        att = f" attribution={lim['attribution']}" if "attribution" in lim else ""
        print(f"limitation {lim['kind']}/{lim['basis']}{att}: {lim['detail'][:300]}")
    for w in data.get("warnings") or []:
        print(f"warning: {w[:400]}")
    ch = data.get("workspace_changes") or {}
    if ch.get("tracked"):
        print("changed_paths:", ch.get("changed_paths"), "head:", ch.get("head_before", "")[:8], "->",
              (ch.get("head_after") or "")[:8])
        att = ch.get("attribution") or {}
        print("attribution: agent_paths", att.get("agent_paths"), "other_paths", att.get("other_paths"),
              "unattributed", att.get("unattributed_events"))
    print("transcript:", json.dumps(data.get("transcript"), ensure_ascii=False))
    print("leftover_processes:", json.dumps(data.get("leftover_processes"), ensure_ascii=False))
    print("usage:", json.dumps(data.get("usage")), "timing:", json.dumps(data.get("timing")))
    print("versions:", json.dumps(data.get("versions")))
    if show_steps and data.get("conversation_id"):
        transcript = (Path.home() / ".gemini" / "antigravity-cli" / "brain" / data["conversation_id"]
                      / ".system_generated" / "logs" / "transcript.jsonl")
        if transcript.is_file():
            for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    step = json.loads(line)
                except ValueError:
                    print("  (unparsed line)")
                    continue
                content = " ".join(str(step.get("content") or "").split())[:160]
                print(f"  step {step.get('step_index')}: {step.get('type')} {step.get('status')} "
                      f"fields={sorted(step)} :: {content}")
    print("response:\n" + (data.get("response") or "")[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
