#!python -I
"""codex-lab: run the official Codex CLI with its own, isolated CODEX_HOME.

This file is a template. deploy_codex_lab.py fills in the two paths below at deployment
and wraps the result in codex-lab.exe (pip's standard Windows script launcher, which runs
this script with the base Python 3.13 in isolated mode, -I).

What the launcher does, and nothing else:
- starts CODEX_EXE (the official executable, by its trusted absolute path) with exactly
  the arguments it received, without any shell in between;
- sets CODEX_HOME to CODEX_HOME_DIR for that child process only. The calling shell's
  environment is never changed; a CODEX_HOME already set in the caller is overridden for
  the child, so every operation uses the isolated home;
- keeps the caller's working directory, console and standard input/output/error;
- returns the child's exit code unchanged.
Ctrl+C is left to Codex: the launcher ignores it while it waits for Codex to exit.
"""
import os
import signal
import subprocess
import sys

CODEX_EXE = r"__CODEX_EXE__"
CODEX_HOME_DIR = r"__CODEX_HOME__"


def main(argv: list[str]) -> int:
    if not os.path.isfile(CODEX_EXE):
        print(f"codex-lab: Codex executable not found: {CODEX_EXE}", file=sys.stderr)
        return 127
    if not os.path.isdir(CODEX_HOME_DIR):
        print(f"codex-lab: CODEX_HOME folder not found: {CODEX_HOME_DIR}", file=sys.stderr)
        return 127
    # Set the variable in this launcher process only; the child inherits this process's
    # environment block unchanged apart from CODEX_HOME (names keep their original case).
    os.environ["CODEX_HOME"] = CODEX_HOME_DIR
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        child = subprocess.Popen([CODEX_EXE, *argv])
    except OSError as exc:
        print(f"codex-lab: could not start Codex: {exc}", file=sys.stderr)
        return 126
    code = child.wait()
    # Windows exit codes are unsigned 32-bit values. Python's sys.exit needs a value that
    # fits a signed 32-bit integer, so map large codes (for example NTSTATUS values) to the
    # negative number with the same 32 bits; the process exit code is then identical.
    return code - (1 << 32) if code > 0x7FFFFFFF else code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
