"""Finding agent executables and running them: no shell, hard time limit, whole-tree cleanup."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from .common import IS_WINDOWS, XagentError, expand_env_vars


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
    head = expand_env_vars(parts[0], "the agent's executable")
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


def child_environment(set_vars: dict[str, str] | None,
                      remove: list[str] | None) -> tuple[dict[str, str] | None, dict]:
    """The agent CLI's environment: xagent's own, with the registry's variables set
    (values expanded, see expand_env_vars) and removed. Returns (environment, or None when
    nothing changes; a record for invocation.json). The record names the variables removed
    but never their values, which may be credentials."""
    set_vars, remove = set_vars or {}, remove or []
    if not set_vars and not remove:
        return None, {"set": {}, "removed": []}
    fold = (lambda name: name.upper()) if IS_WINDOWS else (lambda name: name)
    expanded = {name: expand_env_vars(value, f"environment variable {name}") for name, value in set_vars.items()}
    drop = {fold(name) for name in remove}
    removed = sorted({k for k in os.environ if fold(k) in drop})
    replaced = {fold(name) for name in expanded}   # one entry per name, also on Windows
    env = {k: v for k, v in os.environ.items() if fold(k) not in drop | replaced}
    env.update(expanded)
    return env, {"set": expanded, "removed": removed}


class _WinJob:
    """A Windows Job Object that kills its processes when the adapter exits.

    If the adapter is stopped (for example when Claude Code stops a background
    task), the operating system closes this handle and ends the agent's whole
    process tree, so no agent keeps working unobserved.
    """

    def __init__(self, memory_limit: int | None = None, process_limit: int | None = None) -> None:
        """memory_limit (bytes committed by all its processes together) and process_limit (processes
        alive at once) are optional bounds, used for the render broker's browser (H6); the agent
        CLI's job has neither."""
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
        k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                  wintypes.DWORD, ctypes.c_void_p]
        k32.QueryInformationJobObject.restype = wintypes.BOOL
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateProcess.restype = wintypes.BOOL
        ntdll = ctypes.WinDLL("ntdll")
        ntdll.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                    wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
        ntdll.NtQueryInformationProcess.restype = ctypes.c_long
        self._ntdll = ntdll
        self._wintypes = wintypes
        self._ctypes = ctypes
        self._k32 = k32
        self._handle = k32.CreateJobObjectW(None, None)
        if not self._handle:
            raise ctypes.WinError(ctypes.get_last_error())
        self._extended_limits = EXTENDED_LIMITS
        info = EXTENDED_LIMITS()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if memory_limit:
            info.BasicLimitInformation.LimitFlags |= 0x0200  # JOB_OBJECT_LIMIT_JOB_MEMORY
            info.JobMemoryLimit = memory_limit
        if process_limit:
            info.BasicLimitInformation.LimitFlags |= 0x0008  # JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            info.BasicLimitInformation.ActiveProcessLimit = process_limit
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

    def processes(self) -> tuple[list[dict], str | None]:
        """The processes still in the job: [{"pid", "image"}], and a problem description."""
        ctypes, wintypes = self._ctypes, self._wintypes
        if not self._handle:
            return [], None

        class PID_LIST(ctypes.Structure):  # JOBOBJECT_BASIC_PROCESS_ID_LIST with room for 256
            _fields_ = [("NumberOfAssignedProcesses", wintypes.DWORD),
                        ("NumberOfProcessIdsInList", wintypes.DWORD),
                        ("ProcessIdList", ctypes.c_size_t * 256)]

        info = PID_LIST()
        problem = None
        if not self._k32.QueryInformationJobObject(self._handle, 3, ctypes.byref(info),
                                                   ctypes.sizeof(info), None):
            err = ctypes.get_last_error()
            if err != 234:  # ERROR_MORE_DATA: the first 256 are still listed
                return [], f"could not list the agent's remaining processes ({ctypes.WinError(err)})"
            problem = f"{info.NumberOfAssignedProcesses} processes remained; only 256 are listed"
        out = []
        for pid in info.ProcessIdList[:info.NumberOfProcessIdsInList]:
            image, command_line = self._describe(int(pid))
            out.append({"pid": int(pid), "image": image, "command_line": command_line})
        return out, problem

    def _describe(self, pid: int) -> tuple[str | None, str | None]:
        """Image path and command line of a process (None where Windows does not tell)."""
        ctypes, wintypes = self._ctypes, self._wintypes
        hproc = self._k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hproc:
            return None, None
        try:
            return self._image_of(hproc), self._command_line_of(hproc)
        finally:
            self._k32.CloseHandle(hproc)

    def _command_line_of(self, hproc: int) -> str | None:
        ctypes, wintypes = self._ctypes, self._wintypes
        size = wintypes.ULONG(0)
        self._ntdll.NtQueryInformationProcess(hproc, 60, None, 0, ctypes.byref(size))  # ProcessCommandLineInformation
        if not size.value:
            return None
        buf = ctypes.create_string_buffer(size.value)
        if self._ntdll.NtQueryInformationProcess(hproc, 60, buf, size, ctypes.byref(size)) != 0:
            return None

        class UNICODE_STRING(ctypes.Structure):
            _fields_ = [("Length", wintypes.USHORT), ("MaximumLength", wintypes.USHORT),
                        ("Buffer", ctypes.c_void_p)]

        us = UNICODE_STRING.from_buffer(buf)
        return ctypes.wstring_at(us.Buffer, us.Length // 2) if us.Buffer else None

    def release(self) -> None:
        """Stop ending the job's processes when the job is closed."""
        info = self._extended_limits()  # all limit flags cleared
        if not self._k32.SetInformationJobObject(self._handle, 9, self._ctypes.byref(info),
                                                 self._ctypes.sizeof(info)):
            raise self._ctypes.WinError(self._ctypes.get_last_error())

    def end_process(self, pid: int) -> None:
        hproc = self._k32.OpenProcess(0x0001, False, pid)  # PROCESS_TERMINATE
        if not hproc:
            raise self._ctypes.WinError(self._ctypes.get_last_error())
        try:
            if not self._k32.TerminateProcess(hproc, 1):
                raise self._ctypes.WinError(self._ctypes.get_last_error())
        finally:
            self._k32.CloseHandle(hproc)

    def _image_of(self, hproc: int) -> str | None:
        size = self._wintypes.DWORD(1024)
        buf = self._ctypes.create_unicode_buffer(size.value)
        if self._k32.QueryFullProcessImageNameW(hproc, 0, buf, self._ctypes.byref(size)):
            return buf.value
        return None

    def close(self) -> None:
        if self._handle:
            self._k32.CloseHandle(self._handle)
            self._handle = None


def _names(processes: list[dict]) -> str:
    return ", ".join(sorted({Path(p["image"]).name if p.get("image") else f"pid {p['pid']}"
                             for p in processes}))


@dataclass
class ProcResult:
    returncode: int | None
    stdout: bytes
    stderr: bytes
    timed_out: bool
    wall_s: float
    warnings: list[str] = field(default_factory=list)
    leftover: list[dict] = field(default_factory=list)  # processes still running when the agent CLI ended
    interrupted: bool = False                            # stopped on Ctrl+C or Ctrl+Break
    stdout_line_times: list[str] = field(default_factory=list)  # when each stdout line arrived


def _kill_tree(proc: subprocess.Popen, job: _WinJob | None) -> list[str]:
    """Stop the agent's whole process tree; return a warning for every method that failed."""
    problems: list[str] = []
    if job is not None:
        try:
            job.terminate()
            return problems
        except OSError as exc:
            problems.append(f"ending the agent's job object failed ({exc}); used taskkill instead")
    if IS_WINDOWS:
        taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
        try:
            r = subprocess.run([str(taskkill), "/PID", str(proc.pid), "/T", "/F"],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=30)
            if r.returncode not in (0, 128):  # 128: the process had already ended
                problems.append(f"taskkill exited with code {r.returncode}; some of the agent's "
                                "processes may still be running")
        except (OSError, subprocess.TimeoutExpired) as exc:
            problems.append(f"taskkill failed ({exc}); some of the agent's processes may still be running")
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass  # the process group has already ended: nothing left to stop
        except PermissionError as exc:
            problems.append(f"could not stop the agent's process group ({exc})")
    try:
        proc.kill()
    except OSError as exc:
        problems.append(f"could not stop the agent CLI process ({exc})")
    return problems


def is_spared(process: dict, spare: tuple[str, list[str]] | None, main_pid: int) -> bool:
    """Whether a leftover process is one of the agent CLI's own background processes to keep.

    spare is (agent CLI executable, command-line markers from the registry). Both the
    image and a marker must match; the agent CLI's main process is never spared.
    """
    if not spare or not spare[1] or process["pid"] == main_pid:
        return False
    image, command_line = process.get("image"), process.get("command_line") or ""
    if not image or os.path.normcase(os.path.abspath(image)) != os.path.normcase(os.path.abspath(spare[0])):
        return False
    return any(marker in command_line for marker in spare[1])


def _now_ms() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class _Recorder(threading.Thread):
    """Reads one output pipe of the agent CLI until it closes, keeping everything in memory
    and, if a path is given, writing it to that file as it arrives, so that a run's output
    can be followed while it runs and survives an adapter that is stopped.

    With track_lines, the arrival time of every line is kept (line_times) and, with
    times_path, appended to that file as {"line": n, "at": ISO time} (line numbers from 1,
    the time when the line's last byte arrived). Reading never stops early: a file
    that cannot be written only produces a warning, so the agent CLI is never blocked on
    a full pipe.
    """

    def __init__(self, pipe: Any, path: Path | None, times_path: Path | None = None,
                 track_lines: bool = False) -> None:
        super().__init__(daemon=True)
        self.pipe, self.path, self.times_path = pipe, path, times_path
        self.track_lines = track_lines or times_path is not None
        self.chunks: list[bytes] = []
        self.line_times: list[str] = []
        self.problems: list[str] = []

    def _open(self, path: Path | None) -> Any:
        if path is None:
            return None
        try:
            return path.open("wb")
        except OSError as exc:
            self.problems.append(f"could not record the agent's output in {path.name} ({exc})")
            return None

    def _write(self, fh: Any, data: bytes, name: str) -> Any:
        try:
            fh.write(data)
            fh.flush()
            return fh
        except OSError as exc:
            self.problems.append(f"recording the agent's output in {name} stopped ({exc}); "
                                 "it is kept in memory for the result")
            fh.close()
            return None

    def run(self) -> None:
        out, times = self._open(self.path), self._open(self.times_path)
        ends_with_newline = True
        try:
            while True:
                try:
                    data = self.pipe.read1(65536)
                except (OSError, ValueError) as exc:
                    self.problems.append(f"reading the agent's output failed ({exc})")
                    break
                if not data:
                    break
                self.chunks.append(data)
                if out is not None:
                    out = self._write(out, data, self.path.name)
                if self.track_lines:
                    at = _now_ms()
                    new = data.count(b"\n")
                    ends_with_newline = data.endswith(b"\n")
                    entries = []
                    for _ in range(new):
                        self.line_times.append(at)
                        entries.append(json.dumps({"line": len(self.line_times), "at": at}))
                    if times is not None and entries:
                        times = self._write(times, ("\n".join(entries) + "\n").encode("utf-8"),
                                            self.times_path.name)
            if self.track_lines and self.chunks and not ends_with_newline:
                self.line_times.append(_now_ms())   # the last line had no newline
                if times is not None:
                    times = self._write(times, (json.dumps({"line": len(self.line_times), "at": self.line_times[-1]})
                                                + "\n").encode("utf-8"), self.times_path.name)
        finally:
            for fh in (out, times):
                if fh is not None:
                    fh.close()
            try:
                self.pipe.close()
            except OSError:
                pass

    def data(self) -> bytes:
        return b"".join(self.chunks)


def _feed(stdin: Any, data: bytes, problems: list[str]) -> None:
    """Write the prompt to the agent CLI's stdin and close it (in its own thread, so a CLI
    that does not read its input cannot block the time limit)."""
    try:
        stdin.write(data)
    except OSError as exc:
        problems.append(f"the agent CLI did not read all of its input ({exc})")
    finally:
        try:
            stdin.close()
        except OSError:
            pass


READER_GRACE_S = 5       # after the agent CLI exits, how long its output may still take to arrive
WAIT_STEP_S = 0.25       # how often the wait checks for an interruption


class _InterruptCatcher:
    """While the agent CLI runs, Ctrl+C (and Ctrl+Break on Windows) set an event instead of
    raising, so the adapter can stop the agent's process tree and still write the run's
    result. Handlers can be installed only in the main thread; elsewhere nothing changes."""

    def __init__(self, event: threading.Event) -> None:
        self.event = event
        self.saved: list[tuple[int, Any]] = []

    def __enter__(self) -> "_InterruptCatcher":
        if threading.current_thread() is not threading.main_thread():
            return self
        for name in ("SIGINT", "SIGBREAK", "SIGTERM"):
            signum = getattr(signal, name, None)
            if signum is None:
                continue
            try:
                self.saved.append((signum, signal.signal(signum, lambda *_: self.event.set())))
            except (OSError, ValueError):
                continue
        return self

    def __exit__(self, *exc: Any) -> None:
        for signum, handler in self.saved:
            signal.signal(signum, handler)


class StartFailed(XagentError):
    """The agent CLI's process could not be created, so nothing was sent. A type of its own, because the
    dispatch state and the diagnosis depend on it, not on the message's wording (R-RUN-08)."""

    def __init__(self, kind: str, reason: Exception | str) -> None:
        super().__init__(kind, f"could not start the agent CLI: {reason}")


def run_process(argv: list[str], cwd: Path, hard_timeout_s: float,
                spare: tuple[str, list[str]] | None = None, *,
                input_bytes: bytes | None = None, env: dict[str, str] | None = None,
                stdout_path: Path | None = None, stderr_path: Path | None = None,
                stdout_times_path: Path | None = None,
                interrupt: threading.Event | None = None,
                on_start: Callable[[int], None] | None = None) -> ProcResult:
    """Start the agent CLI directly (no shell) and wait, with a hard time limit.

    input_bytes, if given, is written to the CLI's stdin, which is then closed (otherwise
    stdin is the null device). env, if given, is the CLI's complete environment. The
    output is written to stdout_path and stderr_path as it arrives (see _Recorder).

    When the agent CLI ends normally, processes it left running are ended, except
    its own background processes named in the registry (spare), for example agy's
    self-updater. After a timeout or an interruption (Ctrl+C, Ctrl+Break, or the
    interrupt event) everything is ended, and the output received so far is kept.

    on_start, if given, is called with the process id once the CLI has started (0.12.0: the
    request counts as dispatched from then on); a failure in it is a warning, never the run's.
    """
    warnings: list[str] = []
    job: _WinJob | None = None
    if IS_WINDOWS:
        try:
            job = _WinJob()
        except OSError as exc:
            warnings.append(f"Windows job object unavailable ({exc}); the agent's processes "
                            "may outlive an interrupted adapter")
    kwargs: dict[str, Any] = {"cwd": str(cwd),
                              "stdin": subprocess.DEVNULL if input_bytes is None else subprocess.PIPE,
                              "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    if env is not None:
        kwargs["env"] = env
    if not IS_WINDOWS:
        kwargs["start_new_session"] = True
    started = time.monotonic()
    try:
        proc = subprocess.Popen(argv, **kwargs)
    except FileNotFoundError as exc:
        if job:
            job.close()
        raise StartFailed("cli_not_found", exc) from exc
    except OSError as exc:
        if job:
            job.close()
        raise StartFailed("agent_cli_error", exc) from exc
    if job is not None:
        try:
            job.assign(proc.pid)
        except OSError as exc:
            warnings.append(f"could not attach the agent to a job object ({exc}); its "
                            "processes may outlive an interrupted adapter")
            job.close()
            job = None
    out_rec = _Recorder(proc.stdout, stdout_path, stdout_times_path, track_lines=True)
    err_rec = _Recorder(proc.stderr, stderr_path)
    out_rec.start()
    err_rec.start()
    if on_start is not None:
        try:
            on_start(proc.pid)
        except Exception as exc:  # a note to the operator must never stop the run
            warnings.append(f"the start notice could not be given: {type(exc).__name__}: {exc}")
    feed_problems: list[str] = []
    if input_bytes is not None:
        threading.Thread(target=_feed, args=(proc.stdin, input_bytes, feed_problems), daemon=True).start()
    interrupt = interrupt or threading.Event()
    timed_out = interrupted = False
    try:
        with _InterruptCatcher(interrupt):
            deadline = started + hard_timeout_s
            while proc.poll() is None:
                if interrupt.is_set():
                    interrupted = True
                    break
                if time.monotonic() >= deadline:
                    timed_out = True
                    break
                try:
                    proc.wait(timeout=min(WAIT_STEP_S, max(0.0, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    pass
            # An interruption that also ended the CLI (Ctrl+Break reaches its whole console
            # group) is still an interruption.
            interrupted = interrupted or (not timed_out and interrupt.is_set())
            if timed_out or interrupted:
                warnings += _kill_tree(proc, job)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    warnings.append("the agent CLI did not end after the forced stop")
            # The rest of the output: the pipes close when every process holding them has ended.
            out_rec.join(READER_GRACE_S)
            err_rec.join(READER_GRACE_S)
    finally:
        leftover: list[dict] = []
        if job is not None:
            # Only processes the agent CLI started are in the job; anything else on the
            # machine (for example the user's own interactive agent sessions) is not.
            leftover, problem = job.processes()
            if problem:
                warnings.append(problem)
            stopped = timed_out or interrupted
            kept = [] if stopped else [p for p in leftover if is_spared(p, spare, proc.pid)]
            if kept:
                try:
                    job.release()
                except OSError as exc:
                    warnings.append(f"could not keep the agent CLI's background process(es) running ({exc}); "
                                    "they were ended with the rest")
                    kept = []
            for p in leftover:
                p["action"] = "left running" if p in kept else "ended"
                if kept and p not in kept:
                    try:
                        job.end_process(p["pid"])
                    except OSError as exc:
                        p["action"] = "could not be ended"
                        warnings.append(f"could not end process {p['pid']} ({exc}); it may still be running")
            job.close()  # ends every process still in the job, unless released above
    # Processes ended at cleanup no longer hold the pipes.
    out_rec.join(READER_GRACE_S)
    err_rec.join(READER_GRACE_S)
    if out_rec.is_alive() or err_rec.is_alive():
        warnings.append("the agent CLI's output could not be read to the end (a process it left running "
                        "still holds it open); the recorded output may be incomplete")
    warnings += out_rec.problems + err_rec.problems + feed_problems
    if interrupted:
        warnings.append("the run was interrupted; the agent's process tree was stopped and the output "
                        "received until then is kept")
    ended = [p for p in leftover if p.get("action") == "ended"]
    if ended and not (timed_out or interrupted):
        warnings.append(f"{len(ended)} process(es) started by the agent CLI were still running after it "
                        f"finished and were ended: {_names(ended)}")
    kept_now = [p for p in leftover if p.get("action") == "left running"]
    if kept_now:
        warnings.append(f"{len(kept_now)} background process(es) of the agent CLI itself were left running "
                        f"(registry spare_background_processes): {_names(kept_now)}")
    return ProcResult(proc.returncode, out_rec.data(), err_rec.data(), timed_out,
                      round(time.monotonic() - started, 3), warnings, leftover,
                      interrupted=interrupted, stdout_line_times=list(out_rec.line_times))
