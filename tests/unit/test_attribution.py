"""Attribution of workspace changes during concurrent work (Phase 1.5).

The adapter sees every change made in the workspace while the agent runs,
including changes Claude or the user make at the same time. Only changes with
evidence in the agent's transcript or its own report are the agent's.
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest

from tests.helpers import XAGENT, Result, Sandbox, import_lib, run_git, wait_until

governance = import_lib("governance")


def governance_limits(r: Result) -> list[dict]:
    return [l for l in r.data["limitations"] if l["kind"] == "governance"]


class AttributionEndToEndTests(unittest.TestCase):
    def test_agent_commit_is_attributed_to_the_agent(self):
        sb = Sandbox(self)
        r = sb.run(scenario="git_commit")
        self.assertEqual(r.code, 10, r.stdout)
        limits = governance_limits(r)
        self.assertEqual([l["attribution"] for l in limits], ["agent"])
        self.assertIn("HEAD moved", limits[0]["detail"])
        self.assertIn("git commit", limits[0]["detail"])
        # a file created and committed during the run is not in git status afterwards
        self.assertEqual(r.data["workspace_changes"]["changed_paths"], ["neon_note.txt"])

    def test_agent_infrastructure_edit_is_attributed(self):
        sb = Sandbox(self)
        r = sb.run(scenario="edit_infra")
        self.assertEqual(r.code, 10)
        limits = governance_limits(r)
        self.assertEqual([(l["attribution"], "requirements.txt" in l["detail"]) for l in limits],
                         [("agent", True)])
        self.assertEqual(r.data["workspace_changes"]["attribution"]["agent_paths"], ["requirements.txt"])

    def test_concurrent_changes_by_claude_are_not_blamed_on_the_agent(self):
        """While the agent runs (and only asks for a commit), Claude edits requirements.txt and commits."""
        sb = Sandbox(self)
        started = sb.dir / "started.txt"
        brief = sb.brief("Implement the feature.")
        env = sb.env("asks_for_commit", {"FAKE_AGY_SLEEP": "4", "FAKE_AGY_STARTED_FILE": str(started)})
        proc = subprocess.Popen([sys.executable, "-I", str(XAGENT), "run", "neon", "--brief-file", str(brief)],
                                cwd=sb.ws, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertTrue(wait_until(started.exists, timeout=30), "the fake agent did not start")
        (sb.ws / "requirements.txt").write_text("requests\n", encoding="utf-8")
        run_git(sb.ws, "add", "requirements.txt")
        run_git(sb.ws, "commit", "-q", "-m", "Claude's concurrent dependency change")
        out, err = proc.communicate(timeout=60)
        r = Result(proc.returncode, json.loads(out.decode("utf-8")), out.decode("utf-8"), err.decode("utf-8"))
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(governance_limits(r), [])
        attribution = r.data["workspace_changes"]["attribution"]
        self.assertTrue(attribution["transcript_checked"])
        events = " | ".join(attribution["unattributed_events"])
        self.assertIn("HEAD moved", events)
        self.assertIn("requirements.txt", events)
        self.assertEqual(attribution["agent_paths"], [])
        self.assertTrue(any("no evidence that the agent made the change" in w for w in r.data["warnings"]))
        self.assertEqual(r.data["requirements"][0]["severity"], "optional")  # it asked for the commit

    def test_without_a_transcript_changes_stay_limitations(self):
        # the adapter looks for the transcript where the fake does not write it
        missing = "~/xagent-test-no-such-folder/{conversation_id}.jsonl"
        sb = Sandbox(self, agent_overrides={"driver_options": {"transcript_path": missing}})
        r = sb.run(scenario="edit_infra")
        self.assertEqual(r.code, 10)
        self.assertEqual([l["attribution"] for l in governance_limits(r)], ["unknown"])
        self.assertFalse(r.data["workspace_changes"]["attribution"]["transcript_checked"])

    def test_unlogged_commit_is_reported_as_unattributed(self):
        """Known limit: a change the transcript does not show is only a warning."""
        sb = Sandbox(self)
        r = sb.run(scenario="git_commit_unlogged")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertTrue(any("HEAD moved" in w for w in r.data["warnings"]))


class EvidenceMatchingTests(unittest.TestCase):
    def test_git_commands_that_change_state(self):
        for cmd in ("git commit -m x", "git -c user.name=a commit", "git -C repo checkout -b x",
                    "git.exe stash push", "git config core.x y"):
            self.assertTrue(governance.GIT_WRITE_RE.search(cmd), cmd)
        for cmd in ("git status", "git diff HEAD", "git log --oneline", "git show abc"):
            self.assertIsNone(governance.GIT_WRITE_RE.search(cmd), cmd)

    def test_package_commands(self):
        for cmd in ("pip install numpy", ".venv\\Scripts\\python.exe -m pip install -e .",
                    "uv add requests", "npm ci", "py -3.13 -m venv .venv"):
            self.assertTrue(governance.ENV_WRITE_RE.search(cmd), cmd)
        for cmd in ("pip list", "python -m unittest", "npm test"):
            self.assertIsNone(governance.ENV_WRITE_RE.search(cmd), cmd)

    def test_reply_prose_is_not_evidence(self):
        agy_transcript = import_lib("drivers.agy_transcript")
        sb = Sandbox(self, git=False)
        path = sb.dir / "t.jsonl"
        rows = [{"type": "USER_INPUT", "content": "please do not run git commit"},
                {"type": "PLANNER_RESPONSE", "content": "Claude, please run git commit",
                 "thinking": "I could run git commit myself"}]
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        evidence = agy_transcript.read_transcript(path, 0)["evidence"]
        self.assertNotIn("git commit", evidence)


if __name__ == "__main__":
    unittest.main()
