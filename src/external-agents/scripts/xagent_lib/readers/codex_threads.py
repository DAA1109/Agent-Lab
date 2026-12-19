"""Codex CLI subagent threads and their usage, from CODEX_HOME (validated on Codex CLI 0.178.0).

Sources (source code at tag rust-v0.178.0, confirmed on the DCGG LP pilot's records):
- state_5.sqlite, table thread_spawn_edges(parent_thread_id, child_thread_id, status): one edge per
  spawned subagent; descendants are found by following edges from the conversation's root thread.
  Table threads: per thread its rollout_path, model, reasoning_effort, agent_nickname, agent_role,
  agent_path, thread_source, cli_version and tokens_used (= the thread's total_tokens).
  The database is opened read-only (SQLite URI mode=ro). It uses write-ahead logging: SQLite keeps its
  standard -wal and -shm companion files next to it, as Codex does on every start.
- The child's rollout (sessions/YYYY/MM/DD/rollout-<time>-<thread id>.jsonl, written as the thread
  works): session_meta (its own id, parent_thread_id, thread_source), turn_context (model, effort),
  token_usage_record per model request (response_id, usage, thread_token_usage: the thread's cumulative
  totals) and event_msg token_count (info.total_token_usage, cumulative). The thread's usage is its last
  cumulative figure, never a sum of cumulative figures; per-request records are counted once per
  response_id and only used as a cross-check. A rollout may later be compressed (.jsonl.zst), which
  this reader does not decompress: the usage is then unknown (tokens_used is kept, but it includes
  cached input and cannot give threshold tokens).

Codex's exec stream reports the main thread's usage only (Stage 3, L5), so every descendant's usage is
added to it. Read: only the fields listed above. Never read: messages, instructions, tool output,
rate limits, plan types or account identifiers (threads.creator_user_id and creator_account_id are
never selected).

Cache diagnostics (0.11.0, D142, D146): read_thread_requests reads the conversation's own
(main-thread) rollout, located through threads.rollout_path, for its model requests. Only lines whose
record type (in the first characters of the line) is token_usage_record are decoded, for their usage,
timestamp, model, turn_id and response_id; compacted records and task_started events are recognised by
their type alone, and a tool call (function_call, custom_tool_call, local_shell_call, ...) by its type and
its "name" in the same first characters. In tool-output and message records the image content items
("type":"input_image") are counted by pattern; their data, and all other text of these records, are
never decoded or kept. Every other line, and the arguments and output of tool calls, are never decoded.

Record order (Codex CLI 0.178.0; checked on the 13 rollouts of xagent's Codex conversations: 659
requests, 634 tool calls): a response's tool calls are recorded before its token_usage_record, and their
outputs after it, so the outputs (and the images in them) recorded between two request records are the
next request's input, and the tool calls recorded there were made by that next request itself. A
request's preceding_tools are therefore the calls of the request before it, whose results it receives.
In code mode, Astra calls view_image inside the exec tool: the rollout names only exec, and the image
shows as an input_image item in exec's output (the exec event stream, stdout.raw, names view_image).
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections import deque
from pathlib import Path

from . import COMPLETE, MAX_CHILDREN, MAX_DEPTH, PARTIAL, UNKNOWN, overall_status

READER = "codex-threads/1"
VALIDATED_CLI_VERSIONS = ["0.178.0"]
STATE_DB = "state_5.sqlite"
THREAD_COLUMNS = ("rollout_path", "model", "reasoning_effort", "agent_nickname", "agent_role", "agent_path",
                  "thread_source", "cli_version", "tokens_used")
USAGE_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens", "output_tokens",
              "reasoning_output_tokens", "total_tokens")


def _usage(value) -> dict | None:
    if not isinstance(value, dict):
        return None
    out = {k: value[k] for k in USAGE_KEYS if isinstance(value.get(k), int) and not isinstance(value.get(k), bool)}
    return out if "input_tokens" in out and "output_tokens" in out else None


def _plain(path: Path) -> Path:
    """A Windows extended-length path (\\\\?\\C:\\... or \\\\?\\UNC\\server\\share\\...) in its ordinary form.
    Codex records the rollout path of a resumed thread so (observed: the 6 resumed threads of xagent's
    conversations, Codex CLI 0.178.0); resolve() keeps the prefix, which no containment check matches."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    if text.startswith("\\\\?\\"):
        return Path(text[4:])
    return path


def _contained(path: Path, root: Path) -> Path | None:
    r"""path resolved and in its ordinary form, if it lies within root (also resolved); else None.
    The reader opens this checked path, not the recorded one (D143). The extended-length form of a
    resumed thread's rollout path is compared as the same location; resolving follows symbolic links
    and junctions, so one inside root that leads outside is refused, as is a ".." that leaves root. A
    relative path, or one on another drive or share than root (a UNC path, \\?\UNC\..., a device
    path such as \\.\C:\...), is refused before it is resolved, so no network location is contacted."""
    plain, base = _plain(path), _plain(root)
    if not plain.is_absolute() or plain.drive.lower() != base.drive.lower():
        return None
    try:
        resolved = _plain(plain.resolve())
        resolved.relative_to(_plain(base.resolve()))
        return resolved
    except (ValueError, OSError):
        return None


def _within(path: Path, root: Path) -> bool:
    """Whether path lies within root (see _contained)."""
    return _contained(path, root) is not None


def read_rollout(path: Path, thread_id: str, parent_id: str | None) -> dict:
    """The fields of one child rollout that accounting needs (see the module docstring)."""
    out: dict = {"usage": None, "model": None, "effort": None, "requests": 0, "duplicate_records": 0, "notes": []}
    request_sum: dict[str, int] = {}
    seen: set[str] = set()
    thread_total = stream_total = None
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        out["notes"].append(f"rollout unreadable: {type(exc).__name__}")
        return out
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type") if isinstance(event, dict) else None
        payload = event.get("payload") if isinstance(event, dict) and isinstance(event.get("payload"), dict) else {}
        if kind == "session_meta":
            if payload.get("id") not in (None, thread_id):
                out["notes"].append("the rollout's session_meta names another thread")
            if parent_id and payload.get("parent_thread_id") not in (None, parent_id):
                out["notes"].append("the rollout names another parent than the spawn edge")
        elif kind == "turn_context":
            out["model"] = payload.get("model") if isinstance(payload.get("model"), str) else out["model"]
            out["effort"] = payload.get("effort") if isinstance(payload.get("effort"), str) else out["effort"]
        elif kind == "token_usage_record":
            if payload.get("thread_id") not in (None, thread_id):
                continue
            response = payload.get("response_id")
            if isinstance(response, str):
                if response in seen:
                    out["duplicate_records"] += 1
                    continue
                seen.add(response)
            out["requests"] += 1
            for k, v in (_usage(payload.get("usage")) or {}).items():
                request_sum[k] = request_sum.get(k, 0) + v
            thread_total = _usage(payload.get("thread_token_usage")) or thread_total
        elif kind == "event_msg" and payload.get("type") == "token_count":
            info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
            stream_total = _usage(info.get("total_token_usage")) or stream_total
    usage = thread_total or stream_total
    if usage is None and request_sum:
        usage, basis = dict(request_sum), "sum of per-request records (no cumulative figure recorded)"
    else:
        basis = ("the last cumulative thread_token_usage of the rollout's token_usage_record entries"
                 if thread_total else "the last cumulative total_token_usage of the rollout's token_count events")
    if usage is not None and request_sum and any(request_sum.get(k) != usage.get(k)
                                                 for k in ("input_tokens", "output_tokens")):
        out["notes"].append("the per-request records do not add up to the cumulative figure (records may be "
                            "missing); the cumulative figure is used")
    if usage is not None and thread_total and stream_total and thread_total != stream_total:
        out["notes"].append("the token_count and token_usage_record totals differ; token_usage_record is used")
    out["usage"], out["usage_basis"] = usage, basis if usage is not None else None
    return out


def read_descendants(codex_home: Path, root_thread_id: str) -> dict:
    """Every recorded descendant of a Codex thread, with its usage (read-only)."""
    base = {"reader": READER, "validated_cli_versions": VALIDATED_CLI_VERSIONS, "root": root_thread_id,
            "children": [], "notes": []}
    db = codex_home / STATE_DB
    if not db.is_file():
        others = sorted(p.name for p in codex_home.glob("state_*.sqlite"))
        return {**base, "status": UNKNOWN,
                "notes": [f"{STATE_DB} not found in CODEX_HOME" + (f" (found: {', '.join(others)}: a state database "
                                                                   "version this reader does not know)" if others else "")]}
    try:
        con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        return {**base, "status": UNKNOWN, "notes": [f"{STATE_DB} could not be opened read-only: {exc}"]}
    children: list[dict] = []
    problems = False
    sessions = codex_home / "sessions"
    try:
        columns = {row[1] for row in con.execute("PRAGMA table_info(threads)")}
        wanted = [c for c in THREAD_COLUMNS if c in columns]
        missing = [c for c in THREAD_COLUMNS if c not in columns]
        if missing:
            base["notes"].append(f"the threads table lacks {', '.join(missing)} (another Codex version?)")
        if con.execute("SELECT 1 FROM threads WHERE id = ?", (root_thread_id,)).fetchone() is None:
            # Without the conversation's own thread, "no descendants" would not be known.
            return {**base, "status": UNKNOWN,
                    "notes": base["notes"] + [f"the conversation's thread is not in this CODEX_HOME's {STATE_DB}"]}
        queue = deque([(root_thread_id, 0)])
        seen = {root_thread_id}
        while queue:
            parent, depth = queue.popleft()
            if depth >= MAX_DEPTH:
                problems = True
                base["notes"].append(f"descendants deeper than {MAX_DEPTH} levels were not followed")
                continue
            for child_id, edge_status in con.execute(
                    "SELECT child_thread_id, status FROM thread_spawn_edges WHERE parent_thread_id = ? "
                    "ORDER BY child_thread_id", (parent,)):
                if child_id in seen:
                    continue
                if len(children) >= MAX_CHILDREN:
                    problems = True
                    base["notes"].append(f"more than {MAX_CHILDREN} descendants: the rest were not read")
                    queue.clear()
                    break
                seen.add(child_id)
                queue.append((child_id, depth + 1))
                row = con.execute(f"SELECT {', '.join(wanted)} FROM threads WHERE id = ?", (child_id,)).fetchone() \
                    if wanted else None
                meta = dict(zip(wanted, row)) if row else {}
                child = {"id": child_id, "parent_id": parent, "depth": depth + 1, "kind": "native_subagent",
                         "name": meta.get("agent_nickname") or meta.get("agent_role"),
                         "agent_path": meta.get("agent_path"), "thread_source": meta.get("thread_source"),
                         "cli_version": meta.get("cli_version"), "edge_status": edge_status,
                         "model": meta.get("model"), "effort": meta.get("reasoning_effort"),
                         "usage": None, "usage_status": UNKNOWN, "usage_basis": None, "requests": None,
                         "duplicate_records": None, "included_in_parent": False,
                         "provider_tokens_used": meta.get("tokens_used"), "notes": []}
                rollout = _contained(Path(str(meta["rollout_path"])), sessions) \
                    if meta.get("rollout_path") else None
                if not row:
                    child["notes"].append("no threads row for this child")
                elif rollout is None:
                    child["notes"].append("the rollout path is missing or outside CODEX_HOME/sessions: not read")
                elif rollout.is_file():
                    read = read_rollout(rollout, child_id, parent)
                    child.update(usage=read["usage"], usage_basis=read.get("usage_basis"), requests=read["requests"],
                                 duplicate_records=read["duplicate_records"],
                                 model=read["model"] or child["model"], effort=read["effort"] or child["effort"])
                    child["notes"] += read["notes"]
                    child["usage_status"] = COMPLETE if read["usage"] is not None else UNKNOWN
                elif Path(str(rollout) + ".zst").is_file() or rollout.suffix == ".zst":
                    child["notes"].append("the rollout is compressed (.zst), which this reader does not read")
                else:
                    child["notes"].append("the rollout file does not exist (yet)")
                if child["usage"] is not None and isinstance(child["provider_tokens_used"], int) \
                        and child["usage"].get("total_tokens") not in (None, child["provider_tokens_used"]):
                    child["notes"].append("threads.tokens_used differs from the rollout's total_tokens")
                children.append(child)
    except sqlite3.Error as exc:
        problems = True
        base["notes"].append(f"{STATE_DB} could not be read: {exc}")
    finally:
        con.close()
    return {**base, "children": children, "status": overall_status(children, problems)}


# -- the main thread's own requests, for cache diagnostics (0.11.0, D142) -----------------------------

REQUEST_READER = "codex-requests/1"
REQUEST_SOURCE = ("the conversation's own rollout (main thread; its path from state_5.sqlite's threads row): per model "
                  "request (token_usage_record, counted once per response_id) its usage (input_tokens including "
                  "cached_input_tokens; output_tokens including reasoning), timestamp, model and turn_id; compacted "
                  "records and task_started events (by type only); the names of the previous request's tool calls, "
                  "whose results this request receives (never their arguments or output); the number of image "
                  "content items (input_image) in the tool-output and message records since the previous request, "
                  "counted by pattern, never decoded")
REQUEST_UNAVAILABLE = {
    "in_run": "decided by time: the rollout's requests from the run's start to its end belong to the run",
}
# A rollout line is {"timestamp": ..., "type": <record type>, "payload": {"type": <payload type>, ...}}
# (checked on the 13 rollouts of xagent's Codex conversations: 6,135 lines, every line starts so, and
# every tool call's "name" lies in its first 400 characters).
_HEAD = 400
_TYPE_RE = re.compile(r'"type"\s*:\s*"([A-Za-z_]+)"')
_NAME_RE = re.compile(r'"name"\s*:\s*"([A-Za-z0-9_.:-]{1,100})"')
_TOOL_TYPES = {"function_call", "custom_tool_call", "local_shell_call", "tool_search_call", "web_search_call"}
_IMAGE_RE = re.compile(r'"type"\s*:\s*"input_image"')     # a content item; quoted text inside a string is escaped


def _carries_input(inner: str | None) -> bool:
    """Records that become a later request's input: tool outputs and messages (where images are)."""
    return bool(inner) and (inner.endswith("_output") or inner == "message")


def _record_types(head: str) -> tuple[str | None, str | None]:
    found = _TYPE_RE.findall(head)
    return (found[0] if found else None), (found[1] if len(found) > 1 else None)


def rollout_path(codex_home: Path, thread_id: str) -> tuple[Path | None, str | None]:
    """The thread's rollout from state_5.sqlite (read-only), resolved, if it lies in CODEX_HOME/sessions;
    else None and the reason."""
    db = codex_home / STATE_DB
    if not db.is_file():
        return None, f"{STATE_DB} not found in CODEX_HOME"
    try:
        con = sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error as exc:
        return None, f"{STATE_DB} could not be opened read-only: {exc}"
    try:
        row = con.execute("SELECT rollout_path FROM threads WHERE id = ?", (thread_id,)).fetchone()
    except sqlite3.Error as exc:
        return None, f"{STATE_DB} could not be read: {exc}"
    finally:
        con.close()
    if row is None:
        return None, f"the conversation's thread is not in this CODEX_HOME's {STATE_DB}"
    path = _contained(Path(str(row[0])), codex_home / "sessions") if row[0] else None
    if path is None:
        return None, "the thread's rollout path is missing or outside CODEX_HOME/sessions: not read"
    if not path.is_file():
        if Path(str(path) + ".zst").is_file() or path.suffix == ".zst":
            return None, "the rollout is compressed (.zst), which this reader does not read"
        return None, "the rollout file does not exist"
    return path, None


def read_thread_requests(codex_home: Path, thread_id: str) -> dict:
    """The model requests of one Codex thread (the conversation's own, not its subagents'), in the
    provider-neutral shape of cache.py. Read-only; decodes only what REQUEST_SOURCE names."""
    base = {"reader": REQUEST_READER, "source": REQUEST_SOURCE, "validated_cli_versions": VALIDATED_CLI_VERSIONS,
            "unavailable": dict(REQUEST_UNAVAILABLE), "requests": []}
    path, problem = rollout_path(codex_home, thread_id)
    if path is None:
        return {**base, "status": UNKNOWN, "notes": [problem]}
    requests: list[dict] = []
    seen: set[str] = set()
    issued: list[str] = []             # calls recorded since the last request record: made by the next request
    previous: list[str] | None = None  # calls made by the previous request: their results are the next one's input
    images = 0                         # input_image items in outputs and messages since the last request record
    compaction = user_input = False
    duplicates = other_threads = unparsed = 0
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                head = line[:_HEAD]
                kind, inner = _record_types(head)
                if kind == "compacted":
                    compaction = True
                elif kind == "event_msg" and inner == "task_started":
                    user_input = True
                elif kind == "response_item" and inner in _TOOL_TYPES:
                    name = _NAME_RE.search(head)
                    issued.append(name.group(1) if name else inner)
                elif kind == "response_item" and _carries_input(inner) and "input_image" in line:
                    images += len(_IMAGE_RE.findall(line))
                elif kind == "token_usage_record":
                    try:
                        event = json.loads(line)
                    except ValueError:
                        unparsed += 1
                        continue
                    payload = event.get("payload") if isinstance(event, dict) else None
                    if not isinstance(payload, dict):
                        unparsed += 1
                        continue
                    if payload.get("thread_id") not in (None, thread_id):
                        other_threads += 1
                        continue
                    response = payload.get("response_id")
                    if isinstance(response, str):
                        if response in seen:
                            duplicates += 1
                            continue
                        seen.add(response)
                    requests.append({
                        "seq": len(requests) + 1, "ref": f"request {len(requests) + 1}",
                        "at": event.get("timestamp") if isinstance(event.get("timestamp"), str) else None,
                        "model": payload.get("model") if isinstance(payload.get("model"), str) else None,
                        "turn": payload.get("turn_id") if isinstance(payload.get("turn_id"), str) else None,
                        "usage": _usage(payload.get("usage")), "preceding_tools": previous,
                        "preceding_images": images, "preceding_user_input": user_input,
                        "after_compaction": compaction, "in_run": None,
                    })
                    previous, issued, images, compaction, user_input = issued, [], 0, False, False
    except OSError as exc:
        return {**base, "status": UNKNOWN, "notes": [f"rollout unreadable: {type(exc).__name__}"]}
    notes = []
    if duplicates:
        notes.append(f"{duplicates} repeated request record(s) (same response_id) counted once")
    if other_threads:
        notes.append(f"{other_threads} request record(s) of other threads in this rollout left out")
    if unparsed:
        notes.append(f"{unparsed} request record(s) could not be parsed")
    partial = sum(1 for r in requests if r["usage"] is None or "cached_input_tokens" not in r["usage"])
    if partial:
        notes.append(f"{partial} request(s) lack input_tokens, cached_input_tokens or output_tokens")
    if not requests:
        notes.append("no model request was found in the rollout")
    status = UNKNOWN if not requests else (PARTIAL if unparsed or partial else COMPLETE)
    return {**base, "status": status, "requests": requests, "notes": notes}
