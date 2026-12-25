"""Governance consistency check and standing data authorisations (Phase 3).

Every test uses a synthetic CLAUDE.md in the sandbox's own Claude configuration folder
(CLAUDE_CONFIG_DIR); the user's real global CLAUDE.md is never read or changed.
"""

from __future__ import annotations

import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import CHARTER, SYNTHETIC_POLICY, Sandbox, import_lib

policy = import_lib("policy")


def runs_recorded(sb: Sandbox) -> int:
    index = sb.home / "runs.jsonl"
    return len(index.read_text(encoding="utf-8").splitlines()) if index.is_file() else 0


class ConsistencyCheckTests(unittest.TestCase):
    def test_unchanged_policy_proceeds_and_is_not_sent_to_the_agent(self):
        sb = Sandbox(self)
        r = sb.run("Do the task.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["versions"]["policy"]["status"], "consistent")
        self.assertEqual(r.data["versions"]["policy"]["sources"], 2)      # with the shared rules file, absent here
        prompt = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        self.assertNotIn("Rule one: test rule.", prompt)   # the policy file itself is never transmitted
        self.assertNotIn(str(sb.policy_file), prompt)

    def test_modified_policy_refuses_run_and_continue_until_reviewed(self):
        sb = Sandbox(self)
        first = sb.run("Do the task.")
        self.assertEqual(first.code, 0, first.stdout)
        sb.policy_file.write_text(SYNTHETIC_POLICY + "- Rule two: a new rule.\n", encoding="utf-8")

        r = sb.run("Another task.")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
        self.assertIn("CLAUDE.md (modified)", r.data["error"]["message"])
        self.assertIn("xagent policy accept", r.data["error"]["message"])
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "f.md")))
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
        self.assertEqual(runs_recorded(sb), 1, "a refused invocation must not start the agent")

        status = sb.xagent("policy", "status")
        self.assertEqual(status.code, 12)
        self.assertEqual(status.data["status"], "changed")
        self.assertEqual([c["change"] for c in status.data["changes"]], ["modified"])
        self.assertIn("+- Rule two: a new rule.", status.data["diffs"][0]["diff"])

        short = sb.xagent("policy", "accept", "--review-note", "ok")
        self.assertEqual((short.code, short.data["error"]["kind"]), (2, "usage_error"))
        accepted = sb.xagent("policy", "accept", "--review-note",
                             "Rule two reviewed: it does not affect the charter.")
        self.assertEqual(accepted.code, 0, accepted.stdout)
        self.assertEqual(accepted.data["status"], "recorded")
        self.assertEqual([c["change"] for c in accepted.data["changes_reviewed"]], ["modified"])
        self.assertEqual(sb.run("Another task.").code, 0)
        reviews = (sb.home / "policy" / "reviews.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(reviews), 2)  # the sandbox's initial review and this one
        self.assertEqual(json.loads(reviews[-1])["review_note"], "Rule two reviewed: it does not affect the charter.")

    def test_a_detected_change_is_never_accepted_automatically(self):
        sb = Sandbox(self)
        sb.policy_file.write_text(SYNTHETIC_POLICY + "- changed\n", encoding="utf-8")
        for _ in range(2):
            self.assertEqual(sb.run("x").code, 12)
        self.assertEqual(sb.xagent("policy", "status").data["status"], "changed")

    def test_dry_run_reports_the_status_instead_of_refusing(self):
        sb = Sandbox(self)
        sb.policy_file.write_text("# different\n", encoding="utf-8")
        r = sb.run("x", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(r.data["policy"]["status"], "changed")

    def test_the_users_claude_md_is_optional_and_every_change_of_it_is_reviewed(self):
        """Absent from the beginning it is no problem, and xagent creates none. A file that appears (even an empty
        one), changes or disappears is a change, which is reviewed before the next delegation (D206)."""
        sb = Sandbox(self, policy=False)
        sb.policy_file.unlink()
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
        self.assertIn("no reviewed policy baseline", r.data["error"]["message"])    # the charter's first review
        sb.accept_policy()
        self.assertEqual(sb.run("x").code, 0)
        self.assertEqual(list(sb.claude_dir.iterdir()), [])
        for change, act in (("added", lambda: sb.policy_file.write_text("", encoding="utf-8")),
                            ("modified", lambda: sb.policy_file.write_text("- A rule.\n", encoding="utf-8")),
                            ("removed", sb.policy_file.unlink)):
            with self.subTest(change=change):
                act()
                r = sb.run("x")
                self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"), r.stdout)
                self.assertIn(f"CLAUDE.md ({change})", r.data["error"]["message"])
                self.assertEqual([c["change"] for c in sb.accept_policy()["changes_reviewed"]], [change])
                self.assertEqual(sb.run("x").code, 0)

    def test_unreadable_policy_is_reported_and_blocks_acceptance(self):
        """A file that exists but cannot be read is never taken for an absent one, optional or not (R-GOV-10)."""
        sb = Sandbox(self)
        sb.policy_file.unlink()
        sb.policy_file.mkdir()   # a folder where the file should be: reading it fails
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_unavailable"), r.stdout)
        self.assertIn("unreadable", r.data["error"]["message"])
        self.assertIn("report the problem to the user", r.data["error"]["message"])
        status = sb.xagent("policy", "status")
        self.assertEqual((status.code, status.data["status"]), (12, "unavailable"))
        a = sb.xagent("policy", "accept", "--review-note", "trying to accept an unreadable policy file")
        self.assertEqual((a.code, a.data["error"]["kind"]), (12, "policy_unavailable"))

    def test_no_baseline_requires_an_initial_review(self):
        sb = Sandbox(self, policy=False)
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_review_required"))
        self.assertIn("no reviewed policy baseline", r.data["error"]["message"])
        a = sb.xagent("policy", "accept", "--review-note", "initial consistency review of the synthetic policy")
        self.assertEqual((a.code, a.data["changes_reviewed"]), (0, "initial review"))
        again = sb.xagent("policy", "accept", "--review-note", "a second review with nothing changed")
        self.assertEqual(again.data["status"], "already_consistent")
        self.assertEqual(sb.run("x").code, 0)

    def test_unreadable_baseline_is_reported_not_replaced(self):
        sb = Sandbox(self)
        baseline = sb.home / "policy" / "baseline.json"
        baseline.write_text("{not json", encoding="utf-8")
        r = sb.run("x")
        self.assertEqual((r.code, r.data["error"]["kind"]), (12, "policy_unavailable"))
        self.assertEqual(baseline.read_text(encoding="utf-8"), "{not json")

    def test_imported_files_are_part_of_the_policy(self):
        sb = Sandbox(self, policy=False)
        rules = sb.claude_dir / "rules"
        rules.mkdir()
        (rules / "data.md").write_text("Data rule.\n", encoding="utf-8")
        sb.policy_file.write_text(
            SYNTHETIC_POLICY + "See @rules/data.md for data rules. Ask @someone or mail a@b.org.\n"
            "```\n@rules/in-code-block.md\n```\nAnd `@rules/inline.md` is code.\n", encoding="utf-8")
        with sb.policy_env() as pol:
            state, problems = pol.current_state(pol.load_policy_config())
        self.assertEqual(problems, [])
        self.assertEqual([Path(s["path"]).name for s in state["sources"]],
                         ["CLAUDE.md", "papercopter-shared.md", "data.md"])
        sb.accept_policy()
        (rules / "data.md").write_text("Data rule, changed.\n", encoding="utf-8")
        self.assertEqual(sb.run("x").code, 12)
        (rules / "data.md").unlink()
        r = sb.run("x")
        self.assertEqual(r.data["error"]["kind"], "policy_unavailable")
        self.assertIn("data.md", r.data["error"]["message"])

    def test_charter_change_requires_a_review(self):
        sb = Sandbox(self, policy=False)
        charter = sb.dir / "charter.md"
        shutil.copyfile(CHARTER, charter)
        with sb.policy_env() as pol:
            pol.accept(sb.home, "initial review with a copied charter", charter_path=charter)
            self.assertEqual(pol.check(sb.home, charter_path=charter)["status"], "consistent")
            charter.write_bytes(charter.read_bytes() + b"\nA new rule.\n")
            result = pol.check(sb.home, charter_path=charter)
        self.assertEqual(result["status"], "changed")
        self.assertEqual(result["changes"][0]["path"], str(charter))

    def test_extra_sources_from_the_policy_configuration(self):
        sb = Sandbox(self, policy=False)
        team = sb.dir / "team-rules.md"
        team.write_text("Team rule.\n", encoding="utf-8")
        cfg, optional = sb.dir / "policy.json", sb.dir / "optional.md"
        sources = [{"path": "{claude_config_dir}/CLAUDE.md", "required": True},
                   {"path": str(team), "role": "team rules", "required": True}]

        def configure(*sources: dict) -> None:
            cfg.write_text(json.dumps({"schema": "xagent.policy/1", "sources": sources}), encoding="utf-8")

        with sb.policy_env() as pol, mock.patch.dict(os.environ, {"XAGENT_POLICY_CONFIG": str(cfg)}):
            configure(*sources)
            pol.accept(sb.home, "review with an extra team rules source")
            configure(*sources, {"path": str(optional), "required": False})
            self.assertEqual(pol.check(sb.home)["status"], "consistent")  # a new source with no file: nothing to review
            team.write_text("Team rule, changed.\n", encoding="utf-8")
            self.assertEqual(pol.check(sb.home)["status"], "changed")
            pol.accept(sb.home, "the changed team rule reviewed")
            optional.write_text("Optional rule.\n", encoding="utf-8")
            self.assertEqual(pol.check(sb.home)["changes"], [{"path": str(optional), "change": "added"}])
            optional.unlink()
            optional.mkdir()
            self.assertEqual(pol.check(sb.home)["status"], "unavailable")   # unreadable, although optional
            optional.rmdir()
            team.unlink()
            result = pol.check(sb.home)                                     # required, and missing
        self.assertEqual((result["status"], result["problems"]), ("unavailable", [f"{team} (team rules): missing"]))

    def test_invalid_policy_configuration_is_an_error(self):
        sb = Sandbox(self)
        cfg = sb.dir / "policy.json"
        cfg.write_text(json.dumps({"schema": "xagent.policy/1", "sources": []}), encoding="utf-8")
        r = sb.run("x", env_extra={"XAGENT_POLICY_CONFIG": str(cfg)})
        self.assertEqual((r.code, r.data["error"]["kind"]), (3, "registry_invalid"))

    def test_reviewed_copies_are_kept_for_diffs(self):
        sb = Sandbox(self)
        baseline = json.loads((sb.home / "policy" / "baseline.json").read_text(encoding="utf-8"))
        digest = baseline["sources"][0]["sha256"]
        copy = sb.home / "policy" / "reviewed" / f"{digest}.txt"
        self.assertEqual(copy.read_text(encoding="utf-8"), SYNTHETIC_POLICY)
        self.assertEqual(baseline["charter"]["version"], import_lib("config").load_charter()[1]["version"])


class ImportSyntaxTests(unittest.TestCase):
    def test_only_path_like_tokens_outside_code_count(self):
        text = ("Use @docs/rules.md and @~/notes/extra.md. Mention @alice, mail x@y.com.\n"
                "```md\n@ignored/in-fence.md\n```\n`@ignored/inline.md` @plain.txt")
        self.assertEqual(policy.imports_of(text), ["docs/rules.md", "~/notes/extra.md", "plain.txt"])


class DataAuthorisationTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self, git=False, agent_overrides={"provider": "Google"})
        self.data = self.sb.dir / "projects" / "survey"
        (self.data / "raw").mkdir(parents=True)
        self.other = self.sb.dir / "projects" / "other"
        self.other.mkdir()

    def grant(self, *extra: str):
        return self.sb.xagent("data-auth", "grant", "--path", str(self.data), "--provider", "Google",
                              "--purpose", "code review of the survey pipeline",
                              "--user-statement", "Neon may read the survey project for this work.", *extra)

    def check(self, path: Path, *who: str):
        return self.sb.xagent("data-auth", "check", "--path", str(path), *(who or ("--agent", "neon")))

    def test_grant_is_limited_to_its_scope(self):
        g = self.grant()
        self.assertEqual(g.code, 0, g.stdout)
        self.assertEqual(g.data["id"], "DA-001")
        inside = self.check(self.data / "raw")
        self.assertEqual(inside.data["provider"], "Google")   # taken from the agent's registry entry
        self.assertEqual(inside.data["paths"][0]["covered_by"], ["DA-001"])
        self.assertEqual(self.check(self.other).data["paths"][0]["covered_by"], [])
        sibling = self.sb.dir / "projects" / "survey-2"
        sibling.mkdir()
        self.assertEqual(self.check(sibling).data["paths"][0]["covered_by"], [])  # a prefix is not a parent
        self.assertEqual(self.check(self.data, "--provider", "OpenAI").data["paths"][0]["covered_by"], [])

    def test_any_provider_and_categories(self):
        r = self.sb.xagent("data-auth", "grant", "--category", "synthetic benchmark data", "--provider", "any",
                           "--purpose", "benchmarks", "--user-statement", "Any provider may use the benchmarks.")
        self.assertEqual(r.code, 0, r.stdout)
        c = self.check(self.other, "--provider", "Anthropic")
        self.assertEqual(c.data["paths"][0]["covered_by"], [])   # a category grant is not a path match
        self.assertEqual(c.data["category_authorisations"][0]["categories"], ["synthetic benchmark data"])

    def test_revoked_and_expired_grants_do_not_count(self):
        self.grant()
        self.grant("--expires", "2000-01-01")
        r = self.sb.xagent("data-auth", "revoke", "DA-001", "--user-statement", "Withdrawn.")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(self.check(self.data).data["paths"][0]["covered_by"], [])
        self.assertEqual(self.sb.xagent("data-auth", "list").data["authorisations"], [])
        self.assertEqual(len(self.sb.xagent("data-auth", "list", "--all").data["authorisations"]), 2)
        again = self.sb.xagent("data-auth", "revoke", "DA-001", "--user-statement", "Again.")
        self.assertEqual(again.code, 2)

    def test_grant_needs_the_users_words_a_purpose_and_an_existing_path(self):
        base = ["data-auth", "grant", "--provider", "Google", "--purpose", "p"]
        cases = [
            [*base, "--path", str(self.data)],                                          # no statement
            ["data-auth", "grant", "--path", str(self.data), "--provider", "Google",
             "--user-statement", "yes"],                                               # no purpose
            [*base, "--path", str(self.sb.dir / "missing"), "--user-statement", "yes"],  # no such path
            [*base, "--user-statement", "yes"],                                          # no scope
            ["data-auth", "grant", "--path", str(self.data), "--purpose", "p", "--user-statement", "yes"],
            [*base, "--path", str(self.data), "--user-statement", "yes", "--expires", "soon"],
        ]
        for args in cases:
            r = self.sb.xagent(*args)
            self.assertEqual((r.code, r.data["error"]["kind"]), (2, "usage_error"), args)
        self.assertFalse((self.sb.home / "policy" / "data-authorisations.json").exists())


if __name__ == "__main__":
    unittest.main()
