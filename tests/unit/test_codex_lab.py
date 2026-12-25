"""The codex-lab launcher (tools/codex-lab): its builder, and the launcher compared with a direct start.

A stand-in (tests/fakes/invocation_probe.py, wrapped in an .exe) takes the place of codex.exe. Each behavioural
test starts it directly and through a launcher built from the repository, and compares what it received and
returned. No Codex CLI is started, and nothing is written outside the temporary folder.
"""

from __future__ import annotations

import _winapi
import base64
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests.helpers import REAL_REGISTRY, ROOT, remove_tree

TOOL = ROOT / "tools" / "codex-lab"
PROBE = ROOT / "tests" / "fakes" / "invocation_probe.py"
PYTHON = str(Path(sys.base_prefix) / "python.exe")  # the launcher is built with the base Python
DECOY = "C:\\decoy\\.codex"  # a CODEX_HOME the caller has already set
needs_pip = unittest.skipUnless(importlib.util.find_spec("pip"), "needs pip, which provides the .exe wrapper")

# Runs in a hidden console of its own: starts the program, sends Ctrl+C to the console, notes the exit code.
CONSOLE_DRIVER = """
import ctypes, os, signal, subprocess, sys, time
ready, result, program = sys.argv[1:]
ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False)  # the test run may itself ignore Ctrl+C: not inherited
signal.signal(signal.SIGINT, signal.SIG_IGN)
child = subprocess.Popen([program])
end = time.monotonic() + 30
while not os.path.exists(ready) and child.poll() is None and time.monotonic() < end:
    time.sleep(0.05)
ctypes.windll.kernel32.GenerateConsoleCtrlEvent(0, 0)
with open(result, "w") as f:
    f.write(str(child.wait(30)))
"""


def temporary_folder(test) -> Path:
    folder = Path(os.path.realpath(tempfile.mkdtemp(prefix="xagent-test-")))  # not in 8.3 short form
    test.addCleanup(remove_tree, folder)
    return folder


def make_program(folder: Path, script: Path = PROBE) -> Path:
    """The stand-in as folder/codex.exe, in the same wrapper as the launcher."""
    from pip._vendor.distlib.scripts import ScriptMaker
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as source:
        shutil.copy(script, Path(source) / "codex.py")
        maker = ScriptMaker(source, str(folder), add_launchers=True)
        maker.executable = f'"{PYTHON}"'
        maker.make("codex.py")
    return folder / "codex.exe"


def build(codex, home, target, *, python: str = PYTHON, flags: tuple = ("-I",), tool: Path | None = None, cwd=None):
    r = subprocess.run([python, *flags, str((tool or TOOL) / "deploy_codex_lab.py"), "--codex-exe", str(codex),
                        "--codex-home", str(home), "--target", str(target)], capture_output=True, cwd=cwd, timeout=60)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


@needs_pip
class LauncherTests(unittest.TestCase):
    """The launcher against a direct start of the same program. All paths hold spaces and other alphabets."""

    @classmethod
    def setUpClass(cls):
        top = Path(os.path.realpath(tempfile.mkdtemp(prefix="xagent-test-")))
        cls.addClassCleanup(remove_tree, top)
        cls.dir = top / "Zoë Müller ☃"
        cls.codex = make_program(cls.dir / "cli" / "bin")
        cls.home = cls.dir / "home of codex"
        cls.home.mkdir()
        cls.lab = cls.dir / "launcher" / "codex-lab.exe"
        code, out = build(cls.codex, cls.home, cls.lab.parent)
        assert code == 0, out

    def environment(self, **extra) -> dict:
        self.report = self.dir / "report.json"
        self.report.unlink(missing_ok=True)
        return {**os.environ, "CODEX_HOME": DECOY, "PROBE_REPORT": str(self.report), **extra}

    def seen(self):
        return json.loads(self.report.read_text(encoding="utf-8")) if self.report.exists() else None

    def start(self, program: Path, *args: str, stdin: bytes = b"", cwd: Path | None = None, **extra):
        r = subprocess.run([str(program), *args], input=stdin, capture_output=True, cwd=cwd or self.dir,
                           env=self.environment(**extra), timeout=60)
        return r, self.seen()

    def compare(self, direct: dict, launched: dict) -> None:
        """The two starts differ in CODEX_HOME alone."""
        self.assertEqual((direct["env"].pop("CODEX_HOME"), launched["env"].pop("CODEX_HOME")), (DECOY, str(self.home)))
        self.assertEqual(launched, direct)

    def both(self, *args: str, **how):
        (r1, direct), (r2, launched) = self.start(self.codex, *args, **how), self.start(self.lab, *args, **how)
        self.assertEqual((r2.returncode, r2.stdout, r2.stderr), (r1.returncode, r1.stdout, r1.stderr))
        self.compare(direct, launched)
        return r2, launched

    def test_arguments_arrive_unchanged(self):
        args = ["exec", "two words", "", 'say "hi"', "back\\slash", "C:\\ends here\\", '\\"', "%PATH%", "a&b|c<d>e^f",
                "!bang!", "semi;colon", "*.py", "Zoë ☃ 文字", "-c", 'key="a b"', "two\nlines", "--", "-"]
        self.assertEqual(self.both(*args)[1]["argv"], args)

    def test_working_directory_and_environment(self):
        folder = self.dir / "project ☃"
        folder.mkdir()
        # PYTHONHOME: the launcher is a Python script, and the caller's Python settings must not stop it.
        seen = self.both(cwd=folder, Some_Variable="value ☃ = x", PYTHONHOME="C:\\nowhere")[1]
        self.assertEqual((seen["cwd"], seen["env"]["SOME_VARIABLE"]), (str(folder), "value ☃ = x"))

    def test_standard_streams_byte_for_byte(self):
        data = bytes(range(256)) * 4096
        r, seen = self.both(stdin=data)
        self.assertEqual((r.stdout == data, r.stderr, seen["terminal"]), (True, bytes(range(256)), [False] * 3))

    def test_exit_codes(self):
        for code in (0, 7, 255, 259, 0x12345678, 0xC000013A, 0xFFFFFFFF):
            with self.subTest(hex(code)):
                self.assertEqual(self.both(PROBE_EXIT=str(code))[0].returncode, code)

    def test_in_a_terminal_ctrl_c_is_left_to_codex(self):
        """Codex sees a terminal, gets the Ctrl+C itself, and the launcher waits for it and passes its exit code on."""
        hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE)
        ready, result, outcomes = self.dir / "ready", self.dir / "result", []
        for program in (self.codex, self.lab):
            for f in (ready, result):
                f.unlink(missing_ok=True)
            subprocess.run([PYTHON, "-I", "-c", CONSOLE_DRIVER, str(ready), str(result), str(program)], cwd=self.dir,
                           env=self.environment(PROBE_WAIT=str(ready), PROBE_EXIT="42"), timeout=90,
                           creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden)
            outcomes.append((result.read_text(), self.seen()))
        (code1, direct), (code2, launched) = outcomes
        self.assertEqual((code1, code2), ("42", "42"))
        self.assertEqual((launched["terminal"], launched["interrupted"]), ([True] * 3, True))
        self.compare(direct, launched)

    def test_a_missing_or_broken_part_is_reported(self):
        for part, code, words in ((self.codex, 127, "Codex executable not found"),
                                  (self.home, 127, "CODEX_HOME folder not found"),
                                  (self.codex, 126, "could not start Codex")):
            with self.subTest(words):
                aside = part.with_name("aside")
                part.rename(aside)
                try:
                    if code == 126:
                        part.write_text("not a program")
                    r, seen = self.start(self.lab)
                finally:
                    if code == 126:
                        part.unlink()
                    aside.rename(part)
                self.assertEqual((r.returncode, r.stdout, seen), (code, b"", None))
                self.assertIn("codex-lab: " + words, r.stderr.decode("utf-8", "replace"))

    def test_an_updated_cli_needs_no_new_launcher(self):
        """The junction on the way to codex.exe, which an update moves to the new version, is followed at each start."""
        releases, link = self.dir / "releases", self.dir / "current"
        for version in ("1", "2"):
            shutil.copytree(self.codex.parent, releases / version)
        _winapi.CreateJunction(str(releases / "1"), str(link))
        code, out = build(link / "codex.exe", self.home, self.dir / "through a junction")
        self.assertEqual(code, 0, out)
        for version in ("1", "2"):
            os.rmdir(link)  # removes the junction only
            _winapi.CreateJunction(str(releases / version), str(link))
            seen = self.start(self.dir / "through a junction" / "codex-lab.exe")[1]
            self.assertEqual(seen["program"], str(releases / version / "codex.exe"))

    def test_from_the_three_shells(self):
        """Each shell treats arguments in its own way, for any program; the launcher adds nothing to that."""
        system = Path(os.environ["SYSTEMROOT"]) / "System32"
        git = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout.strip()
        typed = ("& $env:PROGRAM plain 'two words' 'a&b|c^d' '%PATH%' 'Zoë ☃' 'C:\\ends here\\' 'say \"hi\"' ''; "
                 "exit $LASTEXITCODE")
        powershell = [str(system / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile", "-NonInteractive",
                      "-EncodedCommand", base64.b64encode(typed.encode("utf-16-le")).decode()]
        cmd = (f'"{system / "cmd.exe"}" /d /s /c ""%PROGRAM%" plain "two words" "a&b|c^d" "Zoë ☃" '
               '"C:\\ends here\\\\" "say \\"hi\\"" "" "')
        bash = [str(Path(git).parents[2] / "bin" / "bash.exe"), "--noprofile", "--norc", "-c",
                "\"$PROGRAM\" plain 'two words' 'a&b|c^d' '%PATH%' 'Zoë ☃' "
                "'C:\\ends here\\' 'say \"hi\"' '' /c/Users; exit $?"]
        everything = ["plain", "two words", "a&b|c^d", "%PATH%", "Zoë ☃", "C:\\ends here\\", 'say "hi"', ""]
        for shell, command, expected in (
                ("Windows PowerShell 5.1", powershell, None),  # loses quotes and empty arguments (below)
                ("cmd", cmd, [a for a in everything if a != "%PATH%"]),
                ("Git Bash", bash, [*everything, "C:/Users"])):  # Git Bash rewrites POSIX paths
            with self.subTest(shell):
                results = []
                for program in (self.codex, self.lab):
                    r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, cwd=self.dir, timeout=60,
                                       env=self.environment(PROGRAM=str(program), PROBE_EXIT="7"))
                    results.append((r.returncode, self.seen()))
                (code1, direct), (code2, launched) = results
                self.assertEqual((code1, code2), (7, 7))
                self.assertEqual((launched["argv"], launched["cwd"]), (direct["argv"], direct["cwd"]))
                self.assertEqual(launched["env"]["CODEX_HOME"], str(self.home))
                if expected:
                    self.assertEqual(launched["argv"], expected)
                else:
                    self.assertEqual(direct["argv"][:5], everything[:5])
                    self.assertNotIn('say "hi"', direct["argv"])


@needs_pip
class BuilderTests(unittest.TestCase):
    """deploy_codex_lab.py on another computer. It only checks that codex.exe is a file, so an empty one will do."""

    def setUp(self):
        self.dir = temporary_folder(self)
        self.codex, self.home, self.target = self.dir / "bin" / "codex.exe", self.dir / "home", self.dir / "launcher"
        self.codex.parent.mkdir()
        self.codex.touch()
        self.home.mkdir()

    def record(self) -> dict:
        return json.loads((self.target / "codex-lab.deployment.json").read_text(encoding="utf-8"))

    def test_the_launcher_is_the_template_with_two_paths(self):
        neighbour = self.target / "claude.exe"  # a folder shared with another program
        self.target.mkdir()
        neighbour.write_text("another program")
        code, out = build(self.codex, self.home, self.target)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(p.name for p in self.target.iterdir()),
                         ["claude.exe", "codex-lab.deployment.json", "codex-lab.exe"])
        self.assertEqual(neighbour.read_text(), "another program")
        data, record = (self.target / "codex-lab.exe").read_bytes(), self.record()
        self.assertEqual(record["exe_sha256"], hashlib.sha256(data).hexdigest())
        self.assertEqual(record["interpreter_line"].replace('"', ""), f"#!{PYTHON} -I")
        self.assertTrue(record["pip"] and record["distlib"])
        script = zipfile.ZipFile(io.BytesIO(data)).read("__main__.py").decode("utf-8")
        template = (TOOL / "codex_lab_template.py").read_text(encoding="utf-8")
        self.assertEqual(script, template.replace("__CODEX_EXE__", str(self.codex))
                         .replace("__CODEX_HOME__", str(self.home)))

    def test_relative_paths_are_made_absolute_and_links_kept(self):
        """A relative path would be looked up in whatever folder the user happens to be in."""
        _winapi.CreateJunction(str(self.codex.parent), str(self.dir / "link"))
        code, out = build("link/codex.exe", "home", "launcher", cwd=self.dir)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.record()["codex_exe"], self.record()["codex_home"]),
                         (str(self.dir / "link" / "codex.exe"), str(self.home)))

    def test_an_existing_launcher_is_not_overwritten(self):
        self.target.mkdir()
        for name in ("codex-lab.exe", "codex-lab.deployment.json"):
            with self.subTest(name):
                (self.target / name).write_text("in use")
                code, out = build(self.codex, self.home, self.target)
                self.assertEqual((code, [p.name for p in self.target.iterdir()]), (1, [name]))
                self.assertIn("ERROR: already there, not overwritten", out)
                self.assertEqual((self.target / name).read_text(), "in use")
                (self.target / name).unlink()

    def test_only_the_base_python_builds_it(self):
        """A launcher that names a virtual environment's Python stops working when that environment is deleted."""
        subprocess.run([PYTHON, "-I", "-m", "venv", "--without-pip", str(self.dir / "venv")], check=True, timeout=60)
        code, out = build(self.codex, self.home, self.target, python=str(self.dir / "venv" / "Scripts" / "python.exe"))
        self.assertEqual((code, self.target.exists()), (1, False))
        self.assertIn("ERROR: this Python belongs to a virtual environment", out)

    def test_a_python_without_pip_is_reported(self):
        code, out = build(self.codex, self.home, self.target, flags=("-I", "-S"))  # -S: without site-packages
        self.assertEqual((code, self.target.exists()), (1, False))
        self.assertIn("ERROR: this Python has no usable pip", out)
        self.assertNotIn("Traceback", out)

    def test_a_wrong_path_builds_nothing(self):
        for codex, home in ((self.dir / "none.exe", self.home), (self.codex, self.dir / "none")):
            code, out = build(codex, home, self.target)
            self.assertEqual((code, self.target.exists()), (1, False))
            self.assertIn("not found", out)

    def test_a_clean_copy_of_the_sources_gives_the_same_file(self):
        copy = self.dir / "another check-out ☃" / "codex-lab"
        shutil.copytree(TOOL, copy, ignore=shutil.ignore_patterns("__pycache__"))
        files = []
        for tool, target in ((TOOL, self.dir / "a"), (copy, self.dir / "b")):
            code, out = build(self.codex, self.home, target, tool=tool)
            self.assertEqual(code, 0, out)
            files.append((target / "codex-lab.exe").read_bytes())
        self.assertEqual(files[0], files[1])
        built = zipfile.ZipFile(io.BytesIO(files[0])).infolist()[0].date_time
        self.assertEqual(built, (1980, 1, 1, 0, 0, 0))  # two builds in the same moment would be equal in any case

    def test_the_documented_command_builds_the_launcher_for_xagents_codex(self):
        """The README's PowerShell block as written, with other folders in place of the two user folders."""
        if not shutil.which("py"):
            self.skipTest("no py launcher")
        readme = (TOOL / "README.md").read_text(encoding="utf-8")
        block = re.search(r"```powershell\n(.*?deploy_codex_lab\.py.*?)```", readme, re.S).group(1)
        entry = json.loads(REAL_REGISTRY.read_text(encoding="utf-8"))["agents"]["codex"]
        places = {"LOCALAPPDATA": str(self.dir / "local"), "USERPROFILE": str(self.dir / "profile")}
        inside = lambda path: re.sub(r"%(\w+)%", lambda m: places[m[1]], path)
        codex, home = Path(inside(entry["executable"])), Path(inside(entry["environment"]["CODEX_HOME"]))
        codex.parent.mkdir(parents=True)
        codex.touch()
        home.mkdir(parents=True)
        for name, place in places.items():
            block = block.replace(f"$env:{name}", place)
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                            base64.b64encode((block + "\nexit $LASTEXITCODE").encode("utf-16-le")).decode()],
                           capture_output=True, cwd=ROOT, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.target = self.dir / "local" / "Programs" / "codex-lab"
        self.assertEqual((self.record()["codex_exe"], self.record()["codex_home"]), (str(codex), str(home)))


if __name__ == "__main__":
    unittest.main()
