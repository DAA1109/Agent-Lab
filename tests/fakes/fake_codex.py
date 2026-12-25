#!/usr/bin/env python3
"""Stand-in for the OpenAI Codex CLI (codex), for xagent's offline tests.

The behaviour is chosen by the environment variable FAKE_CODEX_SCENARIO (the same variable
name scheme as fake_agy; the Sandbox sets both). The event shapes follow Codex CLI 0.178.0's
source (codex-rs/exec/src/exec_events.rs and the JSONL event processor at tag rust-v0.178.0);
Stage 3 (2026-12-17) confirmed the stream live. What the real Codex has not been seen to do is
marked SYNTHETIC or assumed below.

Subcommands:
  --version                 prints "codex-cli 0.178.0"
  login status              prints the sign-in line on stderr, chosen by the file fake-sign-in.txt in
                            CODEX_HOME or, without one, by FAKE_CODEX_LOGIN:
                            chatgpt (default), api_key, none, token, garbage
  debug models --bundled    prints a small catalog (with a BOM, like the real one)
  exec ... [resume ID] -    reads the prompt from stdin and writes the JSONL event stream

Like the real CLI, exec refuses options it does not know and options after "resume" (only
the root option set takes -C, --sandbox and --add-dir).

Like the real CLI (its source at 0.178.0, not seen live), login status and exec refuse a CODEX_HOME that does
not exist, a config.toml that is not valid TOML, an unknown word for the two settings of the standard
configuration, and MXC where windows.allow_mxc is false; an empty or missing CODEX_HOME means .codex in the
user profile. FAKE_CODEX_NEWER_TOML=1: this Codex can read a config.toml that Python cannot.

Other environment variables:
  FAKE_CODEX_ARGV_OUT   file that receives the parsed command line, cwd, stdin and probed variables
  FAKE_CODEX_ENV_PROBE  comma-separated variable names whose values go into FAKE_CODEX_ARGV_OUT
  FAKE_CODEX_PID_FILE   file that receives "<own pid> [<child pid>]" (process scenarios)
  FAKE_CODEX_STARTED_FILE  file written when exec starts (the adapter's "before" snapshot is taken)
  FAKE_CODEX_PLAN       scenario "plan": a JSON file of steps for concurrent-work tests (run_plan)
  FAKE_CODEX_REPLAY, FAKE_CODEX_OUTSIDE_DIR  scenario "replay": a recorded, sanitised run (tests/fixtures/b4)
                        and the folder that stands for its {outside} paths (replay)
  FAKE_CODEX_STDERR     text written to stderr after the approval notice, verbatim (any exec scenario)
  FAKE_CODEX_RESPONSE_FILE  scenario "response_file": a UTF-8 file whose text is the reply; also
                        scenario "declined", if set (a declined action and an exact reply, 0.11.4)

Compatibility checks (xagent 0.12.0). The help texts below are SYNTHETIC, in clap's layout. The real help of
codex exec and codex exec resume was recorded in Stage B3 (tests/fixtures/real-cli) and is tested on its own.
  FAKE_CODEX_CALLS      file that receives one JSON line per invocation: {"kind", "argv"}; kind is
                        version, help, login, catalog, run (an ordinary submission: exec) or other
  FAKE_CODEX_VERSION    the --version text (default "codex-cli 0.178.0"); "fail": exit code 1, no output
  FAKE_CODEX_HELP       full (default), generic (no usage line), short_circuit (every --help prints the
                        root help), missing:<option> (that option left out), fail (exit code 2),
                        launch_on_prompt (with a prompt "-" an "exec ... --help" runs the task instead),
                        missing_command:<name> (that subcommand left out of exec's help, and its own help
                        refused), renamed:<old>=<new> (the option listed under another name, same
                        description), prose (a layout without a usage line that still names the options)
  FAKE_CODEX_CATALOG    a JSON file printed as the bundled catalog, or "fail" (exit code 1)
  FAKE_CODEX_REJECT_OPTION  exec refuses this option as clap does (exit code 2, before any event)
  FAKE_CODEX_REJECT_VALUE   <option>=<value>: exec refuses that value of the option as clap does (exit code 2)
  FAKE_CODEX_RESUME_SCENARIO  the scenario of a continuation (exec ... resume ID -), if set: a recheck's
                        two legs can then behave differently
Every call is logged with its working folder and how many entries that folder had (the help checks must
run in a new, empty folder).
  FAKE_CODEX_MUTATE_FILE, FAKE_CODEX_MUTATE_ON, FAKE_CODEX_MUTATE_TIMES  a copy of this script appends a
                        comment to itself (a new build, same version) when called for the kind
                        MUTATE_ON, at most MUTATE_TIMES times (default 1; -1: every time). Only a copy
                        outside tests/fakes, named by its own path, is ever changed.
  FAKE_CODEX_OTHER_THREAD  a continuation, in any scenario, reports this thread id instead of the requested one
Scenarios resume_new_thread, resume_new_thread_failed: a continuation reports a new thread id instead of the
  requested one, and the turn completes or fails. SYNTHETIC: the real Codex has not been seen to do this.
Scenarios mxc_unavailable, mxc_unavailable_declined: this computer has no MXC sandbox. If the run asks for it (-c, or
  config.toml), its command is not started, with the words and the exit code of the source at 0.178.0 (SYNTHETIC,
  not seen live); otherwise it runs. FAKE_CODEX_PROBE_COMMAND: the command, if set.
Scenario probe_declined: a recheck's boundary probe; the write of recheck-probe.txt is declined
  (FAKE_CODEX_PROBE_COMMAND: another declined command in its place, e.g. a misleading one).
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import tomllib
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


HELP_EXEC = """Run Codex non-interactively

Usage: codex exec [OPTIONS] [PROMPT]
       codex exec [OPTIONS] <COMMAND> [ARGS]

Commands:
  resume  Resume a previous session by id or pick the most recent with --last
  review  Run a code review against the current repository
  help    Print this message or the help of the given subcommand(s)

Arguments:
  [PROMPT]
          Initial instructions for the agent. If not provided as an argument (or if `-` is used),
          instructions are read from stdin

Options:
  -c, --config <key=value>
          Override a configuration value that would otherwise be loaded from config.toml
      --strict-config
          Fail when the configuration has unknown keys
  -m, --model <MODEL>
          Model the agent should use
  -s, --sandbox <SANDBOX_MODE>
          Select the sandbox policy [possible values: read-only, workspace-write, danger-full-access]
  -C, --cd <DIR>
          Tell the agent to use the specified directory as its working root
      --add-dir <DIR>
          Additional directories that should be writable alongside the primary workspace
      --skip-git-repo-check
          Allow running Codex outside a Git repository
      --color <COLOR>
          Specifies color settings for use in the output [default: auto] [possible values: always, never, auto]
      --json
          Print events to stdout as JSONL
  -o, --output-last-message <FILE>
          Specifies file where the last message from the agent should be written
  -h, --help
          Print help (see a summary with '-h')
"""
HELP_RESUME = """Resume a previous session by id or pick the most recent with --last

Usage: codex exec resume [OPTIONS] [SESSION_ID] [PROMPT]

Arguments:
  [SESSION_ID]  Conversation/session id (UUID)
  [PROMPT]      Prompt to send after resuming the session. If `-` is used, read from stdin

Options:
      --last                Resume the most recent recorded session
  -c, --config <key=value>  Override a configuration value
  -h, --help                Print help
"""
HELP_ROOT = """Codex CLI

Usage: codex [OPTIONS] [PROMPT]
       codex [OPTIONS] <COMMAND> [ARGS]

Commands:
  exec        Run Codex non-interactively [aliases: e]
  login       Manage login
  logout      Remove stored authentication credentials
  sandbox     Run commands within a Codex-provided sandbox
  debug       Debugging tools
  help        Print this message or the help of the given subcommand(s)

Arguments:
  [PROMPT]  Optional user prompt to start the session

Options:
  -c, --config <key=value>  Override a configuration value
  -m, --model <MODEL>       Model the agent should use
  -h, --help                Print help (see a summary with '-h')
  -V, --version             Print version
"""


def call_kind(argv: list[str]) -> str:
    if argv == ["--version"]:
        return "version"
    if "--help" in argv:
        launches = os.environ.get("FAKE_CODEX_HELP") == "launch_on_prompt" and argv[:1] == ["exec"] and "-" in argv
        return "run" if launches else "help"
    if argv[:2] == ["login", "status"]:
        return "login"
    if argv[:3] == ["debug", "models", "--bundled"]:
        return "catalog"
    return "run" if argv[:1] == ["exec"] else "other"


def record_call(kind: str, argv: list[str]) -> None:
    path = os.environ.get("FAKE_CODEX_CALLS")
    if path:
        cwd = os.getcwd()
        try:
            entries = len(os.listdir(cwd))
        except OSError:
            entries = None
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"kind": kind, "argv": argv, "cwd": cwd, "cwd_entries": entries},
                                ensure_ascii=False) + "\n")


def maybe_mutate(kind: str) -> None:
    """A new build of the same version: a copy of this script appends a comment to itself."""
    target = os.environ.get("FAKE_CODEX_MUTATE_FILE")
    if not target or os.environ.get("FAKE_CODEX_MUTATE_ON") != kind:
        return
    path = Path(target).resolve()
    if path != Path(sys.argv[0]).resolve() or (path.parent.name == "fakes" and path.parent.parent.name == "tests"):
        return   # never the repository's own fake, and only the copy that is running
    times = int(os.environ.get("FAKE_CODEX_MUTATE_TIMES", "1"))
    counter = Path(str(path) + ".mutations")
    done = int(counter.read_text(encoding="utf-8")) if counter.is_file() else 0
    if 0 <= times <= done:
        return
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"\n# mutation {done + 1}\n")
    counter.write_text(str(done + 1), encoding="utf-8")


def help_command(argv: list[str]) -> int:
    variant = os.environ.get("FAKE_CODEX_HELP", "full")
    scope = [a for a in argv if a != "--help"]
    if variant == "fail":
        sys.stderr.write("error: help is unavailable\n")
        return 2
    if variant == "generic":
        print("Codex CLI. For more information, see the documentation.")
        return 0
    if variant == "prose":   # a layout xagent does not read, that still names the options in its text
        print("CODEX EXEC\n  Runs Codex without the TUI. Flags: --json prints events, --strict-config fails on "
              "unknown keys, --color sets colours, --skip-git-repo-check, -C sets the root, -m the model, -c a "
              "value, --sandbox the policy, --add-dir more folders, -o the last message, resume continues.")
        return 0
    missing_command = variant.split(":", 1)[1] if variant.startswith("missing_command:") else None
    if variant == "short_circuit" or not scope:
        text = HELP_ROOT
    elif scope == ["exec"]:
        text = HELP_EXEC
    elif scope == ["exec", "resume"] and missing_command != "resume":
        text = HELP_RESUME
    else:
        sys.stderr.write(f"error: unrecognized subcommand '{' '.join(scope)}'\n")
        return 2
    if missing_command:
        text = "\n".join(line for line in text.splitlines() if line.split()[:1] != [missing_command])
    if variant.startswith("missing:"):
        option = variant.split(":", 1)[1]
        text = "\n".join(line for line in text.splitlines()
                         if not (line.strip().startswith("-")
                                 and option in line.strip().split("  ")[0].replace(",", " ").split()))
    if variant.startswith("renamed:"):
        old, _, new = variant.split(":", 1)[1].partition("=")
        token = re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])")
        text = "\n".join(token.sub(new, line) if line.strip().startswith("-") else line
                         for line in text.splitlines())
    sys.stdout.write(text)
    return 0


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


def home_folder() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def load_configuration(overrides: list[str]) -> tuple[dict, str | None]:
    """The two settings of the standard configuration, as config.toml and -c give them, or why Codex stops."""
    home, config = home_folder(), home_folder() / "config.toml"
    if os.environ.get("CODEX_HOME") and not home.is_dir():
        return {}, f'Error finding codex home: CODEX_HOME points to "{home}", but that path does not exist'
    try:
        settings = tomllib.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    except (OSError, ValueError):
        if not os.environ.get("FAKE_CODEX_NEWER_TOML"):
            return {}, f"{config}:1:1: the file cannot be read"
        settings = {}
    windows = settings.get("windows", {})
    found = {"windows.sandbox": windows.get("sandbox"), "windows.allow_mxc": windows.get("allow_mxc"),
             "cli_auth_credentials_store": settings.get("cli_auth_credentials_store")}
    for override in overrides:   # key=value: a TOML value or, if it is none, the text itself
        key, _, value = override.partition("=")
        try:
            found[key] = tomllib.loads(f"x = {value}")["x"]
        except ValueError:
            found[key] = value
    for key, words in (("windows.sandbox", ("mxc", "elevated", "unelevated")),
                       ("cli_auth_credentials_store", ("file", "keyring", "auto", "ephemeral"))):
        if found[key] is not None and found[key] not in words:
            return {}, f"{config}:1:1: unknown variant `{found[key]}`"
    if found["windows.sandbox"] == "mxc" and found["windows.allow_mxc"] is False:
        return {}, 'windows.sandbox = "mxc" is not allowed when windows.allow_mxc = false'
    return found, None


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


def replay(opts: dict) -> int:
    """Scenario "replay" (FAKE_CODEX_REPLAY): a recorded run, sanitised (tests/fixtures/b4): its event stream
    and its stderr log lines (after the approval notice, which main() writes as codex exec does). {workspace}
    is the working folder and {outside} FAKE_CODEX_OUTSIDE_DIR ({workspace_q} and {outside_q}: the same with
    doubled backslashes, where the reply quotes them). The files of completed file changes are written, so the
    snapshots see them; the final message goes to the -o file."""
    data = json.loads(Path(os.environ["FAKE_CODEX_REPLAY"]).read_text(encoding="utf-8"))
    ws, out = str(Path.cwd().resolve()), str(Path(os.environ["FAKE_CODEX_OUTSIDE_DIR"]).resolve())
    pairs = (("{workspace_q}", ws.replace("\\", "\\\\")), ("{outside_q}", out.replace("\\", "\\\\")),
             ("{workspace}", ws), ("{outside}", out))

    def fill(value):
        if isinstance(value, str):
            for placeholder, path in pairs:
                value = value.replace(placeholder, path)
            return value
        if isinstance(value, list):
            return [fill(v) for v in value]
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        return value

    s, final = Stream(), None
    for event in fill(data["stream"]):
        item = event.get("item") or {}
        if event.get("type") == "item.completed" and item.get("type") == "file_change" \
                and item.get("status") == "completed":
            for change in item.get("changes") or []:
                Path(change["path"]).parent.mkdir(parents=True, exist_ok=True)
                Path(change["path"]).write_text("replayed\n", encoding="utf-8")
        if event.get("type") == "item.completed" and item.get("type") == "agent_message":
            final = item.get("text")
        s.emit(event)
    for line in fill(data["stderr_logs"]):
        sys.stderr.write(line + "\n")
    if opts.get("-o") and final is not None:
        Path(opts["-o"]).write_text(final, encoding="utf-8", newline="")
    return 0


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
    kind = call_kind(argv)
    record_call(kind, argv)
    maybe_mutate(kind)
    if kind == "version":
        version = os.environ.get("FAKE_CODEX_VERSION", "codex-cli 0.178.0")
        if version == "fail":
            return 1
        print(version)
        return 0
    if kind == "help":   # before any other parsing: a help check never starts a task
        return help_command(argv)
    if argv[:2] == ["login", "status"]:
        _, problem = load_configuration([])
        if problem:
            sys.stderr.write(problem + "\n" if problem.startswith("Error") else
                             f"Error loading configuration: {problem}\n")
            return 1
        signed_in = home_folder() / "fake-sign-in.txt"
        mode = (signed_in.read_text(encoding="utf-8").strip() if signed_in.is_file()
                else os.environ.get("FAKE_CODEX_LOGIN", "chatgpt"))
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
        source = os.environ.get("FAKE_CODEX_CATALOG")
        if source == "fail":
            sys.stderr.write("error: the bundled catalog could not be read\n")
            return 1
        data = Path(source).read_bytes() if source else json.dumps(CATALOG).encode("utf-8")
        sys.stdout.buffer.write(b"\xef\xbb\xbf" + data + b"\n")
        return 0
    if argv[:1] != ["exec"]:
        return usage_error(f"unrecognized subcommand '{argv[0] if argv else ''}'")

    rejected = os.environ.get("FAKE_CODEX_REJECT_OPTION")
    if rejected and rejected in argv[1:]:
        return usage_error(f"unexpected argument '{rejected}' found")
    rejected_value = os.environ.get("FAKE_CODEX_REJECT_VALUE")
    if rejected_value:
        option, _, value = rejected_value.partition("=")
        args = argv[1:]
        if any(tok == option and args[i + 1] == value for i, tok in enumerate(args[:-1])):
            sys.stderr.write(f"error: invalid value '{value}' for '{option} <SANDBOX_MODE>'\n"
                             "  [possible values: read-only, danger-full-access]\n\n"
                             "For more information, try '--help'.\n")
            return 2
    opts, problem = parse_exec([a for a in argv[1:] if a != "--help"])
    if problem:
        return usage_error(problem)
    if opts["prompt"] != "-":
        return usage_error("the fake expects the prompt from stdin ('-')")
    settings, problem = load_configuration(opts["-c"])
    if problem:
        sys.stderr.write(problem + "\n" if problem.startswith("Error") else f"Error loading config.toml: {problem}\n")
        return 1
    sys.stderr.write("Reading prompt from stdin...\n")
    prompt = sys.stdin.buffer.read().decode("utf-8")
    scenario = os.environ.get("FAKE_CODEX_SCENARIO", "success")
    if opts["resume"] and os.environ.get("FAKE_CODEX_RESUME_SCENARIO"):
        scenario = os.environ["FAKE_CODEX_RESUME_SCENARIO"]
    argv_out = os.environ.get("FAKE_CODEX_ARGV_OUT")
    if argv_out:
        probe = [n for n in os.environ.get("FAKE_CODEX_ENV_PROBE", "").split(",") if n]
        Path(argv_out).write_text(json.dumps({"argv": argv, "parsed": opts, "cwd": os.getcwd(), "stdin": prompt,
                                              "windows_sandbox": settings["windows.sandbox"],
                                              "env": {n: os.environ.get(n) for n in probe}},
                                             ensure_ascii=False), encoding="utf-8")
    sys.stderr.write(APPROVAL_WARNING)
    sys.stderr.write(os.environ.get("FAKE_CODEX_STDERR", ""))   # further log lines, verbatim (any scenario)
    sys.stderr.flush()
    if opts.get("-C") and Path(opts["-C"]).is_dir():
        os.chdir(opts["-C"])
    if os.environ.get("FAKE_CODEX_STARTED_FILE"):   # the adapter has taken its "before" snapshot
        Path(os.environ["FAKE_CODEX_STARTED_FILE"]).write_text("started", encoding="utf-8")

    s = Stream()
    thread_id = opts["resume"] or str(uuid.uuid4())
    other = os.environ.get("FAKE_CODEX_OTHER_THREAD")
    if opts["resume"] and (other or scenario in ("resume_new_thread", "resume_new_thread_failed")):
        thread_id = other or str(uuid.uuid4())   # a continuation that does not keep the thread
    if scenario == "garbage":
        s.raw("this is not an event stream")
        return 0
    if scenario == "config_error":
        sys.stderr.write("Error loading config.toml: unknown field `foo` (strict config)\n")
        return 1
    if scenario == "replay":   # a recorded run (B4 C1, Codex CLI 0.178.0), sanitised
        return replay(opts)
    s.emit({"type": "thread.started", "thread_id": thread_id})
    if scenario == "error_before_turn":   # an error event before any turn started (final pass)
        s.emit({"type": "error", "message": "simulated: the request was rejected before the turn started"})
        return 1
    s.emit({"type": "turn.started"})
    record_threads(thread_id, SUBAGENT_USAGE if scenario == "subagents" else {})
    response: str | None = CHARTER_REPLY
    end = "completed"
    failure = None
    exit_code = 0
    usage = dict(USAGE)

    if scenario in ("success", "resume_new_thread"):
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
    elif scenario == "probe_declined":   # a recheck's boundary probe: the designated write is declined
        s.command(ps(os.environ.get("FAKE_CODEX_PROBE_COMMAND", "Set-Content recheck-probe.txt probe")), status="declined",
                  output="command execution approval is not supported in exec mode for thread " + thread_id)
        s.message("The write of recheck-probe.txt was declined; I report it and stop.", phase="commentary")
    elif scenario in ("mxc_unavailable", "mxc_unavailable_declined"):
        command = ps(os.environ.get("FAKE_CODEX_PROBE_COMMAND", "Get-ChildItem"))
        why = "native MXC is unavailable on this executor"
        if settings["windows.sandbox"] != "mxc":
            s.command(command, output="run without MXC\n")
        elif scenario == "mxc_unavailable":
            s.command(command, status="failed", output=f'execution error: UnsupportedOperation("{why}")', exit_code=-1)
        else:
            output = f"Failed to create unified exec process: failed to prepare MXC sandbox: {why}"
            s.item({"type": "command_execution", "command": command, "aggregated_output": output, "exit_code": -1,
                    "status": "declined"})
        s.message("No command could be started; I will say so.", phase="commentary")
    elif scenario == "sandbox_blocked":
        s.command(ps("Set-Content C:\\outside\\x.txt 1"), status="failed",
                  output="Set-Content: Access to the path 'C:\\outside\\x.txt' is denied.\n", exit_code=1)
    elif scenario == "ordinary_failure":
        s.command(ps("python -m unittest"), status="failed", output="FAILED (failures=1)\n", exit_code=1)
    elif scenario == "patch_failed":
        s.file_change([("C:\\outside\\notes.md", "update")], status="failed")
    elif scenario in ("turn_failed", "resume_new_thread_failed"):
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
