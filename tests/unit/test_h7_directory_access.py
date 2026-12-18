"""H7 (xagent 0.10.0): directories granted when a Neon conversation is resumed, terminal writes that
fail behind a successful exit code, and requests to run outside agy's terminal sandbox.

Live findings these tests encode (docs/test-reports/2026-12-18-h7-h3-h6.md):
- N1/N2, agy 1.6.0: on a resumed conversation, a directory given with --add-dir was readable but
  not writable for the sandboxed terminal, while agy's file tools wrote to it.
- N3: session-only write_file allow rules for the authorised directories made the resumed
  terminal write to the previously failing and the newly granted directory; a never-granted
  directory stayed refused.
- N1/N2 and pilot run ac49: "Set-Content ...; Write-Output ..." exited 0 after a refused write.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests.helpers import import_lib, remove_tree

agy = import_lib("drivers.agy")
agy_transcript = import_lib("drivers.agy_transcript")
base = import_lib("drivers.base")
codex_events = import_lib("drivers.codex_events")
diagnostics = import_lib("diagnostics")

DEVELOP = ["--mode", "auto", "--sandbox", "--disable-slash-commands",
           "--settings", '{"permissions":{"allow":["read_url(*)"]}}']
READ_ONLY = ["--mode", "plan", "--sandbox", "--settings", '{"permissions":{"allow":["read_url(*)"]}}']

# The output agy 1.6.0 recorded for N1 step 6 (exit code 0), shortened to its structure.
PS_RECORD = ("Command exited with code 0.\n\nCommand output:\n"
             "Set-Content : Access to the path 'C:\\Users\\Daniel Xianzhao \r\nXia\\fixture\\d\\term.txt' is \r\n"
             "denied.\r\nAt line:1 char:300\r\n+ ... } catch {}; Set-Content -LiteralPath 'C:\\Users\\Ag ...\r\n"
             "+                 ~~~~~~~~~~~~~~~~~~~~~~\r\n"
             "    + CategoryInfo          : PermissionDenied: (C:\\Users\\Daniel...term.txt:String) [Set-Content], "
             "Unauthorized \r\n   AccessException\r\n"
             "    + FullyQualifiedErrorId : GetContentWriterUnauthorizedAccessError,Microsoft.PowerShell.Commands."
             "SetContentCommand\r\n \r\nps-step-finished\r\n")


def invocation(profile, conversation_id, add_dirs, workspace):
    return base.Invocation(model="gemini-4-neon-high", effort=None, profile_args=list(profile), add_dirs=list(add_dirs),
                           conversation_id=conversation_id, timeout_s=480, workspace=Path(workspace),
                           run_dir=Path(workspace))


def settings_of(argv):
    assert argv.count("--settings") == 1
    return json.loads(argv[argv.index("--settings") + 1])


class SessionWriteRulesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="xagent-h7-"))
        self.addCleanup(remove_tree, self.root)
        self.ws, self.a, self.b = (str(self.root / n) for n in ("ws", "a", "b"))

    def argv(self, profile=DEVELOP, conversation_id="conv-1", add_dirs=None):
        inv = invocation(profile, conversation_id, [self.a, self.b] if add_dirs is None else add_dirs, self.ws)
        return agy.AgyDriver().build_command(["agy"], inv, "PROMPT")

    def test_a_resumed_develop_run_gets_rules_for_exactly_its_authorised_directories(self):
        allow = settings_of(self.argv())["permissions"]["allow"]
        expected = [f"write_file({p.replace(chr(92), '/')})" for p in (self.ws, self.a, self.b)]
        self.assertEqual(allow, ["read_url(*)", *expected])
        self.assertNotIn(f"write_file({str(self.root).replace(chr(92), '/')})", allow)   # never a parent

    def test_a_new_conversation_gets_no_rules(self):
        # N1: a new conversation's terminal writes to the workspace and --add-dir folders already.
        self.assertEqual(settings_of(self.argv(conversation_id=None))["permissions"]["allow"], ["read_url(*)"])

    def test_the_read_only_profile_gets_no_rules(self):
        self.assertEqual(settings_of(self.argv(profile=READ_ONLY))["permissions"]["allow"], ["read_url(*)"])

    def test_without_the_sandbox_no_rules(self):
        argv = self.argv(profile=["--mode", "auto"])
        self.assertNotIn("--settings", argv)

    def test_the_profiles_own_rules_are_kept(self):
        profile = ["--mode", "auto", "--sandbox", "--settings",
                   '{"permissions":{"allow":["read_url(example.org)"],"deny":["write_file(C:/secret)"],'
                   '"ask":["read_url(x.org)"]}}']
        settings = settings_of(self.argv(profile=profile))["permissions"]
        self.assertEqual(settings["deny"], ["write_file(C:/secret)"])
        self.assertEqual(settings["ask"], ["read_url(x.org)"])
        self.assertEqual(settings["allow"][0], "read_url(example.org)")
        self.assertEqual(len(settings["allow"]), 4)

    def test_a_profile_without_settings_gets_one(self):
        settings = settings_of(self.argv(profile=["--mode", "accept-edits", "--sandbox"]))
        self.assertEqual(len(settings["permissions"]["allow"]), 3)

    def test_a_path_that_would_change_the_rule_is_left_out(self):
        odd = str(self.root / "Program Files (x86)")
        rules, skipped = agy.sandbox_write_rules([self.ws, odd, "relative/dir"])
        self.assertEqual(rules, [f"write_file({self.ws.replace(chr(92), '/')})"])
        self.assertEqual(skipped, [odd, "relative/dir"])

    def test_duplicate_directories_give_one_rule(self):
        rules, _ = agy.sandbox_write_rules([self.ws, self.ws])
        self.assertEqual(len(rules), 1)

    def test_access_profiles_still_may_not_allow_writes(self):
        problem = agy.AgyDriver.check_profile_args(
            ["--settings", '{"permissions":{"allow":["write_file(C:/x)"]}}'])
        self.assertIn("not allowed", problem)


class WriteRefusalTests(unittest.TestCase):
    def test_powershell_error_record_with_a_wrapped_path(self):
        found = diagnostics.write_refusals(PS_RECORD)
        self.assertEqual(len(found), 1)                      # one record, two matching lines
        self.assertEqual(found[0]["signature"], "powershell_error_record")
        self.assertEqual(found[0]["path"], "C:\\Users\\Daniel Xianzhao Xia\\fixture\\d\\term.txt")

    def test_powershell_concise_error(self):
        found = diagnostics.write_refusals("Set-Content: Access to the path 'C:\\x\\y.txt' is denied.\ndone\n")
        self.assertEqual([(f["signature"], f["path"]) for f in found], [("powershell_error", "C:\\x\\y.txt")])

    def test_python_traceback(self):
        text = ("Traceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n"
                "PermissionError: [Errno 13] Permission denied: '../review/n1.png'\n")
        found = diagnostics.write_refusals(text)
        self.assertEqual([(f["signature"], f["path"]) for f in found], [("python_traceback", "../review/n1.png")])

    def test_other_shells_and_runtimes(self):
        text = ("Access is denied.\n"
                "cp: cannot create regular file 'out/a.txt': Permission denied\n"
                "bash: out/b.txt: Read-only file system\n"
                "Error: EACCES: permission denied, open 'out/c.txt'\n"
                "Unhandled exception. System.UnauthorizedAccessException: Access to the path 'C:\\d.txt' is denied.\n")
        found = [(f["signature"], f["path"]) for f in diagnostics.write_refusals(text)]
        self.assertEqual(found, [("cmd_access_denied", None), ("posix_permission_denied", "out/a.txt"),
                                 ("posix_permission_denied", "out/b.txt"), ("node_permission_error", "out/c.txt"),
                                 ("dotnet_unauthorized_access", "C:\\d.txt")])

    def test_mentions_descriptions_and_test_names_are_not_failures(self):
        for text in (
            "Earlier the copy failed: Access to the path 'C:\\x' is denied. It works now.\n",
            "test_permission_error_is_reported (tests.test_io) ... ok\nRan 1 test\n\nOK\n",
            "PermissionError: [Errno 13] Permission denied: 'x'   <- the message the tool shows\n",   # no traceback
            "Traceback (most recent call last):\nValueError: bad value\n",
            "    + CategoryInfo          : ObjectNotFound: (x:String) [Get-Item], ItemNotFoundException\n",
            "log: 'Access is denied.' was the old message\n",
            "## Notes\n- `cp: x: Permission denied` happened in Phase 2\n",
        ):
            self.assertEqual(diagnostics.write_refusals(text), [], text)

    def test_the_finding_says_whether_the_command_names_the_path(self):
        found = diagnostics.write_refusals("Access is denied.\nTraceback (most recent call last):\n"
                                           "PermissionError: [Errno 13] Permission denied: 'C:\\b\\x.txt'\n")
        finding = diagnostics.refusal_finding(found, "copy a C:\\b\\x.txt", 0)
        self.assertEqual((finding["kind"], finding["basis"]), ("permission", "command_output"))
        self.assertTrue(finding["path_in_command"])
        self.assertIn("exited with code 0", finding["detail"])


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


class TranscriptTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-h7t-"))
        self.addCleanup(remove_tree, self.dir)

    def read(self, rows):
        path = self.dir / "transcript.jsonl"
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8", newline="\n")
        transcript = agy_transcript.read_transcript(path, 0)
        return transcript, *agy_transcript.transcript_findings(transcript, "gemini-4-neon-high")

    def test_a_refused_write_behind_exit_code_0_is_a_limitation(self):
        cmd = "Set-Content -LiteralPath 'C:\\fixture\\d\\term.txt' -Value 'x'; Write-Output 'ps-step-finished'"
        _, findings, summary = self.read([step(1, call("run_command", CommandLine=cmd, BypassSandbox=False)),
                                          result(2, content=PS_RECORD, exit_code=0)])
        refused = [f for f in findings if f["basis"] == "command_output"]
        self.assertEqual(len(refused), 1)
        self.assertEqual(refused[0]["kind"], "permission")
        self.assertEqual(summary["soft_failures"], 1)
        self.assertEqual(summary["sandbox"]["bypass_requested"], 0)
        self.assertEqual(summary["sandbox"]["commands"], 1)

    def test_read_only_commands_and_failed_commands_are_not_read(self):
        rows = [step(1, call("run_command", CommandLine="Get-Content notes.md")), result(2, content=PS_RECORD, exit_code=0),
                step(3, call("run_command", CommandLine="copy a b")), result(4, content=PS_RECORD, exit_code=1)]
        _, findings, summary = self.read(rows)
        self.assertEqual([f for f in findings if f["basis"] == "command_output"], [])
        self.assertNotIn("soft_failures", summary)

    def test_an_untied_result_is_not_read(self):
        rows = [step(1, call("run_command", CommandLine="copy a b"), call("run_command", CommandLine="copy c d")),
                result(2, content=PS_RECORD, exit_code=0)]                   # one result for two calls
        _, findings, _ = self.read(rows)
        self.assertEqual([f for f in findings if f["basis"] == "command_output"], [])

    def test_requests_to_leave_the_sandbox_are_visible_with_their_outcome(self):
        rows = [step(1, call("run_command", CommandLine="copy a C:\\elsewhere", BypassSandbox=True)),
                result(2, content="Command exited with code 0.", exit_code=0),
                step(3, call("run_command", CommandLine="copy b C:\\elsewhere", BypassSandbox="true")),
                result(4, status="ERROR", error="permission check failed: user denied permission"),
                step(5, call("run_command", CommandLine="long job", BypassSandbox=True)),
                result(6, status="RUNNING")]
        _, findings, summary = self.read(rows)
        sandbox = summary["sandbox"]
        self.assertEqual(sandbox["bypass_requested"], 3)
        self.assertEqual(sandbox["bypass_outcomes"], {"executed": 1, "denied": 1, "started": 1})
        bypass = [f for f in findings if f["kind"] == "sandbox_bypass"]
        self.assertEqual(len(bypass), 2)                                     # the denied one is a permission finding
        self.assertIn("'executed'", bypass[0]["detail"])
        self.assertIn("unverified", sandbox["basis"])

    def test_the_driver_warns_about_a_bypass(self):
        rows = [{"type": "USER_INPUT", "step_index": 0, "status": "DONE"},
                step(1, call("run_command", CommandLine="copy a C:\\x", BypassSandbox=True)),
                result(2, content="Command exited with code 0.", exit_code=0)]
        conv = "11111111-2222-3333-4444-555555555555"
        path = self.dir / conv / "transcript.jsonl"
        path.parent.mkdir()
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8", newline="\n")
        ctx = base.ReadContext(options={"transcript_path": str(self.dir / "{conversation_id}" / "transcript.jsonl")},
                               requested_model="gemini-4-neon-high", requested_effort=None, conversation_id=None,
                               before={}, run_dir=self.dir, returncode=0, timed_out=False)
        out = json.dumps({"conversation_id": conv, "status": "SUCCESS", "response": "done", "duration_seconds": 1,
                          "num_turns": 1, "usage": {}})
        report = agy.AgyDriver().read_output(out, ctx)
        self.assertTrue(any("outside its terminal sandbox" in w for w in report.warnings))
        self.assertTrue(any(l["kind"] == "sandbox_bypass" for l in report.limitations))


class CodexTests(unittest.TestCase):
    def actions(self, item):
        events = [{"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"},
                  {"type": "item.completed", "item": item}, {"type": "turn.completed", "usage": {}}]
        reading, _, _ = codex_events.read_stream("\n".join(json.dumps(e) for e in events), [])
        return reading.actions(final_ok=True)

    def test_a_refused_write_behind_exit_code_0(self):
        out = self.actions({"id": "item_1", "type": "command_execution", "status": "completed", "exit_code": 0,
                            "command": "powershell.exe -Command \"Copy-Item a ../review/a.png; echo ok\"",
                            "aggregated_output": PS_RECORD})
        found = [l for l in out["limitations"] if l["basis"] == "command_output"]
        self.assertEqual(len(found), 1)
        self.assertIn("[item_1]", found[0]["detail"])

    def test_read_only_commands_are_not_read(self):
        out = self.actions({"id": "item_1", "type": "command_execution", "status": "completed", "exit_code": 0,
                            "command": "powershell.exe -Command \"Get-Content log.txt\"", "aggregated_output": PS_RECORD})
        self.assertEqual(out["limitations"], [])


if __name__ == "__main__":
    unittest.main()
