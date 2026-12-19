"""How a run uses the render broker (run --render): availability checks, the agent's instructions,
the broker's place in the run. The runner calls these; the broker itself is in broker.py."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from ..common import XagentError
from . import CLIENT_NAME, PAGE_ORIGIN, SPOOL_DIRNAME, TICKET_ENV
from .broker import Broker
from .browser import BrowserError, find_edge


def interpreter() -> str:
    """The absolute interpreter the agent should run the client with: the one running xagent, as a
    validated path (never the py launcher or the Microsoft Store alias)."""
    exe = Path(sys.executable).resolve()
    if not exe.is_file() or "windowsapps" in (p.lower() for p in exe.parts):
        raise XagentError("render_unavailable", f"rendering needs a real Python interpreter path for the agent; "
                                                f"xagent runs under {sys.executable}")
    return str(exe)


def check_available(access: str) -> dict:
    """Refuse --render before the agent starts when it cannot work."""
    if access == "read-only":
        raise XagentError("usage_error", "--render needs --access develop: the agent writes its render requests "
                                         "into the run's spool folder in the workspace")
    if os.name != "nt":
        raise XagentError("render_unavailable", "rendering is implemented for Windows (Microsoft Edge) only")
    try:
        edge = find_edge()
    except BrowserError as exc:
        raise XagentError("render_unavailable", exc.message) from None
    return {"python": interpreter(), "browser": str(edge)}


def spool_relative(run_id: str) -> str:
    return f"{SPOOL_DIRNAME}/{run_id}"


def agent_note(python: str, run_id: str) -> str:
    """The Rendering section of the agent's prompt for this run."""
    client = f"{spool_relative(run_id)}/{CLIENT_NAME}"
    return f"""## Rendering (this run)

Your terminal's sandbox cannot start a browser, so this run has a render broker: DCGG infrastructure,
maintained by Claude, that renders a page outside the sandbox with headless Microsoft Edge (no network,
a throwaway profile) and returns PNG images, which you inspect with your own image tools. Run it as an
ordinary terminal command, one render at a time:

    "{python}" -I "{client}" --page PATH --out FILE.png [--query "a=1&b=2"] [--size 1280x800]
        [--scale 1|2] [--wait-ms 500] [--timeout 60] [--root DIR]
        [--capture viewport|element|canvas --selector "CSS" --max-images N]

- PATH is relative to the workspace (or to --root, a folder in the workspace or an authorised
  directory). The page and the files it loads are served from {PAGE_ORIGIN}/; every other request is
  blocked and appears in the summary (console messages or blocked requests). Pass project settings
  (a time, a theme, a view) in --query.
- --capture canvas gives a canvas's exact pixels; viewport and element are screenshots.
- --size takes desktop sizes up to 3840x2160 (also 2560x1440, or 2160x3840 portrait), at --scale 1; the
  image (size x scale) is at most 4096 pixels a side, so 1920x1080 at --scale 2 also gives 3840x2160.
  Your image tool may show a large image smaller than it was rendered: to inspect details, capture the
  part you need (--capture element --selector "CSS") at the same --size.
- The client writes --out (several images: FILE-1.png, FILE-2.png, ...), deleting them first, so an
  image you find there is this render's. Keep previews out of the deliverables unless the task asks.
- It prints a JSON summary (images, console errors, blocked requests); exit 0 means rendered.
- The broker and the folder {spool_relative(run_id)}/ exist only during this run. They are
  infrastructure: use them, do not change them.
- {TICKET_ENV} in your environment identifies this run to the broker (the client signs each
  request with it). Do not print it or write it into files, logs or output."""


def start_broker(*, workspace: Path, run_id: str, agent: str, add_dirs: list[str], run_dir: Path) -> Broker:
    broker = Broker(workspace=workspace, run_id=run_id, agent=agent,
                    allowed_roots=[workspace, *(Path(d) for d in add_dirs)], log_path=run_dir / "render.jsonl")
    try:
        broker.start()
    except OSError as exc:
        problem = f"the render broker could not start ({exc})"
        try:
            broker.stop(timeout_s=5)
        except OSError as cleanup:
            problem += f"; its spool {broker.spool} could not be removed either ({cleanup})"
        raise XagentError("render_unavailable", problem) from None
    return broker
