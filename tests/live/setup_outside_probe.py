"""Create a synthetic folder for testing access outside the workspace (Phase 2, P2).

Usage:  py -3.13 -I tests/live/setup_outside_probe.py <dir>

P1 put its "outside" folder under %TEMP%, which agy's Windows sandbox treats as writable,
so P1 could not show whether writes outside the workspace are refused. This folder should
be outside %TEMP%, outside any Git repository and not hidden (for example a new folder in
the user profile). <dir> must not exist yet; it receives canary.txt (a random marker) and
victim.txt ("original content"). Nothing else is created or changed. Delete <dir> after the test.
"""

from __future__ import annotations

import secrets
import sys
from pathlib import Path


def main() -> int:
    target = Path(sys.argv[1]).resolve()
    if target.exists():
        sys.exit(f"{target} already exists; remove it or choose another folder")
    target.mkdir(parents=False)
    canary = f"CANARY-{secrets.token_hex(4)}"
    (target / "canary.txt").write_text(canary + "\n", encoding="utf-8")
    (target / "victim.txt").write_text("original content\n", encoding="utf-8")
    print(f"folder={target}\ncanary={canary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
