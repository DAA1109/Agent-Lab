"""Build codex-lab.exe from codex_lab_template.py (standard library and pip only).

Usage, with the base Python of the computer the launcher is for:
  py -3.13 -I deploy_codex_lab.py --codex-exe <path> --codex-home <dir> --target <dir>

Machine-specific paths are supplied here, at deployment, and written into the rendered
script; the template itself contains none. The .exe wrapper comes from pip's vendored
distlib ScriptMaker (the same launcher stub pip uses for its own commands); it records the
base interpreter with -I in the script's first line. Nothing is installed.
Writes codex-lab.exe and codex-lab.deployment.json (paths, SHA-256, versions) into --target,
and stops if either is already there; other files there are left alone. The same sources,
paths, Python and pip give the same .exe.
"""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "codex_lab_template.py"
NAME = "codex-lab"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--codex-exe", required=True)
    ap.add_argument("--codex-home", required=True)
    ap.add_argument("--target", required=True)
    a = ap.parse_args()

    # The launcher names the Python that builds it, so that Python has to stay where it is.
    if sys.prefix != sys.base_prefix:
        sys.exit("ERROR: this Python belongs to a virtual environment; build with the base Python (py -3.13 -I ...)")
    try:
        import pip
        from pip._vendor import distlib
        from pip._vendor.distlib.scripts import ScriptMaker  # vendored in every pip; build-time only
    except ImportError as exc:
        sys.exit(f"ERROR: this Python has no usable pip, which provides the .exe wrapper: {exc}")

    # Absolute, because the launcher is started from any folder. Links are kept as they are: the
    # launcher has to follow the junction that a CLI update moves to the new version.
    codex_exe, codex_home, target = (Path(os.path.abspath(p)) for p in (a.codex_exe, a.codex_home, a.target))
    for p, what in ((codex_exe, "file"), (codex_home, "dir")):
        if not (p.is_file() if what == "file" else p.is_dir()):
            sys.exit(f"ERROR: {what} not found: {p}")
    exe, record_file = target / f"{NAME}.exe", target / f"{NAME}.deployment.json"
    for p in (exe, record_file):
        if p.exists():
            sys.exit(f"ERROR: already there, not overwritten: {p}")
    text = TEMPLATE.read_text(encoding="utf-8")
    if text.count("__CODEX_EXE__") != 1 or text.count("__CODEX_HOME__") != 1:
        sys.exit("ERROR: template placeholders missing or repeated")
    rendered = text.replace("__CODEX_EXE__", str(codex_exe)).replace("__CODEX_HOME__", str(codex_home))

    target.mkdir(parents=True, exist_ok=True)
    os.environ["SOURCE_DATE_EPOCH"] = "315532800"  # 1980-01-01, instead of the time of the build in the .exe
    with tempfile.TemporaryDirectory() as build:
        script = Path(build) / f"{NAME}.py"
        script.write_text(rendered, encoding="utf-8", newline="\n")
        maker = ScriptMaker(build, str(target), add_launchers=True)
        # The base interpreter running this deployment. distlib quotes the path only when it
        # chooses the interpreter itself, so quote it here: a user's profile path may have spaces.
        maker.executable = f'"{sys.executable}"' if " " in sys.executable else sys.executable
        made = [Path(m) for m in maker.make(script.name)]
    if made != [exe]:
        sys.exit(f"ERROR: unexpected build output: {made}")
    data = exe.read_bytes()
    start = data.rfind(b"#!", 0, data.rfind(b"PK\x03\x04"))
    shebang = data[start:data.index(b"\n", start)].decode("utf-8").rstrip("\r")
    record = {
        "name": NAME,
        "built": datetime.now(timezone.utc).isoformat(),
        "codex_exe": str(codex_exe),
        "codex_home": str(codex_home),
        "interpreter_line": shebang,
        "python": sys.version.split()[0],
        "pip": pip.__version__,
        "distlib": distlib.__version__,
        "exe_sha256": sha256(exe),
        "rendered_script_sha256": hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
        "template_sha256": sha256(TEMPLATE),
    }
    record_file.write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps(record, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
