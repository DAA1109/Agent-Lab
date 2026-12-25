"""Operational permission parity (xagent 0.7.0, D89): terminal network for Codex and Neon through
their CLIs' own per-invocation mechanisms, without disabling a sandbox or bypassing approvals.

Codex: `-c sandbox_workspace_write.network_access=true` in the develop profile (local probe with
`codex sandbox`, no model: HTTPS works, writes outside the workspace and .git stay refused).
Neon: the session-only agy setting `permissions.allow = ["read_url(*)"]` (`--settings`, never
saved), which agy also applies to its terminal sandbox's outbound network (agy documentation;
accepted by agy without a model call; the live evidence so far is recorded under R-GOV-05)."""

from __future__ import annotations

import json
import unittest

from tests.helpers import REAL_REGISTRY, import_lib

agy = import_lib("drivers.agy")
codex = import_lib("drivers.codex")
config = import_lib("config")

URLS_ALL = '{"permissions":{"allow":["read_url(*)"]}}'


def shipped(agent: str) -> dict:
    return json.loads(REAL_REGISTRY.read_text(encoding="utf-8"))["agents"][agent]


class ShippedProfilesTests(unittest.TestCase):
    def test_neon_profiles_allow_urls_and_keep_the_sandbox(self):
        cfg = shipped("neon")
        config.validate_agent("neon", cfg)
        for name, args in cfg["access_profiles"].items():
            with self.subTest(profile=name):
                self.assertIn("--sandbox", args)
                self.assertEqual(args[args.index("--settings") + 1], URLS_ALL)
                self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertEqual(cfg["access_profiles"]["develop"][:2], ["--mode", "auto"])
        self.assertEqual(cfg["access_profiles"]["read-only"][:2], ["--mode", "plan"])

    def test_codex_develop_has_network_read_only_keeps_its_sandbox(self):
        cfg = shipped("codex")
        self.assertIn("sandbox_workspace_write.network_access=true", cfg["access_profiles"]["develop"])
        self.assertEqual(cfg["access_profiles"]["read-only"], ["--sandbox", "read-only"])


class AgySessionSettingsTests(unittest.TestCase):
    """An access profile may open URL reading (and so the sandbox's network), never weaken the
    sandbox or the approvals."""

    def test_allowed(self):
        for value in (URLS_ALL, '{"permissions":{"allow":["read_url(github.com)", "read_url(pypi.org)"]}}',
                      '{"permissions":{"deny":["command(rm -rf)"], "ask":["read_url(example.com)"]}}',
                      '{"permissions":{"deny":[]}}', "{}"):
            with self.subTest(value=value):
                self.assertIsNone(agy.AgyDriver.check_profile_args(["--mode", "auto", "--settings", value]))

    def test_refused(self):
        for value in ('{"toolPermission":"always-proceed"}', '{"enableTerminalSandbox":false}',
                      '{"permissions":{"allow":["command(*)"]}}', '{"permissions":{"allow":["unsandboxed(*)"]}}',
                      '{"permissions":{"allow":["write_file(*)"]}}', '{"permissions":{"allow":["read_url(*)", "mcp(*)"]}}',
                      '{"permissions":{"allow":"read_url(*)"}}', '{"permissions":{"other":[]}}',
                      '{"permissions":[]}', "[]", "not json"):
            with self.subTest(value=value):
                self.assertIsNotNone(agy.AgyDriver.check_profile_args(["--mode", "auto", "--settings", value]))

    def test_url_access(self):
        self.assertEqual(agy.url_access(["--settings", URLS_ALL]), (["*"], []))
        self.assertEqual(agy.url_access(["--mode", "auto"]), ([], []))
        allowed, limited = agy.url_access(
            ["--settings", '{"permissions":{"allow":["read_url(github.com)"],"deny":["read_url(evil.example)"]}}'])
        self.assertEqual((allowed, limited), (["github.com"], ["read_url(evil.example)"]))
        self.assertIn("except", agy.url_access_phrase(
            ["--settings", '{"permissions":{"allow":["read_url(*)"],"ask":["read_url(x.org)"]}}']))


class EnvironmentNoteTests(unittest.TestCase):
    """The first prompt tells each agent what its own CLI allows, so it neither attempts a refused
    action nor works around a network it believes it lacks."""

    def test_neon_develop_with_urls(self):
        text = " ".join(agy.AgyDriver.environment_notes(["--mode", "auto", "--sandbox", "--settings", URLS_ALL]))
        self.assertNotIn("no network access", text)
        self.assertIn("can reach the network for every domain", text)
        self.assertIn("own URL tool needs no approval", text)
        self.assertIn("Git commands that write to the repository", text)   # other limits unchanged

    def test_neon_without_urls_still_has_no_network(self):
        text = " ".join(agy.AgyDriver.environment_notes(["--mode", "auto", "--sandbox"]))
        self.assertIn("no network access", text)
        self.assertNotIn("URL tool", text)

    def test_neon_plan_mode_with_urls(self):
        notes = agy.AgyDriver.environment_notes(["--mode", "plan", "--sandbox", "--settings", URLS_ALL])
        self.assertIn("plan mode", notes[1])
        self.assertIn("own URL tool needs no approval in this session for every domain", notes[1])
        for note in notes:
            self.assertIn("not a rule of the user", note)

    def test_codex_notes(self):
        on = " ".join(codex.CodexDriver.environment_notes(
            ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=true"]))
        off = " ".join(codex.CodexDriver.environment_notes(
            ["--sandbox", "workspace-write", "-c", "sandbox_workspace_write.network_access=false"]))
        read_only = " ".join(codex.CodexDriver.environment_notes(["--sandbox", "read-only"]))
        self.assertIn("your terminal commands have network access", on)
        self.assertNotIn("no network access", on)
        self.assertIn("no network access", off)
        self.assertIn("no network access", read_only)
        self.assertIn(".git folder is read-only", on)


if __name__ == "__main__":
    unittest.main()
