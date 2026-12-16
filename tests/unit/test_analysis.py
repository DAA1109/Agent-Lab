"""Unit tests of the analysis functions, imported directly from xagent.py."""

from __future__ import annotations

import unittest

from tests.helpers import load_xagent

X = load_xagent()


class SectionTests(unittest.TestCase):
    def test_markdown_headings(self):
        sections, _ = X.split_sections("Intro\n## Summary\nDone.\n## Limitations\nnone\n"
                                       "## Infrastructure requests\n- add pytest\n")
        self.assertEqual(sections["Summary"], "Done.")
        self.assertIsNone(X.meaningful(sections["Limitations"]))
        self.assertEqual(X.meaningful(sections["Infrastructure requests"]), "- add pytest")

    def test_bold_and_colon_headings(self):
        sections, _ = X.split_sections("**Limitations:** the build step was skipped\n"
                                       "Open questions: none\n")
        self.assertEqual(X.meaningful(sections["Limitations"]), "the build step was skipped")
        self.assertIsNone(X.meaningful(sections["Open questions"]))

    def test_words_that_only_start_like_a_heading(self):
        sections, _ = X.split_sections("Summary of the work so far\n")
        self.assertEqual(sections, {})

    def test_none_variants(self):
        for text in ("none", "None.", "- none", "N/A", "Nothing to report", "None — all commands ran"):
            self.assertIsNone(X.meaningful(text), text)
        for text in ("None of the tests could run", "pytest missing"):
            self.assertIsNotNone(X.meaningful(text), text)

    def test_prose_excludes_code_and_reported_sections(self):
        text = ("Body text.\n```\npermission denied\n```\nUse `access is denied` here.\n"
                "## Limitations\n- the command was denied\n## Summary\nok\n")
        _, prose = X.split_sections(text)
        self.assertNotIn("permission denied", prose)
        self.assertNotIn("access is denied", prose)
        self.assertNotIn("was denied", prose)
        self.assertIn("Body text.", prose)


class HeuristicTests(unittest.TestCase):
    def test_denial_phrases(self):
        for text in ("The command was auto-denied.", "Permission denied when writing the file.",
                     "This requires user approval.", "It was blocked by the sandbox.",
                     "Access is denied.", "I am not allowed to run git."):
            found = X.heuristic_findings(text, "t")
            self.assertTrue(found and found[0]["kind"] == "permission", text)

    def test_incomplete_phrases(self):
        found = X.heuristic_findings("I could not run the integration tests.", "t")
        self.assertEqual(found[0]["kind"], "possibly_incomplete")

    def test_ordinary_text(self):
        self.assertEqual(X.heuristic_findings("All 42 tests passed and the docs were updated.", "t"), [])


class ClassificationTests(unittest.TestCase):
    def test_suspected_causes(self):
        cases = {
            'conversation "abc" not found': "conversation_not_found",
            "print timeout exceeded": "timeout",
            "Run /logout to sign in with another account.": "auth",
            "RESOURCE_EXHAUSTED: quota exceeded": "quota",
            "unknown model gemini-9": "model",
            "proxy connection refused": "network",
            "something else entirely": None,
        }
        for text, cause in cases.items():
            self.assertEqual(X.suspect_cause(text), cause, text)

    def test_infrastructure_paths(self):
        for path in (".claude/settings.json", "sub/requirements-dev.txt", "pyproject.toml", "CLAUDE.md",
                     ".github/workflows/ci.yml", ".gitignore"):
            self.assertTrue(X.is_infra_path(path), path)
        for path in ("src/app.py", "docs/requirements.md", "data/processed/out.csv"):
            self.assertFalse(X.is_infra_path(path), path)

    def test_status_parsing_with_rename(self):
        raw = " M src/a.py\0R  new.py\0old.py\0?? notes 中.txt\0"
        self.assertEqual(X.parse_status_z(raw), {"src/a.py": " M", "new.py": "R ", "notes 中.txt": "??"})

    def test_transcript_findings(self):
        transcript = {"available": True, "steps": [
            {"step_index": 0, "type": "USER_INPUT", "status": "DONE", "model": None, "content": ""},
            {"step_index": 1, "type": "RUN_COMMAND", "status": "DENIED", "model": None, "content": "git push"},
            {"step_index": 2, "type": "RUN_COMMAND", "status": "ERROR", "model": None, "content": "make"},
            {"step_index": 3, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-high",
             "content": ""}]}
        findings, summary = X.transcript_findings(transcript, "gemini-4-neon-high")
        self.assertEqual([f["kind"] for f in findings], ["permission", "step_incomplete"])
        self.assertEqual(summary["by_status"], {"DONE": 2, "DENIED": 1, "ERROR": 1})

    def test_profile_flag_allow_list(self):
        check = X.AgyDriver.check_profile_args
        self.assertIsNone(check(["--mode", "auto", "--sandbox", "--effort", "high"]))
        self.assertIsNotNone(check(["--dangerously-skip-permissions"]))
        self.assertIsNotNone(check(["--mode"]))
        self.assertIsNotNone(check(["--model", "x"]))  # the adapter sets the model itself


class PromptTests(unittest.TestCase):
    def test_compose(self):
        self.assertEqual(X.compose_prompt("Brief", None, continuation=False), "Brief")
        composed = X.compose_prompt("Brief", "# Charter (v1)\nRules", continuation=False)
        self.assertEqual(composed, "# Charter (v1)\nRules\n\n---\n\n# Task brief\n\nBrief\n")
        follow = X.compose_prompt("More", "# Charter (v1)", continuation=True)
        self.assertTrue(follow.startswith(X.CONTINUATION_NOTE))
        self.assertTrue(X.compose_prompt("-x", None, continuation=False).startswith("\n"))


if __name__ == "__main__":
    unittest.main()
