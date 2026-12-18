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
"""

from __future__ import annotations

import json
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


def _within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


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
                rollout = Path(str(meta.get("rollout_path") or ""))
                if not row:
                    child["notes"].append("no threads row for this child")
                elif not meta.get("rollout_path") or not _within(rollout, sessions):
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
