#!/usr/bin/env python3
"""xagent: the Invocation Adapter of the Claude Code "external-agents" skill.

xagent starts an external agent CLI (currently the Antigravity CLI, ``agy``,
running Gemini 4 Neon) for one task and returns one JSON result.

Design points:

* Standard library only; Python 3.10 or later. Run it as
  ``py -3.13 -I xagent.py <command> ...``. The ``-I`` flag keeps modules in the
  caller's project from shadowing the standard library.
* The prompt never passes through a shell. It is read from a UTF-8 brief file
  and given to the agent CLI as a single argument of a direct process start,
  or through a file when the Windows command-line limit would be exceeded.
* All text input and output is explicitly UTF-8, whatever the code page.
* Every run leaves a record folder under XAGENT_HOME (default
  ``%LOCALAPPDATA%\\xagent``) and one line in ``runs.jsonl``.
* A run that reports success but shows signs of denied, blocked or incomplete
  actions, or of infrastructure changes, gets the outcome
  ``success_with_limitations`` and exit code 10. These problems are always
  reported.
* A run in which the agent paused, or reported a blocking requirement, gets
  the outcome ``needs_input`` and exit code 11: Claude resolves the
  requirement and resumes the conversation with ``continue``.

Commands: run, continue, show, list, agents, doctor. Run ``xagent.py -h``.

This file is only the entry point; the code is in the xagent_lib package next
to it (see xagent_lib/__init__.py for the module map).
"""

import os
import sys

# Keep the skill folder free of __pycache__: it is copied to the user level as is.
sys.dont_write_bytecode = True

# "-I" leaves this script's folder off sys.path, so add it explicitly, and first:
# the package must come from here, never from the caller's project or site-packages.
_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from xagent_lib.cli import main  # noqa: E402  (needs the sys.path entry above)

if __name__ == "__main__":
    sys.exit(main())
