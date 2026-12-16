"""Finding agent executables and running them: no shell, hard time limit, whole-tree cleanup."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .common import IS_WINDOWS, XagentError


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
        k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                  wintypes.DWORD, ctypes.c_void_p]
        k32.QueryInformationJobObject.restype = wintypes.BOOL
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                   ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        self._wintypes = wintypes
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
            out.append({"pid": int(pid), "image": self._image(int(pid))})
        return out, problem

    def _image(self, pid: int) -> str | None:
        hproc = self._k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not hproc:
            return None
        try:
            size = self._wintypes.DWORD(1024)
            buf = self._ctypes.create_unicode_buffer(size.value)
            if self._k32.QueryFullProcessImageNameW(hproc, 0, buf, self._ctypes.byref(size)):
                return buf.value
            return None
        finally:
            self._k32.CloseHandle(hproc)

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
    leftover: list[dict] = field(default_factory=list)  # processes still running when the agent CLI ended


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
            warnings += _kill_tree(proc, job)
            try:
                out, err = proc.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, err = b"", b""
                warnings.append("output after the forced stop could not be collected")
    finally:
        leftover: list[dict] = []
        if job is not None:
            # Only processes the agent CLI started are in the job; anything else on the
            # machine (for example the user's own interactive agent sessions) is not.
            leftover, problem = job.processes()
            if problem:
                warnings.append(problem)
            job.close()  # ends every process still in the job
    if leftover and not timed_out:
        names = ", ".join(sorted({Path(p["image"]).name if p["image"] else f"pid {p['pid']}"
                                  for p in leftover}))
        warnings.append(f"{len(leftover)} process(es) started by the agent CLI were still running "
                        f"after it finished and were ended: {names}")
    return ProcResult(proc.returncode, out or b"", err or b"", timed_out,
                      round(time.monotonic() - started, 3), warnings, leftover)
