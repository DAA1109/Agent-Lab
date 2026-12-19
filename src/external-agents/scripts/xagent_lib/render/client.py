"""dcgg_render: render a page through this run's render broker (DCGG infrastructure, xagent H6).

Your terminal's sandbox cannot start a browser. This client hands the page to the broker, which
renders it outside the sandbox with headless Microsoft Edge (no network, a throwaway profile) and
returns PNG images. The client never starts a browser itself.

    python -I dcgg_render.py --page app/index.html --query "view=a&t=3.5" --size 1280x800 \
        --wait-ms 1000 --out .preview/view-a.png
    python -I dcgg_render.py --page app/index.html --capture canvas --selector "#board canvas" \
        --max-images 6 --out .preview/rooms.png          # writes rooms-1.png ... rooms-6.png

--page is relative to the workspace (or to --root, a folder inside the workspace or an authorised
directory). The page and the files it loads are served from https://dcgg-render.invalid/; any
other request is blocked and listed. Project settings travel only in --query. Captures: the
viewport, elements (--capture element) or canvas pixels (--capture canvas), by CSS selector.

The output file(s) are deleted first, so an image you find afterwards is always this render's.
Requests are signed with the run's ticket (DCGG_RENDER_TICKET, from the environment); the ticket
itself is never written anywhere. Keep it out of files and output.
Prints a JSON summary; exit 0 when rendered, 1 when not, 2 for a usage error.
Standard library only; it must keep working when copied on its own.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

PROTOCOL = "dcgg-render/1"
TICKET_ENV = "DCGG_RENDER_TICKET"
STALE_HEARTBEAT_S = 6.0
CAPTURES = ("viewport", "element", "canvas")
IMAGE_NAME = re.compile(r"^[0-9a-f]{32}-[0-9]{1,2}\.png$")


def canonical(request: dict) -> bytes:
    """The bytes a request's signature covers (the same function as xagent's request.canonical)."""
    body = {k: v for k, v in request.items() if k != "mac"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def request_mac(ticket: str, request: dict) -> str:
    """HMAC-SHA-256 of the canonical request, keyed with the run's ticket (as request.request_mac)."""
    return hmac.new(ticket.encode("utf-8"), PROTOCOL.encode("ascii") + b"\n" + canonical(request),
                    hashlib.sha256).hexdigest()


class ClientError(Exception):
    def __init__(self, code: str, message: str, exit_code: int = 1) -> None:
        super().__init__(message)
        self.code, self.message, self.exit_code = code, message, exit_code


def add_request_arguments(p: argparse.ArgumentParser) -> None:
    """The request options, shared with xagent's direct mode (xagent render)."""
    p.add_argument("--page", required=True, help="the page: a .html, .htm, .xhtml or .svg file")
    p.add_argument("--root", help="folder to serve the page and its files from (default: the workspace)")
    p.add_argument("--query", default="", help="query string for the page, e.g. view=studies&t=3.5")
    p.add_argument("--size", default="1280x800",
                   help="viewport WIDTHxHEIGHT in CSS pixels: 64-3840 each, up to 3840x2160 in either orientation")
    p.add_argument("--scale", type=int, default=1, choices=(1, 2),
                   help="device pixel ratio; the image (size x scale) is at most 4096 pixels a side")
    p.add_argument("--wait-ms", type=int, default=500, help="milliseconds to wait after the page has loaded")
    p.add_argument("--capture", choices=CAPTURES, default="viewport")
    p.add_argument("--selector", help="CSS selector for --capture element or canvas")
    p.add_argument("--max-images", type=int, default=1, help="element/canvas captures: at most this many (1-16)")
    p.add_argument("--timeout", type=int, default=60, help="seconds the render may take (5-120)")
    p.add_argument("--out", required=True, help="PNG file to write (several: NAME-1.png, NAME-2.png, ...)")


def request_from_args(args: argparse.Namespace, request_id: str) -> dict:
    m = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", args.size or "")
    if not m:
        raise ClientError("usage_error", "--size must be WIDTHxHEIGHT, e.g. 1280x800", 2)
    if not str(args.out).lower().endswith(".png"):
        raise ClientError("usage_error", "--out must name a .png file", 2)
    req = {"protocol": PROTOCOL, "request_id": request_id, "page": args.page, "query": args.query or "",
           "viewport": [int(m.group(1)), int(m.group(2))], "scale": args.scale, "wait_ms": args.wait_ms,
           "capture": args.capture, "max_images": args.max_images, "timeout_s": args.timeout}
    if args.root:
        req["root"] = args.root
    if args.selector is not None:
        req["selector"] = args.selector
    return req


def output_paths(out: Path, count: int, max_images: int) -> list[Path]:
    """Where the images go: out itself for a single-image request, else out's name with -1, -2, ..."""
    if max_images == 1:
        return [out][:count]
    return [out.with_name(f"{out.stem}-{n}{out.suffix}") for n in range(1, count + 1)]


def remove_outputs(out: Path, max_images: int) -> list[str]:
    removed = []
    for path in output_paths(out, max_images, max_images):
        if path.is_file():
            path.unlink()
            removed.append(str(path))
    return removed


def write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _heartbeat(spool: Path) -> dict:
    try:
        beat = json.loads((spool / "broker.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ClientError("no_broker", "this run has no render broker (the run was started without --render, or it "
                                       "has ended); rendering is not available") from None
    except (OSError, ValueError) as exc:
        raise ClientError("no_broker", f"the broker's status could not be read ({exc})") from None
    if beat.get("protocol") != PROTOCOL:
        raise ClientError("no_broker", f"the broker speaks {beat.get('protocol')!r}, not {PROTOCOL!r}")
    if beat.get("state") == "stopped":
        raise ClientError("no_broker", "the render broker has stopped (the run has ended)")
    age = time.time() - float(beat.get("heartbeat_unix") or 0)
    if age > STALE_HEARTBEAT_S:
        raise ClientError("no_broker", f"the render broker is not responding (last heartbeat {age:.0f} s ago)")
    return beat


def submit(spool: Path, req: dict, ticket: str, out: Path, wait_limit_s: float) -> dict:
    beat = _heartbeat(spool)
    removed = remove_outputs(out, req["max_images"])
    # The request file sits in the shared workspace: it carries a signature made with the ticket,
    # never the ticket.
    data = json.dumps({**req, "mac": request_mac(ticket, req)}).encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    rid = req["request_id"]
    requests_dir, results_dir = spool / "requests", spool / "results"
    result_path = results_dir / f"{rid}.json"
    write_atomic(requests_dir / f"{rid}.json", data)
    deadline = time.monotonic() + wait_limit_s
    next_check = time.monotonic() + 1.0
    try:
        while not result_path.exists():
            now = time.monotonic()
            if now >= deadline:
                _cancel(requests_dir, rid)
                raise ClientError("timeout", f"no result within {wait_limit_s:.0f} s; the request was cancelled")
            if now >= next_check:
                beat = _heartbeat(spool)
                next_check = now + 1.0
            time.sleep(0.1)
    except KeyboardInterrupt:
        _cancel(requests_dir, rid)
        raise
    result = json.loads(result_path.read_text(encoding="utf-8"))
    # A result counts only if it answers exactly this request, from the broker that is running now.
    if (result.get("request_id") != rid or result.get("request_sha256") != digest
            or result.get("broker_instance") != beat.get("instance")):
        raise ClientError("stale_result", "the result file does not answer this request (request id, request hash or "
                                          "broker instance differ); it was not used")
    if not result.get("ok"):
        err = result.get("error") or {}
        raise ClientError(err.get("code") or "render_failed", err.get("message") or "the render failed")
    written = []
    for image, dest in zip(result["images"], output_paths(out, len(result["images"]), req["max_images"])):
        name = str(image.get("file"))
        if not IMAGE_NAME.match(name) or not name.startswith(rid):
            raise ClientError("stale_result", f"unexpected image name in the result: {name!r}")
        png = (results_dir / name).read_bytes()
        if hashlib.sha256(png).hexdigest() != image.get("sha256"):
            raise ClientError("stale_result", f"{name} does not match the checksum in its result; it was not used")
        dest.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(dest, png)
        written.append({"path": str(dest), "width": image.get("width"), "height": image.get("height"),
                        "bytes": image.get("bytes"), "sha256": image.get("sha256"), "label": image.get("label")})
    page, network = result.get("page") or {}, result.get("network") or {}
    return {"ok": True, "request_id": rid, "images": written, "removed_before": removed,
            "url": result.get("url"), "timing": result.get("timing"),
            "page": {"console": page.get("console", [])[:10], "page_errors": page.get("page_errors", [])[:10],
                     "dialogs_dismissed": page.get("dialogs_dismissed"), "popups_closed": page.get("popups_closed")},
            "network": {"served_files": network.get("served_files"), "not_found": network.get("not_found", [])[:10],
                        "blocked_count": network.get("blocked_count"), "blocked": network.get("blocked", [])[:10]},
            "warnings": result.get("warnings", [])}


def _cancel(requests_dir: Path, rid: str) -> None:
    try:
        (requests_dir / f"{rid}.cancel").write_text("cancelled by the client\n", encoding="utf-8")
    except OSError:
        pass


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="dcgg_render", description=__doc__.split("\n\n")[0])
    add_request_arguments(parser)
    parser.add_argument("--spool", help=argparse.SUPPRESS)   # default: the folder this file is in
    parser.add_argument("--wait-limit", type=float, help="seconds to wait for the result in all (default: from --timeout)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        ticket = os.environ.get(TICKET_ENV)
        if not ticket:
            raise ClientError("no_ticket", f"{TICKET_ENV} is not set: only the agent of the run that started the broker "
                                           "can use it")
        spool = Path(args.spool).resolve() if args.spool else Path(__file__).resolve().parent
        req = request_from_args(args, secrets.token_hex(16))
        wait_limit = args.wait_limit if args.wait_limit else max(30.0, 3 * args.timeout + 30.0)
        summary = submit(spool, req, ticket, Path(args.out), wait_limit)
    except ClientError as exc:
        print(json.dumps({"ok": False, "error": {"code": exc.code, "message": exc.message}}, indent=1))
        return exc.exit_code
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": {"code": "cancelled", "message": "interrupted"}}, indent=1))
        return 130
    except OSError as exc:
        print(json.dumps({"ok": False, "error": {"code": "io_error", "message": f"{type(exc).__name__}: {exc}"}}, indent=1))
        return 1
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
