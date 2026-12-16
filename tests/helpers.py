"""Shared helpers for the offline xagent tests.

Each test gets a Sandbox: a temporary folder holding the run records (XAGENT_HOME),
a test registry whose "neon" agent is the fake agy, and a workspace that is a
fresh Git repository. Nothing outside the temporary folder is touched, and no
real agent CLI is started.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
XAGENT = SCRIPTS / "xagent.py"
FAKE_AGY = ROOT / "tests" / "fakes" / "fake_agy.py"
CHARTER = ROOT / "src" / "external-agents" / "config" / "charter.md"
GIT_ID = ["-c", "user.name=xagent-test", "-c", "user.email=xagent-test@example.invalid"]


def import_lib(module: str):
    """Import a module of the adapter package (xagent_lib) from the source tree.

    Bytecode writing is switched off first, as in the entry script, so the tests
    leave no __pycache__ in the skill folder.
    """
    sys.dont_write_bytecode = True
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    return importlib.import_module(f"xagent_lib.{module}")


def remove_tree(path: Path) -> None:
    """Delete a test folder, including Git's read-only object files on Windows.

    Errors are not ignored: a folder that cannot be removed fails the test run.
    """
    def make_writable_and_retry(func, target, *_):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=make_writable_and_retry)
    else:
        shutil.rmtree(path, onerror=make_writable_and_retry)


def git_available() -> bool:
    return shutil.which("git") is not None


def run_git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", *GIT_ID, *args], cwd=cwd, capture_output=True, check=True)
    return r.stdout.decode("utf-8", "replace")


@dataclass
class Result:
    code: int
    data: dict | list | None
    stdout: str
    stderr: str


class Sandbox:
    def __init__(self, testcase, *, git: bool = True, agent_overrides: dict | None = None) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-test-"))
        testcase.addCleanup(remove_tree, self.dir)
        self.home = self.dir / "home"
        self.claude_dir = self.dir / "claude-config"
        self.ws = self.dir / "workspace"
        self.ws.mkdir()
        self.argv_out = self.dir / "fake_argv.json"
        self.pid_file = self.dir / "pids.txt"
        self.transcript_template = str(self.dir / "brain" / "{conversation_id}" / "transcript.jsonl")
        agent = {
            "display_name": "Fake Neon", "driver": "agy",
            "executable": [sys.executable, "-I", str(FAKE_AGY)],
            "default_model": "gemini-4-neon-high",
            "models": ["gemini-4-neon-low", "gemini-4-neon-high"],
            "default_access": "develop",
            "access_profiles": {"develop": ["--mode", "auto", "--sandbox"],
                                "read-only": ["--mode", "plan", "--sandbox"]},
            "default_timeout_s": 60, "kill_grace_s": 1,
            "driver_options": {"transcript_path": self.transcript_template},
        }
        agent.update(agent_overrides or {})
        self.registry = self.dir / "agents.json"
        self.write_registry({"schema": "xagent.registry/1", "agents": {"neon": agent}})
        if git:
            run_git(self.ws, "init", "-q", "-b", "main")
            (self.ws / "README.md").write_text("test workspace\n", encoding="utf-8")
            run_git(self.ws, "add", "README.md")
            run_git(self.ws, "commit", "-q", "-m", "initial")

    def write_registry(self, data: dict) -> None:
        self.registry.write_text(json.dumps(data), encoding="utf-8")

    def env(self, scenario: str, extra: dict | None = None) -> dict:
        env = dict(os.environ)
        env.update({"XAGENT_HOME": str(self.home), "XAGENT_REGISTRY": str(self.registry),
                    # Claude's user settings are read for additionalDirectories: use a test folder
                    "CLAUDE_CONFIG_DIR": str(self.claude_dir),
                    "FAKE_AGY_SCENARIO": scenario, "FAKE_AGY_ARGV_OUT": str(self.argv_out),
                    "FAKE_AGY_PID_FILE": str(self.pid_file),
                    "FAKE_AGY_TRANSCRIPT_TEMPLATE": self.transcript_template})
        env.update(extra or {})
        return env

    def brief(self, text: str, name: str = "brief.md") -> Path:
        path = self.dir / name
        path.write_bytes(text.encode("utf-8"))
        return path

    def xagent(self, *args: str, scenario: str = "success", cwd: Path | None = None,
               env_extra: dict | None = None, timeout: float = 120,
               script: Path = XAGENT) -> Result:
        r = subprocess.run([sys.executable, "-I", str(script), *args], cwd=cwd or self.ws,
                           env=self.env(scenario, env_extra), capture_output=True, timeout=timeout)
        stdout = r.stdout.decode("utf-8")  # strict on purpose: xagent must always write UTF-8
        try:
            data = json.loads(stdout)
        except ValueError:
            data = None
        return Result(r.returncode, data, stdout, r.stderr.decode("utf-8", "replace"))

    def run(self, brief_text: str = "Do the task.", *extra: str, scenario: str = "success", **kw) -> Result:
        return self.xagent("run", "neon", "--brief-file", str(self.brief(brief_text)), *extra,
                           scenario=scenario, **kw)

    def fake_argv(self) -> dict:
        return json.loads(self.argv_out.read_text(encoding="utf-8"))

    def run_dir(self, result: Result) -> Path:
        return Path(result.data["run_dir"])


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.GetExitCodeProcess.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            return bool(k32.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def wait_until(predicate, timeout: float = 10.0, interval: float = 0.1) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return predicate()


def force_kill(pid: int) -> None:
    """Test cleanup only: make sure no fake process survives a failed test."""
    if not pid_alive(pid):
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass
