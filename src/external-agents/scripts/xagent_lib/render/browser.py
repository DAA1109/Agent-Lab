"""Headless Microsoft Edge for one render: started and controlled only by trusted xagent code.

- A fresh temporary profile per render (never the user's own profile), deleted afterwards.
- Chromium's own sandbox stays on: no --no-sandbox, no --disable-web-security.
- No network: every request goes to a proxy address that refuses connections (a local port this
  process holds without listening), loopback included; host names never resolve; WebRTC may not use
  UDP outside the proxy. Requests from the page itself are also intercepted (core.py).
- DevTools over two anonymous pipes (--remote-debugging-pipe): no TCP port that another local
  process, or a sandboxed agent, could connect to.
- Started suspended, then put in a job object (memory and process bounds; ending the job, or this
  process, ends every browser process), then resumed: no browser process escapes the job.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import BROWSER_MEMORY_LIMIT, BROWSER_PROCESS_LIMIT

EDGE_CANDIDATES = [
    Path(os.environ.get("PROGRAMFILES(X86)") or r"C:\Program Files (x86)") / "Microsoft" / "Edge" / "Application"
    / "msedge.exe",
    Path(os.environ.get("PROGRAMFILES") or r"C:\Program Files") / "Microsoft" / "Edge" / "Application" / "msedge.exe",
]
TEMP_ROOT_NAME = "dcgg-render"
CREATE_SUSPENDED = 0x00000004
CREATE_NO_WINDOW = 0x08000000


class BrowserError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def find_edge() -> Path:
    for candidate in EDGE_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise BrowserError("browser_unavailable", "Microsoft Edge was not found at "
                       + " or ".join(str(c) for c in EDGE_CANDIDATES))


def temp_root() -> Path:
    root = Path(tempfile.gettempdir()) / TEMP_ROOT_NAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def age_s(path: Path) -> float:
    """Seconds since a folder was created. Its creation time, unlike its modification time, does not
    change when an interrupted deletion removes part of its content, so a folder that could not be
    removed completely is tried again at the next sweep rather than an hour later."""
    st = path.stat()
    created = getattr(st, "st_birthtime", None)
    if created is None:
        created = st.st_ctime if os.name == "nt" else st.st_mtime
    return time.time() - created


def sweep_profiles(older_than_s: float = 3600.0) -> list[str]:
    """Remove profiles left by renders that were stopped too abruptly to clean up (xagent killed).
    A render lasts at most a few minutes, so a profile older than an hour has no owner any more.
    Returns problems (a file Windows has not released yet); the next sweep tries again."""
    problems = []
    try:
        entries = list(temp_root().glob("profile-*"))
    except OSError as exc:
        return [f"could not list old render profiles ({exc})"]
    for entry in entries:
        try:
            if age_s(entry) > older_than_s:
                shutil.rmtree(entry)
        except FileNotFoundError:
            continue                                   # removed meanwhile (another xagent's sweep)
        except OSError as exc:
            problems.append(f"could not remove the old render profile {entry} ({exc})")
    return problems


def _preferences() -> dict:
    """Profile preferences: no WebRTC UDP outside the proxy, no downloads, no permission grants."""
    blocked = 2
    return {
        "webrtc": {"ip_handling_policy": "disable_non_proxied_udp", "multiple_routes_enabled": False,
                   "nonproxied_udp_enabled": False},
        "download": {"prompt_for_download": False},
        "profile": {"default_content_setting_values": {
            "notifications": blocked, "geolocation": blocked, "media_stream_camera": blocked,
            "media_stream_mic": blocked, "popups": blocked, "automatic_downloads": blocked}},
        "credentials_enable_service": False,
        "safebrowsing": {"enabled": False},
    }


class _DeadPort:
    """A loopback port held by this process without listening: connections to it are refused at
    once, and no other process can take it over while it is held."""

    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]

    def close(self) -> None:
        self.sock.close()


class CdpError(Exception):
    pass


class PipeConnection:
    """Chrome DevTools Protocol over the browser's pipes: JSON messages ended by a NUL byte."""

    def __init__(self, read_fd: int, write_fd: int) -> None:
        self._read_fd, self._write_fd = read_fd, write_fd
        self._next_id = 0
        self._messages: queue.Queue = queue.Queue()
        self._pending: dict[int, Any] = {}
        self.closed = False
        self.on_event: Callable[[dict], None] = lambda message: None
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        buf = b""
        try:
            while True:
                chunk = os.read(self._read_fd, 1 << 20)
                if not chunk:
                    break
                buf += chunk
                while b"\0" in buf:
                    raw, _, buf = buf.partition(b"\0")
                    try:
                        self._messages.put(json.loads(raw.decode("utf-8")))
                    except ValueError:
                        continue
        except OSError:
            pass
        self._messages.put(None)  # the browser closed its end

    def send(self, method: str, params: dict | None = None, session: str | None = None) -> int:
        self._next_id += 1
        message: dict[str, Any] = {"id": self._next_id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        try:
            os.write(self._write_fd, json.dumps(message).encode("utf-8") + b"\0")
        except OSError as exc:
            self.closed = True
            raise CdpError(f"the browser's pipe is closed ({exc})") from None
        return self._next_id

    def pump(self, until: float, stop: Callable[[], bool] = lambda: False) -> None:
        """Handle messages until the monotonic time until, or until stop() is true."""
        while not stop():
            remaining = until - time.monotonic()
            if remaining <= 0:
                return
            try:
                message = self._messages.get(timeout=min(remaining, 0.1))
            except queue.Empty:
                continue
            self._handle(message)

    def _handle(self, message: dict | None) -> None:
        if message is None:
            self.closed = True
            return
        if "id" in message:
            self._pending[message["id"]] = message
        else:
            self.on_event(message)

    def call(self, method: str, params: dict | None = None, session: str | None = None, *,
             deadline: float, cancelled: Callable[[], bool] = lambda: False) -> dict:
        """Send a command and wait for its answer, handling events meanwhile."""
        message_id = self.send(method, params, session)
        while message_id not in self._pending:
            if self.closed:
                raise CdpError("the browser ended")
            if cancelled():
                raise CdpError("cancelled")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"no answer to {method} in time")
            self.pump(min(deadline, time.monotonic() + 0.1), stop=lambda: message_id in self._pending)
        reply = self._pending.pop(message_id)
        if "error" in reply:
            raise CdpError(f"{method}: {reply['error'].get('message')}")
        return reply.get("result") or {}


class Browser:
    """One headless Edge, for one render."""

    def __init__(self, viewport: tuple[int, int], exe: Path | None = None) -> None:
        if os.name != "nt":
            raise BrowserError("browser_unavailable", "rendering is implemented for Windows (Microsoft Edge) only")
        self.exe = exe or find_edge()
        self.viewport = viewport
        self.profile: Path | None = None
        self.proc: subprocess.Popen | None = None
        self.job = None
        self.conn: PipeConnection | None = None
        self._fds: list[int] = []
        self._dead_port: _DeadPort | None = None
        self.argv: list[str] = []

    def start(self) -> PipeConnection:
        import msvcrt
        from ..process import _WinJob

        self.profile = Path(tempfile.mkdtemp(prefix="profile-", dir=temp_root()))
        (self.profile / "Default").mkdir()
        (self.profile / "Default" / "Preferences").write_text(json.dumps(_preferences()), encoding="utf-8")
        self._dead_port = _DeadPort()
        to_browser_r, to_browser_w = os.pipe()
        from_browser_r, from_browser_w = os.pipe()
        self._fds = [to_browser_w, from_browser_r]
        handles = [msvcrt.get_osfhandle(to_browser_r), msvcrt.get_osfhandle(from_browser_w)]
        for h in handles:
            os.set_handle_inheritable(h, True)
        width, height = self.viewport
        self.argv = [
            str(self.exe), "--headless=new", f"--user-data-dir={self.profile}",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync",
            "--disable-background-networking", "--disable-component-update", "--disable-default-apps",
            "--disable-domain-reliability", "--disable-crash-reporter", "--disable-breakpad", "--no-pings",
            "--deny-permission-prompts", "--mute-audio", "--hide-scrollbars", "--disable-gpu",
            "--force-color-profile=srgb", "--disable-quic",
            "--disable-features=MediaRouter,DialMediaRouteProvider",
            f"--proxy-server=http://127.0.0.1:{self._dead_port.port}", "--proxy-bypass-list=<-loopback>",
            "--host-resolver-rules=MAP * ~NOTFOUND",
            f"--window-size={width},{height}",
            "--remote-debugging-pipe", f"--remote-debugging-io-pipes={handles[0]},{handles[1]}",
            "about:blank",
        ]
        info = subprocess.STARTUPINFO()
        info.lpAttributeList = {"handle_list": handles}   # inherit these two pipe ends, nothing else
        try:
            self.job = _WinJob(memory_limit=BROWSER_MEMORY_LIMIT, process_limit=BROWSER_PROCESS_LIMIT)
            self.proc = subprocess.Popen(self.argv, startupinfo=info, close_fds=True,
                                         creationflags=CREATE_SUSPENDED | CREATE_NO_WINDOW,
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
            self.job.assign(self.proc.pid)
            _resume(self.proc)
        except OSError as exc:
            self.close()
            raise BrowserError("browser_failed", f"could not start Microsoft Edge ({exc})") from None
        finally:
            os.close(to_browser_r)
            os.close(from_browser_w)
        self.conn = PipeConnection(from_browser_r, to_browser_w)
        return self.conn

    def processes(self) -> list[dict]:
        if self.job is None:
            return []
        listed, _ = self.job.processes()
        return listed

    def close(self) -> list[str]:
        """End the browser (its whole job at once) and delete its profile. Returns problems."""
        problems: list[str] = []
        # The profile is thrown away, so the browser is ended at once rather than asked to close.
        if self.job is not None:
            try:
                self.job.terminate()
            except OSError as exc:
                problems.append(f"could not end the browser's processes ({exc})")
            self.job.close()
            self.job = None
        if self.proc is not None:
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
                except (OSError, subprocess.TimeoutExpired) as exc:
                    problems.append(f"the browser did not end ({exc})")
        for fd in self._fds:
            try:
                os.close(fd)
            except OSError:
                pass
        self._fds = []
        if self._dead_port is not None:
            self._dead_port.close()
            self._dead_port = None
        if self.profile is not None:
            problem = remove_tree(self.profile)
            if problem:
                problems.append(problem)
            else:
                self.profile = None
        return problems


def remove_tree(path: Path, attempts: int = 10) -> str | None:
    """Delete a folder; Edge can hold files for a moment after it ends. Returns a problem or None."""
    for _ in range(attempts):
        try:
            shutil.rmtree(path)
            return None
        except FileNotFoundError:
            return None
        except OSError as exc:
            last = exc
            time.sleep(0.3)
    return f"could not delete {path} ({last})"


def _resume(proc: subprocess.Popen) -> None:
    import ctypes
    from ctypes import wintypes

    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]
    ntdll.NtResumeProcess.restype = ctypes.c_long
    status = ntdll.NtResumeProcess(int(proc._handle))  # type: ignore[attr-defined]
    if status != 0:
        raise OSError(f"NtResumeProcess failed (status {status:#x})")
