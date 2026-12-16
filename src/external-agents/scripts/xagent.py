#!/usr/bin/env python3
"""xagent: the Invocation Adapter of the Claude Code "external-agents" skill.

xagent starts an external agent CLI (currently the Antigravity CLI, ``agy``,
running Gemini 4 Neon) for one task and returns one JSON result.

Design points:

* Standard library only; Python 3.10 or later. Run it as
  ``py -3.13 -I xagent.py <command> ...``. The ``-I`` flag keeps modules in the
  caller's project from shadowing the standard library.
* The prompt never passes through a shell. It is read from a UTF-8 brief file
  and given to the agent CLI as a single argument of a direct process start,
  or through a file when the Windows command-line limit would be exceeded.
* All text input and output is explicitly UTF-8, whatever the code page.
* Every run leaves a record folder under XAGENT_HOME (default
  ``%LOCALAPPDATA%\\xagent``) and one line in ``runs.jsonl``.
* A run that reports success but shows signs of denied, blocked or incomplete
  actions, or of infrastructure changes, gets the outcome
  ``success_with_limitations`` and exit code 10. These problems are always
  reported.

Commands: run, continue, show, list, agents, doctor. Run ``xagent.py -h``.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import hashlib
import json
import os
import platform
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

XAGENT_VERSION = "0.1.0"
RESULT_SCHEMA = "xagent.result/1"
REGISTRY_SCHEMA = "xagent.registry/1"

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = SKILL_DIR / "config" / "agents.json"
CHARTER_FILE = SKILL_DIR / "config" / "charter.md"

IS_WINDOWS = os.name == "nt"
# Windows limits a command line to 32,767 UTF-16 code units; keep a margin.
MAX_INLINE_CMDLINE = 30_000 if IS_WINDOWS else 100_000
MAX_BRIEF_BYTES = 1_000_000
ECHO_LIMIT = 20_000            # response characters printed; the full text stays in the record
MIN_TIMEOUT_S, MAX_TIMEOUT_S = 1, 4 * 3600
VERSION_TIMEOUT_S = 20
HEALTH_TIMEOUT_S = 60
GIT_TIMEOUT_S = 60
HASH_SIZE_LIMIT = 50 * 1024 * 1024
CHEAP_FINGERPRINT_ABOVE = 2_000  # above this many changed entries, use size+mtime instead of hashes
MAX_LISTED_PATHS = 200
ACCESS_LEVELS = ("develop", "read-only")
RUN_ID_RE = re.compile(r"^(\d{8})-(\d{6})-([a-z][a-z0-9-]{0,31})-([0-9a-f]{4})$")

FILE_POINTER_TEMPLATE = (
    "Your complete instructions for this task are in the file below. Read the entire "
    "file first, then follow it exactly.\n\n{path}\n"
)
CONTINUATION_NOTE = (
    "(Follow-up message from Claude. The operating charter from the start of this "
    "conversation still applies, including the reply sections it requires.)"
)

# --------------------------------------------------------------------------- errors

EXIT_OK, EXIT_INTERNAL, EXIT_USAGE, EXIT_POLICY = 0, 1, 2, 3
EXIT_NOT_FOUND, EXIT_TIMEOUT, EXIT_CLI_ERROR, EXIT_BAD_OUTPUT = 4, 5, 6, 7
EXIT_AGENT_FAILED, EXIT_LIMITATIONS = 8, 10

ERROR_EXIT = {
    "internal_error": EXIT_INTERNAL,
    "usage_error": EXIT_USAGE,
    "policy_refused": EXIT_POLICY,
    "registry_invalid": EXIT_POLICY,
    "cli_not_found": EXIT_NOT_FOUND,
    "timeout": EXIT_TIMEOUT,
    "agent_cli_error": EXIT_CLI_ERROR,
    "invalid_output": EXIT_BAD_OUTPUT,
    "agent_failed": EXIT_AGENT_FAILED,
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

    @property
    def exit_code(self) -> int:
        return ERROR_EXIT.get(self.kind, EXIT_INTERNAL)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "message": self.message, "basis": self.basis,
                "suspected_cause": self.suspected_cause, "retryable": self.retryable}


# --------------------------------------------------------------------------- small helpers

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
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace", newline="\n")
        except (AttributeError, ValueError):
            pass


def xagent_home() -> Path:
    env = os.environ.get("XAGENT_HOME")
    if env:
        return Path(env).expanduser().resolve()
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "xagent"
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / "xagent"


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except (ValueError, OSError):
        return False


# --------------------------------------------------------------------------- executables

def search_path(name: str) -> Path | None:
    """Find an executable on PATH without searching the current directory.

    On Windows only .exe files qualify: batch files (.cmd/.bat) are run through
    cmd.exe, whose argument parsing would reintroduce shell quoting problems.
    """
    if IS_WINDOWS:
        suffix = Path(name).suffix.lower()
        if suffix and suffix != ".exe":
            return None
        candidates = [name] if suffix == ".exe" else [name + ".exe"]
    else:
        candidates = [name]
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip().strip('"')
        if not entry or not os.path.isabs(entry):
            continue  # skips "." and other relative entries
        for cand in candidates:
            path = Path(entry) / cand
            if path.is_file() and (IS_WINDOWS or os.access(path, os.X_OK)):
                return path
    return None


def resolve_executable(spec: str | list[str]) -> list[str]:
    parts = [spec] if isinstance(spec, str) else list(spec)
    head = os.path.expanduser(parts[0])
    path = Path(head)
    if path.is_absolute():
        if not path.is_file():
            raise XagentError("cli_not_found", f"executable not found: {head}")
        return [str(path), *parts[1:]]
    if os.sep in head or (os.altsep and os.altsep in head):
        raise XagentError("registry_invalid", f"relative executable paths are not allowed: {head}")
    found = search_path(head)
    if found is None:
        hint = "; only .exe files are accepted on Windows" if IS_WINDOWS else ""
        raise XagentError("cli_not_found",
                          f"'{head}' was not found on PATH (the current directory is "
                          f"deliberately not searched{hint})")
    return [str(found), *parts[1:]]


# --------------------------------------------------------------------------- process control

class _WinJob:
    """A Windows Job Object that kills its processes when the adapter exits.

    If the adapter is stopped (for example when Claude Code stops a background
    task), the operating system closes this handle and ends the agent's whole
    process tree, so no agent keeps working unobserved.
    """

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in (
                "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class BASIC_LIMITS(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                        ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t),
                        ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class EXTENDED_LIMITS(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC_LIMITS),
                        ("IoInfo", IO_COUNTERS),
                        ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                ctypes.c_void_p, wintypes.DWORD]
        k32.SetInformationJobObject.restype = wintypes.BOOL
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.AssignProcessToJobObject.restype = wintypes.BOOL
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateJobObject.restype = wintypes.BOOL
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        self._ctypes = ctypes
        self._k32 = k32
        self._handle = k32.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        info = EXTENDED_LIMITS()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(self._handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
            err = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(err)

    def assign(self, pid: int) -> None:
        access = 0x0100 | 0x0001  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        hproc = self._k32.OpenProcess(access, False, pid)
        if not hproc:
            raise self._ctypes.WinError(self._ctypes.get_last_error())
        try:
            if not self._k32.AssignProcessToJobObject(self._handle, hproc):
                raise self._ctypes.WinError(self._ctypes.get_last_error())
        finally:
            self._k32.CloseHandle(hproc)

    def terminate(self) -> None:
        if self._handle and not self._k32.TerminateJobObject(self._handle, 1):
            raise self._ctypes.WinError(self._ctypes.get_last_error())

    def close(self) -> None:
        if self._handle:
            self._k32.CloseHandle(self._handle)
            self._handle = None


@dataclass
class ProcResult:
    returncode: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool
    wall_s: float
    warnings: list[str] = field(default_factory=list)


def _kill_tree(proc: subprocess.Popen, job: _WinJob | None) -> None:
    if job is not None:
        try:
            job.terminate()
            return
        except OSError:
            pass
    if IS_WINDOWS:
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        try:
            subprocess.run([str(taskkill), "/PID", str(proc.pid), "/T", "/F"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    try:
        proc.kill()
    except OSError:
        pass


def run_process(argv: list[str], cwd: Path, hard_timeout_s: float) -> ProcResult:
    """Start the agent CLI directly (no shell) and wait, with a hard time limit."""
    warnings: list[str] = []
    job: _WinJob | None = None
    if IS_WINDOWS:
        try:
            job = _WinJob()
        except OSError as exc:
            warnings.append(f"Windows job object unavailable ({exc}); the agent's processes "
                            "may outlive an interrupted adapter")
    kwargs: dict[str, Any] = {"cwd": str(cwd), "stdin": subprocess.DEVNULL,
                              "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    if not IS_WINDOWS:
        kwargs["start_new_session"] = True
    started = time.monotonic()
    try:
        proc = subprocess.Popen(argv, **kwargs)
    except FileNotFoundError as exc:
        if job:
            job.close()
        raise XagentError("cli_not_found", f"could not start the agent CLI: {exc}") from exc
    except OSError as exc:
        if job:
            job.close()
        raise XagentError("agent_cli_error", f"could not start the agent CLI: {exc}") from exc
    if job is not None:
        try:
            job.assign(proc.pid)
        except OSError as exc:
            warnings.append(f"could not attach the agent to a job object ({exc}); its "
                            "processes may outlive an interrupted adapter")
            job.close()
            job = None
    timed_out = False
    try:
        try:
            out, err = proc.communicate(timeout=hard_timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc, job)
            try:
                out, err = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
                warnings.append("output after the forced stop could not be collected")
    finally:
        if job is not None:
            job.close()  # also ends any process the agent left running
    return ProcResult(proc.returncode, out or b"", err or b"", timed_out,
                      round(time.monotonic() - started, 3), warnings)


# --------------------------------------------------------------------------- drivers

AGENT_ERROR_PATTERNS = [  # order matters: first match wins
    ("conversation_not_found", r"conversation\b.{0,80}\bnot found"),
    ("timeout", r"print[- ]timeout|timed? ?out|deadline exceeded"),
    ("auth", r"sign ?in|log ?in\b|logout|unauthenticated|not authenticated|oauth|eligibility|\b401\b"),
    ("quota", r"quota|rate[- ]limit|\b429\b|resource[_ ]exhausted"),
    ("model", r"unknown model|model\b.{0,60}\b(?:not found|unknown|unsupported|invalid|unavailable)"),
    ("network", r"network|connection (?:refused|reset)|\bdns\b|\btls\b|proxy|unreachable|\b50[234]\b"),
]


def suspect_cause(text: str) -> str | None:
    for cause, pattern in AGENT_ERROR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return cause
    return None


class AgyDriver:
    """Driver for the Antigravity CLI (agy), verified against agy 1.5.30."""

    name = "agy"
    VALUE_FLAGS: dict[str, set[str] | None] = {
        "--mode": {"plan", "accept-edits", "auto"},
        "--effort": {"none", "low", "medium", "high", "xhigh", "max"},
        "--settings": None,   # inline JSON object only (session-only agy settings)
        "--agent": None,
    }
    BOOL_FLAGS = {"--sandbox"}
    EXPECTED_FIELDS: dict[str, Any] = {
        "conversation_id": str, "status": str, "response": str,
        "duration_seconds": (int, float), "num_turns": int, "usage": dict,
    }

    @classmethod
    def check_profile_args(cls, args: list[str]) -> str | None:
        """Allow-list check of the agy flags an access profile may set."""
        i = 0
        while i < len(args):
            tok = args[i]
            if tok in cls.BOOL_FLAGS:
                i += 1
                continue
            if tok in cls.VALUE_FLAGS:
                if i + 1 >= len(args):
                    return f"{tok} needs a value"
                value, allowed = args[i + 1], cls.VALUE_FLAGS[tok]
                if allowed is not None and value not in allowed:
                    return f"{tok} {value!r} is not allowed (allowed: {', '.join(sorted(allowed))})"
                if tok == "--settings":
                    try:
                        parsed = json.loads(value)
                    except ValueError:
                        parsed = None
                    if not isinstance(parsed, dict):
                        return "--settings must be an inline JSON object"
                i += 2
                continue
            allowed_flags = sorted([*cls.VALUE_FLAGS, *cls.BOOL_FLAGS])
            return f"flag {tok!r} is not allowed in an access profile (allowed: {', '.join(allowed_flags)})"
        return None

    def build_command(self, exe: list[str], *, prompt_arg: str, model: str,
                      profile_args: list[str], add_dirs: list[str],
                      conversation_id: str | None, timeout_s: int) -> list[str]:
        argv = [*exe, "-p", prompt_arg, "--model", model, "--output-format", "json",
                "--disable-slash-commands", "--print-timeout", f"{int(timeout_s)}s", *profile_args]
        for directory in add_dirs:
            argv += ["--add-dir", directory]
        if conversation_id:
            argv += ["--conversation", conversation_id]
        return argv

    def version(self, exe: list[str]) -> tuple[str | None, str | None]:
        try:
            r = subprocess.run([*exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=VERSION_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, f"agent CLI version check failed: {exc}"
        text = r.stdout.decode("utf-8", errors="replace")
        if r.returncode != 0 or not text.strip():
            return None, f"agent CLI version check returned exit code {r.returncode}"
        return first_line(text, 100), None

    def health(self, exe: list[str], model: str) -> dict:
        """Signed-in check without spending model tokens: list the available models."""
        try:
            r = subprocess.run([*exe, "models"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=HEALTH_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"ok": False, "detail": f"'models' check failed: {exc}"}
        text = r.stdout.decode("utf-8", errors="replace")
        listed = any(line.split("\t")[0].strip() == model for line in text.splitlines())
        detail = None if r.returncode == 0 else first_line(r.stderr.decode("utf-8", "replace") or text)
        return {"ok": r.returncode == 0 and listed, "exit_code": r.returncode,
                "default_model_listed": listed, "detail": detail}

    def parse_output(self, text: str) -> tuple[dict | None, list[str]]:
        warnings: list[str] = []
        stripped = text.strip()
        if not stripped:
            return None, ["the agent CLI wrote nothing to stdout"]
        data: Any = None
        try:
            data = json.loads(stripped)
        except ValueError:
            for line in reversed(stripped.splitlines()):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        data = json.loads(line)
                        warnings.append("non-JSON text preceded the JSON result on stdout")
                        break
                    except ValueError:
                        continue
        if not isinstance(data, dict):
            return None, warnings
        missing = [k for k in self.EXPECTED_FIELDS if k not in data]
        mistyped = [k for k, t in self.EXPECTED_FIELDS.items()
                    if k in data and data[k] is not None and not isinstance(data[k], t)]
        if missing:
            warnings.append("agent JSON lacks expected fields: " + ", ".join(missing)
                            + " (the agent CLI output format may have changed)")
        if mistyped:
            warnings.append("agent JSON fields have unexpected types: " + ", ".join(mistyped))
        return data, warnings

    @staticmethod
    def agent_error(data: dict | None) -> str | None:
        if not data:
            return None
        err = data.get("error")
        if not err and isinstance(data.get("result"), dict):
            err = data["result"].get("error")
        if not err:
            return None
        return err if isinstance(err, str) else json.dumps(err, ensure_ascii=False)

    @staticmethod
    def transcript_path(options: dict, conversation_id: str | None) -> Path | None:
        template = options.get("transcript_path")
        if not template or not conversation_id or not re.fullmatch(r"[A-Za-z0-9-]{1,100}", conversation_id):
            return None
        return Path(os.path.expanduser(template.replace("{conversation_id}", conversation_id)))


DRIVERS = {"agy": AgyDriver()}


# --------------------------------------------------------------------------- registry and charter

def load_registry() -> tuple[dict, Path]:
    path = Path(os.environ.get("XAGENT_REGISTRY") or DEFAULT_REGISTRY)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise XagentError("registry_invalid", f"agent registry not found: {path}") from None
    except (OSError, ValueError) as exc:
        raise XagentError("registry_invalid", f"agent registry unreadable: {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
        raise XagentError("registry_invalid", f"{path}: expected schema {REGISTRY_SCHEMA!r}")
    agents = data.get("agents")
    if not isinstance(agents, dict) or not agents:
        raise XagentError("registry_invalid", f"{path}: no agents defined")
    for name, cfg in agents.items():
        validate_agent(name, cfg)
    return data, path


def validate_agent(name: str, cfg: Any) -> None:
    def bad(msg: str) -> XagentError:
        return XagentError("registry_invalid", f"agent '{name}': {msg}")

    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name):
        raise bad("invalid agent name")
    if not isinstance(cfg, dict):
        raise bad("entry must be an object")
    driver = DRIVERS.get(cfg.get("driver"))
    if driver is None:
        raise bad(f"unknown driver {cfg.get('driver')!r} (known: {', '.join(DRIVERS)})")
    exe = cfg.get("executable")
    if not ((isinstance(exe, str) and exe) or
            (isinstance(exe, list) and exe and all(isinstance(x, str) and x for x in exe))):
        raise bad("executable must be a string or a list of strings")
    models = cfg.get("models")
    if not (isinstance(models, list) and models and all(isinstance(m, str) and m for m in models)):
        raise bad("models must be a non-empty list of strings")
    if cfg.get("default_model") not in models:
        raise bad("default_model must be one of models")
    profiles = cfg.get("access_profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise bad("access_profiles must be a non-empty object")
    for pname, pargs in profiles.items():
        if pname not in ACCESS_LEVELS:
            raise bad(f"unknown access profile {pname!r} (known: {', '.join(ACCESS_LEVELS)})")
        if not (isinstance(pargs, list) and all(isinstance(x, str) for x in pargs)):
            raise bad(f"access profile {pname!r} must be a list of strings")
        problem = driver.check_profile_args(pargs)
        if problem:
            raise bad(f"access profile {pname!r}: {problem}")
    if cfg.get("default_access") not in profiles:
        raise bad("default_access must be one of access_profiles")
    timeout = cfg.get("default_timeout_s")
    if not (isinstance(timeout, int) and MIN_TIMEOUT_S <= timeout <= MAX_TIMEOUT_S):
        raise bad(f"default_timeout_s must be an integer from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S}")
    grace = cfg.get("kill_grace_s", 30)
    if not (isinstance(grace, (int, float)) and 0 <= grace <= 300):
        raise bad("kill_grace_s must be a number from 0 to 300")
    if not isinstance(cfg.get("driver_options", {}), dict):
        raise bad("driver_options must be an object")


def load_charter() -> tuple[str, dict]:
    try:
        raw = CHARTER_FILE.read_bytes()
    except OSError as exc:
        raise XagentError("registry_invalid", f"operating charter unreadable: {CHARTER_FILE}: {exc}") from None
    text = raw.decode("utf-8")
    match = re.search(r"\(v(\d+)\)", first_line(text))
    return text, {"version": match.group(1) if match else None, "sha256": sha256_bytes(raw)[:16]}


def compose_prompt(brief: str, charter: str | None, *, continuation: bool) -> str:
    if charter is None:
        prompt = brief
    elif continuation:
        prompt = f"{CONTINUATION_NOTE}\n\n---\n\n# Follow-up from Claude\n\n{brief.strip()}\n"
    else:
        prompt = f"{charter.strip()}\n\n---\n\n# Task brief\n\n{brief.strip()}\n"
    if prompt.startswith("-"):
        prompt = "\n" + prompt  # never let a prompt look like a command-line flag
    return prompt


# --------------------------------------------------------------------------- response analysis

CHARTER_SECTIONS = ("Summary", "Files changed", "Commands run", "Limitations",
                    "Infrastructure requests", "Open questions")
_NAMES = "|".join(re.escape(s) for s in CHARTER_SECTIONS)
_SECTION_HEADING_RES = [
    re.compile(rf"^[ \t]*#{{1,6}}[ \t]+(?:\*\*|__)?({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)?[ \t]*:?[ \t]*$()", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?(?:\*\*|__)({_NAMES})[ \t]*:?[ \t]*(?:\*\*|__)[ \t]*:?[ \t]*(.*)$", re.I),
    re.compile(rf"^[ \t]*(?:[-*+][ \t]+)?({_NAMES})[ \t]*:[ \t]*(.*)$", re.I),
]
_OTHER_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+\S")
_NONE_RE = re.compile(r"^(?:none|n/?a|nothing(?: to report)?|no limitations?|no issues)"
                      r"(?:\s*[.!]|\s*[-\u2013\u2014:;,]\s|\s*$)", re.I)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

DENIAL_PATTERNS = [
    ("permission", r"\bpermission (?:was |has been )?denied\b"),
    ("permission", r"\bauto[- ]?denied\b"),
    ("permission", r"\b(?:was|were|been|got|is|are) (?:automatically |auto[- ])?(?:denied|rejected|blocked)\b"),
    ("permission", r"\brequires? (?:user |explicit |manual )?(?:approval|confirmation)\b"),
    ("permission", r"\b(?:blocked|prevented|restricted) by (?:the )?(?:sandbox|policy|permissions?)\b"),
    ("permission", r"\bnot (?:allowed|permitted) to (?:run|execute|write|edit|modify|create|delete|access)\b"),
    ("permission", r"\baccess is denied\b|\boperation not permitted\b"),
    ("possibly_incomplete", r"\b(?:I|we) (?:could not|couldn't|cannot|can't|was unable to|am unable to|"
                            r"wasn't able to|was not able to) (?:run|execute|write|edit|modify|create|"
                            r"delete|access|install|commit|verify|complete|test)\b"),
]


def _canonical_section(name: str) -> str:
    for s in CHARTER_SECTIONS:
        if s.lower() == name.lower():
            return s
    return name


def split_sections(text: str) -> tuple[dict[str, str], str]:
    """Return the charter report sections and the remaining prose for heuristics.

    The remaining prose excludes fenced code, inline code, and the "Limitations"
    and "Infrastructure requests" sections, which are evaluated separately.
    """
    sections: dict[str, list[str]] = {}
    current: str | None = None
    prose: list[str] = []
    in_code = False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_code = not in_code
            continue
        if in_code:
            if current:
                sections[current].append(line)
            continue
        match = None
        for rx in _SECTION_HEADING_RES:
            match = rx.match(line)
            if match:
                break
        if match:
            current = _canonical_section(match.group(1))
            sections[current] = [match.group(2)] if match.group(2).strip() else []
            continue
        if current and _OTHER_HEADING_RE.match(line):
            current = None
        if current:
            sections[current].append(line)
        if current not in ("Limitations", "Infrastructure requests"):
            prose.append(_INLINE_CODE_RE.sub("", line))
    return {k: "\n".join(v).strip() for k, v in sections.items()}, "\n".join(prose)


def meaningful(body: str | None) -> str | None:
    """Return the section text unless it only says "none" (or is empty)."""
    if not body:
        return None
    lines = [re.sub(r"^[-*+\d.)\s]+", "", ln).strip() for ln in body.splitlines()]
    lines = [ln for ln in lines if ln]
    if not lines or all(_NONE_RE.match(ln) for ln in lines):
        return None
    return body.strip()


def heuristic_findings(text: str, source: str) -> list[dict]:
    findings, seen = [], set()
    for kind, pattern in DENIAL_PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            start, end = max(0, m.start() - 80), min(len(text), m.end() + 80)
            snippet = " ".join(text[start:end].split())
            if snippet in seen:
                continue
            seen.add(snippet)
            findings.append({"kind": kind, "basis": "heuristic",
                             "detail": f"{source} suggests a denied or incomplete action: \u00ab{snippet}\u00bb"})
            if len(findings) >= 5:
                return findings
    return findings


DENIAL_KEY_RE = re.compile(r"denial|denied|permission|blocked|rejected", re.I)


def json_denial_findings(data: dict) -> list[dict]:
    hits: list[tuple[str, Any]] = []

    def walk(obj: Any, path: str) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                p = f"{path}.{key}" if path else str(key)
                if DENIAL_KEY_RE.search(str(key)) and value not in (None, False, "", [], {}, 0):
                    hits.append((p, value))
                else:
                    walk(value, p)
        elif isinstance(obj, list):
            for i, value in enumerate(obj):
                walk(value, f"{path}[{i}]")

    walk({k: v for k, v in data.items() if k != "response"}, "")
    return [{"kind": "permission", "basis": "agent_json",
             "detail": f"agent JSON field {p} = {json.dumps(v, ensure_ascii=False)[:300]}"}
            for p, v in hits[:10]]


FALLBACK_RE = re.compile(r"fall(?:ing|s)?[ -]?back|sandbox\b.{0,40}\b(?:unavailable|not available|disabled)|"
                         r"mode\b.{0,40}\b(?:unavailable|not available)", re.I)


def stderr_findings(stderr_text: str) -> tuple[list[dict], list[str]]:
    text = stderr_text.strip()
    if not text:
        return [], []
    limitations = []
    for line in text.splitlines():
        if FALLBACK_RE.search(line):
            limitations.append({"kind": "mode_fallback", "basis": "stderr",
                                "detail": "agent CLI reported a mode or sandbox fallback: " + line.strip()[:300]})
            break
    limitations += heuristic_findings(text, "agent CLI stderr")
    warnings = [] if limitations else ["agent CLI wrote to stderr: " + text[-300:]]
    return limitations, warnings


# --------------------------------------------------------------------------- transcript

OK_STEP_STATUSES = {"DONE"}
DENY_STATUS_RE = re.compile(r"DENI|REJECT|BLOCK|PERMISSION|DISALLOW|FORBID", re.I)


def count_lines(path: Path | None) -> int:
    if path is None or not path.is_file():
        return 0
    with path.open("rb") as fh:
        return sum(1 for _ in fh)


def read_transcript(path: Path | None, offset: int) -> dict:
    if path is None:
        return {"available": False, "reason": "no conversation id or no transcript location configured"}
    if not path.is_file():
        return {"available": False, "reason": f"transcript not found at {path}"}
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return {"available": False, "reason": f"transcript unreadable: {exc}"}
    steps, unparsed = [], 0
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
            steps.append(step)
    return {"available": True, "path": str(path), "steps": steps, "unparsed_lines": unparsed}


def transcript_findings(transcript: dict, requested_model: str) -> tuple[list[dict], dict]:
    if not transcript.get("available"):
        return [], {"available": False, "reason": transcript.get("reason")}
    steps = transcript["steps"]
    findings = []
    for step in steps:
        status = str(step.get("status") or "")
        if status in OK_STEP_STATUSES:
            continue
        kind = "permission" if DENY_STATUS_RE.search(status) else "step_incomplete"
        findings.append({"kind": kind, "basis": "transcript",
                         "detail": f"step {step.get('step_index')} ({step.get('type')}) ended with "
                                   f"status {status or '(none)'}",
                         "evidence": step.get("content", "")[:200]})
    if len(findings) > 20:
        extra = len(findings) - 20
        findings = findings[:20] + [{"kind": "step_incomplete", "basis": "transcript",
                                     "detail": f"... and {extra} more steps not completed"}]
    models = sorted({str(s["model"]) for s in steps if s.get("model")})
    if models and requested_model not in models:
        findings.append({"kind": "model_mismatch", "basis": "transcript",
                         "detail": f"requested {requested_model}; transcript shows {', '.join(models)}"})
    summary = {"available": True, "steps": len(steps),
               "by_type": dict(Counter(str(s.get("type")) for s in steps)),
               "by_status": dict(Counter(str(s.get("status")) for s in steps)),
               "models": models}
    if transcript.get("unparsed_lines"):
        summary["unparsed_lines"] = transcript["unparsed_lines"]
    return findings, summary


# --------------------------------------------------------------------------- workspace evidence

ENV_DIR_CANDIDATES = (".venv", "venv", "env", "node_modules")
INFRA_DIRS = {".claude", ".gemini", ".agents", ".github", ".devcontainer"}
INFRA_FILES = (
    "requirements*.txt", "requirements*.in", "constraints*.txt", "pyproject.toml", "setup.py",
    "setup.cfg", "pipfile", "pipfile.lock", "poetry.lock", "uv.lock", "environment*.yml",
    "environment*.yaml", ".python-version", ".pre-commit-config.yaml", "package.json",
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", ".gitignore", ".gitattributes",
    ".gitmodules", "claude.md", "agents.md", "gemini.md",
)


def is_infra_path(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if any(p.lower() in INFRA_DIRS for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in INFRA_FILES)


class Git:
    def __init__(self, exe: str) -> None:
        self.exe = exe

    def run(self, args: list[str], cwd: Path) -> str | None:
        try:
            r = subprocess.run([self.exe, "-c", "core.quotepath=false", *args], cwd=str(cwd),
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=GIT_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else None


def find_git() -> Git | None:
    try:
        return Git(resolve_executable("git")[0])
    except XagentError:
        return None


def parse_status_z(raw: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    tokens = raw.split("\0")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if len(tok) < 4:
            i += 1
            continue
        code, path = tok[:2], tok[3:]
        entries[path] = code
        i += 2 if ("R" in code or "C" in code) else 1  # renames/copies carry the old path next
    return entries


def file_fingerprint(path: Path, cheap: bool) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    if path.is_dir():
        return f"dir:{st.st_mtime_ns}"
    if cheap or st.st_size > HASH_SIZE_LIMIT:
        return f"size:{st.st_size}:mtime:{st.st_mtime_ns}"
    try:
        return sha256_bytes(path.read_bytes())
    except OSError:
        return f"unreadable:{st.st_size}:{st.st_mtime_ns}"


def dir_fingerprint(path: Path) -> str | None:
    if not path.is_dir():
        return None
    try:
        items = sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in path.iterdir() if p.is_file())
    except OSError:
        return "unreadable"
    return sha256_bytes(repr(items).encode())[:16]


def env_fingerprint(path: Path) -> str:
    stamps = []
    for candidate in [path, *path.glob("Lib/site-packages"), *path.glob("lib/python*/site-packages")]:
        try:
            stamps.append((str(candidate.relative_to(path)), candidate.stat().st_mtime_ns))
        except OSError:
            continue
    return repr(stamps)


def take_snapshot(git: Git | None, workspace: Path) -> dict | None:
    if git is None:
        return None
    top_raw = git.run(["rev-parse", "--show-toplevel"], workspace)
    if top_raw is None:
        return None
    top = Path(top_raw.strip())
    status = git.run(["status", "--porcelain=v1", "-z", "--untracked-files=all"], top)
    if status is None:
        return None
    entries = parse_status_z(status)
    cheap = len(entries) > CHEAP_FINGERPRINT_ABOVE
    refs: dict[str, str] = {}
    for line in (git.run(["for-each-ref", "--format=%(refname) %(objectname)"], top) or "").splitlines():
        if " " in line:
            name, obj = line.rsplit(" ", 1)
            refs[name] = obj
    hooks_rel = (git.run(["rev-parse", "--git-path", "hooks"], top) or "").strip()
    return {
        "top": str(top),
        "head": (git.run(["rev-parse", "-q", "--verify", "HEAD"], top) or "").strip() or None,
        "branch": (git.run(["symbolic-ref", "-q", "--short", "HEAD"], top) or "").strip() or None,
        "refs": refs,
        "config": sha256_bytes((git.run(["config", "--local", "--list"], top) or "").encode())[:16],
        "hooks": dir_fingerprint(top / hooks_rel) if hooks_rel else None,
        "entries": entries,
        "files": {p: file_fingerprint(top / p, cheap) for p in entries},
        "env": {d: env_fingerprint(top / d) for d in ENV_DIR_CANDIDATES if (top / d).is_dir()},
    }


def _short(obj: str | None) -> str:
    return obj[:10] if obj else "(none)"


def diff_snapshots(before: dict | None, after: dict | None, access: str,
                   home: Path) -> tuple[dict, list[dict]]:
    if before is None or after is None:
        return ({"tracked": False,
                 "reason": "the workspace is not inside a Git repository (or Git is unavailable), "
                           "so file changes were not tracked"}, [])
    top = Path(after["top"])
    paths = set(before["entries"]) | set(after["entries"])
    changed = sorted(
        p for p in paths
        if (before["entries"].get(p), before["files"].get(p)) != (after["entries"].get(p), after["files"].get(p))
        and not is_within(top / p, home)
    )
    findings: list[dict] = []

    def governance(detail: str) -> None:
        findings.append({"kind": "governance", "basis": "workspace_evidence", "detail": detail})

    if before["head"] != after["head"]:
        governance(f"HEAD moved {_short(before['head'])} -> {_short(after['head'])} "
                   "(a commit, reset, merge or checkout happened during the run)")
    if before["branch"] != after["branch"]:
        governance(f"current branch changed: {before['branch']} -> {after['branch']}")
    ref_changes = []
    for name in sorted(set(before["refs"]) | set(after["refs"])):
        old, new = before["refs"].get(name), after["refs"].get(name)
        if old == new:
            continue
        if after["branch"] and name == f"refs/heads/{after['branch']}" and new == after["head"]:
            continue  # already reported as "HEAD moved"
        ref_changes.append(f"{name} ({'added' if old is None else 'removed' if new is None else 'updated'})")
    if ref_changes:
        governance("Git references changed: " + ", ".join(ref_changes[:10]))
    if before["config"] != after["config"]:
        governance("the repository's Git configuration changed")
    if before["hooks"] != after["hooks"]:
        governance("Git hooks changed")
    for d in sorted(set(before["env"]) | set(after["env"])):
        if before["env"].get(d) != after["env"].get(d):
            governance(f"environment directory {d}/ changed (possible package installation)")
    infra = [p for p in changed if is_infra_path(p)]
    if infra:
        governance("infrastructure files changed: " + ", ".join(infra[:10]))
    if access == "read-only" and changed:
        governance(f"{len(changed)} file(s) changed during a read-only run")
    changes = {
        "tracked": True,
        "repository": str(top),
        "attribution": "changes observed during the run; changes made at the same time by "
                       "Claude or the user cannot be told apart",
        "changed_count": len(changed),
        "changed_paths": changed[:MAX_LISTED_PATHS],
        "head_before": before["head"], "head_after": after["head"],
        "branch_before": before["branch"], "branch_after": after["branch"],
    }
    return changes, findings


# --------------------------------------------------------------------------- runs

@dataclass
class RunSpec:
    agent_name: str
    cfg: dict
    model: str
    access: str
    timeout_s: int
    workspace: Path
    add_dirs: list[str]
    label: str | None
    use_charter: bool
    brief_text: str
    conversation_id: str | None = None
    parent_run_id: str | None = None

    @property
    def driver(self) -> AgyDriver:
        return DRIVERS[self.cfg["driver"]]


def new_run_id(agent: str) -> str:
    return f"{_dt.datetime.now():%Y%m%d-%H%M%S}-{agent}-{secrets.token_hex(2)}"


def run_dir_for(home: Path, run_id: str) -> Path:
    m = RUN_ID_RE.match(run_id)
    if not m:
        raise XagentError("usage_error", f"not a run id: {run_id!r}")
    day = m.group(1)
    return home / "runs" / f"{day[:4]}-{day[4:6]}-{day[6:]}" / run_id


def read_brief(path: Path) -> str:
    if not path.is_file():
        raise XagentError("usage_error", f"brief file not found: {path}")
    data = path.read_bytes()
    if len(data) > MAX_BRIEF_BYTES:
        raise XagentError("usage_error", f"brief file is larger than {MAX_BRIEF_BYTES} bytes: {path}")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise XagentError("usage_error", f"brief file is not valid UTF-8 ({exc}): {path}") from None
    if "\x00" in text:
        raise XagentError("usage_error", f"brief file contains NUL characters: {path}")
    if not text.strip():
        raise XagentError("usage_error", f"brief file is empty: {path}")
    return text


def resolve_workspace(arg: str | None) -> Path:
    if arg:
        path = Path(arg).expanduser()
        if not path.is_dir():
            raise XagentError("usage_error", f"workspace is not a directory: {arg}")
        return path.resolve()
    cwd = Path.cwd()
    git = find_git()
    top = git.run(["rev-parse", "--show-toplevel"], cwd) if git else None
    return Path(top.strip()).resolve() if top else cwd.resolve()


def resolve_dirs(dirs: list[str] | None) -> list[str]:
    out = []
    for d in dirs or []:
        path = Path(d).expanduser()
        if not path.is_dir():
            raise XagentError("usage_error", f"--add-dir is not a directory: {d}")
        out.append(str(path.resolve()))
    return out


def cmdline_length(argv: list[str]) -> int:
    if IS_WINDOWS:
        return len(subprocess.list2cmdline(argv).encode("utf-16-le")) // 2
    return sum(len(a.encode("utf-8")) + 1 for a in argv)


def plan_command(spec: RunSpec, exe: list[str], prompt: str, run_dir: Path) -> tuple[list[str], str, str]:
    """Choose how the prompt travels: as one argument, or through prompt.md."""
    common = {"model": spec.model, "profile_args": spec.cfg["access_profiles"][spec.access],
              "conversation_id": spec.conversation_id, "timeout_s": spec.timeout_s}
    argv = spec.driver.build_command(exe, prompt_arg=prompt, add_dirs=spec.add_dirs, **common)
    if cmdline_length(argv) <= MAX_INLINE_CMDLINE:
        return argv, "argv", prompt
    pointer = FILE_POINTER_TEMPLATE.format(path=run_dir / "prompt.md")
    argv = spec.driver.build_command(exe, prompt_arg=pointer, add_dirs=[*spec.add_dirs, str(run_dir)], **common)
    if cmdline_length(argv) > MAX_INLINE_CMDLINE:
        raise XagentError("usage_error", "the command line is too long even with the prompt in a "
                                         "file (too many or too long --add-dir paths)")
    return argv, "file", pointer


def displayed_argv(argv: list[str], prompt_arg: str, transport: str) -> list[str]:
    if transport == "file":
        return list(argv)
    return [f"<prompt: {len(prompt_arg)} characters, see prompt.md>" if a is prompt_arg else a for a in argv]


def classify_error(proc: ProcResult, data: dict | None, stderr_text: str,
                   spec: RunSpec, grace: float) -> XagentError | None:
    agent_err = AgyDriver.agent_error(data)
    status = (data or {}).get("status")
    evidence = " ".join(filter(None, [agent_err, stderr_text[-2000:], str(status or "")]))
    cause = suspect_cause(evidence)
    retryable = cause in ("timeout", "quota", "network")
    if proc.timed_out:
        return XagentError("timeout", f"no result within {spec.timeout_s} s plus {grace:g} s grace; "
                                      "the agent's process tree was stopped", retryable=True)
    if proc.returncode != 0:
        msg = agent_err or first_line(stderr_text) or "no error message"
        if cause == "timeout":
            return XagentError("timeout", f"agent CLI exited with code {proc.returncode}: {msg}",
                               basis="heuristic", suspected_cause=cause, retryable=True)
        return XagentError("agent_cli_error", f"agent CLI exited with code {proc.returncode}: {msg}",
                           suspected_cause=cause, retryable=retryable)
    if data is None:
        return XagentError("invalid_output", "the agent CLI's output was not the expected JSON object",
                           suspected_cause=cause)
    if status != "SUCCESS":
        msg = f"agent reported status {status!r}" + (f": {agent_err}" if agent_err else "")
        if cause == "timeout":
            return XagentError("timeout", msg, basis="heuristic", suspected_cause=cause, retryable=True)
        return XagentError("agent_failed", msg, suspected_cause=cause, retryable=retryable)
    return None


def truncate_for_echo(result: dict) -> dict:
    shown = dict(result)
    response = shown.get("response")
    if isinstance(response, str) and len(response) > ECHO_LIMIT:
        shown["response"] = (response[:ECHO_LIMIT] + f"\n\n[... truncated: {len(response)} characters "
                             f"in total; full text: xagent show {result['run_id']} --part response]")
        shown["response_truncated"] = True
    return shown


def append_index(home: Path, result: dict) -> None:
    entry = {
        "run_id": result["run_id"], "parent_run_id": result.get("parent_run_id"),
        "started": result["timing"].get("started"), "agent": result["agent"], "model": result["model"],
        "access": result["access"], "workspace": result["workspace"], "label": result.get("label"),
        "outcome": result["outcome"], "exit_code": result["exit_code"],
        "error_kind": (result.get("error") or {}).get("kind"),
        "limitation_kinds": sorted({l["kind"] for l in result.get("limitations", [])}),
        "conversation_id": result.get("conversation_id"),
        "total_tokens": (result.get("usage") or {}).get("total_tokens"),
        "wall_s": result["timing"].get("wall_s"), "run_dir": result["run_dir"],
    }
    with (home / "runs.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def execute(spec: RunSpec, dry_run: bool) -> int:
    driver = spec.driver
    exe = resolve_executable(spec.cfg["executable"])
    charter_text, charter_meta = load_charter() if spec.use_charter else (None, None)
    prompt = compose_prompt(spec.brief_text, charter_text, continuation=bool(spec.conversation_id))
    home = xagent_home()
    run_id = new_run_id(spec.agent_name)
    run_dir = run_dir_for(home, run_id)
    argv, transport, prompt_arg = plan_command(spec, exe, prompt, run_dir)
    shown = displayed_argv(argv, prompt_arg, transport)
    grace = float(spec.cfg.get("kill_grace_s", 30))

    if dry_run:
        print_json({"schema": "xagent.dry_run/1", "dry_run": True, "agent": spec.agent_name,
                    "model": spec.model, "access": spec.access, "workspace": str(spec.workspace),
                    "add_dirs": spec.add_dirs, "timeout_s": spec.timeout_s, "transport": transport,
                    "prompt_chars": len(prompt), "charter": charter_meta,
                    "conversation_id": spec.conversation_id, "parent_run_id": spec.parent_run_id,
                    "argv": shown, "cwd": str(spec.workspace),
                    "run_dir": f"{run_dir} (not created in a dry run)"})
        return EXIT_OK

    run_dir.mkdir(parents=True, exist_ok=False)
    started = now_iso()
    write_text_exact(run_dir / "brief.md", spec.brief_text)
    write_text_exact(run_dir / "prompt.md", prompt)
    write_json(run_dir / "invocation.json", {
        "run_id": run_id, "parent_run_id": spec.parent_run_id, "started": started,
        "argv": shown, "cwd": str(spec.workspace), "transport": transport,
        "timeout_s": spec.timeout_s, "kill_grace_s": grace, "charter": charter_meta,
        "registry": os.environ.get("XAGENT_REGISTRY") or str(DEFAULT_REGISTRY),
        "xagent": XAGENT_VERSION, "python": platform.python_version(), "platform": platform.platform(),
    })
    base = {
        "schema": RESULT_SCHEMA, "run_id": run_id, "parent_run_id": spec.parent_run_id,
        "label": spec.label, "agent": spec.agent_name, "driver": driver.name, "model": spec.model,
        "access": spec.access, "workspace": str(spec.workspace), "add_dirs": spec.add_dirs,
        "transport": transport, "run_dir": str(run_dir),
    }
    try:
        result = _execute_run(spec, exe, argv, run_dir, home, grace, started, charter_meta, base)
    except Exception as exc:  # report, never swallow
        error = {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}", "basis": "confirmed",
                 "suspected_cause": None, "retryable": False, "traceback": traceback.format_exc()[-4000:]}
        if isinstance(exc, XagentError):
            error = exc.to_dict()
        result = {**base, "outcome": "failed",
                  "exit_code": ERROR_EXIT.get(error["kind"], EXIT_INTERNAL),
                  "conversation_id": spec.conversation_id, "agent_status": None, "response": None,
                  "response_truncated": False, "limitations": [], "infrastructure_requests": None,
                  "error": error, "workspace_changes": None, "transcript": None, "usage": None,
                  "timing": {"started": started}, "versions": {"xagent": XAGENT_VERSION},
                  "warnings": []}
    write_json(run_dir / "result.json", result)
    append_index(home, result)
    print_json(truncate_for_echo(result))
    return result["exit_code"]


def _execute_run(spec: RunSpec, exe: list[str], argv: list[str], run_dir: Path, home: Path,
                 grace: float, started: str, charter_meta: dict | None, base: dict) -> dict:
    driver = spec.driver
    warnings: list[str] = []
    cli_version, version_warning = driver.version(exe)
    if version_warning:
        warnings.append(version_warning)
    options = spec.cfg.get("driver_options", {})
    offset = count_lines(driver.transcript_path(options, spec.conversation_id)) if spec.conversation_id else 0
    git = find_git()
    before = take_snapshot(git, spec.workspace)

    proc = run_process(argv, spec.workspace, spec.timeout_s + grace)
    warnings += proc.warnings

    after = take_snapshot(git, spec.workspace)
    (run_dir / "stdout.raw").write_bytes(proc.stdout)
    (run_dir / "stderr.txt").write_bytes(proc.stderr)
    stdout_text = decode_utf8(proc.stdout, "agent stdout", warnings)
    stderr_text = decode_utf8(proc.stderr, "agent stderr", warnings)
    data, parse_warnings = driver.parse_output(stdout_text)
    warnings += parse_warnings

    error = classify_error(proc, data, stderr_text, spec, grace)
    data = data or {}
    conversation_id = data.get("conversation_id") or spec.conversation_id
    response = data.get("response") if isinstance(data.get("response"), str) else None
    if response is not None:
        write_text_exact(run_dir / "response.md", response)

    limitations: list[dict] = []
    transcript = read_transcript(driver.transcript_path(options, conversation_id), offset)
    t_findings, t_summary = transcript_findings(transcript, spec.model)
    limitations += t_findings
    if not t_summary.get("available"):
        warnings.append("transcript unavailable, so denied steps and the model used could not be "
                        f"verified: {t_summary.get('reason')}")
    limitations += json_denial_findings(data)
    s_limits, s_warnings = stderr_findings(stderr_text)
    limitations += s_limits
    warnings += s_warnings

    infrastructure_requests = None
    if response is not None:
        sections, prose = split_sections(response)
        self_reported = meaningful(sections.get("Limitations"))
        if self_reported:
            limitations.append({"kind": "self_reported", "basis": "agent_report", "detail": self_reported[:1500]})
        infrastructure_requests = meaningful(sections.get("Infrastructure requests"))
        if spec.use_charter and "Limitations" not in sections:
            warnings.append("the reply does not contain the charter's report sections, so no "
                            "self-reported limitations could be read")
        limitations += heuristic_findings(prose, "response text")
        if error is None and not response.strip():
            limitations.append({"kind": "empty_response", "basis": "agent_json",
                                "detail": "the agent reported success but returned an empty response"})
    agent_err = AgyDriver.agent_error(data)
    if error is None and agent_err:
        limitations.append({"kind": "agent_error_field", "basis": "agent_json",
                            "detail": f"status SUCCESS but the JSON carries an error: {agent_err[:300]}"})

    changes, g_findings = diff_snapshots(before, after, spec.access, home)
    limitations += g_findings
    if not changes.get("tracked"):
        warnings.append(changes["reason"])

    if error is not None:
        outcome, exit_code = "failed", error.exit_code
    elif limitations:
        outcome, exit_code = "success_with_limitations", EXIT_LIMITATIONS
    else:
        outcome, exit_code = "success", EXIT_OK
    error_dict = None
    if error is not None:
        error_dict = error.to_dict()
        error_dict["stderr_tail"] = stderr_text[-2000:]
    return {
        **base,
        "outcome": outcome, "exit_code": exit_code,
        "conversation_id": conversation_id, "agent_status": data.get("status"),
        "response": response, "response_truncated": False,
        "limitations": limitations, "infrastructure_requests": infrastructure_requests,
        "error": error_dict, "workspace_changes": changes, "transcript": t_summary,
        "usage": data.get("usage"),
        "timing": {"started": started, "wall_s": proc.wall_s,
                   "agent_s": data.get("duration_seconds"), "num_turns": data.get("num_turns")},
        "versions": {"xagent": XAGENT_VERSION, "agent_cli": cli_version, "charter": charter_meta},
        "warnings": warnings,
    }


# --------------------------------------------------------------------------- commands

def cmd_run(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    agents = registry["agents"]
    if args.agent not in agents:
        raise XagentError("policy_refused", f"unknown agent '{args.agent}' (registered: {', '.join(sorted(agents))})")
    cfg = agents[args.agent]
    model = args.model or cfg["default_model"]
    if model not in cfg["models"]:
        raise XagentError("policy_refused", f"model '{model}' is not allowed for {args.agent} "
                                            f"(allowed: {', '.join(cfg['models'])})")
    access = args.access or cfg["default_access"]
    if access not in cfg["access_profiles"]:
        raise XagentError("policy_refused", f"access level '{access}' is not defined for {args.agent}")
    timeout_s = args.timeout if args.timeout is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    spec = RunSpec(agent_name=args.agent, cfg=cfg, model=model, access=access, timeout_s=timeout_s,
                   workspace=resolve_workspace(args.workspace), add_dirs=resolve_dirs(args.add_dir),
                   label=args.label, use_charter=not args.no_charter,
                   brief_text=read_brief(Path(args.brief_file)))
    return execute(spec, args.dry_run)


def load_result(home: Path, run_id: str) -> dict:
    path = run_dir_for(home, run_id) / "result.json"
    if not path.is_file():
        raise XagentError("usage_error", f"run not found: {run_id} (looked in {path.parent})")
    return json.loads(path.read_text(encoding="utf-8"))


def cmd_continue(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    parent = load_result(xagent_home(), args.run_id)
    if not parent.get("conversation_id"):
        raise XagentError("policy_refused", f"run {args.run_id} has no conversation id to continue")
    agent = parent.get("agent")
    cfg = registry["agents"].get(agent)
    if cfg is None:
        raise XagentError("policy_refused", f"agent '{agent}' of run {args.run_id} is no longer registered")
    if parent.get("model") not in cfg["models"] or parent.get("access") not in cfg["access_profiles"]:
        raise XagentError("policy_refused", "the parent run's model or access level is no longer allowed")
    workspace = Path(parent["workspace"])
    if not workspace.is_dir():
        raise XagentError("usage_error", f"the parent run's workspace no longer exists: {workspace}")
    timeout_s = args.timeout if args.timeout is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    charter_used = bool((parent.get("versions") or {}).get("charter"))
    spec = RunSpec(agent_name=agent, cfg=cfg, model=parent["model"], access=parent["access"],
                   timeout_s=timeout_s, workspace=workspace, add_dirs=resolve_dirs(parent.get("add_dirs")),
                   label=args.label or parent.get("label"), use_charter=charter_used,
                   brief_text=read_brief(Path(args.brief_file)),
                   conversation_id=parent["conversation_id"], parent_run_id=parent["run_id"])
    return execute(spec, args.dry_run)


SHOW_PARTS = {"result": "result.json", "response": "response.md", "brief": "brief.md",
              "prompt": "prompt.md", "invocation": "invocation.json", "stdout": "stdout.raw",
              "stderr": "stderr.txt"}


def cmd_show(args: argparse.Namespace) -> int:
    run_dir = run_dir_for(xagent_home(), args.run_id)
    path = run_dir / SHOW_PARTS[args.part]
    if not run_dir.is_dir():
        raise XagentError("usage_error", f"run not found: {args.run_id}")
    if not path.is_file():
        raise XagentError("usage_error", f"run {args.run_id} has no {args.part} ({path.name} missing)")
    sys.stdout.write(path.read_bytes().decode("utf-8", errors="replace"))
    sys.stdout.flush()
    return EXIT_OK


def cmd_list(args: argparse.Namespace) -> int:
    index = xagent_home() / "runs.jsonl"
    entries = []
    if index.is_file():
        for line in index.read_text(encoding="utf-8").splitlines():
            try:
                entries.append(json.loads(line))
            except ValueError:
                continue
    print_json(entries[-args.last:] if args.last > 0 else entries)
    return EXIT_OK


def cmd_agents(args: argparse.Namespace) -> int:
    registry, path = load_registry()
    out = {"registry": str(path), "agents": {}}
    for name, cfg in registry["agents"].items():
        try:
            exe = resolve_executable(cfg["executable"])[0]
        except XagentError as exc:
            exe = f"NOT AVAILABLE: {exc.message}"
        out["agents"][name] = {
            "display_name": cfg.get("display_name"), "driver": cfg["driver"], "executable": exe,
            "default_model": cfg["default_model"], "models": cfg["models"],
            "default_access": cfg["default_access"], "access_profiles": cfg["access_profiles"],
            "default_timeout_s": cfg["default_timeout_s"], "notes": cfg.get("notes"),
        }
    print_json(out)
    return EXIT_OK


def cmd_doctor(args: argparse.Namespace) -> int:
    report: dict[str, Any] = {
        "xagent": XAGENT_VERSION,
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "platform": platform.platform(),
        "stdout_encoding": getattr(sys.stdout, "encoding", None),
    }
    ok = True
    home = xagent_home()
    try:
        home.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=home, prefix=".doctor-", delete=True):
            pass
        report["home"] = {"path": str(home), "writable": True}
    except OSError as exc:
        ok = False
        report["home"] = {"path": str(home), "writable": False, "detail": str(exc)}
    try:
        _, charter_meta = load_charter()
        report["charter"] = charter_meta
    except XagentError as exc:
        ok = False
        report["charter"] = {"error": exc.message}
    git = find_git()
    report["git"] = git.exe if git else None
    try:
        registry, path = load_registry()
        report["registry"] = {"path": str(path), "valid": True}
    except XagentError as exc:
        report["registry"] = {"valid": False, "detail": exc.message}
        report["ok"] = False
        print_json(report)
        return EXIT_INTERNAL
    report["agents"] = {}
    for name, cfg in registry["agents"].items():
        if args.agent and name != args.agent:
            continue
        entry: dict[str, Any] = {}
        try:
            exe = resolve_executable(cfg["executable"])
            entry["executable"] = exe[0]
            driver = DRIVERS[cfg["driver"]]
            entry["version"], warning = driver.version(exe)
            if warning:
                entry["version_warning"] = warning
            entry["sign_in_and_models"] = driver.health(exe, cfg["default_model"])
            entry["ok"] = bool(entry["version"]) and entry["sign_in_and_models"]["ok"]
        except XagentError as exc:
            entry = {"ok": False, "error": exc.message}
        ok = ok and entry["ok"]
        report["agents"][name] = entry
    report["ok"] = ok
    print_json(report)
    return EXIT_OK if ok else EXIT_INTERNAL


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # report usage errors as JSON too
        raise XagentError("usage_error", message)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xagent", description="Invocation Adapter for external agent CLIs.")
    parser.add_argument("--version", action="version", version=f"xagent {XAGENT_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run a task with an external agent")
    p.add_argument("agent", help="registered agent name, e.g. neon")
    p.add_argument("--brief-file", required=True, help="UTF-8 file with the task brief")
    p.add_argument("--model", help="model id (must be allowed in the registry)")
    p.add_argument("--access", choices=ACCESS_LEVELS, help="access profile (default from the registry)")
    p.add_argument("--workspace", help="agent working directory (default: Git top level of the current directory)")
    p.add_argument("--add-dir", action="append", help="additional directory the agent may use (repeatable)")
    p.add_argument("--timeout", type=int, help="seconds before the agent CLI stops the turn")
    p.add_argument("--label", help="short label stored with the run")
    p.add_argument("--no-charter", action="store_true", help="send the brief without the operating charter (diagnostics only)")
    p.add_argument("--dry-run", action="store_true", help="show the planned command without running it")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("continue", help="send a follow-up in the conversation of an earlier run")
    p.add_argument("run_id")
    p.add_argument("--brief-file", required=True)
    p.add_argument("--timeout", type=int)
    p.add_argument("--label")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_continue)

    p = sub.add_parser("show", help="print part of a run record")
    p.add_argument("run_id")
    p.add_argument("--part", choices=sorted(SHOW_PARTS), default="result")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("list", help="list recent runs")
    p.add_argument("--last", type=int, default=20)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("agents", help="show the agent registry")
    p.set_defaults(func=cmd_agents)

    p = sub.add_parser("doctor", help="check Python, records folder, registry and agent CLIs")
    p.add_argument("agent", nargs="?")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    if sys.version_info < (3, 10):
        sys.stderr.write("xagent needs Python 3.10 or later\n")
        return EXIT_INTERNAL
    try:
        args = build_parser().parse_args(argv)
        return args.func(args)
    except XagentError as exc:
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": exc.exit_code,
                    "error": exc.to_dict()})
        return exc.exit_code
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # unexpected: report with traceback, never hide
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": EXIT_INTERNAL,
                    "error": {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}",
                              "basis": "confirmed", "suspected_cause": None, "retryable": False,
                              "traceback": traceback.format_exc()[-4000:]}})
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
