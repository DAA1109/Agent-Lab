"""Attribution 2 (xagent 0.8.0, the fix of H5): the shared, provider-neutral classification of
observed changes from the agents' structured evidence, in process and without agent CLIs.

H5 (DCGG LP pilot, 17 Dec 2026): a changed path counted as the agent's when its bare file name
appeared in the agent's evidence, so concurrent agents were credited with each other's
layout.json, study.js, README.md and NOTES.md, and Claude's NOTES.md with both.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

from tests.helpers import import_lib, remove_tree

attribution = import_lib("attribution")
governance = import_lib("governance")
pathmatch = import_lib("pathmatch")
Action = attribution.Action
WINDOWS = os.name == "nt"


def edit(path, outcome="succeeded", tool="write_file", ref="step 1"):
    return Action("file_edit", outcome, tool=tool, paths=[str(path)], ref=ref)


def command(text, outcome="succeeded", cwd=None, ref="item_1"):
    return Action("command", outcome, tool="run_command", command=text, cwd=cwd, ref=ref)


class Workspace:
    """A temporary folder standing for a repository top with a workspace inside it."""

    def __init__(self, testcase, workspace="pilot/prototype/app") -> None:
        self.top = Path(tempfile.mkdtemp(prefix="xagent-attr-"))
        testcase.addCleanup(remove_tree, self.top)
        self.ws = self.top / workspace
        self.ws.mkdir(parents=True)

    def evidence(self, actions, complete=True, files="", commands="", roots=None):
        return attribution.RunEvidence(actions=actions, complete=complete, workspace=str(self.ws),
                                       roots=roots or [str(self.ws)], report_files=files, report_commands=commands)

    def attribute(self, changed, actions, **kw):
        classes, record = attribution.attribute(changed, changed, str(self.top), self.evidence(actions, **kw))
        return classes, record


# The pilot's layout: workspace pilot/prototype/app, with tools, planning and review added.
APP = "pilot/prototype/app/variants"
FILES = ("layout.json", "study.js", "README.md")
PILOT_ASTRA = [f"{APP}/{v}/{n}" for v in ("a1-sunlit-atelier", "a2-city-observatory") for n in FILES]
PILOT_NEON = [f"{APP}/{v}/{n}" for v in ("n1-garden-conservatory", "n2-storybook-workshop") for n in FILES]
PILOT_CLAUDE = ["pilot/prototype/review/claude/NOTES.md", "pilot/prototype/tools/idle_check.py",
                "pilot/prototype/records/usage-ledger.md"]
PILOT_PNGS = [f"pilot/prototype/review/astra/snapshot-1/a1-sunlit-atelier/studies-day-{m}.png"
              for m in ("03.5s", "20.0s")]


class PilotReproductionTests(unittest.TestCase):
    """The H5 situations of the pilot, with the pilot's file layout."""

    APP, ASTRA, NEON, CLAUDE, PNGS = APP, PILOT_ASTRA, PILOT_NEON, PILOT_CLAUDE, PILOT_PNGS

    def setUp(self):
        self.w = Workspace(self)
        self.roots = [str(self.w.ws)] + [str(self.w.top / "pilot/prototype" / d) for d in ("tools", "planning", "review")]
        self.changed = sorted(self.ASTRA + self.NEON + self.CLAUDE + self.PNGS
                              + ["pilot/prototype/review/astra/NOTES.md", "pilot/prototype/review/neon/NOTES.md"])

    def test_codex_run_credits_only_its_own_files(self):
        """C4/C6: Codex's file_change paths are absolute Windows paths; Neon's and Claude's files share names."""
        acts = [edit(self.w.top / p, tool="file_change update", ref=f"item_{i}")
                for i, p in enumerate(self.ASTRA + ["pilot/prototype/review/astra/NOTES.md"])]
        # The pilot's copy script: the review folder named once, the file names built in a loop.
        acts.append(command("@'\nfrom pathlib import Path\nreview=Path('../review/astra/snapshot-1')\n"
                            "for sid in ['a1-sunlit-atelier']:\n    (review/sid).mkdir(parents=True)\n'@ | "
                            "& 'C:\\\\Users\\\\x\\\\python.exe' -B -I -"))
        acts.append(command("Get-Content -Encoding UTF8 ../review/claude/NOTES.md | Select-Object -First 42"))
        classes, record = self.w.attribute(self.changed, acts, roots=self.roots,
                                           files="- variants/a1-sunlit-atelier/study.js\n- NOTES.md\n- layout.json")
        self.assertEqual(sorted(record["agent_paths"]), sorted(self.ASTRA + ["pilot/prototype/review/astra/NOTES.md"]))
        self.assertEqual(sorted(record["possible_paths"]), sorted(self.PNGS))        # the folder its script named
        for p in self.NEON + self.CLAUDE + ["pilot/prototype/review/neon/NOTES.md"]:
            self.assertEqual(classes[p], "unattributed", p)
        self.assertEqual(record["files"][self.PNGS[0]]["evidence"][0]["match"], "directory")

    def test_neon_run_credits_only_its_own_files(self):
        """N3/N5/N7: agy's write_file and edit_file paths are absolute; Neon read Astra's study.js."""
        acts = [edit(self.w.top / p, tool="write_file", ref=f"step {i}")
                for i, p in enumerate(self.NEON + ["pilot/prototype/review/neon/NOTES.md"])]
        acts.append(command('& "C:\\Python313\\python.exe" -I layouts.py; & "C:\\Python313\\python.exe" -m unittest'))
        classes, record = self.w.attribute(self.changed, acts, roots=self.roots)
        self.assertEqual(sorted(record["agent_paths"]), sorted(self.NEON + ["pilot/prototype/review/neon/NOTES.md"]))
        self.assertEqual(record["possible_paths"], [])
        self.assertIn("pilot/prototype/review/claude/NOTES.md", record["other_paths"])
        self.assertIn(f"{self.APP}/a1-sunlit-atelier/layout.json", record["other_paths"])
        # its commands named no changed file: say so, since a script may still have changed some
        self.assertEqual(record["commands_naming_no_changed_file"]["count"], 1)

    def test_a_script_building_paths_from_parts(self):
        """C3/C6: Astra's scripts named the folder variants and the names of its own studies; Neon's
        studies in the same folder are not named by them."""
        script = ("@'\nfrom pathlib import Path\nfor sid in ['a1-sunlit-atelier', 'a2-city-observatory']:\n"
                  "    (Path('variants') / sid / 'layout.json').write_text('x')\n'@ | & python.exe -B -")
        classes, record = self.w.attribute(self.changed, [command(script)], roots=self.roots)
        self.assertEqual(sorted(record["possible_paths"]), sorted(self.ASTRA))
        for p in self.NEON:
            self.assertEqual(classes[p], "unattributed", p)
        self.assertEqual(record["files"][self.ASTRA[0]]["evidence"][0]["named"], "variants")
        # a command naming only the folder may have changed anything below it
        classes, record = self.w.attribute(self.changed, [command("python tools/rebuild.py variants")],
                                           roots=self.roots)
        self.assertEqual(sorted(record["possible_paths"]), sorted(self.ASTRA + self.NEON))

    def test_legacy_matching_would_have_credited_the_other_agents(self):
        """The defect itself: a bare-name match of the same evidence claims Astra's and Claude's files."""
        evidence = "\n".join(f"write_file {self.w.top / p}" for p in self.NEON + ["pilot/prototype/review/neon/NOTES.md"])

        def legacy(rel):  # the 0.7.0 rule (governance._mentions), for comparison only
            forms = {rel, rel.replace("/", "\\"), rel.rsplit("/", 1)[-1]}
            return any(f.lower() in evidence.lower() for f in forms)

        wrongly = [p for p in self.ASTRA + self.CLAUDE if legacy(p)]
        self.assertIn("pilot/prototype/review/claude/NOTES.md", wrongly)
        self.assertIn(f"{self.APP}/a1-sunlit-atelier/study.js", wrongly)
        _, record = self.w.attribute(self.changed, [edit(self.w.top / p) for p in self.NEON])
        self.assertFalse(set(wrongly) & set(record["agent_paths"] + record["possible_paths"]))


class EvidenceRuleTests(unittest.TestCase):
    def setUp(self):
        self.w = Workspace(self, workspace="ws")

    def test_identical_file_names_in_different_directories(self):
        changed = ["ws/a/README.md", "ws/b/README.md", "ws/README.md", "ws/c/__init__.py", "ws/d/__init__.py"]
        classes, record = self.w.attribute(changed, [edit(self.w.ws / "b" / "README.md"),
                                                     edit(self.w.ws / "d" / "__init__.py")])
        self.assertEqual(record["agent_paths"], ["ws/b/README.md", "ws/d/__init__.py"])
        self.assertEqual(record["other_paths"], ["ws/a/README.md", "ws/README.md", "ws/c/__init__.py"])

    def test_relative_paths_resolve_against_the_working_directory(self):
        changed = ["ws/out.txt", "ws/sub/out.txt", "ws/gen/data.csv"]
        acts = [command("python make.py > out.txt", cwd=str(self.w.ws / "sub")),   # sub/out.txt only
                command("cd gen; python build.py --out data.csv")]                  # after a cd
        classes, _ = self.w.attribute(changed, acts)
        self.assertEqual(classes, {"ws/out.txt": "unattributed", "ws/sub/out.txt": "possible",
                                   "ws/gen/data.csv": "possible"})

    def test_reads_mentions_and_prose_are_not_evidence(self):
        changed = ["ws/requirements.txt", "ws/notes.md", "ws/data.json"]
        acts = [command("Get-Content requirements.txt"), command("git diff -- data.json"),
                command("Get-Content data.json | python summarise.py"),    # the read part names it
                edit(self.w.ws / "notes.md")]
        classes, _ = self.w.attribute(changed, acts, commands="- git status\n- Get-Content requirements.txt")
        self.assertEqual(classes, {"ws/requirements.txt": "unattributed", "ws/notes.md": "agent",
                                   "ws/data.json": "unattributed"})

    def test_failed_and_declined_modifications_are_attempts(self):
        changed = ["ws/a.txt", "ws/b.txt", "ws/c.txt"]
        acts = [edit(self.w.ws / "a.txt", outcome="failed"), edit(self.w.ws / "b.txt", outcome="not_run"),
                command("python fix.py c.txt", outcome="not_run")]
        classes, record = self.w.attribute(changed, acts)
        self.assertEqual(set(classes.values()), {"unattributed"})
        self.assertEqual(record["files"]["ws/a.txt"]["attempts"][0]["outcome"], "failed")
        self.assertEqual(record["files"]["ws/c.txt"]["attempts"][0]["kind"], "command")
        # a command that ran but failed may still have written: weaker evidence
        classes, _ = self.w.attribute(changed, [command("python fix.py c.txt", outcome="failed")])
        self.assertEqual(classes["ws/c.txt"], "possible")

    def test_a_declined_git_command_is_not_evidence_of_a_commit(self):
        ev = self.w.evidence([command("git commit -m x", outcome="not_run")])
        events = [{"kind": "git", "detail": "HEAD moved", "paths": []}]
        limits, warnings = governance.attribute_events(events, {"tracked": False}, ev)
        self.assertEqual(limits, [])
        self.assertTrue(any("HEAD moved" in w for w in warnings))
        limits, _ = governance.attribute_events(events, {"tracked": False}, self.w.evidence([command("git commit -m x")]))
        self.assertEqual([l["attribution"] for l in limits], ["agent"])

    def test_unconfirmed_edits_and_unknown_tools_are_only_possible(self):
        changed = ["ws/a.txt", "ws/b.txt", "ws/c.txt"]
        acts = [edit(self.w.ws / "a.txt", outcome="unknown"),
                Action("tool", "succeeded", tool="rename_thing", paths=[str(self.w.ws / "b.txt")]),
                Action("record", "unknown", tool="step type RUN_COMMAND", command='{"content": "touch c.txt"}')]
        classes, _ = self.w.attribute(changed, acts)
        self.assertEqual(set(classes.values()), {"possible"})

    def test_folders_count_only_strictly_inside_the_given_directories(self):
        changed = ["ws/out/a.png", "ws/b.png", "other/c.png"]
        acts = [command("python render.py --out-dir out"), command("python clean.py ."),
                command("python sync.py .."), command("python copy.py ../other")]
        classes, record = self.w.attribute(changed, acts)
        self.assertEqual(classes["ws/out/a.png"], "possible")
        self.assertEqual(classes["ws/b.png"], "unattributed")      # the workspace itself names nothing
        # ../other is outside the workspace and the given directories: a folder there names nothing
        self.assertEqual(classes["other/c.png"], "unattributed")
        classes, _ = self.w.attribute(changed, acts, roots=[str(self.w.ws), str(self.w.top / "other")])
        self.assertEqual(classes["other/c.png"], "unattributed")    # naming a given directory itself is broad

    def test_wildcards(self):
        changed = ["ws/img/a.png", "ws/img/b.jpg", "ws/img/deep/c.png"]
        classes, _ = self.w.attribute(changed, [command("Remove-Item img/*.png")])
        self.assertEqual(classes, {"ws/img/a.png": "possible", "ws/img/b.jpg": "unattributed",
                                   "ws/img/deep/c.png": "unattributed"})

    def test_self_report_needs_a_path_not_a_bare_name(self):
        changed = ["ws/variants/n1/layout.json", "ws/variants/a1/layout.json", "ws/docs/x/NOTES.md",
                   "ws/docs/y/NOTES.md"]
        classes, record = self.w.attribute(changed, [], files="- layout.json\n- `NOTES.md`\n- none")
        self.assertEqual(set(classes.values()), {"unattributed"})
        classes, record = self.w.attribute(changed, [], files="- `variants/n1/layout.json` (new)\n- x/NOTES.md: notes")
        self.assertEqual(classes["ws/variants/n1/layout.json"], "possible")
        self.assertEqual(classes["ws/docs/x/NOTES.md"], "possible")       # a unique path suffix
        self.assertEqual(record["files"]["ws/docs/x/NOTES.md"]["evidence"][0]["match"], "suffix")
        classes, record = self.w.attribute(changed, [], files="- docs/NOTES.md\n- variants/layout.json")
        self.assertEqual(set(classes.values()), {"unattributed"})
        classes, record = self.w.attribute(changed, [], files="- `*/NOTES.md`\n- ws2/x/NOTES.md\n- a/b/NOTES.md")
        self.assertEqual(set(classes.values()), {"unattributed"})

    def test_notes_and_outcomes_in_a_report_are_mentions(self):
        changed = ["ws/variants/n1/study.js", "ws/variants/a1/study.js", "ws/a.py", "ws/b.py", "ws/tests/t.py"]
        files = ("- `variants/n1/study.js` (adapted from `variants/a1/study.js`)\n"
                 "- Updated: a.py, b.py")
        commands = ("- `python -m unittest -v` -> 2 errors in tests/t.py\n"
                    "- python fix.py variants/a1/study.js (exit 0)")
        classes, record = self.w.attribute(changed, [], files=files, commands=commands)
        self.assertEqual(classes, {"ws/variants/n1/study.js": "possible", "ws/variants/a1/study.js": "possible",
                                   "ws/a.py": "possible", "ws/b.py": "possible", "ws/tests/t.py": "unattributed"})
        # variants/a1/study.js: only the command names it, not the note of the Files changed line
        self.assertEqual([e["section"] for e in record["files"]["ws/variants/a1/study.js"]["evidence"]],
                         ["Commands run"])

    def test_ambiguous_report_entries_are_recorded(self):
        changed = ["ws/p/x/NOTES.md", "ws/q/x/NOTES.md"]
        classes, record = self.w.attribute(changed, [], files="- x/NOTES.md")
        self.assertEqual(set(classes.values()), {"unattributed"})
        self.assertEqual(sorted(record["ambiguous_report_entries"][0]["candidates"]), changed)

    def test_incomplete_evidence_makes_unexplained_changes_unknown(self):
        changed = ["ws/a.txt", "ws/b.txt"]
        classes, record = self.w.attribute(changed, [edit(self.w.ws / "a.txt")], complete=False)
        self.assertEqual(classes, {"ws/a.txt": "agent", "ws/b.txt": "unknown"})
        self.assertEqual(record["other_paths_attribution"], "unknown")
        # a reserved file without evidence is then a limitation, not a warning
        ev = self.w.evidence([], complete=False)
        changes = {"tracked": True, "repository": str(self.w.top), "changed_paths": ["ws/requirements.txt"]}
        events = [{"kind": "files", "detail": "reserved infrastructure files changed (dependencies)",
                   "paths": ["ws/requirements.txt"]}]
        limits, _ = governance.attribute_events(events, changes, ev)
        self.assertEqual([l["attribution"] for l in limits], ["unknown"])

    def test_infrastructure_change_named_only_by_a_command_is_a_possible_limitation(self):
        changes = {"tracked": True, "repository": str(self.w.top), "changed_paths": ["ws/requirements.txt"]}
        events = [{"kind": "files", "detail": "reserved infrastructure files changed (dependencies)",
                   "paths": ["ws/requirements.txt"]}]
        limits, warnings = governance.attribute_events(events, changes, self.w.evidence(
            [command("Add-Content requirements.txt 'numpy'")]))
        self.assertEqual([l["attribution"] for l in limits], ["possible"])
        self.assertIn("weaker evidence", limits[0]["detail"])
        limits, warnings = governance.attribute_events(events, dict(changes), self.w.evidence([]))
        self.assertEqual(limits, [])                                   # unattributed: visible as a warning
        self.assertTrue(any("requirements.txt" in w and "check before crediting" in w for w in warnings))


class PathFormTests(unittest.TestCase):
    def setUp(self):
        self.w = Workspace(self, workspace="Données de test/工作区 ws")

    def rel(self, *parts):
        return "/".join(["Données de test/工作区 ws", *parts])

    def test_spaces_and_unicode(self):
        changed = [self.rel("src", "ñandú file.py"), self.rel("out", "résumé.txt")]
        nfd = unicodedata.normalize("NFD", str(self.w.ws / "src" / "ñandú file.py"))
        acts = [edit(nfd), command('python tool.py --out "out/résumé.txt"')]
        classes, _ = self.w.attribute(changed, acts)
        self.assertEqual(classes, {changed[0]: "agent", changed[1]: "possible"})

    @unittest.skipUnless(WINDOWS, "case-insensitive comparison applies to Windows paths")
    def test_windows_forms(self):
        changed = [self.rel("src", "Main.py"), self.rel("out", "a.txt"), self.rel("out", "b.txt")]
        acts = [edit(str(self.w.ws / "SRC" / "main.PY").replace("\\", "/")),        # case and separators
                command("& 'C:\\\\Python313\\\\python.exe' x.py 'out\\\\a.txt'"),     # doubled backslashes
                command(f"python y.py file:///{(self.w.ws / 'out' / 'b.txt').as_posix().replace(' ', '%20')}")]
        classes, _ = self.w.attribute(changed, acts)
        self.assertEqual(classes, {changed[0]: "agent", changed[1]: "possible", changed[2]: "possible"})

    def test_environment_variables_and_home(self):
        self.assertEqual(pathmatch.clean("~/x.txt"), os.path.expanduser("~/x.txt"))
        os.environ["XAGENT_TEST_DIR"] = str(self.w.ws)
        try:
            k = pathmatch.resolve("$env:XAGENT_TEST_DIR/a.txt", "C:/elsewhere" if WINDOWS else "/elsewhere")
            self.assertEqual(k, pathmatch.key(str(self.w.ws / "a.txt")))
        finally:
            del os.environ["XAGENT_TEST_DIR"]

    def test_non_paths_are_ignored(self):
        for word in ("https://example.org/a.txt", "-Recurse", "", "   "):
            self.assertIsNone(pathmatch.clean(word), word)
        self.assertEqual(pathmatch.clean("-Path:out/a.txt"), "out/a.txt")


if __name__ == "__main__":
    unittest.main()
