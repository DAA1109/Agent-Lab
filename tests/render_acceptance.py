"""Pass rules for the live render check (tests/live/render_sandbox_check.py; xagent 0.11.4, engineering
review R-TST-01, Razer V0 Case 2).

Pure functions: no browser, sandbox or broker, so tests/unit/test_render_check.py can check every rule
offline. A case passes only on positive evidence:
- its references exist and are not empty (an empty set is never a match);
- the render itself succeeded: the client reported ok and exited 0;
- it gave exactly as many images as there are references, each a readable PNG file that exists;
- image n equals reference n exactly (the canvas's label, size and every RGBA pixel).
The overall result passes only if every mandatory case passed on its own (`passed` is True) and no other
case in the report failed. A case that is missing or did not run never counts as a pass.
"""

from __future__ import annotations

import json
from pathlib import Path

from tests.pngdecode import decode

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "render-root"


class FixtureError(Exception):
    """The fixture or its expected output is missing or unusable: code fixture_missing,
    fixture_invalid or no_reference."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def _colour(value: object) -> bool:
    return isinstance(value, list) and len(value) == 4 and all(isinstance(c, int) and 0 <= c <= 255 for c in value)


def _size(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def load_expected(path: Path) -> dict:
    """The fixture's expected output (expected.json), checked: a non-empty list of images, each defined
    exactly (see expected_rgba)."""
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FixtureError("fixture_missing", f"the expected output {path} does not exist") from None
    except (OSError, ValueError) as exc:
        raise FixtureError("fixture_invalid", f"{path} could not be read: {exc}") from None
    if not isinstance(spec, dict) or not all(isinstance(spec.get(k), str) for k in ("page", "query", "selector")):
        raise FixtureError("fixture_invalid", f"{path} needs page, query and selector")
    images = spec.get("images")
    if not isinstance(images, list):
        raise FixtureError("fixture_invalid", f"{path} has no list of images")
    if not images:
        raise FixtureError("no_reference", f"{path} defines no image: an empty set is never a match")
    for n, image in enumerate(images, 1):
        if not (isinstance(image, dict) and isinstance(image.get("label"), str) and image["label"]
                and _size(image.get("width")) and _size(image.get("height")) and _colour(image.get("fill"))
                and isinstance(image.get("rects"), list)):
            raise FixtureError("fixture_invalid", f"image {n} needs a label, a width, a height, a fill and rects")
        for rect in image["rects"]:
            if not (isinstance(rect, list) and len(rect) == 5 and all(isinstance(v, int) for v in rect[:4])
                    and _colour(rect[4]) and rect[0] >= 0 and rect[1] >= 0 and _size(rect[2]) and _size(rect[3])
                    and rect[0] + rect[2] <= image["width"] and rect[1] + rect[3] <= image["height"]):
                raise FixtureError("fixture_invalid", f"image {n} ({image['label']}): rect {rect} is not "
                                                      "[x, y, width, height, rgba] inside the image")
    if len({i["label"] for i in images}) != len(images):
        raise FixtureError("fixture_invalid", "image labels must be unique")
    return spec


def expected_rgba(image: dict) -> bytes:
    """An expected image's pixels, computed: width x height of fill, then each rect over it in order."""
    width = image["width"]
    px = bytearray(bytes(image["fill"]) * (width * image["height"]))
    for x, y, w, h, colour in image["rects"]:
        row = bytes(colour) * w
        for line in range(y, y + h):
            start = (line * width + x) * 4
            px[start:start + 4 * w] = row
    return bytes(px)


def references_from_spec(spec: dict) -> list[dict]:
    return [{"label": i["label"], "width": i["width"], "height": i["height"], "rgba": expected_rgba(i)}
            for i in spec["images"]]


def _differing(a: bytes, b: bytes) -> int:
    return sum(1 for i in range(0, min(len(a), len(b)), 4) if a[i:i + 4] != b[i:i + 4])


def evaluate_case(report: dict | None, references: list[dict], *, workdir: Path | None = None) -> dict:
    """Whether a render case passed, and why not. report: the client's JSON report with exit_code; its
    image n must be reference n (document order).
    workdir: the client's working directory, which its relative image paths are relative to."""
    report = report or {}
    reasons: list[str] = []
    if not references:
        reasons.append("no_reference: there is no expected image; an empty set is never a match")
    ok = report.get("ok") is True and report.get("exit_code") == 0
    if not ok:
        err = report.get("error") or {}
        detail = err.get("code") or "no error code"
        if err.get("message"):
            detail += f": {err['message']}"
        reasons.append(f"render_failed: ok={report.get('ok')!r}, exit code {report.get('exit_code')!r}, {detail}")
    images = (report.get("images") or []) if ok else []
    result = {"passed": False, "reasons": reasons, "expected": len(references), "rendered": len(images),
              "matches": [], "mismatches": []}
    if not ok:
        return result
    if len(images) != len(references):
        reasons.append(f"count_mismatch: {len(images)} image(s) rendered, {len(references)} expected")
    decoded = []
    for n, image in enumerate(images, 1):
        path = Path(str(image.get("path") or ""))
        if workdir is not None and not path.is_absolute():
            path = workdir / path
        if not image.get("path") or not path.is_file():
            reasons.append(f"output_missing: image {n} ({image.get('path')}) does not exist")
            decoded.append(None)
            continue
        try:
            decoded.append(decode(path))
        except (OSError, ValueError) as exc:
            reasons.append(f"output_unreadable: image {n} ({path}): {exc}")
            decoded.append(None)
    for n, (image, pixels, ref) in enumerate(zip(images, decoded, references), 1):
        if pixels is None:
            continue
        width, height, rgba = pixels
        problem = ("label" if image.get("label") != ref["label"]
                   else "size" if (width, height) != (ref["width"], ref["height"])
                   else "pixels" if rgba != ref["rgba"] else None)
        if problem is None:
            result["matches"].append(ref["label"])
        else:
            entry = {"image": n, "expected": ref["label"], "label": image.get("label"), "problem": problem}
            if problem == "pixels":
                entry["differing_pixels"] = _differing(rgba, ref["rgba"])
            result["mismatches"].append(entry)
    if result["mismatches"]:
        reasons.append(f"content_mismatch: {len(result['mismatches'])} image(s) differ from their reference")
    result["passed"] = not reasons and len(result["matches"]) == len(references) == len(images) > 0
    return result


def aggregate(cases: dict[str, dict], mandatory: tuple[str, ...]) -> dict:
    """The overall result: every mandatory case passed (passed is True; a case that is missing or did not
    run does not), and no other case in the report failed."""
    failed = [name for name in mandatory if (cases.get(name) or {}).get("passed") is not True]
    failed += [name for name, case in cases.items() if name not in mandatory and case.get("passed") is not True]
    return {"passed": not failed, "failed_cases": failed}
