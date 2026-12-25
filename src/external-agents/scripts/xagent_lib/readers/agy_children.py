"""Antigravity CLI native subagents and their usage, from agy's conversation transcripts.

Format confirmed on agy 1.5.32 records (the DCGG LP pilot's conversation cc299da5 and its two children) and
again on agy 1.6.1 (Phase 1 of the DCGG transition, 2026-12-19). VALIDATED_CLI_VERSIONS is the historical
baseline that a reading reports: versions are no longer promoted (D176).

- A native subagent is started by its parent's invoke_subagent tool call (arguments Role, TypeName,
  Model, Prompt). The call's result step, tied to the call by agy_transcript.pair_results, names the
  child's "conversationId". The result returns at once: the child works asynchronously, in a
  conversation of its own, and reports back by message. Results do not name the Role, so in a step
  that starts several children each child's role is tied to it by order only (name_basis).
- The child's transcript (the same location template as the parent's) opens with a SYSTEM_MESSAGE
  whose message header names its sender, the parent's conversation id: the back-link the reader
  checks. A child whose header names another sender is not counted.
- Usage: every PLANNER_RESPONSE step (one model request) carries input_tokens, cache_read_tokens and
  output_tokens; a conversation's usage is their sum, counted once per step_index. The child's usage
  object uses the keys of agy's own usage object, so the agy driver's UsageSemantics applies to it.
- agy's headless JSON totals do not include invoke_subagent children: in cc299da5 the parent
  transcript's sum equalled the reported totals exactly (42,474 input, 14,415 output, 72,046 cache
  reads), the children's 53,083 threshold tokens being in neither. The children are therefore added.
  When given the CLI's reported totals, the reader checks this again for the conversation in hand
  (children_in_provider_totals: False, True, or None when neither sum matches).
- run_workflow workers are another mechanism: hidden child agents that agy's documentation says its
  headless totals include. No xagent conversation has used run_workflow, so this is unverified; the
  reader neither reads nor adds them, and reports the accounting as partial when a conversation used it.

Read: tool names and the arguments Role, TypeName and Model of invoke_subagent calls, result steps' text
only to find the conversationId, the child's first message header (sender), and per-step token counts,
models and statuses. Never read or kept: prompts, replies, thinking, other tool output.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Callable

from ..drivers.agy_transcript import SUBAGENT_ID_RE, SUBAGENT_TOOL, _decoded_args, pair_results
from . import COMPLETE, MAX_CHILDREN, MAX_DEPTH, UNKNOWN, overall_status

READER = "agy-children/1"
VALIDATED_CLI_VERSIONS = ["1.5.32"]
WORKFLOW_TOOL = "run_workflow"
SENDER_RE = re.compile(r"\bsender=([A-Za-z0-9-]{8,100})")
TOKEN_KEYS = ("input_tokens", "cache_read_tokens", "output_tokens", "thinking_tokens")


def load(path: Path) -> list[dict] | None:
    try:    # split at newlines only: a step's text may hold other line separators (R-RUN-09)
        lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    except OSError:
        return None
    rows = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            rows.append(item)
    return rows


def transcript_usage(rows: list[dict]) -> dict:
    """Usage summed over a transcript's model requests, once per step_index."""
    sums = {k: 0 for k in TOKEN_KEYS}
    seen: set = set()
    requests = duplicates = 0
    models: Counter = Counter()
    present = set()
    for row in rows:
        counts = {k: row[k] for k in TOKEN_KEYS if isinstance(row.get(k), int) and not isinstance(row.get(k), bool)}
        if not counts:
            continue
        index = row.get("step_index")
        if index is not None:
            if index in seen:
                duplicates += 1
                continue
            seen.add(index)
        requests += 1
        present.update(counts)
        for k, v in counts.items():
            sums[k] += v
        if isinstance(row.get("model"), str):
            models[row["model"]] += 1
    usage = None
    if requests and {"input_tokens", "output_tokens"} <= present:
        usage = {k: sums[k] for k in TOKEN_KEYS if k in present}
        usage["total_tokens"] = usage["input_tokens"] + usage["output_tokens"]
    return {"usage": usage, "requests": requests, "duplicate_records": duplicates, "models": dict(models)}


def started_children(rows: list[dict]) -> tuple[list[dict], list[str], int]:
    """The children a transcript's invoke_subagent calls started: [{id, role, type, model_requested,
    name_basis, ref}], problems (calls whose child cannot be identified) and the run_workflow call count."""
    found: list[dict] = []
    problems: list[str] = []
    workflows = 0
    for i, item in enumerate(rows):
        calls = [c for c in item.get("tool_calls") or [] if isinstance(c, dict)]
        workflows += sum(1 for c in calls if c.get("name") == WORKFLOW_TOOL)
        if not any(c.get("name") == SUBAGENT_TOOL for c in calls):
            continue
        following = []
        for later in rows[i + 1:]:
            if later.get("type") != "GENERIC":
                break
            following.append(later)
        results, how, problem = pair_results(item, following)
        several = sum(1 for c in calls if c.get("name") == SUBAGENT_TOOL) > 1
        for n, call in enumerate(calls):
            if call.get("name") != SUBAGENT_TOOL:
                continue
            ref = f"step {item.get('step_index', i)}" + (f", call {n + 1}" if len(calls) > 1 else "")
            hit = SUBAGENT_ID_RE.search(str((results[n] or {}).get("content") or ""))
            if hit is None:
                problems.append(f"{ref}: invoke_subagent result " + (
                    f"not tied to its call ({problem or how[n]})" if results[n] is None else "names no conversationId"))
                continue
            args = _decoded_args(call)
            found.append({"id": hit.group(1), "role": args.get("Role"), "type": args.get("TypeName"),
                          "model_requested": args.get("Model"), "ref": ref,
                          "name_basis": "order (results do not name the role)" if several else how[n]})
    return found, problems, workflows


def _matches(usage: dict | None, reported: dict | None) -> bool:
    return bool(usage and reported) and all(usage.get(k, 0) == reported.get(k, 0)
                                            for k in ("input_tokens", "output_tokens", "cache_read_tokens"))


def read_descendants(transcript_for: Callable[[str], Path | None], root_id: str,
                     reported_root_usage: dict | None = None) -> dict:
    """Every native subagent descendant of an agy conversation, with its usage (read-only).

    transcript_for(conversation_id) gives a conversation's transcript path. reported_root_usage: agy's
    own usage object for the root conversation, if known, to check whether its totals include the
    children."""
    base = {"reader": READER, "validated_cli_versions": VALIDATED_CLI_VERSIONS, "root": root_id, "children": [],
            "notes": [], "children_in_provider_totals": None, "workflow_calls": 0}
    root_path = transcript_for(root_id)
    rows = load(root_path) if root_path and root_path.is_file() else None
    if rows is None:
        return {**base, "status": UNKNOWN, "notes": ["the conversation's transcript could not be read"]}
    root_usage = transcript_usage(rows)["usage"]
    children: list[dict] = []
    problems = False
    seen = {root_id}
    queue: list[tuple[str, list[dict], int]] = [(root_id, rows, 0)]
    while queue:
        parent, parent_rows, depth = queue.pop(0)
        started, issues, workflows = started_children(parent_rows)
        base["workflow_calls"] += workflows
        if issues:
            problems = True
            base["notes"] += [f"{parent[:8]} {issue}" for issue in issues[:5]]
        for start in started:
            if start["id"] in seen:
                continue   # a child messaged again is the same child: its transcript holds all its work
            if depth + 1 > MAX_DEPTH or len(children) >= MAX_CHILDREN:
                problems = True
                base["notes"].append(f"descendants beyond {MAX_DEPTH} levels or {MAX_CHILDREN} children were not read")
                break
            seen.add(start["id"])
            child = {"id": start["id"], "parent_id": parent, "depth": depth + 1, "kind": "native_subagent",
                     "name": start["role"], "name_basis": start["name_basis"], "type": start["type"],
                     "model_requested": start["model_requested"], "model": None, "effort": None, "usage": None,
                     "usage_status": UNKNOWN, "usage_basis": None, "requests": None, "duplicate_records": None,
                     "included_in_parent": False, "ref": start["ref"], "notes": []}
            path = transcript_for(start["id"])
            child_rows = load(path) if path and path.is_file() else None
            if child_rows is None:
                child["notes"].append("the child's transcript could not be read")
                children.append(child)
                continue
            first = next((r for r in child_rows if r.get("type") == "SYSTEM_MESSAGE"), None)
            sender = SENDER_RE.search(str((first or {}).get("content") or ""))
            if sender and sender.group(1) != parent:
                problems = True
                base["notes"].append(f"{start['ref']} of {parent[:8]}: the conversation it names was started by "
                                     "another conversation: not counted")
                continue
            if not sender:
                child["notes"].append("the child's first message names no sender: the back-link is unverified")
            reading = transcript_usage(child_rows)
            models = reading["models"]
            child.update(usage=reading["usage"], requests=reading["requests"],
                         duplicate_records=reading["duplicate_records"],
                         model=max(models, key=models.get) if models else None,
                         usage_status=COMPLETE if reading["usage"] else UNKNOWN,
                         usage_basis="sum of the child transcript's per-request token counts" if reading["usage"] else None)
            if len(models) > 1:
                child["models"] = models
            unfinished = sum(1 for r in child_rows if r.get("status") not in (None, "DONE", "ERROR"))
            if unfinished:
                child["notes"].append(f"{unfinished} step(s) not finished when read: the child may still have been "
                                      "working (later usage appears in the next reading)")
            children.append(child)
            queue.append((start["id"], child_rows, depth + 1))
    if base["workflow_calls"]:
        problems = True
        base["notes"].append(f"{base['workflow_calls']} run_workflow call(s): agy's documentation says its headless "
                             "totals include workflow workers; not observed by xagent, so their usage is neither read "
                             "nor added (unverified)")
    if children and reported_root_usage:
        added = dict(root_usage or {})
        for child in children:
            for k, v in (child["usage"] or {}).items():
                added[k] = added.get(k, 0) + v
        if _matches(root_usage, reported_root_usage):
            base["children_in_provider_totals"] = False
        elif all(c["usage"] for c in children) and _matches(added, reported_root_usage):
            base["children_in_provider_totals"] = True
            for child in children:
                child["included_in_parent"] = True
            base["notes"].append("agy's totals for this conversation already include its subagents: not added again")
        else:
            base["notes"].append("agy's totals match neither the parent transcript alone nor parent and children: "
                                 "children added as observed with agy 1.5.32 (unverified for this conversation)")
    return {**base, "children": children, "root_transcript_usage": root_usage,
            "status": overall_status(children, problems)}
