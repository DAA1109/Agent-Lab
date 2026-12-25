"""What an external agent is told, and when (xagent 0.12.0, D206 and D207). The same rules for Neon and Codex.

Every message here is what a stand-in CLI received, Neon's as an argument and Codex's through its standard input. It is
compared with text written in this file, or read from the charter's own file:

- a conversation's first message is complete: the charter, the environment and the brief;
- a run that could not be started told the agent nothing, so its retry tells it everything (R-RUN-12);
- Restricted Mode is stated in full until a message that states it is known to have arrived, whether it begins or
  ends, and whatever has changed by the time of the retry (R-RUN-12);
- a message of Restricted Mode asks for no look at the workspace, which that mode forbids (R-RUN-13).

They show what is delivered. Whether a model follows it is no matter for an offline test.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tests.helpers import CHARTER, run_git
from tests.unit.test_compat_control import without_git
from tests.unit.test_compat_restricted import CONSULT_OK, SECTION_HEADING, consult, prompt_of
from tests.unit.test_compat_review import codex_sandbox, patched

NEON, CODEX = "neon", "codex"
FAILED_TURN = {NEON: "status_error", CODEX: "turn_failed"}      # the CLI took the message; the turn ended in an error

# The provider's program cannot be started (SIMULATED), so the request never reaches it.
CANNOT_START = """
    original, popen = runner.run_process, process.subprocess.Popen
    def refused(*a, **k):
        raise PermissionError(13, "access is denied (simulated)")
    def run_process(*a, **k):
        process.subprocess.Popen = refused
        try:
            return original(*a, **k)
        finally:
            process.subprocess.Popen = popen
    runner.run_process = run_process
    """

# The messages' own words, written out here on purpose.
CHARTER_HOLDS = ("The operating charter from the start of this conversation still applies, including the reply sections "
                 "it requires.")
RESTRICTION_HOLDS = " Restricted Mode (consultation only) still applies to this conversation."
FOLLOW_UP = f"(Follow-up message from Claude. {CHARTER_HOLDS})"
RETRY = ("(Message from Claude: your previous turn failed before it finished. Check the workspace for work already done, "
         f"then carry out the task below. {CHARTER_HOLDS})")
PERMISSION_RESOLVED = ("(Message from Claude: your previous turn was interrupted when an action was refused. What has "
                       "changed is described below. Check the workspace for work already done, verify that the problem "
                       f"is resolved, then continue the original task. {CHARTER_HOLDS})")
CONSULTATION_RETRY = ("(Message from Claude: your previous turn failed before it finished. Carry out the task below from "
                      "the material in this conversation, and ask Claude for anything else you need. "
                      f"{CHARTER_HOLDS})")
CONSULTATION_PERMISSION = ("(Message from Claude: your previous turn was interrupted when an action was refused. What "
                           "has changed is described below. Continue the original task from the material in this "
                           f"conversation, and ask Claude for anything else you need. {CHARTER_HOLDS})")
BEGINS = ("# Operating conditions (set by xagent)\n\n- Restricted Mode: consultation only applies to this conversation "
          "from this message on")
ENDED = "# Operating conditions (set by xagent)\n\n- Restricted Mode has ended for this conversation"
PAUSED = ("Not yet.\n\n## Status\npaused: the figures are missing.\n\n## Summary\nNothing done.\n\n## Files changed\n"
          "none\n\n## Commands run\nnone\n\n## Requirements\n- [blocking, current] the figures: needed for the answer.\n\n"
          "## Limitations\nnone\n\n## Open questions\nnone\n")


def charter_text() -> tuple[str, str]:
    """The charter's file, taken apart here: what every conversation gets, and the Restricted Mode section."""
    ordinary, heading, restricted = CHARTER.read_text(encoding="utf-8").partition(f"\n{SECTION_HEADING}\n")
    return ordinary.strip(), (heading + restricted).strip()


def still_restricted(note: str) -> str:
    return note[:-1] + RESTRICTION_HOLDS + ")"


class Conversation:
    """Conversations with one provider as Claude has them, and what its stand-in received."""

    agent: str

    def setUp(self):
        self.sb = codex_sandbox(self)

    # -- one conversation, as Claude has it ---------------------------------------------------------------

    def start(self, text: str = "Start.", *extra: str, **kw):
        return self.sb.xagent("run", self.agent, "--brief-file", str(self.sb.brief(text)), *extra, **kw)

    def follow(self, parent, text: str = "Go on.", *extra: str, **kw):
        return self.sb.xagent("continue", parent.data["run_id"], "--brief-file", str(self.sb.brief(text, "next.md")),
                              *extra, **kw)

    def retry(self, failed, *extra: str, **kw):
        return self.ok(self.sb.xagent("retry", failed.data["run_id"], "--force", *extra, **kw))

    def ok(self, result):
        self.assertEqual(result.code, 0, result.stdout + result.stderr)
        return result

    def never_left(self, result):
        """The run's program could not be started: its message told the agent nothing."""
        self.assertEqual((result.data["outcome"], result.data["dispatched"]), ("failed", False), result.stdout)
        return result

    def turn_failed(self, result):
        """The message was sent and the turn failed: whether the agent took it in is not known."""
        self.assertEqual((result.data["dispatched"], result.data["delivery"]["turn"]), (True, "FAILED"), result.stdout)
        return result

    def restrict(self):
        """Restricted Mode: this provider once wrote in a read-only run, and changes can no longer be seen."""
        self.start("Look only.", "--access", "read-only", scenario="edit_file")
        without_git(self.sb)

    def recover(self):
        run_git(self.sb.ws, "init", "-q", "-b", "main")      # changes can be seen again

    # -- what the stand-in received -----------------------------------------------------------------------

    def told(self) -> str:
        call = self.sb.fake_argv()
        return call["stdin"] if self.agent == CODEX else call["parsed"]["-p"]

    def assert_plain(self, note: str, brief: str):
        self.assertEqual(self.told(), f"{note}\n\n---\n\n# Follow-up from Claude\n\n{brief}\n")

    def assert_begins(self, note: str, brief: str):
        """Restricted Mode is stated in full: its opening section with the charter's own section."""
        head, opening, task = self.told().split("\n\n---\n\n")
        self.assertEqual((head, task), (note, f"# Follow-up from Claude\n\n{brief}\n"))
        self.assertTrue(opening.startswith(BEGINS), opening[:300])
        self.assertTrue(opening.endswith(charter_text()[1]), opening[-300:])

    def assert_ended(self, note: str, brief: str):
        """The end of Restricted Mode is stated, with the environment that now applies."""
        head, opening, task = self.told().split("\n\n---\n\n")
        self.assertEqual((head, task), (note, f"# Follow-up from Claude\n\n{brief}\n"))
        self.assertTrue(opening.startswith(ENDED), opening[:300])
        self.assertIn("\n\n# Environment\n\n- Operating system: ", opening)
        self.assertNotIn(SECTION_HEADING, opening)


class Delivery(Conversation):
    """The tests both providers run (the concrete classes below name the agent)."""

    # -- ordinary conversations ---------------------------------------------------------------------------

    def test_the_first_message_is_complete(self):
        self.ok(self.start("Do this.\n\nAnd that."))
        head, environment, task = self.told().split("\n\n---\n\n")
        self.assertEqual((head, task), (charter_text()[0], "# Task brief\n\nDo this.\n\nAnd that.\n"))
        self.assertTrue(environment.startswith("# Environment\n\n- Operating system: "), environment[:200])

    def test_a_first_run_that_could_not_be_started_is_retried_with_everything(self):
        failed = self.never_left(self.start("Do this.", script=patched(self.sb, CANNOT_START)))
        self.assertEqual(failed.data["versions"].get("charter"), self.ok(self.start()).data["versions"]["charter"])
        self.retry(failed)
        self.assertEqual(self.told(), prompt_of(failed))        # the message the first run never sent
        self.assertTrue(self.told().startswith(charter_text()[0] + "\n\n---\n\n# Environment\n"))

    def test_a_follow_up_that_could_not_be_started_is_retried_with_its_note(self):
        first = self.ok(self.start())
        failed = self.never_left(self.follow(first, "Next part.", script=patched(self.sb, CANNOT_START)))
        again = self.retry(failed)
        self.assertEqual(again.data["conversation_id"], first.data["conversation_id"])
        self.assert_plain(RETRY, "Next part.")

    def test_only_an_explicit_request_leaves_the_charter_out(self):
        """--no-charter is recorded as null. A failed start recorded before R-RUN-12 has no entry at all: such a run
        had the charter, like every run that did not ask to go without."""
        refuse = patched(self.sb, CANNOT_START)
        bare = self.never_left(self.start("Only this.", "--no-charter", script=refuse))
        self.assertIsNone(bare.data["versions"]["charter"])
        self.retry(bare)
        self.assertEqual(self.told(), "Only this.")
        older = self.never_left(self.start("Do this.", script=refuse))
        path = Path(older.data["run_dir"]) / "result.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["versions"].pop("charter", None)
        path.write_text(json.dumps(record), encoding="utf-8")
        self.retry(older)
        self.assertTrue(self.told().startswith(charter_text()[0] + "\n\n---\n\n# Environment\n"), self.told()[:200])

    # -- Restricted Mode ----------------------------------------------------------------------------------

    def test_the_beginning_of_restricted_mode_is_stated_until_it_has_arrived(self):
        refuse, ask = patched(self.sb, CANNOT_START), ("--accept-consultation", CONSULT_OK)
        failing = {"scenario": FAILED_TURN[self.agent]}
        talks = {name: self.ok(self.start(f"Part {name}.")) for name in "abcde"}      # ordinary conversations
        self.restrict()
        with self.subTest("the message never left"):
            lost = self.never_left(self.follow(talks["a"], "Review a.", *ask, script=refuse))
            self.retry(lost)
            self.assert_begins(CONSULTATION_RETRY, "Review a.")
        with self.subTest("the turn failed"):
            failed = self.turn_failed(self.follow(talks["b"], "Review b.", *ask, **failing))
            self.retry(failed)
            self.assert_begins(CONSULTATION_RETRY, "Review b.")
        with self.subTest("a paused task: the message has arrived"):
            reply = str(self.sb.brief(PAUSED, "paused.md"))
            paused = self.follow(talks["c"], "Review c.", *ask, scenario="response_file",
                                 env_extra={"FAKE_AGY_RESPONSE_FILE": reply, "FAKE_CODEX_RESPONSE_FILE": reply})
            self.assertEqual((paused.code, paused.data["delivery"]["turn"]), (11, "SUCCEEDED"), paused.stdout)
            self.assert_begins(FOLLOW_UP, "Review c.")
            self.ok(self.follow(paused, "Here they are."))
            self.assert_plain(still_restricted(FOLLOW_UP), "Here they are.")
        lost = self.never_left(self.follow(talks["d"], "Review d.", *ask, script=refuse))
        failed = self.turn_failed(self.follow(talks["e"], "Review e.", *ask, **failing))
        self.recover()
        with self.subTest("the message never left, and the provider has recovered"):
            self.retry(lost)
            self.assert_plain(RETRY, "Review d.")                    # it never heard of Restricted Mode
        with self.subTest("the turn failed, and the provider has recovered"):
            self.retry(failed)
            self.assert_ended(RETRY, "Review e.")                    # it may have
        with self.subTest("continued from a run before Restricted Mode began"):
            self.ok(self.follow(talks["c"], "Build it now."))        # the conversation counts, not the run
            self.assert_ended(FOLLOW_UP, "Build it now.")

    def test_the_end_of_restricted_mode_is_stated_until_it_has_arrived(self):
        refuse, ask = patched(self.sb, CANNOT_START), ("--accept-consultation", CONSULT_OK)
        failing = {"scenario": FAILED_TURN[self.agent]}
        self.restrict()
        talks = {name: self.ok(consult(self.sb, f"Review {name}.", agent=self.agent)) for name in "abcd"}
        self.recover()
        with self.subTest("the message never left"):
            lost = self.never_left(self.follow(talks["a"], "Look at a.", script=refuse))
            self.assertEqual(lost.data["restricted_mode_change"], "ended")
            again = self.retry(lost)
            self.assert_ended(RETRY, "Look at a.")
            self.ok(self.follow(again, "And now?"))
            self.assert_plain(FOLLOW_UP, "And now?")                 # it has arrived: said once
        with self.subTest("the turn failed"):
            failed = self.turn_failed(self.follow(talks["b"], "Look at b.", **failing))
            self.retry(failed)
            self.assert_ended(RETRY, "Look at b.")
        lost = self.never_left(self.follow(talks["c"], "Look at c.", script=refuse))
        failed = self.turn_failed(self.follow(talks["d"], "Look at d.", **failing))
        without_git(self.sb)
        with self.subTest("the message never left, and the provider is restricted again"):
            self.retry(lost, *ask)
            self.assert_plain(still_restricted(CONSULTATION_RETRY), "Look at c.")      # it never heard of an end
        with self.subTest("the turn failed, and the provider is restricted again"):
            self.retry(failed, *ask)
            self.assert_begins(CONSULTATION_RETRY, "Look at d.")                       # it may have

    def test_a_consultation_is_not_asked_to_look_at_the_workspace(self):
        first = self.ok(self.start())
        self.ok(self.follow(first, "It may write now.", "--purpose", "permission-resolved"))
        self.assert_plain(PERMISSION_RESOLVED, "It may write now.")               # an ordinary conversation still is
        self.restrict()
        talk = self.ok(consult(self.sb, agent=self.agent))
        self.ok(self.follow(talk, "Here is the file's text.", "--purpose", "permission-resolved"))
        self.assert_plain(still_restricted(CONSULTATION_PERMISSION), "Here is the file's text.")
        failed = self.turn_failed(self.follow(talk, "And this one.", scenario=FAILED_TURN[self.agent]))
        self.retry(failed)
        self.assertFalse(re.search(r"workspace for work already done", self.told()), self.told()[:400])
        self.ok(self.follow(first, "Read this.", "--purpose", "permission-resolved", "--accept-consultation",
                            CONSULT_OK))
        self.assert_begins(CONSULTATION_PERMISSION, "Read this.")


class NeonDeliveryTests(Delivery, unittest.TestCase):
    agent = NEON


class CodexDeliveryTests(Delivery, unittest.TestCase):
    agent = CODEX


if __name__ == "__main__":
    unittest.main()
