"""How agy tool results are tied to their tool calls (xagent 0.8.0, review of H5).

agy's transcripts carry no tool-call identifiers: a PLANNER_RESPONSE step lists its calls, and
one GENERIC result step per call follows, in the calls' order (all 148 call steps of the 15
conversations xagent's records reference). pair_results trusts that order only after checking it,
and a result that cannot be tied to its call reliably leaves the call's outcome unknown, so it can
never confirm that the agent changed a file. Codex's events carry item ids.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import import_lib, remove_tree

attribution = import_lib("attribution")
agy_transcript = import_lib("drivers.agy_transcript")
codex_events = import_lib("drivers.codex_events")

DENIED = "permission check failed for write_file {}: user denied permission"


def call(name, **args):
    return {"name": name, "args": {k: json.dumps(v) for k, v in args.items()}}


def step(index, *calls):
    return {"type": "PLANNER_RESPONSE", "step_index": index, "tool_calls": list(calls)}


def result(index, status="DONE", content="", error=None, exit_code=None):
    r = {"type": "GENERIC", "step_index": index, "status": status, "content": content}
    if error is not None:
        r["error"] = error
    if exit_code is not None:
        r["exit_code"] = exit_code
    return r


def edited(path):
    return f"The following changes were made by the edit_file tool to: {path}\n[diff]"


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.ws = Path(tempfile.mkdtemp(prefix="xagent-pair-"))
        self.addCleanup(remove_tree, self.ws)
        self.a, self.b = str(self.ws / "a.md"), str(self.ws / "b.md")

    def actions(self, item, results):
        paired, how, problem = agy_transcript.pair_results(item, results)
        actions, _ = agy_transcript.tool_call_actions(item, paired, "step 1", how)
        return actions, how, problem

    def classes(self, actions, changed=("a.md", "b.md")):
        ev = attribution.RunEvidence(actions=actions, complete=True, workspace=str(self.ws), roots=[str(self.ws)])
        classes, record = attribution.attribute(list(changed), list(changed), str(self.ws), ev)
        return classes, record

    # the step's results cannot be used at all ------------------------------------------------

    def test_a_missing_result_leaves_every_outcome_unknown(self):
        """Fewer results than calls: no partial pairing, since any call's result may be the missing one."""
        item = step(1, call("write_file", Path=self.a), call("write_file", Path=self.b))
        actions, how, problem = self.actions(item, [result(2, content="Created file.")])
        self.assertEqual(how, ["unpaired", "unpaired"])
        self.assertIn("1 result step(s) for 2 tool call(s)", problem)
        self.assertEqual([a.outcome for a in actions], ["unknown", "unknown"])
        classes, _ = self.classes(actions)
        self.assertEqual(classes, {"a.md": "possible", "b.md": "possible"})   # never "agent"

    def test_results_not_numbered_after_the_call_step(self):
        item = step(1, call("write_file", Path=self.a), call("write_file", Path=self.b))
        _, how, problem = self.actions(item, [result(3, content="Created file."), result(4, content="Created file.")])
        self.assertEqual(how, ["unpaired", "unpaired"])
        self.assertIn("not numbered directly after", problem)

    def test_a_command_result_in_a_file_tools_place(self):
        """Only a command's result has an exit_code: one before a write means the order is off."""
        item = step(1, call("write_file", Path=self.a), call("run_command", CommandLine="npm test"))
        actions, how, problem = self.actions(item, [result(2, exit_code="0"), result(3, content="Created file.")])
        self.assertEqual(how, ["unpaired", "unpaired"])
        self.assertIn("result 1 does not match", problem)
        self.assertEqual(self.classes(actions)[0]["a.md"], "possible")

    def test_edit_results_naming_each_others_files(self):
        item = step(1, call("edit_file", Path=self.a), call("edit_file", Path=self.b))
        _, how, problem = self.actions(item, [result(2, content=edited(self.b)), result(3, content=edited(self.a))])
        self.assertEqual(how, ["unpaired", "unpaired"])
        self.assertIsNotNone(problem)

    # results that could be exchanged ---------------------------------------------------------

    def test_same_outcomes_keep_the_order(self):
        """Any exchange of identical outcomes changes nothing: both writes succeeded."""
        item = step(1, call("write_file", Path=self.a), call("write_file", Path=self.b),
                    call("update_steps", Steps=["x"]))
        actions, how, problem = self.actions(item, [result(2, content="Created file."),
                                                    result(3, content="Created file."), result(4, content="OK")])
        self.assertIsNone(problem)
        self.assertEqual(how, ["order", "order", "order"])
        self.assertEqual([(a.outcome, a.pairing) for a in actions], [("succeeded", "order")] * 2)
        self.assertEqual(self.classes(actions)[0], {"a.md": "agent", "b.md": "agent"})

    def test_different_outcomes_without_identification_are_ambiguous(self):
        """One write succeeded and one failed, and neither result names its file: which is which is unknown."""
        item = step(1, call("write_file", Path=self.a), call("write_file", Path=self.b))
        actions, how, _ = self.actions(item, [result(2, content="Created file."),
                                              result(3, status="ERROR", error="disk full")])
        self.assertEqual(how, ["ambiguous", "ambiguous"])
        self.assertEqual([a.outcome for a in actions], ["unknown", "unknown"])
        self.assertEqual(self.classes(actions)[0], {"a.md": "possible", "b.md": "possible"})

    def test_a_denial_naming_its_file_identifies_the_rest(self):
        item = step(1, call("write_file", Path=self.a), call("write_file", Path=self.b))
        actions, how, _ = self.actions(item, [result(2, content="Created file."),
                                              result(3, status="ERROR", error=DENIED.format(self.b))])
        self.assertEqual(how, ["order", "path"])
        self.assertEqual([a.outcome for a in actions], ["succeeded", "not_run"])
        classes, record = self.classes(actions)
        self.assertEqual(classes, {"a.md": "agent", "b.md": "unattributed"})
        self.assertEqual(record["files"]["b.md"]["attempts"][0]["pairing"], "path")

    def test_an_edit_result_naming_its_file_with_two_other_outcomes(self):
        """The rest are kept only if their own outcomes agree."""
        c = str(self.ws / "c.md")
        item = step(1, call("edit_file", Path=self.a), call("write_file", Path=self.b), call("write_file", Path=c))
        results = [result(2, content=edited(self.a)), result(3, content="Created file."),
                   result(4, status="ERROR", error="disk full")]
        actions, how, _ = self.actions(item, results)
        self.assertEqual(how, ["path", "ambiguous", "ambiguous"])
        self.assertEqual([a.outcome for a in actions], ["succeeded", "unknown", "unknown"])

    def test_a_read_result_naming_the_written_file_cannot_confirm_the_write(self):
        """The text of a read file, command output or a task description can name any file. If the
        results were exchanged, the write's place would hold the read's result, which names a.md."""
        item = step(1, call("write_file", Path=self.a), call("read_file", Path=self.b))
        results = [result(2, content=f"see {self.a} for details"), result(3, status="ERROR", error="disk full")]
        actions, how, _ = self.actions(item, results)
        self.assertEqual(how, ["ambiguous", "ambiguous"])
        self.assertEqual([a.outcome for a in actions], ["unknown"])
        self.assertEqual(self.classes(actions, ["a.md"])[0], {"a.md": "possible"})

    def test_a_result_naming_another_calls_file_too_is_not_identification(self):
        """An edit's diff may name another file; then neither result identifies that file's call."""
        item = step(1, call("edit_file", Path=self.a), call("write_file", Path=self.b))
        results = [result(2, content=edited(self.a) + f"\nimport {self.b}"), result(3, status="ERROR", error="disk full")]
        actions, how, _ = self.actions(item, results)
        self.assertEqual(how, ["ambiguous", "ambiguous"])

    def test_command_output_may_name_any_file(self):
        """A command's result (with its exit_code) is its own; its output naming a.md contradicts nothing."""
        item = step(1, call("write_file", Path=self.a), call("run_command", CommandLine="npm test"))
        actions, how, problem = self.actions(item, [result(2, content="Created file."),
                                                    result(3, content=f"checked {self.a}", exit_code="0")])
        self.assertIsNone(problem)
        self.assertEqual(how, ["order", "order"])
        self.assertEqual(self.classes(actions, ["a.md"])[0], {"a.md": "agent"})

    def test_a_single_call(self):
        actions, how, _ = self.actions(step(1, call("write_file", Path=self.a)), [result(2, content="Created file.")])
        self.assertEqual((how, actions[0].outcome), (["single"], "succeeded"))
        actions, how, _ = self.actions(step(1, call("edit_file", Path=self.a)), [result(2, content=edited(self.a))])
        self.assertEqual(how, ["path"])
        self.assertEqual(self.classes(actions, ["a.md"])[1]["files"]["a.md"]["evidence"][0]["pairing"], "path")

    def test_a_path_is_named_only_as_a_whole(self):
        self.assertTrue(agy_transcript._names_path("wrote c:/ws/a.md.", "C:\\ws\\a.md"))
        self.assertFalse(agy_transcript._names_path("wrote c:/ws/a.md.bak", "C:\\ws\\a.md"))
        self.assertFalse(agy_transcript._names_path("wrote c:/ws/a.mdx", "C:\\ws\\a.md"))

    # the transcript and Codex ----------------------------------------------------------------

    def test_the_transcript_reports_unpaired_steps(self):
        rows = [{"type": "USER_INPUT", "step_index": 0, "status": "DONE"},
                step(1, call("write_file", Path=self.a), call("write_file", Path=self.b)),
                result(2, content="Created file."),
                {"type": "PLANNER_RESPONSE", "step_index": 3, "status": "DONE"},
                step(4, call("write_file", Path=self.a)), result(5, content="Created file.")]
        path = self.ws / "transcript.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8", newline="\n")
        transcript = agy_transcript.read_transcript(path, 0)
        self.assertEqual(transcript["unpaired_steps"], 1)
        self.assertEqual(transcript["pairing"], {"unpaired": 2, "single": 1})
        self.assertEqual(transcript["pairing_problems"], ["step 1: 1 result step(s) for 2 tool call(s)"])
        _, summary = agy_transcript.transcript_findings(transcript, "gemini-4-neon-high")
        self.assertEqual(summary["unpaired_steps"], 1)

    def test_codex_actions_are_tied_by_item_id(self):
        events = [{"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"},
                  {"type": "item.completed", "item": {"id": "item_1", "type": "file_change", "status": "completed",
                                                      "changes": [{"path": self.a, "kind": "update"}]}},
                  {"type": "item.completed", "item": {"id": "item_2", "type": "command_execution",
                                                      "status": "completed", "exit_code": 0,
                                                      "command": "npm install", "aggregated_output": ""}},
                  {"type": "turn.completed", "usage": {}}]
        reading, unparsed, _ = codex_events.read_stream("\n".join(json.dumps(e) for e in events), [])
        self.assertEqual(unparsed, 0)
        actions = reading.actions(True)["actions"]
        self.assertEqual([(a.kind, a.ref, a.pairing) for a in actions],
                         [("file_edit", "item_1", "id"), ("command", "item_2", "id")])


if __name__ == "__main__":
    unittest.main()
