#!python -I
"""Stand-in for the native codex.exe that reports how it was started (tests/unit/test_codex_lab.py).

The test wraps this script in an .exe and starts it directly and through the codex-lab launcher.
Environment variables choose what it does:
  PROBE_REPORT  file that receives, as JSON: the program's real path, the arguments, the working directory,
                the environment, whether the three standard streams are a terminal, and whether Ctrl+C arrived
  PROBE_EXIT    exit code, 0 to 4294967295 (default 0)
  PROBE_WAIT    file created when it is ready; it then waits for Ctrl+C instead of reading its input
Without PROBE_WAIT it copies its standard input to its standard output and writes every byte value once to its
standard error.
"""
import ctypes
import json
import os
import sys
import time

report = {"program": os.path.realpath(sys.argv[0]), "argv": sys.argv[1:], "cwd": os.getcwd(), "env": dict(os.environ),
          "terminal": [s.isatty() for s in (sys.stdin, sys.stdout, sys.stderr)], "interrupted": False}
if "PROBE_WAIT" in os.environ:
    try:
        open(os.environ["PROBE_WAIT"], "x").close()
        time.sleep(30)
    except KeyboardInterrupt:
        time.sleep(0.5)  # busy for a moment longer: whoever started it has to wait
        report["interrupted"] = True
else:
    sys.stdout.buffer.write(sys.stdin.buffer.read())
    sys.stderr.buffer.write(bytes(range(256)))
    sys.stdout.flush()
    sys.stderr.flush()
with open(os.environ["PROBE_REPORT"], "w", encoding="utf-8") as f:
    json.dump(report, f)
ctypes.windll.kernel32.ExitProcess(ctypes.c_uint(int(os.environ.get("PROBE_EXIT", "0"))))
