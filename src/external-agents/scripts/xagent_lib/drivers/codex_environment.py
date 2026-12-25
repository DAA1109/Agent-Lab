"""The dedicated Codex environment (0.12.0, D201): the folder, CODEX_HOME, in which xagent's Codex runs and codex-lab
keep their settings, sign-in and history.

Where codex.exe is installed is another matter: the package store it comes from may lie in this folder or in the
user's default .codex, and both are in order. This module says what is there, and how it differs from the standard
configuration (examples/codex-cli/config.toml in the PaperCopter repository). In the folder it reads config.toml and
nothing else, so never the sign-in (auth.json and the like). It changes nothing and starts no program. The driver, the
set-up (tools/infrastructure_setup.py) and the live render check share it.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from ..common import sha256_bytes


CONFIG = "config.toml"
# The Windows sandbox of every Codex run of xagent, whatever config.toml says (D200). It is how commands are confined,
# not what they may reach: that stays with the access profile. It is fixed here: no profile or caller can set it.
# codex exec has no option of its own for it; -c takes a key and a TOML value (SOURCE; its help lists -c).
SANDBOX_KEY, SANDBOX = "windows.sandbox", "mxc"
SANDBOX_ARGS = ("-c", f'{SANDBOX_KEY}="{SANDBOX}"')
STORE_KEY, STORE = "cli_auth_credentials_store", "keyring"
# What another credential store means for the user (SOURCE: config/src/types.rs, AuthCredentialsStoreMode).
STORE_EFFECTS = {
    None: "Codex then keeps the sign-in in a plain file, auth.json, in this folder",
    "file": "Codex then keeps the sign-in in a plain file, auth.json, in this folder",
    "auto": "Codex then falls back to a plain file, auth.json, if Windows Credential Manager is not available",
    "ephemeral": "Codex then keeps no sign-in from one run to the next",
}

READY, NO_HOME, NO_CONFIG, CONFIG_ERROR = "ready", "home_missing", "config_missing", "config_error"
SET_UP = ("in the PaperCopter repository, run py -3.13 -I tools/install.py --user --setup; after that, sign in with: "
          "codex-lab login")
OWN_HOME = ("give Codex a folder of its own: CODEX_HOME in the registry (config/agents.json), by default "
            "%USERPROFILE%\\.codex-cli")
LAUNCHER = "codex-lab"


@dataclass(frozen=True)
class Environment:
    home: Path
    state: str                    # READY: config.toml was read; the others are problems
    problem: str | None = None    # CONFIG_ERROR: what is wrong with the file
    sandbox: object = None        # the two settings as they are in the file (None: not set)
    store: object = None


def inspect(home: Path) -> Environment:
    import tomllib   # here, not above: a Python without it (before 3.11) is to get cli.main's message instead
    config = home / CONFIG
    if not home.is_dir():
        return Environment(home, NO_HOME)
    if not os.path.lexists(config):
        return Environment(home, NO_CONFIG)
    try:
        settings = tomllib.loads(config.read_bytes().decode("utf-8-sig"))
    except OSError as exc:
        problem = f"it could not be read ({exc.strerror or type(exc).__name__})"
    except UnicodeDecodeError:
        problem = "it is not UTF-8 text"
    except tomllib.TOMLDecodeError as exc:
        problem = f"it is not valid TOML: {exc}"
    else:
        windows = settings.get("windows")
        return Environment(home, READY, sandbox=windows.get("sandbox") if isinstance(windows, dict) else None,
                           store=settings.get(STORE_KEY))
    return Environment(home, CONFIG_ERROR, problem)


def finding(diagnosis: str, detail: str, remedy: str) -> dict:
    return {"diagnosis": diagnosis, "detail": detail, "remedy": remedy}


def home_finding(cfg: dict) -> dict | None:
    """Why the CODEX_HOME in Codex's registry entry is not a dedicated environment, or None (D203). Without one, Codex
    would use the caller's CODEX_HOME or the default .codex, which is Codex Desktop's; and a link can lead to .codex
    under another name. Asked before anything is written there and before Codex is started, even for its version."""
    configured = (cfg.get("environment") or {}).get("CODEX_HOME")
    home, default = os.path.expandvars(os.path.expanduser(configured or "")).strip(), Path.home() / ".codex"
    if not home:
        return finding("configuration error", "the registry names no dedicated Codex environment: CODEX_HOME is missing "
                                              "or empty in the environment of its entry for Codex", OWN_HOME)
    if same_path(os.path.realpath(home), os.path.realpath(default)):
        return finding("configuration error", f"the registry's dedicated Codex environment, {home}, is the user's "
                                              f"default one, {default}, itself or through a link",
                       f"{OWN_HOME}. If a link leads there, remove the link alone, not the folder behind it")
    return None


def differences(found: Environment) -> list[str]:
    """The two settings where they are not the standard ones, in words. Any other setting is the user's own."""
    return [f"{key} is {'not set' if value is None else json.dumps(value, default=str)}"
            for key, value, standard in ((SANDBOX_KEY, found.sandbox, SANDBOX), (STORE_KEY, found.store, STORE))
            if found.state == READY and value != standard]


def findings(found: Environment, loaded: bool | None = None) -> list[dict]:
    """What is wrong with the environment or differs from the standard, each with its remedy. loaded: whether Codex
    itself could load the file, if known. Its word counts: it reads a newer TOML than Python, and knows the values."""
    config = found.home / CONFIG
    if found.state == NO_HOME:
        return [finding("incomplete deployment", f"the dedicated Codex environment is missing: {found.home}", SET_UP)]
    if found.state == NO_CONFIG:
        return [finding("incomplete deployment", f"the dedicated Codex environment has no configuration: {config} is "
                                                 "missing", SET_UP)]
    if found.state == CONFIG_ERROR and loaded:
        return [finding("warning", f"xagent could not read {config}, although Codex did: {found.problem}",
                        "none is needed for Codex; whether the file has the standard settings was not checked")]
    out = []
    if found.state == CONFIG_ERROR or loaded is False:
        out.append(finding("configuration error", f"{config} cannot be used: "
                           + (found.problem or "Codex refuses to load it, although it is valid TOML. xagent does not "
                              "pass on Codex's message, which may quote the file; codex-lab login status shows it"),
                           "correct the file by hand (neither xagent nor the set-up changes an existing one); xagent "
                           "doctor codex then shows whether Codex can load it"))
    different = differences(found)
    if different and found.sandbox != SANDBOX:
        out.append(finding("configuration needs attention",
                           f"{different.pop(0)} in {config}. xagent's own runs are not affected: each asks for MXC "
                           "itself. codex-lab follows this file, so its sessions may use another sandbox or none",
                           f'set sandbox = "{SANDBOX}" in the [windows] section of that file; if it has no such '
                           "section, add both lines at its end"))
    if different:
        effect = STORE_EFFECTS.get(found.store) if isinstance(found.store, (str, type(None))) else None
        out.append(finding("warning", f"{different[0]} in {config} (recommended: \"{STORE}\")"
                           + (f". {effect}" if effect else ""),
                           f'to change it, set {STORE_KEY} = "{STORE}" above the first section of that file, then '
                           "sign in again: Codex does not take a sign-in along from one store to the other"))
    return out


def package_store(program: str, home: Path) -> dict:
    """The file that starts behind the links on the way to it, and whose package store it is in. The Codex installer
    keeps releases in <a Codex home>\\packages\\standalone\\releases\\<release> (seen on two computers, one with each
    home); anywhere else is no fault, only not known."""
    real = Path(os.path.realpath(program))
    out = {"resolved": str(real), "package_store": "not identified", "release": None}
    for folder in real.parents:
        if (folder.parent.name.lower(), folder.name.lower()) == ("packages", "standalone"):
            owners = {os.path.normcase(os.path.realpath(path)): name for path, name in (
                (Path.home() / ".codex", "the default Codex environment (.codex)"),
                (home, "the dedicated Codex environment"))}
            owner = folder.parent.parent
            out["package_store"] = owners.get(os.path.normcase(owner), f"another folder: {owner}")
            inside = real.relative_to(folder).parts
            out["release"] = inside[1] if inside[0].lower() == "releases" and len(inside) > 2 else None
            break
    return out


# -- codex-lab: known only from the record that its builder writes beside it -------------------------------


def launcher_folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / LAUNCHER


def launcher_record(folder: Path) -> dict | None:
    """The launcher's deployment record in this folder, or None if there is none or it is something else."""
    try:
        record = json.loads((folder / f"{LAUNCHER}.deployment.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) and record.get("name") == LAUNCHER else None


def same_path(a: object, b: object) -> bool:
    return os.path.normcase(str(a)) == os.path.normcase(str(b))


def launcher(program: str, home: Path) -> tuple[str, list[dict]]:
    """Whether the codex-lab in its own folder starts this program in this environment."""
    folder = launcher_folder()
    exe, record = folder / f"{LAUNCHER}.exe", launcher_record(folder)
    if not exe.is_file():
        return f"none in {folder}", []
    try:
        known = record is not None and record.get("exe_sha256") == sha256_bytes(exe.read_bytes())
    except OSError:
        known = False
    if not known:
        return f"not known: {exe} has no deployment record that describes it", []
    others = [f"{what} {record.get(key)}" for key, what, path in (("codex_exe", "the program", program),
                                                                  ("codex_home", "the environment", home))
              if not same_path(record.get(key), path)]
    if not others:
        return "starts the same program in the same environment", []
    return "differs", [finding("warning", f"{exe} uses {' and '.join(others)}, unlike xagent",
                               "the set-up builds it again with the paths xagent uses")]


def report(cfg: dict, program: str | None, home: Path, known: list[dict] | None = None) -> dict:
    """doctor's account of the deployment, from files alone. program: None if it is not installed; known: the findings
    of a check that has asked Codex as well."""
    wrong = home_finding(cfg)
    if wrong:   # nothing is read in a folder that is not the dedicated one
        return {"codex_home": {"configured": (cfg.get("environment") or {}).get("CODEX_HOME")}, "findings": [wrong]}
    found = inspect(home)
    problems = list(findings(found) if known is None else known)
    if program is None:
        wanted = cfg["executable"] if isinstance(cfg["executable"], str) else cfg["executable"][0]
        problems.insert(0, finding("missing prerequisite", f"the Codex CLI is missing: {os.path.expandvars(wanted)}",
                                   "install the Codex CLI; neither xagent nor the set-up installs programs"))
        state = "not checked: the Codex CLI is missing"
    else:
        state, more = launcher(program, home)
        problems += more
    return {
        "executable": {"configured": cfg["executable"], **(package_store(program, home) if program else {})},
        "codex_home": {"configured": (cfg.get("environment") or {}).get("CODEX_HOME"),
                       "resolved": os.path.realpath(home), "found": home.is_dir()},
        "configuration": {"file": str(home / CONFIG), "state": found.state, SANDBOX_KEY: found.sandbox,
                          STORE_KEY: found.store},
        "each_xagent_run_asks_for": SANDBOX_ARGS[1], "codex_lab": state, "findings": problems}
