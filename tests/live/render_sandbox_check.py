"""H6: the render client inside Codex's MXC sandbox, without a model call (codex sandbox).

A broker is started on the host for a fixture workspace, as xagent would for a run; the spool client
then runs inside Codex's AppContainer sandbox (the permission profile the develop access level uses),
exactly as Codex's terminal would run it:

  1. a test page in the workspace, canvas capture (exact pixels checked on the host);
  2. a tracked fixture (tests/fixtures/render-root/site) through --root, an authorised directory outside
     the workspace (read only): three canvases, compared exactly with the images its expected.json
     defines (computed, never captured from a render);
  3. the same client without the run's ticket in its environment: refused by the client;
  4. a request written straight into the spool, signed with a guessed ticket: refused by the broker.
Optional: the DCGG LP Monitor through --root (pilot/, ignored by Git, read only), compared with its
reference captures. Without pilot/, it is reported as skipped; it never stands in for case 2.

The check passes only if each mandatory case passes on its own (tests/render_acceptance.py; xagent
0.11.4, R-TST-01): a render case needs its expected images (never an empty set), a successful render
(ok, exit code 0) and exactly matching images; a case that ran but failed, or is missing, fails it.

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
from tests.render_acceptance import (FIXTURE, FixtureError, aggregate, evaluate_case,  # noqa: E402
                                     load_expected, references_from_files, references_from_spec)
from xagent_lib.render import CLIENT_NAME, PROTOCOL, TICKET_ENV  # noqa: E402
from xagent_lib.render.broker import Broker  # noqa: E402
from xagent_lib.render.request import request_mac  # noqa: E402

CODEX = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
CODEX_HOME = Path(os.environ["USERPROFILE"]) / ".codex-cli"
PROFILE = ["-P", "dcggnet", "-c", 'permissions.dcggnet.extends=":workspace"',
           "-c", "permissions.dcggnet.network.enabled=true"]
FIXTURE_SITE = FIXTURE / "site"
EXPECTED = FIXTURE / "expected.json"
PILOT = REPO / "pilot" / "prototype"
MANDATORY = ("test_page_canvas", "authorised_root_fixture", "without_ticket", "forged_ticket", "spool_removed")
OPTIONAL_MONITOR = "monitor_via_authorised_root"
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


def root_fixture_case(ws: Path, client: str, env: dict) -> dict:
    """Mandatory: the tracked fixture through --root, against its expected images, in canvas order."""
    try:
        spec = load_expected(EXPECTED)
        if not (FIXTURE_SITE / spec["page"]).is_file():
            raise FixtureError("fixture_missing", f"the fixture page {FIXTURE_SITE / spec['page']} does not exist")
    except FixtureError as exc:
        return {"passed": False, "reasons": [str(exc)], "expected_output": str(EXPECTED)}
    r = in_sandbox(ws, [client, "--root", str(FIXTURE_SITE), "--page", spec["page"], "--query", spec["query"],
                        "--size", "400x300", "--wait-ms", "300", "--capture", "canvas", "--selector", spec["selector"],
                        "--max-images", "8", "--out", "previews/root-fixture.png"], env)
    r.update(evaluate_case(r, references_from_spec(spec), ordered=True, workdir=ws))
    return r


def monitor_case(ws: Path, client: str, env: dict) -> dict:
    """Optional: the DCGG LP Monitor through --root, against its reference captures, one to one."""
    r = in_sandbox(ws, [client, "--root", str(PILOT), "--page", "app/DCGG-LP.html",
                        "--query", "view=studies&t=3.5&hold=1&night=1", "--size", "1300x1180", "--wait-ms", "1500",
                        "--capture", "canvas", "--selector", "#studyRooms canvas", "--max-images", "8",
                        "--out", "previews/monitor-night-3.5.png"], env)
    refs = references_from_files(PILOT / "review" / "claude" / "final" / "night" / "03.5s")
    r.update(evaluate_case(r, refs, ordered=False, workdir=ws))
    return r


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
    monitor = PILOT.is_dir()
    roots = [ws] + [p for p in (FIXTURE_SITE, PILOT) if p.is_dir()]
    report: dict = {"codex": str(CODEX), "profile": PROFILE, "workspace": str(ws), "fixture_site": str(FIXTURE_SITE),
                    "mandatory_cases": list(MANDATORY), "cases": {}}
    broker = Broker(workspace=ws, run_id=f"{time.strftime('%Y%m%d-%H%M%S')}-codex-h6chk", agent="codex",
                    allowed_roots=roots, log_path=fixture / "render.jsonl")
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
        r["passed"] = r.get("ok") is True and r.get("pixels_checked") is True
        report["cases"]["test_page_canvas"] = r

        report["cases"]["authorised_root_fixture"] = root_fixture_case(ws, client, env)
        report["cases"][OPTIONAL_MONITOR] = monitor_case(ws, client, env) if monitor else {
            "status": "skipped", "reason": f"optional: {PILOT} is not present (pilot/ is ignored by Git); the "
                                           "mandatory authorised-root case uses the tracked fixture"}

        no_ticket = {k: v for k, v in env.items() if k != TICKET_ENV}
        r = in_sandbox(ws, [client, "--page", "site/page.html", "--out", "previews/x.png"], no_ticket)
        r["passed"] = (r.get("error") or {}).get("code") == "no_ticket"
        report["cases"]["without_ticket"] = r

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
        report["cases"]["forged_ticket"]["passed"] = ((forged_result or {}).get("error") or {}).get("code") \
            == "ticket_refused"
    finally:
        report["broker"] = broker.stop()
    report["spool_exists_after"] = broker.spool.exists()
    report["cases"]["spool_removed"] = {"passed": not report["spool_exists_after"]}
    report["log_lines"] = [json.loads(line) for line in (fixture / "render.jsonl").read_text(encoding="utf-8").splitlines()
                           ] if (fixture / "render.jsonl").exists() else []
    report.update(aggregate(report["cases"], MANDATORY))
    print(json.dumps(report, indent=1))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
