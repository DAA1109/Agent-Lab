"""Successful runs: result format, run records, prompt fidelity, transports, encoding."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.helpers import CHARTER, Sandbox, import_lib

AWKWARD = ('He said "hi" & it\'s $5 (100%) a|b <ok> `tick`\n'
           'C:\\path\\ and \\"quoted\\" %PATH% !VAR! ^caret\ttab\n'
           '\u4e2d\u6587 \u2713 \U0001F600 caf\u00e9\n'
           'ends with a backslash\\')


class SuccessTests(unittest.TestCase):
    def test_result_and_record(self):
        sb = Sandbox(self)
        r = sb.run("Do the task.")
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual(d["schema"], "xagent.result/11")
        self.assertEqual((d["outcome"], d["agent"], d["model"], d["access"]),
                         ("success", "neon", "gemini-4-neon-high", "develop"))
        self.assertEqual(d["agent_status"], "SUCCESS")
        self.assertTrue(d["conversation_id"])
        self.assertEqual(d["limitations"], [])
        self.assertEqual((d["task_status"], d["requirements"], d["outcome_reasons"]), ("completed", [], []))
        self.assertIsNone(d["error"])
        self.assertEqual(d["usage"]["total_tokens"], 15)
        self.assertEqual(d["transcript"]["steps"], 2)
        self.assertEqual(d["transcript"]["models"], ["gemini-4-neon-high"])
        self.assertEqual(d["versions"]["agent_cli"], "1.5.30-fake")
        self.assertEqual(d["versions"]["charter"]["version"], "10")
        self.assertTrue(d["workspace_changes"]["tracked"])
        self.assertEqual(d["workspace_changes"]["changed_count"], 0)

        run_dir = sb.run_dir(r)
        for name in ("brief.md", "prompt.md", "invocation.json", "stdout.raw", "stderr.txt",
                     "result.json", "response.md"):
            self.assertTrue((run_dir / name).is_file(), name)
        prompt = (run_dir / "prompt.md").read_text(encoding="utf-8")
        self.assertTrue(prompt.startswith("# Operating charter (v10)"))
        self.assertTrue(prompt.endswith("# Task brief\n\nDo the task.\n"))
        invocation = json.loads((run_dir / "invocation.json").read_text(encoding="utf-8"))
        self.assertNotIn("Do the task.", json.dumps(invocation))  # the prompt is not repeated there
        index = (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(index[-1])["run_id"], d["run_id"])

    def test_awkward_text_reaches_the_agent_unchanged(self):
        sb = Sandbox(self)
        r = sb.run(AWKWARD, "--no-charter", scenario="echo")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(sb.fake_argv()["parsed"]["-p"], AWKWARD)
        self.assertEqual(r.data["response"], AWKWARD)

    def test_prompt_starting_with_a_dash_is_not_read_as_a_flag(self):
        sb = Sandbox(self)
        r = sb.run("- item one\n- item two", "--no-charter", scenario="echo")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["response"], "\n- item one\n- item two")

    def test_charter_is_prepended_to_the_brief(self):
        sb = Sandbox(self)
        r = sb.run("Review module X.", scenario="echo")
        prompt = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        self.assertEqual(r.data["response"], prompt)
        # Since charter v9 (0.12.0) an ordinary prompt carries every section except the Restricted Mode one, which
        # reaches only a consultation xagent started.
        charter = CHARTER.read_text(encoding="utf-8")
        ordinary = import_lib("config").charter_for(charter, consultation=False)
        self.assertTrue(prompt.startswith(ordinary.strip()))
        self.assertNotIn("## Restricted Mode: consultation only", prompt)

    def test_file_transport_round_trip(self):
        sb = Sandbox(self)
        r = sb.run("z" * 40_000, "--no-charter", scenario="write_file_mode")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["transport"], "file")
        run_dir = sb.run_dir(r)
        stored = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(stored["response"], (run_dir / "prompt.md").read_text(encoding="utf-8"))
        add_dirs = sb.fake_argv()["parsed"]["--add-dir"]
        self.assertTrue(any(Path(p).resolve() == run_dir.resolve() for p in add_dirs))

    def test_output_is_utf8_whatever_the_code_page(self):
        sb = Sandbox(self)
        r = sb.run(scenario="unicode")  # the helper decodes stdout strictly as UTF-8
        self.assertEqual(r.code, 0, r.stdout)
        self.assertIn("\u4f60\u597d\u4e16\u754c", r.data["response"])
        self.assertIn("\U0001F600", r.data["response"])

    def test_large_response_is_truncated_on_stdout_only(self):
        sb = Sandbox(self)
        r = sb.run(scenario="large")
        self.assertTrue(r.data["response_truncated"])
        self.assertIn("truncated", r.data["response"])
        full = sb.xagent("show", r.data["run_id"], "--part", "response").stdout
        stored = json.loads((sb.run_dir(r) / "result.json").read_text(encoding="utf-8"))
        self.assertFalse(stored["response_truncated"])
        self.assertEqual(full, stored["response"])
        self.assertGreater(len(full), 50_000)


if __name__ == "__main__":
    unittest.main()
