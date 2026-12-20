"""The run-scoped render broker (H6): started by xagent before the agent CLI, stopped after it.

The spool is <workspace>/.dcgg-render/<run_id>/:

    dcgg_render.py   the client, copied from xagent's own (trusted) copy; the agent runs it
    broker.json      heartbeat: state, pending requests, written every second
    requests/        <request_id>.json, written atomically by the client; <request_id>.cancel
    results/         <request_id>.json (written last, atomically) and <request_id>-<n>.png

The folder holds a .gitignore that ignores everything in it, itself included, and change
attribution leaves it out: it is temporary infrastructure, never a project deliverable.

The broker is a thread of the xagent process, so it lives exactly as long as the run: there is no
service, listener or autostart. It renders one request at a time with the trusted render core,
after validating the request independently (request.py), including the run's ticket, which only
the run's agent receives (in its environment). The folder name alone proves nothing.

Every request, refused ones included, is recorded in render.jsonl in the run's records folder (not
in the workspace). When the run ends, the broker stops (a render in progress is cancelled and its
browser ended) and the spool is deleted.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Callable

from . import (
    CLIENT_NAME, HEARTBEAT_S, MAX_IMAGE_PIXELS, MAX_IMAGE_SIDE, MAX_IMAGES, MAX_PENDING, MAX_REQUEST_BYTES,
    MAX_REQUESTS_PER_RUN, MAX_TIMEOUT_S, MAX_VIEWPORT_AREA, MAX_WAIT_MS, POLL_S, PROTOCOL, SPOOL_DIRNAME, SPOOL_ENV,
    STALE_HEARTBEAT_S, TICKET_ENV, VIEWPORT_MAX, VIEWPORT_MIN,
)
from . import core
from .browser import age_s, remove_tree, sweep_profiles
from .request import REQUEST_ID_RE, RequestError, parse

GITIGNORE = ("# Temporary files of DCGG's render broker (xagent): never part of the project.\n"
             "# Created and deleted by xagent for runs started with --render.\n*\n")
CLIENT_SOURCE = Path(__file__).resolve().parent / "client.py"
STALE_SPOOL_S = 3600.0
# Pauses between attempts to replace broker.json (0.37 s in all, well inside HEARTBEAT_S). On Windows
# the replace fails with "Access is denied" while another process has the file open: the agent's
# client reads it once a second while it waits for a result (Phase 3A, reproduced). Only that one file
# operation is repeated, never a render.
REPLACE_PAUSES_S = (0.02, 0.05, 0.1, 0.2)


def now_iso() -> str:
    import datetime as _dt
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def write_atomic(path: Path, data: bytes, pauses: tuple[float, ...] = ()) -> None:
    """Write data to a temporary file beside path, then replace path with it. With pauses, a replace
    refused for a moment (PermissionError) is tried again after each pause; if the last attempt fails
    too, the temporary file is removed and the error raised."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(data)
    try:
        for pause in pauses:
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                time.sleep(pause)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def ensure_spool_root(workspace: Path) -> Path:
    root = workspace / SPOOL_DIRNAME
    root.mkdir(exist_ok=True)
    ignore = root / ".gitignore"
    try:
        current = ignore.read_text(encoding="utf-8")
    except OSError:
        current = None
    if current != GITIGNORE:
        write_atomic(ignore, GITIGNORE.encode("utf-8"))
    return root


def sweep_spools(root: Path, keep: str) -> list[str]:
    """Remove other runs' spools that are no longer in use: stopped, or with a heartbeat older than an
    hour (a run whose xagent was ended before it could clean up). Returns problems."""
    problems = []
    for entry in root.iterdir():
        if not entry.is_dir() or entry.name == keep:
            continue
        try:
            try:
                beat = json.loads((entry / "broker.json").read_text(encoding="utf-8"))
                stale = (beat.get("state") == "stopped"
                         or time.time() - float(beat.get("heartbeat_unix", 0)) > STALE_SPOOL_S)
            except (OSError, ValueError, TypeError, AttributeError):
                # No readable heartbeat (being created, or partly removed): judge by the folder's age.
                stale = age_s(entry) > STALE_SPOOL_S
        except FileNotFoundError:
            continue                                   # removed meanwhile (another run's sweep)
        except OSError as exc:
            problems.append(f"an old render spool could not be checked: {entry} ({exc})")
            continue
        if stale:
            problem = remove_tree(entry, attempts=3)
            if problem:
                problems.append(f"an old render spool could not be removed: {problem}")
    return problems


class Broker:
    def __init__(self, *, workspace: Path, run_id: str, agent: str, allowed_roots: list[Path], log_path: Path,
                 renderer: Callable = core.render) -> None:
        self.workspace = workspace
        self.run_id = run_id
        self.agent = agent
        self.allowed_roots = allowed_roots
        self.log_path = log_path
        self.renderer = renderer
        self.ticket = secrets.token_urlsafe(32)
        self.instance = secrets.token_hex(8)
        self.spool = workspace / SPOOL_DIRNAME / run_id
        self.requests_dir = self.spool / "requests"
        self.results_dir = self.spool / "results"
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.state = "starting"
        self.counts = {"requests": 0, "rendered": 0, "failed": 0, "refused": 0, "cancelled": 0, "images": 0}
        self.browser: str | None = None
        self.warnings: list[str] = []
        self.started_at: str | None = None
        self._threads: list[threading.Thread] = []
        self._seen: set[str] = set()

    # lifecycle ---------------------------------------------------------------------------------

    def start(self) -> None:
        root = ensure_spool_root(self.workspace)
        self.warnings += sweep_spools(root, keep=self.run_id) + sweep_profiles()
        self.spool.mkdir()
        self.requests_dir.mkdir()
        self.results_dir.mkdir()
        shutil.copyfile(CLIENT_SOURCE, self.spool / CLIENT_NAME)
        self.started_at = now_iso()
        self.state = "ready"
        self._beat()
        for target in (self._work, self._heartbeat):
            thread = threading.Thread(target=target, name=f"render-{target.__name__}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def env(self) -> dict[str, str]:
        """For the agent CLI's environment only: never written to the workspace or the records."""
        return {TICKET_ENV: self.ticket, SPOOL_ENV: str(self.spool)}

    def stop(self, timeout_s: float = 30.0) -> dict:
        """Stop the broker (cancelling a render in progress), delete the spool, return the summary."""
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout_s)
            if thread.is_alive():
                self.warnings.append(f"the render broker's {thread.name} thread did not stop within {timeout_s:.0f} s")
        self.state = "stopped"
        try:
            self._beat()
        except OSError:
            pass
        problem = remove_tree(self.spool)
        if problem:
            self.warnings.append(f"the run's render spool could not be deleted: {problem}")
        root = self.workspace / SPOOL_DIRNAME
        try:
            if root.is_dir() and {p.name for p in root.iterdir()} <= {".gitignore"}:
                (root / ".gitignore").unlink(missing_ok=True)
                root.rmdir()
        except OSError:
            pass   # another run's spool appeared meanwhile, or the folder is in use: it is left
        return self.summary(spool_removed=problem is None)

    def summary(self, spool_removed: bool | None = None) -> dict:
        return {"enabled": True, "protocol": PROTOCOL, "spool": f"{SPOOL_DIRNAME}/{self.run_id}",
                "spool_removed": spool_removed, "started": self.started_at, **self.counts,
                "browser": self.browser, "log": str(self.log_path) if self.log_path.exists() else None,
                "warnings": list(self.warnings)}

    # threads -----------------------------------------------------------------------------------

    def _beat(self) -> None:
        pending = len(self._pending()) if self.requests_dir.is_dir() else 0
        beat = {"protocol": PROTOCOL, "run_id": self.run_id, "agent": self.agent, "instance": self.instance,
                "state": self.state, "pending": pending, "heartbeat_unix": time.time(), "heartbeat_at": now_iso(),
                "stale_after_s": STALE_HEARTBEAT_S,
                "limits": {"max_pending": MAX_PENDING, "max_timeout_s": MAX_TIMEOUT_S, "max_wait_ms": MAX_WAIT_MS,
                           "max_images": MAX_IMAGES, "viewport": [VIEWPORT_MIN, VIEWPORT_MAX],
                           "max_viewport_area": MAX_VIEWPORT_AREA, "max_image_side": MAX_IMAGE_SIDE,
                           "max_image_pixels": MAX_IMAGE_PIXELS}}
        write_atomic(self.spool / "broker.json", json.dumps(beat, indent=1).encode("utf-8"), REPLACE_PAUSES_S)

    def _heartbeat(self) -> None:
        while not self._stop.wait(HEARTBEAT_S):
            try:
                self._beat()
            except OSError as exc:
                with self._lock:
                    if len(self.warnings) < 20:
                        self.warnings.append(f"the render broker could not write its heartbeat after "
                                             f"{len(REPLACE_PAUSES_S) + 1} attempts ({exc})")

    def _pending(self) -> list[Path]:
        try:
            entries = [p for p in self.requests_dir.iterdir()
                       if p.suffix == ".json" and REQUEST_ID_RE.match(p.stem) and p.stem not in self._seen]
        except OSError:
            return []
        def mtime(p: Path) -> float:
            try:
                return p.stat().st_mtime
            except OSError:
                return 0.0
        return sorted(entries, key=lambda p: (mtime(p), p.name))

    def _work(self) -> None:
        while not self._stop.is_set():
            pending = self._pending()
            if not pending:
                self._stop.wait(POLL_S)
                continue
            for extra in pending[MAX_PENDING:]:
                self._finish(extra, None, None, {"code": "queue_full", "message":
                             f"more than {MAX_PENDING} requests were waiting; send one at a time"}, "refused")
            try:
                self._process(pending[0])
            except Exception as exc:  # recorded; the broker goes on with the next request
                self._finish(pending[0], None, None, {"code": "internal_error",
                                                      "message": f"{type(exc).__name__}: {exc}"}, "failed")

    def _process(self, path: Path) -> None:
        request_id = path.stem
        try:
            if path.stat().st_size > MAX_REQUEST_BYTES:
                raise RequestError("limit_exceeded", f"a request file is limited to {MAX_REQUEST_BYTES} bytes")
            data = path.read_bytes()
        except RequestError as exc:
            self._finish(path, None, None, exc.to_dict(), "refused")
            return
        except OSError as exc:
            self._finish(path, None, None, {"code": "invalid_request", "message": f"unreadable request ({exc})"},
                         "refused")
            return
        digest = hashlib.sha256(data).hexdigest()
        if self.counts["requests"] >= MAX_REQUESTS_PER_RUN:
            self._finish(path, digest, None, {"code": "limit_exceeded", "message":
                         f"this run's broker has already handled {MAX_REQUESTS_PER_RUN} requests"}, "refused")
            return
        try:
            req = parse(data, workspace=self.workspace, allowed_roots=self.allowed_roots,
                        expected_ticket=self.ticket, expected_id=request_id)
        except RequestError as exc:
            self._finish(path, digest, None, exc.to_dict(), "refused")
            return
        marker = self.requests_dir / f"{request_id}.cancel"

        def cancelled() -> bool:
            return self._stop.is_set() or marker.exists()

        self.state = "rendering"
        try:
            result = self.renderer(req, self.results_dir, cancelled=cancelled)
        finally:
            self.state = "ready"
        self.browser = result.get("browser") or self.browser
        outcome = "rendered" if result["ok"] else ("cancelled" if (result.get("error") or {}).get("code") == "cancelled"
                                                   else "failed")
        self._finish(path, digest, req, None, outcome, result)

    def _finish(self, path: Path, digest: str | None, req, error: dict | None, outcome: str,
                result: dict | None = None) -> None:
        """Record the outcome: the result file for the client, the activity log, the counts."""
        request_id = path.stem
        self._seen.add(request_id)
        with self._lock:
            self.counts["requests"] += 1
            self.counts[outcome] += 1
            if result and result.get("ok"):
                self.counts["images"] += len(result["images"])
        record = {"protocol": PROTOCOL, "request_id": request_id, "request_sha256": digest,
                  "broker_instance": self.instance, "run_id": self.run_id, "agent": self.agent,
                  "outcome": outcome, "finished_at": now_iso()}
        record.update(result or {"ok": False, "images": [], "error": error})
        try:
            write_atomic(self.results_dir / f"{request_id}.json", json.dumps(record, indent=1).encode("utf-8"))
        except OSError as exc:
            self.warnings.append(f"could not write the result of render request {request_id} ({exc})")
        for leftover in (path, self.requests_dir / f"{request_id}.cancel"):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                pass
        self._log(record, req)

    def _log(self, record: dict, req) -> None:
        line = {"time": record["finished_at"], "run_id": self.run_id, "agent": self.agent,
                "identity": "the run's ticket" if req is not None else None,
                "request_id": record["request_id"], "request_sha256": record["request_sha256"],
                "request": req.describe(self.workspace) if req is not None else None,
                "outcome": record["outcome"], "error": record.get("error"),
                "images": [{k: i.get(k) for k in ("file", "width", "height", "bytes", "sha256")}
                           for i in record.get("images") or []],
                "timing": record.get("timing"),
                "network": {k: (record.get("network") or {}).get(k) for k in ("served_files", "blocked_count")},
                "page": {"console": len((record.get("page") or {}).get("console") or []),
                         "page_errors": len((record.get("page") or {}).get("page_errors") or [])}}
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(line) + "\n")
        except OSError as exc:
            self.warnings.append(f"could not record render request {record['request_id']} ({exc})")
