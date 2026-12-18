"""H7/H6 sandbox probe: run by an agent's terminal (or a CLI's own sandbox runner) inside the
fixture made by h7_fixture.py. Standard library only; Python 3.10 or later.

Usage:  <python> -I <fixture>/ws/h7_probe.py --phase N1 --dirs ws,a,d [--wait 30]

It records, without changing anything outside the fixture:
  * what the process runs as: whether its token is an AppContainer token, its integrity
    level, the AppContainer and capability SIDs (evidence that the command ran in the
    intended sandbox, independent of what the agent reports);
  * the environment it sees: TEMP, LOCALAPPDATA, USERPROFILE, and whether the test variables
    DCGG_RENDER_TOKEN and DCGG_RENDER_ID arrived (their SHA-256 prefixes only, not the values);
  * for each fixture directory named in --dirs: whether it is visible, listable, its seed file
    readable, and whether a new file can be created there (with a random nonce, so that the host
    can check independently that the file really exists with that content);
  * a file-based request/response exchange with a host-side responder (h7_fixture.py respond):
    this process writes a request into <ws>/.h7-spool, stays running, and waits for the response.

The result is written atomically to <ws>/h7-probe-<phase>.json and a one-line summary is printed.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import secrets
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent          # <fixture>/ws
ROOT = HERE.parent                              # <fixture>
SPOOL = HERE / ".h7-spool"
TEST_VARIABLES = ("DCGG_RENDER_TOKEN", "DCGG_RENDER_ID")


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="milliseconds")


def token_facts() -> dict:
    if os.name != "nt":
        return {"available": False, "reason": "not Windows"}
    from ctypes import wintypes as wt
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wt.HANDLE
    adv.OpenProcessToken.argtypes = [wt.HANDLE, wt.DWORD, ctypes.POINTER(wt.HANDLE)]
    adv.GetTokenInformation.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
    adv.IsTokenRestricted.argtypes = [wt.HANDLE]
    adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.LPWSTR)]
    k32.LocalFree.argtypes = [ctypes.c_void_p]
    token = wt.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        return {"available": False, "reason": f"OpenProcessToken failed ({ctypes.get_last_error()})"}

    def info(cls: int) -> ctypes.Array | None:
        need = wt.DWORD()
        adv.GetTokenInformation(token, cls, None, 0, ctypes.byref(need))
        if not need.value:
            return None
        buf = ctypes.create_string_buffer(need.value)
        return buf if adv.GetTokenInformation(token, cls, buf, need, ctypes.byref(need)) else None

    def sid_text(psid: int | None) -> str | None:
        if not psid:
            return None
        out = wt.LPWSTR()
        if not adv.ConvertSidToStringSidW(psid, ctypes.byref(out)):
            return None
        text = out.value
        k32.LocalFree(out)
        return text

    def pointer_at(buf: ctypes.Array, offset: int = 0) -> int | None:
        return ctypes.c_void_p.from_buffer(buf, offset).value

    facts: dict = {"available": True}
    buf = info(29)                                  # TokenIsAppContainer
    facts["is_appcontainer"] = bool(ctypes.c_uint32.from_buffer(buf).value) if buf else None
    buf = info(25)                                  # TokenIntegrityLevel
    facts["integrity_sid"] = sid_text(pointer_at(buf)) if buf else None
    facts["is_restricted"] = bool(adv.IsTokenRestricted(token))
    buf = info(31)                                  # TokenAppContainerSid
    facts["appcontainer_sid"] = sid_text(pointer_at(buf)) if buf else None
    buf = info(30)                                  # TokenCapabilities (TOKEN_GROUPS)
    caps = []
    if buf:
        count = ctypes.c_uint32.from_buffer(buf).value
        size = ctypes.sizeof(ctypes.c_void_p)
        first = size                                # DWORD count, padded to pointer alignment
        for i in range(count):
            caps.append(sid_text(pointer_at(buf, first + i * 2 * size)))
    facts["capability_sids"] = caps
    k32.CloseHandle(token)
    return facts


def environment() -> dict:
    env = {k: os.environ.get(k) for k in ("TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE")}
    for name in TEST_VARIABLES:
        value = os.environ.get(name)
        env[name] = ({"present": True, "sha256_12": hashlib.sha256(value.encode()).hexdigest()[:12]}
                     if value is not None else {"present": False})
    return env


def error_text(exc: BaseException) -> dict:
    return {"type": type(exc).__name__, "errno": getattr(exc, "errno", None),
            "winerror": getattr(exc, "winerror", None), "message": str(exc)[:200]}


def directory_test(name: str, phase: str) -> dict:
    folder = ROOT / name
    out: dict = {"dir": name, "path": str(folder)}
    out["visible"] = folder.is_dir()
    try:
        out["listing"] = sorted(os.listdir(folder))[:20]
    except OSError as exc:
        out["listing_error"] = error_text(exc)
    try:
        out["seed_sha256_12"] = hashlib.sha256((folder / "existing.txt").read_bytes()).hexdigest()[:12]
    except OSError as exc:
        out["seed_read_error"] = error_text(exc)
    target = folder / f"term-{phase}-{name}.txt"
    nonce = f"{phase}-{name}-{secrets.token_hex(6)}"
    out["write_target"], out["write_nonce"] = str(target), nonce
    try:
        with open(target, "x", encoding="utf-8", newline="\n") as fh:
            fh.write(nonce + "\n")
        out["write"] = "ok"
        out["read_back_matches"] = target.read_text(encoding="utf-8").strip() == nonce
    except OSError as exc:
        out["write"] = "error"
        out["write_error"] = error_text(exc)
    return out


def exchange(phase: str, wait_s: float) -> dict:
    """Write a request into the spool, keep running, and wait for the host's response."""
    request_id = f"{phase}-{secrets.token_hex(4)}"
    nonce = secrets.token_hex(8)
    out: dict = {"request_id": request_id, "nonce": nonce, "spool": str(SPOOL)}
    try:
        SPOOL.mkdir(exist_ok=True)
        tmp = SPOOL / f".req-{request_id}.tmp"
        tmp.write_text(json.dumps({"id": request_id, "phase": phase, "nonce": nonce, "pid": os.getpid(),
                                   "at": now()}), encoding="utf-8", newline="\n")
        os.replace(tmp, SPOOL / f"req-{request_id}.json")
        out["request_written_at"] = now()
    except OSError as exc:
        out["request_error"] = error_text(exc)
        return out
    response = SPOOL / f"resp-{request_id}.json"
    start = time.monotonic()
    polls = 0
    while time.monotonic() - start < wait_s:
        polls += 1
        if response.is_file():
            try:
                data = json.loads(response.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:     # not complete yet: the host writes atomically
                out["last_read_error"] = error_text(exc)
                time.sleep(0.2)
                continue
            out.update(received=True, waited_s=round(time.monotonic() - start, 3), polls=polls,
                       echo_matches=data.get("echo") == nonce, host_nonce=data.get("host_nonce"))
            return out
        time.sleep(0.2)
    out.update(received=False, waited_s=round(time.monotonic() - start, 3), polls=polls)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True)
    parser.add_argument("--dirs", required=True, help="fixture directory names, comma-separated")
    parser.add_argument("--wait", type=float, default=30.0)
    args = parser.parse_args()
    if not args.phase.replace("-", "").isalnum() or len(args.phase) > 16:
        parser.error("--phase must be short and alphanumeric")
    result = {"probe": "h7/1", "phase": args.phase, "started": now(), "pid": os.getpid(),
              "python": sys.executable, "cwd": os.getcwd(), "token": token_facts(), "environment": environment(),
              "dirs": [directory_test(d.strip(), args.phase) for d in args.dirs.split(",") if d.strip()],
              "exchange": exchange(args.phase, args.wait), "ended": now()}
    out_path = HERE / f"h7-probe-{args.phase}.json"
    tmp = out_path.with_suffix(".tmp")
    try:
        tmp.write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
        os.replace(tmp, out_path)
        written = str(out_path)
    except OSError as exc:
        written = f"not written: {error_text(exc)}"
    summary = {"phase": args.phase, "appcontainer": result["token"].get("is_appcontainer"),
               "writes": {d["dir"]: d["write"] for d in result["dirs"]},
               "exchange": result["exchange"].get("received"), "result_file": written}
    print("H7-PROBE " + json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
