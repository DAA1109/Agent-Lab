"""Shared helpers for the offline xagent tests.

Each test gets a Sandbox: a temporary folder holding the run records (XAGENT_HOME),
a test registry whose "neon" agent is the fake agy (and, with codex=True, whose "codex"
agent is the real registry entry with the fake Codex CLI as its executable), a workspace
that is a fresh Git repository, and a synthetic Claude configuration folder (CLAUDE_CONFIG_DIR) with its
own CLAUDE.md and a reviewed policy baseline. With codex=True, the two user folders (LOCALAPPDATA, USERPROFILE)
are inside it too, because xagent looks there for the codex-lab launcher and the default .codex. Nothing outside
the temporary folder is touched, the user's real CLAUDE.md is never read, and no real agent CLI is started.
"""

from __future__ import annotations

import hashlib
import importlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "src" / "external-agents" / "scripts"
XAGENT = SCRIPTS / "xagent.py"
FAKE_AGY = ROOT / "tests" / "fakes" / "fake_agy.py"
FAKE_CODEX = ROOT / "tests" / "fakes" / "fake_codex.py"
REAL_REGISTRY = ROOT / "src" / "external-agents" / "config" / "agents.json"
CHARTER = ROOT / "src" / "external-agents" / "config" / "charter.md"
CODEX_CONFIG = ROOT / "examples" / "codex-cli" / "config.toml"   # the standard configuration
SYNTHETIC_POLICY = "# Synthetic global instructions\n\n- Rule one: test rule.\n"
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


def import_tool(module: str):
    """Import a script of tools/ (install, replacement), as import_lib does for the adapter."""
    sys.dont_write_bytecode = True
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    return importlib.import_module(module)


def digests(folder: Path) -> dict[str, str]:
    """Every file below a folder with its SHA-256: equal before and after means byte for byte unchanged."""
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def let_everyone_read(folder: Path) -> None:
    """A rule that what is created in this folder takes over, and a private temporary folder does not have."""
    subprocess.run(["icacls", str(folder), "/grant", "*S-1-1-0:(OI)(CI)(RX)"], capture_output=True, check=True)


def permissions(path: Path) -> list[str]:
    """The access rules of a file or folder, as icacls lists them."""
    out = subprocess.run(["icacls", str(path)], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    return [line.replace(str(path), "").strip() for line in out.splitlines() if ":(" in line]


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
    def __init__(self, testcase, *, git: bool = True, agent_overrides: dict | None = None,
                 policy: bool = True, codex: bool = False, codex_overrides: dict | None = None) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-test-"))
        testcase.addCleanup(remove_tree, self.dir)
        self.home = self.dir / "home"
        self.claude_dir = self.dir / "claude-config"
        self.claude_dir.mkdir()
        self.policy_file = self.claude_dir / "CLAUDE.md"
        self.policy_file.write_text(SYNTHETIC_POLICY, encoding="utf-8", newline="\n")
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
        agents = {"neon": agent}
        self.codex_home = self.dir / "codex-home"
        self.local, self.profile = self.dir / "local", self.dir / "profile"
        self.user_folders: dict[str, str] = {}
        if codex:
            # The real entry (models, efforts, access profiles, environment_remove), with the fake
            # CLI and a test CODEX_HOME, deployed with the standard configuration. Nothing reaches the
            # real Codex installation or the real launcher.
            self.user_folders = {"LOCALAPPDATA": str(self.local), "USERPROFILE": str(self.profile)}
            self.codex_home.mkdir()
            shutil.copyfile(CODEX_CONFIG, self.codex_home / "config.toml")
            real = json.loads(REAL_REGISTRY.read_text(encoding="utf-8"))["agents"]["codex"]
            real.update({"executable": [sys.executable, "-I", str(FAKE_CODEX)],
                         "environment": {"CODEX_HOME": str(self.codex_home)}, "kill_grace_s": 1})
            real.update(codex_overrides or {})
            agents["codex"] = real
        self.registry = self.dir / "agents.json"
        self.write_registry({"schema": "xagent.registry/1", "agents": agents})
        if git:
            run_git(self.ws, "init", "-q", "-b", "main")
            (self.ws / "README.md").write_text("test workspace\n", encoding="utf-8")
            run_git(self.ws, "add", "README.md")
            run_git(self.ws, "commit", "-q", "-m", "initial")
        if policy:
            self.accept_policy()

    @contextmanager
    def policy_env(self):
        """The sandbox's environment for in-process calls of the policy module."""
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.claude_dir)}):
            os.environ.pop("XAGENT_POLICY_CONFIG", None)
            yield import_lib("policy")

    def accept_policy(self, note: str = "synthetic baseline for the offline tests") -> dict:
        """Record the sandbox's current policy state as reviewed (in-process, no subprocess)."""
        with self.policy_env() as policy:
            return policy.accept(self.home, note)

    def write_registry(self, data: dict) -> None:
        self.registry.write_text(json.dumps(data), encoding="utf-8")

    def env(self, scenario: str, extra: dict | None = None) -> dict:
        env = dict(os.environ)
        env.update({"XAGENT_HOME": str(self.home), "XAGENT_REGISTRY": str(self.registry),
                    # Claude's user settings are read for additionalDirectories: use a test folder
                    "CLAUDE_CONFIG_DIR": str(self.claude_dir),
                    "FAKE_AGY_SCENARIO": scenario, "FAKE_AGY_ARGV_OUT": str(self.argv_out),
                    "FAKE_AGY_PID_FILE": str(self.pid_file),
                    "FAKE_AGY_TRANSCRIPT_TEMPLATE": self.transcript_template,
                    "FAKE_CODEX_SCENARIO": scenario, "FAKE_CODEX_ARGV_OUT": str(self.argv_out),
                    "FAKE_CODEX_PID_FILE": str(self.pid_file), **self.user_folders})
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

    def run_codex(self, brief_text: str = "Do the task.", *extra: str, scenario: str = "success", **kw) -> Result:
        return self.xagent("run", "codex", "--brief-file", str(self.brief(brief_text)), *extra,
                           scenario=scenario, **kw)

    def fake_argv(self) -> dict:
        return json.loads(self.argv_out.read_text(encoding="utf-8"))

    def run_dir(self, result: Result) -> Path:
        return Path(result.data["run_dir"])


class InstallerSandbox(Sandbox):
    """A Sandbox for tools/install.py. What the installer writes, or asks about, is in the temporary folder: the Claude
    configuration folder, xagent's records, and the two user folders for the launcher and for Codex. PATH holds Git and
    nothing else, because the set-up also looks for a launcher there: the one installed on this computer must stay out
    of reach (check_isolation)."""

    def __init__(self, testcase, **kw) -> None:
        super().__init__(testcase, git=False, **kw)
        self.skill = self.claude_dir / "skills" / "external-agents"
        git = shutil.which("git")
        self.user_env = {"CLAUDE_CONFIG_DIR": str(self.claude_dir), "XAGENT_HOME": str(self.home),
                         "LOCALAPPDATA": str(self.local), "USERPROFILE": str(self.profile),
                         "PATH": str(Path(git).parent) if git else ""}

    def check_isolation(self) -> None:
        """Every folder the installer writes to is inside the temporary one, and no launcher outside it can be found."""
        def inside(folder: str) -> bool:
            return Path(os.path.realpath(folder)).is_relative_to(os.path.realpath(self.dir))

        *folders, path = self.user_env.values()
        astray = [f for f in folders if not inside(f)]
        astray += [f for f in path.split(os.pathsep) if (Path(f) / "codex-lab.exe").exists() and not inside(f)]
        if astray:
            raise AssertionError(f"this test would reach outside its folder: {astray}")

    def installer(self, *args: str, script: Path = ROOT / "tools" / "install.py", flags=("-I",),
                  python: str = sys.executable) -> tuple[int, dict]:
        """The installer as a user starts it, in a process of its own."""
        self.check_isolation()
        r = subprocess.run([python, *flags, str(script), *args], capture_output=True, timeout=120,
                           env={**os.environ, **self.user_env})
        if not r.stdout:
            raise AssertionError(r.stderr.decode("utf-8", "replace"))
        return r.returncode, json.loads(r.stdout)

    def call(self, *args: str) -> tuple[int, dict]:
        """The installer in this process, so that a test can make one of its steps fail."""
        self.check_isolation()
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.user_env), redirect_stdout(out):
            code = import_tool("install").main(list(args))
        return code, json.loads(out.getvalue())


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
