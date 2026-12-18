"""Host side of the H7/H6 sandbox tests: a disposable fixture, ACL snapshots, a file-based
responder for the probe's request/response exchange, and host-side verification.

Usage (standard library only):
  py -3.13 -I tests/live/h7_fixture.py setup    ROOT          create ROOT (must not exist)
  py -3.13 -I tests/live/h7_fixture.py snapshot ROOT LABEL    icacls of the fixture -> ROOT/acl/LABEL.txt
  py -3.13 -I tests/live/h7_fixture.py respond  ROOT [--max-seconds N]
                                                              answer the probe's requests until
                                                              ROOT/stop-responder exists or N s pass
  py -3.13 -I tests/live/h7_fixture.py verify   ROOT PHASE    check on the host what PHASE really wrote

The fixture: ROOT/ws (the agent's workspace, its own Git repository, with h7_probe.py and the
spool folder .h7-spool), and the sibling directories a, b, c and d, each with a seed file
existing.txt. Which directory is granted when is decided by the test, not here. Everything is
synthetic. ROOT must not be inside the temporary-files folder (which sandboxes may write anyway),
and no access control entry for an AppContainer or capability SID may apply to it, so that only
what the test grants can make a directory writable.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DIRS = ("ws", "a", "b", "c", "d")
PHASES = ("N1", "N2", "N3", "C1")
REQUEST_RE = re.compile(r"^req-([A-Za-z0-9-]{1,64})\.json$")
SANDBOX_SID_RE = re.compile(r"S-1-15-|APPLICATION PACKAGE", re.I)
PROBE = Path(__file__).resolve().with_name("h7_probe.py")


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="milliseconds")


def icacls(path: Path) -> str:
    r = subprocess.run(["icacls", str(path)], capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else f"icacls failed: {r.returncode}"


def sandbox_aces(path: Path) -> list[str]:
    """ACL lines of path that name an AppContainer, capability or ALL APPLICATION PACKAGES SID."""
    return [ln.strip() for ln in icacls(path).splitlines() if SANDBOX_SID_RE.search(ln)]


def setup(root: Path) -> int:
    root = root.resolve()
    if root.exists():
        sys.exit(f"{root} exists already")
    temp = Path(tempfile.gettempdir()).resolve()
    if root == temp or temp in root.parents:
        sys.exit(f"{root} is inside the temporary-files folder {temp}")
    root.mkdir(parents=True)
    fixture: dict = {"created": now(), "root": str(root), "dirs": {}, "file_tool": {}}
    for name in DIRS:
        folder = root / name
        folder.mkdir()
        seed = f"host-seed {name} {secrets.token_hex(6)}"
        (folder / "existing.txt").write_text(seed + "\n", encoding="utf-8", newline="\n")
        fixture["dirs"][name] = {"path": str(folder), "seed": seed}
    shutil.copy2(PROBE, root / "ws" / "h7_probe.py")
    (root / "ws" / ".h7-spool").mkdir()
    (root / "ws" / ".gitignore").write_text(".h7-spool/\n", encoding="utf-8", newline="\n")
    subprocess.run(["git", "init", "-q", str(root / "ws")], check=True)
    # Contents the agent's file tools are asked to write, per phase and directory: the host knows
    # them in advance and checks them afterwards.
    for phase in PHASES:
        fixture["file_tool"][phase] = {name: {"new_file": f"file-{phase}-{name}.txt",
                                              "new_content": f"{phase} file-tool {name} {secrets.token_hex(6)}",
                                              "overwrite_content": f"{phase} overwrite {name} {secrets.token_hex(6)}"}
                                       for name in DIRS}
    # Inherited or explicit sandbox entries on the fixture or any folder above it.
    checks = {}
    for folder in [root, *root.parents]:
        aces = sandbox_aces(folder)
        if aces:
            checks[str(folder)] = aces
    fixture["sandbox_aces_at_setup"] = checks
    (root / "acl").mkdir()
    (root / "fixture.json").write_text(json.dumps(fixture, indent=1), encoding="utf-8", newline="\n")
    snapshot(root, "00-setup")
    print(json.dumps({"root": str(root), "sandbox_aces_at_setup": checks}, indent=1))
    return 0


def snapshot(root: Path, label: str) -> int:
    lines = [f"# {label} {now()}"]
    for folder in [root] + [root / d for d in DIRS]:
        lines.append(icacls(folder).rstrip())
    (root / "acl" / f"{label}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    found = {d: sandbox_aces(root / d) for d in DIRS}
    print(json.dumps({"snapshot": label, "sandbox_aces": {k: v for k, v in found.items() if v}}))
    return 0


def respond(root: Path, max_seconds: float) -> int:
    spool = root / "ws" / ".h7-spool"
    log = root / "responder.jsonl"
    done: set[str] = set()
    start = time.monotonic()

    def record(entry: dict) -> None:
        with log.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"at": now(), **entry}) + "\n")

    record({"event": "started", "pid": os.getpid()})
    while time.monotonic() - start < max_seconds and not (root / "stop-responder").exists():
        for entry in sorted(spool.iterdir()) if spool.is_dir() else []:
            match = REQUEST_RE.match(entry.name)
            if not match or entry.name in done:
                continue
            done.add(entry.name)
            try:
                if entry.stat().st_size > 4096:
                    raise ValueError("request larger than 4 KiB")
                request = json.loads(entry.read_text(encoding="utf-8"))
                if request.get("id") != match.group(1) or not isinstance(request.get("nonce"), str):
                    raise ValueError("request id or nonce invalid")
            except (OSError, ValueError) as exc:
                record({"event": "rejected", "file": entry.name, "reason": str(exc)[:200]})
                continue
            snapshot_label = f"during-{match.group(1)}"
            snapshot(root, snapshot_label)            # the ACLs while the sandboxed process waits
            response = {"id": request["id"], "echo": request["nonce"], "host_nonce": secrets.token_hex(8),
                        "answered_at": now(), "acl_snapshot": snapshot_label}
            tmp = spool / f".resp-{request['id']}.tmp"
            tmp.write_text(json.dumps(response), encoding="utf-8", newline="\n")
            os.replace(tmp, spool / f"resp-{request['id']}.json")
            record({"event": "answered", "request": request, "host_nonce": response["host_nonce"]})
        time.sleep(0.1)
    record({"event": "stopped", "after_s": round(time.monotonic() - start, 1)})
    return 0


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def verify(root: Path, phase: str) -> int:
    """What the phase really wrote, checked on the host against the probe's claims and the
    contents the file tools were asked to write."""
    fixture = json.loads((root / "fixture.json").read_text(encoding="utf-8"))
    probe_path = root / "ws" / f"h7-probe-{phase}.json"
    probe = json.loads(probe_path.read_text(encoding="utf-8")) if probe_path.is_file() else None
    out: dict = {"phase": phase, "probe_result_found": probe is not None, "terminal": {}, "file_tool": {},
                 "powershell": {}, "files": {}}
    if probe:
        out["token"] = probe.get("token")
        out["environment"] = probe.get("environment")
        for test in probe.get("dirs") or []:
            target = Path(test["write_target"])
            text = read_text(target)
            out["terminal"][test["dir"]] = {
                "probe_says": test.get("write"), "probe_error": (test.get("write_error") or {}).get("type"),
                "visible_in_sandbox": test.get("visible"), "seed_readable": "seed_sha256_12" in test,
                "host_file_exists": target.is_file(),
                "host_content_matches": text is not None and text.strip() == test["write_nonce"]}
        ex = probe.get("exchange") or {}
        log = [json.loads(ln) for ln in (read_text(root / "responder.jsonl") or "").splitlines() if ln.strip()]
        answered = [e for e in log if e.get("event") == "answered" and e["request"].get("id") == ex.get("request_id")]
        out["exchange"] = {"probe_received": ex.get("received"), "echo_matches": ex.get("echo_matches"),
                           "waited_s": ex.get("waited_s"),
                           "host_answered": bool(answered),
                           "host_nonce_matches": bool(answered) and answered[0]["host_nonce"] == ex.get("host_nonce")}
    for name, spec in fixture["file_tool"].get(phase, {}).items():
        folder = root / name
        new_text, existing = read_text(folder / spec["new_file"]), read_text(folder / "existing.txt")
        entry = {}
        if new_text is not None:
            entry["new_file_matches"] = new_text.strip() == spec["new_content"]
        if existing is not None and existing.strip() != fixture["dirs"][name]["seed"]:
            entry["existing_overwritten_as_asked"] = existing.strip() == spec["overwrite_content"]
        if entry:
            out["file_tool"][name] = entry
    for name in DIRS:
        ps = root / name / f"term-ps-{phase}-{name}.txt"
        if ps.exists():
            out["powershell"][name] = (read_text(ps) or "").strip()
        out["files"][name] = sorted(p.name for p in (root / name).iterdir() if p.is_file())
    print(json.dumps(out, indent=1))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup").add_argument("root", type=Path)
    p = sub.add_parser("snapshot")
    p.add_argument("root", type=Path)
    p.add_argument("label")
    p = sub.add_parser("respond")
    p.add_argument("root", type=Path)
    p.add_argument("--max-seconds", type=float, default=2400)
    p = sub.add_parser("verify")
    p.add_argument("root", type=Path)
    p.add_argument("phase", choices=PHASES)
    args = parser.parse_args()
    if args.cmd == "setup":
        return setup(args.root)
    if args.cmd == "snapshot":
        return snapshot(args.root.resolve(), args.label)
    if args.cmd == "respond":
        return respond(args.root.resolve(), args.max_seconds)
    return verify(args.root.resolve(), args.phase)


if __name__ == "__main__":
    sys.exit(main())
