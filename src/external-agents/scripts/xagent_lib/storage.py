"""Run records: the records folder (XAGENT_HOME), run ids, run folders and runs.jsonl."""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import secrets
from pathlib import Path

from .common import IS_WINDOWS, XagentError


RUN_ID_RE = re.compile(r"^(\d{8})-(\d{6})-([a-z][a-z0-9-]{0,31})-([0-9a-f]{4})$")


def xagent_home() -> Path:
    env = os.environ.get("XAGENT_HOME")
    if env:
        return Path(env).expanduser().resolve()
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "xagent"
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "xagent"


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
        "access": result["access"], "workspace": result["workspace"], "label": result.get("label"),
        "outcome": result["outcome"], "exit_code": result["exit_code"],
        "error_kind": (result.get("error") or {}).get("kind"),
        "task_status": result.get("task_status"),
        "requirement_severities": sorted({r["severity"] for r in result.get("requirements") or []}),
        "limitation_kinds": sorted({l["kind"] for l in result.get("limitations", [])}),
        "conversation_id": result.get("conversation_id"),
        "total_tokens": (result.get("usage") or {}).get("total_tokens"),
        "wall_s": result["timing"].get("wall_s"), "run_dir": result["run_dir"],
    }
    with (home / "runs.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def load_result(home: Path, run_id: str) -> dict:
    path = run_dir_for(home, run_id) / "result.json"
    if not path.is_file():
        raise XagentError("usage_error", f"run not found: {run_id} (looked in {path.parent})")
    return json.loads(path.read_text(encoding="utf-8"))
