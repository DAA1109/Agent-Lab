"""Validation of render requests, shared by the run's broker and Claude's direct mode.

The broker treats a request as untrusted input: it was written by a process in the workspace, which
may have changed the client it was given. Every field is checked here, on the host side, with
trusted code: known keys only, bounded numbers, a page and a root folder that resolve (through
junctions and symbolic links) inside the run's workspace or its authorised directories, and, for
the broker, the run's ticket, which reaches only the agent of that run (through its environment).
"""

from __future__ import annotations

import hmac
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote

from . import (
    CAPTURES, DEFAULT_TIMEOUT_S, DEFAULT_VIEWPORT, DEFAULT_WAIT_MS, MAX_IMAGES, MAX_PATH_CHARS, MAX_QUERY_CHARS,
    MAX_REQUEST_BYTES, MAX_SELECTOR_CHARS, MAX_TIMEOUT_S, MAX_WAIT_MS, MIN_TIMEOUT_S, PAGE_ORIGIN, PAGE_SUFFIXES,
    PROTOCOL, SCALES, VIEWPORT_MAX, VIEWPORT_MIN,
)

REQUEST_ID_RE = re.compile(r"^[0-9a-f]{32}$")
# A query string: RFC 3986 query characters only (no spaces, quotes, angle brackets, '#' or '\').
QUERY_RE = re.compile(r"^[A-Za-z0-9\-._~!$&'()*+,;=:@/?%]*$")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
DEVICE_NAMES = {"con", "prn", "aux", "nul", "conin$", "conout$", *(f"com{i}" for i in range(10)),
                *(f"lpt{i}" for i in range(10))}
KEYS = {"protocol", "request_id", "ticket", "page", "root", "query", "viewport", "scale", "wait_ms", "capture",
        "selector", "max_images", "timeout_s"}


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


def real(path: str | Path) -> Path:
    """The final path, with junctions and symbolic links resolved; it must exist."""
    return Path(os.path.realpath(path, strict=True))


def _reserved(component: str) -> bool:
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
    The same rules as the page: resolved inside root, no '..', streams or device names."""
    decoded = unquote(url_path)
    if CONTROL_RE.search(decoded) or "\\" in decoded:
        return None, "refused"
    parts = [p for p in PurePosixPath(decoded).parts if p not in ("/", ".")]
    if not parts:
        return None, "not_found"
    if any(p == ".." or _reserved(p) for p in parts):
        return None, "refused"
    try:
        resolved = real(root.joinpath(*parts))
    except (OSError, ValueError):
        return None, "not_found"
    if not within(resolved, root):
        return None, "refused"
    if not resolved.is_file():
        return None, "not_found"
    return resolved, None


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
        ticket = raw.get("ticket")
        if not isinstance(ticket, str) or not hmac.compare_digest(ticket.encode("utf-8", "replace"),
                                                                  expected_ticket.encode("utf-8")):
            raise RequestError("ticket_refused", "the request does not carry this run's ticket "
                                                 "(DCGG_RENDER_TICKET): only the run's own agent may use its broker")
    root = resolve_root(raw.get("root"), workspace, allowed_roots)
    page, url_path = resolve_page(raw.get("page"), root)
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
