"""Shared constants, exit codes, the XagentError type and UTF-8 input/output helpers."""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any


XAGENT_VERSION = "0.12.0"
RESULT_SCHEMA = "xagent.result/11"

# The technical minimum, from what the code calls: os.path.isjunction (governance.walk_metadata) exists since
# Python 3.12. It says nothing about testing: 3.13.17 is the tested and recommended version (D178), and no
# other version has been tested, 3.12 and 3.14 included.
MINIMUM_PYTHON = (3, 12)

IS_WINDOWS = os.name == "nt"

MIN_TIMEOUT_S, MAX_TIMEOUT_S = 1, 4 * 3600
MAX_USAGE_ALERT = 10_000_000_000   # --usage-alert and --usage-limit upper bound (a sanity limit, not a budget)

EXIT_OK, EXIT_INTERNAL, EXIT_USAGE, EXIT_POLICY = 0, 1, 2, 3
EXIT_NOT_FOUND, EXIT_TIMEOUT, EXIT_CLI_ERROR, EXIT_BAD_OUTPUT = 4, 5, 6, 7
EXIT_AGENT_FAILED, EXIT_LIMITATIONS, EXIT_NEEDS_INPUT = 8, 10, 11
EXIT_POLICY_REVIEW, EXIT_INCOMPLETE = 12, 13
EXIT_INTERRUPTED = 130

# Process exit status (0.11.0, D140-D141). The semantic exit code (the result's exit_code) says what
# happened and what Claude must do next. Claude Code's background-task notification knows only the
# process exit status and calls every non-zero one "failed". In background mode (--background) the
# process therefore exits 0 when the run produced a valid result and the agent's turn ended: success,
# success with limitations and needs input. Every other code (incomplete work, refusals before the run,
# genuine failures, interruptions) stays the process exit status in both modes, and the result keeps
# the semantic code unchanged.
BACKGROUND_ZERO = frozenset({EXIT_OK, EXIT_LIMITATIONS, EXIT_NEEDS_INPUT})
_SEMANTIC_NAMES = {EXIT_OK: "success", EXIT_LIMITATIONS: "success with limitations", EXIT_NEEDS_INPUT: "needs input"}


def process_exit(exit_code: int, mode: str) -> dict:
    """The process exit status for a semantic exit code in an exit mode, as recorded in the result."""
    code = EXIT_OK if mode == "background" and exit_code in BACKGROUND_ZERO else exit_code
    out: dict = {"mode": mode, "code": code}
    if code != exit_code:
        out["note"] = (f"background mode: the process exited 0, but the semantic exit_code is {exit_code} "
                       f"({_SEMANTIC_NAMES[exit_code]}): act on exit_code, outcome, requirements, limitations "
                       "and coordination_alerts")
    return out


ERROR_EXIT = {
    "internal_error": EXIT_INTERNAL,
    "usage_error": EXIT_USAGE,
    "workspace_mismatch": EXIT_USAGE,         # continue/retry from outside the run's project (G1, 0.11.2)
    "policy_refused": EXIT_POLICY,
    "registry_invalid": EXIT_POLICY,
    "usage_review_required": EXIT_POLICY,     # past the review threshold without --usage-review
    "usage_approval_required": EXIT_POLICY,   # past the approval threshold without --usage-approved
    "cli_not_found": EXIT_NOT_FOUND,
    "timeout": EXIT_TIMEOUT,
    "agent_cli_error": EXIT_CLI_ERROR,
    # 0.12.0 (D168), before dispatch, nothing sent: a confirmed break of an interaction this launch needs
    # (never retryable as it stands), or an essential interface that could not be established.
    "cli_incompatible": EXIT_CLI_ERROR,
    "cli_unverified": EXIT_CLI_ERROR,
    "invalid_output": EXIT_BAD_OUTPUT,
    "agent_failed": EXIT_AGENT_FAILED,
    "policy_review_required": EXIT_POLICY_REVIEW,
    "policy_unavailable": EXIT_POLICY_REVIEW,
    "interrupted": EXIT_INTERRUPTED,
    "render_unavailable": EXIT_NOT_FOUND,     # --render or xagent render without Edge or a usable Python
    "render_failed": EXIT_AGENT_FAILED,       # xagent render: the page could not be rendered (error.code says why)
}


class XagentError(Exception):
    """An error with a stable kind, mapped to an exit code."""

    def __init__(self, kind: str, message: str, *, basis: str = "confirmed",
                 suspected_cause: str | None = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.basis = basis
        self.suspected_cause = suspected_cause
        self.retryable = retryable
        # 0.12.0: the provider brief of a launch refused before dispatch (compat.py), for the error JSON.
        self.provider_brief: list[dict] | None = None

    @property
    def exit_code(self) -> int:
        return ERROR_EXIT.get(self.kind, EXIT_INTERNAL)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message, "basis": self.basis,
                "suspected_cause": self.suspected_cause, "retryable": self.retryable}


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_text_exact(path: Path, text: str) -> None:
    """Write UTF-8 text without newline translation."""
    path.write_text(text, encoding="utf-8", newline="")


def write_json(path: Path, obj: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    write_text_exact(tmp, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def print_json(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()


def decode_utf8(data: bytes, what: str, warnings: list[str]) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        warnings.append(f"{what} was not valid UTF-8; undecodable bytes were replaced")
        return data.decode("utf-8", errors="replace")


def first_line(text: str, limit: int = 300) -> str:
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:limit]
    return ""


def force_utf8_stdio() -> None:
    """UTF-8 output with "\\n" kept as is (no CRLF translation on Windows)."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:  # absent when a caller replaced the stream, e.g. with StringIO
            reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")


_UNEXPANDED_RE = re.compile(r"%[A-Za-z_][A-Za-z0-9_]*%|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?")


def expand_env_vars(value: str, what: str) -> str:
    """Expand %NAME% (and $NAME) in a registry value, refusing variables that are not set,
    so that a machine-specific path is resolved where xagent runs, never guessed."""
    expanded = os.path.expandvars(os.path.expanduser(value))
    left = _UNEXPANDED_RE.search(expanded)
    if left:
        raise XagentError("registry_invalid", f"{what} refers to an environment variable that is not set: "
                                              f"{left.group(0)}")
    return expanded


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


def allowed_efforts(cfg: dict, model: str) -> list[str]:
    """The reasoning efforts an agent's registry entry allows for a model: its "efforts" list,
    or the model's list when "efforts" maps models to lists. [] when it sets none."""
    efforts = cfg.get("efforts")
    if isinstance(efforts, dict):
        return list(efforts.get(model) or [])
    return list(efforts or [])
