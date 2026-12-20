"""Validation of render requests, shared by the run's broker and Claude's direct mode.

The broker treats a request as untrusted input: it was written by a process in the workspace, which
may have changed the client it was given. Every field is checked here, on the host side, with
trusted code, in this order: for the broker, a signature made with the run's ticket (an HMAC over the
request); known keys and bounded numbers (the viewport also by the device pixels it gives, D147); and
only then a page and a root folder that resolve (through junctions and symbolic links) inside the
run's workspace or its authorised directories. The ticket reaches
only the agent of that run, through its environment; it is never written into the shared spool.

Resolving a path never makes the host open a network or device path: such paths are refused before
anything is opened, and links are followed one at a time, each target checked first (real()).
"""

from __future__ import annotations

import errno
import hashlib
import hmac
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from . import (
    CAPTURES, DEFAULT_TIMEOUT_S, DEFAULT_VIEWPORT, DEFAULT_WAIT_MS, MAX_IMAGE_PIXELS, MAX_IMAGE_SIDE, MAX_IMAGES,
    MAX_PATH_CHARS, MAX_QUERY_CHARS, MAX_REQUEST_BYTES, MAX_SELECTOR_CHARS, MAX_TIMEOUT_S, MAX_VIEWPORT_AREA,
    MAX_WAIT_MS, MIN_TIMEOUT_S, PAGE_ORIGIN, PAGE_SUFFIXES, PROTOCOL, SCALES, SPOOL_DIRNAME, VIEWPORT_MAX,
    VIEWPORT_MIN,
)

REQUEST_ID_RE = re.compile(r"^[0-9a-f]{32}$")
# A query string: RFC 3986 query characters only (no spaces, quotes, angle brackets, '#' or '\').
QUERY_RE = re.compile(r"^[A-Za-z0-9\-._~!$&'()*+,;=:@/?%]*$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
DEVICE_NAMES = {"con", "prn", "aux", "nul", "conin$", "conout$", *(f"com{i}" for i in range(10)),
                *(f"lpt{i}" for i in range(10))}
KEYS = {"protocol", "request_id", "mac", "page", "root", "query", "viewport", "scale", "wait_ms", "capture",
        "selector", "max_images", "timeout_s"}
MAC_RE = re.compile(r"^[0-9a-f]{64}$")
# Reparse tags of the links that are followed (anything else is an ordinary file or folder here).
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003      # junction
IO_REPARSE_TAG_SYMLINK = 0xA000000C
MAX_LINK_HOPS = 40


def canonical(request: dict) -> bytes:
    """The bytes a request's signature covers: the request without its signature, in one fixed form.
    (The client has its own copy of this function and of request_mac: it imports nothing from xagent.)"""
    body = {k: v for k, v in request.items() if k != "mac"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def request_mac(ticket: str, request: dict) -> str:
    """HMAC-SHA-256 of the canonical request, keyed with the run's ticket."""
    return hmac.new(ticket.encode("utf-8"), PROTOCOL.encode("ascii") + b"\n" + canonical(request),
                    hashlib.sha256).hexdigest()


class RequestError(Exception):
    """A request the broker refuses: code (machine-readable) and message (for the agent)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def to_dict(self) -> dict:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class RenderRequest:
    request_id: str
    root: Path               # resolved folder the page and its files are served from
    page: Path               # resolved page file, inside root
    url_path: str            # the page's path under the fake origin, percent-encoded, from "/"
    query: str
    viewport: tuple[int, int]
    scale: int
    wait_ms: int
    capture: str
    selector: str | None
    max_images: int
    timeout_s: int

    @property
    def url(self) -> str:
        return PAGE_ORIGIN + self.url_path + (f"?{self.query}" if self.query else "")

    def describe(self, workspace: Path | None = None) -> dict:
        """The request as the activity log records it."""
        root = str(self.root)
        if workspace is not None and within(self.root, workspace):
            rel = os.path.relpath(self.root, workspace)
            root = "." if rel == "." else rel.replace("\\", "/")
        return {"root": root, "page": unquote(self.url_path.lstrip("/")), "query": self.query,
                "viewport": list(self.viewport), "scale": self.scale, "wait_ms": self.wait_ms,
                "capture": self.capture, "selector": self.selector, "max_images": self.max_images,
                "timeout_s": self.timeout_s}


def fold(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(str(path)))


def within(child: str | Path, parent: str | Path) -> bool:
    """child is parent or inside it (both already resolved)."""
    c, p = fold(child), fold(parent)
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:  # different drives
        return False


def _network_or_device(text: str) -> bool:
    """A UNC path (\\\\server\\share), a device path (\\\\.\\, \\\\?\\ other than a local drive) or \\??\\ form."""
    t = text.replace("/", "\\").lower()
    if t.startswith(("\\\\?\\", "\\??\\")):
        return not re.match(r"^[a-z]:(\\|$)", t[4:])
    return t.startswith("\\\\")


def _remote_drive(letter: str) -> bool:
    """Whether a drive letter is mapped to a network share (Windows' own record; nothing is opened)."""
    import ctypes
    try:
        return ctypes.WinDLL("kernel32").GetDriveTypeW(f"{letter}:\\") == 4     # DRIVE_REMOTE
    except (AttributeError, OSError):
        return True


def _link_target(target: str) -> str | None:
    """A link's target as a local path, or None when following it could reach another machine or a
    device: a network or device path, a mapped network drive, or a drive-relative path."""
    t = target.replace("/", "\\")
    if _network_or_device(t):
        return None
    if t[:4] in ("\\\\?\\", "\\??\\"):
        t = t[4:]
    if re.match(r"^[A-Za-z]:(?!\\)", t):
        return None
    if re.match(r"^[A-Za-z]:\\", t) and _remote_drive(t[0]):
        return None
    return t


def real(path: str | Path) -> Path:
    """The final path, with junctions and symbolic links resolved; it must exist (OSError otherwise).

    On Windows the path is walked one component at a time: a network or device path is refused before
    anything is opened, and each link's target is read and checked before it is followed, so that
    resolving a path (given by a request, or by a page's request for a file) can never make this
    process connect to another machine. The last step, with every link already followed, only
    normalises the name (case, short names)."""
    if os.name != "nt":
        return Path(os.path.realpath(path, strict=True))
    text = os.path.abspath(os.fspath(path))
    if _network_or_device(text) or not re.match(r"^[A-Za-z]:\\", text):
        raise OSError(errno.EACCES, "network and device paths are not resolved", text)
    current, rest = Path(text[:3]), list(Path(text).parts[1:])
    hops = 0
    while rest:
        candidate = current / rest.pop(0)
        st = os.lstat(candidate)          # everything above it is free of links: nothing is followed here
        if getattr(st, "st_reparse_tag", 0) in (IO_REPARSE_TAG_SYMLINK, IO_REPARSE_TAG_MOUNT_POINT):
            hops += 1
            if hops > MAX_LINK_HOPS:
                raise OSError(errno.ELOOP, "too many links", str(candidate))
            target = _link_target(os.readlink(candidate))
            if target is None:
                raise OSError(errno.EACCES, "a link to a network path, a device or a drive-relative path is "
                                            "not followed", str(candidate))
            joined = os.path.abspath(os.path.join(str(current), target))   # a relative target: from the link's folder
            if not re.match(r"^[A-Za-z]:\\", joined):
                raise OSError(errno.EACCES, "a link resolves to an unsupported path", str(candidate))
            current, rest = Path(joined[:3]), [*Path(joined).parts[1:], *rest]
            continue
        current = candidate
    return Path(os.path.realpath(current, strict=True))


def _reserved(component: str) -> bool:
    # A colon is refused in every name: os.path.isreserved strips a drive ("a:x" passes it), and joining
    # such a name to a folder would start a path on another drive.
    if ":" in component or "/" in component or "\\" in component:
        return True
    check = getattr(os.path, "isreserved", None)   # Python 3.13+ on Windows
    if check is not None and os.name == "nt":
        return check(component)
    stem = component.split(".")[0].rstrip(" ").lower()
    return (stem in DEVICE_NAMES or component.endswith((" ", ".")) and component not in (".", "..")
            or any(ch in component for ch in ':*?"<>|'))


def _path_text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RequestError("invalid_request", f"{what} must be a non-empty string")
    if len(value) > MAX_PATH_CHARS:
        raise RequestError("invalid_request", f"{what} is limited to {MAX_PATH_CHARS} characters")
    if CONTROL_RE.search(value):
        raise RequestError("invalid_request", f"{what} contains control characters")
    if value.startswith(("\\\\", "//")):
        raise RequestError("path_refused", f"{what}: network (UNC) and device paths are not accepted")
    return value


def _components(path: str, what: str) -> list[str]:
    """Path components of a relative path; '..', streams (':'), wildcards and device names refused."""
    parts = [p for p in re.split(r"[\\/]+", path) if p not in ("", ".")]
    for part in parts:
        if part == "..":
            raise RequestError("path_refused", f"{what}: '..' is not accepted")
        if _reserved(part):
            raise RequestError("path_refused", f"{what}: {part!r} is a reserved or invalid file name "
                                               "(device name, stream, wildcard or trailing dot or space)")
    return parts


def _absolute(path: str) -> bool:
    return bool(re.match(r"^[A-Za-z]:[\\/]", path)) or (os.name != "nt" and path.startswith("/"))


def _split_absolute(path: str, what: str) -> tuple[str, list[str]]:
    if os.name == "nt":
        if re.match(r"^[A-Za-z]:(?![\\/])", path):
            raise RequestError("path_refused", f"{what}: drive-relative paths such as 'C:folder' are not accepted")
        if _absolute(path):
            return path[:3], _components(path[3:], what)
        if path.startswith(("\\", "/")):
            raise RequestError("path_refused", f"{what}: give a path relative to the workspace or a full path "
                                               "with its drive")
    elif path.startswith("/"):
        return "/", _components(path, what)
    return "", _components(path, what)


def resolve_root(value: object, workspace: Path, allowed_roots: list[Path]) -> Path:
    """The folder to serve from: the workspace by default, else a folder inside the workspace or an
    authorised directory (resolved, so a junction or link cannot lead elsewhere)."""
    if value is None or value == ".":
        candidate = workspace
    else:
        text = _path_text(value, "root")
        anchor, parts = _split_absolute(text, "root")
        candidate = Path(anchor, *parts) if anchor else workspace.joinpath(*parts)
    try:
        resolved = real(candidate)
    except (OSError, ValueError):
        raise RequestError("not_found", f"root folder not found: {value}") from None
    if not resolved.is_dir():
        raise RequestError("invalid_request", f"root is not a folder: {value}")
    if not any(within(resolved, real_or_none) for real_or_none in _real_roots(allowed_roots)):
        raise RequestError("path_refused", f"root {value!r} resolves to {resolved}, outside the workspace and the "
                                           "authorised directories")
    return resolved


def _real_roots(roots: list[Path]) -> list[Path]:
    out = []
    for r in roots:
        try:
            out.append(real(r))
        except (OSError, ValueError):
            continue
    return out


def resolve_page(value: object, root: Path) -> tuple[Path, str]:
    """(resolved page file, its URL path under the fake origin)."""
    text = _path_text(value, "page")
    anchor, parts = _split_absolute(text, "page")
    if not parts:
        raise RequestError("invalid_request", "page names no file")
    candidate = Path(anchor, *parts) if anchor else root.joinpath(*parts)
    if not candidate.name.lower().endswith(PAGE_SUFFIXES):
        raise RequestError("invalid_request", f"page must be one of {', '.join(PAGE_SUFFIXES)} files")
    try:
        resolved = real(candidate)
    except (OSError, ValueError):
        raise RequestError("not_found", f"page not found: {value}") from None
    if not within(resolved, root) or not resolved.is_file():
        raise RequestError("path_refused", f"page {value!r} resolves to {resolved}, which is not a file inside the "
                                           f"root folder {root}")
    if anchor:  # an absolute page: its URL path is its place under root, as given (not resolved)
        if not within(candidate, root):
            raise RequestError("path_refused", f"page {value!r} is not inside the root folder {root}")
        parts = list(Path(os.path.relpath(candidate, root)).parts)
    return resolved, "/" + "/".join(quote(p, safe="") for p in parts)


def served_file(root: Path, url_path: str) -> tuple[Path | None, str | None]:
    """The file a request under the fake origin names, or (None, reason): 'not_found' or 'refused'.
    The same rules as the page: resolved inside root, no '..', streams, drives or device names. The
    path is checked as text, inside root, before anything is opened (a page's request must never make
    this process open a network path), and render spools are never served."""
    decoded = unquote(url_path)
    if CONTROL_RE.search(decoded) or "\\" in decoded:
        return None, "refused"
    parts = [p for p in decoded.split("/") if p not in ("", ".")]   # "//host/x" gives "host", "x": never a UNC path
    if not parts:
        return None, "not_found"
    if any(p == ".." or _reserved(p) or os.path.normcase(p) == os.path.normcase(SPOOL_DIRNAME) for p in parts):
        return None, "refused"
    candidate = root.joinpath(*parts)
    if not within(os.path.abspath(candidate), root):
        return None, "refused"
    try:
        resolved = real(candidate)
    except (OSError, ValueError):
        return None, "not_found"
    if not within(resolved, root):
        return None, "refused"
    if any(os.path.normcase(p) == os.path.normcase(SPOOL_DIRNAME)
           for p in Path(os.path.relpath(resolved, root)).parts):          # a link into a spool
        return None, "refused"
    if not resolved.is_file():
        return None, "not_found"
    return resolved, None


def device_size(width: int, height: int, scale: int) -> tuple[int, int]:
    """The image a viewport gives, in device pixels."""
    return width * scale, height * scale


def check_size(width: int, height: int, scale: int, capture: object = "viewport") -> None:
    """The viewport's bounds (D147): CSS sides and area, then the device pixels its image would have,
    so that no scale or combination of sides exceeds MAX_IMAGE_SIDE or MAX_IMAGE_PIXELS. The bound
    applies to the viewport whatever the capture; `capture` only words the hint (an element or canvas
    capture is taken within the viewport, so it is no way round the bound)."""
    if width * height > MAX_VIEWPORT_AREA:
        raise RequestError("limit_exceeded", f"viewport {width}x{height} is {width * height:,} CSS pixels: at most "
                                             f"{MAX_VIEWPORT_AREA:,} (3840x2160 in either orientation)")
    dw, dh = device_size(width, height, scale)
    if dw > MAX_IMAGE_SIDE or dh > MAX_IMAGE_SIDE or dw * dh > MAX_IMAGE_PIXELS:
        side = MAX_IMAGE_SIDE // scale
        fit = f"use scale 1, or a viewport of at most {side}x{side} at scale {scale}"
        if capture in ("element", "canvas"):
            hint = f"{fit}: the {capture} is captured within the viewport, so the viewport must fit too"
        else:
            hint = f"{fit}; for detail at scale {scale}, capture an element within such a viewport"
        raise RequestError("limit_exceeded", f"viewport {width}x{height} at scale {scale} gives a {dw}x{dh} image: at "
                                             f"most {MAX_IMAGE_SIDE} pixels a side and {MAX_IMAGE_PIXELS:,} in all "
                                             f"({hint})")


def _int(value: object, what: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RequestError("invalid_request", f"{what} must be a whole number")
    if not low <= value <= high:
        raise RequestError("limit_exceeded", f"{what} must be from {low} to {high}")
    return value


def validate(raw: object, *, workspace: Path, allowed_roots: list[Path], expected_ticket: str | None = None,
             expected_id: str | None = None) -> RenderRequest:
    """A RenderRequest from an untrusted request object, or RequestError."""
    if not isinstance(raw, dict):
        raise RequestError("invalid_request", "a request is a JSON object")
    unknown = sorted(set(raw) - KEYS)
    if unknown:
        raise RequestError("invalid_request", f"unknown field(s): {', '.join(unknown[:10])}")
    if raw.get("protocol") != PROTOCOL:
        raise RequestError("invalid_request", f"protocol must be {PROTOCOL!r}")
    request_id = raw.get("request_id")
    if not isinstance(request_id, str) or not REQUEST_ID_RE.match(request_id):
        raise RequestError("invalid_request", "request_id must be 32 lowercase hexadecimal characters")
    if expected_id is not None and request_id != expected_id:
        raise RequestError("invalid_request", "request_id does not match the request file's name")
    if expected_ticket is not None:
        mac = raw.get("mac")
        if not isinstance(mac, str) or not MAC_RE.match(mac) or not hmac.compare_digest(
                mac, request_mac(expected_ticket, raw)):
            raise RequestError("ticket_refused", "the request is not signed with this run's ticket "
                                                 "(DCGG_RENDER_TICKET): only the run's own agent may use its broker")
    # The numbers first: an oversized or invalid request is refused before any path is resolved.
    query = raw.get("query") or ""
    if not isinstance(query, str) or len(query) > MAX_QUERY_CHARS or not QUERY_RE.match(query):
        raise RequestError("invalid_request", f"query must be a URL query string of at most {MAX_QUERY_CHARS} "
                                              "characters, without spaces, quotes, '#', '<', '>' or '\\'")
    query = query.lstrip("?")
    viewport = raw.get("viewport", list(DEFAULT_VIEWPORT))
    if not isinstance(viewport, list) or len(viewport) != 2:
        raise RequestError("invalid_request", "viewport must be [width, height]")
    width = _int(viewport[0], "viewport width", VIEWPORT_MIN, VIEWPORT_MAX)
    height = _int(viewport[1], "viewport height", VIEWPORT_MIN, VIEWPORT_MAX)
    scale = raw.get("scale", 1)
    if isinstance(scale, bool) or scale not in SCALES:
        raise RequestError("limit_exceeded", f"scale must be one of {', '.join(map(str, SCALES))}")
    check_size(width, height, scale, raw.get("capture", "viewport"))
    wait_ms = _int(raw.get("wait_ms", DEFAULT_WAIT_MS), "wait_ms", 0, MAX_WAIT_MS)
    timeout_s = _int(raw.get("timeout_s", DEFAULT_TIMEOUT_S), "timeout_s", MIN_TIMEOUT_S, MAX_TIMEOUT_S)
    if wait_ms / 1000 >= timeout_s:
        raise RequestError("limit_exceeded", "wait_ms must be shorter than timeout_s")
    capture = raw.get("capture", "viewport")
    if capture not in CAPTURES:
        raise RequestError("invalid_request", f"capture must be one of {', '.join(CAPTURES)}")
    selector = raw.get("selector")
    if capture == "viewport":
        if selector is not None:
            raise RequestError("invalid_request", "selector is only for the element and canvas captures")
        max_images = _int(raw.get("max_images", 1), "max_images", 1, 1)
    else:
        if (not isinstance(selector, str) or not selector.strip() or len(selector) > MAX_SELECTOR_CHARS
                or CONTROL_RE.search(selector)):
            raise RequestError("invalid_request", f"capture {capture!r} needs a CSS selector of at most "
                                                  f"{MAX_SELECTOR_CHARS} characters")
        max_images = _int(raw.get("max_images", 1), "max_images", 1, MAX_IMAGES)
    root = resolve_root(raw.get("root"), workspace, allowed_roots)
    page, url_path = resolve_page(raw.get("page"), root)
    return RenderRequest(request_id=request_id, root=root, page=page, url_path=url_path, query=query,
                         viewport=(width, height), scale=scale, wait_ms=wait_ms, capture=capture,
                         selector=selector, max_images=max_images, timeout_s=timeout_s)


def parse(data: bytes, **kwargs) -> RenderRequest:
    """Validate the bytes of a request file (see validate for the keyword arguments)."""
    if len(data) > MAX_REQUEST_BYTES:
        raise RequestError("limit_exceeded", f"a request file is limited to {MAX_REQUEST_BYTES} bytes")
    try:
        raw = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise RequestError("invalid_request", f"the request is not UTF-8 JSON ({exc})") from None
    return validate(raw, **kwargs)
