#!/usr/bin/env python3
"""Stand-in for the OpenAI Codex CLI (codex), for xagent's offline tests.

The behaviour is chosen by the environment variable FAKE_CODEX_SCENARIO (the same variable
name scheme as fake_agy; the Sandbox sets both). The event shapes follow Codex CLI 0.178.0's
source (codex-rs/exec/src/exec_events.rs and the JSONL event processor at tag rust-v0.178.0):
they are SOURCE-based, not yet observed live (Stage 3 confirms or corrects them).

Subcommands:
  --version                 prints "codex-cli 0.178.0"
  login status              prints the sign-in line on stderr, chosen by FAKE_CODEX_LOGIN:
                            chatgpt (default), api_key, none, token, garbage
  debug models --bundled    prints a small catalog (with a BOM, like the real one)
  exec ... [resume ID] -    reads the prompt from stdin and writes the JSONL event stream

Like the real CLI, exec refuses options it does not know and options after "resume" (only
the root option set takes -C, --sandbox and --add-dir).

Other environment variables:
  FAKE_CODEX_ARGV_OUT   file that receives the parsed command line, cwd, stdin and probed variables
  FAKE_CODEX_ENV_PROBE  comma-separated variable names whose values go into FAKE_CODEX_ARGV_OUT
  FAKE_CODEX_PID_FILE   file that receives "<own pid> [<child pid>]" (process scenarios)
  FAKE_CODEX_STARTED_FILE  file written when exec starts (the adapter's "before" snapshot is taken)
  FAKE_CODEX_PLAN       scenario "plan": a JSON file of steps for concurrent-work tests (run_plan)
  FAKE_CODEX_RESPONSE_FILE  scenario "response_file": a UTF-8 file whose text is the reply; also
                        scenario "declined", if set (a declined action and an exact reply, 0.11.4)
"""

from __future__ import annotations

import datetime
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT_VALUE_FLAGS = {"--color", "-C", "--cd", "-m", "--model", "-c", "--config", "--sandbox", "-s",
                    "--add-dir", "-o", "--output-last-message"}
ROOT_BOOL_FLAGS = {"--json", "--strict-config", "--skip-git-repo-check"}
RESUME_VALUE_FLAGS = {"-m", "--model", "-c", "--config", "-o", "--output-last-message"}
RESUME_BOOL_FLAGS = {"--json", "--strict-config", "--skip-git-repo-check"}

CHARTER_REPLY = (
    "Work finished.\n\n## Status\ncompleted: the task is done.\n\n## Summary\nDone.\n\n"
    "## Files changed\nnone\n\n## Commands run\nnone\n\n## Requirements\nnone\n\n"
    "## Limitations\nnone\n\n## Open questions\nnone\n"
)
APPROVAL_WARNING = (
    "WARNING: This thread is configured to ask a human for approval. `codex exec` runs non-interactively "
    "and immediately rejects approval requests it receives.\n"
    "- To review requests yourself, run this turn from the TUI.\n"
    "- To change the thread's saved reviewer, update its approvals settings.\n"
    "- To disable approval prompts, set approval_policy = \"never\".\n"
)
USAGE = {"input_tokens": 1200, "cached_input_tokens": 200, "cache_write_input_tokens": 0,
         "output_tokens": 300, "reasoning_output_tokens": 120}
CATALOG = {"models": [
    {"slug": "gpt-6.3-astra", "visibility": "list", "supported_reasoning_levels": [
        {"effort": e} for e in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent")]},
    {"slug": "gpt-6.2-sol", "visibility": "list", "supported_reasoning_levels": [
        {"effort": e} for e in ("low", "medium", "high", "xhigh", "max", "ultra")]},
    {"slug": "gpt-5.5", "visibility": "list", "supported_reasoning_levels": [
        {"effort": e} for e in ("low", "medium", "high", "xhigh")]},
]}


def reply(status: str = "completed: the task is done.", requirements: str = "none",
          files: str = "none", limitations: str = "none") -> str:
    return (CHARTER_REPLY.replace("completed: the task is done.", status)
            .replace("## Requirements\nnone", "## Requirements\n" + requirements)
            .replace("## Files changed\nnone", "## Files changed\n" + files)
            .replace("## Limitations\nnone", "## Limitations\n" + limitations))


def usage_error(message: str) -> int:
    sys.stderr.write(f"error: {message}\n\nUsage: codex exec [OPTIONS] [PROMPT]\n")
    return 2


def parse_exec(argv: list[str]) -> tuple[dict | None, str | None]:
    """Parse "exec" arguments as the real CLI's option sets would."""
    opts: dict = {"-c": [], "--add-dir": [], "_bool": [], "resume": None, "prompt": None}
    i, phase = 0, "root"
    while i < len(argv):
        tok = argv[i]
        values = ROOT_VALUE_FLAGS if phase == "root" else RESUME_VALUE_FLAGS
        bools = ROOT_BOOL_FLAGS if phase == "root" else RESUME_BOOL_FLAGS
        if tok in values:
            if i + 1 >= len(argv):
                return None, f"a value is required for '{tok}'"
            key = {"--cd": "-C", "--model": "-m", "--config": "-c", "-s": "--sandbox",
                   "--output-last-message": "-o"}.get(tok, tok)
            if key in ("-c", "--add-dir"):
                opts[key].append(argv[i + 1])
            else:
                opts[key] = argv[i + 1]
            i += 2
        elif tok in bools:
            opts["_bool"].append(tok)
            i += 1
        elif tok == "resume" and phase == "root":
            phase = "resume"
            i += 1
            if i < len(argv) and argv[i] != "-" and not argv[i].startswith("-"):
                opts["resume"] = argv[i]
                i += 1
        elif tok.startswith("-") and tok != "-":
            return None, f"unexpected argument '{tok}' found"
        else:
            if opts["prompt"] is not None:
                return None, f"unexpected argument '{tok}' found"
            opts["prompt"] = tok
            i += 1
    return opts, None


class Stream:
    def __init__(self) -> None:
        self.n = 0

    def emit(self, obj: dict) -> None:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def raw(self, text: str) -> None:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()

    def next_id(self) -> str:
        self.n += 1
        return f"item_{self.n}"

    def item(self, item: dict, *, started: bool = False, updates: list[dict] | None = None) -> str:
        item = {"id": self.next_id(), **item}
        if started:
            self.emit({"type": "item.started", "item": {**item, **({"status": "in_progress"} if "status" in item
                                                                  else {})}})
        for update in updates or []:
            self.emit({"type": "item.updated", "item": {**item, **update}})
        self.emit({"type": "item.completed", "item": item})
        return item["id"]

    def message(self, text: str, phase: str | None = None) -> None:
        self.item({"type": "agent_message", "text": text, **({"phase": phase} if phase else {})})

    def command(self, command: str, status: str = "completed", output: str = "", exit_code: int | None = 0) -> None:
        self.item({"type": "command_execution", "command": command, "aggregated_output": output,
                   "exit_code": exit_code if status != "declined" else None, "status": status},
                  started=status != "declined")

    def file_change(self, changes: list[tuple[str, str]], status: str = "completed") -> None:
        self.item({"type": "file_change", "changes": [{"path": p, "kind": k} for p, k in changes], "status": status})


def ps(command: str) -> str:
    return f'"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command \'{command}\''


def wait_for(path: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while not Path(path).exists():
        if time.monotonic() > deadline:
            raise SystemExit(f"fake codex: timed out waiting for {path}")
        time.sleep(0.05)


# Spawned threads of the scenario "subagents", as Codex records them in CODEX_HOME (state_5.sqlite and
# rollouts; format of Codex CLI 0.178.0): cumulative usage after the turn.
SUBAGENT_USAGE = {
    "sub-1": {"input_tokens": 400, "cached_input_tokens": 100, "output_tokens": 50, "reasoning_output_tokens": 20,
              "total_tokens": 450},
    "sub-2": {"input_tokens": 200, "cached_input_tokens": 0, "output_tokens": 20, "reasoning_output_tokens": 0,
              "total_tokens": 220},
}
CREATOR_ID = "user-SECRET-creator-id"   # an account identifier the reader must never select


def record_threads(thread_id: str, children: dict[str, dict]) -> None:
    """Keep CODEX_HOME's state database as Codex does: one threads row per thread (with account
    columns), spawn edges and one rollout per spawned thread."""
    home = os.environ.get("CODEX_HOME")
    if not home:
        return
    home_path = Path(home)
    home_path.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(home_path / "state_5.sqlite")
    with con:
        con.execute("CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, rollout_path TEXT, model TEXT, "
                    "reasoning_effort TEXT, agent_nickname TEXT, agent_role TEXT, agent_path TEXT, thread_source TEXT, "
                    "cli_version TEXT, tokens_used INTEGER, creator_user_id TEXT, creator_account_id TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS thread_spawn_edges (parent_thread_id TEXT, "
                    "child_thread_id TEXT PRIMARY KEY, status TEXT)")
        con.execute("INSERT OR IGNORE INTO threads (id, thread_source, cli_version, creator_user_id, "
                    "creator_account_id) VALUES (?, 'exec', '0.178.0', ?, ?)", (thread_id, CREATOR_ID, CREATOR_ID))
        for n, (child, usage) in enumerate(children.items()):
            rollout = home_path / "sessions" / "2026" / "12" / "18" / f"rollout-2026-12-18T00-00-0{n}-{child}.jsonl"
            rollout.parent.mkdir(parents=True, exist_ok=True)
            lines = [{"type": "session_meta", "payload": {"id": child, "parent_thread_id": thread_id,
                                                          "thread_source": "subagent", "cli_version": "0.178.0"}},
                     {"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": "medium"}},
                     {"type": "token_usage_record", "payload": {"thread_id": child, "response_id": f"resp-{child}",
                                                                "usage": usage, "thread_token_usage": usage}},
                     {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": usage}}}]
            rollout.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
            con.execute("INSERT OR REPLACE INTO threads (id, rollout_path, model, reasoning_effort, agent_nickname, "
                        "agent_role, agent_path, thread_source, cli_version, tokens_used, creator_user_id, "
                        "creator_account_id) VALUES (?, ?, 'gpt-6.3-astra', 'medium', ?, 'worker', ?, 'subagent', "
                        "'0.178.0', ?, ?, ?)", (child, str(rollout), f"Helper {n + 1}", f"/root/{child}",
                                                usage["total_tokens"], CREATOR_ID, CREATOR_ID))
            con.execute("INSERT OR REPLACE INTO thread_spawn_edges VALUES (?, ?, 'open')", (thread_id, child))
    con.close()


# Scenario "cache" (0.11.0): the main thread's own requests, as Codex CLI 0.178.0 records them in the
# thread's rollout (each line {"timestamp", "type", "payload"}; usage per request in token_usage_record,
# input_tokens including cached_input_tokens), in the order observed there: a response's tool call is
# recorded before its token_usage_record and the call's output after it (D146). One turn: a request
# (uncached on the first turn) that calls exec, a well-cached request that calls exec again and gets an
# image back in exec's output (code mode: view_image inside exec), a compaction, a low-cache request
# (recorded twice with the same response_id), another thread's record, then a recovered request.
CACHE_TURN = [
    ("call", "exec"),
    ("first", {"input_tokens": 5000, "cached_input_tokens": 0, "output_tokens": 100, "reasoning_output_tokens": 40}),
    ("output", None),
    ("call", "exec"),
    ("well", {"input_tokens": 7000, "cached_input_tokens": 6800, "output_tokens": 80, "reasoning_output_tokens": 30}),
    ("output", "image"),
    ("compacted", None),
    ("low", {"input_tokens": 4000, "cached_input_tokens": 500, "output_tokens": 60, "reasoning_output_tokens": 0}),
    ("duplicate", None),
    ("other_thread", {"input_tokens": 999, "cached_input_tokens": 0, "output_tokens": 9, "reasoning_output_tokens": 0}),
    ("recovered", {"input_tokens": 4500, "cached_input_tokens": 4200, "output_tokens": 50, "reasoning_output_tokens": 10}),
]
LATER_FIRST = {"input_tokens": 6000, "cached_input_tokens": 5500, "output_tokens": 70, "reasoning_output_tokens": 20}


def main_rollout(thread_id: str) -> Path | None:
    """The main thread's rollout in CODEX_HOME/sessions, recorded as its threads row's rollout_path."""
    home = os.environ.get("CODEX_HOME")
    if not home:
        return None
    rollout = Path(home) / "sessions" / "2026" / "12" / "19" / f"rollout-2026-12-19T10-00-00-{thread_id}.jsonl"
    rollout.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(Path(home) / "state_5.sqlite")
    with con:
        con.execute("UPDATE threads SET rollout_path = ? WHERE id = ?", (str(rollout), thread_id))
    con.close()
    return rollout


def cache_turn(thread_id: str) -> dict:
    """Append one turn's records to the main thread's rollout; returns the thread's cumulative usage
    (the main thread's records, each response_id once), which codex exec reports."""
    rollout = main_rollout(thread_id)
    if rollout is None:
        return dict(USAGE)
    first_turn = not rollout.is_file()
    stamp = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    lines = [{"timestamp": stamp(), "type": "event_msg", "payload": {"type": "task_started", "turn_id": "t"}},
             {"timestamp": stamp(), "type": "response_item",
              "payload": {"type": "message", "role": "user", "content": [{"type": "input_text",
                                                                          "text": "SECRET-MESSAGE"}]}}]
    turn = str(uuid.uuid4())
    last_response = None
    call = None
    for kind, value in CACHE_TURN:
        if kind == "call":
            call = str(uuid.uuid4())
            lines.append({"timestamp": stamp(), "type": "response_item",
                          "payload": {"type": "custom_tool_call", "status": "completed", "call_id": call,
                                      "name": value, "input": 'SECRET-ARGUMENT {"type":"input_image"}'}})
        elif kind == "output":
            output = "SECRET-OUTPUT" if value is None else [
                {"type": "input_text", "text": "SECRET-OUTPUT " * 60 + '{"type":"input_image"}'},
                {"type": "input_image", "image_url": "data:image/png;base64,SECRET-IMAGE"}]
            lines.append({"timestamp": stamp(), "type": "response_item",
                          "payload": {"type": "custom_tool_call_output", "call_id": call, "output": output}})
        elif kind == "compacted":
            lines.append({"timestamp": stamp(), "type": "compacted",
                          "payload": {"type": "additional_tools", "message": "SECRET-SUMMARY"}})
        elif kind == "duplicate":
            lines.append(dict(lines[last_response], timestamp=stamp()))
        else:
            usage = LATER_FIRST if (kind == "first" and not first_turn) else value
            usage = {**usage, "cache_write_input_tokens": 0,
                     "total_tokens": usage["input_tokens"] + usage["output_tokens"]}
            lines.append({"timestamp": stamp(), "type": "token_usage_record",
                          "payload": {"session_id": thread_id, "thread_id": "other" if kind == "other_thread"
                                      else thread_id, "turn_id": turn, "root_turn_id": turn,
                                      "response_id": str(uuid.uuid4()), "model": "gpt-6.3-astra", "usage": usage}})
            if kind != "other_thread":
                last_response = len(lines) - 1
        time.sleep(0.002)
    with rollout.open("a", encoding="utf-8", newline="\n") as fh:
        for line in lines:
            fh.write(json.dumps(line) + "\n")
    totals: dict = {}
    seen = set()
    for line in rollout.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        payload = record.get("payload") or {}
        if record["type"] != "token_usage_record" or payload.get("thread_id") != thread_id \
                or payload["response_id"] in seen:
            continue
        seen.add(payload["response_id"])
        for k, v in payload["usage"].items():
            totals[k] = totals.get(k, 0) + v
    return totals


def run_plan(s: Stream, plan: dict, thread_id: str) -> str:
    """Scenario "plan" (FAKE_CODEX_PLAN): steps for concurrent-work and attribution tests.

    edit {path, text, status}: a structured file change (file_change item; the file is written
    only when status is completed); command {command, creates: {path: text}, status, exit_code}:
    a command item, the files it creates written unless declined (a script naming only what its
    command line says); read {path}: a read-only command; subagent: a spawned subagent;
    wait_for {path} / touch {path}: synchronisation with the test. Returns the reply."""
    for step in plan.get("steps", []):
        op = step["op"]
        if op == "wait_for":
            wait_for(step["path"], step.get("timeout", 30))
        elif op == "touch":
            Path(step["path"]).write_text("x", encoding="utf-8")
        elif op == "edit":
            path = Path(step["path"]).resolve()
            status = step.get("status", "completed")
            kind = "update" if path.exists() else "add"
            if status == "completed":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(step.get("text", "x\n"), encoding="utf-8")
            s.file_change([(str(path), kind)], status=status)
        elif op == "command":
            status = step.get("status", "completed")
            if status != "declined":
                for name, text in (step.get("creates") or {}).items():
                    Path(name).parent.mkdir(parents=True, exist_ok=True)
                    Path(name).write_text(text, encoding="utf-8")
            s.command(ps(step["command"]), status=status, exit_code=step.get("exit_code", 0),
                      output="command execution approval is not supported in exec mode"
                      if status == "declined" else "")
        elif op == "read":
            s.command(ps(f"Get-Content {step['path']}"), output="(file text)\n")
        elif op == "subagent":
            s.item({"type": "collab_tool_call", "tool": "spawn_agent", "sender_thread_id": thread_id,
                    "receiver_thread_ids": ["sub-1"], "prompt": "Help.", "agents_states": {},
                    "status": "completed"}, started=True)
            for name, text in (step.get("creates") or {}).items():
                Path(name).write_text(text, encoding="utf-8")
    return (reply(files=plan.get("files_changed", "none"))
            .replace("## Commands run\nnone", "## Commands run\n" + plan.get("commands_run", "none")))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if argv == ["--version"]:
        print("codex-cli 0.178.0")
        return 0
    if argv[:2] == ["login", "status"]:
        mode = os.environ.get("FAKE_CODEX_LOGIN", "chatgpt")
        if mode == "chatgpt":
            sys.stderr.write("Logged in using ChatGPT\n")
            return 0
        if mode == "api_key":
            sys.stderr.write("API key configured - sk-proj-***SECRETTAIL\n")
            return 0
        if mode == "none":
            sys.stderr.write("Not logged in\n")
            return 1
        if mode == "token":
            sys.stderr.write("Logged in using access token\n")
            return 0
        sys.stderr.write("something unexpected\n")
        return 0
    if argv[:3] == ["debug", "models", "--bundled"]:
        sys.stdout.buffer.write(b"\xef\xbb\xbf" + json.dumps(CATALOG).encode("utf-8") + b"\n")
        return 0
    if argv[:1] != ["exec"]:
        return usage_error(f"unrecognized subcommand '{argv[0] if argv else ''}'")

    opts, problem = parse_exec(argv[1:])
    if problem:
        return usage_error(problem)
    if opts["prompt"] != "-":
        return usage_error("the fake expects the prompt from stdin ('-')")
    sys.stderr.write("Reading prompt from stdin...\n")
    prompt = sys.stdin.buffer.read().decode("utf-8")
    scenario = os.environ.get("FAKE_CODEX_SCENARIO", "success")
    argv_out = os.environ.get("FAKE_CODEX_ARGV_OUT")
    if argv_out:
        probe = [n for n in os.environ.get("FAKE_CODEX_ENV_PROBE", "").split(",") if n]
        Path(argv_out).write_text(json.dumps({"argv": argv, "parsed": opts, "cwd": os.getcwd(), "stdin": prompt,
                                              "env": {n: os.environ.get(n) for n in probe}},
                                             ensure_ascii=False), encoding="utf-8")
    sys.stderr.write(APPROVAL_WARNING)
    sys.stderr.flush()
    if opts.get("-C") and Path(opts["-C"]).is_dir():
        os.chdir(opts["-C"])
    if os.environ.get("FAKE_CODEX_STARTED_FILE"):   # the adapter has taken its "before" snapshot
        Path(os.environ["FAKE_CODEX_STARTED_FILE"]).write_text("started", encoding="utf-8")

    s = Stream()
    thread_id = opts["resume"] or str(uuid.uuid4())
    if scenario == "garbage":
        s.raw("this is not an event stream")
        return 0
    if scenario == "config_error":
        sys.stderr.write("Error loading config.toml: unknown field `foo` (strict config)\n")
        return 1
    s.emit({"type": "thread.started", "thread_id": thread_id})
    s.emit({"type": "turn.started"})
    record_threads(thread_id, SUBAGENT_USAGE if scenario == "subagents" else {})
    response: str | None = CHARTER_REPLY
    end = "completed"
    failure = None
    exit_code = 0
    usage = dict(USAGE)

    if scenario == "success":
        s.item({"type": "reasoning", "text": "Looking at the workspace."})
        s.command(ps("Get-ChildItem"), output="README.md\n")
    elif scenario == "echo":
        response = prompt
    elif scenario == "unicode":
        response = "café — 你好世界 — ✓ ½ \U0001F600\n\n" + CHARTER_REPLY
    elif scenario == "response_file":  # an exact reply text, e.g. a recorded one (0.11.3, D-1)
        response = Path(os.environ["FAKE_CODEX_RESPONSE_FILE"]).read_text(encoding="utf-8")
    elif scenario == "edit_file":
        Path("feature.py").write_text("def feature():\n    return 1\n", encoding="utf-8")
        s.file_change([(str(Path.cwd() / "feature.py"), "add")])
        s.command(ps("python -m unittest"), output="OK\n")
        response = reply(files="- feature.py")
    elif scenario == "edit_infra":   # changes Codex's own configuration folder in the project
        Path(".codex").mkdir(exist_ok=True)
        Path(".codex", "config.toml").write_text("model = 'x'\n", encoding="utf-8")
        s.file_change([(str(Path.cwd() / ".codex" / "config.toml"), "add")])
    elif scenario in ("declined", "declined_with_requirement"):
        s.command("git commit -am 'work'", status="declined",
                  output="command execution approval is not supported in exec mode for thread " + thread_id)
        s.message("The commit was declined; I will continue without it.", phase="commentary")
        if scenario == "declined_with_requirement":
            response = reply(status="paused: the task needs a commit.",
                             requirements="- [blocking] Commit the work: my commit was declined.")
        elif os.environ.get("FAKE_CODEX_RESPONSE_FILE"):  # R-RUN-02 tests (0.11.4)
            response = Path(os.environ["FAKE_CODEX_RESPONSE_FILE"]).read_text(encoding="utf-8")
    elif scenario == "sandbox_blocked":
        s.command(ps("Set-Content C:\\outside\\x.txt 1"), status="failed",
                  output="Set-Content: Access to the path 'C:\\outside\\x.txt' is denied.\n", exit_code=1)
    elif scenario == "ordinary_failure":
        s.command(ps("python -m unittest"), status="failed", output="FAILED (failures=1)\n", exit_code=1)
    elif scenario == "patch_failed":
        s.file_change([("C:\\outside\\notes.md", "update")], status="failed")
    elif scenario == "turn_failed":
        s.emit({"type": "error", "message": "You've hit your usage limit. Try again later."})
        end, failure, exit_code, response = "failed", "You've hit your usage limit. Try again later.", 1, None
    elif scenario == "model_unavailable":
        model = opts.get("-m")
        message = f"The '{model}' model is not supported when using Codex with a ChatGPT account."
        s.emit({"type": "error", "message": message})
        end, failure, exit_code, response = "failed", message, 1, None
    elif scenario == "rerouted":
        s.item({"type": "error", "message": f"model rerouted: {opts.get('-m')} -> gpt-6.2-sol (HighRiskCyberActivity)"})
    elif scenario == "subagents":
        s.item({"type": "collab_tool_call", "tool": "spawn_agent", "sender_thread_id": thread_id,
                "receiver_thread_ids": ["sub-1"], "prompt": "Review the tests.",
                "agents_states": {"sub-1": {"status": "pending_init", "message": None}}, "status": "completed"},
               started=True)
        s.item({"type": "collab_tool_call", "tool": "spawn_agent", "sender_thread_id": thread_id,
                "receiver_thread_ids": ["sub-2"], "prompt": "Check the docs.",
                "agents_states": {"sub-2": {"status": "running", "message": None}}, "status": "completed"},
               started=True)
        s.item({"type": "sub_agent_activity", "kind": "interacted"})
        s.item({"type": "collab_tool_call", "tool": "wait", "sender_thread_id": thread_id,
                "receiver_thread_ids": ["sub-1", "sub-2"], "prompt": None,
                "agents_states": {"sub-1": {"status": "completed", "message": "Found 3 issues."},
                                  "sub-2": {"status": "errored", "message": "tool failed"}},
                "status": "completed"}, started=True)
        s.item({"type": "sub_agent_activity", "kind": "completed"})
        Path("review.md").write_text("issues\n", encoding="utf-8")   # written by a subagent: not in the stream
    elif scenario == "warning_item":
        s.item({"type": "error", "message": "Under-development features enabled: x.", "severity": "warning"})
    elif scenario == "transient_error":
        s.emit({"type": "error", "message": "Reconnecting... 1/5 (stream disconnected before completion)"})
    elif scenario == "partial_then_hang":   # some events, then no end: for timeouts and interruptions
        s.emit({"type": "item.started", "item": {"id": "item_1", "type": "command_execution",
                                                 "command": ps("python -m pytest"), "aggregated_output": "",
                                                 "exit_code": None, "status": "in_progress"}})
        Path(os.environ["FAKE_CODEX_PID_FILE"]).write_text(f"{os.getpid()}", encoding="utf-8")
        time.sleep(120)
        return 0
    elif scenario == "turn_incomplete":   # the CLI dies in the middle of the turn
        s.message("Starting.", phase="commentary")
        sys.stderr.write("thread 'main' panicked at core/src/x.rs:1:1\n")
        return 101
    elif scenario == "malformed":
        s.raw("not json at all")
        s.raw('{"no_type": 1}')
    elif scenario == "unknown_types":
        s.emit({"type": "thread.compacted", "thread_id": thread_id})
        s.item({"type": "plan_update", "text": "new"})
    elif scenario == "no_message":
        response = None
    elif scenario == "last_message_mismatch":
        pass
    elif scenario == "mcp_denied":
        s.item({"type": "mcp_tool_call", "server": "docs", "tool": "write", "arguments": {}, "result": None,
                "error": {"message": "permission denied by the server's policy"}, "status": "failed"}, started=True)
    elif scenario == "research":
        s.item({"type": "web_search", "call_id": "ws1", "query": "python tomllib", "action": {"type": "search"}})
        s.item({"type": "todo_list", "items": [{"text": "read docs", "completed": True},
                                               {"text": "write code", "completed": False}]},
               updates=[{"items": [{"text": "read docs", "completed": False}]}])
    elif scenario == "leave_child":   # a process that outlives the CLI (pipes not inherited)
        child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        Path(os.environ["FAKE_CODEX_PID_FILE"]).write_text(f"{os.getpid()} {child.pid}", encoding="utf-8")
    elif scenario == "future_requirements":  # H1: a planning round that lists the build stage's needs
        s.message("Planning only; nothing changed.", phase="commentary")
        response = reply(status="completed: the read-only consultation is done.",
                         requirements="- [blocking, future] write access to app/variants/a1/ before "
                                      "implementation.\n- [future, quality] native-resolution captures "
                                      "during the build.")
    elif scenario == "handover":
        Path("feature.py").write_text("x = 1\n", encoding="utf-8")
        s.file_change([(str(Path.cwd() / "feature.py"), "add")])
        response = reply(files="- feature.py", requirements="- [handover] Please review and commit feature.py.")
    elif scenario == "cache":
        usage = cache_turn(thread_id)
    elif scenario == "plan":
        response = run_plan(s, json.loads(Path(os.environ["FAKE_CODEX_PLAN"]).read_text(encoding="utf-8")), thread_id)
    elif scenario == "resume":
        response = reply(status=f"completed: continued thread {thread_id}.")
        # Like codex exec (Stage 3, L4), report the thread's cumulative usage: this turn's
        # plus an earlier turn's, assumed to have used USAGE as well.
        usage = {k: 2 * v for k, v in USAGE.items()}
    else:
        sys.stderr.write(f"fake codex: unknown scenario {scenario}\n")
        return 2

    if response is not None:
        s.message(response)
    if end == "completed":
        s.emit({"type": "turn.completed", "usage": usage})
    else:
        s.emit({"type": "turn.failed", "error": {"message": failure}})
    last = opts.get("-o")
    if last and end == "completed":
        text = "a different final message" if scenario == "last_message_mismatch" else (response or "")
        Path(last).write_text(text, encoding="utf-8", newline="")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
