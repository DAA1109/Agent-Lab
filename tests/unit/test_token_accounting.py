"""H3 (xagent 0.9.0): provider-neutral token accounting.

threshold_tokens = uncached input + output, for every provider: cached input (cache reads) is left
out, and reasoning tokens are counted once. agy reports input without its cache reads and Codex
reports input with its cached part, so the same formula needs each CLI's own semantics. The figure
is an operational alert metric, never a cost or quota; the CLI's own usage object stays in the
record unchanged.
"""

from __future__ import annotations

import json
import unittest

from tests.helpers import Sandbox, force_kill, import_lib

tokens = import_lib("tokens")
runner = import_lib("runner")
config = import_lib("config")
drivers = import_lib("drivers")

AGY = drivers.DRIVERS["agy"].usage_semantics
CODEX = drivers.DRIVERS["codex"].usage_semantics


class NormaliseTests(unittest.TestCase):
    def test_codex_input_includes_cached(self):
        """The pilot's Codex planning call C1 (20261217-150126-codex-5a87), as recorded."""
        usage = {"input_tokens": 1035987, "cached_input_tokens": 964627, "cache_write_input_tokens": 0,
                 "output_tokens": 17434, "reasoning_output_tokens": 8098, "total_tokens": 1053421}
        n = tokens.normalise(usage, CODEX)
        self.assertEqual((n["input_total"], n["input_uncached"], n["input_cached"]), (1035987, 71360, 964627))
        self.assertEqual((n["output"], n["reasoning"], n["reasoning_in_output"]), (17434, 8098, True))
        self.assertEqual(n["processed_total"], 1053421)          # the old total_tokens
        self.assertEqual(n["threshold_tokens"], 71360 + 17434)   # 88,794: Codex's own blended total
        self.assertEqual(n["notes"], [])

    def test_agy_input_excludes_cache_reads(self):
        """The pilot's Neon conversation after N2 (20261217-151349-neon-ac37): cache reads are not
        subtracted again from an input that already excludes them."""
        usage = {"input_tokens": 138122, "output_tokens": 78066, "thinking_tokens": 56680,
                 "cache_read_tokens": 313652, "total_tokens": 216188}
        n = tokens.normalise(usage, AGY)
        self.assertEqual((n["input_total"], n["input_uncached"], n["input_cached"]), (451774, 138122, 313652))
        self.assertEqual(n["threshold_tokens"], 216188)          # agy's own total: input + output
        self.assertEqual(n["processed_total"], 451774 + 78066)
        self.assertTrue(n["reasoning_in_output"])                # thinking not added again

    def test_reasoning_outside_output_or_unknown_is_added(self):
        usage = {"in": 100, "out": 40, "r": 30}
        separate = tokens.UsageSemantics(input="in", output="out", input_includes_cached=False, reasoning="r",
                                         reasoning_in_output=False)
        unknown = tokens.UsageSemantics(input="in", output="out", input_includes_cached=False, reasoning="r")
        self.assertEqual(tokens.normalise(usage, separate)["threshold_tokens"], 170)
        n = tokens.normalise(usage, unknown)
        self.assertEqual(n["threshold_tokens"], 170)
        self.assertIn("unknown", n["notes"][0])

    def test_inconsistent_figures_err_on_the_high_side(self):
        n = tokens.normalise({"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 9,
                              "cache_read_tokens": 0, "total_tokens": 15}, AGY)
        self.assertEqual((n["threshold_tokens"], n["reasoning_in_output"]), (24, False))
        self.assertIn("exceeds output", n["notes"][0])
        n = tokens.normalise({"input_tokens": 100, "cached_input_tokens": 150, "output_tokens": 10,
                              "reasoning_output_tokens": 0}, CODEX)
        self.assertEqual(n["threshold_tokens"], 110)
        self.assertIn("exceeds input", n["notes"][0])

    def test_missing_counts_are_reported_not_invented(self):
        n = tokens.normalise({"total_tokens": 30}, AGY)
        self.assertFalse(n["available"])
        self.assertIsNone(n["threshold_tokens"])
        self.assertIn("no valid", n["notes"][0])
        n = tokens.normalise({"input_tokens": 20, "output_tokens": 5}, CODEX)
        self.assertEqual(n["threshold_tokens"], 25)
        self.assertIn("cached input taken as 0", n["notes"][0])
        self.assertIsNone(tokens.normalise(None, AGY))

    def test_add_for_a_counter_that_restarted(self):
        a = tokens.normalise({"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 2}, AGY)
        b = tokens.normalise({"input_tokens": 4, "output_tokens": 1, "cache_read_tokens": 0}, AGY)
        self.assertEqual(tokens.add(a, b)["threshold_tokens"], 20)
        self.assertIsNone(tokens.add(a, None))


class AccountingTests(unittest.TestCase):
    ALERT = {"tokens": 1_000_000, "source": "registry"}

    def test_a_counter_that_went_down_is_added_not_trusted(self):
        previous = {"run_id": "r1", "usage": {"input_tokens": 100, "output_tokens": 50, "cache_read_tokens": 0},
                    "unreported_runs": []}
        ta = tokens.accounting(AGY, run_id="r2", usage=None, usage_scope="conversation", continued=True,
                               conversation_usage={"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0},
                               previous=previous, alert=self.ALERT)
        self.assertEqual(ta["conversation"]["threshold_tokens"], 165)
        self.assertTrue(ta["conversation"]["basis"].startswith("restarted"))
        self.assertEqual(ta["run_basis"], "unavailable")
        self.assertTrue(any("may overcount" in n for n in ta["notes"]))

    def test_unreported_runs_are_named(self):
        previous = {"run_id": "r1", "usage": {"input_tokens": 100, "output_tokens": 50}, "unreported_runs": ["r2"]}
        ta = tokens.accounting(AGY, run_id="r3", usage=None, conversation_usage=None, usage_scope="conversation",
                               continued=True, previous=previous, alert=self.ALERT)
        self.assertEqual(ta["conversation"]["unreported_runs"], ["r2", "r3"])
        self.assertFalse(ta["conversation"]["complete"])

    def test_a_driver_without_semantics(self):
        ta = tokens.accounting(None, run_id="r1", usage={"total_tokens": 5}, conversation_usage=None,
                               usage_scope="run", continued=False, previous=None, alert=self.ALERT)
        self.assertIsNone(ta["run"])
        self.assertIn("declares no usage semantics", ta["notes"][0])


class AlertTests(unittest.TestCase):
    def chain(self, conversation, chain_runs=1):
        limits = dict(config.COORDINATION_DEFAULTS)
        current = {"root_run_id": "r1", "task_status": "completed", "timing": {"wall_s": 1},
                   "token_accounting": {"run": {"available": True, "threshold_tokens": 400},
                                        "conversation": {"available": True, "threshold_tokens": conversation},
                                        "alert": {"tokens": limits["conversation_threshold_tokens"],
                                                  "source": "registry"}}}
        return runner.chain_summary(None, current, limits)

    def test_default_is_one_million_per_conversation(self):
        self.assertEqual(config.COORDINATION_DEFAULTS["conversation_threshold_tokens"], 1_000_000)
        self.assertNotIn("chain_tokens", config.COORDINATION_DEFAULTS)
        _, alerts = self.chain(999_999)
        self.assertEqual(alerts, [])
        _, alerts = self.chain(1_000_000)
        self.assertEqual([a["kind"] for a in alerts], ["usage_review"])
        detail = alerts[0]["detail"]
        self.assertIn("1,000,000 threshold tokens", detail)
        self.assertIn("not a cost or quota", detail)
        self.assertIn("--usage-review", detail)
        self.assertIn("no user approval needed", detail)

    def test_second_tier_at_two_million_needs_the_user(self):
        self.assertEqual(config.COORDINATION_DEFAULTS["conversation_limit_tokens"], 2_000_000)
        _, alerts = self.chain(1_999_999)
        self.assertEqual([a["kind"] for a in alerts], ["usage_review"])
        _, alerts = self.chain(2_000_000)
        self.assertEqual([a["kind"] for a in alerts], ["usage_limit"])
        self.assertIn("Ask the user", alerts[0]["detail"])
        self.assertIn("--usage-approved", alerts[0]["detail"])

    def test_chain_keeps_both_figures(self):
        chain, _ = self.chain(5000)
        self.assertEqual(chain["threshold_tokens"], 400)
        self.assertEqual(chain["threshold_unknown_runs"], 0)
        self.assertIn("total_tokens", chain)

    def test_registry_key_renamed(self):
        registry = json.loads((config.DEFAULT_REGISTRY).read_text(encoding="utf-8"))
        for name, cfg in registry["agents"].items():
            self.assertEqual(cfg["coordination"]["conversation_threshold_tokens"], 1_000_000, name)
            self.assertEqual(cfg["coordination"]["conversation_limit_tokens"], 2_000_000, name)
            self.assertNotIn("chain_tokens", cfg["coordination"], name)


class EndToEndTests(unittest.TestCase):
    def test_agy_run_and_continuation(self):
        sb = Sandbox(self)
        first = sb.run()
        ta = first.data["token_accounting"]
        self.assertEqual(ta["schema"], "xagent.tokens/2")
        self.assertIn("not a financial cost", ta["metric"])
        self.assertEqual(ta["semantics"]["input_includes_cached"], False)
        self.assertEqual((ta["run"]["threshold_tokens"], ta["run_basis"]), (15, "reported"))
        self.assertEqual((ta["conversation"]["threshold_tokens"], ta["conversation"]["basis"]),
                         (15, "agent CLI totals"))
        self.assertEqual(ta["alert"], {"tokens": 1_000_000, "source": "registry"})
        self.assertEqual(first.data["usage"]["total_tokens"], 15)     # the CLI's own object, unchanged
        second = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "f.md")))
        ta = second.data["token_accounting"]
        self.assertEqual((ta["run"]["threshold_tokens"], ta["run_basis"]), (15, "difference"))
        self.assertEqual(ta["conversation"]["threshold_tokens"], 30)
        self.assertEqual(second.data["chain"]["threshold_tokens"], 30)
        index = [json.loads(line) for line in (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["threshold_tokens"], e["conversation_threshold_tokens"]) for e in index],
                         [(15, 15), (15, 30)])

    def test_usage_alert_override_is_kept_for_the_conversation(self):
        sb = Sandbox(self)
        first = sb.run("x", "--usage-alert", "20")
        self.assertEqual(first.data["token_accounting"]["alert"],
                         {"tokens": 20, "source": "--usage-alert", "set_in_run": first.data["run_id"]})
        self.assertEqual(first.data["coordination_alerts"], [])
        second = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "f.md")))
        self.assertEqual(second.data["token_accounting"]["alert"]["set_in_run"], first.data["run_id"])
        self.assertEqual([a["kind"] for a in second.data["coordination_alerts"]], ["usage_review"])
        self.assertIn("30 threshold tokens", second.data["coordination_alerts"][0]["detail"])
        # Raising the threshold does not stand in for the review of the continuation that raises it.
        refused = sb.xagent("continue", second.data["run_id"], "--brief-file", str(sb.brief("Go.", "g.md")),
                            "--usage-alert", "100")
        self.assertEqual((refused.code, refused.data["error"]["kind"]), (3, "usage_review_required"))
        third = sb.xagent("continue", second.data["run_id"], "--brief-file", str(sb.brief("Go.", "g.md")),
                          "--usage-alert", "100", "--usage-review", "Progress is steady; one step left.")
        self.assertEqual(third.data["token_accounting"]["alert"]["tokens"], 100)
        self.assertEqual(third.data["coordination_alerts"], [])
        fourth = sb.xagent("continue", third.data["run_id"], "--brief-file", str(sb.brief("Go.", "h.md")))
        self.assertEqual(fourth.code, 0, fourth.stdout)   # 45 < 100: no review needed now
        bad = sb.run("x", "--usage-alert", "0")
        self.assertEqual(bad.code, 2, bad.stdout)

    def test_codex_cached_input_is_excluded(self):
        sb = Sandbox(self, git=False, codex=True)
        r = sb.run_codex()
        ta = r.data["token_accounting"]
        self.assertEqual(r.data["usage"]["total_tokens"], 1500)       # input 1200 (200 cached) + output 300
        self.assertEqual((ta["run"]["input_uncached"], ta["run"]["threshold_tokens"]), (1000, 1300))
        self.assertEqual(ta["run"]["processed_total"], 1500)
        self.assertTrue(ta["semantics"]["input_includes_cached"])

    def test_a_run_without_usage_keeps_the_last_known_conversation_figure(self):
        """A turn stopped by the timeout reports no usage; its tokens appear in the CLI's next totals."""
        sb = Sandbox(self, git=False, codex=True)
        first = sb.run_codex("Start.")
        stopped = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "b2.md")),
                            "--timeout", "1", scenario="partial_then_hang", timeout=90)
        pid = int(sb.pid_file.read_text(encoding="utf-8").split()[0])
        self.addCleanup(force_kill, pid)
        ta = stopped.data["token_accounting"]
        self.assertIsNone(ta["run"])
        self.assertEqual(ta["run_basis"], "unavailable")
        conv = ta["conversation"]
        self.assertEqual((conv["threshold_tokens"], conv["complete"]), (1300, False))
        self.assertEqual(conv["basis"], f"last known, after run {first.data['run_id']}")
        self.assertEqual(stopped.data["chain"]["threshold_unknown_runs"], 1)
        r = sb.xagent("continue", stopped.data["run_id"], "--brief-file", str(sb.brief("Go on.", "b3.md")),
                      scenario="resume")
        conv = r.data["token_accounting"]["conversation"]
        self.assertEqual((conv["threshold_tokens"], conv["complete"]), (2600, True))

    def test_usage_without_counts_is_reported_as_unknown(self):
        """The CLI's usage object has no input or output count: no figure is invented."""
        sb = Sandbox(self)
        r = sb.run(scenario="no_transcript")             # usage {"total_tokens": 1}
        ta = r.data["token_accounting"]
        self.assertEqual((ta["run_basis"], ta["run"]["available"], ta["run"]["threshold_tokens"]),
                         ("unavailable", False, None))
        self.assertIn("this run's own usage is unknown", ta["notes"][0])
        self.assertIsNone(ta["conversation"])
        self.assertEqual(r.data["chain"]["threshold_unknown_runs"], 1)
        self.assertEqual(r.data["usage"], {"total_tokens": 1})   # kept as reported


if __name__ == "__main__":
    unittest.main()
