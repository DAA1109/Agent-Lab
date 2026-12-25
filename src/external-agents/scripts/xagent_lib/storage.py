"""Run records: the records folder (XAGENT_HOME), run ids, run folders and runs.jsonl.

The records folder is chosen in this order:
1. the environment variable XAGENT_HOME;
2. a pilot marker: a file named xagent.pilot.json in a folder above the skill's own folder,
   whose "home" (relative to the marker) names the folder. The development repository has
   one, so every command run from its source, doctor included, uses its folder .runtime. A
   copy deployed under ~/.claude/skills finds none;
3. the default: %LOCALAPPDATA%\\xagent on Windows, $XDG_STATE_HOME/xagent elsewhere.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import secrets
from pathlib import Path

from .common import IS_WINDOWS, XagentError


RUN_ID_RE = re.compile(r"^(\d{8})-(\d{6})-([a-z][a-z0-9-]{0,31})-([0-9a-f]{4})$")
PILOT_MARKER = "xagent.pilot.json"
SKILL_DIR = Path(__file__).resolve().parents[2]  # .../external-agents (scripts/xagent_lib/storage.py)


def find_pilot_marker(start: Path = SKILL_DIR) -> Path | None:
    for folder in [start, *start.parents]:
        marker = folder / PILOT_MARKER
        if marker.is_file():
            return marker
    return None


def xagent_home_with_source() -> tuple[Path, str]:
    """The records folder and what chose it: "XAGENT_HOME", the marker's path, or "default"."""
    env = os.environ.get("XAGENT_HOME")
    if env:
        return Path(env).expanduser().resolve(), "XAGENT_HOME"
    marker = find_pilot_marker()
    if marker is not None:
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
            home = data["home"]
            if not isinstance(home, str) or not home.strip():
                raise ValueError("'home' must be a non-empty string")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise XagentError("registry_invalid", f"pilot marker {marker} is invalid: {exc}") from None
        return (marker.parent / home).resolve(), str(marker)
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "xagent", "default"
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "xagent", "default"


def xagent_home() -> Path:
    return xagent_home_with_source()[0]


def new_run_id(agent: str) -> str:
    return f"{_dt.datetime.now():%Y%m%d-%H%M%S}-{agent}-{secrets.token_hex(2)}"


def run_dir_for(home: Path, run_id: str) -> Path:
    m = RUN_ID_RE.match(run_id)
    if not m:
        raise XagentError("usage_error", f"not a run id: {run_id!r}")
    day = m.group(1)
    return home / "runs" / f"{day[:4]}-{day[4:6]}-{day[6:]}" / run_id


def append_index(home: Path, result: dict) -> None:
    entry = {
        "run_id": result["run_id"], "parent_run_id": result.get("parent_run_id"),
        "started": result["timing"].get("started"), "agent": result["agent"], "model": result["model"],
        "effort": result.get("effort"),
        "access": result["access"], "workspace": result["workspace"], "label": result.get("label"),
        "outcome": result["outcome"], "exit_code": result["exit_code"],
        "error_kind": (result.get("error") or {}).get("kind"),
        "task_status": result.get("task_status"),
        "requirement_severities": sorted({r["severity"] for r in result.get("requirements") or []
                                          if r.get("timing", "current") != "future"}),
        "future_requirement_severities": sorted({r["severity"] for r in result.get("requirements") or []
                                                 if r.get("timing") == "future"}),
        "limitation_kinds": sorted({l["kind"] for l in result.get("limitations", [])}),
        "handover_count": len(result.get("handovers") or []),
        "purpose": result.get("purpose"), "root_run_id": result.get("root_run_id"),
        "agent_cli_version": (result.get("versions") or {}).get("agent_cli"),
        "coordination_alerts": [a["kind"] for a in result.get("coordination_alerts") or []],
        "conversation_id": result.get("conversation_id"),
        # 0.12.0: whether the message was sent, and how its turn ended (what last_told goes by)
        "dispatched": result.get("dispatched"), "turn": (result.get("delivery") or {}).get("turn"),
        # 0.12.0: the user's shared rules in force for it, also when it did not repeat them (their digest; null: none)
        "shared_rules": ((result.get("versions") or {}).get("shared_rules") or {}).get("sha256"),
        "total_tokens": (result.get("usage") or {}).get("total_tokens"),
        "threshold_tokens": ((result.get("token_accounting") or {}).get("run") or {}).get("threshold_tokens"),
        "conversation_threshold_tokens": (((result.get("token_accounting") or {}).get("conversation") or {})
                                          .get("threshold_tokens")),
        # 0.10.0: the agent's own figures plus its native subagents' (what the thresholds apply to)
        "combined_threshold_tokens": ((((result.get("token_accounting") or {}).get("combined") or {})
                                       .get("run") or {}).get("threshold_tokens")),
        "combined_conversation_threshold_tokens": ((((result.get("token_accounting") or {}).get("combined") or {})
                                                    .get("conversation") or {}).get("threshold_tokens")),
        "combined_complete": ((((result.get("token_accounting") or {}).get("combined") or {})
                               .get("conversation") or {}).get("complete")),
        "subagent_status": (((result.get("token_accounting") or {}).get("subagents") or {}).get("status")),
        "wall_s": result["timing"].get("wall_s"), "run_dir": result["run_dir"],
    }
    if result.get("consultation"):   # 0.12.0: a restricted consultation (Restricted Mode)
        entry["consultation"] = True
    with (home / "runs.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def index_entries(home: Path, match) -> tuple[list[dict], int]:
    """The index entries for which match(entry) is true, oldest first, and the unreadable line count."""
    index = home / "runs.jsonl"
    if not index.is_file():
        return [], 0
    found, unreadable = [], 0
    for line in index.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            unreadable += 1
            continue
        if isinstance(entry, dict) and match(entry):
            found.append(entry)
    return found, unreadable


def _conversation_results(home: Path, conversation_id: str, what: str, warnings: list[str]):
    """The conversation's run records, newest first (unreadable ones reported in warnings)."""
    candidates, unreadable = index_entries(home, lambda e: e.get("conversation_id") == conversation_id)
    if unreadable:
        warnings.append(f"{unreadable} unreadable line(s) in {home / 'runs.jsonl'} were skipped when looking up "
                        f"the conversation's {what}")
    for entry in reversed(candidates):
        path = Path(str(entry.get("run_dir"))) / "result.json"
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            warnings.append(f"run record {path} skipped when looking up the conversation's {what}: {exc}")
            continue
        yield entry, result


def conversation_totals(home: Path, conversation_id: str) -> tuple[dict | None, list[str]]:
    """The agent-reported usage of the latest recorded run in a conversation that reported any.

    agy and codex exec report usage cumulatively over a conversation, so a continuation's own
    usage is its totals minus these. Returns ({"run_id", "usage", "unreported_runs"} or None,
    warnings about records skipped). unreported_runs are the conversation's later runs that
    recorded no usage (a run stopped by a timeout, say): tokens they used may be in the difference.
    """
    warnings: list[str] = []
    unreported: list[str] = []
    for entry, result in _conversation_results(home, conversation_id, "earlier usage", warnings):
        usage = result.get("conversation_usage") or result.get("usage")
        if isinstance(usage, dict) and usage.get("total_tokens"):
            return {"run_id": result.get("run_id"), "usage": usage,
                    "unreported_runs": list(reversed(unreported))}, warnings
        unreported.append(str(result.get("run_id") or entry.get("run_id")))
    return None, warnings


def conversation_subagents(home: Path, conversation_id: str) -> tuple[dict | None, list[str]]:
    """The native subagent figures recorded by the latest run of a conversation that read them
    (xagent 0.10.0 and later, reading not unknown): {"run_id", "children": {id: cumulative usage
    object}}, or None. A subagent whose usage was unknown then is left out (its next figure counts
    whole)."""
    warnings: list[str] = []
    for _entry, result in _conversation_results(home, conversation_id, "native subagents", warnings):
        sub = (result.get("token_accounting") or {}).get("subagents")
        if isinstance(sub, dict) and sub.get("status") not in (None, "unknown"):
            children = {c["id"]: c["usage"] for c in sub.get("children") or []
                        if isinstance(c, dict) and c.get("id") and isinstance(c.get("usage"), dict)}
            return {"run_id": result.get("run_id"), "children": children}, warnings
    return None, warnings


def last_told(home: Path, conversation_id: str, what: str) -> set:
    """What a conversation's agent was last told, by the field `what` of its runs' index entries (None: nothing). One
    value when that is certain, several when it is not: a run that was not dispatched told the agent nothing, and
    only a turn that succeeded proves that its message arrived, so any run after the last such turn may have told it
    something as well."""
    told = set()
    entries, _ = index_entries(home, lambda e: e.get("conversation_id") == conversation_id)
    for entry in reversed(entries):
        if entry.get("dispatched") is not False:
            told.add(entry.get(what))
            if entry.get("turn") == "SUCCEEDED":
                return told
    return told | {None}


def conversation_figure(home: Path, conversation_id: str) -> dict | None:
    """The conversation's latest recorded threshold tokens, native subagents included where they were
    read: {"tokens", "run_id", "complete", "basis"}, or None when no run of it recorded a figure."""
    entries, _ = index_entries(home, lambda e: e.get("conversation_id") == conversation_id)
    for entry in reversed(entries):
        if isinstance(entry.get("combined_conversation_threshold_tokens"), int):
            return {"tokens": entry["combined_conversation_threshold_tokens"], "run_id": entry.get("run_id"),
                    "complete": entry.get("combined_complete") is True,
                    "basis": f"combined (the agent and its native subagents; reading {entry.get('subagent_status')})"}
        if isinstance(entry.get("conversation_threshold_tokens"), int):
            return {"tokens": entry["conversation_threshold_tokens"], "run_id": entry.get("run_id"), "complete": False,
                    "basis": "the agent's own figure (recorded before xagent 0.10.0 read native subagents)"}
    return None


def labelled_conversations(home: Path, agent: str, label: str) -> dict[str, dict]:
    """The latest figure of each conversation of an agent's runs with this label: {conversation id:
    conversation_figure}."""
    entries, _ = index_entries(home, lambda e: e.get("agent") == agent and e.get("label") == label
                               and e.get("conversation_id"))
    return {cid: fig for cid in dict.fromkeys(e["conversation_id"] for e in entries)
            if (fig := conversation_figure(home, cid)) is not None}


def load_result(home: Path, run_id: str) -> dict:
    path = run_dir_for(home, run_id) / "result.json"
    if not path.is_file():
        raise XagentError("usage_error", f"run not found: {run_id} (looked in {path.parent})")
    return json.loads(path.read_text(encoding="utf-8"))
