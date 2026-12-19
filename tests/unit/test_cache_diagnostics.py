"""Read-only cache diagnostics (xagent 0.11.0, D142): the provider-neutral figures, both request
readers, the runner's integration, and that nothing changes token accounting, the outcome or the exit
code."""

from __future__ import annotations

import json
import os
import sqlite3
import unittest
from pathlib import Path

from tests.helpers import Sandbox, import_lib

cache = import_lib("cache")
tokens = import_lib("tokens")
runner = import_lib("runner")
agy_transcript = import_lib("drivers.agy_transcript")
codex_threads = import_lib("readers.codex_threads")
agy_driver = import_lib("drivers.agy")
codex_driver = import_lib("drivers.codex")

AGY = agy_driver.AgyDriver.usage_semantics
CODEX = codex_driver.CodexDriver.usage_semantics
CAUSE_WORDS = ("because", "caused", "due to", "failure", "failed", "miss")


def agy_request(uncached: int, cached: int, output: int, at: str | None = None, **extra) -> dict:
    return {"seq": 0, "ref": "", "at": at, "model": "m", "turn": None,
            "usage": {"input_tokens": uncached, "cache_read_tokens": cached, "output_tokens": output},
            "preceding_tools": [], "preceding_images": 0, "preceding_user_input": False, "after_compaction": None,
            "in_run": True, **extra}


def reading(requests: list[dict], **extra) -> dict:
    for n, r in enumerate(requests, 1):
        r["seq"], r["ref"] = n, f"step {n}"
    return {"reader": "test/1", "source": "test", "validated_cli_versions": [], "status": "complete",
            "requests": requests, "unavailable": {}, "notes": [], **extra}


class FigureTests(unittest.TestCase):
    def test_hit_rate_is_token_weighted_and_the_threshold_is_strict(self):
        # 0% of 1,000 and 100% of 9,000: the mean of shares would be 50%, the token-weighted rate 90%
        diag, rows = cache.diagnostics(reading([agy_request(1000, 0, 10), agy_request(0, 9000, 10),
                                                agy_request(50, 50, 1)]), AGY)
        run = diag["run"]
        self.assertEqual((run["input_total"], run["input_cached"], run["input_uncached"], run["output"]),
                         (10100, 9050, 1050, 21))
        self.assertEqual(run["hit_rate"], round(9050 / 10100, 4))
        self.assertEqual(run["low_cache_requests"], 1)          # exactly 50% cached is not low-cache
        self.assertEqual(run["low_cache_input_uncached"], 1000)
        self.assertEqual(run["no_cache_requests"], 1)
        self.assertEqual(run["threshold_tokens"], 1050 + 21)    # the same measure as token accounting

    def test_codex_semantics_take_the_cached_part_out_of_the_input(self):
        usage = {"input_tokens": 4000, "cached_input_tokens": 500, "output_tokens": 60, "reasoning_output_tokens": 20}
        req = {**agy_request(0, 0, 0), "usage": usage}
        diag, _ = cache.diagnostics(reading([req]), CODEX)
        self.assertEqual((diag["run"]["input_total"], diag["run"]["input_cached"], diag["run"]["input_uncached"]),
                         (4000, 500, 3500))
        self.assertEqual(diag["run"]["output"], 60)              # reasoning is part of the output: counted once
        self.assertEqual(diag["run"]["threshold_tokens"], 3560)
        self.assertEqual(diag["run"]["severe_low_cache_requests"], 0)   # 12.5% cached: low, not severe

    def test_streaks_recovery_severity_and_neighbours(self):
        rows = cache.annotate([agy_request(900, 100, 1, "2026-12-19T10:00:00Z"),
                               agy_request(950, 50, 1, "2026-12-19T10:00:08Z"),
                               agy_request(10, 990, 1, "2026-12-19T10:00:10Z")], AGY)
        self.assertEqual([r["low_cache_streak"] for r in rows], [1, 2, 0])
        self.assertEqual([r["severe"] for r in rows], [False, True, False])
        self.assertEqual(rows[1]["seconds_since_previous"], 8.0)
        self.assertEqual(rows[1]["next_cached_share"], 0.99)
        self.assertIsNone(rows[2]["next_cached_share"])
        s = cache.summary(rows)
        self.assertEqual((s["longest_low_cache_streak"], s["recovered_next_request"], s["severe_low_cache_requests"]),
                         (2, 1, 1))
        self.assertEqual(s["first_request_of_conversation"], {"included": True, "low_cache": True})

    def test_a_missing_cached_count_is_unknown_not_zero(self):
        req = agy_request(1000, 0, 10)
        del req["usage"]["cache_read_tokens"]
        diag, _ = cache.diagnostics(reading([req, agy_request(10, 990, 1)]), AGY)
        self.assertEqual(diag["run"]["requests"], 2)
        self.assertEqual(diag["run"]["requests_with_usage"], 1)
        self.assertEqual(diag["run"]["low_cache_requests"], 0)   # not taken for an uncached request
        self.assertTrue(any("left out of the totals" in n for n in diag["notes"]))

    def test_observed_facts_never_name_a_cause(self):
        rows = cache.annotate([agy_request(10, 5000, 1, "2026-12-19T10:00:00Z"),
                               agy_request(4000, 10, 1, "2026-12-19T10:20:00Z", preceding_images=2,
                                           after_compaction=True, preceding_user_input=True),
                               agy_request(4000, 10, 1, "2026-12-19T10:20:05Z")], AGY)
        facts = cache.observed_context(rows[1])
        self.assertIn("1200 s after the previous request", facts)
        self.assertIn("2 image(s) added since the previous request", facts)
        self.assertIn("after a context compaction recorded by the CLI", facts)
        self.assertIn("the first request after a new message to the agent", facts)
        text = " ".join(facts + cache.observed_context(rows[2])).lower()
        for word in CAUSE_WORDS:
            self.assertNotIn(word, text)
        diag, _ = cache.diagnostics(reading([agy_request(1, 1, 1)]), AGY)
        self.assertIn("not a confirmed cache failure", diag["definition"])
        self.assertIn("cause", diag["unavailable"])

    def test_run_scoping_by_time(self):
        reqs = [agy_request(5, 5, 1, "2026-12-19T09:59:59Z", in_run=None),
                agy_request(5, 5, 1, "2026-12-19T10:00:00Z", in_run=None),
                agy_request(5, 5, 1, "2026-12-19T11:00:01+01:00", in_run=None)]   # 10:00:01 UTC
        diag, rows = cache.diagnostics(reading(reqs), AGY, run_started="2026-12-19T11:00:00+01:00")
        self.assertEqual([r["seq"] for r in rows], [2, 3])
        self.assertEqual((diag["run"]["requests"], diag["conversation"]["requests"]), (2, 3))
        self.assertTrue(rows[0]["first_in_run"])
        _, rows = cache.diagnostics(reading([dict(r, in_run=None) for r in reqs]), AGY,
                                    run_started="2026-12-19T10:00:00Z", run_ended="2026-12-19T10:00:00Z")
        self.assertEqual([r["seq"] for r in rows], [2])

    def test_accounting_check(self):
        diag, _ = cache.diagnostics(reading([agy_request(100, 50, 10)]), AGY, run_figures={
            "available": True, "input_uncached": 100, "input_cached": 50, "output": 10, "threshold_tokens": 110})
        self.assertEqual(diag["accounting_check"]["status"], "match")
        diag, _ = cache.diagnostics(reading([agy_request(100, 50, 10)]), AGY, run_figures={
            "available": True, "input_uncached": 120, "input_cached": 50, "output": 10, "threshold_tokens": 130})
        self.assertEqual(diag["accounting_check"]["status"], "mismatch")
        self.assertEqual(diag["accounting_check"]["differences"]["input_uncached"],
                         {"requests": 100, "token_accounting": 120})
        diag, _ = cache.diagnostics(reading([agy_request(100, 50, 10)]), AGY, run_figures={"available": False})
        self.assertEqual(diag["accounting_check"]["status"], "not_checked")

    def test_unavailable_readings(self):
        diag, rows = cache.diagnostics(None, AGY)
        self.assertEqual((diag["available"], rows), (False, []))
        diag, _ = cache.diagnostics({"reader": "x/1", "status": "unknown", "requests": [], "notes": ["gone"]}, AGY)
        self.assertEqual((diag["available"], diag["reason"], diag["reader"]), (False, "gone", "x/1"))
        diag, _ = cache.diagnostics(reading([agy_request(1, 1, 1)]), None)
        self.assertFalse(diag["available"])

    def test_listing_is_capped(self):
        reqs = [agy_request(1000, 0, 1) for _ in range(cache.MAX_LISTED + 5)]
        diag, rows = cache.diagnostics(reading(reqs), AGY)
        self.assertEqual(len(diag["low_cache_requests"]), cache.MAX_LISTED)
        self.assertEqual(diag["run"]["low_cache_requests"], cache.MAX_LISTED + 5)
        self.assertEqual(len(rows), cache.MAX_LISTED + 5)
        self.assertTrue(any("cache_requests.jsonl" in n for n in diag["notes"]))

    def test_alert_context_is_a_share_never_a_deduction(self):
        diag, _ = cache.diagnostics(reading([agy_request(3000, 0, 10), agy_request(100, 2900, 10)]), AGY)
        ctx = cache.alert_context(diag, 3220)
        self.assertEqual((ctx["low_cache_requests"], ctx["low_cache_input_uncached"]), (1, 3000))
        self.assertEqual(ctx["share_of_threshold_tokens"], round(3000 / 3220, 4))
        ta = {"conversation": {"threshold_tokens": 3220, "complete": True}}
        limits = {"conversation_threshold_tokens": 1000, "conversation_limit_tokens": 2_000_000}
        alert = runner.usage_alert_for(ta, {"threshold_tokens": 3220}, limits, diag)
        self.assertEqual((alert["kind"], alert["tokens"]), ("usage_review", 3220))   # the figure is unchanged
        self.assertEqual(alert["cache"], ctx)
        self.assertIn("is not subtracted", alert["detail"])
        self.assertIsNone(runner.usage_alert_for(ta, {"threshold_tokens": 3220},
                                                 {**limits, "conversation_threshold_tokens": 5000}, diag))
        no_cache = runner.usage_alert_for(ta, {"threshold_tokens": 3220}, limits, None)
        self.assertIsNone(no_cache["cache"])
        self.assertNotIn("Cache diagnostics", no_cache["detail"])


class AgyReaderTests(unittest.TestCase):
    def write(self, steps: list[dict]) -> Path:
        sb = Sandbox(self, git=False)
        path = Path(sb.transcript_template.replace("{conversation_id}", "c1"))
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(s) + "\n" for s in steps), encoding="utf-8", newline="\n")
        return path

    def steps(self) -> list[dict]:
        return [{"step_index": 0, "type": "USER_INPUT", "content": "SECRET-MESSAGE"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "model": "m", "created_at": "2026-12-19T10:00:00Z",
                 "input_tokens": 1000, "cache_read_tokens": 0, "output_tokens": 5, "content": "SECRET-THINKING",
                 "tool_calls": [{"name": "view_file", "args": {"AbsolutePath": "\"SECRET-ARGUMENT\""}}]},
                {"step_index": 2, "type": "GENERIC", "content": "SECRET-OUTPUT",
                 "media": [{"mimeType": "image/png", "data": "SECRET-IMAGE"}]},
                {"step_index": 3, "type": "PLANNER_RESPONSE", "model": "m", "created_at": "2026-12-19T10:00:09Z",
                 "input_tokens": 2000, "cache_read_tokens": 10, "output_tokens": 5},
                {"step_index": 4, "type": "USER_INPUT", "content": "SECRET-MESSAGE"},
                {"step_index": 5, "type": "PLANNER_RESPONSE", "model": "m", "created_at": "2026-12-19T10:05:00Z",
                 "input_tokens": 20, "cache_read_tokens": 2990, "output_tokens": 5}]

    def test_requests_with_their_preceding_steps(self):
        r = agy_transcript.read_requests(self.write(self.steps()), 0)
        self.assertEqual((r["status"], len(r["requests"])), ("complete", 3))
        first, second, third = r["requests"]
        self.assertEqual((first["preceding_tools"], first["preceding_user_input"]), (None, True))
        self.assertEqual((second["preceding_tools"], second["preceding_images"]), (["view_file"], 1))
        self.assertEqual((third["preceding_tools"], third["preceding_user_input"]), ([], True))
        self.assertEqual(second["usage"], {"input_tokens": 2000, "cache_read_tokens": 10, "output_tokens": 5})
        self.assertNotIn("SECRET", json.dumps(r))

    def test_the_offset_selects_the_run(self):
        path = self.write(self.steps())
        r = agy_transcript.read_requests(path, 4)
        self.assertEqual([q["in_run"] for q in r["requests"]], [False, False, True])
        r = agy_transcript.read_requests(path, 99)    # beyond the end: found by time instead
        self.assertEqual([q["in_run"] for q in r["requests"]], [None, None, None])
        self.assertTrue(any("found by time" in n for n in r["notes"]))

    def test_missing_or_empty_transcripts(self):
        self.assertEqual(agy_transcript.read_requests(None, 0)["status"], "unknown")
        self.assertEqual(agy_transcript.read_requests(Path("C:/nonexistent/t.jsonl"), 0)["status"], "unknown")
        r = agy_transcript.read_requests(self.write([{"type": "USER_INPUT"}, {"type": "PLANNER_RESPONSE"}]), 0)
        self.assertEqual((r["status"], r["requests"]), ("unknown", []))


class CodexReaderTests(unittest.TestCase):
    def home(self, rollout_lines: list[dict] | None, *, path: str | None = None) -> tuple[Path, str]:
        sb = Sandbox(self, git=False)
        home = sb.dir / "codex-home"
        rollout = home / "sessions" / "2026" / "12" / "19" / "rollout-t1.jsonl"
        rollout.parent.mkdir(parents=True)
        if rollout_lines is not None:
            rollout.write_text("".join(json.dumps(x) + "\n" for x in rollout_lines), encoding="utf-8")
        con = sqlite3.connect(home / "state_5.sqlite")
        with con:
            con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT)")
            con.execute("INSERT INTO threads VALUES ('t1', ?)", (path or str(rollout),))
        con.close()
        return home, "t1"

    @staticmethod
    def record(response: str, total: int, cached: int, thread: str = "t1", at: str = "2026-12-19T10:00:00.000Z"):
        return {"timestamp": at, "type": "token_usage_record",
                "payload": {"thread_id": thread, "turn_id": "u1", "response_id": response, "model": "gpt-6.3-astra",
                            "usage": {"input_tokens": total, "cached_input_tokens": cached, "output_tokens": 7}}}

    def test_requests_tools_compaction_and_no_content(self):
        lines = [{"timestamp": "2026-12-19T10:00:00Z", "type": "event_msg", "payload": {"type": "task_started"}},
                 {"timestamp": "2026-12-19T10:00:00Z", "type": "response_item",
                  "payload": {"type": "message", "role": "user", "content": [{"type": "input_text",
                                                                              "text": "SECRET-MESSAGE"}]}},
                 self.record("r1", 1000, 0),
                 {"timestamp": "2026-12-19T10:00:01Z", "type": "response_item",
                  "payload": {"type": "custom_tool_call", "call_id": "c", "name": "exec", "input": "SECRET-ARGUMENT"}},
                 {"timestamp": "2026-12-19T10:00:01Z", "type": "response_item",
                  "payload": {"type": "custom_tool_call_output", "call_id": "c", "output": "SECRET-OUTPUT"}},
                 {"timestamp": "2026-12-19T10:00:02Z", "type": "compacted",
                  "payload": {"type": "additional_tools", "message": "SECRET-SUMMARY"}},
                 self.record("r2", 3000, 100),
                 self.record("r2", 3000, 100),                       # the same response recorded twice
                 self.record("r9", 999, 0, thread="other"),          # another thread's record
                 self.record("r3", 3100, 3000)]
        home, thread = self.home(lines)
        r = codex_threads.read_thread_requests(home, thread)
        self.assertEqual((r["status"], [q["ref"] for q in r["requests"]]),
                         ("complete", ["request 1", "request 2", "request 3"]))
        one, two, three = r["requests"]
        self.assertEqual((one["preceding_user_input"], one["after_compaction"]), (True, False))
        self.assertEqual((two["preceding_tools"], two["after_compaction"]), (["exec"], True))
        self.assertEqual(three["preceding_tools"], [])
        self.assertEqual(two["usage"], {"input_tokens": 3000, "cached_input_tokens": 100, "output_tokens": 7})
        self.assertTrue(any("counted once" in n for n in r["notes"]))
        self.assertTrue(any("other threads" in n for n in r["notes"]))
        self.assertNotIn("SECRET", json.dumps(r))

    def test_a_rollout_outside_sessions_is_not_read(self):
        sb = Sandbox(self, git=False)
        outside = sb.dir / "elsewhere.jsonl"
        outside.write_text(json.dumps(self.record("r1", 10, 0)) + "\n", encoding="utf-8")
        home, thread = self.home(None, path=str(outside))
        r = codex_threads.read_thread_requests(home, thread)
        self.assertEqual((r["status"], r["requests"]), ("unknown", []))
        self.assertIn("outside CODEX_HOME/sessions", r["notes"][0])

    @unittest.skipUnless(os.name == "nt", "Windows extended-length paths")
    def test_a_resumed_threads_extended_length_path_is_the_same_location(self):
        # Codex 0.178.0 records a resumed thread's rollout as \\?\C:\...: inside sessions it is read,
        # outside it is still refused
        sb = Sandbox(self, git=False)
        home = sb.dir / "codex-home"
        rollout = home / "sessions" / "2026" / "12" / "19" / "rollout-t1.jsonl"
        rollout.parent.mkdir(parents=True)
        rollout.write_text(json.dumps(self.record("r1", 10, 0)) + "\n", encoding="utf-8")
        outside = sb.dir / "elsewhere.jsonl"
        outside.write_text(json.dumps(self.record("r1", 10, 0)) + "\n", encoding="utf-8")
        con = sqlite3.connect(home / "state_5.sqlite")
        with con:
            con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT)")
            con.execute("INSERT INTO threads VALUES ('t1', ?), ('t2', ?)",
                        ("\\\\?\\" + str(rollout.resolve()), "\\\\?\\" + str(outside.resolve())))
        con.close()
        self.assertEqual(codex_threads.read_thread_requests(home, "t1")["status"], "complete")
        refused = codex_threads.read_thread_requests(home, "t2")
        self.assertEqual(refused["status"], "unknown")
        self.assertIn("outside CODEX_HOME/sessions", refused["notes"][0])

    def test_missing_state_unknown_thread_and_compressed_rollout(self):
        sb = Sandbox(self, git=False)
        self.assertIn("not found", codex_threads.read_thread_requests(sb.dir, "t1")["notes"][0])
        home, _ = self.home([self.record("r1", 10, 0)])
        self.assertIn("not in this CODEX_HOME", codex_threads.read_thread_requests(home, "t2")["notes"][0])
        rollout = home / "sessions" / "2026" / "12" / "19" / "rollout-t1.jsonl"
        rollout.rename(rollout.with_name(rollout.name + ".zst"))
        self.assertIn(".zst", codex_threads.read_thread_requests(home, "t1")["notes"][0])


class FailingDriver:
    usage_semantics = AGY

    def read_requests(self, ctx):
        raise RuntimeError("simulated reader failure")


class RunnerTests(unittest.TestCase):
    def test_a_failing_reader_never_fails_the_run(self):
        sb = Sandbox(self, git=False)
        diag, warnings = runner.read_cache_diagnostics(FailingDriver(), {}, "c1", None, {}, "2026-12-19T10:00:00Z",
                                                       None, sb.dir)
        self.assertFalse(diag["available"])
        self.assertIn("simulated reader failure", diag["reason"])
        self.assertIn("token accounting is unaffected", warnings[0])

    def test_no_conversation_no_reading(self):
        diag, warnings = runner.read_cache_diagnostics(FailingDriver(), {}, None, None, {}, "x", None, Path("."))
        self.assertEqual((diag["available"], warnings), (False, []))


class NeonIntegrationTests(unittest.TestCase):
    def test_first_run_and_continuation(self):
        sb = Sandbox(self)
        r = sb.run(scenario="cache")
        self.assertEqual((r.code, r.data["exit_code"]), (0, 0), r.stdout)
        diag = r.data["cache_diagnostics"]
        self.assertTrue(diag["available"])
        self.assertEqual((diag["reader"], diag["status"]), ("agy-requests/1", "complete"))
        run = diag["run"]
        self.assertEqual((run["requests"], run["input_uncached"], run["input_cached"], run["output"]),
                         (3, 3580, 2800, 90))
        self.assertEqual((run["low_cache_requests"], run["severe_low_cache_requests"], run["recovered_next_request"]),
                         (2, 2, 1))
        self.assertEqual(diag["accounting_check"]["status"], "match")
        self.assertTrue(diag["run_requests"]["basis"].startswith("the reader"))
        # token accounting is unchanged: every uncached token counts, low-cache or not
        self.assertEqual(r.data["token_accounting"]["run"]["threshold_tokens"], 3580 + 90)
        low = diag["low_cache_requests"]
        self.assertEqual([x["ref"] for x in low], ["step 1", "step 3"])
        self.assertIn("1 image(s) added since the previous request", low[1]["observed"])
        self.assertIn("13 s after the previous request", low[1]["observed"])
        rows = (sb.run_dir(r) / "cache_requests.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(rows), 3)
        self.assertNotIn("SECRET", (sb.run_dir(r) / "cache_requests.jsonl").read_text(encoding="utf-8"))
        self.assertNotIn("SECRET", json.dumps(diag))

        c = sb.xagent("continue", r.data["run_id"], "--brief-file", str(sb.brief("Go on.")), scenario="cache")
        self.assertEqual(c.code, 0, c.stdout)
        diag = c.data["cache_diagnostics"]
        self.assertEqual((diag["run"]["requests"], diag["conversation"]["requests"]), (3, 6))
        self.assertEqual((diag["run"]["input_uncached"], diag["run"]["input_cached"]), (2880, 4800))
        self.assertEqual(diag["run"]["low_cache_requests"], 1)          # the image read is cached on this turn
        self.assertEqual(diag["accounting_check"]["status"], "match")
        self.assertEqual(c.data["token_accounting"]["run"]["threshold_tokens"], 2880 + 90)

    def test_a_usage_alert_carries_the_cache_context(self):
        sb = Sandbox(self)
        r = sb.run("Do the task.", "--usage-alert", "1000", scenario="cache")
        self.assertEqual(r.code, 0, r.stdout)
        alert = next(a for a in r.data["coordination_alerts"] if a["kind"] == "usage_review")
        self.assertEqual(alert["tokens"], 3670)
        self.assertEqual((alert["cache"]["low_cache_requests"], alert["cache"]["low_cache_input_uncached"]),
                         (2, 3500))
        self.assertIn("Consider whether low cache use contributed materially", alert["detail"])

    def test_without_per_request_usage_the_diagnostics_say_so(self):
        sb = Sandbox(self)
        r = sb.run()
        self.assertEqual(r.code, 0, r.stdout)
        diag = r.data["cache_diagnostics"]
        self.assertFalse(diag["available"])
        self.assertIn("no model request with usage", diag["reason"])
        self.assertFalse(any("cache diagnostics" in w for w in r.data["warnings"]))
        self.assertFalse((sb.run_dir(r) / "cache_requests.jsonl").exists())

    def test_a_failed_run_has_the_field(self):
        sb = Sandbox(self)
        r = sb.run(scenario="nonzero")
        self.assertNotEqual(r.code, 0)
        self.assertIn("cache_diagnostics", r.data)


class CodexIntegrationTests(unittest.TestCase):
    def test_first_run_and_continuation(self):
        sb = Sandbox(self, codex=True)
        r = sb.run_codex(scenario="cache")
        self.assertEqual((r.code, r.data["exit_code"]), (0, 0), r.stdout)
        diag = r.data["cache_diagnostics"]
        self.assertTrue(diag["available"], diag)
        self.assertEqual((diag["reader"], diag["status"]), ("codex-requests/1", "complete"))
        run = diag["run"]
        self.assertEqual((run["requests"], run["input_total"], run["input_cached"], run["input_uncached"],
                          run["output"]), (4, 20500, 11500, 9000, 290))
        self.assertEqual((run["low_cache_requests"], run["severe_low_cache_requests"]), (2, 1))
        self.assertEqual(diag["accounting_check"]["status"], "match")
        self.assertEqual(r.data["token_accounting"]["run"]["threshold_tokens"], 9000 + 290)
        self.assertEqual(diag["run_requests"]["basis"], "time")
        self.assertRegex(diag["run_requests"]["from"], r"\.\d{6}\+00:00$")   # to the microsecond
        low = diag["low_cache_requests"][1]
        self.assertEqual((low["preceding_tools"], low["after_compaction"]), (["view_image"], True))
        self.assertIn("after a context compaction recorded by the CLI", low["observed"])
        self.assertIn("preceding_images", diag["unavailable"])
        self.assertNotIn("SECRET", json.dumps(diag))
        self.assertNotIn("SECRET", (sb.run_dir(r) / "cache_requests.jsonl").read_text(encoding="utf-8"))

        c = sb.xagent("continue", r.data["run_id"], "--brief-file", str(sb.brief("Go on.")), scenario="cache")
        self.assertEqual(c.code, 0, c.stdout)
        diag = c.data["cache_diagnostics"]
        self.assertEqual((diag["run"]["requests"], diag["conversation"]["requests"]), (4, 8))
        self.assertEqual((diag["run"]["input_cached"], diag["run"]["input_uncached"]), (17000, 4500))
        self.assertEqual(diag["accounting_check"]["status"], "match")

    def test_without_a_rollout_the_diagnostics_say_so(self):
        sb = Sandbox(self, codex=True)
        r = sb.run_codex()
        self.assertEqual(r.code, 0, r.stdout)
        diag = r.data["cache_diagnostics"]
        self.assertFalse(diag["available"])
        self.assertIn("rollout path is missing", diag["reason"])


if __name__ == "__main__":
    unittest.main()
