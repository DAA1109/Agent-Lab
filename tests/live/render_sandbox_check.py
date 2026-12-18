"""H6: the render client inside Codex's MXC sandbox, without a model call (codex sandbox).

A broker is started on the host for a fixture workspace, as xagent would for a run; the spool client
then runs inside Codex's AppContainer sandbox (the permission profile the develop access level uses),
exactly as Codex's terminal would run it:

  1. a test page in the workspace, canvas capture (exact pixels checked on the host);
  2. the DCGG LP Monitor through --root, an authorised directory outside the workspace (pilot,
     read only), compared with the reference captures;
  3. the same client without the run's ticket in its environment: refused by the client;
  4. a request written straight into the spool, signed with a guessed ticket: refused by the broker.

    py -3.13 -I tests/live/render_sandbox_check.py --fixture .runtime/h6-fixture
Prints a JSON report. Removes nothing outside the fixture; the broker removes its spool.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "src" / "external-agents" / "scripts"))

from tests.pngdecode import decode, pixel  # noqa: E402
from xagent_lib.render import CLIENT_NAME, PROTOCOL, TICKET_ENV  # noqa: E402
from xagent_lib.render.broker import Broker  # noqa: E402
from xagent_lib.render.request import request_mac  # noqa: E402

CODEX = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
CODEX_HOME = Path(os.environ["USERPROFILE"]) / ".codex-cli"
PROFILE = ["-P", "dcggnet", "-c", 'permissions.dcggnet.extends=":workspace"',
           "-c", "permissions.dcggnet.network.enabled=true"]
PILOT = REPO / "pilot" / "prototype"
PAGE = """<!doctype html><html><body><canvas id="c" width="20" height="10"></canvas><script>
const g = document.getElementById('c').getContext('2d');
g.fillStyle = new URLSearchParams(location.search).get('color') === 'red' ? '#ff0000' : '#00ff00';
g.fillRect(0, 0, 20, 10); g.fillStyle = '#0000ff'; g.fillRect(5, 2, 3, 4);
</script></body></html>"""


def in_sandbox(ws: Path, args: list[str], env: dict) -> dict:
    started = time.monotonic()
    proc = subprocess.run([str(CODEX), "sandbox", *PROFILE, "-C", str(ws), "--", sys.executable, "-I", *args],
                          capture_output=True, env=env, timeout=300)
    out = proc.stdout.decode("utf-8", "replace")
    try:
        report = json.loads(out[out.index("{"):])
    except ValueError:
        report = {"unparsed_stdout": out[-2000:], "stderr": proc.stderr.decode("utf-8", "replace")[-2000:]}
    report["exit_code"] = proc.returncode
    report["wall_s"] = round(time.monotonic() - started, 2)
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", required=True, type=Path)
    opts = ap.parse_args()
    fixture = opts.fixture.resolve()
    ws = fixture / "ws"
    if ws.exists():
        shutil.rmtree(ws)
    (ws / "site").mkdir(parents=True)
    (ws / "site" / "page.html").write_text(PAGE, encoding="utf-8")
    report: dict = {"codex": str(CODEX), "profile": PROFILE, "workspace": str(ws), "cases": {}}
    broker = Broker(workspace=ws, run_id=f"{time.strftime('%Y%m%d-%H%M%S')}-codex-h6chk", agent="codex",
                    allowed_roots=[ws, PILOT], log_path=fixture / "render.jsonl")
    broker.start()
    client = str(broker.spool / CLIENT_NAME)
    env = {**os.environ, "CODEX_HOME": str(CODEX_HOME), **broker.env()}
    try:
        r = in_sandbox(ws, [client, "--page", "site/page.html", "--query", "color=red", "--capture", "canvas",
                            "--selector", "#c", "--size", "200x100", "--wait-ms", "100",
                            "--out", "previews/pattern.png"], env)
        png = ws / "previews" / "pattern.png"
        if png.is_file():
            w, h, px = decode(png)
            r["pixels_checked"] = (w, h) == (20, 10) and pixel(px, w, 0, 0) == (255, 0, 0, 255) \
                and pixel(px, w, 6, 3) == (0, 0, 255, 255)
        report["cases"]["test_page_canvas"] = r

        r = in_sandbox(ws, [client, "--root", str(PILOT), "--page", "app/DCGG-LP.html",
                            "--query", "view=studies&t=3.5&hold=1&night=1", "--size", "1300x1180", "--wait-ms", "1500",
                            "--capture", "canvas", "--selector", "#studyRooms canvas", "--max-images", "8",
                            "--out", "previews/monitor-night-3.5.png"], env)
        refs = {p.stem: decode(p) for p in (PILOT / "review" / "claude" / "final" / "night" / "03.5s").glob("*.png")}
        got = [decode(Path(ws, "previews", f"monitor-night-3.5-{n}.png")) for n in range(1, 6)
               if Path(ws, "previews", f"monitor-night-3.5-{n}.png").is_file()]
        r["reference_matches"] = sorted(name for name, ref in refs.items() if ref in got)
        r["all_references_matched"] = len(got) == len(refs) == len(r["reference_matches"])
        report["cases"]["monitor_via_authorised_root"] = r

        no_ticket = {k: v for k, v in env.items() if k != TICKET_ENV}
        report["cases"]["without_ticket"] = in_sandbox(ws, [client, "--page", "site/page.html",
                                                            "--out", "previews/x.png"], no_ticket)

        rid = secrets.token_hex(16)
        forged = {"protocol": PROTOCOL, "request_id": rid, "page": "site/page.html"}
        forged["mac"] = request_mac("a guessed ticket", forged)
        (broker.requests_dir / f"{rid}.json").write_text(json.dumps(forged), encoding="utf-8")
        deadline = time.monotonic() + 10
        result_path = broker.results_dir / f"{rid}.json"
        while not result_path.exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        forged_result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else None
        report["cases"]["forged_ticket"] = {"outcome": (forged_result or {}).get("outcome"),
                                            "error": (forged_result or {}).get("error")}
    finally:
        report["broker"] = broker.stop()
    report["spool_exists_after"] = broker.spool.exists()
    report["log_lines"] = [json.loads(line) for line in (fixture / "render.jsonl").read_text(encoding="utf-8").splitlines()
                           ] if (fixture / "render.jsonl").exists() else []
    c = report["cases"]
    report["passed"] = bool(c["test_page_canvas"].get("ok") and c["test_page_canvas"].get("pixels_checked")
                            and c["monitor_via_authorised_root"].get("all_references_matched")
                            and (c["without_ticket"].get("error") or {}).get("code") == "no_ticket"
                            and (c["forged_ticket"].get("error") or {}).get("code") == "ticket_refused"
                            and not report["spool_exists_after"])
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
