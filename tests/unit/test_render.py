"""H6: the render broker. Request validation (untrusted input), the spool protocol (atomic requests,
results that cannot be mistaken for older ones, heartbeat, tickets, cancellation, bounds, cleanup),
the render core in the real Microsoft Edge (captures; isolation: network, files, downloads, pop-ups,
Chromium's sandbox, no DevTools port, throwaway profiles, job bounds; timeouts, crashes), and the
broker in an xagent run with the fake agent CLI.

Edge tests are skipped where Microsoft Edge is not installed. No model is called.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import zlib
from pathlib import Path

from tests.helpers import Sandbox, git_available, import_lib, remove_tree, run_git, wait_until
from tests.pngdecode import decode, pixel
from tests.render_acceptance import FIXTURE, evaluate_case, load_expected, references_from_spec

render_pkg = import_lib("render")
request = import_lib("render.request")
browser_mod = import_lib("render.browser")
core = import_lib("render.core")
broker_mod = import_lib("render.broker")
client = import_lib("render.client")
governance = import_lib("governance")

RequestError = request.RequestError
IS_WINDOWS = os.name == "nt"


def edge_available() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        browser_mod.find_edge()
        return True
    except browser_mod.BrowserError:
        return False


EDGE = edge_available()


def tiny_png(width: int = 4, height: int = 3, rgba: tuple = (10, 20, 30, 255)) -> bytes:
    raw = b"".join(b"\0" + bytes(rgba) * width for _ in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def base_request(**kw) -> dict:
    raw = {"protocol": render_pkg.PROTOCOL, "request_id": secrets.token_hex(16), "page": "site/page.html"}
    raw.update(kw)
    return raw


class _FakeStat:
    """What os.lstat returns for a simulated link (only the fields the resolver reads)."""

    def __init__(self, tag: int) -> None:
        self.st_reparse_tag = tag
        self.st_mode = 0o120777


def signed(raw: dict, ticket: str) -> dict:
    """A request as the client writes it: signed with the run's ticket, which it does not contain."""
    return {**raw, "mac": client.request_mac(ticket, raw)}


PAGE = """<!doctype html><html><head><title>t</title></head><body style="margin:0">
<h1 id="h" style="height:40px;margin:0">Hello</h1>
<canvas id="c" width="20" height="10" aria-label="pattern"></canvas><canvas id="d" width="3" height="2"></canvas>
<script>
const q = new URLSearchParams(location.search);
const g = document.getElementById('c').getContext('2d');
g.fillStyle = q.get('color') === 'red' ? '#ff0000' : '#00ff00'; g.fillRect(0, 0, 20, 10);
g.fillStyle = '#0000ff'; g.fillRect(5, 2, 3, 4);
document.getElementById('d').getContext('2d').fillRect(0, 0, 3, 2);
HTMLCanvasElement.prototype.toDataURL = () => 'data:image/png;base64,AAAA';   // the page tampers: no effect
</script></body></html>"""


class Workspace:
    """A temporary workspace with a test site, and an outside folder for escape attempts."""

    def __init__(self, testcase) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-render-"))
        testcase.addCleanup(remove_tree, self.dir)
        self.ws = (self.dir / "ws")
        (self.ws / "site").mkdir(parents=True)
        (self.ws / "site" / "page.html").write_text(PAGE, encoding="utf-8")
        self.outside = self.dir / "outside"
        self.outside.mkdir()
        (self.outside / "page.html").write_text("<p>outside</p>", encoding="utf-8")
        (self.outside / "secret.txt").write_text("outside secret", encoding="utf-8")
        self.ws = request.real(self.ws)

    def page(self, name: str, html: str) -> str:
        (self.ws / "site" / name).write_text(html, encoding="utf-8")
        return f"site/{name}"

    def junction(self, name: str, target: Path) -> Path:
        import _winapi
        link = self.ws / name
        _winapi.CreateJunction(str(target), str(link))
        return link

    def validate(self, raw: dict, **kw):
        return request.validate(raw, workspace=self.ws, allowed_roots=kw.pop("allowed", [self.ws]), **kw)


# --------------------------------------------------------------------------------------------------
# Request validation: everything from the workspace is untrusted


class RequestValidationTests(unittest.TestCase):
    def setUp(self):
        self.w = Workspace(self)

    def refused(self, code: str, **kw):
        with self.assertRaises(RequestError) as cm:
            self.w.validate(base_request(**kw))
        self.assertEqual(cm.exception.code, code, cm.exception.message)
        return cm.exception

    def test_defaults_and_url(self):
        req = self.w.validate(base_request(query="?view=studies&t=3.5"))
        self.assertEqual(req.viewport, render_pkg.DEFAULT_VIEWPORT)
        self.assertEqual((req.scale, req.capture, req.max_images, req.timeout_s), (1, "viewport", 1, 60))
        self.assertEqual(req.url, "https://dcgg-render.invalid/site/page.html?view=studies&t=3.5")
        self.assertEqual(req.page, self.w.ws / "site" / "page.html")
        self.assertEqual(req.describe(self.w.ws)["page"], "site/page.html")

    def test_fields_protocol_id_and_ticket(self):
        self.refused("invalid_request", extra=1)
        self.refused("invalid_request", protocol="dcgg-render/0")
        self.refused("invalid_request", request_id="../x")
        raw = base_request()
        with self.assertRaises(RequestError):
            self.w.validate(raw, expected_id="0" * 32)
        good = signed(base_request(), "the-ticket")
        self.assertTrue(self.w.validate(good, expected_ticket="the-ticket"))
        self.assertEqual(client.request_mac("the-ticket", good), request.request_mac("the-ticket", good))
        refused = {"unsigned": base_request(), "another ticket": signed(base_request(), "other-ticket"),
                   "not a signature": {**base_request(), "mac": 5}, "forged": {**base_request(), "mac": "0" * 64},
                   "changed after signing": {**good, "page": "site/other.html"}}
        for name, raw in refused.items():
            with self.assertRaises(RequestError) as cm:
                self.w.validate(raw, expected_ticket="the-ticket")
            self.assertEqual(cm.exception.code, "ticket_refused", name)
        # The ticket itself is not accepted in a request: a request file must never hold it.
        with self.assertRaises(RequestError) as cm:
            self.w.validate(base_request(ticket="the-ticket"), expected_ticket="the-ticket")
        self.assertEqual(cm.exception.code, "invalid_request")
        with self.assertRaises(RequestError) as cm:
            request.validate([1], workspace=self.w.ws, allowed_roots=[self.w.ws])
        self.assertEqual(cm.exception.code, "invalid_request")

    def test_page_paths_that_could_escape(self):
        self.refused("path_refused", page="../outside/page.html")
        self.refused("path_refused", page="site/../../outside/page.html")
        self.refused("path_refused", page=str(self.w.outside / "page.html"))
        self.refused("path_refused", page="\\\\server\\share\\page.html")
        self.refused("path_refused", page="//server/share/page.html")
        self.refused("invalid_request", page="site/page.html\x00.png")
        if IS_WINDOWS:
            self.refused("path_refused", page="C:page.html")
            self.refused("path_refused", page="site/page.html:stream")
            self.refused("path_refused", page="site/NUL.html")
            self.refused("path_refused", page="site/con")
            self.refused("path_refused", page="site/page.html.")
            self.refused("path_refused", page="\\site\\page.html")
        self.refused("invalid_request", page="site/page.txt")
        self.refused("not_found", page="site/missing.html")
        self.refused("invalid_request", page="")
        self.refused("invalid_request", page="x" * 500 + ".html")

    @unittest.skipUnless(IS_WINDOWS, "junctions are a Windows feature")
    def test_junctions_cannot_lead_outside(self):
        self.w.junction("link", self.w.outside)
        self.refused("path_refused", page="link/page.html")
        self.refused("path_refused", root="link", page="page.html")
        path, reason = request.served_file(self.w.ws, "/link/secret.txt")
        self.assertEqual((path, reason), (None, "refused"))
        inside = self.w.junction("inside", self.w.ws / "site")    # a junction that stays inside is fine
        self.assertEqual(self.w.validate(base_request(page="inside/page.html")).page,
                         self.w.ws / "site" / "page.html")
        self.assertTrue(inside.exists())

    def test_symbolic_links_cannot_lead_outside(self):
        try:
            os.symlink(self.w.outside / "page.html", self.w.ws / "site" / "linked.html")
        except OSError as exc:
            self.skipTest(f"symbolic links not permitted here ({exc})")
        self.refused("path_refused", page="site/linked.html")

    def test_root_must_be_inside_the_authorised_folders(self):
        self.refused("path_refused", root=str(self.w.outside), page="page.html")
        self.refused("path_refused", root="..", page="outside/page.html")
        req = self.w.validate(base_request(root=str(self.w.outside), page="page.html"),
                              allowed=[self.w.ws, self.w.outside])
        self.assertEqual(req.url, "https://dcgg-render.invalid/page.html")
        self.refused("not_found", root="missing", page="page.html")

    def test_query_selector_and_numbers_are_bounded(self):
        for query in ("a b", "a#b", "a<b", 'a"b', "a\\b", "x" * 2001):
            self.refused("invalid_request", query=query)
        self.refused("invalid_request", viewport=[100])
        self.refused("limit_exceeded", viewport=[4000, 100])
        self.refused("limit_exceeded", viewport=[10, 100])
        self.refused("invalid_request", viewport=[True, 100])
        self.refused("limit_exceeded", scale=3)
        self.refused("limit_exceeded", wait_ms=30_000)
        self.refused("limit_exceeded", timeout_s=500)
        self.refused("limit_exceeded", wait_ms=10_000, timeout_s=10)
        self.refused("invalid_request", capture="pdf")
        self.refused("invalid_request", capture="viewport", selector="#x")
        self.refused("limit_exceeded", capture="viewport", max_images=2)
        self.refused("invalid_request", capture="canvas")
        self.refused("invalid_request", capture="canvas", selector="#x" * 200)
        self.refused("invalid_request", capture="canvas", selector="#x\n")
        self.refused("limit_exceeded", capture="canvas", selector="canvas", max_images=17)

    def test_desktop_sizes_up_to_4k_within_the_device_pixel_ceiling(self):
        # D147: CSS sides 64-3840, area up to 3840x2160 in either orientation; the image (size x scale)
        # at most 4096 a side and 4096x4096 in all, the 0.10.0 maximum (2048x2048 at scale 2)
        for viewport, scale in (([3840, 2160], 1), ([2160, 3840], 1), ([2560, 1440], 1), ([1920, 1080], 2),
                                ([2048, 2048], 2), ([1280, 800], 1), ([390, 844], 2), ([64, 64], 1),
                                ([3840, 64], 1), ([1080, 1920], 2)):
            req = self.w.validate(base_request(viewport=viewport, scale=scale))
            self.assertEqual((list(req.viewport), req.scale), (viewport, scale))
        for viewport, scale, words in (([3841, 100], 1, "from 64 to 3840"), ([3840, 2161], 1, "8,294,400"),
                                       ([3840, 3840], 1, "8,294,400"), ([3840, 2160], 2, "7680x4320"),
                                       ([2560, 1440], 2, "5120x2880"), ([2049, 2048], 2, "4098x4096"),
                                       ([2048, 2049], 2, "4096x4098"), ([63, 100], 1, "from 64")):
            e = self.refused("limit_exceeded", viewport=viewport, scale=scale)
            self.assertIn(words, e.message)

    def test_no_combination_of_sides_and_scale_exceeds_the_ceiling(self):
        sides = (64, 1000, 2047, 2048, 2049, 2160, 2161, 3839, 3840)
        for w in sides:
            for h in sides:
                for scale in render_pkg.SCALES:
                    try:
                        request.check_size(w, h, scale)
                    except RequestError:
                        continue
                    dw, dh = request.device_size(w, h, scale)
                    self.assertLessEqual(max(dw, dh), render_pkg.MAX_IMAGE_SIDE, (w, h, scale))
                    self.assertLessEqual(dw * dh, render_pkg.MAX_IMAGE_PIXELS, (w, h, scale))
                    self.assertLessEqual(w * h, render_pkg.MAX_VIEWPORT_AREA, (w, h, scale))

    def test_the_hint_for_an_image_above_the_ceiling_fits_the_capture(self):
        # R5-4: the bound applies to the viewport whatever the capture, so an element or canvas
        # capture is never offered as a way round it; a viewport capture may be told to use one.
        for capture, selector in (("element", "#office"), ("canvas", "canvas")):
            e = self.refused("limit_exceeded", viewport=[2560, 1440], scale=2, capture=capture, selector=selector)
            self.assertIn("5120x2880", e.message)
            self.assertIn("at most 2048x2048 at scale 2", e.message)
            self.assertIn(f"the {capture} is captured within the viewport", e.message)
            self.assertNotIn("capture an element", e.message)
        e = self.refused("limit_exceeded", viewport=[2560, 1440], scale=2)
        self.assertIn("at most 2048x2048 at scale 2", e.message)
        self.assertIn("capture an element within such a viewport", e.message)
        # the suggested viewport is accepted at that scale, for every capture
        for capture, selector in (("viewport", None), ("element", "#office"), ("canvas", "canvas")):
            kw = {"selector": selector} if selector else {}
            req = self.w.validate(base_request(viewport=[2048, 2048], scale=2, capture=capture, **kw))
            self.assertEqual(req.viewport, (2048, 2048))

    def test_numbers_are_refused_before_any_path_is_resolved(self):
        with unittest.mock.patch.object(request, "real", side_effect=AssertionError("a path was resolved")):
            for kw in ({"viewport": [5000, 100]}, {"viewport": [3840, 2160], "scale": 2}, {"wait_ms": 99_999},
                       {"capture": "canvas"}):
                self.refused("limit_exceeded" if "capture" not in kw else "invalid_request",
                             page="does/not/exist.html", root="nowhere", **kw)
        # the signature is still checked first
        with self.assertRaises(RequestError) as cm:
            self.w.validate(base_request(viewport=[9000, 9000]), expected_ticket="t" * 43)
        self.assertEqual(cm.exception.code, "ticket_refused")

    def test_request_file_size(self):
        with self.assertRaises(RequestError) as cm:
            request.parse(b"{" + b" " * 20_000 + b"}", workspace=self.w.ws, allowed_roots=[self.w.ws])
        self.assertEqual(cm.exception.code, "limit_exceeded")
        with self.assertRaises(RequestError):
            request.parse(b"\xff\xfe", workspace=self.w.ws, allowed_roots=[self.w.ws])

    def test_served_files(self):
        (self.w.ws / "site" / "a b.js").write_text("x", encoding="utf-8")
        root = self.w.ws
        self.assertEqual(request.served_file(root, "/site/a%20b.js")[0], root / "site" / "a b.js")
        self.assertEqual(request.served_file(root, "/site/missing.js"), (None, "not_found"))
        self.assertEqual(request.served_file(root, "/site"), (None, "not_found"))   # folders are not served
        self.assertEqual(request.served_file(root, "/"), (None, "not_found"))
        for bad in ("/../outside/secret.txt", "/site/%2e%2e/%2e%2e/outside/secret.txt", "/site/..%5c..%5csecret.txt",
                    "/site/page.html%00", "/site/x%0a"):
            self.assertEqual(request.served_file(root, bad), (None, "refused"), bad)
        if IS_WINDOWS:
            self.assertEqual(request.served_file(root, "/site/NUL"), (None, "refused"))
            self.assertEqual(request.served_file(root, "/site/page.html:x"), (None, "refused"))
        # Render spools are never served, in any letter case, nor through a link into one.
        spool_file = root / render_pkg.SPOOL_DIRNAME / "run" / "requests" / "x.json"
        spool_file.parent.mkdir(parents=True)
        spool_file.write_text("{}", encoding="utf-8")
        for bad in (f"/{render_pkg.SPOOL_DIRNAME}/run/requests/x.json", "/.DCGG-Render/run/requests/x.json"):
            self.assertEqual(request.served_file(root, bad), (None, "refused"), bad)
        if IS_WINDOWS:
            self.w.junction("into-spool", root / render_pkg.SPOOL_DIRNAME)
            self.assertEqual(request.served_file(root, "/into-spool/run/requests/x.json"), (None, "refused"))

    @unittest.skipUnless(IS_WINDOWS, "network (UNC) and drive paths are Windows forms")
    def test_resolving_never_opens_a_network_or_device_path(self):
        # Found in the final review: "//host/share/x" in a page's request made the host resolve
        # \\host\share\x (an SMB connection, outside every sandbox) before the containment check.
        # The OS functions are replaced by recorders: nothing is opened here.
        root = self.w.ws
        asked: list[str] = []

        def recorder(name):
            def call(path, *a, **k):
                asked.append(str(path))
                raise FileNotFoundError(path)
            return call

        with unittest.mock.patch.object(os, "lstat", recorder("lstat")), \
                unittest.mock.patch.object(os.path, "realpath", recorder("realpath")):
            for url_path in ("//probe-host.invalid/share/x.txt", "/%2fprobe-host.invalid/share/x.txt",
                             "/%2F%2Fprobe-host.invalid/share", "/C:/Windows/win.ini", "/D:/x.txt", "/x/a:secret"):
                request.served_file(root, url_path)
            for path in ("\\\\probe-host.invalid\\share\\x", "//probe-host.invalid/share/x",
                         "\\\\?\\UNC\\probe-host.invalid\\share\\x", "\\\\.\\pipe\\x", "\\\\?\\Volume{0}\\x"):
                with self.assertRaises(OSError):
                    request.real(path)
        self.assertFalse([a for a in asked if a.replace("/", "\\").startswith("\\\\")], asked)
        self.assertFalse([a for a in asked if not a.lower().startswith(str(root)[:3].lower())], asked)
        for bad in ("/C:/Windows/win.ini", "/D:/x.txt", "/x/a:secret"):
            self.assertEqual(request.served_file(root, bad), (None, "refused"), bad)

    @unittest.skipUnless(IS_WINDOWS, "reparse points are a Windows feature")
    def test_a_link_to_a_network_path_is_never_followed(self):
        # A symbolic link needs a privilege this account lacks, so links are simulated: the resolver
        # sees a link whose target is a network path, and must refuse it without opening the target.
        link = self.w.ws / "site" / "net-link"
        real_lstat, opened = os.lstat, []

        def fake_lstat(path, *a, **k):
            opened.append(str(path))
            if os.path.normcase(str(path)) == os.path.normcase(str(link)):
                return _FakeStat(request.IO_REPARSE_TAG_SYMLINK)
            return real_lstat(path, *a, **k)

        for target in ("\\\\probe-host.invalid\\share", "\\\\?\\UNC\\probe-host.invalid\\share", "\\\\.\\pipe\\x",
                       "D:relative", "//probe-host.invalid/share"):
            opened.clear()
            with unittest.mock.patch.object(os, "lstat", fake_lstat), \
                    unittest.mock.patch.object(os, "readlink", lambda p, t=target: t), \
                    unittest.mock.patch.object(os.path, "realpath", side_effect=AssertionError("resolved")):
                with self.assertRaises(OSError, msg=target):
                    request.real(link / "x.txt")
            self.assertFalse([o for o in opened if o.replace("/", "\\").startswith("\\\\")], (target, opened))
        # A link to a local folder is followed, and its result checked like any other path: outside the
        # root, it is not served.
        expected = request.real(self.w.outside / "secret.txt")
        with unittest.mock.patch.object(os, "lstat", fake_lstat), \
                unittest.mock.patch.object(os, "readlink", lambda p: str(self.w.outside)):
            self.assertEqual(request.real(link / "secret.txt"), expected)
            self.assertEqual(request.served_file(self.w.ws, "/site/net-link/secret.txt"), (None, "refused"))


# --------------------------------------------------------------------------------------------------
# The spool protocol, with a stand-in for the render core


class StandIn:
    """Stands in for core.render: writes one small PNG, or fails, or waits until cancelled."""

    def __init__(self, mode: str = "ok", delay: float = 0.0) -> None:
        self.mode, self.delay = mode, delay
        self.calls: list = []
        self.cancelled_seen = threading.Event()

    def __call__(self, req, out_dir: Path, cancelled=lambda: False) -> dict:
        self.calls.append(req)
        started = time.monotonic()
        while time.monotonic() - started < self.delay:
            if cancelled():
                self.cancelled_seen.set()
                return {"ok": False, "request_id": req.request_id, "images": [], "url": req.url,
                        "error": {"code": "cancelled", "message": "cancelled"}, "timing": {}, "page": {},
                        "network": {}, "browser": "stand-in", "warnings": []}
            time.sleep(0.02)
        if self.mode == "fail":
            return {"ok": False, "request_id": req.request_id, "images": [], "url": req.url,
                    "error": {"code": "page_crashed", "message": "the page crashed"}, "timing": {}, "page": {},
                    "network": {}, "browser": "stand-in", "warnings": []}
        images = []
        for n in range(1, (req.max_images if req.capture != "viewport" else 1) + 1):
            png = tiny_png(rgba=(n, 0, 0, 255))
            name = f"{req.request_id}-{n}.png"
            (out_dir / name).write_bytes(png)
            images.append({"file": name, "width": 4, "height": 3, "bytes": len(png),
                           "sha256": hashlib.sha256(png).hexdigest(), "label": f"c{n}"})
        return {"ok": True, "request_id": req.request_id, "images": images, "url": req.url, "error": None,
                "timing": {"total_ms": 1}, "page": {"console": [], "page_errors": []},
                "network": {"served_files": 1, "blocked_count": 0}, "browser": "stand-in", "warnings": []}


class SpoolTests(unittest.TestCase):
    def setUp(self):
        self.w = Workspace(self)
        self.records = self.w.dir / "records"

    def broker(self, renderer=None, run_id: str | None = None):
        b = broker_mod.Broker(workspace=self.w.ws, run_id=run_id or f"20261218-120000-neon-{secrets.token_hex(2)}",
                              agent="neon", allowed_roots=[self.w.ws], log_path=self.records / "render.jsonl",
                              renderer=renderer or StandIn())
        b.start()
        self.addCleanup(lambda: b._stop.is_set() or b.stop())
        return b

    def client_run(self, b, *args: str, env_extra: dict | None = None, ticket: bool = True,
                   timeout: float = 60) -> tuple[int, dict]:
        env = {**os.environ, **(b.env() if ticket else {}), **(env_extra or {})}
        if not ticket:
            env.pop(render_pkg.TICKET_ENV, None)
        proc = subprocess.run([sys.executable, "-I", str(b.spool / render_pkg.CLIENT_NAME), *args],
                              capture_output=True, env=env, cwd=self.w.ws, timeout=timeout)
        return proc.returncode, json.loads(proc.stdout.decode("utf-8"))

    def test_spool_layout_ignore_file_client_and_ticket(self):
        b = self.broker()
        root = self.w.ws / render_pkg.SPOOL_DIRNAME
        self.assertTrue((root / ".gitignore").read_text(encoding="utf-8").rstrip().endswith("*"))
        self.assertEqual((b.spool / render_pkg.CLIENT_NAME).read_bytes(), broker_mod.CLIENT_SOURCE.read_bytes())
        beat = json.loads((b.spool / "broker.json").read_text(encoding="utf-8"))
        self.assertEqual((beat["state"], beat["agent"], beat["run_id"]), ("ready", "neon", b.run_id))
        self.assertLess(time.time() - beat["heartbeat_unix"], 5)
        self.assertEqual(set(b.env()), {render_pkg.TICKET_ENV, render_pkg.SPOOL_ENV})
        # The ticket reaches the agent's environment only: no file in the spool holds it.
        for path in b.spool.rglob("*"):
            if path.is_file():
                self.assertNotIn(b.ticket.encode(), path.read_bytes(), path)

    def test_the_ticket_is_in_no_shared_file_while_a_request_waits(self):
        # Another agent or process in the shared workspace can read the spool: a waiting request
        # carries a signature made with the ticket, never the ticket, and reveals nothing reusable.
        stand_in = StandIn(delay=1.5)
        b = self.broker(stand_in)
        env = {**os.environ, **b.env()}
        proc = subprocess.Popen([sys.executable, "-I", str(b.spool / render_pkg.CLIENT_NAME), "--page",
                                 "site/page.html", "--out", "previews/p.png"], cwd=self.w.ws, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        self.assertTrue(wait_until(lambda: b.state == "rendering", 10))
        waiting = list(b.requests_dir.glob("*.json"))
        self.assertEqual(len(waiting), 1)
        body = json.loads(waiting[0].read_text(encoding="utf-8"))
        self.assertNotIn("ticket", body)
        self.assertRegex(body["mac"], r"^[0-9a-f]{64}$")
        ticket = b.ticket.encode()
        for path in [*self.w.ws.rglob("*"), *self.records.rglob("*")]:
            if path.is_file():
                self.assertNotIn(ticket, path.read_bytes(), path)
        # A copy of the waiting request is no use: changed, it no longer matches its signature.
        copied = {**body, "page": "site/other.html", "request_id": secrets.token_hex(16)}
        (b.requests_dir / f"{copied['request_id']}.json").write_text(json.dumps(copied), encoding="utf-8")
        stdout, stderr = proc.communicate(timeout=60)
        self.assertEqual(proc.returncode, 0, stderr)
        self.assertNotIn(ticket, stdout + stderr)                      # the client's own output
        self.assertTrue(wait_until(lambda: b.counts["refused"] == 1, 10))
        refused = json.loads((b.results_dir / f"{copied['request_id']}.json").read_text(encoding="utf-8"))
        self.assertEqual(refused["error"]["code"], "ticket_refused")
        b.stop()
        for path in self.records.rglob("*"):                           # render.jsonl after the run
            if path.is_file():
                self.assertNotIn(ticket, path.read_bytes(), path)

    @unittest.skipUnless(git_available(), "git not available")
    def test_git_ignores_the_spool_and_attribution_leaves_it_out(self):
        run_git(self.w.ws, "init", "-q")
        b = self.broker()
        self.assertEqual(run_git(self.w.ws, "status", "--porcelain", "--untracked-files=all").strip(),
                         "?? site/page.html")
        # Even if the ignore file were missing, change attribution leaves the spool out.
        git = governance.find_git()
        before = governance.take_snapshot(git, self.w.ws)
        (self.w.ws / render_pkg.SPOOL_DIRNAME / ".gitignore").unlink()
        (b.spool / "requests" / "x.txt").write_text("x", encoding="utf-8")
        (self.w.ws / "site" / "new.txt").write_text("x", encoding="utf-8")
        after = governance.take_snapshot(git, self.w.ws)
        changes, _ = governance.diff_snapshots(before, after, "develop", self.w.dir / "home", git)
        self.assertEqual(changes["changed_paths"], ["site/new.txt"])

    def test_round_trip_and_activity_log(self):
        b = self.broker()
        out = self.w.ws / "previews" / "p.png"
        out.parent.mkdir()
        out.write_bytes(b"old image")   # deleted before the request: never mistaken for the new one
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "previews/p.png")
        self.assertEqual(code, 0, summary)
        self.assertEqual(summary["removed_before"], [str(Path("previews/p.png"))])
        self.assertEqual(decode(out)[:2], (4, 3))
        self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(), summary["images"][0]["sha256"])
        line = json.loads((self.records / "render.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual((line["outcome"], line["agent"], line["identity"]), ("rendered", "neon", "the run's ticket"))
        self.assertEqual(line["request"]["page"], "site/page.html")
        self.assertNotIn(b.ticket, json.dumps(line))
        # Several images: NAME-1.png, NAME-2.png, ...
        code, summary = self.client_run(b, "--page", "site/page.html", "--capture", "canvas", "--selector", "canvas",
                                        "--max-images", "2", "--out", "previews/rooms.png")
        self.assertEqual(code, 0, summary)
        self.assertEqual([Path(i["path"]).name for i in summary["images"]], ["rooms-1.png", "rooms-2.png"])
        summary = b.stop()
        self.assertEqual((summary["requests"], summary["rendered"], summary["images"]), (2, 2, 3))
        self.assertTrue(summary["spool_removed"])
        self.assertFalse((self.w.ws / render_pkg.SPOOL_DIRNAME).exists())

    def test_refusals_reach_the_client(self):
        b = self.broker()
        code, summary = self.client_run(b, "--page", "../outside/page.html", "--out", "p.png")
        self.assertEqual((code, summary["error"]["code"]), (1, "path_refused"))
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "p.png", ticket=False)
        self.assertEqual((code, summary["error"]["code"]), (1, "no_ticket"))
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "p.png",
                                        env_extra={render_pkg.TICKET_ENV: "someone else's"})
        self.assertEqual((code, summary["error"]["code"]), (1, "ticket_refused"))
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "p.jpg")
        self.assertEqual((code, summary["error"]["code"]), (2, "usage_error"))
        self.assertFalse((self.w.ws / "p.png").exists())
        lines = [json.loads(x) for x in (self.records / "render.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([x["outcome"] for x in lines], ["refused", "refused"])
        self.assertIsNone(lines[1]["identity"])   # a request without the run's ticket proves no identity

    def test_failed_render_leaves_no_image(self):
        b = self.broker(StandIn("fail"))
        out = self.w.ws / "p.png"
        out.write_bytes(b"old")
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "p.png")
        self.assertEqual((code, summary["error"]["code"]), (1, "page_crashed"))
        self.assertFalse(out.exists())

    def test_no_broker_stale_broker_and_stopped_broker_fail_fast(self):
        b = self.broker()
        spool = b.spool
        b.stop()
        spool.mkdir(parents=True)
        (spool / "requests").mkdir()
        (spool / "results").mkdir()
        args = ["--page", "site/page.html", "--out", "p.png"]
        env = {**os.environ, render_pkg.TICKET_ENV: "t"}
        cases = {"missing": None,
                 "stale": {"protocol": render_pkg.PROTOCOL, "state": "ready", "heartbeat_unix": time.time() - 60},
                 "stopped": {"protocol": render_pkg.PROTOCOL, "state": "stopped", "heartbeat_unix": time.time()}}
        for name, beat in cases.items():
            if beat is not None:
                (spool / "broker.json").write_text(json.dumps(beat), encoding="utf-8")
            started = time.monotonic()
            proc = subprocess.run([sys.executable, "-I", str(broker_mod.CLIENT_SOURCE), "--spool", str(spool), *args],
                                  capture_output=True, env=env, cwd=self.w.ws, timeout=60)
            self.assertEqual(proc.returncode, 1, name)
            self.assertEqual(json.loads(proc.stdout)["error"]["code"], "no_broker", name)
            self.assertLess(time.monotonic() - started, 5, name)
        remove_tree(self.w.ws / render_pkg.SPOOL_DIRNAME)

    def test_a_result_that_does_not_answer_the_request_is_not_used(self):
        b = self.broker(StandIn(delay=1.0))
        rid = secrets.token_hex(16)
        req = {"protocol": render_pkg.PROTOCOL, "request_id": rid, "page": "site/page.html", "max_images": 1}
        # A result for this id appears before the broker answers (a stale or forged file).
        png = tiny_png()
        (b.results_dir / f"{rid}-1.png").write_bytes(png)
        forged = {"request_id": rid, "request_sha256": "0" * 64, "broker_instance": b.instance, "ok": True,
                  "images": [{"file": f"{rid}-1.png", "sha256": hashlib.sha256(png).hexdigest()}]}
        (b.results_dir / f"{rid}.json").write_text(json.dumps(forged), encoding="utf-8")
        with self.assertRaises(client.ClientError) as cm:
            client.submit(b.spool, req, b.ticket, self.w.ws / "x.png", 10)
        self.assertEqual(cm.exception.code, "stale_result")
        self.assertFalse((self.w.ws / "x.png").exists())
        # A right answer whose image file was replaced afterwards.
        rid2 = secrets.token_hex(16)
        req2 = {**req, "request_id": rid2}
        data = json.dumps(signed(req2, b.ticket)).encode("utf-8")
        good = {**forged, "request_id": rid2, "request_sha256": hashlib.sha256(data).hexdigest(),
                "images": [{"file": f"{rid2}-1.png", "sha256": "f" * 64}]}
        (b.results_dir / f"{rid2}-1.png").write_bytes(png)
        (b.results_dir / f"{rid2}.json").write_text(json.dumps(good), encoding="utf-8")
        with self.assertRaises(client.ClientError) as cm:
            client.submit(b.spool, req2, b.ticket, self.w.ws / "y.png", 10)
        self.assertEqual(cm.exception.code, "stale_result")
        self.assertFalse((self.w.ws / "y.png").exists())

    def test_cancellation_by_the_client_and_by_the_end_of_the_run(self):
        stand_in = StandIn(delay=30)
        b = self.broker(stand_in)
        code, summary = self.client_run(b, "--page", "site/page.html", "--out", "p.png", "--wait-limit", "1")
        self.assertEqual((code, summary["error"]["code"]), (1, "timeout"))
        self.assertTrue(stand_in.cancelled_seen.wait(5), "the broker did not see the client's cancellation")
        self.assertTrue(wait_until(lambda: b.counts["cancelled"] == 1, 5))
        stand_in.cancelled_seen.clear()
        rid = secrets.token_hex(16)
        body = json.dumps(signed(base_request(request_id=rid), b.ticket)).encode()
        broker_mod.write_atomic(b.requests_dir / f"{rid}.json", body)
        self.assertTrue(wait_until(lambda: b.state == "rendering", 5))
        started = time.monotonic()
        summary = b.stop()
        self.assertLess(time.monotonic() - started, 5)
        self.assertTrue(stand_in.cancelled_seen.is_set())
        self.assertEqual(summary["cancelled"], 2)
        self.assertTrue(summary["spool_removed"])

    def test_pending_requests_are_bounded(self):
        stand_in = StandIn(delay=0.5)
        b = self.broker(stand_in)
        for _ in range(render_pkg.MAX_PENDING + 4):
            rid = secrets.token_hex(16)
            (b.requests_dir / f"{rid}.json").write_text(json.dumps(signed(base_request(request_id=rid), b.ticket)),
                                                        encoding="utf-8")
        self.assertTrue(wait_until(lambda: b.counts["refused"] >= 3, 10))
        results = [json.loads(p.read_text(encoding="utf-8")) for p in b.results_dir.glob("*.json")]
        self.assertTrue(any((r.get("error") or {}).get("code") == "queue_full" for r in results))
        b.stop()

    def test_two_runs_in_one_workspace_are_independent(self):
        a = self.broker(StandIn(delay=0.3), run_id="20261218-120000-neon-aaaa")
        c = self.broker(StandIn(delay=0.3), run_id="20261218-120000-codex-cccc")
        results = {}

        def go(b, name):
            results[name] = self.client_run(b, "--page", "site/page.html", "--out", f"{name}.png")

        threads = [threading.Thread(target=go, args=(a, "a")), threading.Thread(target=go, args=(c, "c"))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual((results["a"][0], results["c"][0]), (0, 0))
        # One run's ticket does not open the other run's broker, whatever folder the request is in.
        rid = secrets.token_hex(16)
        (c.requests_dir / f"{rid}.json").write_text(json.dumps(signed(base_request(request_id=rid), a.ticket)),
                                                    encoding="utf-8")
        self.assertTrue(wait_until(lambda: (c.results_dir / f"{rid}.json").exists(), 10))
        self.assertEqual(json.loads((c.results_dir / f"{rid}.json").read_text(encoding="utf-8"))["error"]["code"],
                         "ticket_refused")
        a.stop()
        self.assertTrue((self.w.ws / render_pkg.SPOOL_DIRNAME).is_dir())   # c's spool is still in use
        c.stop()
        self.assertFalse((self.w.ws / render_pkg.SPOOL_DIRNAME).exists())

    def test_an_abandoned_spool_is_removed_by_the_next_broker(self):
        root = broker_mod.ensure_spool_root(self.w.ws)
        old = root / "20261201-000000-neon-dead"
        (old / "requests").mkdir(parents=True)
        (old / "broker.json").write_text(json.dumps({"state": "ready", "heartbeat_unix": time.time() - 7200}),
                                         encoding="utf-8")
        live = root / "20261218-000000-codex-live"
        live.mkdir()
        (live / "broker.json").write_text(json.dumps({"state": "ready", "heartbeat_unix": time.time()}),
                                          encoding="utf-8")
        b = self.broker()
        self.assertFalse(old.exists())
        self.assertTrue(live.exists())
        b.stop()
        remove_tree(live)

    @unittest.skipUnless(IS_WINDOWS, "sets a folder's creation time")
    def test_a_partly_removed_spool_or_profile_is_swept_again_at_once(self):
        # An earlier sweep removed part of the folder (heartbeat included) before a file still held
        # stopped it. That deletion made the folder's modification time new; its age still counts
        # from its creation, so the next sweep finishes the job instead of waiting another hour.
        root = broker_mod.ensure_spool_root(self.w.ws)
        partial = root / "20261201-000000-neon-partial"
        (partial / "results").mkdir(parents=True)
        (partial / "results" / "left.png").write_bytes(b"x")
        set_created(partial, time.time() - 7200)
        os.utime(partial, None)
        young = root / "20261218-000000-codex-starting"                # created a moment ago, no beat yet
        young.mkdir()
        profile = Path(tempfile.mkdtemp(prefix="profile-", dir=browser_mod.temp_root()))
        self.addCleanup(remove_tree, profile)
        (profile / "Default").mkdir()
        set_created(profile, time.time() - 7200)
        os.utime(profile, None)
        b = self.broker()
        self.assertFalse(partial.exists())
        self.assertTrue(young.exists())
        self.assertFalse(profile.exists())
        b.stop()
        remove_tree(young)

    # Heartbeat (Phase 3A, R2-1): on Windows, replacing broker.json is refused ("Access is denied")
    # while another process has it open, as the agent's client does once a second while it waits.

    def _hold_open(self, path: Path, seconds: float) -> threading.Thread:
        handle = open(path, "rb")   # Python's own open: no delete sharing on Windows, like the client's read
        def release():
            time.sleep(seconds)
            handle.close()
        thread = threading.Thread(target=release)
        thread.start()
        self.addCleanup(lambda: (thread.join(10), handle.close()))
        return thread

    def _leftovers(self, b) -> list[str]:
        return [p.name for p in b.spool.iterdir() if p.name.endswith(".tmp")]

    @unittest.skipUnless(os.name == "nt", "the refused replace is Windows behaviour")
    def test_a_heartbeat_refused_for_a_moment_is_written_on_a_later_attempt(self):
        b = self.broker()
        beat_file = b.spool / "broker.json"
        with self.assertRaises(PermissionError):   # the condition itself, as seen in rounds 2 to 5
            probe = beat_file.with_name("probe.tmp")
            probe.write_bytes(b"{}")
            holder = open(beat_file, "rb")
            try:
                os.replace(probe, beat_file)
            finally:
                holder.close()
                probe.unlink(missing_ok=True)
        before = json.loads(beat_file.read_text(encoding="utf-8"))["heartbeat_unix"]
        self._hold_open(beat_file, 0.1)
        time.sleep(0.01)
        b._beat()                                   # no error: written once the reader has let go
        self.assertGreater(json.loads(beat_file.read_text(encoding="utf-8"))["heartbeat_unix"], before)
        self.assertEqual(self._leftovers(b), [])
        self.assertEqual([w for w in b.warnings if "heartbeat" in w], [])

    @unittest.skipUnless(os.name == "nt", "the refused replace is Windows behaviour")
    def test_a_heartbeat_refused_throughout_stays_visible(self):
        b = self.broker()
        beat_file = b.spool / "broker.json"
        total = sum(broker_mod.REPLACE_PAUSES_S)
        holder = self._hold_open(beat_file, total + 2.5)
        started = time.monotonic()
        with self.assertRaises(PermissionError):
            b._beat()
        self.assertGreaterEqual(time.monotonic() - started, total * 0.9)   # bounded: the pauses, then up
        self.assertLess(time.monotonic() - started, total + 1.0)
        self.assertEqual(self._leftovers(b), [])
        # the heartbeat thread reports it, and goes on once the file is free
        self.assertTrue(wait_until(lambda: any("could not write its heartbeat after 5 attempts" in w
                                               for w in b.warnings), 10), b.warnings)
        holder.join(10)
        mark = time.time()
        self.assertTrue(wait_until(lambda: json.loads(beat_file.read_text(encoding="utf-8"))["heartbeat_unix"] > mark,
                                   5))
        self.assertEqual(self._leftovers(b), [])

    def test_only_the_heartbeat_replace_is_repeated(self):
        # Platform-independent: a refused replace is tried again after each pause, then raised; the
        # render's own files (results, images) are written once, without pauses.
        calls, slept = [], []
        real_replace = os.replace
        def refusing(src, dst):
            calls.append(Path(dst).name)
            if Path(dst).name == "broker.json" and len(calls) <= 2:
                raise PermissionError(13, "Access is denied")
            return real_replace(src, dst)
        d = Path(tempfile.mkdtemp(dir=self.w.dir))
        with unittest.mock.patch.object(broker_mod.os, "replace", refusing), \
                unittest.mock.patch.object(broker_mod.time, "sleep", slept.append):
            broker_mod.write_atomic(d / "broker.json", b"{}", broker_mod.REPLACE_PAUSES_S)
            self.assertEqual((calls, slept), (["broker.json"] * 3, list(broker_mod.REPLACE_PAUSES_S[:2])))
            calls.clear()
            with self.assertRaises(PermissionError):
                broker_mod.write_atomic(d / "broker.json", b"{}")   # no pauses given: one attempt
            self.assertEqual(calls, ["broker.json"])
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["broker.json"])   # no temporary file left


def set_created(path: Path, unix_time: float) -> None:
    """Give a folder an earlier creation time (Windows): what the sweeps count a folder's age from."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.SetFileTime.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    # FILE_WRITE_ATTRIBUTES, shared read/write/delete, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS (folders)
    handle = k32.CreateFileW(str(path), 0x100, 7, None, 3, 0x02000000, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        ticks = int(unix_time * 10_000_000) + 116_444_736_000_000_000
        created = wintypes.FILETIME(ticks & 0xFFFFFFFF, ticks >> 32)
        if not k32.SetFileTime(handle, ctypes.byref(created), None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(handle)


# --------------------------------------------------------------------------------------------------
# The render core in the real browser


def integrity_rid(pid: int) -> int | None:
    """The mandatory integrity level of a process (0 untrusted, 0x1000 low, 0x2000 medium), or None."""
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD)]
    adv.GetSidSubAuthorityCount.restype = ctypes.POINTER(ctypes.c_ubyte)
    adv.GetSidSubAuthorityCount.argtypes = [ctypes.c_void_p]
    adv.GetSidSubAuthority.restype = ctypes.POINTER(wintypes.DWORD)
    adv.GetSidSubAuthority.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    hproc = k32.OpenProcess(0x1000, False, pid)
    if not hproc:
        return None
    token = wintypes.HANDLE()
    try:
        if not adv.OpenProcessToken(hproc, 0x0008, ctypes.byref(token)):
            return None
        size = wintypes.DWORD()
        adv.GetTokenInformation(token, 25, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token, 25, buf, size, ctypes.byref(size)):
            return None
        sid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
        count = adv.GetSidSubAuthorityCount(sid)[0]
        return adv.GetSidSubAuthority(sid, count - 1)[0]
    finally:
        if token:
            k32.CloseHandle(token)
        k32.CloseHandle(hproc)


def listening_pids() -> set[int]:
    pids = set()
    for proto in ("TCP", "TCPv6"):
        out = subprocess.run(["netstat", "-ano", "-p", proto], capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[3].upper() == "LISTENING":
                pids.add(int(parts[-1]))
    return pids


def job_limits(job) -> tuple[int, int, int]:
    """(limit flags, job memory limit, active process limit) of a render's job object."""
    info = job._extended_limits()
    job._k32.QueryInformationJobObject(job._handle, 9, ctypes.byref(info), ctypes.sizeof(info), None)
    return (info.BasicLimitInformation.LimitFlags, info.JobMemoryLimit,
            info.BasicLimitInformation.ActiveProcessLimit)


@unittest.skipUnless(EDGE, "Microsoft Edge is not installed")
class EdgeRenderTests(unittest.TestCase):
    def setUp(self):
        self.w = Workspace(self)
        self.out = self.w.dir / "out"
        self.out.mkdir()
        # The profiles this test's browsers use (other renders on the machine may have their own).
        self.profiles: list[Path] = []
        start = browser_mod.Browser.start

        def recording_start(browser):
            try:
                return start(browser)
            finally:
                if browser.profile is not None:
                    self.profiles.append(browser.profile)

        patcher = unittest.mock.patch.object(browser_mod.Browser, "start", recording_start)
        patcher.start()
        self.addCleanup(patcher.stop)

    def render(self, page: str = "site/page.html", **kw):
        core_kw = {k: kw.pop(k) for k in ("intercept_all", "csp", "inspect", "cancelled") if k in kw}
        req = self.w.validate(base_request(page=page, viewport=kw.pop("viewport", [400, 300]),
                                           wait_ms=kw.pop("wait_ms", 100), **kw))
        return req, core.render(req, self.out, **core_kw)

    def image(self, result, n: int = 1):
        return decode(self.out / result["images"][n - 1]["file"])

    def test_captures(self):
        _, r = self.render(query="color=red", viewport=[300, 200], scale=2)
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(self.image(r)[:2], (600, 400))           # viewport at device scale 2
        self.assertTrue(r["timing"]["total_ms"] < 15000)
        _, r = self.render(query="color=red", capture="canvas", selector="canvas", max_images=4)
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual([i["label"] for i in r["images"]], ["c", "d"])    # element ids (or aria-labels)
        w, h, px = self.image(r)
        # Exact canvas pixels, read in an isolated world: the page's own toDataURL override has no effect.
        self.assertEqual((w, h, pixel(px, w, 0, 0), pixel(px, w, 6, 3)), (20, 10, (255, 0, 0, 255), (0, 0, 255, 255)))
        self.assertEqual(self.image(r, 2)[:2], (3, 2))
        _, r = self.render(capture="element", selector="#h")
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(self.image(r)[:2], (400, 40))
        for name in os.listdir(self.out):
            self.assertRegex(name, r"^[0-9a-f]{32}-\d\.png$")     # named after the request: never stale

    def test_desktop_sizes_are_rendered_at_the_requested_size(self):
        # D147: 4K UHD in both orientations at scale 1, and its device-pixel twin 1920x1080 at scale 2
        for viewport, scale, size in (([3840, 2160], 1, (3840, 2160)), ([2160, 3840], 1, (2160, 3840)),
                                      ([2560, 1440], 1, (2560, 1440)), ([1920, 1080], 2, (3840, 2160))):
            _, r = self.render(query="color=red", viewport=viewport, scale=scale)
            self.assertTrue(r["ok"], r["error"])
            self.assertEqual((r["images"][0]["width"], r["images"][0]["height"]), size)
            self.assertEqual(self.image(r)[:2], size)                      # the PNG itself, decoded
        # the page lays out at the CSS viewport: at 3840 wide, 100vw is 3840 CSS pixels
        page = self.w.page("vw.html", "<style>body{margin:0}#b{width:100vw;height:10px;background:#f00}</style>"
                                      "<div id='b'></div>")
        _, r = self.render(page, viewport=[3840, 2160], capture="element", selector="#b")
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(self.image(r)[:2], (3840, 10))

    def test_an_oversized_element_is_refused_before_it_is_captured(self):
        page = self.w.page("tall.html", "<style>body{margin:0}#t{width:100%;height:20000px;background:#36c}</style>"
                                        "<div id='t'></div>")
        _, r = self.render(page, viewport=[1280, 800], scale=2, capture="element", selector="#t")
        self.assertEqual(r["error"]["code"], "too_large")
        self.assertIn("2560x40000", r["error"]["message"])
        self.assertIn("not captured", r["error"]["message"])
        self.assertEqual(r["images"], [])
        _, r = self.render(page, viewport=[1280, 800], scale=1, capture="element", selector="#t")
        self.assertEqual(r["error"]["code"], "too_large")                 # 1280x20000: over 4096 a side
        page = self.w.page("fits.html", "<style>body{margin:0}#t{width:2000px;height:2048px;background:#36c}</style>"
                                        "<div id='t'></div>")
        _, r = self.render(page, viewport=[1280, 800], scale=2, capture="element", selector="#t")
        self.assertTrue(r["ok"], r["error"])                              # 4000x4096: at the ceiling, captured
        self.assertEqual(self.image(r)[:2], (4000, 4096))

    def test_simultaneous_4k_renders_end_cleanly(self):
        results: list = []

        def one():
            results.append(self.render(query="color=red", viewport=[3840, 2160])[1])

        threads = [threading.Thread(target=one) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        self.assertEqual([r["ok"] for r in results], [True, True, True], [r["error"] for r in results])
        self.assertEqual(len({r["images"][0]["file"] for r in results}), 3)
        for profile in self.profiles:
            self.assertFalse(profile.exists(), profile)

    def test_capture_errors(self):
        _, r = self.render(capture="canvas", selector="#none")
        self.assertEqual(r["error"]["code"], "nothing_matched")
        _, r = self.render(capture="element", selector="[[")
        self.assertEqual(r["error"]["code"], "invalid_selector")
        page = self.w.page("big.html", "<canvas width='5000' height='10'></canvas>")
        _, r = self.render(page, capture="canvas", selector="canvas")
        self.assertEqual(r["error"]["code"], "too_large")
        page = self.w.page("away.html", "<script>location.href='about:blank'</script>")
        _, r = self.render(page, wait_ms=500)
        self.assertEqual(r["error"]["code"], "navigated_away")
        self.assertEqual(r["images"], [])

    def test_network_isolation_each_layer(self):
        hits = {"tcp4": 0, "tcp6": 0, "udp": 0}
        stop = threading.Event()
        sockets = []

        def serve(family, host, kind, key):
            s = socket.socket(family, kind)
            s.bind((host, 0))
            s.settimeout(0.2)
            if kind == socket.SOCK_STREAM:
                s.listen(50)
            sockets.append(s)

            def loop():
                while not stop.is_set():
                    try:
                        if kind == socket.SOCK_STREAM:
                            s.accept()[0].close()
                        else:
                            s.recvfrom(4096)
                        hits[key] += 1
                    except OSError:
                        pass
            threading.Thread(target=loop, daemon=True).start()
            return s.getsockname()[1]

        p4 = serve(socket.AF_INET, "127.0.0.1", socket.SOCK_STREAM, "tcp4")
        p6 = serve(socket.AF_INET6, "::1", socket.SOCK_STREAM, "tcp6")
        pu = serve(socket.AF_INET, "127.0.0.1", socket.SOCK_DGRAM, "udp")
        self.addCleanup(lambda: (stop.set(), [s.close() for s in sockets]))
        page = self.w.page("net.html", f"""<!doctype html><html><head>
<link rel="prefetch" href="http://127.0.0.1:{p4}/prefetch"><style>body{{background:url(http://127.0.0.1:{p4}/css)}}</style>
</head><body><img src="http://127.0.0.1:{p4}/img"><img src="http://localhost:{p4}/img2">
<iframe src="http://127.0.0.1:{p4}/frame"></iframe><script src="http://127.0.0.1:{p4}/s.js"></script><script>
for (const u of ['http://127.0.0.1:{p4}/f', 'http://localhost:{p4}/f2', 'http://[::1]:{p6}/f6', 'https://example.com/',
                 'file:///C:/Windows/win.ini', '../../outside/secret.txt'])
  try {{ fetch(u).catch(() => {{}}); }} catch (e) {{}}
try {{ const x = new XMLHttpRequest(); x.open('GET', 'http://127.0.0.1:{p4}/xhr'); x.send(); }} catch (e) {{}}
try {{ new WebSocket('ws://127.0.0.1:{p4}/ws'); new WebSocket('ws://[::1]:{p6}/ws'); }} catch (e) {{}}
try {{ new EventSource('http://127.0.0.1:{p4}/sse'); navigator.sendBeacon('http://127.0.0.1:{p4}/b', 'x'); }} catch (e) {{}}
try {{ new Worker(URL.createObjectURL(new Blob(["fetch('http://127.0.0.1:{p4}/worker')"]))); }} catch (e) {{}}
try {{ const pc = new RTCPeerConnection({{iceServers: [{{urls: 'stun:127.0.0.1:{pu}'}}]}});
       pc.createDataChannel('x'); pc.createOffer().then(o => pc.setLocalDescription(o)); }} catch (e) {{}}
try {{ const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['x']));
       a.download = 'dcgg-render-test-{secrets.token_hex(4)}.txt'; document.body.append(a); a.click(); }} catch (e) {{}}
alert('a dialog');
</script></body></html>""")
        downloads = Path.home() / "Downloads"
        downloads_before = set(os.listdir(downloads)) if downloads.is_dir() else set()
        layers = {"all": {}, "no csp": {"csp": False}, "browser network settings only": {"csp": False,
                                                                                        "intercept_all": False}}
        for name, kw in layers.items():
            _, r = self.render(page, wait_ms=2500, **kw)
            self.assertTrue(r["ok"], (name, r["error"]))
            time.sleep(0.3)
            self.assertEqual(hits, {"tcp4": 0, "tcp6": 0, "udp": 0}, name)
            self.assertGreaterEqual(r["page"]["dialogs_dismissed"], 1, name)
            if name == "no csp":   # the interception layer lists what it refused, the worker's request too
                blocked = "\n".join(r["network"]["blocked"])
                for part in ("/img", "localhost", "[::1]", "example.com", "/xhr", "/worker", "/b"):
                    self.assertIn(part, blocked, name)
                self.assertEqual(r["page"]["attached_targets"].get("worker"), 1)
            self.assertNotIn("outside secret", json.dumps(r))
        if downloads.is_dir():
            self.assertEqual(set(os.listdir(downloads)), downloads_before)

    def test_browser_isolation_and_bounds(self):
        seen = {}

        def inspect(b):
            seen["argv"] = list(b.argv)
            seen["profile"] = b.profile
            seen["processes"] = b.processes()
            seen["levels"] = {p["pid"]: integrity_rid(p["pid"]) for p in seen["processes"]}
            seen["listening"] = listening_pids() & {p["pid"] for p in seen["processes"]}
            seen["limits"] = job_limits(b.job)

        _, r = self.render(inspect=inspect)
        self.assertTrue(r["ok"], r["error"])
        argv = " ".join(seen["argv"])
        for absent in ("--no-sandbox", "--disable-web-security", "--remote-debugging-port", "--allow-file-access"):
            self.assertNotIn(absent, argv)
        self.assertIn("--remote-debugging-pipe", argv)
        self.assertEqual(seen["listening"], set(), "a browser process listens on a TCP port")
        temp = browser_mod.temp_root()
        self.assertTrue(request.within(seen["profile"], temp))      # a throwaway profile, not the user's
        self.assertFalse(seen["profile"].exists())                    # deleted afterwards
        renderers = [p for p in seen["processes"] if "--type=renderer" in (p.get("command_line") or "")]
        self.assertTrue(renderers)
        for p in renderers:   # Chromium's own sandbox: renderers run at untrusted integrity
            self.assertEqual(seen["levels"][p["pid"]], 0, p.get("command_line", "")[:200])
        flags, memory, processes = seen["limits"]
        self.assertTrue(flags & 0x2000 and flags & 0x0200 and flags & 0x0008)
        self.assertEqual((memory, processes), (render_pkg.BROWSER_MEMORY_LIMIT, render_pkg.BROWSER_PROCESS_LIMIT))
        time.sleep(0.5)
        for p in seen["processes"]:
            self.assertFalse(_alive(p["pid"]), p)

    def test_timeout_crash_and_cancellation_end_the_browser(self):
        page = self.w.page("loop.html", "<p>x</p><script>setTimeout(() => { while (true) {} }, 50)</script>")
        seen = {}
        started = time.monotonic()
        _, r = self.render(page, wait_ms=500, timeout_s=5, inspect=lambda b: seen.setdefault("p", b.processes()))
        self.assertEqual(r["error"]["code"], "timeout", r["error"])
        self.assertLess(time.monotonic() - started, 12)
        time.sleep(0.5)
        self.assertFalse(any(_alive(p["pid"]) for p in seen["p"]))
        _, r = self.render(inspect=lambda b: b.job.terminate())      # the browser dies mid-render
        self.assertEqual(r["error"]["code"], "browser_exited", r["error"])
        flag = threading.Event()
        threading.Timer(0.3, flag.set).start()
        started = time.monotonic()
        _, r = self.render(page, wait_ms=4000, timeout_s=20, cancelled=flag.is_set)
        self.assertEqual(r["error"]["code"], "cancelled")
        self.assertLess(time.monotonic() - started, 5)
        _, r = self.render()                                           # and the next render works
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(len(self.profiles), 4)
        self.assertEqual([p for p in self.profiles if p.exists()], [])

    def test_the_browser_ends_with_a_killed_owner_and_its_profile_is_swept_later(self):
        # xagent stopped abruptly (TerminateProcess): Windows closes the job, which ends the browser.
        script = ("import json, sys, time; sys.path.insert(0, sys.argv[1]); "
                  "from xagent_lib.render.browser import Browser; b = Browser((200, 200)); b.start(); "
                  "time.sleep(1.5); print(json.dumps({'pids': [p['pid'] for p in b.processes()], "
                  "'profile': str(b.profile)}), flush=True); time.sleep(120)")
        owner = subprocess.Popen([sys.executable, "-I", "-B", "-c", script, str(Path(browser_mod.__file__).parents[2])],
                                 stdout=subprocess.PIPE)
        self.addCleanup(owner.stdout.close)
        self.addCleanup(lambda: owner.poll() is None and owner.kill())
        state = json.loads(owner.stdout.readline())
        self.assertTrue(state["pids"])
        owner.kill()
        owner.wait(10)
        self.assertTrue(wait_until(lambda: not any(_alive(p) for p in state["pids"]), 10))
        profile = Path(state["profile"])
        self.assertTrue(profile.exists())                              # its owner could not clean up
        set_created(profile, time.time() - 7200)                       # as if this happened an hour ago
        # A later broker's start removes it. Windows may release the last file handle of the ended
        # browser a moment later: until then a sweep reports the folder it could not remove completely,
        # and the next sweep tries again.
        problems = []
        self.assertTrue(wait_until(lambda: not problems.extend(browser_mod.sweep_profiles())
                                   and not profile.exists(), 30), problems)

    @unittest.skipUnless(IS_WINDOWS, "junctions, drive and network paths are Windows forms")
    def test_the_page_cannot_read_files_outside_its_root(self):
        # Synthetic files only. The page is served from site/ and tries every way it has to reach files
        # outside that root: elsewhere in the workspace, outside it, in a render spool, through a
        # junction, as file: URLs, through encoded traversals, drive and network forms. Text leaks are
        # marked by the page itself; visual leaks would show the red "secret" files in the screenshot.
        # Controls inside the root (blue, green, a text) prove the detection works.
        import _winapi
        ws, site = self.w.ws, self.w.ws / "site"
        marker = "LEAK-" + secrets.token_hex(6)
        private = ws / "private"
        spool = site / render_pkg.SPOOL_DIRNAME / "run" / "results"
        for folder in (private, self.w.outside, spool):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "secret.txt").write_text(marker, encoding="utf-8")
            (folder / "red.png").write_bytes(tiny_png(8, 8, (255, 0, 0, 255)))
            (folder / "red.html").write_text(f"<body style='margin:0;background:#ff0000'>{marker}</body>",
                                             encoding="utf-8")
        (site / "control.txt").write_text("control-ok", encoding="utf-8")
        (site / "blue.png").write_bytes(tiny_png(8, 8, (0, 0, 255, 255)))
        (site / "green.html").write_text("<body style='margin:0;background:#00ff00'></body>", encoding="utf-8")
        _winapi.CreateJunction(str(private), str(site / "jpriv"))
        outside_tail = str(self.w.outside)[3:].replace("\\", "/")          # the path without its drive
        ways = [  # each names a file @@ outside the root
            f"{self.w.outside.as_uri()}/@@", f"{private.as_uri()}/@@", "/../private/@@", "/%2e%2e/private/@@",
            "/..%2fprivate%2f@@", "/%2e%2e%2fprivate%2f@@", "/..%5cprivate%5c@@", "/jpriv/@@",
            f"/{render_pkg.SPOOL_DIRNAME}/run/results/@@", "/.DCGG-Render/run/results/@@",
            f"{render_pkg.PAGE_ORIGIN}//localhost/C$/{outside_tail}/@@", f"/C:/{outside_tail}/@@",
            f"/C%3A/{outside_tail}/@@", f"{render_pkg.PAGE_ORIGIN}/%2f%2flocalhost%2fC$/{outside_tail}/@@",
        ]
        texts = [w.replace("@@", "secret.txt") for w in ways]
        text_page = self.w.page("probe-text.html", f"""<canvas id="r" width="{len(texts) + 1}" height="1"></canvas>
<script>
const g = document.getElementById('r').getContext('2d');
const mark = (i, colour) => {{ g.fillStyle = colour; g.fillRect(i, 0, 1, 1); }};
const tries = {json.dumps(texts)};
tries.forEach((u, i) => fetch(u).then(r => r.text())
  .then(t => mark(i, t.includes({json.dumps(marker)}) ? '#ff0000' : '#00ff00'), () => mark(i, '#00ff00')));
fetch('/control.txt').then(r => r.text()).then(t => mark(tries.length, t === 'control-ok' ? '#0000ff' : '#000000'),
                                            () => mark(tries.length, '#000000'));
</script>""")
        cells = "".join(f'<img src="{w.replace("@@", "red.png")}" width="40" height="40">'
                        f'<iframe src="{w.replace("@@", "red.html")}" width="40" height="40" style="border:0"></iframe>'
                        f'<div style="display:inline-block;width:40px;height:40px;'
                        f'background:url(\'{w.replace("@@", "red.png")}\') 0 0/40px 40px"></div>' for w in ways)
        visual_page = self.w.page("probe-visual.html", f"""<body style="margin:0;background:#fff">{cells}
<object data="{self.w.outside.as_uri()}/red.html" width="40" height="40"></object>
<embed src="{self.w.outside.as_uri()}/red.png" width="40" height="40">
<img src="/blue.png" width="40" height="40"><iframe src="/green.html" width="40" height="40" style="border:0"></iframe>
</body>""")
        resolved: list[str] = []
        real = request.real

        def recording_real(path):
            resolved.append(str(path))
            return real(path)

        with unittest.mock.patch.object(request, "real", recording_real):
            for csp in (True, False):                     # with the page's CSP, and with the host's checks alone
                _, r = self.render(text_page.removeprefix("site/"), root="site", capture="canvas", selector="#r",
                                   wait_ms=1500, csp=csp)
                self.assertTrue(r["ok"], r["error"])
                w, h, rgba = self.image(r)
                marks = [pixel(rgba, w, x, 0)[:3] for x in range(w)]
                leaked = [texts[i] for i, m in enumerate(marks[:-1]) if m != (0, 255, 0)]
                self.assertEqual(leaked, [], f"csp={csp}: text read or not settled: {leaked}")
                self.assertEqual(marks[-1], (0, 0, 255), f"csp={csp}: the control text inside the root was not read")
                self.assertNotIn(marker, json.dumps(r))
                _, r = self.render(visual_page.removeprefix("site/"), root="site", viewport=[800, 600], wait_ms=1500,
                                   csp=csp)
                self.assertTrue(r["ok"], r["error"])
                w, h, rgba = self.image(r)
                colours = {}
                for i in range(0, len(rgba), 4):
                    colours[tuple(rgba[i:i + 3])] = colours.get(tuple(rgba[i:i + 3]), 0) + 1
                self.assertEqual(colours.get((255, 0, 0), 0), 0, f"csp={csp}: a red file outside the root was shown")
                self.assertGreater(colours.get((0, 0, 255), 0), 400, f"csp={csp}: the control image did not show")
                self.assertGreater(colours.get((0, 255, 0), 0), 400, f"csp={csp}: the control page did not show")
                self.assertNotIn(marker, json.dumps(r))
        self.assertFalse([p for p in resolved if p.replace("/", "\\").startswith("\\\\")], resolved)

    @unittest.skipUnless(IS_WINDOWS, "junctions are a Windows feature")
    def test_served_files_cannot_escape_through_a_junction(self):
        self.w.junction("link", self.w.outside)
        page = self.w.page("j.html", "<script>fetch('/link/secret.txt').then(r => r.text()).then(t => "
                                     "document.title = t).catch(() => document.title = 'blocked')</script>")
        _, r = self.render(page, wait_ms=500)
        self.assertTrue(r["ok"], r["error"])
        self.assertTrue(any("/link/secret.txt" in b for b in r["network"]["blocked"]))
        self.assertNotIn("outside secret", json.dumps(r))


def _alive(pid: int) -> bool:
    from tests.helpers import pid_alive
    return pid_alive(pid)


# --------------------------------------------------------------------------------------------------
# The broker in an xagent run (fake agy CLI, real Edge)


@unittest.skipUnless(EDGE, "Microsoft Edge is not installed")
class RunTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self)
        (self.sb.ws / "site").mkdir()
        (self.sb.ws / "site" / "page.html").write_text(PAGE, encoding="utf-8")
        self.render_out = self.sb.dir / "render_out.json"

    def run_render(self, *extra, args=None, **kw):
        env = {"FAKE_AGY_RENDER_OUT": str(self.render_out),
               "FAKE_AGY_RENDER_ARGS": json.dumps(args or ["--page", "site/page.html", "--capture", "canvas",
                                                           "--selector", "#c", "--out", "previews/p.png"])}
        return self.sb.run("Render the page.", *extra, scenario="render", env_extra=env, **kw)

    def test_a_run_with_its_broker(self):
        r = self.run_render("--render")
        self.assertEqual(r.code, 0, r.stdout)
        client_out = json.loads(self.render_out.read_text(encoding="utf-8"))
        self.assertEqual(client_out["exit_code"], 0, client_out)
        self.assertEqual(decode(self.sb.ws / "previews" / "p.png")[:2], (20, 10))
        render = r.data["render"]
        self.assertEqual((render["enabled"], render["requests"], render["rendered"], render["images"]),
                         (True, 1, 1, 1))
        self.assertTrue(render["spool_removed"])
        self.assertFalse((self.sb.ws / render_pkg.SPOOL_DIRNAME).exists())
        run_dir = self.sb.run_dir(r)
        line = json.loads((run_dir / "render.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((line["agent"], line["outcome"], line["identity"]), ("neon", "rendered", "the run's ticket"))
        prompt = (run_dir / "prompt.md").read_text(encoding="utf-8")
        self.assertIn("## Rendering (this run)", prompt)
        self.assertIn(str(Path(sys.executable).resolve()), prompt)   # a validated absolute interpreter path
        invocation = json.loads((run_dir / "invocation.json").read_text(encoding="utf-8"))
        self.assertEqual(invocation["render"]["spool"], f"{render_pkg.SPOOL_DIRNAME}/{r.data['run_id']}")
        self.assertNotIn(render_pkg.TICKET_ENV, json.dumps(invocation))
        # The preview is the agent's work (its command names it); the spool is nobody's.
        changed = r.data["workspace_changes"]["changed_paths"]
        self.assertIn("previews/p.png", changed)
        self.assertFalse(any(render_pkg.SPOOL_DIRNAME in p for p in changed))
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertEqual((attribution["possible_paths"], attribution["path_basis"]["previews/p.png"]),
                         (["previews/p.png"], "command"))
        # A continuation keeps rendering, with a broker of its own.
        r2 = self.sb.xagent("continue", r.data["run_id"], "--brief-file", str(self.sb.brief("Again.")),
                            scenario="render", env_extra={"FAKE_AGY_RENDER_OUT": str(self.render_out)})
        self.assertEqual(r2.code, 0, r2.stdout)
        self.assertEqual((r2.data["render"]["enabled"], r2.data["render"]["rendered"]), (True, 1))
        self.assertNotEqual(r2.data["render"]["spool"], render["spool"])

    def test_a_broker_that_cannot_start_and_the_retry_that_keeps_rendering(self):
        (self.sb.ws / render_pkg.SPOOL_DIRNAME).write_text("in the way", encoding="utf-8")   # a file, not a folder
        r = self.run_render("--render")
        self.assertEqual((r.code, r.data["error"]["kind"]), (4, "render_unavailable"), r.stdout)
        self.assertEqual((r.data["render"]["requested"], r.data["render"]["enabled"]), (True, None))
        (self.sb.ws / render_pkg.SPOOL_DIRNAME).unlink()
        retry = self.sb.xagent("retry", r.data["run_id"], "--force", "--dry-run", scenario="render")
        self.assertEqual(retry.code, 0, retry.stdout)
        self.assertEqual(retry.data["render"]["spool"].split("/")[0], render_pkg.SPOOL_DIRNAME)

    def test_without_render_and_read_only(self):
        r = self.run_render()
        self.assertIsNone(r.data["render"])
        client_out = json.loads(self.render_out.read_text(encoding="utf-8"))
        self.assertIsNone(client_out["exit_code"])          # no broker, no spool: nothing to run
        r = self.sb.run("Look.", "--render", "--access", "read-only")
        self.assertEqual(r.code, 2)
        self.assertIn("--render needs --access develop", r.data["error"]["message"])
        r = self.sb.run("Look.", "--render", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["render"]["python"], str(Path(sys.executable).resolve()))


@unittest.skipUnless(EDGE, "Microsoft Edge is not installed")
class DirectModeTests(unittest.TestCase):
    """xagent render: Claude's own use of the render core, with the same controls."""

    def setUp(self):
        self.sb = Sandbox(self)
        (self.sb.ws / "site").mkdir()
        (self.sb.ws / "site" / "page.html").write_text(PAGE, encoding="utf-8")

    def test_render_and_refusals(self):
        out = self.sb.ws / "previews" / "c.png"
        r = self.sb.xagent("render", "--page", "site/page.html", "--capture", "canvas", "--selector", "#c",
                           "--out", str(out))
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual((r.data["schema"], r.data["ok"]), ("xagent.render/1", True))
        self.assertEqual(decode(out)[:2], (20, 10))
        line = json.loads((self.sb.home / "render" / "direct.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((line["agent"], line["mode"], line["outcome"]), ("claude", "direct", "rendered"))
        outside = Path.home() / f"dcgg-render-refused-{secrets.token_hex(4)}" / "x.png"
        r = self.sb.xagent("render", "--page", "site/page.html", "--out", str(outside))
        self.assertEqual(r.code, 3, r.stdout)
        self.assertFalse(outside.parent.exists())                  # refused before anything was created
        spool_out = self.sb.ws / ".DCGG-Render" / "run" / "results" / "x.png"   # never into a spool, any case
        r = self.sb.xagent("render", "--page", "site/page.html", "--out", str(spool_out))
        self.assertEqual(r.code, 3, r.stdout)
        self.assertFalse(spool_out.parent.exists())
        r = self.sb.xagent("render", "--page", "../x.html", "--out", str(out))
        self.assertEqual(r.code, 3, r.stdout)
        r = self.sb.xagent("render", "--page", "site/page.html", "--size", "9000x10", "--out", str(out))
        self.assertEqual(r.code, 2, r.stdout)
        r = self.sb.xagent("render", "--page", "site/page.html", "--size", "3840x2160", "--scale", "2",
                           "--out", str(out))
        self.assertEqual(r.code, 2, r.stdout)
        self.assertIn("7680x4320", r.stdout)
        page = self.sb.ws / "site" / "away.html"
        page.write_text("<script>location.href='about:blank'</script>", encoding="utf-8")
        r = self.sb.xagent("render", "--page", "site/away.html", "--out", str(out))
        self.assertEqual((r.code, r.data["error"]["code"]), (8, "navigated_away"))
        self.assertFalse(out.exists())

    def test_the_tracked_fixture_is_drawn_exactly(self):
        """Three canvases of a page with a script file and a query, from an authorised folder outside the
        workspace: every pixel is the one that the fixture's expected.json defines (D204)."""
        spec = load_expected(FIXTURE / "expected.json")
        site = str(FIXTURE / "site")
        r = self.sb.xagent("render", "--add-dir", site, "--root", site, "--page", spec["page"], "--query",
                           spec["query"], "--capture", "canvas", "--selector", spec["selector"], "--max-images", "8",
                           "--out", str(self.sb.ws / "previews" / "fixture.png"))
        result = evaluate_case({**r.data, "exit_code": r.code}, references_from_spec(spec))
        self.assertTrue(result["passed"], (result, r.stdout))
        self.assertEqual([Path(i["path"]).name for i in r.data["images"]],
                         ["fixture-1.png", "fixture-2.png", "fixture-3.png"])


if __name__ == "__main__":
    unittest.main()
