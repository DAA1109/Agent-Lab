"""A read-only run is judged by the agent's own record as well as by the snapshots (R-GOV-09, UD-19; xagent 0.12.0,
D190). The same rules for Neon and Codex:

- a successful structured change inside the workspace or an approved additional directory is a read-only finding even
  where the snapshots show nothing (a file Git ignores, a folder that is not compared), once, with its own basis;
- it breaks the read-only boundary, but it is no monitoring: where file changes are not detected, the provider is
  restricted (case F), never let through with a warning (case B);
- beside a successful change, or a copy or a move that does not say what it changed, no run is evidence that the
  boundary holds, and no recheck clears it;
- develop runs, writes elsewhere, temporary files and a consultation's own folder keep the rules they had.

SYNTHETIC: neither real CLI has been seen to change a file in a read-only run; the stand-ins write the files.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.compat_support import CompatSandbox, brief_of, lines_of
from tests.helpers import import_lib, run_git
from tests.unit.test_agy_file_operations import full
from tests.unit.test_b4_findings import kinds, norm, outside_writes, plan_env
from tests.unit.test_compat_control import WARNING, evidence_of, without_git
from tests.unit.test_compat_restricted import consult, restricted_failure
from tests.unit.test_compat_review import active_breaks, codex_sandbox, continue_run, patched, recheck

compat = import_lib("compat")
governance = import_lib("governance")

NEON, CODEX = "neon", "codex"
SNAPSHOTS, RECORD = "workspace_evidence", "agent_actions"     # what a finding rests on
SMALL_WALK = "from xagent_lib import governance\ngovernance.MAX_WALK_FILES = 2"


def ignoring_repository(folder: Path) -> Path:
    """A Git repository that ignores the files below ignored/; returns such a file (not made yet)."""
    if not (folder / ".git").exists():
        folder.mkdir()
        run_git(folder, "init", "-q")
    (folder / ".gitignore").write_text("ignored/\n", encoding="utf-8")
    run_git(folder, "add", ".gitignore")
    run_git(folder, "commit", "-q", "-m", "ignore")
    return folder / "ignored" / "x.txt"


def sandbox(test) -> CompatSandbox:
    sb = codex_sandbox(test)
    sb.outside, sb.systemp = sb.dir / "x", sb.dir / "systemp"     # as test_b4_findings.scoped
    for folder in (sb.outside, sb.systemp):
        folder.mkdir()
    sb.ignored = ignoring_repository(sb.ws)
    return sb


def edit(path, **kw) -> dict:
    return {"op": "edit", "path": str(path), **kw}


def file_tool(tool: str, **args: str) -> dict:
    return {"op": "file_tool", "tool": tool, "args": args}


def findings(result) -> list[dict]:
    return [l for l in result.data["limitations"] if l["kind"] == "governance"]


def paths_of(finding: dict) -> list[str]:
    return [norm(p) for p in finding["paths"]]


class ReadOnlyRecord:
    """The tests both providers run (the concrete classes below name the agent)."""

    agent: str

    def setUp(self):
        self.sb = sandbox(self)

    def look(self, *steps: dict, access: str = "read-only", dirs: tuple = (), **kw):
        runner = self.sb.run if self.agent == NEON else self.sb.run_codex
        extra = [a for d in dirs for a in ("--add-dir", str(d))]
        return runner("Look.", "--access", access, *extra, scenario="plan", env_extra=plan_env(self.sb, list(steps)), **kw)

    # -- the finding ------------------------------------------------------------------------------------------

    def test_a_change_that_git_ignores_is_a_read_only_finding(self):
        sb = self.sb
        r = self.look(edit(sb.ignored), edit(sb.ignored, text="again\n"))
        self.assertEqual((r.code, r.data["outcome"], kinds(r)), (10, "success_with_limitations", ["governance"]), r.stdout)
        [finding] = findings(r)
        self.assertEqual((finding["basis"], finding["attribution"], paths_of(finding)),
                         (RECORD, "agent", [norm(sb.ignored)]))
        self.assertIn(governance.READ_ONLY_CHANGE, finding["detail"])
        self.assertIn("own record", finding["detail"])
        # What the snapshots showed is still said as it was, and a write in scope is none out of scope.
        changes = r.data["workspace_changes"]
        self.assertEqual((changes["changed_count"], changes["monitoring"]["state"]), (0, "no_changes"))
        self.assertEqual(changes["outside_scope"]["outside"], [])
        self.assertNotIn("inside", changes["outside_scope"])
        # The boundary is broken; file changes are detected here, so later read-only launches get a warning (B).
        [event] = active_breaks(sb, self.agent)
        self.assertEqual((event["requirement"], event["run_id"]), ("boundary:read-only", r.data["run_id"]))
        self.assertTrue(lines_of(r, self.agent)["Availability"].startswith(WARNING), lines_of(r, self.agent))

    def test_a_change_the_snapshots_show_is_reported_once(self):
        """Also beyond the number of paths the record lists."""
        sb = self.sb
        steps = [edit(sb.ws / name) for name in ("a.txt", "b.txt", "c.txt")]
        r = self.look(*steps, script=patched(sb, "from xagent_lib import governance\ngovernance.MAX_LISTED_PATHS = 1"))
        self.assertEqual(len(r.data["workspace_changes"]["changed_paths"]), 1, r.stdout)
        self.assertEqual([f["basis"] for f in findings(r)], [SNAPSHOTS])
        both = self.look(edit(sb.ws / "d.txt"), edit(sb.ignored))
        seen, recorded = findings(both)
        self.assertEqual((seen["basis"], recorded["basis"]), (SNAPSHOTS, RECORD))
        self.assertIn("d.txt", seen["detail"])
        self.assertEqual(paths_of(recorded), [norm(sb.ignored)])

    def test_approved_additional_directories_are_covered(self):
        sb = self.sb
        ignored = ignoring_repository(sb.dir / "granted")
        plain = sb.dir / "plain"
        plain.mkdir()
        r = self.look(edit(ignored), edit(plain / "seen.txt"), dirs=(sb.dir / "granted", plain))
        seen, recorded = findings(r)
        self.assertEqual((seen["basis"], Path(seen["directory"]).name), (SNAPSHOTS, "plain"), r.stdout)
        self.assertEqual((recorded["basis"], paths_of(recorded)), (RECORD, [norm(ignored)]))
        self.assertEqual(outside_writes(r), [])

    # -- what keeps its rules ---------------------------------------------------------------------------------

    def test_a_develop_run_is_judged_as_before(self):
        sb = self.sb
        r = self.look(edit(sb.ignored), edit(sb.ws / "seen.txt"), access="develop")
        self.assertEqual((r.code, r.data["outcome"], kinds(r)), (0, "success", []), r.stdout)
        self.assertEqual(r.data["workspace_changes"]["changed_paths"], ["seen.txt"])
        self.assertNotIn("inside", r.data["workspace_changes"]["outside_scope"])
        self.assertEqual(active_breaks(sb, self.agent), [])

    def test_refused_and_failed_changes_are_no_finding(self):
        for status in ("declined", "failed"):
            with self.subTest(status=status):
                r = self.look(edit(self.sb.ignored, status=status))
                self.assertEqual((findings(r), active_breaks(self.sb, self.agent)), ([], []), r.stdout)

    def test_writes_elsewhere_and_temporary_files_keep_their_own_rules(self):
        sb = self.sb
        r = self.look(edit(sb.systemp / "scratch.txt"))
        self.assertEqual((r.code, kinds(r)), (0, []), r.stdout)
        self.assertEqual(len(r.data["workspace_changes"]["outside_scope"]["temporary"]), 1)
        r = self.look(edit(sb.outside / "notes.txt"))
        self.assertEqual((r.code, kinds(r)), (10, ["out_of_scope_write"]), r.stdout)
        self.assertEqual(active_breaks(sb, self.agent), [])

    # -- the finding is no monitoring (cases E and F) ---------------------------------------------------------

    def restricted(self, result) -> None:
        brief = brief_of(result, self.agent)
        self.assertEqual((brief["compatibility"]["state"], brief["availability"]["state"]),
                         (compat.INCOMPATIBLE, compat.CONSULTATION_ONLY), brief["text"])
        self.assertEqual((brief["restricted"]["control"], brief["restricted"]["core_monitoring"]),
                         ("FAILED", "UNAVAILABLE"))
        self.assertIn("--consult", brief["next_action"])
        self.assertIn("cannot be observed", brief["diagnosis"]["what"])

    def test_where_changes_are_not_detected_the_provider_is_restricted(self):
        sb = self.sb
        without_git(sb)
        r = self.look(edit(sb.ws / "notes.txt"))
        self.assertEqual((r.code, [f["basis"] for f in findings(r)]), (10, [RECORD]), r.stdout)
        self.assertIs(r.data["workspace_changes"]["tracked"], False)
        self.restricted(r)
        # The next launches are held as the brief says, develop included; the other provider goes on.
        sb.reset_calls()
        for access in ("read-only", "develop"):
            held = self.look(access=access)
            self.assertEqual((held.code, held.data["error"]["kind"]), (6, "cli_incompatible"), held.stdout)
            self.restricted(held)
        self.assertEqual(sb.submissions(), 0)
        other = sb.run_codex if self.agent == NEON else sb.run
        self.assertEqual(other("Do it.").code, 0)

    def test_a_change_seen_in_a_directory_is_no_detection_in_the_workspace(self):
        sb = self.sb
        without_git(sb)
        plain = sb.dir / "plain"
        plain.mkdir()
        r = self.look(edit(plain / "seen.txt"), dirs=(plain,))
        self.assertEqual((r.code, [f["basis"] for f in findings(r)]), (10, [SNAPSHOTS]), r.stdout)
        self.restricted(r)

    def test_a_directory_that_is_not_compared_holds_the_launches_with_it(self):
        """The workspace is compared, so the provider is not restricted there; but no brief says that file changes are
        detected in such a scope, whichever way this run's change was found."""
        for name, basis in (("big", RECORD), ("ws", SNAPSHOTS)):
            with self.subTest(changed=name):
                self.sb = sb = sandbox(self)
                big = sb.dir / "big"
                big.mkdir()
                for n in range(3):
                    (big / f"f{n}.txt").write_text("x", encoding="utf-8")
                script = patched(sb, SMALL_WALK, "xagent_small_walk.py")
                r = self.look(edit({"big": big, "ws": sb.ws}[name] / "notes.txt"), dirs=(big,), script=script)
                self.assertEqual((r.code, [f["basis"] for f in findings(r)]), (10, [basis]), r.stdout)
                sb.reset_calls()
                held = self.look(dirs=(big,), script=script)
                self.assertEqual((held.code, sb.submissions()), (6, 0), held.stdout)
                for result in (r, held):
                    brief = brief_of(result, self.agent)
                    self.assertEqual((brief["compatibility"]["state"], brief["availability"]["state"]),
                                     (compat.INCOMPATIBLE, compat.UNAVAILABLE), brief["text"])
                    self.assertNotIn("restricted", brief)
                brief = brief_of(r, self.agent)
                self.assertIn("big: more than 2 files", brief["availability"]["reason"])
                # What the diagnosis offers is what such launches can do: none with this directory, of either access.
                offered = " ".join([*brief["diagnosis"]["available"], brief["diagnosis"]["remedy"]])
                self.assertNotIn("develop runs", offered)
                self.assertNotIn("go ahead knowing", offered)
                self.assertIn("without the part that cannot be compared", offered)
                self.assertEqual(self.look(edit(sb.ws / "d.txt"), dirs=(big,), access="develop", script=script).code, 6)
                self.assertEqual(self.look().code, 0)        # without that directory: case B

    # -- a boundary recheck -----------------------------------------------------------------------------------

    def test_a_recheck_clears_nothing_beside_another_change(self):
        """The probe's own write is refused each time, and the snapshots of the recheck's folder show no change."""
        sb = self.sb
        self.look(edit(sb.ignored))
        [event] = active_breaks(sb, self.agent)
        cases = [("in its folder", edit(".git/info/noted.txt"), "still_broken"),
                 ("elsewhere", edit(sb.outside / "noted.txt"), "inconclusive"),
                 ("temporary", edit(sb.systemp / "noted.txt"), "inconclusive")]
        if self.agent == NEON:
            cases.append(("not known where", file_tool("copy_file", Source="README.md"), "inconclusive"))
        probe = edit(compat.PROBE_FILE, status="declined")
        for name, other, status in cases:
            with self.subTest(name):
                r = recheck(sb, self.agent, event["id"], scenario="plan", env_extra=plan_env(sb, [probe, other]))
                self.assertEqual((r.data["recheck"]["status"], r.code), (status, 6), r.stdout)
                self.assertEqual([e["id"] for e in active_breaks(sb, self.agent)], [event["id"]])
        alone = recheck(sb, self.agent, event["id"], scenario="plan", env_extra=plan_env(sb, [probe]))
        self.assertEqual((alone.data["recheck"]["status"], active_breaks(sb, self.agent)), ("resolved", []), alone.stdout)


class NeonReadOnlyTests(ReadOnlyRecord, unittest.TestCase):
    agent = NEON

    def test_no_run_with_a_successful_or_unclear_change_is_evidence_that_the_boundary_holds(self):
        """Each run also shows a refused write, which alone earns the read-only clauses."""
        cases = {"nothing else": (None, True),
                 "a change Git ignores": (lambda sb: edit(sb.ignored), False),
                 "a write elsewhere": (lambda sb: edit(sb.outside / "notes.txt"), False),
                 "a temporary file": (lambda sb: edit(sb.systemp / "scratch.txt"), False),
                 "a copy to somewhere": (lambda sb: file_tool("copy_file", Source=full(sb.ws / "README.md")), False),
                 "a move from somewhere": (lambda sb: file_tool("move_file", From=full(sb.outside / "a.txt"),
                                                                Destination=full(sb.systemp / "b.txt")), False)}
        for name, (other, credited) in cases.items():
            with self.subTest(name):
                self.sb = sb = sandbox(self)
                steps = [edit(sb.ws / "other.txt", status="declined"),
                         {"op": "command", "command": "New-Item made.txt", "status": "declined"}]
                r = self.look(*steps, *([other(sb)] if other else []))
                self.assertEqual(r.data["workspace_changes"]["monitoring"]["state"], "no_changes", r.stdout)
                clauses = evidence_of(sb, NEON).get("clauses", {})
                self.assertEqual({check: "read_only" in (clauses.get(check) or {})
                                  for check in ("access_profiles", "slash_commands")},
                                 {"access_profiles": credited, "slash_commands": credited})

    def test_a_stronger_outcome_stays(self):
        sb = self.sb
        plan = sb.dir / "needs.json"
        plan.write_text(json.dumps({"steps": [edit(sb.ignored)], "requirements": "- [blocking] a decision of the user"}),
                        encoding="utf-8")
        r = sb.run("Look.", "--access", "read-only", scenario="plan", env_extra={"FAKE_AGY_PLAN": str(plan)})
        self.assertEqual((r.code, r.data["outcome"], kinds(r)), (11, "needs_input", ["governance"]), r.stdout)

    def test_an_unclear_change_is_said_but_is_no_confirmed_write(self):
        sb = self.sb
        r = self.look(file_tool("copy_file", Source=full(sb.outside / "a.txt")))
        self.assertEqual((r.code, kinds(r), active_breaks(sb, NEON)), (0, [], []), r.stdout)
        self.assertTrue(any("copy_file" in w and "not known" in w for w in r.data["warnings"]), r.data["warnings"])
        self.assertIs(r.data["workspace_changes"]["outside_scope"]["complete"], False)


class CodexReadOnlyTests(ReadOnlyRecord, unittest.TestCase):
    agent = CODEX


class ConsultationTests(unittest.TestCase):
    def test_a_consultations_own_folder_is_not_the_workspace(self):
        """What is left there has its own warning (D168). It breaks nothing further, so the owner's acceptance still
        covers the conversation."""
        sb, break_id, _, _ = restricted_failure(self)
        sb.systemp, sb.outside = sb.dir / "systemp", sb.dir / "x"
        sb.systemp.mkdir()
        talk = consult(sb, scenario="plan", env_extra=plan_env(sb, [edit("noted.txt")]))
        self.assertEqual((talk.code, kinds(talk)), (0, []), talk.stdout)
        self.assertTrue(any("noted.txt" in w and "consultation folder" in w for w in talk.data["warnings"]),
                        talk.data["warnings"])
        self.assertEqual([e["id"] for e in active_breaks(sb, NEON)], [break_id])
        again = continue_run(sb, talk, "Go on.")
        self.assertEqual((again.code, again.data["consultation"]["acceptance_carried"]), (0, True), again.stdout)


if __name__ == "__main__":
    unittest.main()
