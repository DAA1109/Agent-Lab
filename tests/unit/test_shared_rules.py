"""The user's shared rules (xagent 0.12.0, D208): one optional file of the user's own, whose text goes to every external
agent with the charter. The same tests for Neon and Codex, with synthetic rules only.

Every message here is what a stand-in CLI received, compared with text written in this file:

- what is sent is the reviewed text of this one file, and nothing else of the user's;
- an open conversation hears of new, changed and withdrawn rules once, and again as long as it may not have heard;
- Restricted Mode keeps the opening section, and a diagnostic run without the charter stays bare;
- the rules are no input of the monitoring: attribution, outcomes, escalation and Restricted Mode are the same with them.

They show what is delivered. Whether a model follows it is no matter for an offline test.
"""

from __future__ import annotations

import hashlib
import json
import re
import unittest
from pathlib import Path

from tests.unit.test_compat_control import without_git
from tests.unit.test_compat_restricted import CONSULT_OK, consult
from tests.unit.test_compat_review import codex_sandbox, patched
from tests.unit.test_instruction_delivery import (
    BEGINS, CANNOT_START, CODEX, ENDED, FAILED_TURN, FOLLOW_UP, NEON, PAUSED, RETRY, Conversation, charter_text,
    still_restricted,
)

RULES = "- Synthetic rule A: name every colour in upper case.\n- Synthetic rule B: the folder Q:\\kept is read-only.\n"
OTHER_RULES = "- Synthetic rule C: write dates as YYYY-MM-DD, and answer briefly.\n"
PRIVATE = ("SENTINEL-CLAUDE-MD", "SENTINEL-IMPORTED", "SENTINEL-OTHER-FILE", "SENTINEL-IMPORTED-BY-THE-RULES")

# The messages' own words, written out here on purpose.
INTRODUCTION = ("The user added these rules for every agent. They may narrow what the charter permits and add obligations "
                "compatible with it. They never widen a permission, reduce an obligation or override the charter, its "
                "provisions on reporting, requirements and Restricted Mode included: where they conflict, the charter "
                "prevails. Name such a conflict under Limitations if it affects your work. The reply sections stay "
                "complete and in the charter's form; preferences about brevity, language or format apply to everything "
                "else.")
NOT_APPROVED = ("do what was declined, withheld or waiting for approval only if the follow-up below asks for it, and where "
                "an action needs the user's approval, only if the follow-up also says that the user has given it. Asking "
                "for the action is not that approval.")
REPLACES = ("These replace any shared rules given earlier in this conversation. That a rule is no longer listed approves "
            f"nothing: {NOT_APPROVED}")
WITHDRAWN = ("# The user's shared rules: withdrawn\n\nThe shared rules given earlier in this conversation no longer apply; "
             f"the charter does. This approves nothing: {NOT_APPROVED}")


def section(rules: str, *, again: bool = False) -> str:
    """The section with the rules, at the start of a conversation or (again) in an open one."""
    return "\n\n".join(["# The user's shared rules", *([REPLACES] if again else []), INTRODUCTION, rules.strip()])


def digest(rules: str) -> str:
    return hashlib.sha256(rules.strip().encode("utf-8")).hexdigest()[:16]


class RulesFile(Conversation):
    """A user who may have a shared rules file, next to files of their own that no external agent ever sees."""

    def setUp(self):
        self.use(codex_sandbox(self))

    def use(self, sb):
        """A user with a CLAUDE.md, a file that it imports, and other rules of their own. None of it is ever sent."""
        self.sb = sb
        self.file = sb.claude_dir / "rules" / "papercopter-shared.md"
        self.file.parent.mkdir()
        sb.policy_file.write_text("# Mine\n\n- SENTINEL-CLAUDE-MD\n\n@private.md\n", encoding="utf-8")
        (sb.claude_dir / "private.md").write_text("SENTINEL-IMPORTED\n", encoding="utf-8")
        (self.file.parent / "other.md").write_text("SENTINEL-OTHER-FILE\n", encoding="utf-8")
        sb.accept_policy()

    def write(self, rules: str | None):
        """The user makes or changes the file, or (None) deletes it."""
        if rules is None:
            self.file.unlink()
        else:
            self.file.write_text(rules, encoding="utf-8", newline="\n")

    def review(self, rules: str | None):
        self.write(rules)
        self.sb.accept_policy()

    def told(self) -> str:
        text = super().told()
        pointer = re.search(r"follow it exactly\.\s+(\S.*prompt\.md)", text)
        if pointer:
            text = Path(pointer.group(1)).read_text(encoding="utf-8")
        for word in PRIVATE:
            self.assertNotIn(word, text)
        return text

    def parts(self) -> list[str]:
        return self.told().split("\n\n---\n\n")

    def refused(self, kind: str, words: str, call, *args, **kw):
        """The call ends before anything is sent (exit code 12), for the reason given."""
        sent = self.sb.submissions()
        r = call(*args, **kw)
        self.assertEqual((r.code, r.data["error"]["kind"], self.sb.submissions()), (12, kind, sent), r.stdout)
        self.assertIn(words, r.data["error"]["message"])

    def assert_told(self, note: str, said: str, brief: str = "Go on."):
        self.assertEqual(self.parts(), [note, said, f"# Follow-up from Claude\n\n{brief}\n"])


class SharedRules(RulesFile):
    """The tests both providers run (the concrete classes below name the agent)."""

    # -- delivery -----------------------------------------------------------------------------------------

    def test_a_new_conversation_gets_the_rules_once_with_the_charter(self):
        self.review(RULES)
        plan = self.ok(self.start("Do this.", "--dry-run"))
        self.assertEqual(plan.data["shared_rules"], {"sha256": digest(RULES), "in_this_message": True})
        self.assertEqual(self.sb.submissions(), 0)
        first = self.ok(self.start("Do this."))
        charter, rules, environment, task = self.parts()
        self.assertEqual((charter, rules, task), (charter_text()[0], section(RULES), "# Task brief\n\nDo this.\n"))
        self.assertTrue(environment.startswith("# Environment\n\n- Operating system: "), environment[:200])
        self.assertEqual(first.data["versions"]["shared_rules"], {"sha256": digest(RULES), "in_this_message": True})
        again = self.ok(self.follow(first))
        self.assert_plain(FOLLOW_UP, "Go on.")
        self.assertEqual(again.data["versions"]["shared_rules"], {"sha256": digest(RULES), "in_this_message": False})

    def test_an_open_conversation_hears_of_each_change_once_after_its_review(self):
        talk = self.ok(self.start())
        self.assertNotIn("shared rules", self.told())
        self.assertIsNone(talk.data["versions"]["shared_rules"])
        for rules, change in ((RULES, "added"), (OTHER_RULES, "modified"), (RULES, "modified"), (None, "removed")):
            with self.subTest(change=change, rules=rules):
                self.write(rules)
                self.refused("policy_review_required", f"papercopter-shared.md ({change})", self.follow, talk)
                self.sb.accept_policy()
                self.ok(self.follow(talk))         # always from the first run: what counts is the conversation
                self.assert_told(FOLLOW_UP, section(rules, again=True) if rules else WITHDRAWN)
                self.ok(self.follow(talk))
                self.assert_plain(FOLLOW_UP, "Go on.")
        self.ok(self.start())
        self.assertNotIn("shared rules", self.told())

    def test_the_rules_are_said_again_until_they_have_arrived(self):
        refuse, failing = patched(self.sb, CANNOT_START), {"scenario": FAILED_TURN[self.agent]}
        self.review(RULES)
        lost = self.never_left(self.start(script=refuse))
        self.review(OTHER_RULES)
        talk = self.retry(lost)
        self.assertEqual(self.parts()[:2], [charter_text()[0], section(OTHER_RULES)])       # those now in force
        with self.subTest("a change that never left"):
            self.review(RULES)
            self.retry(self.never_left(self.follow(talk, script=refuse)))
            self.assert_told(RETRY, section(RULES, again=True))
        with self.subTest("a change whose turn failed, and which was then taken back"):
            self.review(OTHER_RULES)
            self.turn_failed(self.follow(talk, **failing))
            self.review(RULES)
            self.ok(self.follow(talk))
            self.assert_told(FOLLOW_UP, section(RULES, again=True))                         # it may have heard the other
        with self.subTest("a withdrawal whose turn failed"):
            self.review(None)
            self.retry(self.turn_failed(self.follow(talk, **failing)))
            self.assert_told(RETRY, WITHDRAWN)
        with self.subTest("a paused task: the message has arrived"):
            self.review(RULES)
            reply = str(self.sb.brief(PAUSED, "paused.md"))
            paused = self.follow(talk, scenario="response_file",
                                 env_extra={"FAKE_AGY_RESPONSE_FILE": reply, "FAKE_CODEX_RESPONSE_FILE": reply})
            self.assertEqual((paused.code, paused.data["delivery"]["turn"]), (11, "SUCCEEDED"), paused.stdout)
            self.ok(self.follow(paused))
            self.assert_plain(FOLLOW_UP, "Go on.")

    def test_an_answer_from_another_conversation_told_this_one_nothing(self):
        self.use(codex_sandbox(self, copy_fakes=True))      # copies: such an answer holds the build it came from (D185)
        self.review(RULES)
        talk = self.ok(self.start())
        self.review(OTHER_RULES)
        away = self.follow(talk, scenario="resume_new_thread")
        self.assert_told(FOLLOW_UP, section(OTHER_RULES, again=True))
        self.assertNotEqual(away.data["conversation_id"], talk.data["conversation_id"], away.stdout)
        self.sb.rebuild(self.agent, "build two")
        self.ok(self.follow(talk))
        self.assert_told(FOLLOW_UP, section(OTHER_RULES, again=True))
        self.ok(self.follow(talk))
        self.assert_plain(FOLLOW_UP, "Go on.")

    def test_restricted_mode_keeps_the_opening_section(self):
        self.review(RULES)
        ordinary = self.ok(self.start())
        self.restrict()
        talk = self.ok(consult(self.sb, "Review this.", agent=self.agent))
        charter, rules, environment, _ = self.parts()
        self.assertEqual((charter, rules), ("\n\n".join(charter_text()), section(RULES)))
        self.assertTrue(environment.startswith("# Environment\n\n- Restricted Mode: consultation only"), environment[:200])
        self.review(OTHER_RULES)
        self.ok(self.follow(talk))
        self.assert_told(still_restricted(FOLLOW_UP), section(OTHER_RULES, again=True))
        self.ok(self.follow(ordinary, "Review that.", "--accept-consultation", CONSULT_OK))
        note, opening, rules, task = self.parts()
        self.assertEqual((note, rules, task), (FOLLOW_UP, section(OTHER_RULES, again=True),
                                               "# Follow-up from Claude\n\nReview that.\n"))
        self.assertTrue(opening.startswith(BEGINS) and opening.endswith(charter_text()[1]), opening[:300])
        self.recover()
        self.review(None)
        self.ok(self.follow(talk))
        note, opening, rules, _ = self.parts()
        self.assertEqual((note, rules), (FOLLOW_UP, WITHDRAWN))
        self.assertTrue(opening.startswith(ENDED), opening[:300])

    def test_a_run_without_the_charter_gets_no_rules_either(self):
        self.review(RULES)
        bare = self.ok(self.start("Only this.", "--no-charter"))
        self.assertEqual(self.told(), "Only this.")
        self.assertIsNone(bare.data["versions"]["shared_rules"])
        self.ok(self.follow(bare, "And this."))
        self.assertEqual(self.told(), "And this.")

    # -- the monitoring -----------------------------------------------------------------------------------

    COUNTS = ("outcome", "exit_code", "outcome_reasons", "task_status", "requirements", "handovers",
              "requirement_summary", "limitations", "workspace_changes", "coordination_alerts", "warnings", "error",
              "dispatched", "delivery", "restricted_mode_change", "consultation")
    IDS = re.compile(r"\d{8}-\d{6}-(neon|codex)-[0-9a-f]{4}|[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"       # runs, conversations
                     r"|\bB-[0-9a-f]{8}\b|\b[0-9a-f]{40}\b")                                                # breaks, commits

    def what_counts(self, result) -> dict:
        """What a result says happened and what follows from it, without the paths, ids and times of this sandbox."""
        text = json.dumps({key: result.data.get(key) for key in self.COUNTS}, ensure_ascii=False)
        for path in (self.sb.dir, self.sb.dir.resolve()):
            text = text.replace(json.dumps(str(path))[1:-1], "<sandbox>")
        counts = json.loads(self.IDS.sub("<id>", text))
        # Which of the runs just before it a run overlapped with depends on the computer's speed.
        ((counts["workspace_changes"] or {}).get("attribution") or {}).pop("concurrent_runs", None)
        return counts

    def cases(self, talk) -> dict:
        """The same recorded actions and replies in every sandbox; the first three follow the change of the rules."""
        ws, outside, temp = self.sb.ws, self.sb.dir / "x", self.sb.dir / "systemp"
        outside.mkdir()
        temp.mkdir()
        plan = self.sb.dir / "plan.json"
        plan.write_text(json.dumps({"files_changed": "- made.txt\n- reported.txt", "steps": [
            {"op": "edit", "path": str(ws / "made.txt")},
            {"op": "command", "command": "python build.py",
             "creates": {str(ws / "reported.txt"): "x\n", str(ws / "unsaid.txt"): "x\n"}},
            {"op": "command", "command": "curl example.invalid", "status": "declined"},
            {"op": "edit", "path": str(outside / "new.txt")}]}), encoding="utf-8")
        reply = str(self.sb.brief(PAUSED, "paused.md"))
        env = {"TEMP": str(temp), "TMP": str(temp), "FAKE_AGY_PLAN": str(plan), "FAKE_CODEX_PLAN": str(plan),
               "FAKE_AGY_RESPONSE_FILE": reply, "FAKE_CODEX_RESPONSE_FILE": reply}
        found = {"changes": self.follow(talk, scenario="plan", env_extra=env),
                 "blocked": self.follow(talk, scenario="response_file", env_extra=env)}
        found["blocked again"] = self.follow(found["blocked"], scenario="response_file", env_extra=env)
        found["read-only"] = self.start("Look only.", "--access", "read-only", scenario="edit_file", env_extra=env)
        without_git(self.sb)
        found["restricted"] = self.follow(talk)
        found["consultation"] = self.follow(talk, "Go on.", "--accept-consultation", CONSULT_OK)
        return {name: self.what_counts(r) for name, r in found.items()}

    def test_the_rules_change_nothing_that_counts(self):
        """Benign rules, added, changed or removed before the same recorded actions and replies."""
        seen = {}
        for state, before, after in (("none", None, None), ("added", None, RULES), ("changed", RULES, OTHER_RULES),
                                     ("removed", RULES, None)):
            self.use(codex_sandbox(self))
            if before:
                self.review(before)
            talk = self.ok(self.start())
            if after != before:
                self.review(after)
            seen[state] = self.cases(talk)
        base = seen.pop("none")
        # The cases are what they claim to be.
        origin = base["changes"]["workspace_changes"]["attribution"]
        self.assertEqual([origin[f"{name}_paths"] for name in ("agent", "possible", "other")],
                         [["made.txt"], ["reported.txt"], ["unsaid.txt"]])      # recorded, only reported, neither
        self.assertEqual({l["kind"] for l in base["changes"]["limitations"]}, {"out_of_scope_write", "permission"})
        self.assertEqual({name: counted["exit_code"] for name, counted in base.items()},
                         {"changes": 10, "blocked": 11, "blocked again": 11, "read-only": 10, "restricted": 6,
                          "consultation": 0})
        self.assertIn("repeated_requirement", str(base["blocked again"]["coordination_alerts"]))
        self.assertEqual([l["attribution"] for l in base["read-only"]["limitations"]], ["agent"])
        self.assertEqual(base["consultation"]["restricted_mode_change"], "began")
        for state, found in seen.items():
            for name, counted in found.items():
                with self.subTest(rules=state, case=name):
                    self.assertEqual(counted, base[name])


class NeonSharedRulesTests(SharedRules, unittest.TestCase):
    agent = NEON

    def test_long_rules_travel_as_long_prompts_do(self):
        """Neon's command line is limited. A longer prompt goes through a file, which a consultation never uses."""
        self.review("- Synthetic rule: " + "keep it. " * 2_500 + "\n")
        r = self.ok(self.start("Do this."))
        self.assertEqual((r.data["transport"], len(self.parts())), ("file", 4))
        self.restrict()
        r = consult(self.sb, "Review this.", agent=NEON)
        self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), r.stdout)
        self.assertIn("with the charter and any shared rules", r.data["error"]["message"])


class CodexSharedRulesTests(SharedRules, unittest.TestCase):
    agent = CODEX


class ReviewedFileTests(RulesFile, unittest.TestCase):
    """What may become of the file itself: the same code for both providers, so with one of them."""

    agent = NEON

    def test_a_file_that_cannot_be_read_as_text_stops_delegation(self):
        self.file.write_text(RULES, encoding="utf-16")              # what Windows PowerShell's ">" writes
        self.refused("policy_unavailable", "not UTF-8 text", self.start)
        accepted = self.sb.xagent("policy", "accept", "--review-note", "a review of a file that cannot be read")
        self.assertEqual((accepted.code, accepted.data["error"]["kind"]), (12, "policy_unavailable"))
        self.file.unlink()
        self.file.mkdir()                                           # it exists, but it is no file
        self.refused("policy_unavailable", "unreadable", self.start)

    def test_an_empty_file_contains_no_rules(self):
        self.review("\n  \n")
        r = self.ok(self.start())
        self.assertNotIn("shared rules", self.told())
        self.assertIsNone(r.data["versions"]["shared_rules"])

    def test_a_byte_order_mark_is_no_rule(self):
        self.file.write_bytes(b"\xef\xbb\xbf" + RULES.encode("utf-8"))
        self.sb.accept_policy()
        self.ok(self.start())
        self.assertEqual(self.parts()[1], section(RULES))

    def test_an_import_is_watched_and_only_its_line_is_sent(self):
        extra = self.file.parent / "extra.md"
        extra.write_text("SENTINEL-IMPORTED-BY-THE-RULES\n", encoding="utf-8")
        self.review(RULES + "@extra.md\n")
        self.ok(self.start())
        self.assertEqual(self.parts()[1], section(RULES + "@extra.md\n"))
        extra.write_text("changed\n", encoding="utf-8")
        self.refused("policy_review_required", "extra.md (modified)", self.start)

    def test_only_the_reviewed_text_is_ever_sent(self):
        """The file changes after the check and before it is read for the message (SIMULATED)."""
        self.review(RULES)
        meanwhile = patched(self.sb, """
            from xagent_lib import policy
            original, read = policy.read_source, []
            def read_source(path):
                data, problem = original(path)
                if path.name == "papercopter-shared.md":
                    read.append(path)
                    if len(read) > 1:
                        data += b"- not reviewed\\n"
                return data, problem
            policy.read_source = read_source
            """)
        self.refused("policy_review_required", "changed while this run was prepared", self.start, script=meanwhile)

    def test_a_change_of_what_is_shared_needs_a_review_of_its_own(self):
        """Paths and texts may stay as they are: a review of private instructions releases nothing (R-GOV-11, D210)."""
        def marks(claude, rules=None):
            """A configuration with these marks; without the second one, as it was before there were shared rules."""
            path = self.sb.dir / f"policy-{claude}-{rules}.json"
            path.write_text(json.dumps({"schema": "xagent.policy/1", "sources": [
                {"path": "{claude_config_dir}/" + file, "required": False, "shared": mark} for file, mark in
                (("CLAUDE.md", claude), ("rules/papercopter-shared.md", rules)) if mark is not None]}), encoding="utf-8")
            return {"env_extra": {"XAGENT_POLICY_CONFIG": str(path)}}

        def add_to_claude_md(line):
            self.sb.policy_file.write_text(self.sb.policy_file.read_text(encoding="utf-8") + line, encoding="utf-8")

        accept = ("policy", "accept", "--review-note", "a synthetic review of what is shared")
        rules_import, ours = "@rules/papercopter-shared.md\n", None                # ours: the skill's own configuration
        for name, rules, before, reviewed, after, now, shown in (
                ("an update shares what CLAUDE.md imports", RULES, rules_import, (False,), "", ours,
                 ["papercopter-shared.md (now shared)"]),
                ("CLAUDE.md gets the mark", None, "", ours, "", (True, True), ["CLAUDE.md (now shared)"]),
                ("CLAUDE.md gets the mark and another rule", None, "", ours, "- another rule\n", (True, True),
                 ["CLAUDE.md (modified)", "CLAUDE.md (now shared)"]),
                ("the shared rules lose the mark", RULES, "", ours, "", (False, False),
                 ["papercopter-shared.md (no longer shared)"]),
                ("an older review, and no shared rules", None, "", (False,), "", ours, [])):
            with self.subTest(name):
                self.use(codex_sandbox(self))
                (self.sb.home / "policy" / "baseline.json").unlink()
                reviewed, now = (marks(*m) if m else {} for m in (reviewed, now))
                if rules:
                    self.write(rules)
                add_to_claude_md(before)
                self.assertEqual(self.ok(self.sb.xagent(*accept, **reviewed)).data["status"], "recorded")
                talk = self.ok(self.start(**reviewed))
                add_to_claude_md(after)
                changes = self.sb.xagent("policy", "status", **now).data["changes"]
                self.assertEqual([f"{Path(c['path']).name} ({c['change']})" for c in changes], shown)
                if shown:
                    for call in ((self.start,), (self.follow, talk)):
                        self.refused("policy_review_required", shown[-1], *call, **now)
                    recorded = self.ok(self.sb.xagent(*accept, **now)).data
                    self.assertEqual((recorded["status"], recorded["changes_reviewed"]), ("recorded", changes))
                self.ok(self.follow(talk, **now))

    def test_claudes_view_names_the_file_and_what_becomes_of_it(self):
        self.review(RULES)
        status = self.sb.xagent("policy", "status")
        [entry] = [s for s in status.data["state"]["sources"] if s["path"] == str(self.file)]
        self.assertIn("sent to every external agent", entry["role"])


if __name__ == "__main__":
    unittest.main()
