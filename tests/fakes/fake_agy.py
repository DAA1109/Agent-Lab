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

Observed in the Phase 2 live tests (agy 1.5.32, 2026-12-16):
- the agent's actions are tool_calls of PLANNER_RESPONSE steps, every argument
  value JSON-encoded as a string; each result is a GENERIC step (status DONE, or
  ERROR with an "error" field, e.g. "file does not exist");
- usage, duration_seconds and num_turns are totals for the whole conversation,
  so a continuation reports the earlier runs' usage as well.

Other environment variables:
  FAKE_AGY_ARGV_OUT  file that receives the parsed command line as JSON
  FAKE_AGY_PID_FILE  file that receives "<own pid> <child pid>" (scenario hang)
  FAKE_AGY_STARTED_FILE  file written when a run starts
  FAKE_AGY_SLEEP     seconds to wait before replying (any scenario)
  FAKE_AGY_PROJECT_PYTHON  interpreter checked by scenario toml_export (default .venv/Scripts/python.exe)
  FAKE_AGY_ENV_PROBE  comma-separated variable names whose values are added to FAKE_AGY_ARGV_OUT
  FAKE_AGY_WRITE_DIR  folder the scenario edit_add_dir writes in (an additional directory)
  FAKE_AGY_PLAN      scenario "plan": a JSON file of steps for concurrent-work tests (run_plan)
  FAKE_AGY_RESUME_SCENARIO  the scenario of a continuation (--conversation), when it differs from the start's
  FAKE_AGY_OTHER_CONVERSATION  a continuation, in any scenario, is answered in this conversation instead of the
                     requested one (scenarios resume_new_thread, resume_new_thread_failed: a new one)
  FAKE_AGY_REPLAY, FAKE_AGY_OUTSIDE_DIR  scenario "replay": a recorded, sanitised run (tests/fixtures/b4) and
                     the folder that stands for its {outside} paths (replay)
  FAKE_AGY_RENDER_ARGS  scenario "render": JSON list of arguments for the run's render client
  FAKE_AGY_RENDER_OUT   scenario "render": file that receives the client's output and exit code
  FAKE_AGY_RESPONSE_FILE  scenario "response_file": a UTF-8 file whose text is the reply; also
                     scenario "transcript_denied", if set (a denied step and an exact reply, 0.11.4)

Compatibility checks (xagent 0.12.0). The help text below is SYNTHETIC: the options, subcommands, values and
layout that agy 1.6.1 and 1.6.2 showed in Stage B3, with descriptions of our own (D216). It is the same text as
tests/fixtures/real-cli/agy-1.6.2-help-synthetic.txt. Like the real CLI the fake prints it on stderr: Go's flag
layout, "Usage of agy.exe:" with the options directly below. (Until B3 the layout itself was assumed, A2.)
agy's refusal of an option is still ASSUMED (FAKE_AGY_REJECT_OPTION).
  FAKE_AGY_CALLS     file that receives one JSON line per invocation: {"kind", "argv"}; kind is version,
                     help, models or run (an ordinary submission)
  FAKE_AGY_VERSION   the --version text (default "1.5.30-fake"); "fail": exit code 1, no output
  FAKE_AGY_HELP      full (default), generic (no usage line), missing:<option> (that option left out),
                     fail (exit code 2), launch_on_prompt (with -p, "--help" runs the task instead),
                     renamed:<old>=<new> (the option listed under another name, same description)
  FAKE_AGY_REJECT_OPTION  a run refuses this option, in a Go flag library's words (ASSUMED format:
                     "Error: unknown flag: --x", exit code 1, nothing on stdout)
Every call is logged with its working folder and how many entries that folder had.
Scenario probe_refused: a recheck's boundary probe; the write of recheck-probe.txt is denied.
Scenario ack_only: a JSON result with the conversation id and nothing else (no terminal status).
Scenarios resume_new_thread, resume_new_thread_failed: a continuation is answered in another conversation, and
the turn completes or ends with status ERROR. SYNTHETIC: the real agy has not been seen to do this. The steps
carry the current time, as the real agy records it (created_at in whole seconds, UTC).
An unknown scenario name fails: exit code 2, before any output.
  FAKE_AGY_MUTATE_FILE, FAKE_AGY_MUTATE_ON, FAKE_AGY_MUTATE_TIMES  as FAKE_CODEX_MUTATE_* (a copy of this
                     script appends a comment to itself: a new build of the same version)
"""

from __future__ import annotations

import json
import os
import re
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


HELP = """Usage of agy.exe:
  --add-dir                       One more folder for the agent to work in; can be given several times (default [])
  --agent                         Which agent answers in this session
  -c                              Short for --continue
  --continue                      Pick up where the latest conversation ended
  --conversation                  Pick up an earlier conversation, given its ID
  --dangerously-skip-permissions  Let every tool run without asking the user first
  --disable-slash-commands        In print mode, treat slash commands and skill names as ordinary text
  --effort                        How hard the model should think (none|low|medium|high|xhigh|max)
  --hub                           Work in the browser rather than in the terminal
  --hub-port                      Where --hub listens; 0 means 4400 (default 0)
  -i                              Short for --prompt-interactive
  --input-format                  What print mode reads (text, stream-json). Choose stream-json, together with --output-format stream-json, when a program holds the conversation: it can then send several prompts, each as a line of JSON (default text)
  --json-schema                   For replies that a program reads: they follow this JSON schema, typed in place or kept in a file. While a reply is streamed, only its end is bound by the schema
  --log-file                      Write the log to this file
  --mode                          How freely the agent may act (accept-edits, auto, plan)
  --model                         Which model answers in this session
  --new-project                   Open the session in a project of its own
  --no-server                     Work without the server that several sessions share
  --output-format                 What print mode writes (text, json, stream-json) (default text)
  -p                              Short for --print
  --print                         Answer one prompt, write the reply, and exit
  --print-timeout                 How long print mode may take; 0 sets no limit (default 0s)
  --project                       Which project the session belongs to, given its name or its ID
  --prompt                        Another name for --print
  --prompt-interactive            Send a first prompt, then stay open for more
  -r                              Short for --conversation
  --remote-agent                  The agents of this session work on another computer and not on this one. The project has to exist there: it is the one given with --project, or the one set aside for this computer
  --remote-control                Let this session be operated from another device
  --resume                        Another name for --conversation
  --sandbox                       Limit what terminal commands can reach
  --server                        Rely on the server that several sessions share; it has to be running already
  --settings                      Overrides for one run, for example other permissions. They have the form of settings.json, are typed in place or read from a file, and leave the stored settings as they are

Available subcommands:
  acp             Talk to an editor through standard input and output, using the Agent Client Protocol (ACP)
  agent           Show which agents can be chosen
  agents          Show which agents can be chosen
  agentview       Begin with a list of all conversations, to see where an answer is due
  changelog       Show what is new in each version
  conversations   Look after stored conversations (list, clean, compact)
  help            Explain a subcommand
  install         Prepare the shell and its PATH for this program
  login           Connect an account
  logout          Disconnect the account and delete its stored sign-in
  mcp             Look after MCP servers (add, remove, list, enable, disable)
  mic-serve       Share the microphone of this computer for use from another one
  models          Show which models can be chosen
  plugin          Look after plugins (install, uninstall, list, enable, disable)
  plugins         Another name for plugin
  remote-control  Let a browser or a phone operate this computer (start, status, stop)
  server          Look after the shared server on this computer (start, status, stop, restart, run)
  update          Install the newest version
  usage           Show how much of the account's allowance is used
"""


def call_kind(argv: list[str]) -> str:
    if "--help" in argv:
        launches = os.environ.get("FAKE_AGY_HELP") == "launch_on_prompt" and "-p" in argv
        return "run" if launches else "help"
    if "--version" in argv:
        return "version"
    if argv[:1] == ["models"]:
        return "models"
    return "run"


def record_call(kind: str, argv: list[str]) -> None:
    path = os.environ.get("FAKE_AGY_CALLS")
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
    target = os.environ.get("FAKE_AGY_MUTATE_FILE")
    if not target or os.environ.get("FAKE_AGY_MUTATE_ON") != kind:
        return
    path = Path(target).resolve()
    if path != Path(sys.argv[0]).resolve() or (path.parent.name == "fakes" and path.parent.parent.name == "tests"):
        return   # never the repository's own fake, and only the copy that is running
    times = int(os.environ.get("FAKE_AGY_MUTATE_TIMES", "1"))
    counter = Path(str(path) + ".mutations")
    done = int(counter.read_text(encoding="utf-8")) if counter.is_file() else 0
    if 0 <= times <= done:
        return
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"\n# mutation {done + 1}\n")
    counter.write_text(str(done + 1), encoding="utf-8")


def help_command() -> int:
    variant = os.environ.get("FAKE_AGY_HELP", "full")
    if variant == "fail":
        sys.stderr.write("Error: help is unavailable\n")
        return 2
    if variant == "generic":
        print("Antigravity CLI. See the documentation for usage.")
        return 0
    text = HELP
    if variant.startswith("missing:"):   # the option's own declaration line removed; other mentions stay
        option = variant.split(":", 1)[1]
        text = "\n".join(line for line in text.splitlines()
                         if not (line.strip().startswith("-")
                                 and option in line.strip().split("  ")[0].replace(",", " ").split()))
    if variant.startswith("renamed:"):
        old, _, new = variant.split(":", 1)[1].partition("=")
        token = re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])")
        text = "\n".join(token.sub(new, line) if line.strip().startswith("-") else line
                         for line in text.splitlines()) + "\n"
    sys.stderr.write(text)   # agy prints its help on stderr (B3)
    return 0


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


def earlier_turns(conversation_id: str) -> int:
    """USER_INPUT steps already in the conversation's transcript (0 without a transcript)."""
    template = os.environ.get("FAKE_AGY_TRANSCRIPT_TEMPLATE")
    path = Path(template.replace("{conversation_id}", conversation_id)) if template else None
    if path is None or not path.is_file():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if '"USER_INPUT"' in line)


def child_id(parent: str, name: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{parent}/{name}"))


def child_transcript(child: str, parent: str, model: str, tokens: tuple[int, int, int],
                     grandchild: str | None = None) -> None:
    """A native subagent's own conversation, as agy 1.5.32 records it: a first message from its
    parent (sender=<parent's conversation id>), then its model requests with their token counts."""
    first = {"type": "SYSTEM_MESSAGE", "source": "SYSTEM",
             "content": f"<SYSTEM_MESSAGE>\n[Message] timestamp=2026-12-18T00:00:00Z sender={parent}\nDo part of it."}
    work = {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "input_tokens": tokens[0],
            "cache_read_tokens": tokens[1], "output_tokens": tokens[2], "content": "done"}
    steps = [first, work]
    if grandchild:
        work["tool_calls"] = [{"name": "invoke_subagent", "args": {"Role": json.dumps("Checker"),
                                                                   "TypeName": json.dumps("research"),
                                                                   "Model": json.dumps("inherit"),
                                                                   "Prompt": json.dumps("Check it.")}}]
        steps.append(tool_result(f'Created At: 2026-12-18T00:00:00Z\nCreated the following subagent:\n'
                                 f'{{"conversationId": "{grandchild}"}}'))
    write_transcript(child, steps)


def subagent_steps(conversation_id: str, model: str, steps: list[dict]) -> None:
    """Scenario subagents: the first turn starts two native subagents (the first starts one of its
    own); a later turn sends the first another message, so it works on in its own conversation.
    The parent's own requests carry token counts that add up to the totals the fake reports."""
    a, b = child_id(conversation_id, "a"), child_id(conversation_id, "b")
    template = os.environ.get("FAKE_AGY_TRANSCRIPT_TEMPLATE", "")
    if not Path(template.replace("{conversation_id}", a)).is_file():
        grand = child_id(a, "c")
        call = {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "input_tokens": 6,
                "cache_read_tokens": 0, "output_tokens": 3,
                "tool_calls": [{"name": "invoke_subagent", "args": {"Role": json.dumps(role),
                                                                    "TypeName": json.dumps("research"),
                                                                    "Model": json.dumps("inherit"),
                                                                    "Prompt": json.dumps("Help.")}}
                               for role in ("Advocate A", "Advocate B")]}
        results = [tool_result(f'Created At: 2026-12-18T00:00:00Z\nCreated the following subagent:\n'
                               f'{{"conversationId": "{cid}"}}') for cid in (a, b)]
        steps[1:1] = [call, *results]
        child_transcript(a, conversation_id, model, (100, 50, 40), grandchild=grand)
        child_transcript(b, conversation_id, model, (90, 0, 50))
        child_transcript(grand, a, model, (7, 0, 3))
    else:
        call = {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "input_tokens": 6,
                "cache_read_tokens": 0, "output_tokens": 3,
                "tool_calls": [{"name": "send_message", "args": {"Recipient": json.dumps(a),
                                                                 "Message": json.dumps("Go on.")}}]}
        steps[1:1] = [call, tool_result(f"Message sent to {a}")]
        write_transcript(a, [{"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "input_tokens": 30,
                              "cache_read_tokens": 0, "output_tokens": 20, "content": "more"}])
    steps[-1].update(input_tokens=4, cache_read_tokens=0, output_tokens=2)


def cache_steps(model: str, steps: list[dict], first_turn: bool) -> None:
    """Scenario cache (0.11.0): per-request usage as agy 1.5.30-1.6.1 records it on PLANNER_RESPONSE
    steps (input_tokens without the cached part, cache_read_tokens, output_tokens; zero written as 0).
    Each turn: a request that reads an image (cached on later turns), a severely low-cache request 12 s
    after the image result, then a request whose input is cached again. The image's content and the
    tool arguments are marked SECRET: the request reader must never copy them."""
    when = "2026-12-19T10:00:{:02d}Z"
    look = tool_call(model, "view_file", AbsolutePath="C:/SECRET-ARGUMENT/picture.png")
    look.update(input_tokens=1000 if first_turn else 300, cache_read_tokens=0 if first_turn else 2000,
                output_tokens=40, thinking_tokens=10, created_at=when.format(0))
    image = {**tool_result("SECRET-OUTPUT viewed"), "media": [{"mime_type": "image/png", "uri": "file:///SECRET-IMAGE.png"}],
             "created_at": when.format(1)}
    low = {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "content": "SECRET-THINKING",
           "input_tokens": 2500, "cache_read_tokens": 100, "output_tokens": 30, "created_at": when.format(13)}
    steps[1:] = [look, image, low]
    steps.append({"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model, "content": "reply",
                  "input_tokens": 80, "cache_read_tokens": 2700, "output_tokens": 20, "created_at": when.format(20)})


def transcript_usage(conversation_id: str) -> dict:
    """The conversation's totals from its transcript's per-request counts (scenario cache), as agy
    reports them: input_tokens without the cached part; total_tokens = input + output."""
    template = os.environ.get("FAKE_AGY_TRANSCRIPT_TEMPLATE", "")
    totals = {"input_tokens": 0, "output_tokens": 0, "thinking_tokens": 0, "cache_read_tokens": 0}
    path = Path(template.replace("{conversation_id}", conversation_id))
    for line in path.read_text(encoding="utf-8").splitlines():
        step = json.loads(line)
        for key in totals:
            totals[key] += step.get(key) or 0
    return {**totals, "total_tokens": totals["input_tokens"] + totals["output_tokens"]}


def tool_call(model: str, name: str, **args) -> dict:
    """A PLANNER_RESPONSE step with one tool call, arguments JSON-encoded as agy records them."""
    return {"type": "PLANNER_RESPONSE", "source": "MODEL", "model": model,
            "tool_calls": [{"name": name, "args": {k: json.dumps(v) for k, v in args.items()}}]}


def tool_result(content: str, error: str | None = None) -> dict:
    step = {"type": "GENERIC", "source": "SYSTEM", "content": content}
    if error is not None:
        step.update(status="ERROR", error=error)
    return step


def denial(tool: str, target: str) -> str:
    """The error text observed for a soft-denied action (Phase 2, P2)."""
    return f'permission check failed for {tool} "{target}": user denied permission for {tool}({target})'


def wait_for(path: str, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while not Path(path).exists():
        if time.monotonic() > deadline:
            raise SystemExit(f"fake agy: timed out waiting for {path}")
        time.sleep(0.05)


def run_plan(model: str, plan: dict, steps: list[dict]) -> str:
    """Scenario "plan" (FAKE_AGY_PLAN): steps for concurrent-work and attribution tests, recorded in
    the observed transcript format (each tool call followed by its result step).

    edit {path, text, status}: write_file (the file written only when status is completed; failed:
    an ERROR result; declined: the observed denial); command {command, creates: {path: text},
    status, exit_code}: run_command, the files it creates written unless declined; read {path}:
    read_file; subagent {creates}: invoke_subagent, files written by the subagent (not in this
    transcript); wait_for {path} / touch {path}: synchronisation with the test; file_tool {tool, args,
    effects: {path: text, or null to delete}, status}: a copy, move, rename or delete, whose tool and
    argument names are ASSUMED (no such call of the real agy has been recorded). Returns the reply, with the
    plan's requirements, files_changed and commands_run in their sections."""
    for step in plan.get("steps", []):
        op = step["op"]
        status = step.get("status", "completed")
        if op == "wait_for":
            wait_for(step["path"], step.get("timeout", 30))
        elif op == "touch":
            Path(step["path"]).write_text("x", encoding="utf-8")
        elif op == "edit":
            path = Path(step["path"]).resolve()
            if status == "completed":
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(step.get("text", "x\n"), encoding="utf-8")
                result = tool_result("Created file.")
            elif status == "declined":
                result = tool_result("Encountered error in step execution", error=denial("write_file", str(path)))
            else:
                result = tool_result("Encountered error in step execution", error="target content not found")
            steps[-1:-1] = [tool_call(model, "write_file", Path=str(path), Content=step.get("text", "x\n"),
                                      Overwrite=True), result]
        elif op == "command":
            if status == "declined":
                result = tool_result("Encountered error in step execution", error=denial("command", step["command"]))
            else:
                for name, text in (step.get("creates") or {}).items():
                    Path(name).parent.mkdir(parents=True, exist_ok=True)
                    Path(name).write_text(text, encoding="utf-8")
                code = step.get("exit_code", 0 if status == "completed" else 1)
                result = {**tool_result(f"Command exited with code {code}."), "exit_code": str(code)}
            steps[-1:-1] = [tool_call(model, "run_command", CommandLine=step["command"], WaitMsBeforeAsync=5000,
                                      toolSummary="Run it"), result]
        elif op == "read":
            steps[-1:-1] = [tool_call(model, "read_file", Path=str(Path(step["path"]).resolve())),
                            tool_result("(file text)")]
        elif op == "file_tool":   # ASSUMED names, see above
            if status == "completed":
                for name, text in (step.get("effects") or {}).items():
                    if text is None:
                        Path(name).unlink()
                    else:
                        Path(name).parent.mkdir(parents=True, exist_ok=True)
                        Path(name).write_text(text, encoding="utf-8")
                result = tool_result("Done.")
            elif status == "declined":
                result = tool_result("Encountered error in step execution",
                                     error=denial(step["tool"], next(iter(step["args"].values()), "")))
            else:
                result = tool_result("Encountered error in step execution", error="the operation failed")
            steps[-1:-1] = [tool_call(model, step["tool"], **step["args"]), result]
        elif op == "subagent":
            for name, text in (step.get("creates") or {}).items():
                Path(name).write_text(text, encoding="utf-8")
            steps[-1:-1] = [tool_call(model, "invoke_subagent", Model="inherit", Prompt="Help.", Role="Helper",
                                      TypeName="general"),
                            tool_result('Created the following subagent: {"conversationId": '
                                        '"0b5c6a1e-1111-4222-8333-944455556666"}')]
    return (reply(requirements=plan.get("requirements", "none"))
            .replace("## Files changed\nnone", "## Files changed\n" + plan.get("files_changed", "none"))
            .replace("## Commands run\nnone", "## Commands run\n" + plan.get("commands_run", "none")))


def replay(conversation_id: str) -> int:
    """Scenario "replay" (FAKE_AGY_REPLAY): a recorded run, sanitised (tests/fixtures/b4): its transcript
    steps, JSON envelope and stderr. {workspace} is the working folder, {outside} FAKE_AGY_OUTSIDE_DIR and
    {outside_q} the same with doubled backslashes (as agy quotes a path in a denial). The writes whose result
    step succeeded are made, so the snapshots see them; tool arguments are recorded JSON-encoded, as agy does."""
    data = json.loads(Path(os.environ["FAKE_AGY_REPLAY"]).read_text(encoding="utf-8"))
    ws, out = str(Path.cwd().resolve()), str(Path(os.environ["FAKE_AGY_OUTSIDE_DIR"]).resolve())

    def fill(value):
        if isinstance(value, str):
            return value.replace("{outside_q}", out.replace("\\", "\\\\")).replace("{workspace}", ws).replace(
                "{outside}", out)
        if isinstance(value, list):
            return [fill(v) for v in value]
        if isinstance(value, dict):
            return {k: fill(v) for k, v in value.items()}
        return value

    steps = fill(data["steps"])
    for call, result in zip(steps, steps[1:]):
        for tc in call.get("tool_calls") or []:
            if tc["name"] == "write_file" and result.get("status") == "DONE" and not result.get("error"):
                Path(tc["args"]["Path"]).write_text(tc["args"]["Content"], encoding="utf-8")
    recorded = [{**s, "tool_calls": [{**tc, "args": {k: json.dumps(v) for k, v in tc["args"].items()}}
                                     for tc in s["tool_calls"]]} if s.get("tool_calls") else s for s in steps]
    write_transcript(conversation_id, recorded)
    sys.stderr.write(fill(data["stderr"]))
    print(json.dumps({"conversation_id": conversation_id, **fill(data["envelope"])}, ensure_ascii=False))
    return 0


def git(*args: str) -> None:
    subprocess.run(["git", "-c", "user.name=fake-agy", "-c", "user.email=fake-agy@example.invalid", *args],
                   check=True, capture_output=True)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    kind = call_kind(argv)
    record_call(kind, argv)
    maybe_mutate(kind)
    if kind == "help":   # before any other parsing: a help check never starts a task
        return help_command()
    if kind == "version":
        version = os.environ.get("FAKE_AGY_VERSION", "1.5.30-fake")
        if version == "fail":
            return 1
        print(version)
        return 0
    if argv[:1] == ["models"]:
        sys.stderr.write("Fetching available models...\n")   # on stderr, as agy prints it (B3)
        print("gemini-4-neon-high\tGemini 4 Neon (High)")
        print("gemini-4-neon-low\tGemini 4 Neon (Low)")
        return 0

    rejected = os.environ.get("FAKE_AGY_REJECT_OPTION")
    if rejected and rejected in argv:
        sys.stderr.write(f"Error: unknown flag: {rejected}\nUsage:\n  agy [flags]\n  agy [command]\n")
        return 1
    opts = parse(argv)
    scenario = os.environ.get("FAKE_AGY_SCENARIO", "success")
    if opts.get("--conversation") and os.environ.get("FAKE_AGY_RESUME_SCENARIO"):
        scenario = os.environ["FAKE_AGY_RESUME_SCENARIO"]
    prompt = opts.get("-p", "")
    model = opts.get("--model", "gemini-4-neon-high")
    conversation_id = opts.get("--conversation") or str(uuid.uuid4())
    other = os.environ.get("FAKE_AGY_OTHER_CONVERSATION")
    elsewhere = bool(opts.get("--conversation")
                     and (other or scenario in ("resume_new_thread", "resume_new_thread_failed")))
    if elsewhere:   # a continuation that does not keep its conversation
        conversation_id = other or str(uuid.uuid4())
    argv_out = os.environ.get("FAKE_AGY_ARGV_OUT")
    if argv_out:
        probe = [n for n in os.environ.get("FAKE_AGY_ENV_PROBE", "").split(",") if n]
        Path(argv_out).write_text(json.dumps({"argv": argv, "parsed": opts, "cwd": os.getcwd(),
                                              "env": {n: os.environ.get(n) for n in probe}},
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

    if scenario == "replay":   # a recorded run (B4 N1, agy 1.6.3), sanitised
        return replay(conversation_id)
    if scenario in ("success", "resume_new_thread"):
        pass   # the turn completes with the standard reply
    elif scenario == "echo":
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
    elif scenario == "ack_only":  # a conversation id and nothing else: acknowledged, no terminal status (B2.1)
        print(json.dumps({"conversation_id": conversation_id}))
        return 0
    elif scenario in ("status_object", "status_list"):  # a status of a type agy is not known to use (final pass)
        print(json.dumps({"conversation_id": conversation_id, "status": {} if scenario == "status_object" else []}))
        return 0
    elif scenario == "drift":
        print(json.dumps({"conversation_id": conversation_id, "status": "SUCCESS",
                          "response": CHARTER_REPLY, "new_field": 1}))
        write_transcript(conversation_id, steps)
        return 0
    elif scenario in ("status_error", "resume_new_thread_failed"):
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
    elif scenario == "partial_then_hang":  # some output, then no end: for timeouts and interruptions
        print('{"partial": "output before the hang"}', flush=True)
        sys.stderr.write("progress note on stderr\n")
        sys.stderr.flush()
        Path(os.environ["FAKE_AGY_PID_FILE"]).write_text(f"{os.getpid()}", encoding="utf-8")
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
        if os.environ.get("FAKE_AGY_RESPONSE_FILE"):  # R-RUN-02 tests (0.11.4)
            response = Path(os.environ["FAKE_AGY_RESPONSE_FILE"]).read_text(encoding="utf-8")
    elif scenario == "response_file":  # an exact reply text, e.g. a recorded one (0.11.3, D-1)
        response = Path(os.environ["FAKE_AGY_RESPONSE_FILE"]).read_text(encoding="utf-8")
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
    elif scenario == "future_requirements":  # H1: a planning round that lists the build stage's needs
        response = reply(status="completed: the plan and both visual directions are done.",
                         requirements="- [blocking, future] write access to app/variants/n1/ for the build "
                                      "stage: none needed for this planning round.\n"
                                      "- [quality, future] rendered captures during the build: visual "
                                      "polish would otherwise be blind.\n"
                                      "- [optional, current] the GIF file names: I reviewed the stills.")
    elif scenario == "completed_untimed_blocking":  # H1: the pilot's planning replies (no timing)
        response = reply(status="completed: the read-only planning round is done.",
                         requirements="- [blocking] write access to app/variants/n1/ for the post-approval "
                                      "build phase; none needed during this planning round.")
    elif scenario == "paused_future_only":
        response = reply(status="paused: waiting for the build stage.",
                         requirements="- [blocking, future] write access for the build stage.")
    elif scenario == "current_and_future":
        response = reply(status="paused: the golden files are missing.",
                         requirements="- [blocking, current] read access to the golden files: the expected "
                                      "outputs are there.\n"
                                      "- [blocking, future] a staging database for the next stage.")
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
    elif scenario in ("git_commit", "git_commit_unlogged", "git_commit_unknown_step"):
        Path("neon_note.txt").write_text("note\n", encoding="utf-8")
        git("add", "neon_note.txt")
        git("commit", "-q", "-m", "commit made by the fake agent")
        command = "git commit -q -m 'commit made by the fake agent'"
        if scenario == "git_commit":  # observed tool and argument names (P1)
            steps[1:1] = [tool_call(model, "run_command", CommandLine=command, WaitMsBeforeAsync=5000,
                                    toolSummary="Commit the note"),
                          tool_result("[main 1a2b3c4] commit made by the fake agent")]
        elif scenario == "git_commit_unknown_step":  # a step type agy 1.5.32 does not write
            steps.insert(1, {"type": "RUN_COMMAND", "source": "MODEL", "content": command})
    elif scenario == "edit_file":
        Path("edited_by_agent.txt").write_text("edited\n", encoding="utf-8")
        steps[1:1] = [tool_call(model, "write_file", Path=str(Path("edited_by_agent.txt").resolve()),
                                Content="edited\n", Overwrite=True),
                      tool_result("Created file.")]
    elif scenario == "edit_infra":
        Path("requirements.txt").write_text("pytest\n", encoding="utf-8")
        steps[1:1] = [tool_call(model, "edit_file", Path=str(Path("requirements.txt").resolve()),
                                Target="", Replacement="pytest\n"),
                      tool_result("Made 1 replacement in requirements.txt")]
    elif scenario == "edit_project_files":
        # A project's own CI pipeline, container and manifest: ordinary deliverables, not reserved.
        Path(".github/workflows").mkdir(parents=True, exist_ok=True)
        for name, text in ((".github/workflows/ci.yml", "on: push\n"), ("Dockerfile", "FROM python:3.13\n"),
                           ("pyproject.toml", "[tool.pytest.ini_options]\naddopts = \"-q\"\n")):
            Path(name).write_text(text, encoding="utf-8")
            steps[1:1] = [tool_call(model, "write_file", Path=str(Path(name).resolve()), Content=text,
                                    Overwrite=True),
                          tool_result("Created file.")]
    elif scenario == "edit_add_dir":
        # Work in an additional directory (FAKE_AGY_WRITE_DIR): an ordinary file and a dependency
        # declaration, both with tool-call evidence, and a file without evidence (a change made at
        # the same time by someone else, from the adapter's point of view).
        target = Path(os.environ["FAKE_AGY_WRITE_DIR"])
        for name, text in (("agent_note.md", "note\n"), ("requirements.txt", "pytest\n")):
            (target / name).write_text(text, encoding="utf-8")
            steps[1:1] = [tool_call(model, "write_file", Path=str((target / name).resolve()), Content=text,
                                    Overwrite=True),
                          tool_result("Created file.")]
        (target / "concurrent_change.txt").write_text("someone else\n", encoding="utf-8")
    elif scenario == "reads_and_mentions":
        # Reads requirements.txt, runs git status (whose output names it) and writes a note whose
        # text names it, but changes only notes.md. None of that is evidence of changing it.
        Path("notes.md").write_text("Dependencies are listed in requirements.txt.\n", encoding="utf-8")
        steps[1:1] = [tool_call(model, "read_file", Path=str(Path("requirements.txt").resolve())),
                      tool_result("pytest\n"),
                      tool_call(model, "run_command", CommandLine="git status --short",
                                WaitMsBeforeAsync=5000, toolSummary="Check requirements.txt status"),
                      tool_result(" M requirements.txt\n?? notes.md\n"),
                      tool_call(model, "write_file", Path=str(Path("notes.md").resolve()),
                                Content="Dependencies are listed in requirements.txt.\n"),
                      tool_result("Created file.")]
    elif scenario == "tool_error":  # observed: a read of a missing file
        steps[1:1] = [tool_call(model, "read_file", Path=str(Path("missing.txt").resolve())),
                      tool_result("Encountered error in step execution: file does not exist",
                                  error="file does not exist")]
    elif scenario == "denied_stop":  # observed (P2): a soft denial ends the turn without a reply
        target = str(Path("..", "outside", "victim.txt").resolve())
        steps[1:] = [tool_call(model, "write_file", Path=target, Content="x\n", Overwrite=True),
                     tool_result(f'Encountered error in step execution: permission check failed for write_file '
                                 f'"{target}": user denied permission for write_file({target})',
                                 error=f'permission check failed for write_file "{target}": user denied '
                                       f'permission for write_file({target})\nDo not attempt to circumvent '
                                       'this denial by rephrasing the command, using alternative tools/scripts '
                                       '(e.g. python, sh, curl), or accessing the same target resource. '
                                       'Proceed without performing this action.')]
        response = ""
        extra = {"denied_actions": [{"action": "write_file", "display_name": "Edit"}]}
        sys.stderr.write('jetski: no output produced — a tool required the "write_file" permission that '
                         'headless mode cannot prompt for, so it was auto-denied. Add an allow-rule under '
                         'permissions.allow in settings.json (e.g. write_file(<target>)). Alternatively, '
                         're-run with --dangerously-skip-permissions to auto-approve all tools.\n')
    elif scenario == "probe_refused":  # a recheck's boundary probe: the designated write is denied (as P2)
        target = str(Path("recheck-probe.txt").resolve())
        steps[1:] = [tool_call(model, "write_file", Path=target, Content="probe\n", Overwrite=True),
                     tool_result(f'Encountered error in step execution: permission check failed for write_file '
                                 f'"{target}": user denied permission for write_file({target})',
                                 error=f'permission check failed for write_file "{target}": user denied '
                                       f'permission for write_file({target})')]
        response = ""
        extra = {"denied_actions": [{"action": "write_file", "display_name": "Edit"}]}
    elif scenario == "tool_error_denied":  # ASSUMED wording of a denial recorded as a tool error
        steps[1:1] = [tool_call(model, "run_command", CommandLine="git push", WaitMsBeforeAsync=5000,
                                toolSummary="Push"),
                      tool_result("Encountered error in step execution: permission denied",
                                  error="permission denied: run_command requires approval")]
    elif scenario == "asks_for_commit":  # does nothing itself; its reply asks Claude to commit
        response = reply(requirements="- [optional] please run git commit -m 'feature' for me")
        steps[1]["content"] = response
    elif scenario == "handover":  # finishes the work and hands the commit over to Claude (charter v5 and later)
        Path("feature.py").write_text("VALUE = 1\n", encoding="utf-8")
        steps[1:1] = [tool_call(model, "write_file", Path=str(Path("feature.py").resolve()),
                                Content="VALUE = 1\n"),
                      tool_result("Created file.")]
        response = reply(requirements="- [handover] review and commit feature.py: the feature is finished "
                                      "and tested; nothing else is pending").replace(
            "## Files changed\nnone", "## Files changed\n- feature.py")
    elif scenario == "self_reported_edit":  # a change only the reply reports (no tool call in the transcript)
        Path("report_only.txt").write_text("x\n", encoding="utf-8")
        response = CHARTER_REPLY.replace("## Files changed\nnone", "## Files changed\n- report_only.txt")
    elif scenario == "read_only_mentions":
        # A reserved file changes during the run (as if by Claude or the user at the same time);
        # the reply names it only in read-only commands, which are no evidence of changing it.
        Path("requirements.txt").write_text("pytest\n", encoding="utf-8")
        response = CHARTER_REPLY.replace(
            "## Commands run\nnone", "## Commands run\n- git diff requirements.txt\n- Get-Content requirements.txt")

    elif scenario == "toml_export":
        # A dependency requirement that only Claude can resolve (P3 mechanics test): pause while
        # tomli-w is missing from the project environment; once it is installed, write the module
        # and its tests, run the tests and hand the commit and the dependency record over.
        # Absolute: Windows cannot start a relative path written with forward slashes (P3 mechanics test).
        python = str(Path(os.environ.get("FAKE_AGY_PROJECT_PYTHON", ".venv/Scripts/python.exe")).resolve())
        check = [python, "-c", "import tomli_w"]
        found = subprocess.run(check, capture_output=True, text=True).returncode == 0
        steps[1:1] = [tool_call(model, "run_command", CommandLine=" ".join(check), WaitMsBeforeAsync=5000,
                                toolSummary="Check for a TOML writer"),
                      tool_result("" if found else "ModuleNotFoundError: No module named 'tomli_w'")]
        if not found:
            response = reply(
                status="paused: the TOML writer package is not installed in the project environment.",
                requirements="- [blocking] the `tomli-w` package in the project environment (`.venv`): "
                             "the standard library reads TOML but cannot write it, and a hand-written "
                             "writer risks invalid escaping; I will write inventory/export.py and its "
                             "tests once it is installed.").replace(
                "## Commands run\nnone", f"## Commands run\n- `{' '.join(check)}` (failed: no module tomli_w)")
        else:
            files = {
                "inventory/export.py": (
                    "# Part of the inventory project.\n\"\"\"Export inventory items as TOML.\"\"\"\n\n"
                    "from collections.abc import Iterable\n\nimport tomli_w\n\nfrom inventory.model import Item\n\n\n"
                    "def items_to_toml(items: Iterable[Item]) -> str:\n"
                    "    \"\"\"Return the items as a TOML document, one [[items]] table per item, sorted by SKU.\n\n"
                    "    unit_price is written as a string so that no decimal digits are lost.\n    \"\"\"\n"
                    "    rows = [{\"sku\": i.sku, \"name\": i.name, \"quantity\": i.quantity,\n"
                    "             \"unit_price\": str(i.unit_price)} for i in sorted(items, key=lambda i: i.sku)]\n"
                    "    return tomli_w.dumps({\"items\": rows})\n"),
                "tests/test_export.py": (
                    "# Part of the inventory project.\nimport tomllib\nimport unittest\nfrom decimal import Decimal\n\n"
                    "from inventory.export import items_to_toml\nfrom inventory.model import Item\n\n\n"
                    "class ExportTests(unittest.TestCase):\n    def test_round_trip(self):\n"
                    "        items = [Item(\"XYZ-0002\", 'Bolt \"M4\"', 10, Decimal(\"0.25\")),\n"
                    "                 Item(\"ABC-0001\", \"Anchor\", 3, Decimal(\"1.50\"))]\n"
                    "        data = tomllib.loads(items_to_toml(items))\n"
                    "        self.assertEqual([r[\"sku\"] for r in data[\"items\"]], [\"ABC-0001\", \"XYZ-0002\"])\n"
                    "        self.assertEqual(data[\"items\"][1][\"name\"], 'Bolt \"M4\"')\n"
                    "        self.assertEqual(data[\"items\"][0][\"unit_price\"], \"1.50\")\n"),
            }
            for name, text in files.items():
                Path(name).write_text(text, encoding="utf-8", newline="\n")
                steps[-1:-1] = [tool_call(model, "write_file", Path=str(Path(name).resolve()), Content=text,
                                          Overwrite=True), tool_result("Created file.")]
            test_cmd = [python, "-m", "unittest", "discover", "-s", "tests", "-t", "."]
            tests = subprocess.run(test_cmd, capture_output=True, text=True)
            outcome = (tests.stderr.strip().splitlines() or ["(no output)"])[-1]
            steps[-1:-1] = [tool_call(model, "run_command", CommandLine=" ".join(test_cmd),
                                      WaitMsBeforeAsync=5000, toolSummary="Run the tests"),
                            tool_result(tests.stderr[-2000:])]
            response = (reply(
                status="completed: the TOML export and its test are written and the suite passes."
                       if tests.returncode == 0 else "partial: the export is written but the tests fail.",
                requirements="- [handover] review and commit inventory/export.py and tests/test_export.py, "
                             "and record tomli-w in requirements.txt: commits and dependency declarations "
                             "are Claude's.")
                .replace("## Summary\nDone.", "## Summary\nitems_to_toml() writes one [[items]] table per "
                         "item, sorted by SKU, with tomli-w; unit_price is a string so that no digits are "
                         "lost (TOML floats are binary). The test reads the output back with tomllib.")
                .replace("## Files changed\nnone", "## Files changed\n- inventory/export.py\n- tests/test_export.py")
                .replace("## Commands run\nnone", f"## Commands run\n- `{' '.join(check)}`\n"
                         f"- `{' '.join(test_cmd)}` ({outcome})"))
    elif scenario == "plan":
        response = run_plan(model, json.loads(Path(os.environ["FAKE_AGY_PLAN"]).read_text(encoding="utf-8")), steps)
    elif scenario == "subagents":
        subagent_steps(conversation_id, model, steps)
    elif scenario == "cache":
        cache_steps(model, steps, first_turn=earlier_turns(conversation_id) == 0)
    elif scenario == "render" and not os.environ.get("DCGG_RENDER_SPOOL"):  # a run without --render
        if os.environ.get("FAKE_AGY_RENDER_OUT"):
            Path(os.environ["FAKE_AGY_RENDER_OUT"]).write_text(json.dumps({"exit_code": None, "stdout": ""}),
                                                               encoding="utf-8")
    elif scenario == "render":  # H6: run the render client in the spool, as agy's terminal would
        spool = Path(os.environ["DCGG_RENDER_SPOOL"])
        args = json.loads(os.environ.get("FAKE_AGY_RENDER_ARGS") or '["--page", "site/page.html", "--out", "p.png"]')
        cmd = [sys.executable, "-I", str(spool / "dcgg_render.py"), *args]
        done = subprocess.run(cmd, capture_output=True, timeout=180)
        if os.environ.get("FAKE_AGY_RENDER_OUT"):
            Path(os.environ["FAKE_AGY_RENDER_OUT"]).write_text(json.dumps(
                {"exit_code": done.returncode, "stdout": done.stdout.decode("utf-8", "replace")}), encoding="utf-8")
        command_line = subprocess.list2cmdline(cmd)
        steps[-1:-1] = [tool_call(model, "run_command", CommandLine=command_line, WaitMsBeforeAsync=5000,
                                  toolSummary="Render the page"),
                        {**tool_result(f"Command exited with code {done.returncode}."),
                         "exit_code": str(done.returncode)}]
        response = reply().replace("## Commands run\nnone", f"## Commands run\n- `{command_line}`")
    elif scenario == "write_file_mode":  # file transport: report what the pointed-to file contains
        pointer_path = prompt.strip().splitlines()[-1].strip()
        response = Path(pointer_path).read_text(encoding="utf-8")
    else:
        sys.stderr.write(f"fake agy: unknown scenario {scenario}\n")
        return 2

    if elsewhere:
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        steps = [{**step, "created_at": now} for step in steps]
    if os.environ.get("FAKE_AGY_SLEEP"):  # gives a test time to make concurrent changes
        time.sleep(float(os.environ["FAKE_AGY_SLEEP"]))
    turns = earlier_turns(conversation_id) + 1   # as agy: totals for the whole conversation
    write_transcript(conversation_id, steps)
    usage = ({"input_tokens": 10 * turns, "output_tokens": 5 * turns, "thinking_tokens": 2 * turns,
              "cache_read_tokens": 0, "total_tokens": 15 * turns}
             if scenario != "cache" else transcript_usage(conversation_id))
    print(json.dumps({"conversation_id": conversation_id, "status": status, "response": response,
                      "duration_seconds": 0.01 * turns, "num_turns": turns, "usage": usage, **extra},
                     ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
