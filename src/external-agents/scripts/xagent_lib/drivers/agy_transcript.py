"""The Antigravity CLI's conversation transcript: denied or unfinished steps, the model
used, and the agent's actions with their outcomes (evidence for change attribution).

Format observed with agy 1.5.32: one JSON object per step; the agent's actions are the
tool_calls of PLANNER_RESPONSE steps, with every argument value JSON-encoded as a string;
tool results are the GENERIC steps that follow, with status DONE, RUNNING (a command left
running in the background) or ERROR with an "error" field ("file does not exist", or
"permission check failed ...: user denied permission" for a refused action). A file tool's
Path is absolute. run_command has no working-directory argument: commands run in the workspace.
Native subagents (invoke_subagent) work in conversations of their own, whose steps are not in
this transcript.

Tool calls carry no identifier, and results do not name the call they answer (checked in
transcript.jsonl and transcript_full.jsonl of the 15 conversations xagent's records reference:
373 calls). Results are tied to calls by order: one GENERIC step per call, in the calls' order,
numbered directly after the call step (so in all 148 call steps of those conversations). Some
results also identify their call: an edit_file result names the file it edited, a denial names
its target, and only a command's result has an exit_code. pair_results checks every step before
trusting the order, and a result that cannot be tied to its call reliably leaves the call's
outcome unknown, so it can never confirm that the agent changed a file.
"""

from __future__ import annotations

import datetime as _dt
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ..attribution import (COMMAND, FAILED, FILE_EDIT, NOT_RUN, RECORD, SUCCEEDED, TOOL, UNKNOWN, Action,
                           action_counts, evidence_text)
from ..diagnostics import DENIAL_ERROR_RE, is_read_only_command, refusal_finding, write_refusals


OK_STEP_STATUSES = {"DONE"}
MAX_EVIDENCE_CHARS = 2_000_000
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)
MAX_TOOL_ERROR_SAMPLES = 5

# Step types not listed here are kept whole as evidence (as text), in case a later agy version
# records actions differently.
KNOWN_STEP_TYPES = {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC", "SYSTEM_MESSAGE"}
# Tools that only read: no evidence that the agent changed anything.
READ_ONLY_TOOL_RE = re.compile(r"^(?:read|view|list|grep|find|search|get|fetch|open)(?:_|$)", re.I)
# agy's own task-list and background-task tools: they change no project file.
INTERNAL_TOOLS = {"update_steps", "manage_task"}
SUBAGENT_TOOL = "invoke_subagent"
SUBAGENT_ID_RE = re.compile(r'"conversationId"\s*:\s*"([A-Za-z0-9-]{8,100})"')
# Tools that modify the files their path arguments name (observed: write_file, edit_file).
FILE_TOOL_RE = re.compile(r"^(?:write|edit|create|delete|remove|move|rename|copy|replace|append|insert|patch|"
                          r"apply)(?:_|$)", re.I)
PATH_ARG_RE = re.compile(r"^(?:path|paths|file|files|file_?path|target_?file|absolute_?path|new_?path|old_?path|"
                         r"(?:destination|dest|source|src)(?:_?path)?)$", re.I)
# A copy only reads its source and a move takes it away; both write their destination (transfer_paths,
# R-GOV-07). Tool and argument names ASSUMED: no copy or move by a file tool of the real agy is recorded.
TRANSFER_TOOL_RE = re.compile(r"^(copy|move)(?:_|$)", re.I)
SOURCE_ARG_RE = re.compile(r"^(?:(?:source|src)(?:_?path)?|old_?path)$", re.I)
DESTINATION_ARG_RE = re.compile(r"^(?:(?:destination|dest)(?:_?path)?|new_?path)$", re.I)
CWD_ARG_RE = re.compile(r"^(?:cwd|working_?dir(?:ectory)?)$", re.I)
# Arguments that carry file text rather than a path or a command (write_file Content,
# edit_file Target, Replacement and Edits, ArtifactMetadata). File text often names other files.
CONTENT_ARG_RE = re.compile(r"content|metadata|replacement|instruction|summary|description|edits|^target$|^steps$",
                            re.I)
_COMMAND_ARG_RE = re.compile(r"^(?:commandline|command|cmd)$", re.I)
# run_command's request to run outside the terminal sandbox (agy hooks documentation; observed in every
# run_command call of agy 1.5.32-1.6.0 as "BypassSandbox": "false"). Whether agy then ran the command
# inside or outside the sandbox is not recorded: only the request and the call's result are.
BYPASS_ARG = "BypassSandbox"
MAX_BYPASS_LISTED = 20
SANDBOX_BASIS = ("run_command arguments in agy's transcript: a command without BypassSandbox was meant for the "
                 "terminal sandbox, but agy does not record where a command actually ran (unverified); with "
                 "BypassSandbox the outcome is the call's result: executed (it ran, outside the sandbox unless agy "
                 "refused the bypass silently), denied, started (still running in the background), or unknown "
                 "(no result tied to the call)")


def _is_true(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.strip().lower() == "true")


def bypass_outcome(result: dict | None) -> str:
    """What became of a request to run a command outside agy's terminal sandbox."""
    if result is None:
        return "unknown"
    state = outcome(result, True)
    if state == NOT_RUN:
        return "denied"
    if state in (SUCCEEDED, FAILED):
        return "executed"
    return "started"


def command_checks(item: dict, results: list[dict | None] | None, ref: str) -> tuple[list[dict], list[dict], int]:
    """(refused writes shown by commands that exited normally, requests to run outside the sandbox,
    number of commands) for one PLANNER_RESPONSE step whose results are tied to its calls (pair_results:
    an entry is None where the result cannot be tied reliably, and is then not read)."""
    refusals, bypass, commands = [], [], 0
    calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
    for n, call in enumerate(calls):
        decoded = _decoded_args(call)
        command = next((v for k, v in decoded.items() if _COMMAND_ARG_RE.match(k) and isinstance(v, str)), None)
        if command is None:
            continue
        commands += 1
        result = results[n] if results is not None and n < len(results) else None
        cref = f"{ref}, call {n + 1}" if len(calls) > 1 else ref
        if _is_true(decoded.get(BYPASS_ARG)):
            bypass.append({"ref": cref, "command": command[:200], "outcome": bypass_outcome(result),
                           "exit_code": (result or {}).get("exit_code")})
        if result is not None and outcome(result, True) == SUCCEEDED and not is_read_only_command(command):
            found = write_refusals(str(result.get("content") or ""))
            if found:
                refusals.append(refusal_finding(found, command, result.get("exit_code"), cref))
    return refusals, bypass, commands


def _decode_arg(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def outcome(result: dict | None, command: bool) -> str:
    """The outcome of a tool call from its result step (None: no result recorded)."""
    if result is None:
        return UNKNOWN
    status = str(result.get("status") or "")
    error = str(result.get("error") or "")
    if status == "DONE" and not error:
        if command:
            code = str(result.get("exit_code") or "").strip()
            return SUCCEEDED if code in ("", "0") else FAILED   # it ran; a script may still have written
        return SUCCEEDED
    if DENY_STATUS_RE.search(status) or DENIAL_ERROR_RE.search(error):
        return NOT_RUN
    if not error and status in ("RUNNING", "PENDING", ""):
        return UNKNOWN
    return FAILED


def _decoded_args(call: dict) -> dict[str, Any]:
    args = call.get("args")
    args = args if isinstance(args, dict) else {"args": args}
    return {str(k): _decode_arg(v) for k, v in args.items()}


def _call_paths(call: dict) -> list[str]:
    return [p for k, v in _decoded_args(call).items() if PATH_ARG_RE.match(k) for p in _strings(v)]


def _is_command_call(call: dict) -> bool:
    return any(_COMMAND_ARG_RE.match(k) and isinstance(v, str) for k, v in _decoded_args(call).items())


def _norm_path(text: str) -> str:
    return text.replace("\\", "/").lower().strip()


def _names_path(text: str, path: str) -> bool:
    """Whether text names path (as a whole path: not as the start of a longer name; a full stop
    may end a sentence after it)."""
    target = _norm_path(path)
    if not target:
        return False

    def name_char(c: str) -> bool:
        return bool(c) and (c.isalnum() or c in "._-")

    start = text.find(target)
    while start != -1:
        end = start + len(target)
        after, then = text[end:end + 1], text[end + 1:end + 2]
        if not name_char(after) or (after == "." and not name_char(then)):
            return True
        start = text.find(target, start + 1)
    return False


def transfer_paths(name: str, decoded: dict[str, Any]) -> tuple[list[str], list[str], str | None]:
    """What a copy or a move changes: a copy its destination, a move its source as well. Returns (the paths it
    certainly changes, those it may have changed, which end its arguments do not name reliably, or None). An end is
    named reliably under a name xagent knows for it, once or with one value; a move's only other path is its source."""
    copy = name.lower().startswith("copy")
    given = {k: _strings(v) for k, v in decoded.items() if _strings(v)}
    ends = {"destination": [p for k, p in given.items() if DESTINATION_ARG_RE.match(k)]}
    if not copy:
        others = [p for k, p in given.items() if PATH_ARG_RE.match(k) and not DESTINATION_ARG_RE.match(k)]
        ends = {"source": [p for k, p in given.items() if SOURCE_ARG_RE.match(k)] or others, **ends}
    known = {end: named[0] for end, named in ends.items() if len({tuple(map(_norm_path, p)) for p in named}) == 1}
    certain = [p for paths in known.values() for p in paths]
    maybe = [p for k, paths in given.items() if not (copy and SOURCE_ARG_RE.match(k))
             and (k.lower() == "target" or not CONTENT_ARG_RE.search(k)) for p in paths if p not in certain]
    return certain, maybe, " and ".join(end for end in ends if end not in known) or None


def pair_results(item: dict, results: list[dict]) -> tuple[list[dict | None], list[str], str | None]:
    """Tie each tool call of a PLANNER_RESPONSE step to its result step, without identifiers.

    Returns (the result of each call, or None where it cannot be tied reliably; how each was tied;
    why the step's results could not be tied at all, if so).

    The step's results are used only when there is exactly one result per call, they are numbered
    directly after the call step, and none contradicts its call: an exit_code on the result of a
    call that is not a command, or a file tool's result that names another call's path and not its
    own. Otherwise every call's outcome stays unknown ("unpaired").

    A single call is tied to its single result ("single", or "path" if the result names it). In a
    step of several calls, the results with an exit_code can belong only to commands; the others
    could, as far as agy's records show, be exchanged among the remaining calls. Their outcomes
    are used only where no such exchange could change which call succeeded:
    - if they all have the same outcome, every call keeps its result ("order", or "path");
    - otherwise a file tool's result is kept if it names that call's path and no other call's, no
      other result names that path, and the step has no calls but file tools and commands whose
      results have an exit_code (results whose text can name any path: file text, command output,
      a task or subagent description, cannot then stand in for a file tool's result): "path". The
      remaining results are kept ("order") if they all have the same outcome; if not, those calls'
      outcomes stay unknown ("ambiguous").
    """
    calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
    n = len(calls)
    unpaired: tuple[list[dict | None], list[str]] = ([None] * n, ["unpaired"] * n)
    if len(results) != n:
        return (*unpaired, f"{len(results)} result step(s) for {n} tool call(s)")
    first = item.get("step_index")
    numbers = [r.get("step_index") for r in results]
    if isinstance(first, int) and all(isinstance(x, int) for x in numbers) \
            and numbers != list(range(first + 1, first + 1 + n)):
        return (*unpaired, "the result steps are not numbered directly after the call step")
    paths = [{_norm_path(p) for p in _call_paths(c)} - {""} for c in calls]
    commands = [_is_command_call(c) for c in calls]
    file_tools = [bool(FILE_TOOL_RE.match(str(c.get("name") or ""))) and not commands[k] for k, c in enumerate(calls)]
    texts = [_norm_path(f"{r.get('content') or ''}\n{r.get('error') or ''}") for r in results]

    def names(k: int, path_set: set[str]) -> bool:
        return any(_names_path(texts[k], p) for p in path_set)

    own = [names(k, paths[k]) for k in range(n)]
    others = [names(k, set().union(*(paths[j] for j in range(n) if j != k)) - paths[k]) for k in range(n)]
    for k in range(n):
        if ("exit_code" in results[k] and not commands[k]) or (file_tools[k] and others[k] and not own[k]):
            return (*unpaired, f"result {k + 1} does not match its tool call (by its kind or the path it names)")
    if n == 1:
        return list(results), ["path" if own[0] else "single"], None
    paired: list[dict | None] = list(results)
    basis = ["path" if own[k] else "order" for k in range(n)]
    exchangeable = [k for k in range(n) if "exit_code" not in results[k]]

    def same_outcome(ks: list[int]) -> bool:
        return len({outcome(results[k], commands[k]) for k in ks}) <= 1

    if same_outcome(exchangeable):
        return paired, basis, None
    structured = all(file_tools[k] or (commands[k] and "exit_code" in results[k]) for k in range(n))
    named = [k for k in exchangeable
             if structured and file_tools[k] and own[k] and not others[k]
             and not any(names(j, paths[k]) for j in range(n) if j != k)]
    rest = [k for k in exchangeable if k not in named]
    for k in named:
        basis[k] = "path"
    if not same_outcome(rest):
        for k in rest:
            basis[k], paired[k] = "ambiguous", None
    else:
        for k in rest:
            basis[k] = "order"
    return paired, basis, None


def tool_call_actions(item: dict, results: list[dict | None] | None, ref: str,
                      pairing: list[str] | None = None) -> tuple[list[Action], list[dict]]:
    """The state-changing actions of one PLANNER_RESPONSE step and the subagents it started.

    results are its result steps, one per call in the calls' order (an entry, or all of them,
    None when a result cannot be tied to its call: the outcome is then unknown); pairing says how
    each was tied (pair_results). Read-only tools, read-only commands and agy's internal tools are
    left out; file text is never read as a path."""
    actions: list[Action] = []
    subagents: list[dict] = []
    calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
    for n, call in enumerate(calls):
        name = str(call.get("name") or "")
        decoded = _decoded_args(call)
        result = results[n] if results is not None and n < len(results) else None
        how = pairing[n] if pairing is not None and n < len(pairing) else None
        cref = f"{ref}, call {n + 1}" if len(calls) > 1 else ref
        if name == SUBAGENT_TOOL:
            found = SUBAGENT_ID_RE.search(str((result or {}).get("content") or ""))
            subagents.append({"conversation_id": found.group(1) if found else None, "role": decoded.get("Role"),
                              "type": decoded.get("TypeName"), "ref": cref})
            continue
        if READ_ONLY_TOOL_RE.match(name) or name in INTERNAL_TOOLS:
            continue
        cwd = next((v for k, v in decoded.items() if CWD_ARG_RE.match(k) and isinstance(v, str)), None)
        command = next((v for k, v in decoded.items() if _COMMAND_ARG_RE.match(k)), None)
        if isinstance(command, str):
            if not is_read_only_command(command):
                actions.append(Action(COMMAND, outcome(result, True), tool=name, command=command, cwd=cwd, ref=cref,
                                      pairing=how))
            continue
        if TRANSFER_TOOL_RE.match(name):
            state = outcome(result, False)
            changed, maybe, unknown = transfer_paths(name, decoded)
            if unknown and state in (FAILED, NOT_RUN):     # nothing changed: an attempt, wherever it aimed
                changed, unknown = [*changed, *maybe], None
            if changed or not unknown:
                actions.append(Action(FILE_EDIT, state, tool=name, paths=changed, cwd=cwd, ref=cref, pairing=how))
            if unknown:
                actions.append(Action(TOOL, state, tool=name, paths=maybe, cwd=cwd, ref=cref, pairing=how,
                                      unresolved=unknown))
            continue
        paths = [p for k, v in decoded.items() if PATH_ARG_RE.match(k) for p in _strings(v)]
        if FILE_TOOL_RE.match(name) and paths:
            actions.append(Action(FILE_EDIT, outcome(result, False), tool=name, paths=paths, cwd=cwd, ref=cref,
                                  pairing=how))
            continue
        # A tool this driver does not know: its non-text arguments may name what it changed (weak).
        others = [p for k, v in decoded.items() if not CONTENT_ARG_RE.search(k) for p in _strings(v)]
        actions.append(Action(TOOL, outcome(result, False), tool=name, paths=paths or others, cwd=cwd, ref=cref,
                              pairing=how))
    return actions, subagents


def count_lines(path: Path | None) -> int:
    if path is None or not path.is_file():
        return 0
    with path.open("rb") as fh:
        return sum(1 for _ in fh)


def offset_since(path: Path | None, since: _dt.datetime) -> int | None:
    """The lines before a run's own message, the only USER_INPUT step recorded at or after since: where the run's
    steps begin in a conversation that was not measured before the run (R-RUN-07). None when no message, or more
    than one, may be the run's: created_at has whole seconds (UTC), so the second of the launch may also hold the
    end of an earlier turn, or its message. None too when the record cannot be read (its readers say why)."""
    since = since.replace(microsecond=0)
    messages = []
    try:
        if path is None or not path.is_file():
            return None
        with path.open("rb") as fh:
            for n, raw in enumerate(fh):
                try:
                    step = json.loads(raw)
                    if step["type"] == "USER_INPUT" \
                            and _dt.datetime.fromisoformat(step["created_at"].replace("Z", "+00:00")) >= since:
                        messages.append(n)
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue   # not a message with a time: it says nothing
    except OSError:
        return None
    return messages[0] if len(messages) == 1 else None


def read_transcript(path: Path | None, offset: int | None) -> dict:
    if path is None:
        return {"available": False, "reason": "no conversation id or no transcript location configured"}
    try:    # split at newlines only, as count_lines: a step's text may hold other line separators (R-RUN-09)
        if not path.is_file():
            return {"available": False, "reason": f"transcript not found at {path}"}
        lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError as exc:
        return {"available": False, "reason": f"transcript unreadable: {exc}"}
    if offset is None:
        return {"available": False, "reason": "agy answered in another conversation than the requested one, and that "
                                              "conversation's record does not show where this run's steps begin"}
    if not lines[-1].strip():
        lines.pop()
    if offset > len(lines):
        return {"available": False,
                "reason": f"transcript has {len(lines)} lines, fewer than the {offset} recorded before "
                          "the run (it may have been compacted), so this run's steps cannot be located"}
    steps, unparsed, rows = [], 0, []
    for line in lines[offset:]:
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError:
            unparsed += 1
            continue
        if isinstance(item, dict):
            step = {k: item.get(k) for k in ("step_index", "type", "status", "source", "model")}
            step["content"] = str(item.get("content") or "")[:300]
            step["error"] = str(item.get("error") or "")[:300]
            steps.append(step)
            rows.append(item)
    # Evidence of what the agent did: its state-changing tool calls, with the outcome of each from
    # its result step. Not evidence: the brief, the agent's thinking and prose (which may ask
    # Claude to run a command rather than report running it), and tool output (git status output,
    # for one, names files that Claude changed at the same time).
    actions: list[Action] = []
    subagents: list[dict] = []
    pairing: Counter = Counter()
    problems: list[str] = []
    unpaired = 0
    soft_failures: list[dict] = []
    bypass: list[dict] = []
    commands = 0
    for i, item in enumerate(rows):
        ref = f"step {item.get('step_index', offset + i)}"
        calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
        if calls:
            following = []
            for later in rows[i + 1:]:
                if later.get("type") != "GENERIC":
                    break
                following.append(later)
            results, how, problem = pair_results(item, following)
            pairing.update(how)
            if problem:
                unpaired += 1
                if len(problems) < MAX_TOOL_ERROR_SAMPLES:
                    problems.append(f"{ref}: {problem}")
            new, started = tool_call_actions(item, results, ref, how)
            actions += new
            subagents += started
            found, requested, count = command_checks(item, results, ref)
            soft_failures += found
            bypass += requested
            commands += count
        elif item.get("type") not in KNOWN_STEP_TYPES:
            # A format agy 1.5.32 does not write: keep it as text, all but the thinking. It counts
            # as weak evidence only ("possible"), never as a confirmed modification.
            text = json.dumps({k: v for k, v in item.items() if k != "thinking"}, ensure_ascii=False)
            actions.append(Action(RECORD, UNKNOWN, tool=f"step type {item.get('type')}", command=text, ref=ref))
    sandbox = {"commands": commands, "bypass_requested": len(bypass),
               "bypass_outcomes": dict(Counter(b["outcome"] for b in bypass)),
               "bypass": bypass[:MAX_BYPASS_LISTED], "basis": SANDBOX_BASIS}
    return {"available": True, "path": str(path), "steps": steps, "unparsed_lines": unparsed,
            "actions": actions, "subagents": subagents, "unpaired_steps": unpaired,
            "unresolved": [{"tool": a.tool, "ref": a.ref, "unknown": a.unresolved, "may_have_changed": a.paths[:5]}
                           for a in actions if a.unresolved],
            "pairing": dict(pairing), "pairing_problems": problems, "soft_failures": soft_failures,
            "sandbox": sandbox, "evidence": evidence_text(actions)[:MAX_EVIDENCE_CHARS]}


def transcript_findings(transcript: dict, requested_model: str) -> tuple[list[dict], dict]:
    if not transcript.get("available"):
        return [], {"available": False, "reason": transcript.get("reason")}
    steps = transcript["steps"]
    findings, tool_errors = [], []
    for step in steps:
        status = str(step.get("status") or "")
        if status in OK_STEP_STATUSES:
            continue
        error_text = step.get("error") or step.get("content") or ""
        detail = f"step {step.get('step_index')} ({step.get('type')}) ended with status {status or '(none)'}"
        if DENY_STATUS_RE.search(status) or DENIAL_ERROR_RE.search(error_text):
            kind = "permission"
        elif step.get("type") == "GENERIC" and status == "ERROR":
            tool_errors.append(f"{detail}: {error_text[:200]}")
            continue
        else:
            kind = "step_incomplete"
        findings.append({"kind": kind, "basis": "transcript", "detail": detail,
                         "evidence": error_text[:200]})
    if len(findings) > 20:
        extra = len(findings) - 20
        findings = findings[:20] + [{"kind": "step_incomplete", "basis": "transcript",
                                     "detail": f"... and {extra} more steps not completed"}]
    # Commands that exited normally although their output shows refused writes (H7), and commands run
    # outside the terminal sandbox at the agent's request (BypassSandbox).
    findings += transcript.get("soft_failures") or []
    sandbox = transcript.get("sandbox") or {}
    for entry in sandbox.get("bypass") or []:
        if entry["outcome"] in ("executed", "started", "unknown"):
            findings.append({"kind": "sandbox_bypass", "basis": "transcript",
                             "detail": (f"the agent asked to run a command outside its terminal sandbox (BypassSandbox) "
                                        f"and agy's record shows the outcome {entry['outcome']!r}"
                                        + (f" (exit code {entry['exit_code']})" if entry.get("exit_code") is not None
                                           else "")
                                        + f": {entry['command'][:200]} [{entry['ref']}]")})
    models = sorted({str(s["model"]) for s in steps if s.get("model")})
    if models and requested_model not in models:
        findings.append({"kind": "model_mismatch", "basis": "transcript",
                         "detail": f"requested {requested_model}; transcript shows {', '.join(models)}"})
    summary = {"available": True, "steps": len(steps),
               "by_type": dict(Counter(str(s.get("type")) for s in steps)),
               "by_status": dict(Counter(str(s.get("status")) for s in steps)),
               "models": models}
    if tool_errors:
        # Tool calls that failed without a sign of denial, such as reading a file that does
        # not exist. Reported for review, not as limitations.
        summary["tool_errors"] = len(tool_errors)
        summary["tool_error_samples"] = tool_errors[:MAX_TOOL_ERROR_SAMPLES]
    if transcript.get("unparsed_lines"):
        summary["unparsed_lines"] = transcript["unparsed_lines"]
    summary["actions"] = action_counts(transcript.get("actions") or [])
    if sandbox:
        summary["sandbox"] = sandbox
    if transcript.get("soft_failures"):
        summary["soft_failures"] = len(transcript["soft_failures"])
    if transcript.get("subagents"):
        summary["subagents"] = transcript["subagents"]
    if transcript.get("unresolved"):
        # Copies and moves that do not name an end reliably: weak evidence for the paths it may be.
        summary["unresolved_operations"] = transcript["unresolved"][:MAX_BYPASS_LISTED]
    if transcript.get("pairing"):
        # How each tool call was tied to its result (pair_results): the transcript has no call ids.
        summary["pairing"] = transcript["pairing"]
    if transcript.get("unpaired_steps"):
        # Steps whose results could not be tied to their calls: their actions count with an unknown
        # outcome (weaker evidence), never as confirmed modifications.
        summary["unpaired_steps"] = transcript["unpaired_steps"]
        summary["pairing_problems"] = transcript.get("pairing_problems") or []
    return findings, summary


# -- per-request usage, for cache diagnostics (0.11.0, D142) ------------------------------------------

REQUEST_READER = "agy-requests/1"
# Usage fields per PLANNER_RESPONSE step: observed in agy 1.5.30-1.5.32 (H3) and checked against the run
# records of 1.6.0 and 1.6.1 (round 4 follow-up, D140: the per-request sums equal xagent's run figures;
# all 501 requests of the 20 conversations then recorded carry all three counts, zero written as 0).
REQUEST_VALIDATED_CLI_VERSIONS = ["1.5.30", "1.5.32", "1.6.0", "1.6.1"]
REQUEST_USAGE_KEYS = ("input_tokens", "cache_read_tokens", "output_tokens", "thinking_tokens", "total_tokens")
REQUEST_SOURCE = ("agy's transcript.jsonl of the conversation (not its subagents' conversations): per model request "
                  "(a step with usage counts) its input_tokens (uncached), cache_read_tokens, output_tokens, "
                  "created_at, step_index and model; the names of the previous request's tool calls; the number "
                  "of image media items (mime_type image/*) in the steps since then, the steps that carry the "
                  "results of those calls; whether a USER_INPUT step came since then")
REQUEST_UNAVAILABLE = {
    "after_compaction": ("agy's transcript records no compaction event (none observed in 1.5.30-1.6.1); a smaller "
                         "input than the previous request's is listed instead"),
}


def read_requests(path: Path | None, offset: int | None) -> dict:
    """Every model request of one agy conversation, in the provider-neutral shape of cache.py.

    offset: the transcript's length in lines before the run (before_run's transcript_offset, counted
    like count_lines); the requests on later lines are the run's. None, or an offset beyond the
    transcript's end (it may have been rewritten), leaves in_run open, and cache.diagnostics decides by
    time. Reads only the fields REQUEST_SOURCE names: never message text, thinking, tool arguments or
    tool output. Read-only."""
    base: dict = {"reader": REQUEST_READER, "source": REQUEST_SOURCE,
                  "validated_cli_versions": REQUEST_VALIDATED_CLI_VERSIONS,
                  "unavailable": dict(REQUEST_UNAVAILABLE), "requests": [], "notes": []}
    if path is None:
        return {**base, "status": "unknown", "notes": ["no conversation id or no transcript location configured"]}
    try:
        if not path.is_file():
            return {**base, "status": "unknown", "notes": [f"transcript not found at {path}"]}
        lines = path.read_bytes().split(b"\n")      # the same line numbers as count_lines
    except OSError as exc:
        return {**base, "status": "unknown", "notes": [f"transcript unreadable: {exc}"]}
    if lines and not lines[-1].strip():
        lines.pop()
    by_line = offset is not None and 0 <= offset <= len(lines)
    if offset is not None and not by_line:
        base["notes"].append(f"the transcript has {len(lines)} lines, fewer than the {offset} recorded before the "
                             "run, so the run's requests are found by time")
    requests: list[dict] = []
    tools: list[str] | None = None        # the previous request's tool calls (None before the first)
    images, user_input, unparsed, other_media = 0, False, 0, 0
    for n, raw in enumerate(lines):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            unparsed += 1
            continue
        if not isinstance(item, dict):
            continue
        if item.get("type") == "USER_INPUT":
            user_input = True
        media = item.get("media")
        if isinstance(media, list):     # items {mime_type, uri} (1.5.30-1.6.1: all image/png or image/jpeg)
            for entry in media:
                mime = entry.get("mime_type") if isinstance(entry, dict) else None
                if isinstance(mime, str) and mime.lower().startswith("image/"):
                    images += 1
                else:
                    other_media += 1
        usage = {k: item[k] for k in REQUEST_USAGE_KEYS
                 if isinstance(item.get(k), int) and not isinstance(item.get(k), bool)}
        if not usage:
            continue
        requests.append({
            "seq": len(requests) + 1, "ref": f"step {item.get('step_index', n)}",
            "at": item.get("created_at") if isinstance(item.get("created_at"), str) else None,
            "model": item.get("model") if isinstance(item.get("model"), str) else None, "turn": None,
            "usage": usage, "preceding_tools": tools, "preceding_images": images,
            "preceding_user_input": user_input, "after_compaction": None,
            "in_run": (n >= offset) if by_line else None,
        })
        tools = [str(c.get("name") or "") for c in item.get("tool_calls") or [] if isinstance(c, dict)]
        images, user_input = 0, False
    partial = sum(1 for r in requests if not {"input_tokens", "cache_read_tokens", "output_tokens"} <= set(r["usage"]))
    if unparsed:
        base["notes"].append(f"{unparsed} transcript line(s) could not be parsed")
    if other_media:
        base["notes"].append(f"{other_media} media item(s) without an image mime_type were not counted as images")
    if partial:
        base["notes"].append(f"{partial} request(s) lack one of input_tokens, cache_read_tokens and output_tokens")
    if not requests:
        base["notes"].append("no model request with usage was found in the transcript")
    status = "unknown" if not requests else ("partial" if unparsed or partial else "complete")
    return {**base, "status": status, "requests": requests}
