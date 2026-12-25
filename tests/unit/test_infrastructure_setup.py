"""The set-up of all components in one command (tools/install.py --user --setup, tools/infrastructure_setup.py).

Everything is in a temporary folder, with the two user folders and PATH (InstallerSandbox): neither the skill, the
launcher nor the Codex environments of this computer are within reach. An empty file takes the place of codex.exe, or
the stand-in from test_codex_lab.py where a launcher is started. The skill by itself is tested in test_install.py and
test_install_recovery.py, the launcher by itself in test_codex_lab.py, and what xagent makes of the Codex environment
in test_codex_environment.py.
"""

from __future__ import annotations

import _winapi
import contextlib
import errno
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import (CODEX_CONFIG, ROOT, InstallerSandbox, digests, import_tool, let_everyone_read,
                           permissions, remove_tree)
from tests.unit.test_codex_lab import PYTHON, TOOL, build, make_program, needs_pip
from tests.unit.test_install import leaves_a_mark, package_copy

infrastructure, replacement = import_tool("infrastructure_setup"), import_tool("replacement")
EXE, RECORD = "codex-lab.exe", "codex-lab.deployment.json"
SKILL, ENVIRONMENT, LAUNCHER = "xagent_skill", "codex_environment", "codex_lab_launcher"
STANDARD = CODEX_CONFIG.read_text(encoding="utf-8")

# The set-up in a process that ends, as if it were killed, after this many moves of launcher files.
KILLED = """
import os, sys
sys.dont_write_bytecode = True
tools, moves = sys.argv[1], int(sys.argv[2])
sys.path.insert(0, tools)
import install, replacement
move = replacement.move
def moving(source, destination):
    global moves
    move(source, destination)
    if source.name.startswith("codex-lab."):
        moves -= 1
        if not moves:
            os._exit(9)
replacement.move = moving
install.main(["--user", "--setup"])
"""


def state(folder: Path) -> dict[Path, int]:
    """Everything below a folder with its time of change: equal before and after means that nothing was written."""
    return {p: p.lstat().st_mtime_ns for p in folder.rglob("*")}


@needs_pip
class SetupTest(unittest.TestCase):
    def setUp(self):
        self.sb = InstallerSandbox(self)
        self.programs = self.sb.local / "Programs"
        self.folder = self.programs / "codex-lab"
        self.codex = self.programs / "OpenAI" / "Codex" / "bin" / "codex.exe"
        self.home = self.sb.profile / ".codex-cli"
        self.config = self.home / "config.toml"
        self.codex.parent.mkdir(parents=True)
        self.codex.touch()
        self.home.mkdir(parents=True)
        self.config.write_text(STANDARD, encoding="utf-8", newline="\n")
        self.no_launcher_path = self.sb.user_env["PATH"]
        self.on_path(self.folder)

    def on_path(self, *folders: Path) -> None:
        self.sb.user_env["PATH"] = os.pathsep.join([self.no_launcher_path, *map(str, folders)])

    def expect(self, code: int, skill: str, launcher: str, *args: str, environment: str = "up to date") -> dict:
        """Runs the set-up; its exit code and the status of each component are as given."""
        found, out = self.sb.call("--user", "--setup", *args)
        given = {SKILL: skill, ENVIRONMENT: environment, LAUNCHER: launcher}
        states = {name: part["status"] for name, part in out["components"].items()}
        self.assertEqual((found, states), (code, given), out)
        self.assertEqual(out["status"], "planned" if "planned" in given.values() and not code
                         else "incomplete" if code else "complete")
        return out

    def earlier_launcher(self, folder: Path, codex: Path | None = None, home: Path | None = None) -> None:
        """A launcher from an earlier state of the repository, when its script was another one."""
        tool = self.sb.dir / "earlier launcher source"
        if not tool.exists():
            shutil.copytree(TOOL, tool, ignore=shutil.ignore_patterns("__pycache__"))
            with open(tool / "codex_lab_template.py", "a", encoding="utf-8", newline="\n") as template:
                template.write("# earlier\n")
        code, out = build(codex or self.codex, home or self.home, folder, tool=tool)
        self.assertEqual(code, 0, out)

    def record(self, folder: Path | None = None) -> dict:
        return json.loads(((folder or self.folder) / RECORD).read_text(encoding="utf-8"))

    def assert_current(self, folder: Path | None = None) -> None:
        """The launcher there is the repository's present one, its record describes it; no working folder is left."""
        folder = folder or self.folder
        exe, template = (hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (folder / EXE, TOOL / "codex_lab_template.py"))
        keys = "exe_sha256", "template_sha256", "codex_exe", "codex_home"
        self.assertEqual([self.record(folder)[key] for key in keys], [exe, template, str(self.codex), str(self.home)])
        self.assertFalse((folder / ".codex-lab-install").exists())


class ComponentTests(SetupTest):
    """Each component is looked at, and changed, by itself."""

    def test_a_new_computer(self):
        """The Codex CLI has just been installed: so far there is only its default environment, which stays as it is."""
        remove_tree(self.home)
        default = self.sb.profile / ".codex"
        default.mkdir()
        (default / "config.toml").write_text('model = "the user\'s own"\n', encoding="utf-8")
        self.on_path()
        before = state(self.sb.dir)
        out = self.expect(0, "planned", "planned", "--dry-run", environment="planned")
        self.assertEqual([c["action"] for c in out["components"].values()], ["install"] * 3)
        self.assertEqual(out["readiness"]["governance"], "not checked: xagent is not installed")
        self.assertEqual(state(self.sb.dir), before)
        own = state(default)
        out = self.expect(3, "installed", "installed", environment="installed")  # in place, but two steps are left
        self.assert_current()
        self.assertEqual([(p.name, p.read_bytes()) for p in self.home.iterdir()],
                         [("config.toml", CODEX_CONFIG.read_bytes())])
        self.assertEqual(state(default), own)
        self.assertEqual({k: v.split(" (")[0] for k, v in out["environment"].items()}, {
            "python": platform.python_version(), "launcher_build_support": "available", "codex_executable": "found",
            "codex_package_store": "not identified", "codex_home": "found",
            "launcher_starts_by_name": "no: its folder is not on PATH"})
        self.assertEqual(out["readiness"], {"governance": "consistent", "provider_authentication": "not checked",
                                            "provider_compatibility": "not checked"})
        path, sign_in = out["next_steps"]
        self.assertIn(f"add {self.folder} to your PATH", path)
        self.assertIn(str(self.folder / EXE), path)
        self.assertIn("Sign in to the dedicated Codex environment with codex-lab login (", sign_in)
        self.on_path(self.folder)
        before = state(self.sb.dir)
        out = self.expect(0, "up to date", "up to date")
        self.assertEqual((out["next_steps"], out["environment"]["launcher_starts_by_name"]), ([], "yes"))
        self.assertEqual(state(self.sb.dir), before)

    def test_the_skill_is_there_and_the_launcher_is_not(self):
        self.assertEqual(self.sb.call("--user")[0], 0)
        before = state(self.sb.skill)
        self.expect(0, "up to date", "installed")
        self.assertEqual(state(self.sb.skill), before)
        self.assert_current()

    def test_the_launcher_is_there_and_the_skill_is_not(self):
        """Removing the skill leaves the launcher, which needs nothing of it."""
        make_program(self.codex.parent)
        self.expect(0, "installed", "installed")
        before = state(self.folder)
        self.assertEqual(self.sb.call("--user", "--uninstall")[0], 0)
        self.assertFalse(self.sb.skill.exists())
        report = self.sb.dir / "report.json"
        r = subprocess.run([str(self.folder / EXE), "two words"], stdin=subprocess.DEVNULL, capture_output=True,
                           env={**os.environ, **self.sb.user_env, "PROBE_REPORT": str(report), "PROBE_EXIT": "7"},
                           timeout=60)
        seen = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual((r.returncode, seen["argv"], seen["env"]["CODEX_HOME"]), (7, ["two words"], str(self.home)))
        self.expect(0, "installed", "up to date")
        self.assertEqual(state(self.folder), before)

    def test_a_new_xagent_leaves_the_launcher_as_it_is(self):
        self.expect(0, "installed", "installed")
        before = state(self.folder)
        newer = package_copy(self.sb.dir / "newer", version="9.0.0", **{"config/charter.md": "# Another charter\n"})
        out = self.expect(3, "updated", "up to date", "--source", str(newer))
        self.assertEqual(state(self.folder), before)
        self.assertIn("review required", out["readiness"]["governance"])  # which is no failed installation
        self.assertIn("SKILL.md, section 6", out["next_steps"][0])

    def check_rebuilt(self, reason: str) -> None:
        """The launcher is rebuilt for this reason alone, and the skill stays as it is."""
        self.assertEqual(self.sb.call("--user")[0], 0)
        before, skill = state(self.sb.dir), state(self.sb.skill)
        out = self.expect(0, "up to date", "planned", "--dry-run")
        self.assertEqual(out["components"][LAUNCHER]["reason"], reason)
        self.assertEqual(state(self.sb.dir), before)
        self.expect(0, "up to date", "updated")
        self.assert_current()
        self.assertEqual(state(self.sb.skill), skill)

    def test_rebuilt_for_a_new_launcher_script(self):
        self.earlier_launcher(self.folder)
        self.check_rebuilt("the launcher's script in the repository is a different one")

    def test_rebuilt_for_another_path_to_codex(self):
        other = self.sb.dir / "other codex.exe"
        other.touch()
        self.assertEqual(build(other, self.home, self.folder)[0], 0)
        self.check_rebuilt(f"it uses another path for codex.exe: {other}")

    def test_rebuilt_when_its_python_is_gone(self):
        self.assertEqual(build(self.codex, self.home, self.folder)[0], 0)
        record = {**self.record(), "interpreter_line": '#!"C:\\no longer\\python.exe" -I'}
        (self.folder / RECORD).write_text(json.dumps(record), encoding="utf-8")
        self.check_rebuilt("the Python it starts with is gone: C:\\no longer\\python.exe")

    def test_an_update_of_the_cli_needs_no_new_launcher(self):
        """The CLI's own update moves the junction on the way to codex.exe to the new version."""
        releases = self.sb.dir / "releases"
        for version in ("1", "2"):
            (releases / version).mkdir(parents=True)
            (releases / version / "codex.exe").write_text(version)
        shutil.rmtree(self.codex.parent)
        _winapi.CreateJunction(str(releases / "1"), str(self.codex.parent))
        self.expect(0, "installed", "installed")
        self.assert_current()  # with the path through the junction
        os.rmdir(self.codex.parent)  # the junction only
        _winapi.CreateJunction(str(releases / "2"), str(self.codex.parent))
        before = state(self.folder)
        self.expect(0, "up to date", "up to date")
        self.assertEqual(state(self.folder), before)

    def test_the_launcher_from_before_the_repository_is_recognised(self):
        """Its .exe holds the time it was built, and its record names neither pip nor distlib."""
        self.assertEqual(build(self.codex, self.home, self.folder)[0], 0)
        data = bytearray((self.folder / EXE).read_bytes())
        for header, position in ((b"PK\x03\x04", 10), (b"PK\x01\x02", 12)):
            start = data.rfind(header) + position
            self.assertEqual(data[start:start + 4], struct.pack("<HH", 0, 0x21))  # 1980-01-01, as built today
            data[start:start + 4] = struct.pack("<HH", 0x6000, 0x5C00)
        (self.folder / EXE).write_bytes(data)
        record = {**self.record(), "exe_sha256": hashlib.sha256(data).hexdigest()}
        del record["pip"], record["distlib"]
        (self.folder / RECORD).write_text(json.dumps(record), encoding="utf-8")
        before = state(self.folder)
        self.expect(0, "installed", "up to date")
        self.assertEqual(state(self.folder), before)

    def test_from_a_virtual_environment(self):
        """The launcher still starts with the base Python, which stays when the environment is deleted."""
        venv = self.sb.dir / "venv"
        subprocess.run([PYTHON, "-I", "-m", "venv", "--without-pip", str(venv)], check=True, timeout=60)
        code, out = self.sb.installer("--user", "--setup", python=str(venv / "Scripts" / "python.exe"))
        self.assertEqual((code, out["status"]), (0, "complete"), out)
        self.assert_current()
        self.assertEqual(self.record()["interpreter_line"].replace('"', ""), f"#!{PYTHON} -I")


class IncompleteTests(SetupTest):
    """A component that cannot be installed holds up nothing else, and the next run does only what is missing."""

    def test_without_pip(self):
        without = mock.patch.object(infrastructure, "PYTHON_FLAGS", (*infrastructure.PYTHON_FLAGS, "-S"))
        for args in (("--dry-run",), ()):
            with without:
                out = self.expect(1, "planned" if args else "installed", "failed", *args)
            self.assertIn("cannot be built: launcher build support is not available: ModuleNotFoundError",
                          out["components"][LAUNCHER]["error"])
            self.assertIn("working pip", out["next_steps"][0])
            self.assertEqual(out["environment"]["launcher_starts_by_name"], "no: it is not installed")
            self.assertFalse(self.folder.exists())
        before = state(self.sb.skill)
        self.expect(0, "up to date", "installed")
        self.assertEqual(state(self.sb.skill), before)
        with without:  # a launcher that is in order needs none
            out = self.expect(0, "up to date", "up to date")
        self.assertIn("not available", out["environment"]["launcher_build_support"])

    def test_without_the_codex_cli(self):
        """It is the user's to install. The skill does not wait for it; an environment for it is not made in advance."""
        remove_tree(self.home)
        aside = self.codex.rename(self.codex.with_name("aside"))
        for args in (("--dry-run",), ()):
            out = self.expect(1, "planned" if args else "installed", "failed", *args, environment="failed")
            self.assertIn("not made before the Codex CLI is installed", out["components"][ENVIRONMENT]["error"])
            self.assertIn("Missing: the Codex CLI", out["components"][LAUNCHER]["error"])
            self.assertEqual([out["environment"][key] for key in ("codex_executable", "codex_home")], ["missing"] * 2)
            step, = out["next_steps"]
            self.assertIn(f"Install the Codex CLI: {self.codex} is missing", step)
            self.assertFalse(self.home.exists() or self.folder.exists())
        aside.rename(self.codex)
        out = self.expect(3, "up to date", "installed", environment="installed")  # the same command does the rest
        self.assertIn("Sign in", out["next_steps"][0])
        self.codex.unlink()  # the launcher and the environment themselves are still in order
        out = self.expect(3, "up to date", "up to date")
        self.assertIn("Install the Codex CLI", out["next_steps"][0])

    def test_the_skill_cannot_be_updated(self):
        self.assertEqual(self.sb.call("--user")[0], 0)
        (self.sb.skill / "SKILL.md").write_text("changed by the user\n", encoding="utf-8")
        self.config.unlink()
        before = digests(self.sb.skill)
        out = self.expect(1, "failed", "installed", environment="installed")
        self.assertIn("SKILL.md (modified)", out["components"][SKILL]["error"])
        self.assertEqual(digests(self.sb.skill), before)
        self.assert_current()
        self.expect(0, "updated", "up to date", "--force")

    def test_a_refused_skill_is_not_started(self):
        """Changed in place, or of unknown origin: its xagent is not asked about the governance review."""
        self.assertEqual(self.sb.call("--user")[0], 0)
        started = leaves_a_mark(self.sb.skill)
        for words, launcher in (("scripts/xagent.py (modified)", "installed"),
                                ("not installed by this installer", "up to date")):
            for args in (("--dry-run",), ()):
                with self.subTest(words, args=args):
                    out = self.expect(1, "failed", "planned" if args and launcher == "installed" else launcher, *args)
                    self.assertFalse(started.exists())
                    self.assertIn(words, out["components"][SKILL]["error"])
                    self.assertEqual((out["readiness"]["governance"], out["next_steps"]),
                                     ("not checked: the skill was not installed or updated, see its error", []))
            (self.sb.skill / ".install-manifest.json").unlink(missing_ok=True)

    def test_a_launcher_that_failed_is_not_recommended(self):
        """Neither its name nor its path: the only step is the remedy."""
        self.assertEqual(self.sb.call("--user")[0], 0)
        self.earlier_launcher(self.folder)
        flags = (*infrastructure.PYTHON_FLAGS, "-S")  # without pip it cannot be brought up to date
        for remedy in ("working pip", f"rename {EXE} and {RECORD} there"):
            for folders in ((), (self.folder,)):
                for args in (("--dry-run",), ()):
                    with self.subTest(remedy, on_path=bool(folders), args=args):
                        self.on_path(*folders)
                        with mock.patch.object(infrastructure, "PYTHON_FLAGS", flags):
                            out = self.expect(1, "up to date", "failed", *args)
                        self.assertEqual([remedy in step for step in out["next_steps"]], [True], out["next_steps"])
                        self.assertEqual(out["environment"]["launcher_starts_by_name"],
                                         "not checked: see the launcher's error")
            (self.folder / RECORD).unlink(missing_ok=True)  # from here on of unknown origin


class CodexEnvironmentTests(SetupTest):
    """The dedicated environment and its config.toml: made if missing, and otherwise the user's own."""

    def configure(self, text: str) -> None:
        self.config.write_text(text, encoding="utf-8", newline="")

    def test_a_folder_without_a_configuration(self):
        """Only the file is added: nothing else in the folder, a saved sign-in for example, is touched."""
        self.config.unlink()
        (self.home / "sessions").mkdir()
        for name in ("auth.json", "sessions/1.jsonl"):
            (self.home / name).write_text("the user's own", encoding="utf-8")
        before = state(self.sb.dir)
        out = self.expect(0, "planned", "planned", "--dry-run", environment="planned")
        self.assertEqual(out["components"][ENVIRONMENT]["reason"], "its folder has none")
        self.assertEqual(state(self.sb.dir), before)
        self.expect(3, "installed", "installed", environment="installed")
        after = state(self.home)
        self.assertEqual({p: t for p, t in after.items() if p != self.config},
                         {p: t for p, t in before.items() if self.home in p.parents})
        self.assertEqual(self.config.read_bytes(), CODEX_CONFIG.read_bytes())

    def test_a_configuration_of_the_users_own(self):
        """What else is in it is no defect, is not mentioned and stays as it is, to the byte."""
        settings = STANDARD.replace("\n", "\r\n")
        more = "\r\n[projects.'c:\\work']\r\ntrust_level = \"trusted\"\r\n\r\n[tui]\r\ntheme = \"dark\"\r\n"
        for status, args, own in (("planned", ("--dry-run",), ""),
                                  ("installed", (), "check_for_update_on_startup = false\r\n"),
                                  ("up to date", ("--force",), "check_for_update_on_startup = true\r\n")):
            with self.subTest(args=args, own=own):
                self.configure("\ufeff# my notes\r\n" + own + settings + more)
                before = state(self.home), self.config.read_bytes()
                out = self.expect(0, status, status, *args)
                self.assertEqual((out["components"][ENVIRONMENT]["warnings"], out["next_steps"]), ([], []))
                self.assertNotIn("update_on_startup", json.dumps(out))
                self.assertEqual((state(self.home), self.config.read_bytes()), before)

    def test_what_is_different_from_the_standard(self):
        """The sandbox and an unusable file need the user (exit code 3); the credential store is only a warning. Nothing
        is changed, and nothing else is held up."""
        store, mxc = 'cli_auth_credentials_store = "keyring"\n', '[windows]\nsandbox = "mxc"\n'
        attention, unusable = "Codex, configuration needs attention: ", "Codex, configuration error: "
        for text, step, warning in (
                (store, attention + "windows.sandbox is not set in ", None),
                (store + mxc.replace("mxc", "elevated"), attention + 'windows.sandbox is "elevated" in ', None),
                (mxc, None, "cli_auth_credentials_store is not set in "),
                (store.replace("keyring", "file") + mxc, None, 'cli_auth_credentials_store is "file" in '),
                ("", attention + "windows.sandbox is not set in ", "cli_auth_credentials_store is not set in "),
                (store + "sandbox =\n", unusable + f"{self.config} cannot be used: it is not valid TOML", None)):
            with self.subTest(text):
                self.configure(text)
                before = state(self.home)
                part = infrastructure.dedicated_environment({"codex_exe": self.codex, "codex_home": self.home}, False)
                status = "needs attention" if step else "up to date"
                self.assertEqual((part["action"], part["status"]), ("none", status))
                for start, found in ((step, part["next_steps"]), (warning, part["warnings"])):
                    self.assertEqual([line[:len(start or "")] for line in found], [start] if start else [])
                self.assertEqual(state(self.home), before)
        self.configure(mxc)
        out = self.expect(0, "installed", "installed", "--force")
        self.assertEqual((len(out["components"][ENVIRONMENT]["warnings"]), out["next_steps"]), (1, []))
        self.config.unlink()
        self.config.mkdir()  # it cannot be read
        out = self.expect(3, "up to date", "up to date", "--force", environment="needs attention")
        self.assertIn(f"{self.config} cannot be used: it could not be read", out["next_steps"][0])
        self.assertTrue(self.config.is_dir())

    def test_a_configuration_that_cannot_be_made(self):
        """The other components are looked after all the same, and nothing half-made stays behind."""
        remove_tree(self.home)
        copy = shutil.copyfile

        def full(source, destination, **how):
            if source != infrastructure.TEMPLATE:
                return copy(source, destination, **how)
            destination.write_text("cli_auth", encoding="utf-8")
            raise OSError(errno.ENOSPC, "No space left")
        with mock.patch.object(shutil, "copyfile", full):
            out = self.expect(1, "installed", "failed", environment="failed")
        self.assertIn("No space left", out["components"][ENVIRONMENT]["error"])
        self.assertFalse(self.home.exists())
        self.home.mkdir()

        def too_late(source, destination):  # Codex has written its own in the meantime
            self.configure("# by Codex\n")
            replacement.move(source, destination)
        with mock.patch.object(infrastructure, "move", too_late):
            self.expect(1, "up to date", "installed", environment="failed")
        self.assertEqual([(p.name, p.read_text(encoding="utf-8")) for p in self.home.iterdir()],
                         [("config.toml", "# by Codex\n")])

    def test_a_file_beside_it_is_not_taken_for_a_working_copy(self):
        """Whatever lies beside config.toml stays, whether the set-up succeeds or fails. Its own copy has a name that
        nothing else had, and is gone afterwards."""
        self.config.unlink()
        beside = self.home / "config.toml.xagent-setup"
        beside.write_text("the user's own", encoding="utf-8")
        before, copies = state(self.sb.dir), []
        self.expect(0, "planned", "planned", "--dry-run", environment="planned")
        self.assertEqual(state(self.sb.dir), before)
        before = state(self.home)

        def refused(source, destination):
            copies.append(source)
            self.assertEqual((source.parent, source.read_bytes()), (self.home, CODEX_CONFIG.read_bytes()))
            raise PermissionError(errno.EACCES, "Access is denied")
        with mock.patch.object(infrastructure, "move", refused):
            for skill in ("installed", "up to date"):
                launcher = "installed" if skill == "installed" else "up to date"
                self.expect(1, skill, launcher, environment="failed")
                self.assertEqual(state(self.home), before)
        self.assertEqual(len({*copies, beside}), 3)
        self.expect(3, "up to date", "up to date", environment="installed")
        self.assertEqual({p: t for p, t in state(self.home).items() if p != self.config}, before)
        self.assertEqual((beside.read_text(encoding="utf-8"), self.config.read_bytes()),
                         ("the user's own", CODEX_CONFIG.read_bytes()))
        before = state(self.home)  # with a configuration there is nothing to make
        self.expect(0, "up to date", "up to date")
        self.assertEqual(state(self.home), before)

    def test_never_the_default_environment(self):
        """A registry that sets no CODEX_HOME, or one that leads to .codex: nothing is written there or in the current
        folder, no launcher is built or recommended for it, and the skill is installed all the same."""
        default, current = self.sb.profile / ".codex", self.sb.dir / "current folder"
        registry = json.loads((ROOT / "src/external-agents/config/agents.json").read_text(encoding="utf-8"))
        remove_tree(self.home)
        current.mkdir()
        standard = {"CODEX_HOME": "%USERPROFILE%\\.codex-cli"}
        for name, settings, link, states in (  # states of .codex: whether it has a config.toml; None: it is missing
                ("not set", {}, False, (False,)), ("empty", {"CODEX_HOME": ""}, False, (False,)),
                ("blank", {"CODEX_HOME": " "}, False, (False,)),
                ("the default one", {"CODEX_HOME": "%USERPROFILE%\\.codex"}, False, (False, True)),
                ("a junction to it", standard, True, (False, True, None))):
            for configured in states:
                with self.subTest(name, configured=configured), contextlib.chdir(current):
                    for folder in (default, self.sb.skill, self.folder):
                        if folder.exists():
                            remove_tree(folder)
                    default.mkdir()
                    if link:
                        _winapi.CreateJunction(os.path.realpath(default), str(self.home))
                    if configured:
                        (default / "config.toml").write_text(STANDARD, encoding="utf-8")
                    elif configured is None:
                        default.rmdir()
                    try:
                        if configured and link:  # a launcher from before, for this very path
                            self.assertEqual(build(self.codex, self.home, self.folder)[0], 0)
                        registry["agents"]["codex"]["environment"] = settings
                        source = self.sb.dir / f"source {name} {configured}"
                        package_copy(source, **{"config/agents.json": json.dumps(registry)})
                        before = [state(f) for f in (self.sb.profile, self.sb.local, current)]
                        for args in (("--dry-run",), ()):
                            out = self.expect(1, "planned" if args else "installed", "failed", "--source", str(source),
                                              *args, environment="failed")
                            self.assertIn("dedicated Codex environment", out["components"][ENVIRONMENT]["error"])
                            self.assertEqual([state(f) for f in (self.sb.profile, self.sb.local, current)], before)
                            step = [s for s in out["next_steps"] if "SKILL.md" not in s]
                            self.assertEqual((len(step), "codex-lab" in " ".join(step)), (1, False), out["next_steps"])
                    finally:
                        if link:
                            os.rmdir(self.home)  # the junction only

    def test_other_commands_leave_it_alone(self):
        project = self.sb.dir / "project"
        project.mkdir()
        commands = [(*where, *what) for where in (("--user",), ("--project", str(project)))
                    for what in ((), ("--uninstall",))]
        for there in (True, False):
            if not there:
                remove_tree(self.home)
            before = state(self.sb.profile)
            for command in commands:
                with self.subTest(command, there=there):
                    self.assertEqual(self.sb.call(*command)[0], 0)
                    self.assertEqual(state(self.sb.profile), before)


class LauncherReplacementTests(SetupTest):
    """The .exe and its record are exchanged together, or not at all."""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.sb.call("--user")[0], 0)
        self.earlier_launcher(self.folder)
        for name in ("README.md", "src/deploy_codex_lab.py"):  # as in the first launcher's folder
            (self.folder / name).parent.mkdir(exist_ok=True)
            (self.folder / name).write_text("history\n", encoding="utf-8")
        self.before = digests(self.folder)

    def assert_updated(self) -> None:
        self.assert_current()
        after = digests(self.folder)
        self.assertEqual({f for f in after if after[f] == self.before.get(f)}, {"README.md", "src/deploy_codex_lab.py"})
        self.assertEqual(after.keys(), self.before.keys())

    def failing(self, rollback: str, words: str) -> None:
        with mock.patch.object(replacement, "MOVE_RETRIES_S", ()):
            out = self.expect(1, "up to date", "failed")["components"][LAUNCHER]
        self.assertEqual(out["rollback"]["status"], rollback)
        self.assertIn(words, out["error"])
        self.assertEqual(digests(self.folder), self.before)
        self.assertFalse((self.folder / ".codex-lab-install").exists())

    def test_it_cannot_be_built(self):
        broken = self.sb.dir / "broken"
        shutil.copytree(TOOL, broken, ignore=shutil.ignore_patterns("__pycache__"))
        (broken / "codex_lab_template.py").write_text("no paths to fill in\n")
        with mock.patch.object(infrastructure, "TOOL", broken):
            self.failing("not needed", "the builder stopped: ERROR: template placeholders missing")
        self.expect(0, "up to date", "updated")
        self.assert_updated()

    def test_it_cannot_be_put_in_place(self):
        real = replacement.move
        for name, folder, rollback in ((EXE, "previous", "not needed"), (RECORD, "previous", "restored"),
                                       (EXE, "codex-lab", "restored"), (RECORD, "codex-lab", "restored")):
            def move(source, destination):
                if source.parent.name != "previous" and (destination.name, destination.parent.name) == (name, folder):
                    raise PermissionError(errno.EACCES, "Access is denied")
                real(source, destination)
            with self.subTest(name, to=folder), mock.patch.object(replacement, "move", move):
                self.failing(rollback, "Access is denied")

        def taken_away(source, destination):  # by a virus scanner
            real(source, destination)
            if source.parent.name == "new" and destination.name == RECORD:
                destination.with_name(EXE).unlink()
        with self.subTest("gone from its place"), mock.patch.object(replacement, "move", taken_away):
            self.failing("restored", "is missing")

    def test_while_codex_runs_through_it(self):
        """Windows lets a running program be renamed but not deleted: the open session goes on."""
        script = self.sb.dir / "session.py"
        script.write_text("#!python -I\nimport sys\nprint('ready', flush=True)\nsys.stdin.read()\n")
        make_program(self.codex.parent, script)
        session = subprocess.Popen([str(self.folder / EXE)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.addCleanup(session.stdout.close)
        self.assertEqual(session.stdout.readline().strip(), b"ready")
        out = self.expect(0, "up to date", "updated")["components"][LAUNCHER]
        self.assertIn("could not be deleted; the next run tries again", " ".join(out["warnings"]))
        self.assertIsNone(session.poll())
        session.stdin.close()
        self.assertEqual(session.wait(30), 0)
        self.expect(0, "up to date", "up to date")
        self.assert_updated()

    def check_interrupted(self, moves: int, there: set[str], found: str) -> None:
        """Killed after so many moves: which of the two files are there, what a dry run says, and that the next run
        mends it."""
        r = subprocess.run([sys.executable, "-I", "-c", KILLED, str(ROOT / "tools"), str(moves)], timeout=60,
                           env={**os.environ, **self.sb.user_env}, capture_output=True)
        self.assertEqual((r.returncode, r.stdout), (9, b""), r.stderr)
        self.assertEqual({EXE, RECORD} & {p.name for p in self.folder.iterdir()}, there)
        everything, finished = state(self.sb.dir), found.endswith("deleted")
        out = self.expect(0, "up to date", "up to date" if finished else "planned", "--dry-run")
        self.assertEqual(out["components"][LAUNCHER]["interrupted_operation"], found)
        self.assertEqual(state(self.sb.dir), everything)
        self.expect(0, "up to date", "up to date" if finished else "updated")
        self.assert_updated()

    def test_interrupted_when_the_old_exe_was_out(self):
        self.check_interrupted(1, {RECORD}, "found: the previous state will be put back first")

    def test_interrupted_when_both_old_files_were_out(self):
        self.check_interrupted(2, set(), "found: the previous state will be put back first")

    def test_interrupted_when_the_new_exe_was_in(self):
        self.check_interrupted(3, {EXE}, "found: the previous state will be put back first")

    def test_interrupted_when_both_new_files_were_in(self):
        self.check_interrupted(4, {EXE, RECORD}, "found: it left only temporary files, which will be deleted")


class OtherLauncherTests(SetupTest):
    """Launchers of others, and other programs beside its own, are left alone."""

    def check_left_alone(self, words: str) -> None:
        self.assertEqual(self.sb.call("--user")[0], 0)
        before = state(self.sb.dir)
        for args in ((), ("--dry-run",), ("--force",)):
            out = self.expect(1, "up to date", "failed", *args)
            self.assertIn(words, out["components"][LAUNCHER]["error"])
            self.assertIn(f"rename {EXE} and {RECORD} there, and nothing else", out["next_steps"][0])
            self.assertEqual(state(self.sb.dir), before)

    def test_a_launcher_without_a_record(self):
        self.folder.mkdir()
        (self.folder / EXE).write_text("a program")
        self.check_left_alone("no usable codex-lab.deployment.json")

    def test_a_launcher_that_was_changed(self):
        self.earlier_launcher(self.folder)
        with open(self.folder / EXE, "ab") as f:
            f.write(b"changed")
        self.check_left_alone("changed or replaced after it was built")

    def test_a_record_without_its_launcher(self):
        self.earlier_launcher(self.folder)
        (self.folder / EXE).unlink()
        self.check_left_alone("is missing")

    def test_a_folder_shared_with_other_programs(self):
        shared = self.sb.dir / "bin"
        self.on_path(shared)
        self.earlier_launcher(shared)
        let_everyone_read(shared)
        (shared / "claude.exe").write_text("another program")
        before = digests(shared)
        out = self.expect(0, "installed", "updated")
        self.assertEqual(out["components"][LAUNCHER]["target"], str(shared / EXE))
        self.assert_current(shared)
        after = digests(shared)
        self.assertEqual((after.keys(), after["claude.exe"]), (before.keys(), before["claude.exe"]))
        self.assertEqual(permissions(shared / EXE), permissions(shared / "claude.exe"))  # its folder's own
        self.assertFalse(self.folder.exists())

    def test_another_launcher_on_path_is_not_taken_over(self):
        """One for another Codex environment, or without a record, belongs to somebody else."""
        others = self.sb.dir / "of another user", self.sb.dir / "of unknown origin"
        (self.sb.dir / "another home").mkdir()
        self.earlier_launcher(others[0], home=self.sb.dir / "another home")
        others[1].mkdir()
        (others[1] / EXE).write_text("a program")
        before = [state(folder) for folder in others]
        self.on_path(*others, self.folder)
        out = self.expect(3, "installed", "installed")
        self.assertEqual([state(folder) for folder in others], before)
        self.assert_current()
        self.assertEqual(out["environment"]["launcher_starts_by_name"], f"no: {others[0] / EXE} comes first on PATH")
        self.assertIn("before any folder with another codex-lab", out["next_steps"][0])


if __name__ == "__main__":
    unittest.main()
