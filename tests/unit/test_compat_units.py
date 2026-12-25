"""Units of the compatibility module (xagent 0.12.0, D168): executable identity, help parsing and the
local evidence store (private to XAGENT_HOME; resilient to corrupt entries and safe for concurrent runs)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import SCRIPTS, import_lib, remove_tree

compat = import_lib("compat")


class TempDirCase(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-compat-"))
        self.addCleanup(remove_tree, self.dir)

    def program(self, name: str = "tool.exe", content: bytes = b"build one") -> Path:
        path = self.dir / name
        path.write_bytes(content)
        return path


class IdentityTests(TempDirCase):
    def test_content_identity_is_strong_and_follows_the_content(self):
        prog = self.program()
        first = compat.identify([str(prog)])
        self.assertEqual(first.strength, "strong")
        stat = prog.stat()
        prog.write_bytes(b"build two")            # same size, same timestamps: only the content differs
        os.utime(prog, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        second = compat.identify([str(prog)])
        self.assertEqual(second.strength, "strong")
        self.assertNotEqual(first.key, second.key)

    def test_script_arguments_are_part_of_the_identity(self):
        script = self.program("fake.py", b"print(1)")
        exe = [sys.executable, "-I", str(script)]
        a = compat.identify(exe)
        script.write_bytes(b"print(2)")
        self.assertNotEqual(a.key, compat.identify(exe).key)

    def test_the_program_actually_used_is_resolved_through_a_junction(self):
        if os.name != "nt":
            self.skipTest("directory junctions are a Windows feature")
        real = self.dir / "real"
        real.mkdir()
        (real / "tool.exe").write_bytes(b"x")
        link = self.dir / "link"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(real)], capture_output=True)
        if made.returncode != 0:
            self.skipTest("could not create a junction here")
        via_link = compat.identify([str(link / "tool.exe")])
        direct = compat.identify([str(real / "tool.exe")])
        self.assertEqual(via_link.key, direct.key)
        # The program is the junction's target (compared in full form: the temporary folder may be given in
        # its short 8.3 form), not the link the registry or PATH named.
        self.assertEqual(os.path.normcase(via_link.program), os.path.normcase(os.path.realpath(real / "tool.exe")))
        self.assertNotIn(os.path.normcase(str(link)), os.path.normcase(via_link.program))

    def test_unreadable_content_gives_a_weak_identity_and_a_missing_file_none(self):
        prog = self.program()
        with mock.patch.object(compat, "_hash_file", side_effect=PermissionError("locked")):
            weak = compat.identify([str(prog)])
        self.assertEqual(weak.strength, "weak")
        self.assertIsNone(weak.key)
        self.assertIn("locked", weak.reason)
        missing = compat.identify([str(self.dir / "gone.exe")])
        self.assertEqual(missing.strength, "missing")


class HelpParsingTests(unittest.TestCase):
    CLAP = ("Run Codex non-interactively\n\nUsage: codex exec [OPTIONS] [PROMPT]\n       codex exec [OPTIONS] <COMMAND>\n\n"
            "Commands:\n  resume  Resume a session\n  help    Print help\n\nOptions:\n"
            "  -c, --config <key=value>\n          Override a value\n      --json\n          Print JSONL\n"
            "  -h, --help\n          Print help (see more with '--help')\n")
    COBRA = ("Antigravity CLI\n\nUsage:\n  agy [flags]\n  agy [command]\n\nAvailable Commands:\n  models  List\n\n"
             "Flags:\n  -p, --print string     Prompt\n      --sandbox          Sandbox\n")

    def test_clap_layout(self):
        parsed = compat.parse_help(self.CLAP)
        self.assertEqual(parsed["usage"], ["codex exec [OPTIONS] [PROMPT]", "codex exec [OPTIONS] <COMMAND>"])
        self.assertEqual(set(parsed["options"]), {"-c", "--config", "--json", "-h", "--help"})
        self.assertEqual(set(parsed["commands"]), {"resume", "help"})

    def test_cobra_layout(self):
        parsed = compat.parse_help(self.COBRA)
        self.assertEqual(parsed["usage"], ["agy [flags]", "agy [command]"])
        self.assertEqual(set(parsed["options"]), {"-p", "--print", "--sandbox"})
        self.assertEqual(parsed["commands"], ["models"])

    def test_prose_mentioning_options_is_not_a_listing(self):
        parsed = compat.parse_help("Usage: codex exec\n\nUse --json for events and --strict-config to fail.\n")
        self.assertEqual(parsed["options"], [])


class StoreTests(TempDirCase):
    def identity(self):
        return compat.identify([str(self.program())])

    def test_evidence_round_trip_is_private_to_the_build(self):
        ident = self.identity()
        store = compat.Store(self.dir / "home", "neon")
        store.update_evidence(ident, "1.0.0", lambda ev: ev["checks"].update(transcript={"result": "pass"}))
        evidence, warnings = store.load_evidence(ident, "1.0.0")
        self.assertEqual(evidence["checks"]["transcript"]["result"], "pass")
        self.assertEqual(warnings, [])
        other, _ = store.load_evidence(ident, "1.0.1")            # another version: nothing carried over
        self.assertEqual(other["checks"], {})

    def test_corrupt_evidence_is_set_aside_and_reported(self):
        ident = self.identity()
        store = compat.Store(self.dir / "home", "neon")
        store.update_evidence(ident, "1.0.0", lambda ev: ev["checks"].update(transcript={"result": "pass"}))
        path = store.evidence_path(ident, "1.0.0")
        path.write_text("{not json", encoding="utf-8")
        evidence, warnings = store.load_evidence(ident, "1.0.0")
        self.assertEqual(evidence["checks"], {})
        self.assertTrue(any("could not be read" in w for w in warnings), warnings)
        self.assertEqual(len(list(path.parent.glob(path.name + ".corrupt-*"))), 1)

    def test_a_corrupt_break_record_for_this_build_holds_it(self):
        ident = self.identity()
        store = compat.Store(self.dir / "home", "codex")
        store.add_break(ident, "0.1.0", requirement="option:--json", check="launch interface",
                        scope={"option": "--json"}, detail="refused", run_id="r1")
        with store.breaks_path.open("a", encoding="utf-8") as fh:
            fh.write('{"event": "break", "build": "' + ident.key + '", "id": "B-trunc\n')
        breaks, hold = store.active_breaks(ident, "0.1.0")
        self.assertEqual(len(breaks), 1)
        self.assertIsNotNone(hold)
        self.assertIn("breaks.jsonl", hold)
        # An unreadable line that names no build is reported but holds nothing.
        store2 = compat.Store(self.dir / "home2", "codex")
        store2.breaks_path.parent.mkdir(parents=True)
        store2.breaks_path.write_text("garbage\n", encoding="utf-8")
        breaks, hold = store2.active_breaks(ident, "0.1.0")
        self.assertEqual((breaks, hold), ([], None))
        self.assertTrue(store2.problems)

    def test_a_break_is_cleared_only_by_a_resolution_event(self):
        ident = self.identity()
        store = compat.Store(self.dir / "home", "codex")
        b = store.add_break(ident, "0.1.0", requirement="resume:thread_kept", check="resume",
                            scope={"operation": "resume"}, detail="new thread", run_id="r1")
        again = store.add_break(ident, "0.1.0", requirement="resume:thread_kept", check="resume",
                                scope={"operation": "resume"}, detail="new thread again", run_id="r2")
        self.assertEqual(again["id"], b["id"])                      # observed again: one break, not two
        self.assertEqual(len(store.active_breaks(ident, "0.1.0")[0]), 1)
        store.resolve_break(b["id"], basis="targeted recheck", run_ids=["r3", "r4"], approval="User: yes")
        self.assertEqual(store.active_breaks(ident, "0.1.0")[0], [])

    def test_concurrent_writers_lose_no_update(self):
        prog = self.program()
        home = self.dir / "home"
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from xagent_lib import compat; "
                "from pathlib import Path; ident = compat.identify([sys.argv[2]]); "
                "store = compat.Store(Path(sys.argv[3]), 'neon'); "
                "[store.update_evidence(ident, '1.0.0', lambda ev, n=n: ev['checks'].update({f'{sys.argv[4]}-{n}': {'result': 'pass'}})) for n in range(5)]")
        procs = [subprocess.Popen([sys.executable, "-I", "-B", "-c", code, str(SCRIPTS), str(prog), str(home), f"w{i}"])
                 for i in range(6)]
        for p in procs:
            self.assertEqual(p.wait(timeout=120), 0)
        evidence, warnings = compat.Store(home, "neon").load_evidence(compat.identify([str(prog)]), "1.0.0")
        self.assertEqual(len(evidence["checks"]), 30, warnings)

    def test_a_stale_lock_is_broken(self):
        ident = self.identity()
        store = compat.Store(self.dir / "home", "neon")
        store.lock_path.parent.mkdir(parents=True, exist_ok=True)
        store.lock_path.write_text("stale", encoding="utf-8")
        old = time.time() - compat.LOCK_STALE_S - 5
        os.utime(store.lock_path, (old, old))
        warnings = store.update_evidence(ident, "1.0.0", lambda ev: ev["checks"].update(x={"result": "pass"}))
        self.assertEqual(store.load_evidence(ident, "1.0.0")[0]["checks"]["x"]["result"], "pass")
        self.assertFalse(store.lock_path.exists())
        self.assertIsInstance(warnings, list)


class BriefTextTests(unittest.TestCase):
    def test_four_aligned_lines(self):
        lines = compat.brief_lines("COMPATIBLE", "2/8", "OK", "AVAILABLE")
        self.assertEqual(lines, ["Compatibility:         COMPATIBLE", "Validation coverage:   2/8",
                                 "Health:                OK", "Availability:          AVAILABLE"])
        self.assertEqual(compat.heading("Codex CLI", "0.179.0", ["0.178.0"]), "Codex CLI 0.179.0 | baseline 0.178.0")


if __name__ == "__main__":
    unittest.main()
