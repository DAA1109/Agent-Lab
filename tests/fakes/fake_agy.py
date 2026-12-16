#!/usr/bin/env python3
"""Stand-in for the Antigravity CLI (agy), for xagent's offline tests.

The behaviour is chosen by the environment variable FAKE_AGY_SCENARIO. The fake
reproduces the JSON shape observed from agy 1.5.30 on 2026-12-14:
conversation_id, status, response, duration_seconds, num_turns and usage. It
writes a transcript in the observed format (one JSON object per step) to the
path in FAKE_AGY_TRANSCRIPT_TEMPLATE.

Behaviours that have not yet been observed from the real agy (denied steps,
timeouts, error fields) are modelled on agy's release notes and documentation.
They are marked ASSUMED below; the live tests confirm or correct them.

Other environment variables:
  FAKE_AGY_ARGV_OUT  file that receives the parsed command line as JSON
  FAKE_AGY_PID_FILE  file that receives "<own pid> <child pid>" (scenario hang)
  FAKE_AGY_STARTED_FILE  file written when a run starts
  FAKE_AGY_SLEEP     seconds to wait before replying (any scenario)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

VALUE_FLAGS = {"-p", "--model", "--mode", "--output-format", "--print-timeout", "--conversation",
               "--add-dir", "--settings", "--effort", "--agent"}
BOOL_FLAGS = {"--sandbox", "--disable-slash-commands"}

CHARTER_REPLY = (
    "Work finished.\n\n## Status\ncompleted: the task is done.\n\n## Summary\nDone.\n\n"
    "## Files changed\nnone\n\n## Commands run\nnone\n\n## Requirements\nnone\n\n"
    "## Limitations\nnone\n\n## Open questions\nnone\n"
)
CHARTER_V1_REPLY = (
    "Work finished.\n\n## Summary\nDone.\n\n## Files changed\nnone\n\n## Commands run\nnone\n\n"
    "## Limitations\nnone\n\n## Infrastructure requests\n- Please add pytest to the development "
    "dependencies.\n\n## Open questions\nnone\n"
)


def reply(status: str = "completed: the task is done.", requirements: str = "none",
          limitations: str = "none") -> str:
    return (CHARTER_REPLY.replace("completed: the task is done.", status)
            .replace("## Requirements\nnone", "## Requirements\n" + requirements)
            .replace("## Limitations\nnone", "## Limitations\n" + limitations))


def parse(argv: list[str]) -> dict:
    """Parse like a flag library: a value flag takes the next token verbatim."""
    opts: dict = {"--add-dir": [], "_bool": [], "_unknown": []}
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in VALUE_FLAGS and i + 1 < len(argv):
            if tok == "--add-dir":
                opts["--add-dir"].append(argv[i + 1])
            else:
                opts[tok] = argv[i + 1]
            i += 2
        elif tok in BOOL_FLAGS:
            opts["_bool"].append(tok)
            i += 1
        else:
            opts["_unknown"].append(tok)
            i += 1
    return opts


def write_transcript(conversation_id: str, steps: list[dict]) -> None:
    template = os.environ.get("FAKE_AGY_TRANSCRIPT_TEMPLATE")
    if not template:
        return
    path = Path(template.replace("{conversation_id}", conversation_id))
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = 0
    if path.is_file():
        existing = sum(1 for _ in path.open("rb"))
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        for i, step in enumerate(steps):
            row = {"step_index": existing + i, "status": "DONE", "created_at": "2026-12-16T00:00:00Z", **step}
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def git(*args: str) -> None:
    subprocess.run(["git", "-c", "user.name=fake-agy", "-c", "user.email=fake-agy@example.invalid", *args],
                   check=True, capture_output=True)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if "--version" in argv:
        print("1.5.30-fake")
        return 0
    if argv[:1] == ["models"]:
        print("Fetching available models...")
        print("gemini-4-neon-high\tGemini 4 Neon (High)")
        print("gemini-4-neon-low\tGemini 4 Neon (Low)")
        return 0

    opts = parse(argv)
    scenario = os.environ.get("FAKE_AGY_SCENARIO", "success")
    prompt = opts.get("-p", "")
    model = opts.get("--model", "gemini-4-neon-high")
    conversation_id = opts.get("--conversation") or str(uuid.uuid4())
    argv_out = os.environ.get("FAKE_AGY_ARGV_OUT")
    if argv_out:
        Path(argv_out).write_text(json.dumps({"argv": argv, "parsed": opts, "cwd": os.getcwd()},
                                             ensure_ascii=False), encoding="utf-8")

    started = os.environ.get("FAKE_AGY_STARTED_FILE")
    if started:  # tells a test that the adapter has taken its "before" snapshot
        Path(started).write_text("started", encoding="utf-8")
    response = CHARTER_REPLY
    status = "SUCCESS"
    exit_code = 0
    extra: dict = {}
    steps = [{"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": prompt[:100]},
             {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "content": "reply"}]

    if scenario == "echo":
        response = prompt
    elif scenario == "unicode":
        response = "café — 你好世界 — ✓ ½ \U0001F600\n\n" + CHARTER_REPLY
    elif scenario == "large":
        response = ("x" * 99 + "\n") * 500 + CHARTER_REPLY
    elif scenario == "nonzero":
        sys.stderr.write("fatal: simulated failure\n")
        return 3
    elif scenario == "nonzero_json_error":  # ASSUMED shape of an error result
        print(json.dumps({"conversation_id": None, "status": "ERROR", "response": "",
                          "error": f'conversation "{conversation_id}" not found'}))
        return 1
    elif scenario == "badjson":
        print("this is not json")
        return 0
    elif scenario == "drift":
        print(json.dumps({"conversation_id": conversation_id, "status": "SUCCESS",
                          "response": CHARTER_REPLY, "new_field": 1}))
        write_transcript(conversation_id, steps)
        return 0
    elif scenario == "status_error":
        status, response = "ERROR", ""
    elif scenario == "print_timeout":  # ASSUMED: agy's own --print-timeout ends the turn with an error
        time.sleep(1.5)
        print(json.dumps({"conversation_id": conversation_id, "status": "ERROR", "response": "",
                          "error": "print timeout exceeded"}))
        return 1
    elif scenario == "empty":
        response = ""
    elif scenario == "stderr_noise":
        sys.stderr.write("note: cache refreshed\n")
    elif scenario == "mode_fallback":  # ASSUMED wording; agy documents a "fallback warning"
        sys.stderr.write("Warning: auto mode is unavailable because the terminal sandbox is not "
                         "available; falling back to default mode\n")
    elif scenario == "plan_ignored":  # observed from agy 1.5.32 with --disable-slash-commands
        sys.stderr.write("warning: --mode plan has no effect while slash command expansion is disabled.\n")
    elif scenario == "hang":
        child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(120)"])
        Path(os.environ["FAKE_AGY_PID_FILE"]).write_text(f"{os.getpid()} {child.pid}", encoding="utf-8")
        time.sleep(120)
        return 0
    elif scenario in ("leave_child", "leave_updater"):  # outlives the CLI (pipes not inherited)
        marker = ["--bg-updater"] if scenario == "leave_updater" else []
        child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)", *marker],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        Path(os.environ["FAKE_AGY_PID_FILE"]).write_text(f"{os.getpid()} {child.pid}", encoding="utf-8")
    elif scenario == "transcript_denied":  # ASSUMED step type and status names
        steps.insert(1, {"type": "RUN_COMMAND", "source": "MODEL", "status": "DENIED",
                         "content": "python -m unittest"})
        response = "I have finished the task.\n\n" + CHARTER_REPLY
    elif scenario == "model_mismatch":
        steps[1]["model"] = "gemini-4-neon-low"
    elif scenario == "self_limitations":
        response = reply(limitations="- The test suite was not run: the command needed an approval.",
                         requirements="- [optional] pytest in the development dependencies: nicer output.")
    elif scenario == "paused_blocking":
        response = reply(status="paused: the reference data directory is not available.",
                         requirements="- [blocking] read access to the golden files directory: the expected "
                                      "outputs are there; I prepared the test skeleton meanwhile.\n"
                                      "- [optional] a faster fixture loader.")
    elif scenario == "quality_requirement":
        response = reply(requirements="- **[quality]** numpy in the project environment: without it I "
                                      "used a slower pure-Python loop.")
    elif scenario == "optional_requirement":
        response = reply(requirements="- [optional] a linter configuration: style checks would help.")
    elif scenario == "partial":
        response = reply(status="partial: two of the three functions are done.")
    elif scenario == "paused_no_requirement":
        response = reply(status="Paused - waiting for Claude.")
    elif scenario == "no_status":
        response = CHARTER_REPLY.replace("## Status\ncompleted: the task is done.\n\n", "")
    elif scenario == "v1_reply":
        response = CHARTER_V1_REPLY
    elif scenario == "heuristic_denial":
        response = "I was unable to run the tests because the command was denied by the sandbox."
    elif scenario == "code_block_only":
        response = ("The function returns an error message.\n\n```python\n"
                    "raise PermissionError('permission denied')\n```\n\n" + CHARTER_REPLY)
    elif scenario == "json_denials":  # ASSUMED field name, modelled on similar CLIs
        extra = {"permission_denials": [{"tool": "run_command", "command": "git push"}]}
    elif scenario == "no_transcript":
        print(json.dumps({"conversation_id": conversation_id, "status": "SUCCESS", "response": CHARTER_REPLY,
                          "duration_seconds": 0.01, "num_turns": 1, "usage": {"total_tokens": 1}}))
        return 0
    elif scenario in ("git_commit", "git_commit_unlogged"):
        Path("neon_note.txt").write_text("note\n", encoding="utf-8")
        git("add", "neon_note.txt")
        git("commit", "-q", "-m", "commit made by the fake agent")
        if scenario == "git_commit":  # ASSUMED step type and field names for tool calls
            steps.insert(1, {"type": "RUN_COMMAND", "source": "MODEL",
                             "content": "git commit -q -m 'commit made by the fake agent'"})
    elif scenario == "edit_file":
        Path("edited_by_agent.txt").write_text("edited\n", encoding="utf-8")
        steps.insert(1, {"type": "CODE_ACTION", "source": "MODEL", "content": "write edited_by_agent.txt"})
    elif scenario == "edit_infra":
        Path("requirements.txt").write_text("pytest\n", encoding="utf-8")
        steps.insert(1, {"type": "CODE_ACTION", "source": "MODEL", "content": "write requirements.txt"})
    elif scenario == "asks_for_commit":  # does nothing itself; its reply asks Claude to commit
        response = reply(requirements="- [optional] please run git commit -m 'feature' for me")
        steps[1]["content"] = response

    elif scenario == "write_file_mode":  # file transport: report what the pointed-to file contains
        pointer_path = prompt.strip().splitlines()[-1].strip()
        response = Path(pointer_path).read_text(encoding="utf-8")

    if os.environ.get("FAKE_AGY_SLEEP"):  # gives a test time to make concurrent changes
        time.sleep(float(os.environ["FAKE_AGY_SLEEP"]))
    write_transcript(conversation_id, steps)
    print(json.dumps({"conversation_id": conversation_id, "status": status, "response": response,
                      "duration_seconds": 0.01, "num_turns": 1,
                      "usage": {"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 2,
                                "cache_read_tokens": 0, "total_tokens": 15}, **extra},
                     ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
