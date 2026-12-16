"""Regression tests for the package layout: isolation, portability, no bytecode files.

The adapter is an entry script plus the xagent_lib package. These tests make sure
that layout keeps the properties the single file had: code in the caller's
project cannot replace the adapter's modules, the skill folder works wherever it
is copied, and running it writes nothing into the skill folder.
"""

from __future__ import annotations

import hashlib
import shutil
import unittest
from pathlib import Path

from tests.helpers import ROOT, Sandbox

SKILL_SRC = ROOT / "src" / "external-agents"


class EntryIsolationTests(unittest.TestCase):
    def test_project_modules_cannot_shadow_the_adapter(self):
        """A caller's json.py or xagent_lib/ in the current directory is never imported."""
        sb = Sandbox(self)
        marker = sb.dir / "hijacked.txt"
        hijack = f"open({str(marker)!r}, 'w').write('imported')\nraise SystemExit(99)\n"
        (sb.ws / "json.py").write_text(hijack, encoding="utf-8")
        (sb.ws / "xagent_lib").mkdir()
        (sb.ws / "xagent_lib" / "__init__.py").write_text(hijack, encoding="utf-8")
        (sb.ws / "xagent_lib" / "cli.py").write_text(hijack, encoding="utf-8")
        r = sb.run("Do the task.", "--dry-run", cwd=sb.ws)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertTrue(r.data["dry_run"])
        self.assertFalse(marker.exists(), "a module from the current directory was imported")


class PortableSkillFolderTests(unittest.TestCase):
    def copy_skill(self, sb: Sandbox) -> Path:
        dest = sb.dir / "elsewhere" / "external-agents"
        shutil.copytree(SKILL_SRC, dest, ignore=shutil.ignore_patterns("__pycache__"))
        return dest

    def test_copied_skill_folder_uses_its_own_config(self):
        """The skill works from any folder and finds its registry and charter beside it."""
        sb = Sandbox(self)
        copy = self.copy_skill(sb)
        script = copy / "scripts" / "xagent.py"
        r = sb.xagent("agents", script=script, env_extra={"XAGENT_REGISTRY": ""})
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        # resolve(): the temporary folder may be given in 8.3 short form (e.g. DANIEL~1)
        self.assertEqual(Path(r.data["registry"]).resolve(),
                         (copy / "config" / "agents.json").resolve())
        # The copied charter is the one that is used (the test registry supplies the fake agent).
        charter = copy / "config" / "charter.md"
        charter.write_bytes(charter.read_bytes() + b"\nCopy-specific line.\n")
        expected = hashlib.sha256(charter.read_bytes()).hexdigest()[:16]
        r = sb.xagent("run", "neon", "--brief-file", str(sb.brief("x")), "--dry-run", script=script)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertEqual(r.data["charter"]["sha256"], expected)

    def test_running_writes_no_bytecode_into_the_skill_folder(self):
        sb = Sandbox(self)
        copy = self.copy_skill(sb)
        script = copy / "scripts" / "xagent.py"
        # The copy has its own charter, so its policy state is reviewed through the copy.
        r = sb.xagent("policy", "accept", "--review-note", "copied skill: consistency reviewed", script=script)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        r = sb.xagent("run", "neon", "--brief-file", str(sb.brief("x")), script=script)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        r = sb.xagent("list", script=script)
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        leftovers = [p for p in copy.rglob("*") if p.name == "__pycache__" or p.suffix == ".pyc"]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
