"""Reasoning-effort selection (xagent 0.6.0), for agent CLIs that set the effort apart from the
model: the registry's efforts per model, the default, and refusal instead of substitution.
Neon's model ids carry the effort, so it has no separate setting. The end-to-end runs with an
effort are in test_codex."""

from __future__ import annotations

import unittest
from unittest import mock

from tests.helpers import Sandbox, import_lib

base = import_lib("drivers.base")
drivers = import_lib("drivers")
config = import_lib("config")
common = import_lib("common")


class EffortDriver(base.Driver):
    name = "effort-test"
    supports_effort = True

    @classmethod
    def check_profile_args(cls, args):
        return None


def entry(**kw) -> dict:
    cfg = {"driver": "effort-test", "executable": "x.exe", "models": ["m-big", "m-small"],
           "default_model": "m-big", "default_access": "develop", "access_profiles": {"develop": []},
           "default_timeout_s": 60,
           "efforts": {"m-big": ["low", "high", "xhigh"], "m-small": ["low", "high"]}, "default_effort": "xhigh"}
    cfg.update(kw)
    return cfg


class RegistryTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(drivers.DRIVERS, {"effort-test": EffortDriver()})
        patcher.start()
        self.addCleanup(patcher.stop)

    def bad(self, cfg: dict, fragment: str) -> None:
        with self.assertRaises(common.XagentError) as cm:
            config.validate_agent("tester", cfg)
        self.assertEqual(cm.exception.kind, "registry_invalid")
        self.assertIn(fragment, cm.exception.message)

    def test_valid_forms(self):
        config.validate_agent("tester", entry())
        config.validate_agent("tester", entry(efforts=["low", "high"], default_effort="high"))
        config.validate_agent("tester", entry(default_effort=None))
        no_efforts = entry()
        del no_efforts["efforts"], no_efforts["default_effort"]
        config.validate_agent("tester", no_efforts)

    def test_invalid_forms(self):
        self.bad(entry(efforts={"m-big": ["high"]}), "every model")                       # m-small missing
        self.bad(entry(efforts={"m-big": ["high"], "m-small": ["high"], "other": ["x"]}), "every model")
        self.bad(entry(efforts={"m-big": [], "m-small": ["low"]}), "every model")
        self.bad(entry(efforts=["high\n-c other=1"]), "effort names")                     # nothing unsafe in argv
        self.bad(entry(efforts=[]), "effort names")
        self.bad(entry(default_effort="max"), "default_effort")
        cfg = entry()
        del cfg["efforts"]
        self.bad(cfg, "default_effort needs efforts")

    def test_a_driver_that_does_not_pass_efforts_cannot_have_them(self):
        cfg = entry(driver="agy", access_profiles={"develop": ["--mode", "auto"]})
        self.bad(cfg, "does not pass a reasoning effort")

    def test_allowed_efforts(self):
        self.assertEqual(common.allowed_efforts(entry(), "m-small"), ["low", "high"])
        self.assertEqual(common.allowed_efforts(entry(efforts=["a"]), "m-small"), ["a"])
        self.assertEqual(common.allowed_efforts({}, "m"), [])


class CheckedEffortTests(unittest.TestCase):
    def test_default_and_explicit(self):
        self.assertEqual(config.checked_effort(entry(), "t", "m-big", None), "xhigh")
        self.assertEqual(config.checked_effort(entry(), "t", "m-small", "low"), "low")
        self.assertIsNone(config.checked_effort(entry(default_effort=None), "t", "m-big", None))

    def test_refused_never_substituted(self):
        for model, requested, fragment in (("m-small", "xhigh", "(requested)"),   # not supported by that model
                                           ("m-small", None, "(default)"),        # the default does not fit it
                                           ("m-big", "max", "(requested)")):
            with self.subTest(model=model, requested=requested):
                with self.assertRaises(common.XagentError) as cm:
                    config.checked_effort(entry(), "t", model, requested)
                self.assertEqual(cm.exception.kind, "policy_refused")
                self.assertIn(fragment, cm.exception.message)
                self.assertIn("does not substitute", cm.exception.message)

    def test_agent_without_efforts(self):
        cfg = {"models": ["gemini-4-neon-high"]}
        self.assertIsNone(config.checked_effort(cfg, "neon", "gemini-4-neon-high", None))
        with self.assertRaises(common.XagentError) as cm:
            config.checked_effort(cfg, "neon", "gemini-4-neon-high", "high")
        self.assertIn("model ids carry it", cm.exception.message)


class NeonCommandLineTests(unittest.TestCase):
    def test_neon_refuses_effort_and_records_none(self):
        sb = Sandbox(self, git=False)
        r = sb.run("Do the task.", "--effort", "high", "--dry-run")
        self.assertEqual(r.code, 3, r.stdout)
        self.assertIn("no separate reasoning-effort setting", r.data["error"]["message"])
        r = sb.run("Do the task.", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertIsNone(r.data["effort"])

    def test_agents_lists_efforts(self):
        sb = Sandbox(self, git=False)
        r = sb.xagent("agents")
        self.assertEqual(r.code, 0, r.stdout)
        self.assertIsNone(r.data["agents"]["neon"]["efforts"])


if __name__ == "__main__":
    unittest.main()
