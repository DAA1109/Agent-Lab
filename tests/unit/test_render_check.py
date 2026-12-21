"""The live render check's pass rules (0.11.4; engineering review R-TST-01, Razer V0 Case 2).

tests/live/render_sandbox_check.py checks the render client inside Codex's sandbox. Its second case
rendered the DCGG LP Monitor through --root, an authorised directory outside the workspace, and
compared the captures with reference images; the page and the references were both in pilot/, which
Git ignores. On Razer, pilot/ was missing: the render failed (not_found), and the check still passed,
because
- the comparison accepted empty sets (zero references, zero images, zero matches: 0 == 0 == 0);
- the overall result required that comparison, but not the case's own `ok`.

The check now renders a small tracked fixture (tests/fixtures/render-root) through --root, against
expected images that the fixture defines (expected.json: computed, never captured from a render), and
passes only if every mandatory case passes on its own. The Monitor case is optional: without
pilot/, it is reported as skipped and never counts as a pass; when it runs, it must pass.

The tests run the check's own main() offline: the real render broker, client, request validation
(the authorised root included) and ticket checks, with two stand-ins: a renderer in place of
Microsoft Edge, and an ordinary subprocess in place of Codex's sandbox. No browser, Codex or model.
"""

from __future__ import annotations

import contextlib
import functools
import hashlib
import importlib
import importlib.util
import io
import json
import re
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

from tests.helpers import ROOT, import_lib, remove_tree
from tests.pngdecode import decode

broker_mod = import_lib("render.broker")      # also switches bytecode writing off before the script loads
request_mod = import_lib("render.request")

LIVE_SCRIPT = ROOT / "tests" / "live" / "render_sandbox_check.py"
FIXTURE = ROOT / "tests" / "fixtures" / "render-root"


def load_check():
    spec = importlib.util.spec_from_file_location("render_sandbox_check", LIVE_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CHECK = load_check()


def acceptance():
    """The pass rules (new in 0.11.4): imported per test, so the reproductions above run without it."""
    return importlib.import_module("tests.render_acceptance")


# --- images, made here independently of the module under test --------------------------------------

def paint(width: int, height: int, fill, rects=()) -> bytes:
    """RGBA pixels: fill, then each (x, y, w, h, rgba) over it, in order."""
    px = bytearray(bytes(fill) * (width * height))
    for x, y, w, h, colour in rects:
        for row in range(y, y + h):
            for col in range(x, x + w):
                i = (row * width + col) * 4
                px[i:i + 4] = bytes(colour)
    return bytes(px)


def png(width: int, height: int, rgba: bytes) -> bytes:
    stride = width * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(height))

    def chunk(kind: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


RED, GREEN, BLUE, BLACK = (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (0, 0, 0, 255)
PATTERN = ("c", 20, 10, paint(20, 10, RED, [(5, 2, 3, 4, BLUE)]))          # the test page with ?color=red


def fixture_images() -> list[tuple]:
    """The fixture's expected images, painted here from expected.json."""
    spec = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
    return [(i["label"], i["width"], i["height"], paint(i["width"], i["height"], i["fill"], i["rects"]))
            for i in spec["images"]]


MONITOR_REFS = [("study-1", 6, 4, paint(6, 4, GREEN, [(1, 1, 2, 2, BLACK)])),
                ("study-2", 6, 4, paint(6, 4, BLUE, [(3, 0, 3, 4, RED)]))]


# --- the stand-ins ----------------------------------------------------------------------------------

class Pictures:
    """Stands in for Microsoft Edge (core.render): answers each request with the images its case's
    scenario gives, a list of (label, width, height, rgba), or a function returning one (read only when
    that case renders), or {"fail": code}. Defaults: the test page's pattern and the fixture's expected
    images. A list ending with CORRUPT adds an image whose checksum is wrong: the client writes the
    images before it and then fails (stale_result), so matching files remain although the render failed."""

    CORRUPT = "corrupt"

    def __init__(self, scenario: dict, roots: dict[str, Path]) -> None:
        self.scenario = scenario
        self.roots = {name: request_mod.real(path) for name, path in roots.items() if path and path.exists()}
        self.calls: list[str] = []

    def case_of(self, req) -> str:
        return next((name for name, root in self.roots.items() if req.root == root), "test_page")

    def __call__(self, req, out_dir: Path, cancelled=lambda: False) -> dict:
        case = self.case_of(req)
        self.calls.append(case)
        default = {"test_page": lambda: [PATTERN], "fixture": fixture_images}.get(case, list)
        plan = self.scenario.get(case, default)
        plan = plan() if callable(plan) else plan
        base = {"request_id": req.request_id, "url": req.url, "timing": {"total_ms": 1}, "page": {},
                "network": {"served_files": 1, "not_found": [], "blocked_count": 0}, "browser": "stand-in",
                "warnings": []}
        if isinstance(plan, dict):
            return {**base, "ok": False, "images": [], "error": {"code": plan["fail"], "message": "stand-in"}}
        images = []
        for n, item in enumerate(plan, 1):
            label, w, h, rgba = item if item != self.CORRUPT else ("corrupt", 2, 2, paint(2, 2, BLACK))
            data = png(w, h, rgba)
            name = f"{req.request_id}-{n}.png"
            (out_dir / name).write_bytes(data)
            images.append({"file": name, "width": w, "height": h, "bytes": len(data), "label": label,
                           "sha256": "0" * 64 if item == self.CORRUPT else hashlib.sha256(data).hexdigest()})
        return {**base, "ok": True, "images": images, "error": None}


def run_client(ws: Path, args: list[str], env: dict) -> dict:
    """In place of in_sandbox: the same client and arguments, without Codex's sandbox around them."""
    started = time.monotonic()
    proc = subprocess.run([sys.executable, "-I", *args], capture_output=True, env=env, cwd=ws, timeout=120)
    out = proc.stdout.decode("utf-8", "replace")
    report = json.loads(out[out.index("{"):])
    report["exit_code"] = proc.returncode
    report["wall_s"] = round(time.monotonic() - started, 2)
    return report


class LiveCheckHarness(unittest.TestCase):
    def run_check(self, scenario: dict | None = None, *, monitor: list | None = None,
                  fixture: Path | None = None, expected: Path | None = None) -> tuple[int, dict, Pictures]:
        """Run the check's main(). monitor: None, no pilot/ (as on Razer); else pilot/ with the page
        and these reference images. fixture, expected: replace the tracked fixture's paths."""
        tmp = Path(tempfile.mkdtemp(prefix="xagent-render-check-"))
        self.addCleanup(remove_tree, tmp)
        pilot = tmp / "pilot" / "prototype"
        if monitor is not None:
            (pilot / "app").mkdir(parents=True)
            (pilot / "app" / "DCGG-LP.html").write_text("<p>Monitor stand-in</p>", encoding="utf-8")
            refs = pilot / "review" / "claude" / "final" / "night" / "03.5s"
            refs.mkdir(parents=True)
            for name, w, h, rgba in monitor:
                (refs / f"{name}.png").write_bytes(png(w, h, rgba))
        site = fixture if fixture is not None else getattr(CHECK, "FIXTURE_SITE", None)
        pictures = Pictures(scenario or {}, {"fixture": site, "monitor": pilot})
        out = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(CHECK, "PILOT", pilot))
            stack.enter_context(mock.patch.object(CHECK, "Broker", functools.partial(broker_mod.Broker,
                                                                                       renderer=pictures)))
            stack.enter_context(mock.patch.object(CHECK, "in_sandbox", run_client))
            stack.enter_context(mock.patch.object(sys, "argv", ["render_sandbox_check.py", "--fixture",
                                                                 str(tmp / "h6-fixture")]))
            if fixture is not None:
                stack.enter_context(mock.patch.object(CHECK, "FIXTURE_SITE", fixture, create=True))
            if expected is not None:
                stack.enter_context(mock.patch.object(CHECK, "EXPECTED", expected, create=True))
            stack.enter_context(contextlib.redirect_stdout(out))
            code = CHECK.main()
        return code, json.loads(out.getvalue()), pictures

    def check_fails(self, code: int, report: dict) -> None:
        self.assertEqual((code, report["passed"]), (1, False),
                         json.dumps(report.get("cases"), indent=1, default=str)[:3000])


class ReproductionTests(LiveCheckHarness):
    """The two causes of the false pass, each reproduced on its own (they fail on 0.11.3's check)."""

    def test_v0_case_2_a_failed_authorised_root_render_fails_the_check(self):
        """Razer V0 Case 2: pilot/ missing, the authorised-root render fails (not_found); the other
        cases pass. Now the mandatory root case is the tracked fixture; it fails here too."""
        code, report, _ = self.run_check({"fixture": {"fail": "not_found"}})
        self.check_fails(code, report)

    def test_a_failed_render_with_matching_files_fails_the_check(self):
        """The case's own ok is required: the client fails after writing images that match."""
        code, report, _ = self.run_check({"fixture": lambda: fixture_images() + [Pictures.CORRUPT],
                                          "monitor": MONITOR_REFS + [Pictures.CORRUPT]}, monitor=MONITOR_REFS)
        self.check_fails(code, report)

    def test_empty_reference_and_output_sets_fail_the_check(self):
        """No references and no images is no match. (Synthetic: a successful render without images;
        the real core reports nothing_matched instead.)"""
        tmp = Path(tempfile.mkdtemp(prefix="xagent-render-check-"))
        self.addCleanup(remove_tree, tmp)
        empty = tmp / "expected.json"
        empty.write_text(json.dumps({"page": "page.html", "query": "set=reference", "selector": "#swatches canvas",
                                     "images": []}), encoding="utf-8")
        code, report, _ = self.run_check({"fixture": [], "monitor": []}, monitor=[], expected=empty)
        self.check_fails(code, report)


class CheckTests(LiveCheckHarness):
    """The revised check, end to end (offline)."""

    def test_the_tracked_fixture_passes_and_the_missing_monitor_is_skipped(self):
        code, report, pictures = self.run_check()
        self.assertEqual((code, report["passed"]), (0, True), json.dumps(report["cases"], indent=1)[:3000])
        c = report["cases"]
        root = c["authorised_root_fixture"]
        self.assertTrue(root["passed"])
        self.assertEqual((root["expected"], root["rendered"]), (3, 3))
        self.assertEqual(root["matches"], ["swatch-a", "swatch-b", "swatch-c"])
        self.assertEqual(c["monitor_via_authorised_root"]["status"], "skipped")
        self.assertIn("pilot", c["monitor_via_authorised_root"]["reason"])
        self.assertEqual(report["skipped_cases"], ["monitor_via_authorised_root"])
        self.assertEqual(report["failed_cases"], [])
        # The preserved checks: canvas pixels, the missing and the forged ticket, the spool removed.
        self.assertTrue(c["test_page_canvas"]["pixels_checked"])
        self.assertEqual(c["without_ticket"]["error"]["code"], "no_ticket")
        self.assertEqual(c["forged_ticket"]["error"]["code"], "ticket_refused")
        self.assertFalse(report["spool_exists_after"])
        self.assertEqual(sorted(pictures.calls), ["fixture", "test_page"])   # the Monitor was not rendered

    def test_the_monitor_runs_when_present_and_must_pass(self):
        code, report, pictures = self.run_check({"monitor": list(reversed(MONITOR_REFS))}, monitor=MONITOR_REFS)
        self.assertEqual((code, report["passed"]), (0, True), json.dumps(report["cases"], indent=1)[:3000])
        self.assertTrue(report["cases"]["monitor_via_authorised_root"]["passed"])
        self.assertEqual(report["skipped_cases"], [])
        code, report, _ = self.run_check({"monitor": MONITOR_REFS[:1]}, monitor=MONITOR_REFS)
        self.check_fails(code, report)
        self.assertEqual(report["failed_cases"], ["monitor_via_authorised_root"])

    def test_the_monitor_never_stands_in_for_the_fixture(self):
        code, report, _ = self.run_check({"fixture": {"fail": "page_crashed"}, "monitor": MONITOR_REFS},
                                         monitor=MONITOR_REFS)
        self.check_fails(code, report)
        self.assertTrue(report["cases"]["monitor_via_authorised_root"]["passed"])
        self.assertEqual(report["failed_cases"], ["authorised_root_fixture"])

    def test_a_missing_fixture_fails_before_rendering(self):
        tmp = Path(tempfile.mkdtemp(prefix="xagent-render-check-"))
        self.addCleanup(remove_tree, tmp)
        code, report, pictures = self.run_check(fixture=tmp / "absent" / "site", expected=tmp / "absent.json")
        self.check_fails(code, report)
        root = report["cases"]["authorised_root_fixture"]
        self.assertFalse(root["passed"])
        self.assertTrue(root["reasons"][0].startswith("fixture_missing"), root["reasons"])
        self.assertNotIn("fixture", pictures.calls)

    def test_wrong_contents_fail(self):
        images = fixture_images()
        images[1] = (images[1][0], images[1][1], images[1][2], paint(images[1][1], images[1][2], BLACK))
        code, report, _ = self.run_check({"fixture": images})
        self.check_fails(code, report)
        root = report["cases"]["authorised_root_fixture"]
        self.assertEqual([r.split(":")[0] for r in root["reasons"]], ["content_mismatch"])
        self.assertEqual(root["mismatches"][0]["expected"], "swatch-b")

    def test_a_wrong_count_fails(self):
        code, report, _ = self.run_check({"fixture": fixture_images()[:2]})
        self.check_fails(code, report)
        self.assertIn("count_mismatch", [r.split(":")[0] for r in report["cases"]["authorised_root_fixture"]["reasons"]])

    def test_a_failed_mandatory_case_fails_the_check(self):
        """Each mandatory case counts on its own, the preserved canvas check included."""
        wrong = ("c", 20, 10, paint(20, 10, GREEN, [(5, 2, 3, 4, BLUE)]))   # the query did not arrive
        code, report, _ = self.run_check({"test_page": [wrong]})
        self.check_fails(code, report)
        self.assertEqual(report["failed_cases"], ["test_page_canvas"])
        self.assertTrue(report["cases"]["authorised_root_fixture"]["passed"])


class AcceptanceTests(unittest.TestCase):
    """The pass rules (tests/render_acceptance.py), case by case."""

    def setUp(self):
        self.a = acceptance()
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-render-accept-"))
        self.addCleanup(remove_tree, self.dir)
        self.refs = self.a.references_from_spec(self.a.load_expected(FIXTURE / "expected.json"))

    def outputs(self, images: list[tuple], *, ok: bool = True, exit_code: int = 0, write=None) -> dict:
        """A client report naming files previews/out-<n>.png; write: which of them exist (default all)."""
        listed = []
        for n, (label, w, h, rgba) in enumerate(images, 1):
            path = self.dir / "previews" / f"out-{n}.png"
            if write is None or n in write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(png(w, h, rgba))
            listed.append({"path": str(path), "width": w, "height": h, "label": label})
        if not ok:
            return {"ok": False, "error": {"code": "stale_result", "message": "x"}, "exit_code": exit_code or 1}
        return {"ok": True, "images": listed, "exit_code": exit_code}

    def codes(self, result: dict) -> list[str]:
        return [r.split(":")[0] for r in result["reasons"]]

    def test_matching_outputs_pass(self):
        result = self.a.evaluate_case(self.outputs(fixture_images()), self.refs, ordered=True)
        self.assertEqual((result["passed"], result["reasons"]), (True, []))
        self.assertEqual(result["matches"], ["swatch-a", "swatch-b", "swatch-c"])

    def test_an_empty_reference_set_fails(self):
        result = self.a.evaluate_case(self.outputs([]), [], ordered=True)
        self.assertFalse(result["passed"])
        self.assertEqual(self.codes(result), ["no_reference"])

    def test_a_missing_output_fails(self):
        result = self.a.evaluate_case(self.outputs(fixture_images(), write={1, 3}), self.refs, ordered=True)
        self.assertFalse(result["passed"])
        self.assertIn("output_missing", self.codes(result))

    def test_a_failed_render_fails_although_matching_files_exist(self):
        self.outputs(fixture_images())                       # matching files on disk, from before
        result = self.a.evaluate_case(self.outputs(fixture_images(), ok=False), self.refs, ordered=True)
        self.assertFalse(result["passed"])
        self.assertEqual(self.codes(result), ["render_failed"])
        report = self.outputs(fixture_images(), exit_code=1)  # ok, but the client process failed
        self.assertEqual(self.codes(self.a.evaluate_case(report, self.refs, ordered=True)), ["render_failed"])

    def test_a_wrong_count_fails(self):
        for images in (fixture_images()[:2], fixture_images() + [fixture_images()[0]]):
            with self.subTest(rendered=len(images)):
                result = self.a.evaluate_case(self.outputs(images), self.refs, ordered=True)
                self.assertFalse(result["passed"])
                self.assertIn("count_mismatch", self.codes(result))

    def test_wrong_contents_with_the_right_count_fail(self):
        images = fixture_images()
        label, w, h, rgba = images[2]
        changed = bytearray(rgba)
        changed[0:4] = bytes(RED)                             # one pixel
        images[2] = (label, w, h, bytes(changed))
        result = self.a.evaluate_case(self.outputs(images), self.refs, ordered=True)
        self.assertFalse(result["passed"])
        self.assertEqual(self.codes(result), ["content_mismatch"])
        self.assertEqual(result["mismatches"], [{"image": 3, "expected": "swatch-c", "label": "swatch-c",
                                                 "problem": "pixels", "differing_pixels": 1}])

    def test_images_in_the_wrong_order_fail(self):
        images = fixture_images()
        result = self.a.evaluate_case(self.outputs([images[1], images[0], images[2]]), self.refs, ordered=True)
        self.assertFalse(result["passed"])
        self.assertEqual(self.codes(result), ["content_mismatch"])

    def test_relative_image_paths_are_the_clients(self):
        """The client reports paths relative to its own working directory (the check's workspace)."""
        report = self.outputs(fixture_images())
        for image in report["images"]:
            image["path"] = str(Path(image["path"]).relative_to(self.dir))
        self.assertTrue(self.a.evaluate_case(report, self.refs, ordered=True, workdir=self.dir)["passed"])
        elsewhere = self.dir / "elsewhere"
        result = self.a.evaluate_case(report, self.refs, ordered=True, workdir=elsewhere)
        self.assertEqual(self.codes(result), ["output_missing"] * 3)

    def test_an_unreadable_output_fails(self):
        report = self.outputs(fixture_images())
        Path(report["images"][0]["path"]).write_bytes(b"not a PNG")
        result = self.a.evaluate_case(report, self.refs, ordered=True)
        self.assertFalse(result["passed"])
        self.assertIn("output_unreadable", self.codes(result))

    def test_unordered_matching_is_one_to_one(self):
        refs = [{"name": n, "label": None, "width": w, "height": h, "rgba": px} for n, w, h, px in MONITOR_REFS]
        same_twice = self.outputs([MONITOR_REFS[0], MONITOR_REFS[0]])
        self.assertFalse(self.a.evaluate_case(same_twice, refs, ordered=False)["passed"])
        swapped = self.outputs([MONITOR_REFS[1], MONITOR_REFS[0]])
        self.assertTrue(self.a.evaluate_case(swapped, refs, ordered=False)["passed"])

    def test_references_from_files(self):
        folder = self.dir / "refs"
        folder.mkdir()
        for name, w, h, rgba in MONITOR_REFS:
            (folder / f"{name}.png").write_bytes(png(w, h, rgba))
        refs = self.a.references_from_files(folder)
        self.assertEqual([(r["name"], r["width"], r["height"], r["rgba"]) for r in refs], MONITOR_REFS)
        self.assertEqual(self.a.references_from_files(self.dir / "absent"), [])

    def test_aggregate(self):
        ok, bad = {"passed": True}, {"passed": False}
        skipped = {"status": "skipped", "reason": "x"}
        cases = [
            ({"a": ok, "b": ok}, True, [], []),
            ({"a": ok, "b": bad}, False, ["b"], []),
            ({"a": ok}, False, ["b"], []),                                   # a mandatory case is missing
            ({"a": ok, "b": skipped}, False, ["b"], ["b"]),                  # a mandatory case cannot be skipped
            ({"a": ok, "b": {"passed": "yes"}}, False, ["b"], []),           # only True passes
            ({"a": ok, "b": ok, "opt": skipped}, True, [], ["opt"]),         # an optional case may be skipped
            ({"a": ok, "b": ok, "opt": bad}, False, ["opt"], []),            # but if it runs, it must pass
        ]
        for given, passed, failed, skipped_names in cases:
            with self.subTest(cases=given):
                result = self.a.aggregate(given, ("a", "b"))
                self.assertEqual((result["passed"], result["failed_cases"], result["skipped_cases"]),
                                 (passed, failed, skipped_names))


class FixtureTests(unittest.TestCase):
    """The tracked fixture: present, non-empty, and its page draws what expected.json defines."""

    def setUp(self):
        self.a = acceptance()

    def test_expected_output_is_defined_and_not_empty(self):
        spec = self.a.load_expected(FIXTURE / "expected.json")
        self.assertEqual([i["label"] for i in spec["images"]], ["swatch-a", "swatch-b", "swatch-c"])
        pixels = [self.a.expected_rgba(i) for i in spec["images"]]
        self.assertEqual(len(set(pixels)), 3)                                     # all different
        self.assertEqual(self.a.expected_rgba(spec["images"][0])[:4], bytes([255, 0, 0, 255]))
        a = spec["images"][0]
        i = (2 * a["width"] + 2) * 4                                              # (2, 2): the first rectangle
        self.assertEqual(self.a.expected_rgba(a)[i:i + 4], bytes(a["rects"][0][4]))
        self.assertEqual([(i["label"], i["width"], i["height"], self.a.expected_rgba(i)) for i in spec["images"]],
                         fixture_images())                                        # as painted independently here

    def test_the_page_matches_the_expected_output(self):
        spec = self.a.load_expected(FIXTURE / "expected.json")
        page = (FIXTURE / "site" / spec["page"]).read_text(encoding="utf-8")
        swatches = page[page.index('<div id="swatches">'):page.index("</div>")]
        canvases = [(m[0], int(m[1]), int(m[2]))
                    for m in re.findall(r'<canvas id="([\w-]+)" width="(\d+)" height="(\d+)"', swatches)]
        self.assertEqual(canvases, [(i["label"], i["width"], i["height"]) for i in spec["images"]])
        self.assertIn('<canvas id="decoy"', page[page.index("</div>"):])          # outside the selector
        self.assertEqual(spec["selector"], "#swatches canvas")
        script = (FIXTURE / "site" / "swatches.js").read_text(encoding="utf-8")
        table = script[script.index("/* SWATCHES-BEGIN */") + 20:script.index("/* SWATCHES-END */")]
        drawn = json.loads(table[table.index("["):table.rindex("]") + 1])
        self.assertEqual(drawn, spec["images"])
        self.assertIn("'set') === 'reference'", script)
        self.assertEqual(spec["query"], "set=reference")

    def test_invalid_fixtures_are_refused(self):
        tmp = Path(tempfile.mkdtemp(prefix="xagent-render-accept-"))
        self.addCleanup(remove_tree, tmp)
        good = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))
        bad_rect = json.loads(json.dumps(good))
        bad_rect["images"][0]["rects"][0][0] = 99                                 # outside the canvas
        cases = {"fixture_missing": None, "fixture_invalid": "{not json", "no_reference": {**good, "images": []}}
        cases_rect = {"fixture_invalid": bad_rect}
        for code, content in [*cases.items(), *cases_rect.items()]:
            with self.subTest(code=code, content=str(content)[:30]):
                path = tmp / f"{code}.json"
                if content is not None:
                    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
                with self.assertRaises(self.a.FixtureError) as ctx:
                    self.a.load_expected(path)
                self.assertEqual(ctx.exception.code, code)


if __name__ == "__main__":
    unittest.main()
