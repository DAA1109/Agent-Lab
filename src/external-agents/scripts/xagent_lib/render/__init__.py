"""Rendering for agents whose sandbox cannot start a browser (H6, xagent 0.10.0).

Both agent CLIs run their terminal commands in a Windows AppContainer, where Microsoft Edge fails
to start (assessment 2026-12-18, section 4). The render broker renders on their behalf, outside the
sandbox, for the length of one xagent run:

- request.py  validates a render request: the broker trusts nothing that comes from the workspace
              (the client, the request file, the page and its scripts). Claude's direct mode
              (xagent render) applies the same validation.
- browser.py  starts headless Edge with a fresh temporary profile, Chromium's own sandbox on, no
              network, inside a job object with memory and process bounds, and talks to it over
              anonymous pipes (no DevTools port).
- core.py     renders one validated request: serves the page's files from a fixed, fake https
              origin, blocks every other request, waits, captures and records what happened.
- broker.py   the run-scoped broker: a spool folder in the workspace, a thread in xagent that
              takes one request at a time, an activity log in the run's records, cleanup.
- client.py   the client the agent runs (copied into the spool): it writes a request, waits for
              the result, checks it and copies the image(s). It never starts a browser itself.

Nothing here knows about any particular project: project meaning (a time, a theme, a view) travels
only as the page's query string. Scripted interaction (clicks, input) is out of scope.
"""

from __future__ import annotations

PROTOCOL = "dcgg-render/1"
SPOOL_DIRNAME = ".dcgg-render"      # in the workspace; ignored by Git and by change attribution
CLIENT_NAME = "dcgg_render.py"
TICKET_ENV = "DCGG_RENDER_TICKET"   # no KEY/SECRET/TOKEN in the name: some CLIs filter those out
SPOOL_ENV = "DCGG_RENDER_SPOOL"
PAGE_HOST = "dcgg-render.invalid"   # the fake origin pages are served from (.invalid never resolves)
PAGE_ORIGIN = f"https://{PAGE_HOST}"

# Bounds on one request (the broker enforces them; the client only checks them early).
MAX_REQUEST_BYTES = 16 * 1024
# The viewport in CSS pixels (D147, 0.11.0): each side 64-3840 and at most 3840 x 2160 in area, so up to
# 4K UHD in either orientation (0.10.0: 64-2048 a side). The default is unchanged.
VIEWPORT_MIN, VIEWPORT_MAX = 64, 3840
MAX_VIEWPORT_AREA = 3840 * 2160
DEFAULT_VIEWPORT = (1280, 800)
SCALES = (1, 2)
MAX_WAIT_MS = 20_000
DEFAULT_WAIT_MS = 500
MIN_TIMEOUT_S, MAX_TIMEOUT_S, DEFAULT_TIMEOUT_S = 5, 120, 60
MAX_IMAGES = 16
# Any image, in device pixels (CSS size x scale): at most MAX_IMAGE_SIDE a side and MAX_IMAGE_PIXELS in
# all. The viewport is checked against both before anything is resolved or started, an element or canvas
# before it is captured, and every PNG after. 4096 x 4096 is the 0.10.0 maximum (2048 x 2048 at scale 2):
# raising the viewport limit did not raise it, so no scale or combination of sides can exceed it.
MAX_IMAGE_SIDE = 4096
MAX_IMAGE_PIXELS = 4096 * 4096
MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_TOTAL_IMAGE_BYTES = 96 * 1024 * 1024
MAX_SELECTOR_CHARS = 300
MAX_QUERY_CHARS = 2000
MAX_PATH_CHARS = 400
CAPTURES = ("viewport", "element", "canvas")
PAGE_SUFFIXES = (".html", ".htm", ".xhtml", ".svg")

# Bounds on what one render may use.
MAX_SERVED_FILE_BYTES = 64 * 1024 * 1024
MAX_SERVED_TOTAL_BYTES = 512 * 1024 * 1024
MAX_SERVED_FILES = 5000
BROWSER_MEMORY_LIMIT = 4 * 1024 ** 3   # all of the browser's processes together
BROWSER_PROCESS_LIMIT = 40
MAX_LISTED = 50                        # console messages, page errors, blocked requests kept
MAX_TEXT = 300

# Bounds on one run's broker.
MAX_PENDING = 16
MAX_REQUESTS_PER_RUN = 1000
HEARTBEAT_S = 1.0
STALE_HEARTBEAT_S = 6.0
POLL_S = 0.25
