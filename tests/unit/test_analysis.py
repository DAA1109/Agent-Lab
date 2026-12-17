"""Unit tests of the analysis functions, imported directly from the xagent_lib package."""

from __future__ import annotations

import unittest

from tests.helpers import import_lib

diagnostics = import_lib("diagnostics")
governance = import_lib("governance")
runner = import_lib("runner")
agy = import_lib("drivers.agy")
agy_transcript = import_lib("drivers.agy_transcript")


class SectionTests(unittest.TestCase):
    def test_markdown_headings(self):
        sections, _ = diagnostics.split_sections("Intro\n## Summary\nDone.\n## Limitations\nnone\n"
                                       "## Infrastructure requests\n- add pytest\n")
        self.assertEqual(sections["Summary"], "Done.")
        self.assertIsNone(diagnostics.meaningful(sections["Limitations"]))
        self.assertEqual(diagnostics.meaningful(sections["Infrastructure requests"]), "- add pytest")

    def test_bold_and_colon_headings(self):
        sections, _ = diagnostics.split_sections("**Limitations:** the build step was skipped\n"
                                       "Open questions: none\n")
        self.assertEqual(diagnostics.meaningful(sections["Limitations"]), "the build step was skipped")
        self.assertIsNone(diagnostics.meaningful(sections["Open questions"]))

    def test_words_that_only_start_like_a_heading(self):
        sections, _ = diagnostics.split_sections("Summary of the work so far\n")
        self.assertEqual(sections, {})

    def test_none_variants(self):
        for text in ("none", "None.", "- none", "N/A", "Nothing to report", "None — all commands ran"):
            self.assertIsNone(diagnostics.meaningful(text), text)
        for text in ("None of the tests could run", "pytest missing"):
            self.assertIsNotNone(diagnostics.meaningful(text), text)

    def test_prose_excludes_code_and_reported_sections(self):
        text = ("Body text.\n```\npermission denied\n```\nUse `access is denied` here.\n"
                "## Limitations\n- the command was denied\n## Summary\nok\n")
        _, prose = diagnostics.split_sections(text)
        self.assertNotIn("permission denied", prose)
        self.assertNotIn("access is denied", prose)
        self.assertNotIn("was denied", prose)
        self.assertIn("Body text.", prose)


class HeuristicTests(unittest.TestCase):
    def test_denial_phrases(self):
        for text in ("The command was auto-denied.", "Permission denied when writing the file.",
                     "This requires user approval.", "It was blocked by the sandbox.",
                     "Access is denied.", "I am not allowed to run git."):
            found = diagnostics.heuristic_findings(text, "t")
            self.assertTrue(found and found[0]["kind"] == "permission", text)

    def test_incomplete_phrases(self):
        found = diagnostics.heuristic_findings("I could not run the integration tests.", "t")
        self.assertEqual(found[0]["kind"], "possibly_incomplete")

    def test_ordinary_text(self):
        self.assertEqual(diagnostics.heuristic_findings("All 42 tests passed and the docs were updated.", "t"), [])

    def test_present_tense_describes_the_deliverable(self):
        # P3 end-to-end run 20261216-215248-neon-bb4a: a parser summary (inline code already
        # removed, as split_sections does) was flagged as a permission problem twice.
        for text in ("- Whitespace-only strings (, , ) are rejected via .",
                     "so is rejected as having 3 decimal places.",
                     "Requests without a token are denied and oversized uploads are blocked."):
            self.assertEqual(diagnostics.heuristic_findings(text, "t"), [], text)

    def test_past_tense_events_still_count(self):
        for text in ("The write was rejected.", "My command was blocked.", "Both edits were denied."):
            found = diagnostics.heuristic_findings(text, "t")
            self.assertTrue(found and found[0]["kind"] == "permission", text)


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
            self.assertEqual(diagnostics.suspect_cause(text), cause, text)

    def test_infrastructure_paths(self):
        for path in (".claude/settings.json", "sub/requirements-dev.txt", "CLAUDE.md", ".gitignore"):
            self.assertTrue(governance.is_infra_path(path), path)
        # project deliverables (governance principle 2): CI pipelines, containers, manifests
        for path in ("src/app.py", "docs/requirements.md", "data/processed/out.csv",
                     ".github/workflows/ci.yml", "Dockerfile", "pyproject.toml", "infra/main.tf"):
            self.assertFalse(governance.is_infra_path(path), path)

    def test_status_parsing_with_rename(self):
        raw = " M src/a.py\0R  new.py\0old.py\0?? notes 中.txt\0"
        self.assertEqual(governance.parse_status_z(raw), {"src/a.py": " M", "new.py": "R ", "notes 中.txt": "??"})

    def test_transcript_findings(self):
        transcript = {"available": True, "steps": [
            {"step_index": 0, "type": "USER_INPUT", "status": "DONE", "model": None, "content": ""},
            {"step_index": 1, "type": "RUN_COMMAND", "status": "DENIED", "model": None, "content": "git push"},
            {"step_index": 2, "type": "RUN_COMMAND", "status": "ERROR", "model": None, "content": "make"},
            {"step_index": 3, "type": "PLANNER_RESPONSE", "status": "DONE", "model": "gemini-4-neon-high",
             "content": ""}]}
        findings, summary = agy_transcript.transcript_findings(transcript, "gemini-4-neon-high")
        self.assertEqual([f["kind"] for f in findings], ["permission", "step_incomplete"])
        self.assertEqual(summary["by_status"], {"DONE": 2, "DENIED": 1, "ERROR": 1})

    def test_profile_flag_allow_list(self):
        check = agy.AgyDriver.check_profile_args
        self.assertIsNone(check(["--mode", "auto", "--sandbox", "--effort", "high"]))
        self.assertIsNotNone(check(["--dangerously-skip-permissions"]))
        self.assertIsNotNone(check(["--mode"]))
        self.assertIsNotNone(check(["--model", "x"]))  # the adapter sets the model itself


class PromptTests(unittest.TestCase):
    def test_compose(self):
        self.assertEqual(runner.compose_prompt("Brief", None, continuation=False), "Brief")
        composed = runner.compose_prompt("Brief", "# Charter (v1)\nRules", continuation=False)
        self.assertEqual(composed, "# Charter (v1)\nRules\n\n---\n\n# Task brief\n\nBrief\n")
        follow = runner.compose_prompt("More", "# Charter (v1)", continuation=True)
        self.assertTrue(follow.startswith(runner.CONTINUATION_NOTE))
        self.assertTrue(runner.compose_prompt("-x", None, continuation=False).startswith("\n"))


if __name__ == "__main__":
    unittest.main()
