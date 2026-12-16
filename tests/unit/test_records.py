"""continue, show, list, agents and doctor."""

from __future__ import annotations

import unittest

from tests.helpers import Sandbox


class ContinueTests(unittest.TestCase):
    def test_follow_up_uses_the_same_conversation_and_settings(self):
        sb = Sandbox(self)
        first = sb.run("First task", "--access", "read-only", "--model", "gemini-4-neon-low")
        self.assertEqual(first.code, 0, first.stdout)
        brief = sb.brief("Please also check Y.", name="followup.md")
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(brief), scenario="echo")
        self.assertIn(r.code, (0, 10), r.stdout)
        parsed = sb.fake_argv()["parsed"]
        self.assertEqual(parsed["--conversation"], first.data["conversation_id"])
        self.assertEqual(parsed["--model"], "gemini-4-neon-low")
        self.assertEqual(parsed["--mode"], "plan")
        self.assertEqual(r.data["parent_run_id"], first.data["run_id"])
        self.assertEqual(r.data["access"], "read-only")
        self.assertTrue(r.data["response"].startswith("(Follow-up message from Claude."))
        self.assertIn("Please also check Y.", r.data["response"])

    def test_earlier_steps_are_not_reported_again(self):
        sb = Sandbox(self)
        first = sb.run(scenario="transcript_denied")
        self.assertEqual(first.code, 10)
        brief = sb.brief("Next step.", name="followup.md")
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(brief))
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["transcript"]["steps"], 2)

    def test_run_without_conversation_cannot_be_continued(self):
        sb = Sandbox(self)
        failed = sb.run(scenario="badjson")
        r = sb.xagent("continue", failed.data["run_id"], "--brief-file", str(sb.brief("x", "f.md")))
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "policy_refused"))

    def test_unknown_run(self):
        sb = Sandbox(self)
        r = sb.xagent("continue", "20990101-000000-neon-abcd", "--brief-file", str(sb.brief("x")))
        self.assertEqual(r.code, 2)
        r = sb.xagent("continue", "not-a-run-id", "--brief-file", str(sb.brief("x")))
        self.assertEqual(r.code, 2)


class RecordCommandTests(unittest.TestCase):
    def test_show_parts(self):
        sb = Sandbox(self)
        r = sb.run("Brief body")
        run_id = r.data["run_id"]
        self.assertEqual(sb.xagent("show", run_id, "--part", "brief").stdout, "Brief body")
        self.assertEqual(sb.xagent("show", run_id, "--part", "response").stdout, r.data["response"])
        self.assertEqual(sb.xagent("show", run_id).data["run_id"], run_id)
        self.assertEqual(sb.xagent("show", run_id, "--part", "nonsense").code, 2)

    def test_list(self):
        sb = Sandbox(self)
        ids = [sb.run(f"task {i}").data["run_id"] for i in range(3)]
        listed = sb.xagent("list", "--last", "2").data
        self.assertEqual([e["run_id"] for e in listed], ids[1:])
        self.assertEqual(listed[0]["outcome"], "success")

    def test_list_without_records(self):
        sb = Sandbox(self)
        self.assertEqual(sb.xagent("list").data, [])

    def test_agents(self):
        sb = Sandbox(self)
        r = sb.xagent("agents")
        self.assertEqual(r.code, 0)
        self.assertEqual(r.data["agents"]["neon"]["default_model"], "gemini-4-neon-high")

    def test_doctor(self):
        sb = Sandbox(self)
        r = sb.xagent("doctor")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(r.data["ok"])
        neon = r.data["agents"]["neon"]
        self.assertEqual(neon["version"], "1.5.30-fake")
        self.assertTrue(neon["sign_in_and_models"]["default_model_listed"])
        self.assertTrue(r.data["home"]["writable"])


if __name__ == "__main__":
    unittest.main()
