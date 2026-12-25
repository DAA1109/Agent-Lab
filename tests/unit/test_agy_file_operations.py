"""What an agy file operation changed (R-GOV-07): a copy writes its destination and only reads its source, a move
changes both ends, a rename its old and its new name, a delete the file it names.

All of it is SYNTHETIC. agy's records seen so far change files only through write_file, edit_file and commands;
no native copy, move, rename or delete of the real agy has been recorded. The tool and argument names below are
those the parser accepts, not names observed from the CLI. Offline: no real agent CLI runs.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from tests.helpers import import_lib
from tests.unit.test_b4_findings import norm, outside_writes, plan_env, scoped

attribution = import_lib("attribution")
agy_transcript = import_lib("drivers.agy_transcript")

# The argument names a copy or a move may use: (source, destination).
NAMES = (("Source", "Destination"), ("SourcePath", "DestinationPath"), ("src", "dest"), ("src_path", "dest_path"),
         ("source_path", "destination_path"), ("OldPath", "NewPath"))
DONE, REFUSED, FAILED = "done", "refused", "failed"


class OperationCase(unittest.TestCase):
    """One recorded tool call and its result, read by the parser and judged by the shared layer."""

    def setUp(self):
        self.dir = Path(os.path.realpath(self.enterContext(tempfile.TemporaryDirectory(prefix="xagent-ops-"))))
        self.ws, self.granted, self.out, self.temp = (self.dir / n for n in ("ws", "granted", "out", "systemp"))
        for folder in (self.ws, self.granted, self.out, self.temp):
            folder.mkdir()

    def read(self, tool: str, args: dict, result: str = DONE) -> dict:
        steps = [{"step_index": 1, "type": "PLANNER_RESPONSE", "status": "DONE",
                  "tool_calls": [{"name": tool, "args": {k: json.dumps(v) for k, v in args.items()}}]},
                 {"step_index": 2, "type": "GENERIC", "status": "DONE" if result == DONE else "ERROR",
                  "content": "Done." if result == DONE else "Encountered error in step execution",
                  **({} if result == DONE else {"error": f"permission check failed for {tool}: user denied permission"
                                                if result == REFUSED else "the operation failed"})}]
        path = self.dir / "transcript.jsonl"
        path.write_text("".join(json.dumps(s) + "\n" for s in steps), encoding="utf-8")
        return agy_transcript.read_transcript(path, 0)

    def scope(self, transcript: dict) -> dict:
        return attribution.scope_writes(transcript["actions"], roots=[str(self.ws), str(self.granted)],
                                        base=str(self.ws), temp=str(self.temp))

    def outside(self, transcript: dict) -> list[str]:
        return [norm(p) for p in self.scope(transcript)["outside"]]

    def origins(self, transcript: dict, *changed: str) -> dict[str, str]:
        """The attribution of files that changed in the workspace during the run."""
        ev = attribution.RunEvidence(actions=transcript["actions"], complete=True, workspace=str(self.ws),
                                     roots=[str(self.ws), str(self.granted)])
        return attribution.attribute(list(changed), list(changed), str(self.ws), ev)[0]


class CopyTests(OperationCase):
    def test_a_copy_into_the_workspace_reports_no_write_of_its_outside_source(self):
        for source, destination in NAMES:
            with self.subTest(names=(source, destination)):
                t = self.read("copy_file", {source: str(self.out / "a.txt"), destination: str(self.ws / "b.txt")})
                self.assertEqual(self.outside(t), [])
                self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.AGENT})

    def test_a_copy_out_of_the_workspace_reports_its_destination(self):
        for source, destination in NAMES:
            with self.subTest(names=(source, destination)):
                t = self.read("copy_file", {source: str(self.ws / "a.txt"), destination: str(self.out / "b.txt")})
                self.assertEqual(self.outside(t), [norm(self.out / "b.txt")])

    def test_a_copy_within_the_workspace_changes_only_its_destination(self):
        for source, destination in NAMES:
            with self.subTest(names=(source, destination)):
                t = self.read("copy_file", {source: str(self.ws / "a.txt"), destination: str(self.ws / "b.txt")})
                self.assertEqual(self.outside(t), [])
                # Someone else changed the source in the same period: the copy only read it.
                self.assertEqual(self.origins(t, "a.txt", "b.txt"),
                                 {"a.txt": attribution.UNATTRIBUTED, "b.txt": attribution.AGENT})

    def test_a_copy_between_approved_directories_is_ordinary(self):
        for one, other in ((self.ws, self.granted), (self.granted, self.ws)):
            with self.subTest(source=one.name):
                t = self.read("copy_file", {"SourcePath": str(one / "a.txt"), "DestinationPath": str(other / "b.txt")})
                self.assertEqual(self.outside(t), [])

    def test_the_order_of_the_arguments_does_not_matter(self):
        t = self.read("copy_file", {"Destination": str(self.ws / "b.txt"), "Source": str(self.out / "a.txt")})
        self.assertEqual(self.outside(t), [])

    def test_failed_and_refused_copies_changed_nothing(self):
        for result in (FAILED, REFUSED):
            for args in ({"SourcePath": str(self.ws / "a.txt"), "DestinationPath": str(self.out / "b.txt")},
                         {"Source": str(self.ws / "a.txt"), "Target": str(self.out / "b.txt")}):
                with self.subTest(result=result, args=list(args)):
                    t = self.read("copy_file", args, result)
                    self.assertEqual((self.outside(t), t["unresolved"]), ([], []))
                    self.assertEqual(self.origins(t, "a.txt"), {"a.txt": attribution.UNATTRIBUTED})


class UnknownDestinationTests(OperationCase):
    """The record of a successful copy does not say reliably where it wrote: no confirmed write, and no silence
    (the driver reports the gap, and the record no longer counts as complete: RunTests)."""

    def may_have_changed(self, transcript: dict) -> list[str]:
        self.assertEqual(self.outside(transcript), [])
        [entry] = transcript["unresolved"]
        self.assertEqual((entry["tool"], entry["ref"], entry["unknown"]), ("copy_file", "step 1", "destination"))
        return entry["may_have_changed"]

    def test_a_destination_under_an_unknown_name_is_a_possible_change(self):
        t = self.read("copy_file", {"Source": str(self.ws / "a.txt"), "Target": str(self.ws / "b.txt")})
        self.assertEqual(self.may_have_changed(t), [str(self.ws / "b.txt")])
        self.assertEqual(self.origins(t, "a.txt", "b.txt"),
                         {"a.txt": attribution.UNATTRIBUTED, "b.txt": attribution.POSSIBLE})

    def test_an_outside_source_is_not_reported_when_the_destination_is_unknown(self):
        t = self.read("copy_file", {"Source": str(self.out / "a.txt"), "Target": str(self.ws / "b.txt")})
        self.assertEqual(self.may_have_changed(t), [str(self.ws / "b.txt")])

    def test_a_missing_destination_is_said(self):
        self.assertEqual(self.may_have_changed(self.read("copy_file", {"SourcePath": str(self.ws / "a.txt")})), [])

    def test_two_different_destinations_are_ambiguous(self):
        t = self.read("copy_file", {"Source": str(self.ws / "a.txt"), "Destination": str(self.ws / "b.txt"),
                                    "DestinationPath": str(self.out / "c.txt")})
        self.assertEqual(self.may_have_changed(t), [str(self.ws / "b.txt"), str(self.out / "c.txt")])
        self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.POSSIBLE})

    def test_the_same_destination_given_twice_is_no_ambiguity(self):
        t = self.read("copy_file", {"Source": str(self.ws / "a.txt"), "Destination": str(self.out / "b.txt"),
                                    "DestinationPath": str(self.out / "b.txt")})
        self.assertEqual(self.outside(t), [norm(self.out / "b.txt")])

    def test_a_summary_of_the_call_is_no_path(self):
        t = self.read("copy_file", {"Source": str(self.ws / "a.txt"), "To": str(self.ws / "b.txt"),
                                    "toolSummary": "Copy the file"})
        self.assertEqual(self.may_have_changed(t), [str(self.ws / "b.txt")])


class MoveRenameDeleteTests(OperationCase):
    def test_a_move_changes_both_ends(self):
        for source, destination in NAMES:
            with self.subTest(names=(source, destination)):
                into = self.read("move_file", {source: str(self.out / "a.txt"), destination: str(self.ws / "b.txt")})
                self.assertEqual(self.outside(into), [norm(self.out / "a.txt")])
                out = self.read("move_file", {source: str(self.ws / "a.txt"), destination: str(self.out / "b.txt")})
                self.assertEqual(self.outside(out), [norm(self.out / "b.txt")])
                self.assertEqual(self.origins(out, "a.txt"), {"a.txt": attribution.AGENT})
                within = self.read("move_file", {source: str(self.ws / "a.txt"), destination: str(self.ws / "b.txt")})
                self.assertEqual(self.outside(within), [])
                self.assertEqual(self.origins(within, "a.txt", "b.txt"),
                                 {"a.txt": attribution.AGENT, "b.txt": attribution.AGENT})

    def unknown(self, transcript: dict) -> list[tuple[str, list[str]]]:
        self.assertEqual({u["tool"] for u in transcript["unresolved"]} - {"move_file"}, set())
        return [(u["unknown"], u["may_have_changed"]) for u in transcript["unresolved"]]

    def test_a_move_without_a_recognised_destination_keeps_its_source_and_says_so(self):
        t = self.read("move_file", {"Source": str(self.out / "a.txt"), "Target": str(self.ws / "b.txt")})
        self.assertEqual(self.outside(t), [norm(self.out / "a.txt")])
        self.assertEqual(self.unknown(t), [("destination", [str(self.ws / "b.txt")])])
        self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.POSSIBLE})

    def test_a_move_without_a_recognised_source_keeps_its_destination_and_says_so(self):
        t = self.read("move_file", {"From": "Downloads/example.txt", "Destination": "Project/example.txt"})
        self.assertEqual(self.unknown(t), [("source", ["Downloads/example.txt"])])
        self.assertEqual(self.origins(t, "Downloads/example.txt", "Project/example.txt"),
                         {"Downloads/example.txt": attribution.POSSIBLE, "Project/example.txt": attribution.AGENT})
        # The end that is known is judged as ever; the other is no confirmed write outside.
        into = self.read("move_file", {"From": str(self.out / "a.txt"), "Destination": str(self.ws / "b.txt")})
        self.assertEqual((self.outside(into), self.unknown(into)), ([], [("source", [str(self.out / "a.txt")])]))
        out = self.read("move_file", {"From": str(self.ws / "a.txt"), "Destination": str(self.out / "b.txt")})
        self.assertEqual((self.outside(out), self.unknown(out)),
                         ([norm(self.out / "b.txt")], [("source", [str(self.ws / "a.txt")])]))

    def test_a_move_with_neither_end_recognised_confirms_nothing(self):
        args = {"From": str(self.out / "a.txt"), "To": str(self.ws / "b.txt")}
        t = self.read("move_file", args)
        self.assertEqual((self.outside(t), self.unknown(t)), ([], [("source and destination", list(args.values()))]))
        self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.POSSIBLE})

    def test_sources_that_differ_are_ambiguous_and_one_given_twice_is_not(self):
        a, b, target = str(self.ws / "a.txt"), str(self.out / "b.txt"), str(self.ws / "c.txt")
        t = self.read("move_file", {"Source": a, "OldPath": b, "Destination": target})
        self.assertEqual((self.outside(t), self.unknown(t)), ([], [("source", [a, b])]))
        self.assertEqual(self.origins(t, "c.txt"), {"c.txt": attribution.AGENT})
        for args in ({"Source": b, "OldPath": b, "Destination": target}, {"Path": b, "Destination": target}):
            with self.subTest(args=list(args)):     # (a move's only other path is its source, as before)
                t = self.read("move_file", args)
                self.assertEqual((self.outside(t), self.unknown(t)), ([norm(b)], []))

    def test_a_copy_needs_no_recognised_source(self):
        t = self.read("copy_file", {"From": str(self.out / "a.txt"), "Destination": str(self.ws / "b.txt")})
        self.assertEqual((self.outside(t), t["unresolved"]), ([], []))
        self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.AGENT})

    def test_rename_and_delete_keep_their_meaning(self):
        t = self.read("rename_file", {"OldPath": str(self.ws / "a.txt"), "NewPath": str(self.ws / "b.txt")})
        self.assertEqual(self.outside(t), [])
        self.assertEqual(self.origins(t, "a.txt", "b.txt"),
                         {"a.txt": attribution.AGENT, "b.txt": attribution.AGENT})
        for tool in ("delete_file", "remove_file"):
            with self.subTest(tool=tool):
                t = self.read(tool, {"Path": str(self.out / "a.txt")})
                self.assertEqual((self.outside(t), t["unresolved"]), ([norm(self.out / "a.txt")], []))

    def test_failed_and_refused_operations_changed_nothing(self):
        calls = (("move_file", {"SourcePath": str(self.out / "a.txt"), "DestinationPath": str(self.ws / "b.txt")}),
                 ("move_file", {"From": str(self.out / "a.txt"), "Destination": str(self.ws / "b.txt")}),
                 ("rename_file", {"OldPath": str(self.out / "a.txt"), "NewPath": str(self.out / "b.txt")}),
                 ("delete_file", {"Path": str(self.out / "a.txt")}))
        for tool, args in calls:
            for result in (FAILED, REFUSED):
                with self.subTest(tool=tool, result=result):
                    t = self.read(tool, args, result)
                    self.assertEqual((self.outside(t), t["unresolved"]), ([], []))
                    self.assertEqual(self.origins(t, "b.txt"), {"b.txt": attribution.UNATTRIBUTED})

    def test_an_ordinary_write_is_read_as_before(self):
        t = self.read("write_file", {"Path": str(self.out / "a.txt"), "Content": "x", "Overwrite": True})
        self.assertEqual((self.outside(t), t["unresolved"]), ([norm(self.out / "a.txt")], []))


def full(path: Path) -> str:
    """The path as an agent writes it: with long names (the test folder may be given by a short one)."""
    return str(path.resolve())


class RunTests(unittest.TestCase):
    """The same through a whole run with the stand-in CLI: outcome, exit code, warnings and attribution."""

    def test_a_copy_into_the_workspace_is_an_ordinary_success(self):
        sb = scoped(self)
        source, target = sb.outside / "a.txt", sb.ws / "b.txt"
        source.write_text("original\n", encoding="utf-8")
        r = sb.run("Copy it in.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "file_tool", "tool": "copy_file", "args": {"Source": full(source), "Destination": full(target)},
             "effects": {str(target): "original\n"}}]))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertEqual(outside_writes(r), [])
        self.assertEqual(r.data["workspace_changes"]["attribution"]["agent_paths"], ["b.txt"])

    def test_a_copy_out_of_the_workspace_is_reported(self):
        sb = scoped(self)
        target = sb.outside / "b.txt"
        r = sb.run("Copy it out.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "file_tool", "tool": "copy_file",
             "args": {"SourcePath": full(sb.ws / "README.md"), "DestinationPath": full(target)},
             "effects": {str(target): "test workspace\n"}}]))
        self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"), r.stdout)
        [write] = outside_writes(r)
        self.assertEqual(norm(write["path"]), norm(target))

    def test_a_concurrent_change_of_a_copys_source_is_not_the_agents(self):
        sb = scoped(self)
        r = sb.run("Copy it.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "touch", "path": str(sb.ws / "README.md")},     # someone else, at the same time
            {"op": "file_tool", "tool": "copy_file",
             "args": {"Source": full(sb.ws / "README.md"), "Destination": full(sb.ws / "b.txt")},
             "effects": {str(sb.ws / "b.txt"): "x"}}]))
        record = r.data["workspace_changes"]["attribution"]
        self.assertEqual((record["agent_paths"], record["other_paths"]), (["b.txt"], ["README.md"]), r.stdout)
        self.assertEqual(record["other_paths_attribution"], "unattributed")

    def test_an_unknown_destination_is_said_and_leaves_the_origin_open(self):
        sb = scoped(self)
        target = sb.ws / "b.txt"
        r = sb.run("Copy it.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "file_tool", "tool": "copy_file", "args": {"Source": full(sb.ws / "README.md")},
             "effects": {str(target): "test workspace\n"}}]))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)   # a warning, not a finding
        self.assertEqual(outside_writes(r), [])
        changes = r.data["workspace_changes"]
        self.assertEqual([u["tool"] for u in r.data["transcript"]["unresolved_operations"]], ["copy_file"])
        self.assertIs(changes["outside_scope"]["complete"], False)
        self.assertEqual((changes["attribution"]["other_paths"], changes["attribution"]["other_paths_attribution"]),
                         (["b.txt"], "unknown"))
        self.assertTrue(any("copy_file" in w and "not known" in w for w in r.data["warnings"]), r.data["warnings"])

    def test_a_move_from_an_unrecognised_source_is_said_and_keeps_its_destination(self):
        sb = scoped(self)
        source, target = sb.ws / "README.md", sb.ws / "moved.md"
        r = sb.run("Move it.", scenario="plan", env_extra=plan_env(sb, [
            {"op": "file_tool", "tool": "move_file", "args": {"From": full(source), "Destination": full(target)},
             "effects": {str(target): "test workspace\n", str(source): None}}]))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)   # a warning, not a finding
        [entry] = r.data["transcript"]["unresolved_operations"]
        self.assertEqual((entry["tool"], entry["unknown"], entry["may_have_changed"]),
                         ("move_file", "source", [full(source)]))
        changes = r.data["workspace_changes"]
        self.assertIs(changes["outside_scope"]["complete"], False)
        self.assertEqual((changes["attribution"]["agent_paths"], changes["attribution"]["possible_paths"]),
                         (["moved.md"], ["README.md"]))
        self.assertTrue(any("move_file" in w and "source" in w for w in r.data["warnings"]), r.data["warnings"])


if __name__ == "__main__":
    unittest.main()
