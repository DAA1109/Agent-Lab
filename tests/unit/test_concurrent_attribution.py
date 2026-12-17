"""Change attribution during concurrent work, end to end (xagent 0.8.0, the fix of H5).

The fake Codex and Antigravity CLIs follow step plans (scenario "plan") in one shared Git
workspace, while the test acts as Claude and changes files at the same time. Synchronisation
files outside the workspace order the steps, so every outcome is deterministic.

Also: the concurrency module (overlapping runs, combined records, legacy records) with
synthetic run records, and the `xagent changes` command.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import unittest
from pathlib import Path

from tests.helpers import XAGENT, Result, Sandbox, force_kill, import_lib, run_git, wait_until

concurrency = import_lib("concurrency")
attribution = import_lib("attribution")

PILOT_FILES = ["variants/a1/layout.json", "variants/a1/study.js", "variants/n1/layout.json",
               "variants/n1/study.js", "review/astra/NOTES.md", "review/neon/NOTES.md", "review/claude/NOTES.md"]


def att(r: Result, directory: int | None = None) -> dict:
    changes = r.data["workspace_changes"]
    if directory is not None:
        changes = changes["additional_dirs"][directory]
    return changes["attribution"]


def governance_limits(r: Result) -> list[dict]:
    return [l for l in r.data["limitations"] if l["kind"] == "governance"]


class Background:
    """An xagent run of the fake CLI with a step plan, started without waiting for it."""

    def __init__(self, testcase: unittest.TestCase, sb: Sandbox, agent: str, name: str, plan: dict, *extra: str):
        self.testcase, self.sb, self.name = testcase, sb, name
        self.started = sb.dir / f"{name}.started"
        plan_file = sb.dir / f"{name}.plan.json"
        plan_file.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        brief = sb.brief(f"Task {name}.", f"{name}.brief.md")
        env = sb.env("plan", {"FAKE_CODEX_PLAN": str(plan_file), "FAKE_AGY_PLAN": str(plan_file),
                              "FAKE_CODEX_STARTED_FILE": str(self.started),
                              "FAKE_AGY_STARTED_FILE": str(self.started),
                              "FAKE_CODEX_ARGV_OUT": str(sb.dir / f"{name}.argv.json"),
                              "FAKE_AGY_ARGV_OUT": str(sb.dir / f"{name}.argv.json")})
        self.proc = subprocess.Popen([sys.executable, "-I", str(XAGENT), "run", agent, "--brief-file", str(brief),
                                      *extra], cwd=sb.ws, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        testcase.addCleanup(self.stop)

    def stop(self) -> None:
        if self.proc.poll() is None:
            force_kill(self.proc.pid)
            self.proc.communicate(timeout=30)

    def wait_started(self) -> None:
        self.testcase.assertTrue(wait_until(self.started.exists, timeout=60), f"{self.name} did not start")

    def finish(self, timeout: float = 120) -> Result:
        out, err = self.proc.communicate(timeout=timeout)
        stdout = out.decode("utf-8")
        try:
            data = json.loads(stdout)
        except ValueError:
            data = None
        r = Result(self.proc.returncode, data, stdout, err.decode("utf-8", "replace"))
        self.testcase.assertIsNotNone(r.data, f"{self.name}: {r.stderr[-2000:]}")
        return r


def run_plan(testcase, sb: Sandbox, agent: str, name: str, plan: dict, *extra: str) -> Result:
    return Background(testcase, sb, agent, name, plan, *extra).finish()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ConcurrentAgentsTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self, codex=True)
        for rel in PILOT_FILES:
            write(self.sb.ws / rel, f"{rel} v1\n")
        run_git(self.sb.ws, "add", ".")
        run_git(self.sb.ws, "commit", "-q", "-m", "pilot layout")

    def flag(self, name: str) -> str:
        return str(self.sb.dir / f"{name}.flag")

    def test_claude_codex_and_neon_at_the_same_time(self):
        """The pilot's H5 situation: each agent edits its own layout.json, study.js and NOTES.md, reads
        the other's, and Claude edits its own NOTES.md, all in one window."""
        codex = Background(self, self.sb, "codex", "astra", {
            "steps": [{"op": "wait_for", "path": self.flag("go")}, {"op": "wait_for", "path": self.flag("neon_edited")},
                      {"op": "edit", "path": "variants/a1/layout.json"}, {"op": "edit", "path": "variants/a1/study.js"},
                      {"op": "edit", "path": "review/astra/NOTES.md"}, {"op": "read", "path": "review/claude/NOTES.md"},
                      {"op": "read", "path": "variants/n1/layout.json"}],
            "files_changed": "- layout.json\n- study.js\n- NOTES.md"})
        neon = Background(self, self.sb, "neon", "neon", {
            "steps": [{"op": "wait_for", "path": self.flag("go")},
                      {"op": "edit", "path": "variants/n1/layout.json"}, {"op": "edit", "path": "variants/n1/study.js"},
                      {"op": "edit", "path": "review/neon/NOTES.md"}, {"op": "read", "path": "variants/a1/study.js"},
                      {"op": "touch", "path": self.flag("neon_edited")},
                      {"op": "wait_for", "path": self.flag("codex_done"), "timeout": 90}],
            "files_changed": "- `variants/n1/layout.json`\n- study.js\n- NOTES.md"})
        codex.wait_started()
        neon.wait_started()
        write(self.sb.ws / "review/claude/NOTES.md", "Claude's review\n")        # Claude, meanwhile
        write(self.sb.ws / "README.md", "updated by Claude\n")
        Path(self.flag("go")).write_text("go", encoding="utf-8")
        c = codex.finish()
        Path(self.flag("codex_done")).write_text("done", encoding="utf-8")
        n = neon.finish()

        astra = ["review/astra/NOTES.md", "variants/a1/layout.json", "variants/a1/study.js"]
        neons = ["review/neon/NOTES.md", "variants/n1/layout.json", "variants/n1/study.js"]
        claude = ["README.md", "review/claude/NOTES.md"]
        self.assertEqual(att(c)["agent_paths"], astra)
        self.assertEqual(att(c)["possible_paths"], [])
        self.assertEqual(sorted(att(c)["other_paths"]), sorted(neons + claude))
        self.assertEqual(att(n)["agent_paths"], neons)
        self.assertEqual(att(n)["possible_paths"], [])
        self.assertEqual(sorted(att(n)["other_paths"]), sorted(astra + claude))
        self.assertEqual(att(n)["path_basis"]["variants/n1/layout.json"], "file_edit")     # the strongest basis
        # Codex finished first: Neon's run had no result yet. Neon's record names Codex's claims.
        [cr] = att(c)["concurrent_runs"]
        self.assertEqual((cr["run_id"], cr["state"]), (n.data["run_id"], "no_result_yet"))
        [nr] = att(n)["concurrent_runs"]
        self.assertEqual((nr["run_id"], nr["state"], nr["attribution_used"]), (c.data["run_id"], "finished", True))
        self.assertEqual(nr["shared_paths"], [])
        self.assertEqual(sorted(nr["their_paths_among_these_changes"]), astra)
        self.assertEqual(att(n)["files"]["variants/a1/layout.json"]["concurrent_claims"],
                         [{"run_id": c.data["run_id"], "agent": "codex", "attribution": "agent"}])
        self.assertEqual(att(n)["files"]["variants/a1/study.js"]["evidence"], [])   # Neon only read it

        combined = self.sb.xagent("changes", c.data["run_id"], n.data["run_id"]).data
        status = {f["path"]: (f["status"], [cl["agent"] for cl in f["claims"]]) for f in combined["files"]}
        for p in astra:
            self.assertEqual(status[p], ("agent", ["codex"]), p)
        for p in neons:
            self.assertEqual(status[p], ("agent", ["neon"]), p)
        for p in claude:
            self.assertEqual(status[p], ("unattributed", []), p)

    def test_two_agents_editing_the_same_file(self):
        neon = Background(self, self.sb, "neon", "neon", {
            "steps": [{"op": "wait_for", "path": self.flag("codex_done"), "timeout": 90},
                      {"op": "edit", "path": "variants/a1/study.js", "text": "Neon's fix\n"}],
            "files_changed": "- variants/a1/study.js"})
        neon.wait_started()
        c = run_plan(self, self.sb, "codex", "astra", {"steps": [{"op": "edit", "path": "variants/a1/study.js"}]})
        Path(self.flag("codex_done")).write_text("done", encoding="utf-8")
        n = neon.finish()
        self.assertEqual(att(c)["agent_paths"], ["variants/a1/study.js"])
        self.assertEqual(att(n)["agent_paths"], ["variants/a1/study.js"])
        f = att(n)["files"]["variants/a1/study.js"]
        self.assertEqual(f["overlap"], "shared")
        self.assertEqual(f["concurrent_claims"][0]["agent"], "codex")
        self.assertEqual(att(n)["concurrent_runs"][0]["shared_paths"], ["variants/a1/study.js"])
        self.assertIn("does not establish that the agent wrote all of the file's final contents", att(n)["authorship"])
        combined = self.sb.xagent("changes", n.data["run_id"]).data      # Codex's run found by overlap
        [entry] = combined["files"]
        self.assertEqual(entry["status"], "shared")
        self.assertEqual(sorted(cl["agent"] for cl in entry["claims"]), ["codex", "neon"])
        self.assertEqual({r["run_id"]: r["included"] for r in combined["runs"]},
                         {n.data["run_id"]: "requested", c.data["run_id"]: "overlapping"})
        only = self.sb.xagent("changes", n.data["run_id"], "--only").data
        self.assertEqual(only["files"][0]["status"], "agent")

    def test_a_change_during_a_read_only_run(self):
        """Claude changes a dependency file while Neon only reads: visible, not blamed on Neon."""
        neon = Background(self, self.sb, "neon", "neon", {
            "steps": [{"op": "read", "path": "requirements.txt"}, {"op": "wait_for", "path": self.flag("claude")}]},
            "--access", "read-only")
        neon.wait_started()
        write(self.sb.ws / "requirements.txt", "numpy\n")
        Path(self.flag("claude")).write_text("done", encoding="utf-8")
        n = neon.finish()
        self.assertEqual((n.code, governance_limits(n)), (0, []), n.stdout)
        self.assertEqual(att(n)["other_paths"], ["requirements.txt"])
        self.assertTrue(any("requirements.txt" in w and "check before crediting" in w for w in n.data["warnings"]))
        # A command of the agent that names the file: weaker evidence, so a limitation to check.
        c = run_plan(self, self.sb, "codex", "astra", {
            "steps": [{"op": "command", "command": "python tools/pin.py --write requirements.txt",
                       "creates": {"requirements.txt": "numpy==2.3\n"}}]}, "--access", "read-only")
        self.assertEqual(c.code, 10, c.stdout)
        self.assertEqual({l["attribution"] for l in governance_limits(c)}, {"possible"})
        self.assertEqual(att(c)["possible_paths"], ["requirements.txt"])

    def test_identical_names_in_an_additional_directory(self):
        extra = self.sb.dir / "shared assets ü"
        for rel in ("notes/README.md", "other/README.md"):
            write(extra / rel, "v1\n")
        c = Background(self, self.sb, "codex", "astra", {
            "steps": [{"op": "wait_for", "path": self.flag("claude")},
                      {"op": "edit", "path": str(extra / "notes" / "README.md"), "text": "Astra's notes, longer\n"}]},
            "--add-dir", str(extra))
        c.wait_started()
        write(extra / "other" / "README.md", "Claude's change, longer\n")
        write(self.sb.ws / "README.md", "Claude's change\n")
        Path(self.flag("claude")).write_text("done", encoding="utf-8")
        r = c.finish()
        self.assertEqual((att(r, 0)["agent_paths"], att(r, 0)["other_paths"]), (["notes/README.md"], ["other/README.md"]))
        self.assertEqual((att(r)["agent_paths"], att(r)["other_paths"]), ([], ["README.md"]))

    def test_pre_existing_uncommitted_changes(self):
        write(self.sb.ws / "README.md", "Claude's uncommitted edit\n")
        write(self.sb.ws / "draft.txt", "untracked draft\n")
        c = Background(self, self.sb, "codex", "astra", {
            "steps": [{"op": "read", "path": "README.md"}, {"op": "edit", "path": "feature.py"},
                      {"op": "wait_for", "path": self.flag("claude")}]})
        c.wait_started()
        write(self.sb.ws / "draft.txt", "untracked draft, continued by Claude\n")
        Path(self.flag("claude")).write_text("done", encoding="utf-8")
        r = c.finish()
        # README.md was already modified before the run and not touched during it: not listed
        self.assertEqual(r.data["workspace_changes"]["changed_paths"], ["draft.txt", "feature.py"])
        self.assertEqual((att(r)["agent_paths"], att(r)["other_paths"]), (["feature.py"], ["draft.txt"]))

    def test_spaces_and_unicode(self):
        folder = "Données de test/工作区"
        for agent in ("codex", "neon"):
            with self.subTest(agent=agent):
                r = run_plan(self, self.sb, agent, f"u-{agent}", {"steps": [
                    {"op": "edit", "path": f"{folder}/ñandú {agent}.py"},
                    {"op": "command", "command": f'python tool.py --out "{folder}/résumé {agent}.txt"',
                     "creates": {f"{folder}/résumé {agent}.txt": "r\n"}}]})
                self.assertEqual(att(r)["agent_paths"], [f"{folder}/ñandú {agent}.py"])
                self.assertEqual(att(r)["possible_paths"], [f"{folder}/résumé {agent}.txt"])
                run_git(self.sb.ws, "add", ".")
                run_git(self.sb.ws, "commit", "-q", "-m", f"{agent} files")

    def test_files_written_by_scripts(self):
        for agent in ("codex", "neon"):
            with self.subTest(agent=agent):
                r = run_plan(self, self.sb, agent, f"s-{agent}", {"steps": [
                    {"op": "command", "command": f"python gen.py --out build/{agent}/report.txt",
                     "creates": {f"build/{agent}/report.txt": "r\n"}},
                    {"op": "command", "command": f"python render.py --out-dir out/{agent}",
                     "creates": {f"out/{agent}/a.png": "a", f"out/{agent}/b.png": "b"}},
                    {"op": "command", "command": "python make_all.py", "creates": {f"gen/{agent}.txt": "g\n"}}]})
                classes = concurrency.classes(r.data["workspace_changes"])
                self.assertEqual(classes, {f"build/{agent}/report.txt": "possible", f"out/{agent}/a.png": "possible",
                                           f"out/{agent}/b.png": "possible", f"gen/{agent}.txt": "unattributed"})
                self.assertEqual(att(r)["files"][f"out/{agent}/a.png"]["evidence"][0]["match"], "directory")
                self.assertEqual(att(r)["commands_naming_no_changed_file"]["count"], 1)
                run_git(self.sb.ws, "add", ".")
                run_git(self.sb.ws, "commit", "-q", "-m", f"{agent} files")

    def test_failed_and_declined_attempts(self):
        """The agent's write is refused; Claude writes and commits the same file meanwhile."""
        for agent in ("codex", "neon"):
            with self.subTest(agent=agent):
                r = Background(self, self.sb, agent, f"d-{agent}", {"steps": [
                    {"op": "edit", "path": f"{agent}-a.txt", "status": "declined"},
                    {"op": "edit", "path": f"{agent}-b.txt", "status": "failed"},
                    {"op": "command", "command": "git commit -am x", "status": "declined"},
                    {"op": "wait_for", "path": self.flag(f"claude-{agent}")}]})
                r.wait_started()
                write(self.sb.ws / f"{agent}-a.txt", "Claude's file\n")
                run_git(self.sb.ws, "add", f"{agent}-a.txt")
                run_git(self.sb.ws, "commit", "-q", "-m", "Claude's commit")
                Path(self.flag(f"claude-{agent}")).write_text("done", encoding="utf-8")
                r = r.finish()
                self.assertEqual(r.data["workspace_changes"]["changed_paths"], [f"{agent}-a.txt"])
                self.assertEqual(att(r)["other_paths"], [f"{agent}-a.txt"])
                self.assertEqual(att(r)["files"][f"{agent}-a.txt"]["attempts"][0]["outcome"], "not_run")
                self.assertEqual(governance_limits(r), [])              # HEAD moved: not the agent's
                self.assertTrue(any("HEAD moved" in w for w in r.data["warnings"]))

    def test_neon_subagent_work_is_unknown_not_unattributed(self):
        r = run_plan(self, self.sb, "neon", "neon", {"steps": [
            {"op": "edit", "path": "main.txt"}, {"op": "subagent", "creates": {"by-subagent.txt": "s\n"}}]})
        self.assertEqual(concurrency.classes(r.data["workspace_changes"]),
                         {"main.txt": "agent", "by-subagent.txt": "unknown"})
        self.assertIn("subagent", att(r)["evidence_source"]["gap"])


def record(home: Path, run_id: str, agent: str, started: dt.datetime, wall_s: float, base: Path,
           agent_paths=(), possible=(), other=(), legacy: bool = False, incomplete: bool = False) -> None:
    """A synthetic finished run record (result.json and its runs.jsonl entry)."""
    changed = sorted([*agent_paths, *possible, *other])
    if legacy:   # the 0.7.0 shape: bare-name matching
        a = {"agent_paths": list(agent_paths), "other_paths": list(other), "transcript_checked": True}
    else:
        a = {"schema": attribution.SCHEMA, "agent_paths": list(agent_paths), "possible_paths": list(possible),
             "other_paths": list(other), "other_paths_attribution": "unknown" if incomplete else "unattributed",
             "files": {p: {"attribution": "agent", "evidence": [{"kind": "file_edit"}]} for p in agent_paths}}
    result = {"run_id": run_id, "agent": agent, "access": "develop",
              "timing": {"started": started.isoformat(timespec="seconds"), "wall_s": wall_s},
              "workspace_changes": {"tracked": True, "repository": str(base), "changed_paths": changed,
                                    "attribution": a}}
    m = concurrency.RUN_ID_RE.match(run_id)
    day = m.group(1)
    folder = home / "runs" / f"{day[:4]}-{day[4:6]}-{day[6:]}" / run_id
    folder.mkdir(parents=True)
    (folder / "invocation.json").write_text(json.dumps({"started": result["timing"]["started"]}), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(result), encoding="utf-8")
    with (home / "runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": run_id, "agent": agent, "started": result["timing"]["started"],
                             "wall_s": wall_s, "run_dir": str(folder)}) + "\n")


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self, git=False)
        self.home, self.base = self.sb.home, self.sb.ws
        self.home.mkdir(exist_ok=True)
        # two hours ago, so that "now" (the end of an annotated run) is always after these runs
        self.t0 = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)).replace(microsecond=0)

    def at(self, minutes: float) -> dt.datetime:
        return self.t0 + dt.timedelta(minutes=minutes)

    def rid(self, minutes: float, agent: str, n: int) -> str:
        return f"{self.at(minutes):%Y%m%d-%H%M%S}-{agent}-{n:04x}"

    def test_overlap_windows_pending_and_legacy_runs(self):
        codex, early, legacy, waiting = (self.rid(0, "codex", 1), self.rid(-30, "neon", 2), self.rid(5, "neon", 3),
                                         self.rid(8, "neon", 4))
        record(self.home, codex, "codex", self.at(0), 600, self.base, agent_paths=["a.txt"])
        record(self.home, early, "neon", self.at(-30), 60, self.base, agent_paths=["a.txt"])
        record(self.home, legacy, "neon", self.at(5), 60, self.base, agent_paths=["n.txt"], legacy=True)
        pending = self.home / "runs" / f"{self.at(8):%Y-%m-%d}" / waiting
        pending.mkdir(parents=True)
        (pending / "invocation.json").write_text(json.dumps({"started": self.at(8).isoformat()}), encoding="utf-8")
        finished, running = concurrency.overlapping(self.home, self.at(1), self.at(9), {"x"})
        self.assertEqual(sorted(e["run_id"] for e in finished), sorted([codex, legacy]))     # not the early run
        self.assertEqual([p["run_id"] for p in running], [waiting])
        changes = {"tracked": True, "repository": str(self.base), "changed_paths": ["a.txt", "n.txt", "c.txt"],
                   "attribution": {"schema": attribution.SCHEMA, "agent_paths": ["c.txt"], "possible_paths": [],
                                   "other_paths": ["a.txt", "n.txt"], "other_paths_attribution": "unattributed",
                                   "files": {}}}
        warnings = concurrency.annotate(self.home, self.rid(1, "neon", 5), self.at(1).isoformat(), changes)
        self.assertEqual(warnings, [])
        runs = {r["run_id"]: r for r in changes["attribution"]["concurrent_runs"]}
        self.assertEqual(set(runs), {codex, legacy, waiting})
        self.assertEqual(runs[codex]["their_paths_among_these_changes"], ["a.txt"])
        self.assertFalse(runs[legacy]["attribution_used"])
        self.assertEqual(runs[waiting]["state"], "no_result_yet")
        self.assertEqual(changes["attribution"]["files"]["a.txt"]["concurrent_claims"][0]["agent"], "codex")
        self.assertNotIn("n.txt", changes["attribution"]["files"])     # a legacy claim is not used

    def test_runs_of_other_projects_are_not_related(self):
        elsewhere = self.sb.dir / "another project"
        here, there, waiting = self.rid(0, "codex", 1), self.rid(0, "neon", 2), self.rid(1, "neon", 3)
        record(self.home, here, "codex", self.at(0), 600, self.base, agent_paths=["a.txt"])
        record(self.home, there, "neon", self.at(0), 600, elsewhere, agent_paths=["a.txt"])
        pending = self.home / "runs" / f"{self.at(1):%Y-%m-%d}" / waiting
        pending.mkdir(parents=True)
        (pending / "invocation.json").write_text(json.dumps({"started": self.at(1).isoformat(),
                                                             "cwd": str(elsewhere)}), encoding="utf-8")
        changes = {"tracked": True, "repository": str(self.base), "changed_paths": ["a.txt"],
                   "attribution": {"schema": attribution.SCHEMA, "agent_paths": [], "possible_paths": [],
                                   "other_paths": ["a.txt"], "other_paths_attribution": "unattributed", "files": {}}}
        concurrency.annotate(self.home, self.rid(1, "neon", 5), self.at(1).isoformat(), changes)
        self.assertEqual([r["run_id"] for r in changes["attribution"]["concurrent_runs"]], [here])
        r = self.sb.xagent("changes", here)
        self.assertEqual(([x["run_id"] for x in r.data["runs"]], r.data["runs_without_result"]), ([here], []))

    def test_shared_needs_structured_modifications_from_both(self):
        codex = self.rid(0, "codex", 1)
        record(self.home, codex, "codex", self.at(0), 600, self.base, agent_paths=["both.py", "theirs.py"],
               possible=["weak.py"])
        changes = {"tracked": True, "repository": str(self.base), "changed_paths": ["both.py", "theirs.py", "weak.py"],
                   "attribution": {"schema": attribution.SCHEMA, "agent_paths": ["both.py", "weak.py"],
                                   "possible_paths": ["theirs.py"], "other_paths": [],
                                   "other_paths_attribution": "unattributed", "files": {}}}
        concurrency.annotate(self.home, self.rid(1, "neon", 5), self.at(1).isoformat(), changes)
        files = changes["attribution"]["files"]
        self.assertEqual({p: files[p]["overlap"] for p in files},
                         {"both.py": "shared", "theirs.py": "ambiguous", "weak.py": "ambiguous"})
        [run] = changes["attribution"]["concurrent_runs"]
        self.assertEqual((run["shared_paths"], sorted(run["ambiguous_paths"])), (["both.py"], ["theirs.py", "weak.py"]))

    def test_combine_statuses(self):
        codex, neon, legacy, partial = (self.rid(0, "codex", 1), self.rid(0, "neon", 2), self.rid(1, "neon", 3),
                                        self.rid(2, "codex", 6))
        record(self.home, codex, "codex", self.at(0), 300, self.base,
               agent_paths=["shared.py", "astra.py"], possible=["out/a.png", "n1/study.js"], other=["claude.md"])
        record(self.home, neon, "neon", self.at(0), 300, self.base,
               agent_paths=["shared.py", "n1/study.js"], other=["astra.py", "claude.md", "out/a.png"])
        record(self.home, legacy, "neon", self.at(1), 60, self.base, agent_paths=["astra.py"], legacy=True)
        record(self.home, partial, "codex", self.at(2), 30, self.base, other=["late.txt"], incomplete=True)
        r = self.sb.xagent("changes", codex)
        self.assertEqual(r.code, 0, r.stderr)
        status = {f["path"]: f["status"] for f in r.data["files"]}
        self.assertEqual(status, {"shared.py": "shared", "n1/study.js": "ambiguous", "astra.py": "agent",
                                  "out/a.png": "possible", "late.txt": "unknown", "claude.md": "unattributed"})
        self.assertEqual([f["path"] for f in r.data["files"]][:2], ["shared.py", "n1/study.js"])
        old = next(x for x in r.data["runs"] if x["run_id"] == legacy)
        self.assertFalse(old["attribution_used"])
        self.assertIn("H5", old["note"])
        astra = next(f for f in r.data["files"] if f["path"] == "astra.py")
        self.assertEqual([c["agent"] for c in astra["claims"]], ["codex"])   # the legacy claim is not counted
        self.assertEqual(astra["unknown_in"], [legacy])
        only = self.sb.xagent("changes", codex, "--only").data
        self.assertEqual([x["run_id"] for x in only["runs"]], [codex])

    def test_a_run_without_a_result_is_refused(self):
        waiting = self.rid(8, "neon", 4)
        pending = self.home / "runs" / f"{self.at(8):%Y-%m-%d}" / waiting
        pending.mkdir(parents=True)
        (pending / "invocation.json").write_text("{}", encoding="utf-8")
        r = self.sb.xagent("changes", waiting)
        self.assertNotEqual(r.code, 0)
        self.assertIn("no result yet", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
