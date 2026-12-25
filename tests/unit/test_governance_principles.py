"""Tests for the governance principles adopted on 2026-12-16 (docs/governance.md).

1. Unified operational permissions: the common rules bind every agent, Claude included;
   the agent gets the project's instruction files, as Claude does.
2. Infrastructure of the development environment is reserved for Claude; a project's own
   deliverables (CI pipelines, containers, manifests, infrastructure code) are not.
3. Claude's coordination duties give it no technical authority; roles are set per task.
Provider limits are labelled as such, separately from the user's policy.
"""

from __future__ import annotations

import itertools
import re
import unittest

from tests.helpers import Sandbox, import_lib

governance = import_lib("governance")
config = import_lib("config")
diagnostics = import_lib("diagnostics")
agy = import_lib("drivers.agy")


def governance_limits(r) -> list[dict]:
    return [l for l in r.data["limitations"] if l["kind"] == "governance"]


class ReservedInfrastructureTests(unittest.TestCase):
    def test_categories(self):
        cases = {
            ".claude/settings.json": "agent configuration",
            "AGENTS.md": "agent configuration",
            "sub/GEMINI.md": "agent configuration",
            ".gitattributes": "Git configuration",
            "requirements-dev.txt": "dependencies",
            "poetry.lock": "dependencies",
            ".devcontainer/devcontainer.json": "development environment",
            ".python-version": "development environment",
            ".pre-commit-config.yaml": "shared tooling",
        }
        for path, category in cases.items():
            self.assertEqual(governance.reserved_category(path), category, path)

    def test_project_deliverables_are_not_reserved(self):
        for path in (".github/workflows/ci.yml", "Dockerfile", "docker-compose.yml", "infra/main.tf",
                     "db/migrations/001_init.sql", "deploy/k8s.yaml", "pyproject.toml", "package.json"):
            self.assertIsNone(governance.reserved_category(path), path)

    def test_manifests(self):
        for path in ("pyproject.toml", "sub/setup.cfg", "web/package.json", "setup.py"):
            self.assertTrue(governance.is_manifest_path(path), path)
        for path in ("requirements.txt", "package-lock.json", "src/pyproject_tools.py"):
            self.assertFalse(governance.is_manifest_path(path), path)

    def test_agent_editing_project_deliverables_is_ordinary_work(self):
        sb = Sandbox(self)
        r = sb.run(scenario="edit_project_files")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertEqual(governance_limits(r), [])
        self.assertEqual(sorted(r.data["workspace_changes"]["attribution"]["agent_paths"]),
                         [".github/workflows/ci.yml", "Dockerfile", "pyproject.toml"])
        manifest_warnings = [w for w in r.data["warnings"] if "project manifests" in w]
        self.assertEqual(len(manifest_warnings), 1, r.data["warnings"])
        self.assertIn("pyproject.toml", manifest_warnings[0])
        self.assertNotIn("ci.yml", manifest_warnings[0])

    def test_reserved_edit_names_its_category(self):
        sb = Sandbox(self)
        r = sb.run(scenario="edit_infra")
        self.assertEqual(r.code, 10, r.stdout)
        self.assertIn("reserved infrastructure files changed (dependencies): requirements.txt",
                      governance_limits(r)[0]["detail"])


class CommonRulesAndInstructionFilesTests(unittest.TestCase):
    def environment(self, sb: Sandbox, r) -> str:
        prompt = (sb.run_dir(r) / "prompt.md").read_text(encoding="utf-8")
        return prompt[prompt.index("# Environment"):prompt.index("# Task brief")]

    def test_project_instruction_files_are_listed(self):
        sb = Sandbox(self)
        (sb.ws / "CLAUDE.md").write_text("Use British spelling.\n", encoding="utf-8")
        (sb.ws / ".claude").mkdir()
        (sb.ws / ".claude" / "CLAUDE.md").write_text("x\n", encoding="utf-8")
        (sb.ws / "AGENTS.md").write_text("y\n", encoding="utf-8")
        (sb.ws / "CLAUDE.local.md").write_text("personal\n", encoding="utf-8")
        env = self.environment(sb, sb.run("Fix it."))
        self.assertIn("Project instruction files", env)
        for name in ("CLAUDE.md", ".claude", "AGENTS.md"):
            self.assertIn(name, env)
        self.assertNotIn("CLAUDE.local.md", env)  # personal to the user; not pointed out

    def test_no_instruction_files(self):
        sb = Sandbox(self)
        self.assertIn("Project instruction files: none found", self.environment(sb, sb.run("Fix it.")))

    def test_charter_states_the_three_principles(self):
        charter, meta = config.load_charter()
        self.assertEqual(meta["version"], "10")
        self.assertIn("for every agent equally, Claude included", charter)
        # v6 (P3 end-to-end run 20261216-215953-neon-743c): leaving another agent's files to it,
        # as the brief divided the work, was reported as a limitation of Neon's own work.
        self.assertIn("Work that the brief assigns to someone else", charter)
        self.assertIn("is not a limitation of yours when you leave it to them", charter)
        self.assertIn("Where a rule requires approval for an action, report a requirement", charter)
        self.assertIn("do not make Claude's technical judgement superior to yours", charter)
        self.assertIn("What a project delivers is not reserved", charter)
        # v7 (0.7.0): each harness decides about its own native subagents, their models and efforts.
        self.assertIn("The user explicitly authorises you to decide for yourself whether to use your CLI's "
                      "native subagents (sub-agents) for delegation or parallel work", charter)
        self.assertIn("choose their models and reasoning efforts from those available to you", charter)
        self.assertIn("using them is optional", charter)
        self.assertIn("subagents", charter)
        self.assertNotIn("ends your turn", charter)  # a provider fact: in the driver's notes now

    def test_xagent_reads_the_reply_that_the_charter_asks_for(self):
        """The headings, status words, tags and "none" are a contract between the charter's text and the program that
        monitors the work (D206): a change on one side alone would blind it, and nothing else would fail."""
        charter = config.load_charter()[0]
        form, _, rules = charter.partition("\n## Your reply\n")[2].partition("\n- Status: one of ")
        self.assertEqual(re.findall("^## (.+)$", form, re.M),
                         [s for s in diagnostics.CHARTER_SECTIONS if s != "Infrastructure requests"])   # its v1 name
        words = rules.partition(", followed by")[0].split(", ")
        self.assertEqual([diagnostics.parse_status(f"{w}: because.")[0] for w in words], list(diagnostics.TASK_STATUSES))
        importance = re.findall(r"^- `\[(\w+)\]`: ", charter, re.M)
        timing = re.findall(r"^- `(\w+)`: needed ", charter, re.M)
        self.assertEqual((tuple(importance), timing), (diagnostics.IMPORTANCE_ORDER, ["current", "future"]))
        for i, t in itertools.product(importance, timing):
            [item] = diagnostics.parse_requirements(f"- [{i}, {t}] a thing: why", "Requirements")
            self.assertEqual((item["severity"], item["timing"]), (i, t))
        self.assertIn('Write "none" in a section with nothing to report.', rules)
        self.assertIsNone(diagnostics.meaningful("none"))


class ProviderLimitTests(unittest.TestCase):
    def test_agy_notes_are_labelled_as_provider_limits(self):
        notes = agy.AgyDriver.environment_notes(["--mode", "auto", "--sandbox"])
        self.assertEqual(len(notes), 2)
        for note in notes:
            self.assertIn("not a rule of the user", note)
        self.assertIn("Claude can do that step for you", notes[1])
        self.assertNotIn("bypass", " ".join(notes))  # the rule against circumventing is common, in the charter

    def test_plan_mode_note_replaces_the_sandbox_note(self):
        """Phase 3 L2: in plan mode every terminal command is refused, so the auto-mode sandbox note
        (commands run, but without network) would mislead."""
        notes = agy.AgyDriver.environment_notes(["--mode", "plan", "--sandbox"])
        self.assertEqual(len(notes), 2)
        self.assertIn("plan mode", notes[1])
        self.assertIn("Use your file tools", notes[1])
        self.assertNotIn("no network access", " ".join(notes))


if __name__ == "__main__":
    unittest.main()
