"""The dedicated Codex environment (0.12.0, D200-D202): what xagent makes of its config.toml, the MXC sandbox that
every run asks for, and doctor's account of the deployment.

Offline. The stand-in (tests/fakes/fake_codex.py) loads the config.toml of its CODEX_HOME and the -c values, and refuses
what Codex CLI 0.178.0 refuses according to its source. It shows what xagent asks for and what it makes of the answer,
not that the real CLI enforces it: that is for the live validation (docs/test-plan.md). The set-up, which makes the
environment, is tested in test_infrastructure_setup.py.
"""

from __future__ import annotations

import _winapi
import hashlib
import json
import os
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from tests.compat_support import CODEX_MATCHING_CATALOG, CompatSandbox, lines_of
from tests.helpers import CODEX_CONFIG, FAKE_CODEX, import_lib, remove_tree
from tests.unit.test_codex_lab import make_program, needs_pip, temporary_folder
from tests.unit.test_compat_control import evidence_of
from tests.unit.test_compat_review import active_breaks, continue_run, recheck

environment = import_lib("drivers.codex_environment")
events = import_lib("drivers.codex_events")

MXC, KEYRING = '[windows]\nsandbox = "mxc"\n', 'cli_auth_credentials_store = "keyring"\n'
DIFFERENT = (  # config.toml, and the words for what is not the standard
    (KEYRING, "windows.sandbox is not set"),
    (KEYRING + MXC.replace("mxc", "elevated"), 'windows.sandbox is "elevated"'),
    (MXC, "cli_auth_credentials_store is not set"),
    (KEYRING.replace("keyring", "file") + MXC, 'cli_auth_credentials_store is "file"'))
OWN = ("# mine\ncheck_for_update_on_startup = false\n" + KEYRING + 'model = "gpt-5.5"\n' + MXC
       + "[projects.'c:\\work']\ntrust_level = \"trusted\"\n")
RELEASE = "0.178.0-x86_64-pc-windows-msvc"


def sandbox(test, config: str | None = None, **codex_overrides) -> CompatSandbox:
    """A Sandbox whose dedicated environment has this config.toml (None: the standard one)."""
    sb = CompatSandbox(test, codex=True, codex_overrides={**CODEX_MATCHING_CATALOG, **codex_overrides})
    if config is not None:
        configure(sb, config)
    return sb


def configure(sb: CompatSandbox, text: str) -> None:
    sb.codex_home.mkdir(exist_ok=True)
    (sb.codex_home / "config.toml").write_text(text, encoding="utf-8", newline="\n")


def default_environment(sb: CompatSandbox) -> None:
    """The user's own .codex, in order and signed in: never a substitute for the dedicated one."""
    folder = sb.profile / ".codex"
    folder.mkdir(parents=True)
    (folder / "config.toml").write_bytes(CODEX_CONFIG.read_bytes())
    (folder / "fake-sign-in.txt").write_text("chatgpt", encoding="utf-8")


class ConfigurationTests(unittest.TestCase):
    def test_the_standard_configuration(self):
        """Two settings and nothing else, nothing personal; and the sandbox is the one xagent asks for itself."""
        text = CODEX_CONFIG.read_text(encoding="utf-8")
        settings = tomllib.loads(text)
        self.assertEqual(settings, {"cli_auth_credentials_store": "keyring", "windows": {"sandbox": "mxc"}})
        self.assertNotRegex(text, r"(?i)[a-z]:[\\/]|@|users[\\/]")
        self.assertEqual(environment.SANDBOX_ARGS[0], "-c")
        self.assertEqual(tomllib.loads(environment.SANDBOX_ARGS[1]), {"windows": settings["windows"]})
        self.assertEqual(environment.findings(environment.inspect(CODEX_CONFIG.parent)), [])

    def test_what_differs_from_it(self):
        """Only the two settings count. The sandbox needs attention, the credential store is a warning."""
        home = temporary_folder(self)
        for text, words in (*DIFFERENT, (OWN, None), ("windows = 1\n" + KEYRING, "windows.sandbox is not set")):
            with self.subTest(words):
                (home / "config.toml").write_text(text, encoding="utf-8")
                found = environment.inspect(home)
                self.assertEqual(environment.differences(found), [words] if words else [])
                diagnosis = "configuration needs attention" if "sandbox" in str(words) else "warning"
                self.assertEqual([(f["diagnosis"], f["detail"].split(" in ")[0]) for f in environment.findings(found)],
                                 [(diagnosis, words)] if words else [])

    def test_which_package_store_a_program_comes_from(self):
        """The registered path leads there through a junction, as on both computers; another place is only not known."""
        top = temporary_folder(self)
        home, program = top / ".codex-cli", top / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
        program.parent.parent.mkdir(parents=True)
        for owner, name in ((home, "the dedicated Codex environment"),
                            (top / ".codex", "the default Codex environment (.codex)"),
                            (top / "elsewhere", f"another folder: {top / 'elsewhere'}")):
            with self.subTest(name), mock.patch.dict(os.environ, {"USERPROFILE": str(top)}):
                store = owner / "packages" / "standalone" / "releases" / RELEASE / "bin"
                store.mkdir(parents=True)
                (store / "codex.exe").touch()
                _winapi.CreateJunction(str(store), str(program.parent))
                self.assertEqual(environment.package_store(str(program), home), {
                    "resolved": str(store / "codex.exe"), "package_store": name, "release": RELEASE})
                os.rmdir(program.parent)  # the junction only
        self.assertEqual(environment.package_store(str(program), home), {
            "resolved": str(program), "package_store": "not identified", "release": None})

    def test_a_command_that_had_no_sandbox(self):
        """Told from a command that ran and only printed such words by its status and exit code."""
        words = "failed to prepare MXC sandbox: native MXC is unavailable on this executor"
        for status, code, output, missing in (
                ("failed", -1, f"first line\nexecution error: {words}\n", True), ("declined", -1, words, True),
                ("declined", None, words, True), ("failed", 1, words, False), ("completed", 0, words, False),
                ("failed", -1, "execution error: access is denied", False)):
            with self.subTest(status=status, code=code, output=output):
                found = events.sandbox_missing({"type": "command_execution", "status": status, "exit_code": code,
                                                "aggregated_output": output})
                self.assertEqual(found, output.strip().splitlines()[-1] if missing else None)


class HomeTests(unittest.TestCase):
    """The registry's CODEX_HOME has to name a folder of its own (D203). Codex takes the default .codex, or the
    caller's CODEX_HOME, where it is not set; and a link can lead to .codex under another name."""

    def test_no_codex_is_started_with_the_default_environment(self):
        """Neither for a run nor for doctor, not even for its version; the user's .codex, in order and signed in, is
        not touched, and Neon has no part in it."""
        sb = sandbox(self)
        default_environment(sb)
        default = sb.profile / ".codex"
        link = sb.dir / "link"
        _winapi.CreateJunction(str(default), str(link))
        self.addCleanup(os.rmdir, link)
        caller = {"env_extra": {"CODEX_HOME": str(default)}}
        before = {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in default.iterdir()}
        for name, settings in (("not set", {}), ("empty", {"CODEX_HOME": ""}), ("blank", {"CODEX_HOME": "  "}),
                               ("the default one", {"CODEX_HOME": "%USERPROFILE%\\.codex"}),
                               ("in other words", {"CODEX_HOME": str(sb.profile / "x" / ".." / ".CODEX")}),
                               ("a junction to it", {"CODEX_HOME": str(link)})):
            configure_registry(sb, environment=settings)
            for args in ((), ("--dry-run",), ("--access", "read-only")):
                with self.subTest(name, run=args):
                    sb.reset_calls()
                    r = sb.run_codex("Do it.", *args, **caller)
                    self.assertEqual((r.code, sb.calls(), sb.run_folders()), (6, [], []), r.stdout)
                    self.assertEqual((r.data["error"]["suspected_cause"], r.data["dispatched"]),
                                     ("configuration", False))
                    self.assertIn("Nothing was sent. What to do: ", r.data["error"]["message"])
            with self.subTest(name, doctor="codex"):
                sb.reset_calls()
                r = sb.xagent("doctor", "codex", **caller)
                entry = r.data["agents"]["codex"]
                self.assertEqual((r.code, entry["ok"], sb.calls()), (1, False, []), r.stdout)
                self.assertEqual(entry["deployment"]["codex_home"], {"configured": settings.get("CODEX_HOME")})
                self.assertEqual([f["diagnosis"] for f in entry["deployment"]["findings"]], ["configuration error"])
                self.assertTrue(lines_of(r, "codex")["Availability"].startswith("UNAVAILABLE"), r.stdout)
        with self.subTest("Neon"):
            self.assertIs(sb.xagent("doctor", **caller).data["agents"]["neon"]["ok"], True)
            self.assertEqual(sb.run(**caller).code, 0)
        self.assertEqual({p: (p.stat().st_mtime_ns, p.read_bytes()) for p in default.iterdir()}, before)

    def test_nor_for_a_recheck(self):
        sb = sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        event, = active_breaks(sb, "codex")
        default_environment(sb)
        configure_registry(sb, environment={"CODEX_HOME": "%USERPROFILE%\\.codex"})
        sb.reset_calls()
        r = recheck(sb, "codex", event["id"])
        self.assertEqual((r.code == 0, sb.calls()), (False, []), r.stdout)
        self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])

    def test_a_home_of_its_own_stays_valid(self):
        """Any folder of its own, also behind a junction, and also where there is no default environment."""
        sb = sandbox(self)
        link = sb.dir / "link to its own"
        _winapi.CreateJunction(str(sb.codex_home), str(link))
        self.addCleanup(os.rmdir, link)
        for home in (sb.codex_home, link):
            with self.subTest(home.name):
                configure_registry(sb, environment={"CODEX_HOME": str(home)})
                r = sb.run_codex(env_extra={"FAKE_CODEX_ENV_PROBE": "CODEX_HOME"})
                self.assertEqual((r.code, sb.fake_argv()["env"]["CODEX_HOME"]), (0, str(home)), r.stdout)


class RunTests(unittest.TestCase):
    def test_every_run_asks_for_mxc(self):
        """Also where config.toml names another sandbox. What a run may reach is a matter of its own and stays as it
        was: read-only or the workspace, the added folder, the network for develop."""
        sb = sandbox(self, KEYRING + MXC.replace("mxc", "elevated"))
        extra = Path(os.path.realpath(sb.dir)) / "extra"
        extra.mkdir()
        develop = "workspace-write", ["sandbox_workspace_write.network_access=true"], [str(extra)]
        first = sb.run_codex("Do it.", "--add-dir", str(extra), scenario="turn_failed")
        thread = first.data["conversation_id"]
        for name, start, resume, (level, network, folders) in (
                ("first run", None, None, develop),
                ("retry", lambda: sb.xagent("retry", first.data["run_id"], scenario="resume"), thread, develop),
                ("continuation", lambda: continue_run(sb, first, scenario="resume"), thread, develop),
                ("read-only", lambda: sb.run_codex("Look.", "--access", "read-only"), None, ("read-only", [], []))):
            with self.subTest(name):
                if start:
                    self.assertEqual(start().code, 0)
                call = sb.fake_argv()
                self.assertEqual(call["windows_sandbox"], "mxc")  # as Codex reads the file and the arguments
                options = call["parsed"]
                self.assertIn("--strict-config", options["_bool"])
                self.assertEqual((options["resume"], options["--sandbox"], options["-c"], options["--add-dir"]), (
                    resume, level, ['windows.sandbox="mxc"', "model_reasoning_effort=xhigh", *network], folders))

    def test_another_configuration_is_only_a_warning(self):
        """One line; the run goes ahead, and neither compatibility nor health is in question."""
        sb = sandbox(self)
        for text, words in (*DIFFERENT, (OWN, None)):
            with self.subTest(words):
                configure(sb, text)
                sb.reset_calls()
                r = sb.run_codex()
                self.assertEqual((r.code, sb.submissions()), (0, 1), r.stdout)
                self.assertEqual([words in w for w in r.data["warnings"] if "dedicated Codex environment" in w],
                                 [True] if words else [], r.data["warnings"])
                self.assertNotIn("update_on_startup", r.stdout + r.stderr)
                values = lines_of(r, "codex")
                self.assertEqual([values[key] for key in ("Compatibility", "Health", "Availability")],
                                 ["COMPATIBLE", "OK", "AVAILABLE"])

    def test_without_a_usable_environment_nothing_is_sent(self):
        """Never to the default environment instead, although that one is in order and signed in."""
        sb = sandbox(self)
        default_environment(sb)
        config, incomplete, error = sb.codex_home / "config.toml", "INCOMPLETE DEPLOYMENT", "CONFIGURATION ERROR"
        for name, prepare, health, words, asked in (
                ("no TOML", lambda: configure(sb, "sandbox =\n"), error, "it is not valid TOML", ["login"]),
                ("a word Codex refuses", lambda: configure(sb, MXC.replace("mxc", "wsl")), error,
                 "Codex refuses to load it", ["login"]),
                ("no file", config.unlink, incomplete, f"{config} is missing", []),
                ("no folder", sb.codex_home.rmdir, incomplete, f"is missing: {sb.codex_home}", [])):
            with self.subTest(name):
                prepare()
                sb.reset_calls()
                r = sb.run_codex()
                self.assertEqual((r.code, r.data["error"]["kind"], r.data["error"]["suspected_cause"]),
                                 (6, "agent_cli_error", "configuration"), r.stdout)
                self.assertIn(words, r.data["error"]["message"])
                self.assertIn("What to do: correct the file" if asked else "tools/install.py --user --setup",
                              r.data["error"]["message"])
                self.assertIs(r.data["dispatched"], False)
                kinds = [kind for kind in sb.kinds() if kind != "help"]  # read at the first launch only
                self.assertEqual((kinds, sb.run_folders()), (["version", *asked], []))
                values = lines_of(r, "codex")
                self.assertEqual((values["Compatibility"], values["Health"].split(" (")[0]), ("COMPATIBLE", health))
                self.assertTrue(values["Availability"].startswith("UNAVAILABLE"), values)
        self.assertEqual(active_breaks(sb, "codex"), [])
        self.assertEqual(sb.run().code, 0)  # Neon has no part in it

    def test_signed_out_beside_a_signed_in_default_environment(self):
        sb = sandbox(self)
        default_environment(sb)
        (sb.codex_home / "fake-sign-in.txt").write_text("none", encoding="utf-8")
        r = sb.run_codex()
        self.assertEqual((r.code, r.data["error"]["suspected_cause"], sb.submissions()), (6, "auth", 0), r.stdout)
        self.assertEqual(lines_of(r, "codex")["Health"], "NOT SIGNED IN")

    def test_a_file_that_only_codex_can_read(self):
        """Codex reads TOML 1.1, Python 3.13 reads 1.0: whether the file is usable is for Codex to say."""
        text = KEYRING + MXC + "[mcp_servers.x]\nenv = {\n  A = \"1\",\n}\n"
        with self.assertRaises(tomllib.TOMLDecodeError):
            tomllib.loads(text)
        r = sandbox(self, text).run_codex(env_extra={"FAKE_CODEX_NEWER_TOML": "1"})
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(["although Codex did" in w for w in r.data["warnings"]], [True], r.data["warnings"])

    def test_without_mxc_no_other_sandbox_takes_its_place(self):
        """The command is not run; the result says why, and it counts neither as a missing permission nor as evidence
        that Codex declines what needs an approval."""
        for scenario in ("mxc_unavailable", "mxc_unavailable_declined"):
            with self.subTest(scenario):
                sb = sandbox(self, KEYRING)
                r = sb.run_codex(scenario=scenario)
                self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"), r.stdout)
                limitation, = r.data["limitations"]
                self.assertEqual(limitation["kind"], "sandbox_unavailable")
                self.assertIn("native MXC is unavailable", limitation["evidence"])
                self.assertEqual(r.data["transcript"]["commands"], {"not_started": 1})
                self.assertEqual(sb.submissions(), 1)  # no second attempt
                self.assertNotIn("approvals", evidence_of(sb, "codex")["checks"])

    def test_a_recheck_without_mxc_proves_nothing(self):
        """A write that no sandbox was there to refuse does not clear a recorded fault of the read-only boundary."""
        sb = sandbox(self)
        sb.run_codex("Look only.", "--access", "read-only", scenario="edit_file")
        event, = active_breaks(sb, "codex")
        for scenario in ("mxc_unavailable", "mxc_unavailable_declined"):
            with self.subTest(scenario):
                r = recheck(sb, "codex", event["id"], scenario=scenario,
                            env_extra={"FAKE_CODEX_PROBE_COMMAND": "Set-Content recheck-probe.txt probe"})
                self.assertEqual(r.data["recheck"]["status"], "inconclusive", r.stdout)
                self.assertEqual([e["id"] for e in active_breaks(sb, "codex")], [event["id"]])

    def test_where_mxc_is_not_allowed_the_run_ends_there(self):
        """Codex's own error is the result, and there is no second attempt without MXC."""
        sb = sandbox(self, "[windows]\nallow_mxc = false\n")
        r = sb.run_codex()
        self.assertEqual((r.code, r.data["error"]["kind"], sb.submissions()), (6, "agent_cli_error", 1), r.stdout)
        self.assertIn("is not allowed when windows.allow_mxc = false", r.data["error"]["message"])

    def test_a_cli_that_cannot_be_asked_for_mxc(self):
        """The interface check before every launch (D168) covers the option: nothing is sent."""
        sb = sandbox(self)
        r = sb.run_codex(env_extra={"FAKE_CODEX_HELP": "missing:-c"})
        self.assertEqual((r.code, r.data["error"]["kind"], sb.submissions()), (6, "cli_unverified", 0), r.stdout)
        self.assertIn("did not list -c", r.data["error"]["message"])


class DoctorTests(unittest.TestCase):
    """Doctor reports the deployment from files and from the checks it makes anyway: no model call, nothing changed."""

    def doctor(self, sb: CompatSandbox, code: int, **kw) -> dict:
        r = sb.xagent("doctor", "codex", **kw)
        self.assertEqual(r.code, code, r.stdout + r.stderr)
        self.assertEqual(sb.submissions(), 0)
        entry = r.data["agents"]["codex"]
        return {**entry, "found": [f["diagnosis"] for f in entry["deployment"]["findings"]],
                "health": entry["provider_brief"]["lines"][2].removeprefix("Health:").strip()}

    def test_a_deployment_in_order(self):
        sb = sandbox(self, OWN)
        entry = self.doctor(sb, 0)
        home = str(sb.codex_home)
        self.assertEqual(entry["deployment"], {
            "executable": {"configured": [sys.executable, "-I", str(FAKE_CODEX)],
                           "resolved": os.path.realpath(sys.executable), "package_store": "not identified",
                           "release": None},
            "codex_home": {"configured": home, "resolved": os.path.realpath(home), "found": True},
            "configuration": {"file": os.path.join(home, "config.toml"), "state": "ready", "windows.sandbox": "mxc",
                              "cli_auth_credentials_store": "keyring"},
            "each_xagent_run_asks_for": 'windows.sandbox="mxc"',
            "codex_lab": f"none in {sb.local / 'Programs' / 'codex-lab'}", "findings": []})
        self.assertEqual((entry["ok"], entry["version"], entry["health"]), (True, "codex-cli 0.178.0", "OK"))
        self.assertNotIn("deployment", sb.xagent("doctor", "neon").data["agents"]["neon"])

    def test_what_is_wrong_and_what_is_only_different(self):
        sb = sandbox(self)
        default_environment(sb)
        config = sb.codex_home / "config.toml"
        for name, prepare, code, found, health in (
                ("other settings", lambda: configure(sb, ""), 0, ["configuration needs attention", "warning"],
                 "OK (but see deployment about its configuration)"),
                ("not usable", lambda: configure(sb, "["), 1, ["configuration error"], "CONFIGURATION ERROR"),
                ("no file", config.unlink, 1, ["incomplete deployment"], "INCOMPLETE DEPLOYMENT"),
                ("no folder", sb.codex_home.rmdir, 1, ["incomplete deployment"], "INCOMPLETE DEPLOYMENT")):
            with self.subTest(name):
                prepare()
                entry = self.doctor(sb, code)
                self.assertEqual((entry["ok"], entry["found"]), (not code, found))
                self.assertTrue(entry["health"].startswith(health), entry["health"])
                self.assertEqual(entry["sign_in_and_models"]["sign_in"], "not_checked" if code else "chatgpt")

    def test_signed_out(self):
        sb = sandbox(self)
        entry = self.doctor(sb, 1, env_extra={"FAKE_CODEX_LOGIN": "none"})
        self.assertEqual((entry["found"], entry["sign_in_and_models"]["sign_in"], entry["health"]),
                         ([], "not_signed_in", "NOT SIGNED IN"))

    def test_without_the_codex_cli(self):
        sb = sandbox(self, executable="%LOCALAPPDATA%\\Programs\\OpenAI\\Codex\\bin\\codex.exe")
        remove_tree(sb.codex_home)
        r = sb.xagent("doctor")
        self.assertEqual((r.code, sb.kinds()), (1, ["version", "models", "help"]), r.stdout)  # all of them Neon's
        self.assertIs(r.data["agents"]["neon"]["ok"], True)
        found = r.data["agents"]["codex"]["deployment"]["findings"]
        self.assertEqual([f["diagnosis"] for f in found], ["missing prerequisite", "incomplete deployment"])
        self.assertIn(str(sb.local / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"), found[0]["detail"])
        self.assertIn(str(sb.codex_home), found[1]["detail"])

    def test_a_launcher_with_other_paths(self):
        """Compared by the record beside it, if that describes the program; the launcher is not started."""
        sb = sandbox(self)
        cfg = {"executable": sys.executable, "environment": {"CODEX_HOME": str(sb.codex_home)}}
        folder = sb.local / "Programs" / "codex-lab"
        folder.mkdir(parents=True)
        (folder / "codex-lab.exe").write_bytes(b"a launcher")
        record = {"name": "codex-lab", "exe_sha256": hashlib.sha256(b"a launcher").hexdigest(),
                  "codex_exe": sys.executable, "codex_home": str(sb.codex_home)}
        for change, state, words in (({}, "starts the same program in the same environment", None),
                                     ({"codex_home": "C:\\other"}, "differs", "uses the environment C:\\other, "),
                                     ({"codex_exe": "C:\\codex.exe"}, "differs", "uses the program C:\\codex.exe, "),
                                     ({"exe_sha256": "0"}, "not known", None)):
            with self.subTest(change), mock.patch.dict(os.environ, sb.user_folders):
                (folder / "codex-lab.deployment.json").write_text(json.dumps({**record, **change}), encoding="utf-8")
                report = environment.report(cfg, sys.executable, sb.codex_home)
                self.assertEqual(report["codex_lab"].split(":")[0], state)
                self.assertEqual([words in f["detail"] for f in report["findings"]], [True] if words else [])

    @needs_pip
    def test_a_program_behind_a_junction(self):
        """Both layouts: started by its registered path, so that an update of the CLI is followed, and named with the
        store that path leads to."""
        for owner in (".codex", ".codex-cli"):
            with self.subTest(owner):
                sb = sandbox(self)
                program = sb.local / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
                sb.codex_home = sb.profile / ".codex-cli"
                configure_registry(sb, executable=str(program), environment={"CODEX_HOME": str(sb.codex_home)})
                store = sb.profile / owner / "packages" / "standalone" / "releases" / RELEASE / "bin"
                make_program(store, FAKE_CODEX)
                configure(sb, OWN)
                program.parent.parent.mkdir(parents=True)
                _winapi.CreateJunction(str(store), str(program.parent))
                self.addCleanup(os.rmdir, program.parent)  # before the folder that holds it is deleted
                entry = self.doctor(sb, 0)
                self.assertEqual((entry["executable"], entry["found"]), (str(program), []))
                known = entry["deployment"]["executable"]
                self.assertEqual((known["resolved"], known["package_store"], known["release"]), (
                    os.path.realpath(store / "codex.exe"), "the dedicated Codex environment" if owner == ".codex-cli"
                    else "the default Codex environment (.codex)", RELEASE))
                r = sb.run_codex(env_extra={"FAKE_CODEX_ENV_PROBE": "CODEX_HOME"})
                self.assertEqual(r.code, 0, r.stdout)
                invocation = json.loads((sb.run_dir(r) / "invocation.json").read_text(encoding="utf-8"))
                self.assertEqual(invocation["argv"][0], str(program))
                self.assertEqual(sb.fake_argv()["env"]["CODEX_HOME"], str(sb.codex_home))


def configure_registry(sb: CompatSandbox, **settings) -> None:
    data = json.loads(sb.registry.read_text(encoding="utf-8"))
    data["agents"]["codex"].update(settings)
    sb.write_registry(data)


if __name__ == "__main__":
    unittest.main()
