"""The user-level infrastructure in one command: tools/install.py --user --setup.

install.py loads this file for --setup only. It looks after three components:

  xagent_skill         the external-agents skill, through install.install(), exactly as with --user alone
  codex_environment    the folder of the dedicated Codex environment and its config.toml, made only if missing
  codex_lab_launcher   codex-lab.exe, built by tools/codex-lab/deploy_codex_lab.py, which stays usable by itself

Each is inspected, changed and, if a step fails, put back on its own. A failure in one leaves the others as they are,
and the next run only does what is still missing. The result also names what this command finds but does not change:
the Codex CLI, an existing Codex configuration, PATH and the governance review.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from replacement import InstallError, Replacement, describe, failure, move, sha256

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "external-agents" / "scripts"))
from xagent_lib.drivers import codex_environment as codex  # noqa: E402  (what xagent expects of the environment)

TEMPLATE = ROOT / "examples" / "codex-cli" / "config.toml"
NAME = codex.LAUNCHER
EXE, RECORD = f"{NAME}.exe", f"{NAME}.deployment.json"
TOOL = Path(__file__).resolve().parent / NAME
PYTHON_FLAGS = ("-I", "-B", "-X", "utf8")
TESTED_PYTHON = "3.13"
TIMEOUT_S = 120


# ---------------------------------------------------------------- the dedicated Codex environment

def codex_paths(source: Path) -> tuple[dict[str, str], dict | None]:
    """The program and the environment folder that xagent uses, from its registry. Links in them are kept: thanks to
    the junction on the way to codex.exe, an update of the CLI needs no new launcher. Then what is wrong if that folder
    is not a dedicated one (D203); its path is then empty, so that nothing can use it."""
    entry = json.loads((source / "config" / "agents.json").read_text(encoding="utf-8"))["agents"]["codex"]
    wrong = codex.home_finding(entry)
    paths = {"codex_exe": entry["executable"], "codex_home": "" if wrong else entry["environment"]["CODEX_HOME"]}
    return {key: os.path.abspath(os.path.expandvars(value)) if value else "" for key, value in paths.items()}, wrong


def refuse(error: str, *next_steps: str) -> dict:
    raise InstallError(error, next_steps=list(next_steps))


def create_configuration(config: Path) -> None:
    """A copy of the standard configuration. It is complete before it gets its name, and Windows refuses to give it that
    name if there is a file with it by then: nothing of the user's is ever replaced. Until then it has a name that no
    other file had (mkstemp), so what is deleted after a failure is this copy and nothing else."""
    folder, new = config.parent, None
    folder_is_new = not folder.exists()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix=f"{config.name}.", suffix=".xagent-setup", dir=folder)
        os.close(handle)
        new = Path(name)
        shutil.copyfile(TEMPLATE, new)
        move(new, config)
    except OSError:
        if new:
            new.unlink(missing_ok=True)
        if folder_is_new and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
        raise


def dedicated_environment(paths: dict[str, str], dry_run: bool) -> dict:
    """Makes the folder and its config.toml if they are missing. What is there already is the user's: it is looked at
    and never changed, also with --force. Differences from the standard configuration are not a failure."""
    found = codex.inspect(Path(paths["codex_home"]))
    config = found.home / codex.CONFIG
    report = {"action": "none", "status": "up to date", "target": str(config), "reason": "it is there already",
              "dry_run": dry_run, "warnings": [], "next_steps": []}
    if found.state in (codex.NO_HOME, codex.NO_CONFIG):
        report.update(action="install", status="planned" if dry_run else "installed",
                      reason="its folder is missing" if found.state == codex.NO_HOME else "its folder has none")
        try:
            if not os.path.isfile(paths["codex_exe"]):
                raise InstallError("the dedicated Codex environment is not made before the Codex CLI is installed")
            if not dry_run:
                create_configuration(config)
        except (InstallError, OSError) as exc:
            raise InstallError(describe(exc), **{**report, "status": "failed"}) from exc
        return report
    for f in codex.findings(found):
        text = f"{f['detail']}. What to do: {f['remedy']}"
        if f["diagnosis"] == "warning":
            report["warnings"].append(text)
        else:
            report["status"] = "needs attention"
            report["next_steps"].append(f"Codex, {f['diagnosis']}: {text}")
    return report


# ---------------------------------------------------------------- the codex-lab launcher

def run_python(*args: str) -> tuple[int, str, str]:
    """Runs the Python that the launcher will use: the installation itself, never a virtual environment of it. Returns
    the exit code, the output, and the last line of the errors."""
    python = sys.executable if sys.prefix == sys.base_prefix else os.path.join(sys.base_prefix, "python.exe")
    try:
        r = subprocess.run([python, *PYTHON_FLAGS, *args], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", describe(exc)
    output, errors = (stream.decode("utf-8", "replace").strip() for stream in (r.stdout, r.stderr))
    return r.returncode, output, errors.splitlines()[-1] if errors else f"exit code {r.returncode}"


def build_support() -> tuple[bool, str]:
    """Whether that Python can build the launcher: the builder uses the wrapper maker inside its pip."""
    code, version, error = run_python("-c", "import pip; from pip._vendor.distlib.scripts import ScriptMaker; "
                                            "print(pip.__version__)")
    return (True, f"available (pip {version})") if code == 0 else (False, f"not available: {error}")


def path_folders() -> list[Path]:
    return [Path(entry.strip('"')) for entry in os.environ.get("PATH", "").split(os.pathsep) if entry.strip('" ')]


def launcher_folder(paths: dict[str, str]) -> Path:
    """Where the launcher is or belongs: a folder of its own, unless it lies in another folder on PATH, for example one
    shared with other programs. That one counts only if its record names this Codex environment: a launcher for another
    environment, or without a record, is somebody else's and is neither used nor changed. Known limit (R-INS-02): an
    exchange that was interrupted there is overlooked as long as one of its two files is missing."""
    own = codex.launcher_folder()
    if not (own / EXE).exists():
        for folder in path_folders():
            record = codex.launcher_record(folder)
            if (folder / EXE).is_file() and record and codex.same_path(record.get("codex_home"), paths["codex_home"]):
                return folder
    return own


def start_by_name(folder: Path) -> str:
    """Whether typing codex-lab in a terminal with this PATH starts the launcher in this folder."""
    for entry in path_folders():
        if codex.same_path(os.path.realpath(entry), os.path.realpath(folder)):
            return "yes"
        if (entry / EXE).is_file():
            return f"no: {entry / EXE} comes first on PATH"
    return "no: its folder is not on PATH"


def read_launcher(exe: Path, record_file: Path) -> dict:
    """The deployment record, if it describes exactly this file. Any other launcher is not ours to replace."""
    record = codex.launcher_record(record_file.parent)
    problem = (f"is missing, although a {RECORD} is there" if not exe.is_file()
               else f"has no usable {RECORD} beside it, so its origin is not known" if record is None
               else "is not the file its record describes: it was changed or replaced after it was built"
               if record.get("exe_sha256") != sha256(exe) else None)
    if problem:
        raise InstallError(f"{exe} {problem}. It is left alone", next_steps=[
            f"If the launcher in {exe.parent} may be replaced, rename {EXE} and {RECORD} there, and nothing else in "
            "that folder. Then run the command again."])
    return record


def reasons_to_rebuild(record: dict, paths: dict[str, str]) -> list[str]:
    """A new xagent, a new Codex CLI behind the same path, or a newer pip is no reason."""
    reasons = []
    if record.get("template_sha256") != sha256(TOOL / "codex_lab_template.py"):
        reasons.append("the launcher's script in the repository is a different one")
    for key, what in (("codex_exe", "codex.exe"), ("codex_home", "the Codex environment")):
        if not codex.same_path(record.get(key), paths[key]):
            reasons.append(f"it uses another path for {what}: {record.get(key)}")
    python = str(record.get("interpreter_line")).removeprefix("#!").removesuffix(" -I").strip('"')
    if not os.path.isfile(python):
        reasons.append(f"the Python it starts with is gone: {python}")
    return reasons


def launcher(paths: dict[str, str], support: tuple[bool, str], dry_run: bool, home_planned: bool) -> dict:
    folder = launcher_folder(paths)
    place = Replacement(folder, f".{NAME}-install", (EXE, RECORD), lambda f: read_launcher(f / EXE, f / RECORD))
    report = {"action": None, "status": None, "target": str(folder / EXE), "reason": None, "dry_run": dry_run,
              "warnings": [], "automatic_rollback": "enabled"}

    def plan() -> None:
        exe, record_file = place.locate(EXE), place.locate(RECORD)
        if exe.exists() or record_file.exists():
            reasons = reasons_to_rebuild(read_launcher(exe, record_file), paths)
            report["action"] = "update" if reasons else "none"
            report["reason"] = "; ".join(reasons) or "its script, paths and Python are the required ones"
        else:
            report["action"], report["reason"] = "install", "not installed yet"
        if report["action"] == "none":
            return
        missing = [name for name, there in (
            ("the Codex CLI", os.path.isfile(paths["codex_exe"])),
            ("the folder of the Codex environment", home_planned or os.path.isdir(paths["codex_home"]))) if not there]
        if missing:
            raise InstallError(f"codex-lab cannot be built yet. Missing: {', '.join(missing)}")
        if not support[0]:
            raise InstallError(
                f"codex-lab cannot be built: launcher build support is {support[1]}",
                next_steps=[f"Give {sys.base_prefix} a working pip: it is part of a standard Python installation. This "
                            "changes that Python, so it is your decision, and this command does not do it. Then run "
                            "the command again: it does only what is still missing."])

    def prepare(new: Path) -> None:
        code, _, error = run_python(str(TOOL / "deploy_codex_lab.py"), "--codex-exe", paths["codex_exe"],
                                    "--codex-home", paths["codex_home"], "--target", str(new))
        if code:
            raise InstallError(f"the builder stopped: {error}")
        wrong = reasons_to_rebuild(read_launcher(new / EXE, new / RECORD), paths)
        if wrong:
            raise InstallError("the builder made something else than asked: " + "; ".join(wrong))

    return place.carry_out(report, plan, prepare, dry_run)


# ---------------------------------------------------------------- the whole set-up

def run(install_skill, check_readiness, source: Path, target: Path, *, dry_run: bool, force: bool) -> tuple[dict, int]:
    """The components in this order, then what is still open. Returns the result and the exit code (see install.py,
    whose functions install() and readiness() are the first two arguments)."""
    (paths, wrong), support, components, steps = codex_paths(source), build_support(), {}, []
    work = {"xagent_skill": lambda: install_skill(source, target, scope="user", dry_run=dry_run, force=force),
            "codex_environment": lambda: dedicated_environment(paths, dry_run),
            "codex_lab_launcher": lambda: launcher(paths, support, dry_run,
                                                   components["codex_environment"]["status"] == "planned")}
    if wrong:
        work["codex_environment"] = lambda: refuse(wrong["detail"], f"Codex, {wrong['diagnosis']}: {wrong['remedy']}")
        work["codex_lab_launcher"] = lambda: refuse("codex-lab is neither built nor checked without a dedicated Codex "
                                                    "environment")
    for name, deploy in work.items():
        try:
            components[name] = deploy()
        except Exception as exc:  # reported with this component; the others are still looked after
            components[name] = {**failure(exc), "status": "failed"}
        components[name].pop("file_list", None)
        steps += components[name].pop("next_steps", [])

    folder, usable = launcher_folder(paths), components["codex_lab_launcher"]["status"] != "failed"
    by_name = (start_by_name(folder) if usable  # one that was refused, or is out of date, is not recommended
               else "not checked: see the launcher's error" if (folder / EXE).is_file() else "no: it is not installed")
    readiness, review = check_readiness(components["xagent_skill"], target, source)
    codex_there = os.path.isfile(paths["codex_exe"])
    if not codex_there:
        steps.append(f"Install the Codex CLI: {paths['codex_exe']} is missing. This command installs no programs. "
                     "Then run it again: it does only what is still missing.")
    if usable and by_name != "yes":
        steps.append(f"To start codex-lab by name, add {folder} to your PATH, before any folder with another "
                     "codex-lab. That is a lasting change to the computer, which this command does not make. The full "
                     f"path always works: {folder / EXE}")
    if components["codex_environment"]["status"] in ("installed", "planned"):
        steps.append("Sign in to the dedicated Codex environment with codex-lab login"
                     + ("" if usable else ", as soon as codex-lab is in order")
                     + " (codex-lab login status shows whether that is necessary). Its new configuration keeps the "
                     "sign-in in Windows Credential Manager; one that Codex saved in a file before is not used.")
    steps += review
    version = platform.python_version()
    tested = "" if version.startswith(TESTED_PYTHON + ".") else f" (tested: {TESTED_PYTHON})"
    environment = {"python": version + tested,
                   "launcher_build_support": support[1],
                   "codex_executable": "found" if codex_there else "missing",
                   "codex_package_store": codex.package_store(paths["codex_exe"], Path(paths["codex_home"]))[
                       "package_store"] if codex_there else "not checked: the Codex CLI is missing",
                   "codex_home": "not a dedicated one" if wrong else
                   "found" if os.path.isdir(paths["codex_home"]) else "missing",
                   "launcher_starts_by_name": by_name}
    states = {component["status"] for component in components.values()}
    status, code = (("incomplete", 1) if "failed" in states else ("planned", 0) if "planned" in states
                    else ("incomplete", 3) if steps else ("complete", 0))
    return {"action": "setup", "status": status, "scope": "user", "dry_run": dry_run, "components": components,
            "environment": environment, "readiness": readiness, "next_steps": steps}, code
