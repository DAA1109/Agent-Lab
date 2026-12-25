"""H6: the render client inside Codex's MXC sandbox, without a model call (codex sandbox).

A broker is started on the host for a fixture workspace, as xagent would for a run; the spool client
then runs inside Codex's AppContainer sandbox (the permission profile the develop access level uses),
exactly as Codex's terminal would run it. The program, its environment and the MXC sandbox are those of a
run: from the registry (XAGENT_REGISTRY, if set), found by the adapter's own functions:

  1. a test page in the workspace, canvas capture (exact pixels checked on the host);
  2. a tracked fixture (tests/fixtures/render-root/site) through --root, an authorised directory outside
     the workspace (read only): three canvases, compared exactly with the images its expected.json
     defines (computed, never captured from a render);
  3. the same client without the run's ticket in its environment: refused by the client;
  4. a request written straight into the spool, signed with a guessed ticket: refused by the broker;
  5. the spool is gone once the broker has stopped.
Apart from Microsoft Edge and the Codex CLI, it needs only this repository: the broker may serve the
workspace and the fixture's site, and no other folder (D204).

The check passes only if each mandatory case passes on its own (tests/render_acceptance.py; xagent
0.11.4, R-TST-01): a render case needs its expected images (never an empty set), a successful render
(ok, exit code 0) and exactly matching images; a case that ran but failed, or is missing, fails it.

    py -3.13 -I tests/live/render_sandbox_check.py --fixture .runtime/h6-fixture
Prints a JSON report. Removes nothing outside the fixture; the broker removes its spool.
"""

from __future__ import annotations

import argparse
import json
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
                                     load_expected, references_from_spec)
from xagent_lib.config import load_registry  # noqa: E402
from xagent_lib.drivers import DRIVERS  # noqa: E402
from xagent_lib.drivers.codex_environment import SANDBOX_ARGS  # noqa: E402
from xagent_lib.process import resolve_executable  # noqa: E402
from xagent_lib.render import CLIENT_NAME, PROTOCOL, TICKET_ENV  # noqa: E402
from xagent_lib.render.broker import Broker  # noqa: E402
from xagent_lib.render.request import request_mac  # noqa: E402

PROFILE = [*SANDBOX_ARGS, "-P", "dcggnet", "-c", 'permissions.dcggnet.extends=":workspace"',
           "-c", "permissions.dcggnet.network.enabled=true"]
FIXTURE_SITE = FIXTURE / "site"
EXPECTED = FIXTURE / "expected.json"
MANDATORY = ("test_page_canvas", "authorised_root_fixture", "without_ticket", "forged_ticket", "spool_removed")
PAGE = """<!doctype html><html><body><canvas id="c" width="20" height="10"></canvas><script>
const g = document.getElementById('c').getContext('2d');
g.fillStyle = new URLSearchParams(location.search).get('color') === 'red' ? '#ff0000' : '#00ff00';
g.fillRect(0, 0, 20, 10); g.fillStyle = '#0000ff'; g.fillRect(5, 2, 3, 4);
</script></body></html>"""


def trusted_codex() -> tuple[list[str], dict]:
    """The program and the environment that a run of Codex gets."""
    cfg = load_registry()[0]["agents"]["codex"]
    env, _ = DRIVERS[cfg["driver"]].run_environment(cfg)
    return resolve_executable(cfg["executable"]), env


def in_sandbox(ws: Path, args: list[str], env: dict) -> dict:
    started = time.monotonic()
    codex, _ = trusted_codex()
    proc = subprocess.run([*codex, "sandbox", *PROFILE, "-C", str(ws), "--", sys.executable, "-I", *args],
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
    r.update(evaluate_case(r, references_from_spec(spec), workdir=ws))
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", required=True, type=Path)
    opts = ap.parse_args()
    codex, codex_env = trusted_codex()
    fixture = opts.fixture.resolve()
    ws = fixture / "ws"
    if ws.exists():
        shutil.rmtree(ws)
    (ws / "site").mkdir(parents=True)
    (ws / "site" / "page.html").write_text(PAGE, encoding="utf-8")
    report: dict = {"codex": codex[0], "codex_home": codex_env["CODEX_HOME"], "profile": PROFILE,
                    "workspace": str(ws), "fixture_site": str(FIXTURE_SITE),
                    "mandatory_cases": list(MANDATORY), "cases": {}}
    broker = Broker(workspace=ws, run_id=f"{time.strftime('%Y%m%d-%H%M%S')}-codex-h6chk", agent="codex",
                    allowed_roots=[ws, FIXTURE_SITE], log_path=fixture / "render.jsonl")
    broker.start()
    client = str(broker.spool / CLIENT_NAME)
    env = {**codex_env, **broker.env()}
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
