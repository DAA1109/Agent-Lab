"""Reading the Codex CLI's event stream (`codex exec --json`), as Codex 0.178.0 writes it.

Schema (source: codex-rs/exec/src/exec_events.rs and event_processor_with_jsonl_output.rs at
tag rust-v0.178.0): one JSON object per line, with a "type":
  thread.started {thread_id}; turn.started; turn.completed {usage}; turn.failed {error:
  {message}}; item.started / item.updated / item.completed {item}; error {message}.
An item has an "id" and a "type": agent_message, reasoning, command_execution, file_change,
mcp_tool_call, tool_call, function_call_output, hook_prompt, sub_agent_activity,
collab_tool_call, web_search, todo_list or error.

Only the main thread's events reach the stream. A subagent appears through the main agent's
collaboration calls (collab_tool_call: spawn, wait, close and so on, with the agents' last
reported states) and as sub_agent_activity without its id. A subagent's own actions, model,
reasoning effort and token usage are not in the stream: they are recorded as unavailable here,
never inferred (xagent 0.10.0 reads model, effort and usage from CODEX_HOME instead:
readers/codex_threads.py, recorded in token_accounting.subagents). Times are when xagent received each line (its own clock); the stream itself
carries none.

The schema was read from the source of 0.178.0 and confirmed live in Stage 3
(2026-12-17). Unknown event and item types are counted, not dropped silently.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from ..attribution import COMMAND, FAILED, FILE_EDIT, NOT_RUN, SUCCEEDED, TOOL, UNKNOWN, Action, evidence_text
from ..diagnostics import DENIAL_ERROR_RE, is_read_only_command, refusal_finding, write_refusals
from .base import matched_line


USAGE_FIELDS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
                "reasoning_output_tokens")
ITEM_TYPES = {"agent_message", "reasoning", "command_execution", "file_change", "mcp_tool_call", "tool_call",
              "function_call_output", "hook_prompt", "sub_agent_activity", "collab_tool_call", "web_search",
              "todo_list", "error"}
FINAL_AGENT_STATES = {"completed", "errored", "shutdown", "interrupted", "not_found"}
# The stream's wording for a model the server replaced (event_processor_with_jsonl_output.rs).
REROUTE_RE = re.compile(r"^model rerouted: (?P<from>\S+) -> (?P<to>\S+)(?: \((?P<reason>.*)\))?\s*$", re.S)
# Signs, in a failed command's output, that the sandbox or the file system refused it.
SANDBOX_REFUSAL_RE = re.compile(r"access (?:to the path .{0,200} )?is denied|permission denied|operation not permitted|"
                                r"read-only file system|unauthorizedaccess|\bEACCES\b|\bEPERM\b", re.I)
# A command that never started because the MXC sandbox could not be prepared (D202; SOURCE: sandboxing/src/manager.rs,
# core/src/unified_exec/errors.rs; not seen live). Codex marks it failed or declined, with exit code -1.
SANDBOX_MISSING_RE = re.compile(r"native MXC is unavailable|failed to prepare MXC sandbox")
# A command wrapped in a shell (as Codex runs commands): the inner command is what counts.
_SHELLS = r"(?:powershell|pwsh|cmd|bash|sh|zsh)(?:\.exe)?"
SHELL_WRAPPER_RE = re.compile(
    rf'^\s*(?:"(?:[^"]*[\\/])?{_SHELLS}"|(?:\S*[\\/])?{_SHELLS})'
    r'(?:\s+-(?:NoProfile|NoLogo|NonInteractive|ExecutionPolicy\s+\S+|l|login))*'
    r'\s+(?:-Command|-c|-lc|/c)\s+(?P<inner>.+)$', re.I | re.S)
# Codex's own log lines on stderr (tracing's format: an optional UTC time, the level, a codex_ module path, the
# message), as Codex 0.178.0 wrote them in B4 (C1). Only lines of this shape are interpreted: the prompt goes
# to stdin and the reply to the stream, so neither reaches stderr, and other text is never evidence (R-RUN-03).
LOG_LINE_RE = re.compile(r"^(?:\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z\s+)?(?:ERROR|WARN)\s+"
                         r"(?P<module>codex_[a-z0-9_]+(?:::[a-z0-9_]+)*):\s+(?P<message>.*)$")
# The native refusal of a file change in exec mode: Codex cannot ask for the approval it needs, and names the
# thread. (An unavailable approval mechanism, not a person declining.)
FILE_APPROVAL_RE = re.compile(r'^request failed with client error: JSONRPCErrorError \{.*\bmessage: "file change '
                              r'approval is not supported in exec mode for thread `(?P<thread>[^`\s]+)`"')
# The tool router's line after such a refusal; it does not say which approval failed: never evidence alone.
APPROVAL_FAILED_RE = re.compile(r"^error=approval request failed\s*$")
# An ordinary patch that failed verification before anything was applied (no file_change item is opened).
PATCH_VERIFICATION_RE = re.compile(r"^error=apply_patch verification failed:\s*(?P<detail>.+)$")
MAX_SAMPLES = 5
MAX_LISTED = 50
MAX_STATES = 20
TEXT_LIMIT = 300


def _text(value: Any, limit: int = TEXT_LIMIT) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + "..."


def inner_command(command: str) -> str:
    match = SHELL_WRAPPER_RE.match(command or "")
    if not match:
        return command
    inner = match.group("inner").strip()
    if len(inner) >= 2 and inner[0] == inner[-1] and inner[0] in "\"'":
        inner = inner[1:-1]
    return inner


def sandbox_missing(item: dict) -> str | None:
    """Codex's own words, if it did not start this command because it had no MXC sandbox for it. The exit code tells it
    from a command that ran and printed such words."""
    if item.get("status") not in ("failed", "declined") or item.get("exit_code") not in (None, -1):
        return None
    output = str(item.get("aggregated_output") or "")
    match = SANDBOX_MISSING_RE.search(output)
    return matched_line(output, match) if match else None


def parse_lines(text: str, line_times: list[str]) -> tuple[list[tuple[int, str | None, dict]], int, list[str]]:
    """The stream's events as (line number, arrival time, event), the number of lines that
    are not events, and samples of them. Lines are split at "\\n" only: JSON strings may
    hold other characters that str.splitlines() would treat as line breaks."""
    events, unparsed, samples = [], 0, []
    for number, line in enumerate(text.split("\n"), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            event = json.loads(stripped)
        except ValueError:
            event = None
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            unparsed += 1
            if len(samples) < MAX_SAMPLES:
                samples.append(_text(stripped, 200))
            continue
        events.append((number, line_times[number - 1] if number - 1 < len(line_times) else None, event))
    return events, unparsed, samples


class StreamReading:
    """Everything xagent takes from one run's event stream."""

    def __init__(self) -> None:
        self.events = 0
        self.by_type: Counter = Counter()
        self.items_by_type: Counter = Counter()
        self.unknown_types: Counter = Counter()
        self.thread_ids: list[str] = []
        self.turns: list[dict] = []
        self.top_errors: list[str] = []
        self.items: dict[str, dict] = {}         # id -> {"item", "first_at", "last_at", "done", "turn"}
        self.subagents: dict[str, dict] = {}
        self.activity: Counter = Counter()
        self.todo: list | None = None

    # -- the event loop ---------------------------------------------------------------

    def turn(self, at: str | None) -> dict:
        if not self.turns:   # events before any turn.started: keep them in an implicit turn
            self.turns.append({"status": "incomplete", "started_at": at, "ended_at": None, "usage": None,
                               "error": None, "messages": [], "implicit": True})
        return self.turns[-1]

    def add(self, at: str | None, event: dict) -> None:
        kind = event["type"]
        self.events += 1
        self.by_type[kind] += 1
        if kind == "thread.started":
            thread_id = event.get("thread_id")
            if isinstance(thread_id, str) and thread_id not in self.thread_ids:
                self.thread_ids.append(thread_id)
        elif kind == "turn.started":
            self.turns.append({"status": "incomplete", "started_at": at, "ended_at": None, "usage": None,
                               "error": None, "messages": []})
        elif kind == "turn.completed":
            turn = self.turn(at)
            turn.update(status="completed", ended_at=at,
                        usage=event.get("usage") if isinstance(event.get("usage"), dict) else None)
        elif kind == "turn.failed":
            error = event.get("error")
            message = error.get("message") if isinstance(error, dict) else None
            self.turn(at).update(status="failed", ended_at=at, error=_text(message or "turn failed", 2000))
        elif kind in ("item.started", "item.updated", "item.completed"):
            self.add_item(at, event.get("item"), done=kind == "item.completed")
        elif kind == "error":
            self.top_errors.append(_text(event.get("message") or "(no message)", 2000))
        else:
            self.unknown_types[kind] += 1

    def add_item(self, at: str | None, item: Any, done: bool) -> None:
        if not isinstance(item, dict):
            self.unknown_types["item without an object"] += 1
            return
        item_id, item_type = str(item.get("id")), str(item.get("type"))
        entry = self.items.get(item_id)
        if entry is None:
            entry = self.items[item_id] = {"first_at": at, "done": False, "turn": len(self.turns) - 1}
            self.items_by_type[item_type] += 1
            if item_type not in ITEM_TYPES:
                self.unknown_types[f"item {item_type}"] += 1
        entry.update(item=item, last_at=at, done=entry["done"] or done)
        if item_type == "collab_tool_call":
            self.collab(at, item)
        elif done and item_type == "agent_message" and isinstance(item.get("text"), str):
            self.turn(at)["messages"].append(item["text"])
        elif done and item_type == "sub_agent_activity":
            self.activity[str(item.get("kind"))] += 1
        elif item_type == "todo_list" and isinstance(item.get("items"), list):
            self.todo = item["items"]

    def collab(self, at: str | None, item: dict) -> None:
        """Subagents as the main agent's collaboration calls show them."""
        tool, sender = item.get("tool"), item.get("sender_thread_id")
        receivers = [r for r in item.get("receiver_thread_ids") or [] if isinstance(r, str)]
        for thread_id in receivers:
            agent = self.subagents.get(thread_id)
            if agent is None and tool == "spawn_agent":
                agent = self.subagents[thread_id] = {
                    "thread_id": thread_id, "parent_thread_id": sender, "first_seen_at": at,
                    "spawn_prompt": _text(item["prompt"]) if isinstance(item.get("prompt"), str) else None,
                    "states": [], "calls": Counter()}
            if agent is not None:
                agent["last_seen_at"] = at
                if item.get("status") != "in_progress":
                    agent["calls"][str(tool)] += 1
        states = item.get("agents_states")
        if isinstance(states, dict):
            for thread_id, state in states.items():
                if not isinstance(state, dict):
                    continue
                agent = self.subagents.setdefault(thread_id, {
                    "thread_id": thread_id, "parent_thread_id": None, "first_seen_at": at, "spawn_prompt": None,
                    "states": [], "calls": Counter(),
                    "note": "first seen in a collaboration call's states, not in a spawn"})
                agent["last_seen_at"] = at
                status = str(state.get("status"))
                if not agent["states"] or agent["states"][-1]["status"] != status:
                    agent["states"].append({"status": status, "at": at, "via": str(tool)})
                    del agent["states"][:-MAX_STATES]
                if state.get("message"):
                    agent["last_message"] = _text(state["message"])

    # -- conclusions ------------------------------------------------------------------

    def status(self) -> tuple[str | None, str]:
        """(normalised status, the stream's own last turn event)."""
        if self.turns:
            last = self.turns[-1]
            return ({"completed": "SUCCESS", "failed": "FAILED"}.get(last["status"], "INTERRUPTED"),
                    {"completed": "turn.completed", "failed": "turn.failed"}.get(last["status"], "no turn end"))
        if self.top_errors:
            return "FAILED", "error before any turn"
        return "INTERRUPTED", "no turn"

    def usage(self) -> tuple[dict | None, list[str]]:
        """The thread's usage so far: the last completed turn's figures.

        codex exec reports usage cumulatively over the thread (Stage 3, L4: a resumed turn
        reported the totals of every turn of the thread, not its own), so the latest
        turn.completed holds the totals and earlier ones must not be added to it. The runner
        subtracts the totals recorded after the conversation's previous run.
        """
        reported = [t["usage"] for t in self.turns if t["status"] == "completed" and t["usage"]]
        warnings = []
        missing = sum(1 for t in self.turns if t["status"] != "completed")
        if missing and reported:
            warnings.append(f"token usage is missing for {missing} turn(s) that did not complete")
        if not reported:
            return None, warnings
        total = {k: int(reported[-1].get(k) or 0) for k in USAGE_FIELDS}
        total["total_tokens"] = total["input_tokens"] + total["output_tokens"]
        total["turns_counted"] = len(reported)
        total["basis"] = ("the last turn.completed usage of the run: codex exec reports the thread's cumulative "
                          "totals, main thread only; total_tokens = input_tokens + output_tokens, computed by "
                          "xagent")
        return total, warnings

    def actions(self, final_ok: bool) -> dict:
        """Commands, file changes and other tool calls: the agent's actions with their outcomes
        (evidence for change attribution), refusals and errors.

        A completed file_change names the exact files it changed (absolute paths, live in the
        DCGG LP pilot) and is the reliable evidence. A command item carries no working directory:
        commands run in the workspace (-C), unless the command itself changes directory."""
        acts: list[Action] = []
        limitations, declined, tool_errors = [], [], []
        commands = Counter()
        file_changes: Counter = Counter()
        changed_paths: list[str] = []
        tools: Counter = Counter()
        searches, queries, mcp = 0, [], 0
        unfinished = []
        no_sandbox: list[tuple[str, str]] = []   # (command, Codex's words)
        for item_id, entry in self.items.items():
            item, kind = entry["item"], str(entry["item"].get("type"))
            status = item.get("status")
            if kind == "command_execution":
                command = str(item.get("command") or "")
                inner = inner_command(command)
                missing = sandbox_missing(item)
                if missing:   # no action of the agent, so that a recheck's probe never takes it for a refused write
                    commands["not_started"] += 1
                    no_sandbox.append((_text(inner, 200), missing))
                    continue
                commands["run" if status != "declined" else "declined"] += 1
                if not is_read_only_command(inner):
                    exit_code = item.get("exit_code")
                    result = (NOT_RUN if status == "declined" else FAILED if status == "failed"
                              else (SUCCEEDED if exit_code in (0, None) else FAILED) if status == "completed"
                              else UNKNOWN)
                    acts.append(Action(COMMAND, result, tool="command_execution", command=inner, ref=item_id,
                                       pairing="id"))
                    if result == SUCCEEDED:
                        # A shell that runs on after a failed step exits with the last step's code (H7).
                        refused = write_refusals(str(item.get("aggregated_output") or ""))
                        if refused:
                            limitations.append(refusal_finding(refused, inner, exit_code, item_id))
                if status == "declined":
                    declined.append(f"command: {_text(inner, 200)}")
                    limitations.append({"kind": "permission", "basis": "event_stream",
                                        "detail": "Codex declined a command (approval requests are refused in "
                                                  f"exec mode): {_text(inner, 200)}",
                                        "evidence": _text(item.get("aggregated_output") or "", 200)})
                    continue
                if status == "failed":
                    commands["failed"] += 1
                    output = str(item.get("aggregated_output") or "")
                    if SANDBOX_REFUSAL_RE.search(output[-4000:]):
                        limitations.append({"kind": "permission", "basis": "event_stream",
                                            "detail": "a command failed with a sign of a sandbox or permission "
                                                      f"refusal (exit code {item.get('exit_code')}): "
                                                      f"{_text(inner, 200)}",
                                            "evidence": _text(output[-400:], 300)})
                    else:
                        tool_errors.append(f"command failed (exit code {item.get('exit_code')}): {_text(inner, 150)}")
            elif kind == "file_change":
                changes = [c for c in item.get("changes") or [] if isinstance(c, dict)]
                file_changes[str(status)] += 1
                result = {"completed": SUCCEEDED, "failed": FAILED, "declined": NOT_RUN}.get(str(status), UNKNOWN)
                for change in changes:
                    if isinstance(change.get("path"), str):
                        acts.append(Action(FILE_EDIT, result, tool=f"file_change {change.get('kind')}",
                                           paths=[change["path"]], ref=item_id, pairing="id"))
                if status == "completed":
                    for change in changes:
                        if len(changed_paths) < MAX_LISTED:
                            changed_paths.append(str(change.get("path")))
                elif status == "failed":
                    paths = ", ".join(str(c.get("path")) for c in changes[:10])
                    limitations.append({"kind": "change_failed", "basis": "event_stream",
                                        "detail": "a file change was not applied (Codex reports a refused change "
                                                  f"and a patch that failed in the same way): {paths}"})
            elif kind == "mcp_tool_call":
                mcp += 1
                name = f"{item.get('server')}/{item.get('tool')}"
                if status == "completed":
                    arguments = item.get("arguments")
                    named = [v for v in (arguments.values() if isinstance(arguments, dict) else [])
                             if isinstance(v, str)][:20]
                    acts.append(Action(TOOL, SUCCEEDED, tool=f"mcp_tool_call {name}", paths=named, ref=item_id,
                                       pairing="id"))
                elif status == "failed":
                    message = str((item.get("error") or {}).get("message") or "")
                    if DENIAL_ERROR_RE.search(message):
                        limitations.append({"kind": "permission", "basis": "event_stream",
                                            "detail": f"an MCP tool call was refused: {name}: {_text(message, 200)}"})
                    else:
                        tool_errors.append(f"MCP tool call failed: {name}: {_text(message, 150)}")
            elif kind == "web_search":
                searches += 1
                if len(queries) < MAX_SAMPLES:
                    queries.append(_text(item.get("query") or "", 150))
            elif kind == "tool_call":
                tools[str(item.get("tool"))] += 1
            if not entry["done"] and kind in ("command_execution", "file_change", "mcp_tool_call", "tool_call",
                                               "web_search", "collab_tool_call"):
                unfinished.append(f"{kind} {item_id}")
        if no_sandbox:
            limitations.append({
                "kind": "sandbox_unavailable", "basis": "event_stream",
                "detail": (f"Codex did not start {len(no_sandbox)} command(s) because it could not use the MXC sandbox, "
                           "which xagent asks for in every run. They were not run in another sandbox or without one. "
                           f"First command: {no_sandbox[0][0]}"),
                "evidence": no_sandbox[0][1]})
        if final_ok and unfinished:
            limitations.append({"kind": "step_incomplete", "basis": "event_stream",
                                "detail": f"{len(unfinished)} tool action(s) started but did not finish although "
                                          f"the turn completed: {', '.join(unfinished[:10])}"})
        summary = {
            "commands": dict(commands), "file_changes": {**dict(file_changes), "paths": changed_paths},
            "web_searches": searches, "web_search_queries": queries, "mcp_tool_calls": mcp,
            "other_tool_calls": dict(tools),
        }
        if tool_errors:
            summary["tool_errors"] = len(tool_errors)
            summary["tool_error_samples"] = tool_errors[:MAX_SAMPLES]
        if unfinished:
            summary["unfinished_actions"] = len(unfinished)
        return {"actions": acts, "evidence": evidence_text(acts), "limitations": limitations, "declined": declined,
                "summary": summary}

    def error_items(self) -> tuple[list[dict], list[str], list[str]]:
        """(reroutes, warnings, other non-fatal errors) from the stream's error items."""
        reroutes, warnings, errors = [], [], []
        for entry in self.items.values():
            item = entry["item"]
            if item.get("type") != "error":
                continue
            message = str(item.get("message") or "")
            match = REROUTE_RE.match(message)
            if match:
                reroutes.append({"from": match.group("from"), "to": match.group("to"),
                                 "reason": match.group("reason"), "at": entry["first_at"]})
            elif item.get("severity") == "warning":
                warnings.append(_text(message, 500))
            else:
                errors.append(_text(message, 500))
        return reroutes, warnings, errors

    def subagent_records(self) -> list[dict]:
        out = []
        for agent in self.subagents.values():
            states = agent["states"]
            record = {
                "thread_id": agent["thread_id"], "parent_thread_id": agent["parent_thread_id"],
                "first_seen_at": agent["first_seen_at"], "last_seen_at": agent.get("last_seen_at"),
                "spawn_prompt": agent["spawn_prompt"], "states": states,
                "last_status": states[-1]["status"] if states else None,
                "last_status_final": bool(states) and states[-1]["status"] in FINAL_AGENT_STATES,
                "last_message": agent.get("last_message"), "calls": dict(agent["calls"]),
                "model": None, "reasoning_effort": None, "usage": None,
                "unavailable": ["model", "reasoning_effort", "usage", "own actions"],
            }
            if agent.get("note"):
                record["note"] = agent["note"]
            out.append(record)
        return out


def read_logs(lines: list[str], thread_id: str | None) -> list[tuple[str, str, str]]:
    """Codex's stderr lines in order, each as (kind, line, detail): file_approval (the native refusal of a file
    change, naming this run's thread), approval_failed, patch (an apply_patch verification failure; detail: its
    message) or other (anything else, including a refusal naming another thread)."""
    out = []
    for line in lines:
        logged = LOG_LINE_RE.match(line.strip())
        message = logged.group("message") if logged else ""
        refusal = FILE_APPROVAL_RE.match(message) if logged else None
        patch = PATCH_VERIFICATION_RE.match(message) if logged else None
        if refusal and thread_id and refusal.group("thread") == thread_id:
            out.append(("file_approval", line, ""))
        elif logged and APPROVAL_FAILED_RE.match(message):
            out.append(("approval_failed", line, ""))
        elif patch:
            out.append(("patch", line, patch.group("detail").strip()))
        else:
            out.append(("other", line, ""))
    return out


def read_stream(text: str, line_times: list[str]) -> tuple[StreamReading, int, list[str]]:
    events, unparsed, samples = parse_lines(text, line_times)
    reading = StreamReading()
    for _, at, event in events:
        reading.add(at, event)
    return reading, unparsed, samples
