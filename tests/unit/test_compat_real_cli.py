"""Regressions for the findings of Stage B3, the real CLI interface validation of xagent 0.12.0 (D171).

1. The help of the real agy (1.6.1 and 1.6.2: Go's `Usage of agy.exe:` on stderr, the options directly
   below it, "Available subcommands:") was not read, so every Neon launch was held. The help is read from
   what declares an option, not from the exact layout: cosmetic variations of the same interface read
   alike, and the safeguards against a false compatibility stay (an option named only in prose, an
   example or a removal notice is not declared; another program's help is not this command's).
2. doctor read the version and the health checks before its first identity reading, so a build that
   changed in between was credited with the old build's observations. Every observation doctor
   attributes to a build now lies between two readings; a change repeats the checks once, and a further
   change gives an inconclusive result that records nothing.

The help texts are in tests/fixtures/real-cli/ (no personal or machine-specific data). Codex's are recorded.
agy's is synthetic: names, values and layout as observed in B3, descriptions of our own (D216).
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from tests.compat_support import CODEX_MATCHING_CATALOG, CompatSandbox, lines_of
from tests.helpers import FAKE_AGY, REAL_REGISTRY, ROOT, import_lib

compat = import_lib("compat")
drivers = import_lib("drivers")

FIXTURES = ROOT / "tests" / "fixtures" / "real-cli"
AGY_HELP = (FIXTURES / "agy-1.6.2-help-synthetic.txt").read_text(encoding="utf-8")
CODEX_EXEC_HELP = (FIXTURES / "codex-0.178.0-exec-help.txt").read_text(encoding="utf-8")
CODEX_RESUME_HELP = (FIXTURES / "codex-0.178.0-exec-resume-help.txt").read_text(encoding="utf-8")
REGISTRY = json.loads(REAL_REGISTRY.read_text(encoding="utf-8"))


def launch_needs(agent: str) -> tuple[object, dict[str, dict[str, dict]]]:
    """The registry's paths and features of an agent, each with what it needs from each help scope."""
    cfg = REGISTRY["agents"][agent]
    driver = drivers.DRIVERS[cfg["driver"]]
    exe = ["agent.exe"]
    launches = {**compat.standard_paths(driver, cfg, exe), **compat.feature_launches(driver, cfg, exe)}
    return driver, {name: driver.help_scopes(launch.args) for name, launch in launches.items()}


def problems(agent: str, helps: dict[str, str]) -> dict[str, list[str]]:
    """For every path and feature, why the given help texts (by scope) do not establish its needs."""
    driver, needs = launch_needs(agent)
    listings = {scope: compat.read_help(driver, scope, 0, text, None) for scope, text in helps.items()}
    out = {}
    for name, scopes in needs.items():
        found = [compat.help_problem(listings.get(scope), needed, scope) for scope, needed in scopes.items()]
        out[name] = [p for p in found if p]
    return out


def all_clear(result: dict[str, list[str]]) -> bool:
    return all(not p for p in result.values())


# -- the agy help, its parts, for the variations ---------------------------------------------------------

AGY_LINES = AGY_HELP.splitlines()
AGY_HEADER = AGY_LINES[0]
AGY_OPTIONS = [line for line in AGY_LINES if line.strip().startswith("-")]
AGY_SUBCOMMANDS = AGY_LINES[AGY_LINES.index("Available subcommands:") + 1:]


def agy_help(header: str = AGY_HEADER, options: list[str] | None = None, middle: str = "",
             commands_heading: str = "Available subcommands:", tail: str = "") -> str:
    options = AGY_OPTIONS if options is None else options
    return "\n".join([header, *([middle] if middle else []), *options, "", commands_heading,
                      *AGY_SUBCOMMANDS, *([tail] if tail else [])]) + "\n"


def split_option(line: str) -> tuple[str, str]:
    declaration, _, description = line.strip().partition("  ")
    return declaration, description.strip()


def without(name: str) -> list[str]:
    return [line for line in AGY_OPTIONS if split_option(line)[0] != name]


class HelpTextTests(unittest.TestCase):
    def test_the_agy_help_establishes_every_path(self):
        driver, _ = launch_needs("neon")
        listing = compat.read_help(driver, "", 0, AGY_HELP, None)
        self.assertEqual(listing["result"], "listed", listing)
        self.assertEqual(len(listing["listed"]), 32)
        self.assertIn("models", listing["commands"])
        self.assertTrue(all_clear(problems("neon", {"": AGY_HELP})), problems("neon", {"": AGY_HELP}))

    def test_the_recorded_codex_help_establishes_every_path(self):
        helps = {"exec": CODEX_EXEC_HELP, "exec resume": CODEX_RESUME_HELP}
        self.assertTrue(all_clear(problems("codex", helps)), problems("codex", helps))
        driver, _ = launch_needs("codex")
        listing = compat.read_help(driver, "exec", 0, CODEX_EXEC_HELP, None)
        self.assertEqual(set(listing["commands"]), {"resume", "fork", "review", "help"})

    def test_the_fake_agy_prints_the_same_help_on_stderr(self):
        r = subprocess.run([sys.executable, "-I", str(FAKE_AGY), "--help"], capture_output=True, timeout=60,
                           env={k: v for k, v in __import__("os").environ.items() if not k.startswith("FAKE_")})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, b"")
        self.assertEqual(r.stderr.decode("utf-8").replace("\r\n", "\n"), AGY_HELP)


class CosmeticVariationTests(unittest.TestCase):
    """The same interface in other presentations: each reads as the observed one does."""

    def variations(self) -> dict[str, str]:
        tabbed = ["\t" + re.sub(r"\s{2,}", " ", line.strip(), count=1) for line in AGY_OPTIONS]
        next_line = []
        for line in AGY_OPTIONS:
            declaration, description = split_option(line)
            next_line += ["  " + declaration, "        " + description]
        styles = {"--print": "  -P, --print <PROMPT>         Answer one prompt, write the reply, and exit",
                  "--model": "  --model=MODEL                Which model answers in this session",
                  "--mode": "  --mode {accept-edits,auto,plan}  How freely the agent may act",
                  "--settings": "  --settings JSON              Overrides for one run",
                  "--add-dir": "  --add-dir <DIR>...           One more folder for the agent to work in"}
        styled = [styles.get(split_option(line)[0], line) for line in AGY_OPTIONS]
        return {
            "as observed": AGY_HELP,
            "a cobra-like layout with other headings": agy_help("Usage:\n  agy [flags]\n\nFlags:",
                                                                commands_heading="Commands:"),
            "blank lines and a heading after the usage header": agy_help(middle="\nOptions:\n",
                                                                         options=[f"{o}\n" for o in AGY_OPTIONS]),
            "tabs and one space before each description": agy_help(options=tabbed),
            "the options in reverse order": agy_help(options=AGY_OPTIONS[::-1]),
            "descriptions on the next line": agy_help(options=next_line),
            "other declaration styles": agy_help(options=styled),
            "the program named by its full path": agy_help("Usage of C:\\Program Files\\Antigravity CLI\\agy.exe:"),
            "upper-case headings": agy_help("USAGE OF agy.exe:", commands_heading="AVAILABLE SUBCOMMANDS:"),
        }

    def test_cosmetic_variations_of_the_agy_help_read_alike(self):
        driver, _ = launch_needs("neon")
        for name, text in self.variations().items():
            with self.subTest(name):
                result = problems("neon", {"": text})
                self.assertTrue(all_clear(result), result)
                listing = compat.read_help(driver, "", 0, text, None)
                self.assertIn("models", listing.get("commands", []), listing.get("detail"))

    def test_cosmetic_variations_of_the_codex_help_read_alike(self):
        exec_help = (CODEX_EXEC_HELP.replace("\nCommands:\n", "\nSubcommands available:\n")
                     .replace("\nOptions:\n", "\nFLAGS:\n\n"))
        lines = exec_help.splitlines()
        start = lines.index("FLAGS:") + 2
        blocks, block = [], []
        for line in lines[start:]:
            if line.startswith("  -") and block:
                blocks.append(block)
                block = []
            block.append(line)
        blocks.append(block)
        reordered = "\n".join(lines[:start] + [line for b in blocks[::-1] for line in b]) + "\n"
        helps = {"exec": reordered, "exec resume": CODEX_RESUME_HELP.replace("\nOptions:\n", "\nFlags:\n")}
        self.assertTrue(all_clear(problems("codex", helps)), problems("codex", helps))


class FalseCompatibilityTests(unittest.TestCase):
    """What must still hold a launch: a reading that cannot establish an option never passes it."""

    def test_an_option_named_only_in_another_options_description_is_not_declared(self):
        result = problems("neon", {"": agy_help(options=without("--conversation"))})
        self.assertEqual(result["start/develop"], [])
        self.assertTrue(any("--conversation" in p for p in result["resume/develop"]), result)
        self.assertIn("--conversation", agy_help(options=without("--conversation")))   # still named (-r, --resume)

    def test_another_programs_help_is_not_this_commands(self):
        driver, _ = launch_needs("neon")
        for header in ("Usage of agy-updater.exe:", "Usage of antigravity-helper.exe:", "Usage of node.exe:"):
            with self.subTest(header):
                listing = compat.read_help(driver, "", 0, agy_help(header), None)
                self.assertEqual(listing["result"], "unrecognised", listing)
        codex, _ = launch_needs("codex")
        go_style = "Usage of codex.exe:\n" + "\n".join(l for l in CODEX_EXEC_HELP.splitlines() if l.startswith("  -"))
        self.assertEqual(compat.read_help(codex, "exec", 0, go_style, None)["result"], "unrecognised")

    def test_help_without_a_usage_line_or_without_options_is_not_a_listing(self):
        driver, _ = launch_needs("neon")
        no_usage = "\n".join(AGY_OPTIONS) + "\n"
        self.assertEqual(compat.read_help(driver, "", 0, no_usage, None)["result"], "unrecognised")
        usage_only = AGY_HEADER + "\n\nAvailable subcommands:\n" + "\n".join(AGY_SUBCOMMANDS) + "\n"
        listing = compat.read_help(driver, "", 0, usage_only, None)
        self.assertEqual(listing["result"], "unrecognised", listing)
        self.assertIn("listed no options", listing["detail"])

    def test_an_incomplete_listing_holds_what_it_does_not_establish(self):
        truncated = agy_help(options=AGY_OPTIONS[:10])   # cut off after --effort
        result = problems("neon", {"": truncated})
        self.assertTrue(all(result.values()), result)

    def test_a_removal_notice_or_an_example_does_not_declare_an_option(self):
        notice = [("  --print-timeout                 Removed in 2.0: use --timeout instead"
                   if split_option(line)[0] == "--print-timeout" else line) for line in AGY_OPTIONS]
        result = problems("neon", {"": agy_help(options=notice)})
        self.assertTrue(all(any("--print-timeout" in p for p in v) for v in result.values()), result)
        under_removed = agy_help(options=without("--sandbox"),
                                 tail="\nRemoved flags:\n  --sandbox                       Use --settings instead")
        result = problems("neon", {"": under_removed})
        self.assertTrue(any("--sandbox" in p for p in result["start/develop"]), result)
        example = agy_help(options=without("-p"),
                           tail='\nExamples:\n  -p "hello" --model gemini-4-neon-high   Print one reply')
        result = problems("neon", {"": example})
        self.assertTrue(all(any("-p" in p for p in v) for v in result.values()), result)


def option_line(name: str) -> str:
    return next(line for line in AGY_OPTIONS if split_option(line)[0] == name)


class IndentedSectionTests(unittest.TestCase):
    """The independent B3 review: a "Removed flags:" or "Examples:" heading indented by two spaces or a tab
    left the options under it declared, so a removed option passed. Such a heading now closes its section
    however it is indented, and indented lines that belong to the options keep their meaning."""

    PATHS = ("start/develop", "start/read-only", "resume/develop", "resume/read-only", "additional directories")

    def test_an_indented_removed_or_examples_heading_closes_its_section(self):
        for indent in ("", "  ", "\t"):
            cases = {
                "--sandbox": (agy_help(options=without("--sandbox"),
                                       tail=f"\n{indent}Removed flags:\n{option_line('--sandbox')}"), self.PATHS),
                "--conversation": (agy_help(options=without("--conversation"),
                                            tail=f"\n{indent}Removed flags:\n{option_line('--conversation')}"),
                                   ("resume/develop", "resume/read-only")),
                "-p": (agy_help(options=without("-p"), tail=f'\n{indent}Examples:\n  -p "hello" --model '
                                                            'gemini-4-neon-high   Print one reply'), self.PATHS),
            }
            for option, (text, held) in cases.items():
                with self.subTest(option=option, indent=repr(indent)):
                    result = problems("neon", {"": text})
                    for name, found in result.items():   # each path keeps its own decision
                        self.assertEqual(any(option in p for p in found), name in held, (name, result))

    def test_indented_lines_that_belong_to_the_options_keep_their_meaning(self):
        # A description set deeper than its option, even one that ends like an examples heading, hides
        # nothing after it: the next option is shallower than that line, so not under it.
        deeper_example = agy_help(options=[line + ("\n        For example:\n          --model gemini-4-neon-high"
                                                   if split_option(line)[0] == "--model" else "")
                                           for line in AGY_OPTIONS])
        awaited = []
        for line in AGY_OPTIONS:
            declared, description = split_option(line)
            awaited += ["  " + declared, "        " + ("Examples of models:" if declared == "--model" else description)]
        # An indented removed section ends at a sibling heading: the options after it are declared again.
        sibling = agy_help(options=without("--sandbox") + ["  Removed flags:", "  --legacy-mode   Gone in 1.6",
                                                            "  Flags:", option_line("--sandbox")])
        for name, text in {"a deeper 'For example:' description": deeper_example,
                           "an awaited description ending like a heading": agy_help(options=awaited),
                           "a removed section closed by a sibling heading": sibling}.items():
            with self.subTest(name):
                result = problems("neon", {"": text})
                self.assertTrue(all_clear(result), result)
        driver, _ = launch_needs("neon")
        listing = compat.read_help(driver, "", 0, sibling, None)
        self.assertNotIn("--legacy-mode", listing["listed"])


# -- doctor: one identity reading before, one after every observation it attributes to a build ------------


def vector(sb: CompatSandbox, agent: str) -> list[str]:
    return [sys.executable, "-I", str(sb.copies[agent])]


def recorded_builds(sb: CompatSandbox, agent: str) -> dict[str, list[str]]:
    root = sb.home / "compat" / agent / "builds"
    return ({p.name: sorted(f.name for f in p.iterdir()) for p in root.iterdir() if p.is_dir()}
            if root.is_dir() else {})


class DoctorIdentityTests(unittest.TestCase):
    def test_a_change_before_the_first_reading_now_repeats_the_checks(self):
        # B3: the build changed during the health checks, before doctor's first reading, and the new build
        # was credited with the old build's observations.
        sb = CompatSandbox(self, copy_fakes=True, codex=True, codex_overrides=dict(CODEX_MATCHING_CATALOG))
        sb.accept_policy()
        before = compat.identify(vector(sb, "codex"))
        env = {"FAKE_CODEX_MUTATE_FILE": str(sb.copies["codex"]), "FAKE_CODEX_MUTATE_ON": "login"}
        r = sb.xagent("doctor", "codex", env_extra=env)
        after = compat.identify(vector(sb, "codex"))
        self.assertNotEqual(before.key, after.key)
        self.assertEqual(sb.kinds().count("login"), 2, sb.kinds())   # the checks were made again
        self.assertEqual(list(recorded_builds(sb, "codex")), [after.key])
        evidence = json.loads((sb.home / "compat" / "codex" / "builds" / after.key / "evidence-0.178.0.json")
                              .read_text(encoding="utf-8"))
        self.assertEqual(evidence["checks"]["sign_in"]["result"], "pass")
        brief = r.data["agents"]["codex"]["provider_brief"]
        self.assertEqual(brief["identity"]["build"], after.short)
        self.assertEqual(lines_of(r, "codex")["Availability"], "AVAILABLE")
        self.assertTrue(any("changed" in w for w in r.data["agents"]["codex"].get("compatibility_warnings", [])))

    def test_mixed_observations_never_reach_the_brief(self):
        # The build changed during the help checks: before, nothing was recorded, but the brief still said
        # COMPATIBLE / AVAILABLE from the mixed observations.
        sb = CompatSandbox(self, copy_fakes=True)
        sb.accept_policy()
        env = {"FAKE_AGY_MUTATE_FILE": str(sb.copies["neon"]), "FAKE_AGY_MUTATE_ON": "help"}
        r = sb.xagent("doctor", "neon", env_extra=env)
        after = compat.identify(vector(sb, "neon"))
        self.assertEqual(sb.kinds().count("help"), 2, sb.kinds())
        self.assertEqual(sb.kinds().count("version"), 2, sb.kinds())
        self.assertEqual(r.data["agents"]["neon"]["provider_brief"]["identity"]["build"], after.short)
        self.assertEqual(list(recorded_builds(sb, "neon")), [after.key])

    def test_a_build_that_keeps_changing_gives_an_inconclusive_result(self):
        sb = CompatSandbox(self, copy_fakes=True)
        sb.accept_policy()
        broken = sb.run("Do it.", env_extra={"FAKE_AGY_REJECT_OPTION": "--print-timeout"})
        self.assertNotEqual(broken.code, 0, broken.stdout)
        breaks_file = sb.home / "compat" / "neon" / "breaks.jsonl"
        breaks_before = breaks_file.read_text(encoding="utf-8")
        builds_before = recorded_builds(sb, "neon")
        evidence_before = {b: [(sb.home / "compat" / "neon" / "builds" / b / f).read_text(encoding="utf-8")
                               for f in files] for b, files in builds_before.items()}
        env = {"FAKE_AGY_MUTATE_FILE": str(sb.copies["neon"]), "FAKE_AGY_MUTATE_ON": "version",
               "FAKE_AGY_MUTATE_TIMES": "-1"}
        r = sb.xagent("doctor", "neon", env_extra=env)
        lines = lines_of(r, "neon")
        self.assertTrue(lines["Compatibility"].startswith("CANNOT VERIFY"), lines)
        self.assertIn("changed", lines["Compatibility"])
        self.assertNotIn("INCOMPATIBLE", json.dumps(lines))
        self.assertFalse(lines["Availability"].startswith("AVAILABLE"), lines)
        self.assertEqual(lines["Validation coverage"], "0/6")
        entry = r.data["agents"]["neon"]
        self.assertFalse(any(p["ready"] for p in [*entry["paths"].values(), *entry["features"].values()]), entry)
        self.assertEqual(entry["provider_brief"]["diagnosis"]["category"], "identity")
        self.assertEqual(recorded_builds(sb, "neon"), builds_before)   # nothing new recorded for any build
        self.assertEqual({b: [(sb.home / "compat" / "neon" / "builds" / b / f).read_text(encoding="utf-8")
                              for f in files] for b, files in builds_before.items()}, evidence_before)
        self.assertEqual(breaks_file.read_text(encoding="utf-8"), breaks_before)   # the break is not cleared

    def test_only_a_real_change_counts_as_a_change(self):
        a = compat.Identity("strong", "p", "a" * 64, [{"path": "p", "size": 1, "mtime_ns": 1, "file_id": "1:1"}])
        b = compat.Identity("strong", "p", "b" * 64, [{"path": "p", "size": 1, "mtime_ns": 2, "file_id": "1:1"}])
        weak = compat.Identity("weak", "p", None, [{"path": "p", "size": 1, "mtime_ns": 1, "file_id": "1:1"}])
        missing = compat.Identity("missing", None, None, [], "gone")
        self.assertTrue(compat.changed_during(a, b))
        self.assertFalse(compat.changed_during(a, a))
        self.assertFalse(compat.changed_during(weak, weak))           # unreadable content, same file: no change
        self.assertFalse(compat.changed_during(missing, missing))     # no fingerprint at all: not a new build
        self.assertTrue(compat.changed_during(a, missing))            # the file went away during the check

    def test_a_weak_or_missing_fingerprint_is_reported_as_such_not_as_a_change(self):
        cfg = REGISTRY["agents"]["neon"]
        driver = drivers.DRIVERS["agy"]
        health = {"ok": True, "exit_code": 0, "default_model_listed": True}
        weak = compat.Identity("weak", "agy.exe", None, [{"path": "agy.exe", "size": 1, "mtime_ns": 1,
                                                          "file_id": "1:1"}], "the content could not be read")
        import tempfile
        for ident in (weak, compat.Identity("missing", None, None, [], "gone")):
            with self.subTest(ident.strength), tempfile.TemporaryDirectory(prefix="xagent-test-") as home, \
                    mock.patch.object(compat, "identify", return_value=ident), \
                    mock.patch.object(compat, "run_help", return_value=(0, AGY_HELP, None)):
                out = compat.doctor_assessment(Path(home), "neon", cfg, driver, ["agy.exe"], None, "1.6.2", health,
                                               {}, identity=ident)
                self.assertNotIn("build_changed", out)
                self.assertNotIn("changed", out["brief"]["compatibility"].get("reason") or "")
                self.assertFalse((Path(home) / "compat" / "neon" / "builds").exists())


if __name__ == "__main__":
    unittest.main()
