"""H6 functional validation: render the DCGG LP Monitor (pilot prototype, read only) and compare it
with the deterministic reference captures made before H6 (review/claude/final/<theme>/<moment>s/).

Two paths, no model call:
  direct   xagent render (Claude's direct use of the render core), in a subprocess;
  broker   a render broker as a run would start it, and the spool client run as a separate process
           with the run's ticket in its environment (as an agent's terminal would run it).

For each theme and moment, every study canvas (#studyRooms canvas, exact canvas pixels) must equal
one reference image exactly (a one-to-one match by RGBA pixels). Cross-checks: night differs from day
and one moment from another, so the match shows the replay moment and theme, not just any render.

    py -3.13 -I tests/live/render_monitor_check.py --out-dir <scratch folder> [--moments 3.5 13.3]
Writes images into --out-dir and prints a JSON report. Records of the direct path go to a scratch
XAGENT_HOME inside --out-dir.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "src" / "external-agents" / "scripts"))

from tests.pngdecode import decode  # noqa: E402
from xagent_lib.render import CLIENT_NAME, TICKET_ENV  # noqa: E402
from xagent_lib.render.broker import Broker  # noqa: E402

XAGENT = REPO / "src" / "external-agents" / "scripts" / "xagent.py"
PAGE = "pilot/prototype/app/DCGG-LP.html"
REFERENCES = REPO / "pilot" / "prototype" / "review" / "claude" / "final"
SELECTOR = "#studyRooms canvas"


def render_args(theme: str, moment: float, out: Path) -> list[str]:
    query = f"view=studies&t={moment:g}&hold=1" + ("&night=1" if theme == "night" else "")
    return ["--page", PAGE, "--query", query, "--size", "1300x1180", "--wait-ms", "1500", "--capture", "canvas",
            "--selector", SELECTOR, "--max-images", "8", "--timeout", "60", "--out", str(out)]


def compare(images: list[Path], ref_dir: Path) -> dict:
    refs = {p.stem: decode(p) for p in sorted(ref_dir.glob("*.png"))}
    rendered = [(p, decode(p)) for p in images]
    matches, unmatched = {}, []
    for path, (w, h, px) in rendered:
        same = [name for name, (rw, rh, rpx) in refs.items() if (rw, rh, rpx) == (w, h, px) and name not in matches.values()]
        if same:
            matches[path.name] = same[0]
        else:
            best = min(refs.items(), key=lambda kv: _diff(kv[1], (w, h, px)))
            unmatched.append({"image": path.name, "size": [w, h], "nearest": best[0],
                              "differing_pixels": _diff(best[1], (w, h, px))})
    return {"references": sorted(refs), "rendered": len(rendered), "exact_matches": matches,
            "unmatched": unmatched, "all_references_matched": sorted(matches.values()) == sorted(refs)}


def _diff(a: tuple, b: tuple) -> int:
    (aw, ah, apx), (bw, bh, bpx) = a, b
    if (aw, ah) != (bw, bh):
        return aw * ah
    return sum(1 for i in range(0, len(apx), 4) if apx[i:i + 4] != bpx[i:i + 4])


def direct(theme: str, moment: float, out_dir: Path, env: dict) -> tuple[dict, list[Path]]:
    out = out_dir / "direct" / theme / f"{moment:04.1f}s" / "study.png"
    started = time.monotonic()
    proc = subprocess.run([sys.executable, "-I", str(XAGENT), "render", "--workspace", str(REPO),
                           *render_args(theme, moment, out)], capture_output=True, env=env, cwd=REPO, timeout=180)
    report = json.loads(proc.stdout.decode("utf-8"))
    report["exit_code"] = proc.returncode
    report["wall_s"] = round(time.monotonic() - started, 2)
    return report, [Path(i["path"]) for i in report.get("images") or []]


def via_broker(broker: Broker, theme: str, moment: float, out_dir: Path) -> tuple[dict, list[Path]]:
    out = out_dir / "broker" / theme / f"{moment:04.1f}s" / "study.png"
    env = {**os.environ, **broker.env()}
    started = time.monotonic()
    proc = subprocess.run([sys.executable, "-I", str(broker.spool / CLIENT_NAME), *render_args(theme, moment, out)],
                          capture_output=True, env=env, cwd=REPO, timeout=240)
    report = json.loads(proc.stdout.decode("utf-8"))
    report["exit_code"] = proc.returncode
    report["wall_s"] = round(time.monotonic() - started, 2)
    return report, [Path(i["path"]) for i in report.get("images") or []]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--moments", type=float, nargs="+", default=[3.5, 13.3])
    ap.add_argument("--themes", nargs="+", default=["night", "day"])
    opts = ap.parse_args()
    out_dir = opts.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "XAGENT_HOME": str(out_dir / "xagent-home"), "PYTHONIOENCODING": "utf-8"}
    report: dict = {"page": PAGE, "selector": SELECTOR, "cases": []}
    fingerprints: dict[tuple, list[bytes]] = {}
    broker = Broker(workspace=REPO, run_id=f"{time.strftime('%Y%m%d-%H%M%S')}-validation-h6", agent="validation",
                    allowed_roots=[REPO], log_path=out_dir / "broker-render.jsonl")
    broker.start()
    try:
        for theme in opts.themes:
            for moment in opts.moments:
                ref_dir = REFERENCES / theme / f"{moment:04.1f}s"
                for path_name, fn in (("direct", lambda: direct(theme, moment, out_dir, env)),
                                      ("broker", lambda: via_broker(broker, theme, moment, out_dir))):
                    run, images = fn()
                    case = {"path": path_name, "theme": theme, "moment": moment, "ok": run.get("ok"),
                            "exit_code": run["exit_code"], "wall_s": run["wall_s"], "timing": run.get("timing"),
                            "error": run.get("error"), "labels": [i.get("label") for i in run.get("images") or []],
                            "console": (run.get("page") or {}).get("console", [])[:5],
                            "page_errors": (run.get("page") or {}).get("page_errors", [])[:5],
                            "blocked_count": (run.get("network") or {}).get("blocked_count"),
                            "not_found": (run.get("network") or {}).get("not_found")}
                    if images:
                        case["comparison"] = compare(images, ref_dir)
                        fingerprints[(path_name, theme, moment)] = [decode(p)[2] for p in images]
                    report["cases"].append(case)
    finally:
        report["broker"] = broker.stop()
    cross = []
    for path_name in ("direct", "broker"):
        for moment in opts.moments:
            a, b = fingerprints.get((path_name, "night", moment)), fingerprints.get((path_name, "day", moment))
            if a and b:
                cross.append({"path": path_name, "moment": moment, "night_differs_from_day": a != b})
        for theme in opts.themes:
            if len(opts.moments) >= 2:
                a = fingerprints.get((path_name, theme, opts.moments[0]))
                b = fingerprints.get((path_name, theme, opts.moments[1]))
                if a and b:
                    cross.append({"path": path_name, "theme": theme, "moments": opts.moments[:2],
                                  "moments_differ": a != b})
    report["cross_checks"] = cross
    report["passed"] = (all(c.get("ok") and c.get("comparison", {}).get("all_references_matched")
                            for c in report["cases"])
                        and all(v for c in cross for k, v in c.items() if k.endswith(("differs_from_day", "differ"))))
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
