"""Render one validated request (H6): the trusted render core.

The page is loaded from a fixed fake origin (https://dcgg-render.invalid/...). Every request the
page makes is intercepted: files of the request's root folder are served (resolved inside it, as
request.served_file decides), a missing one gets a 404, and everything else (other hosts, loopback,
file:, other schemes, other methods) is refused and listed. The browser itself has no network
(browser.py), so a request the interception misses still goes nowhere; HTML responses carry a
Content Security Policy that keeps the page's requests on its own origin as a third layer.

Captures: the viewport, elements (by CSS selector, clipped from the page), or canvases (their own
pixels, read in an isolated JavaScript world the page's scripts cannot change). Images are PNG
files named after the request id, so a result can never be confused with an older one.
"""

from __future__ import annotations

import base64
import hashlib
import json
import math
import mimetypes
import os
import re
import struct
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from . import (
    MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS, MAX_IMAGE_SIDE, MAX_LISTED, MAX_SERVED_FILE_BYTES, MAX_SERVED_FILES,
    MAX_SERVED_TOTAL_BYTES, MAX_TEXT, MAX_TOTAL_IMAGE_BYTES, PAGE_HOST, PAGE_ORIGIN,
)
from .browser import Browser, BrowserError, CdpError
from .request import RenderRequest, served_file

CSP = ("default-src 'self' data: blob: 'unsafe-inline' 'unsafe-eval'; connect-src 'self' data: blob:; "
       "base-uri 'self'; form-action 'none'")
TYPES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".xhtml": "application/xhtml+xml",
    ".svg": "image/svg+xml", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".json": "application/json", ".map": "application/json",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
    ".avif": "image/avif", ".ico": "image/x-icon", ".wasm": "application/wasm", ".woff": "font/woff",
    ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf", ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8", ".xml": "application/xml", ".wav": "audio/wav", ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg", ".mp4": "video/mp4", ".webm": "video/webm",
}
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")

CAPTURE_JS = r"""(() => {
  const sel = %s, max = %d, mode = %s, maxSide = %d, maxPixels = %d;
  let els;
  try { els = Array.from(document.querySelectorAll(sel)); }
  catch (e) { return {error: String(e && e.message || e)}; }
  const matched = els.length;
  if (mode === 'canvas') els = els.filter(e => e instanceof HTMLCanvasElement);
  const items = els.slice(0, max).map(e => {
    const label = String(e.id || e.getAttribute('aria-label') || e.getAttribute('title') || '').slice(0, 80);
    if (mode === 'canvas') {
      if (e.width > maxSide || e.height > maxSide || e.width * e.height > maxPixels)
        return {label, width: e.width, height: e.height, error: 'too_large'};
      if (!e.width || !e.height) return {label, width: e.width, height: e.height, error: 'empty canvas'};
      try { return {label, width: e.width, height: e.height, data: e.toDataURL('image/png')}; }
      catch (x) { return {label, width: e.width, height: e.height, error: String(x && x.message || x)}; }
    }
    const r = e.getBoundingClientRect();
    return {label, x: r.left + window.scrollX, y: r.top + window.scrollY, width: r.width, height: r.height};
  });
  return {matched, eligible: els.length, items};
})()"""


class RenderFailure(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def clean(text: object, limit: int = MAX_TEXT) -> str:
    """Text from the page, made safe to record: no control characters, bounded length."""
    s = CONTROL.sub(" ", str(text))
    return s if len(s) <= limit else s[:limit - 1] + "…"


def png_size(data: bytes) -> tuple[int, int]:
    if data[:8] != PNG_SIGNATURE or data[12:16] != b"IHDR":
        raise RenderFailure("capture_failed", "the browser returned something other than a PNG image")
    return struct.unpack(">II", data[16:24])


def content_type(path: Path) -> str:
    return TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


class _Render:
    def __init__(self, req: RenderRequest, out_dir: Path, cancelled: Callable[[], bool], exe: Path | None,
                 *, intercept_all: bool, csp: bool, inspect: Callable[[Browser], None] | None) -> None:
        self.req, self.out_dir, self.cancelled, self.exe = req, out_dir, cancelled, exe
        self.patterns = [{"urlPattern": "*"}] if intercept_all else [{"urlPattern": PAGE_ORIGIN + "/*"}]
        self.csp, self.inspect = csp, inspect
        self.conn = None
        self.page_target: str | None = None
        self.session: str | None = None
        self.navigating = self.loaded = self.crashed = False
        self.main_url: str | None = None
        self.console: list[str] = []
        self.page_errors: list[str] = []
        self.blocked: list[str] = []
        self.blocked_count = 0
        self.not_found: list[str] = []
        self.served_files = self.served_bytes = 0
        self.dialogs = self.popups = self.downloads = 0
        self.attached: dict[str, int] = {}
        self.warnings: list[str] = []

    # events ------------------------------------------------------------------------------------

    def on_event(self, message: dict) -> None:
        method, params, session = message.get("method"), message.get("params") or {}, message.get("sessionId")
        ours = session is not None and session == self.session   # an event of our page's own session
        try:
            if method == "Fetch.requestPaused":
                self._paused(params, session)
            elif method == "Target.targetCreated":
                info = params.get("targetInfo") or {}
                if info.get("type") == "page" and self.page_target and info.get("targetId") != self.page_target:
                    self.conn.send("Target.closeTarget", {"targetId": info["targetId"]})
                    if self.navigating:
                        self.popups += 1
            elif method == "Target.attachedToTarget" and ours:
                child = params.get("sessionId")
                kind = str((params.get("targetInfo") or {}).get("type") or "unknown")[:30]
                self.attached[kind] = self.attached.get(kind, 0) + 1
                self.conn.send("Fetch.enable", {"patterns": self.patterns}, child)
                self.conn.send("Runtime.runIfWaitingForDebugger", None, child)
            elif method in ("Inspector.targetCrashed",) and ours:
                self.crashed = True
            elif method == "Target.targetCrashed" and params.get("targetId") == self.page_target:
                self.crashed = True
            elif method == "Page.loadEventFired" and ours:
                self.loaded = True
            elif method == "Page.frameNavigated" and ours:
                frame = params.get("frame") or {}
                if not frame.get("parentId"):
                    self.main_url = frame.get("url")
            elif method == "Page.javascriptDialogOpening":
                self.dialogs += 1
                self.conn.send("Page.handleJavaScriptDialog", {"accept": False}, session)
            elif method in ("Browser.downloadWillBegin", "Page.downloadWillBegin"):
                self.downloads += 1
            elif method == "Runtime.exceptionThrown":
                details = params.get("exceptionDetails") or {}
                text = (details.get("exception") or {}).get("description") or details.get("text") or "exception"
                self._keep(self.page_errors, text)
            elif method == "Runtime.consoleAPICalled" and params.get("type") in ("error", "warning", "assert"):
                args = " ".join(str(a.get("value", a.get("description", ""))) for a in params.get("args") or [])
                self._keep(self.console, f"console.{params['type']}: {args}")
            elif method == "Log.entryAdded":
                entry = params.get("entry") or {}
                if entry.get("level") in ("error", "warning"):
                    self._keep(self.console, f"{entry.get('source', 'browser')} {entry['level']}: {entry.get('text', '')}")
        except CdpError:
            pass   # the browser ended; the main loop notices

    @staticmethod
    def _keep(bucket: list[str], text: str) -> None:
        if len(bucket) < MAX_LISTED:
            bucket.append(clean(text))

    def _block(self, request_id: str, session: str | None, what: str) -> None:
        self.conn.send("Fetch.failRequest", {"requestId": request_id, "errorReason": "BlockedByClient"}, session)
        self.blocked_count += 1
        self._keep(self.blocked, what)

    def _paused(self, params: dict, session: str | None) -> None:
        request_id = params["requestId"]
        request = params.get("request") or {}
        url, method = request.get("url", ""), request.get("method", "GET")
        try:
            parts = urlsplit(url)
            same_origin = parts.scheme == "https" and parts.hostname == PAGE_HOST and parts.port is None
        except ValueError:
            same_origin = False
        if not same_origin:
            self._block(request_id, session, f"{method} {url}")
            return
        if method not in ("GET", "HEAD"):
            self._block(request_id, session, f"{method} {url} (only GET and HEAD are served)")
            return
        path, reason = served_file(self.req.root, parts.path)
        if path is None and reason == "not_found":
            self._keep(self.not_found, parts.path)
            self.conn.send("Fetch.fulfillRequest", {
                "requestId": request_id, "responseCode": 404,
                "responseHeaders": [{"name": "Content-Type", "value": "text/plain; charset=utf-8"},
                                    {"name": "Cache-Control", "value": "no-store"}],
                "body": base64.b64encode(b"not found").decode("ascii")}, session)
            return
        if path is None:
            self._block(request_id, session, f"{method} {url} (outside the root folder or not a valid name)")
            return
        size = path.stat().st_size
        if (size > MAX_SERVED_FILE_BYTES or self.served_bytes + size > MAX_SERVED_TOTAL_BYTES
                or self.served_files >= MAX_SERVED_FILES):
            self._block(request_id, session, f"{method} {url} (over the render's file limits)")
            return
        body = b"" if method == "HEAD" else path.read_bytes()
        kind = content_type(path)
        headers = [{"name": "Content-Type", "value": kind}, {"name": "Cache-Control", "value": "no-store"},
                   {"name": "X-Content-Type-Options", "value": "nosniff"}]
        if self.csp and kind.split(";")[0] in ("text/html", "application/xhtml+xml", "image/svg+xml"):
            headers.append({"name": "Content-Security-Policy", "value": CSP})
        self.served_files += 1
        self.served_bytes += len(body)
        self.conn.send("Fetch.fulfillRequest", {"requestId": request_id, "responseCode": 200,
                                                "responseHeaders": headers,
                                                "body": base64.b64encode(body).decode("ascii")}, session)

    # the render --------------------------------------------------------------------------------

    def _check(self, deadline: float, stage: str) -> None:
        if self.cancelled():
            raise RenderFailure("cancelled", f"the render was cancelled ({stage})")
        if self.crashed:
            raise RenderFailure("page_crashed", f"the page crashed ({stage})")
        if self.conn.closed:
            raise RenderFailure("browser_exited", f"the browser ended unexpectedly ({stage})")
        if time.monotonic() >= deadline:
            raise RenderFailure("timeout", f"the render took longer than {self.req.timeout_s} s ({stage})")

    def run(self, browser: Browser, started: float, timing: dict) -> list[dict]:
        req = self.req
        deadline = started + req.timeout_s
        self.conn = conn = browser.start()
        conn.on_event = self.on_event

        def call(method: str, params: dict | None = None, session: str | None = None) -> dict:
            try:
                return conn.call(method, params, session, deadline=deadline, cancelled=self.cancelled)
            except TimeoutError:
                self._check(deadline, method)
                raise
            except CdpError as exc:
                if conn.closed or self.cancelled() or self.crashed:
                    self._check(deadline, method)
                raise RenderFailure("browser_error", str(exc)) from None

        timing["browser_started_ms"] = round((time.monotonic() - started) * 1000)
        self.product = call("Browser.getVersion").get("product")
        call("Browser.setDownloadBehavior", {"behavior": "deny"})
        self.page_target = call("Target.createTarget", {"url": "about:blank"})["targetId"]
        call("Target.setDiscoverTargets", {"discover": True})
        s = self.session = call("Target.attachToTarget", {"targetId": self.page_target, "flatten": True})["sessionId"]
        call("Fetch.enable", {"patterns": self.patterns}, s)
        for method in ("Page.enable", "Runtime.enable", "Log.enable"):
            call(method, None, s)
        call("Page.setInterceptFileChooserDialog", {"enabled": True}, s)
        width, height = req.viewport
        call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height,
                                                    "deviceScaleFactor": req.scale, "mobile": False}, s)
        call("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}, s)
        frame_id = call("Page.getFrameTree", None, s)["frameTree"]["frame"]["id"]
        self.navigating = True
        navigated = time.monotonic()
        result = call("Page.navigate", {"url": req.url}, s)
        if result.get("errorText"):
            raise RenderFailure("page_not_loaded", f"the page could not be loaded ({result['errorText']})")
        conn.pump(deadline, stop=lambda: self.loaded or self.crashed or conn.closed or self.cancelled())
        if not self.loaded:
            self._check(deadline, "loading the page")
            raise RenderFailure("page_not_loaded", "the page did not finish loading")
        timing["load_ms"] = round((time.monotonic() - navigated) * 1000)
        conn.pump(min(deadline, time.monotonic() + req.wait_ms / 1000),
                  stop=lambda: self.crashed or conn.closed or self.cancelled())
        self._check(deadline, f"waiting {req.wait_ms} ms after loading")
        if self.inspect is not None:
            self.inspect(browser)
            self._check(deadline, "inspection")
        if not (self.main_url or "").startswith(PAGE_ORIGIN + "/"):
            raise RenderFailure("navigated_away", f"the page navigated away from itself (to {clean(self.main_url, 120)})")
        captured = time.monotonic()
        images = self._capture(call, s, frame_id)
        timing["capture_ms"] = round((time.monotonic() - captured) * 1000)
        return images

    def _capture(self, call: Callable, session: str, frame_id: str) -> list[dict]:
        req = self.req
        if req.capture == "viewport":
            data = call("Page.captureScreenshot", {"format": "png", "fromSurface": True}, session)["data"]
            return [{"label": None, "png": base64.b64decode(data)}]
        world = call("Page.createIsolatedWorld", {"frameId": frame_id, "worldName": "dcgg-render"},
                     session)["executionContextId"]
        script = CAPTURE_JS % (json.dumps(req.selector), req.max_images, json.dumps(req.capture), MAX_IMAGE_SIDE,
                               MAX_IMAGE_PIXELS)
        reply = call("Runtime.evaluate", {"expression": script, "contextId": world, "returnByValue": True}, session)
        if reply.get("exceptionDetails"):
            raise RenderFailure("capture_failed", clean(reply["exceptionDetails"].get("text", "script error")))
        value = (reply.get("result") or {}).get("value") or {}
        if value.get("error"):
            raise RenderFailure("invalid_selector", f"the selector was not accepted: {clean(value['error'])}")
        items = value.get("items") or []
        if not items:
            what = "canvas elements" if req.capture == "canvas" else "elements"
            raise RenderFailure("nothing_matched", f"the selector matched no {what} (matched {value.get('matched', 0)} "
                                                   "element(s) in all)")
        images = []
        for item in items:
            label = clean(item.get("label") or "", 80) or None
            if req.capture == "canvas":
                if item.get("error"):
                    code = "too_large" if item["error"] == "too_large" else "capture_failed"
                    raise RenderFailure(code, f"canvas {label or len(images) + 1}: {clean(item['error'])} "
                                              f"({item.get('width')}x{item.get('height')})")
                head, _, body = str(item.get("data", "")).partition(",")
                if head != "data:image/png;base64":
                    raise RenderFailure("capture_failed", "the canvas did not give a PNG image")
                images.append({"label": label, "png": base64.b64decode(body)})
            else:
                w, h = float(item.get("width") or 0), float(item.get("height") or 0)
                if w < 1 or h < 1:
                    raise RenderFailure("capture_failed", f"element {label or len(images) + 1} has no visible size")
                # The page decides an element's size, and the capture may reach beyond the viewport: check
                # the image it would give before Edge renders it (D147).
                dw, dh = math.ceil(w * req.scale), math.ceil(h * req.scale)
                if dw > MAX_IMAGE_SIDE or dh > MAX_IMAGE_SIDE or dw * dh > MAX_IMAGE_PIXELS:
                    raise RenderFailure("too_large", f"element {label or len(images) + 1} would give a {dw}x{dh} "
                                                     f"image at scale {req.scale}: over the limits ({MAX_IMAGE_SIDE} "
                                                     f"pixels a side, {MAX_IMAGE_PIXELS:,} in all); not captured")
                clip = {"x": float(item["x"]), "y": float(item["y"]), "width": w, "height": h, "scale": 1}
                data = call("Page.captureScreenshot", {"format": "png", "clip": clip, "captureBeyondViewport": True,
                                                       "fromSurface": True}, session)["data"]
                images.append({"label": label, "png": base64.b64decode(data)})
        return images


def render(req: RenderRequest, out_dir: Path, *, cancelled: Callable[[], bool] = lambda: False,
           exe: Path | None = None, intercept_all: bool = True, csp: bool = True,
           inspect: Callable[[Browser], None] | None = None) -> dict:
    """Render req; write its images into out_dir as <request_id>-<n>.png. Returns the result record.
    intercept_all, csp and inspect exist for the isolation tests only (to test each layer alone)."""
    started = time.monotonic()
    timing: dict = {}
    job = _Render(req, out_dir, cancelled, exe, intercept_all=intercept_all, csp=csp, inspect=inspect)
    images: list[dict] = []
    error = None
    browser = None
    try:
        browser = Browser(req.viewport, exe)
        captured = job.run(browser, started, timing)
        total = 0
        for n, image in enumerate(captured, 1):
            width, height = png_size(image["png"])
            size = len(image["png"])
            total += size
            if (width > MAX_IMAGE_SIDE or height > MAX_IMAGE_SIDE or width * height > MAX_IMAGE_PIXELS
                    or size > MAX_IMAGE_BYTES or total > MAX_TOTAL_IMAGE_BYTES):
                raise RenderFailure("too_large", f"image {n} is {width}x{height}, {size:,} bytes: over the limits "
                                                 f"({MAX_IMAGE_SIDE} px a side, {MAX_IMAGE_PIXELS:,} pixels, "
                                                 f"{MAX_IMAGE_BYTES:,} bytes, "
                                                 f"{MAX_TOTAL_IMAGE_BYTES:,} bytes in all)")
            images.append({"file": f"{req.request_id}-{n}.png", "width": width, "height": height, "bytes": size,
                           "sha256": hashlib.sha256(image["png"]).hexdigest(), "label": image["label"],
                           "_png": image["png"]})
        out_dir.mkdir(parents=True, exist_ok=True)
        for image in images:
            tmp = out_dir / f".{image['file']}.tmp"
            tmp.write_bytes(image.pop("_png"))
            os.replace(tmp, out_dir / image["file"])
    except RenderFailure as exc:
        error = {"code": exc.code, "message": exc.message}
    except BrowserError as exc:
        error = {"code": exc.code, "message": exc.message}
    except Exception as exc:  # recorded as the render's error, never hidden
        error = {"code": "internal_error", "message": f"{type(exc).__name__}: {clean(exc)}"}
    finally:
        if browser is not None:
            job.warnings += browser.close()
    if error:
        images = []
    for image in images:
        image.pop("_png", None)
    timing["total_ms"] = round((time.monotonic() - started) * 1000)
    return {
        "ok": error is None, "request_id": req.request_id, "url": req.url, "images": images, "error": error,
        "timing": timing,
        "page": {"loaded": job.loaded, "final_url": clean(job.main_url, 200) if job.main_url else None,
                 "console": job.console, "page_errors": job.page_errors, "dialogs_dismissed": job.dialogs,
                 "popups_closed": job.popups, "downloads_denied": job.downloads,
                 "attached_targets": job.attached},
        "network": {"served_files": job.served_files, "served_bytes": job.served_bytes,
                    "not_found": job.not_found, "blocked_count": job.blocked_count, "blocked": job.blocked},
        "browser": getattr(job, "product", None),
        "warnings": job.warnings,
    }
