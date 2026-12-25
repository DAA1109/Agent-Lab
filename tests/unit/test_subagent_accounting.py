"""H3 (xagent 0.10.0): native subagent usage, and the two-tier usage thresholds.

Neither agent CLI's own figures include the native subagents an agent starts. xagent reads them
after each run from the CLI's own records (Codex: CODEX_HOME's state database and rollouts; agy: the
children's transcripts), read-only, and keeps the agent's own, the subagents' and the combined
figures apart. The thresholds apply to the combined conversation figure: at the first (review),
Claude records its assessment before continuing; at the second (approval), the user's approval.

All records here are synthetic, built in temporary folders; the pilot's figures are reproduced
with the same token counts (Codex run 6860: 15,250 + 4,517; Neon conversation cc299da5: 27,087 +
25,996, the parent's transcript equal to agy's reported totals).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from tests.helpers import Sandbox, import_lib, remove_tree

tokens = import_lib("tokens")
runner = import_lib("runner")
drivers = import_lib("drivers")
codex_threads = import_lib("readers.codex_threads")
agy_children = import_lib("readers.agy_children")

AGY = drivers.DRIVERS["agy"].usage_semantics
CODEX = drivers.DRIVERS["codex"].usage_semantics
SECRET = "acct-SECRET-0123"
PROMPT = "SECRET PROMPT TEXT"


def tmpdir(testcase) -> Path:
    path = Path(tempfile.mkdtemp(prefix="xagent-h3-"))
    testcase.addCleanup(remove_tree, path)
    return path


def cusage(inp: int, cached: int, out: int, reasoning: int = 0) -> dict:
    return {"input_tokens": inp, "cached_input_tokens": cached, "output_tokens": out,
            "reasoning_output_tokens": reasoning, "total_tokens": inp + out}


def build_codex_home(base: Path, root: str, children: list[dict]) -> Path:
    """A CODEX_HOME with Codex 0.178.0's state database (in WAL mode, as Codex keeps it) and rollouts.

    children: {"id", "parent", "lines": [rollout events] or None (no rollout written), "path": override}."""
    home = base / "codex-home"
    sessions = home / "sessions" / "2026" / "12" / "18"
    sessions.mkdir(parents=True)
    con = sqlite3.connect(home / "state_5.sqlite")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, model TEXT, reasoning_effort TEXT, "
                "agent_nickname TEXT, agent_role TEXT, agent_path TEXT, thread_source TEXT, cli_version TEXT, "
                "tokens_used INTEGER, creator_user_id TEXT, creator_account_id TEXT)")
    con.execute("CREATE TABLE thread_spawn_edges (parent_thread_id TEXT, child_thread_id TEXT PRIMARY KEY, "
                "status TEXT)")
    con.execute("INSERT INTO threads (id, thread_source, creator_user_id, creator_account_id) VALUES (?, 'exec', ?, ?)",
                (root, SECRET, SECRET))
    for n, child in enumerate(children):
        path = child.get("path") or sessions / f"rollout-2026-12-18T00-00-0{n}-{child['id']}.jsonl"
        if child.get("lines") is not None:
            Path(path).write_text("".join(json.dumps(x) + "\n" for x in child["lines"]), encoding="utf-8")
        con.execute("INSERT INTO threads VALUES (?, ?, 'gpt-6.3-astra', 'medium', ?, 'worker', ?, 'subagent', "
                    "'0.178.0', ?, ?, ?)", (child["id"], str(path), child.get("name"), f"/root/{child['id']}",
                                            child.get("tokens_used"), SECRET, SECRET))
        con.execute("INSERT INTO thread_spawn_edges VALUES (?, ?, 'open')", (child["parent"], child["id"]))
    con.commit()
    con.close()
    return home


def rollout(thread: str, parent: str, records: list[tuple[str, dict]], effort: str = "medium",
            token_count: dict | None = None) -> list[dict]:
    lines = [{"type": "session_meta", "payload": {"id": thread, "parent_thread_id": parent,
                                                  "thread_source": "subagent", "agent_nickname": "x",
                                                  "base_instructions": PROMPT}},
             {"type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": effort}},
             {"type": "response_item", "payload": {"type": "message", "content": PROMPT}}]
    for response_id, usage in records:
        lines.append({"type": "token_usage_record", "payload": {"thread_id": thread, "response_id": response_id,
                                                                "usage": usage[0], "thread_token_usage": usage[1]}})
    if token_count:
        lines.append({"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": token_count},
                                                       "rate_limits": {"plan_type": SECRET}}})
    return lines


class CodexReaderTests(unittest.TestCase):
    ROOT = "019b0000-0000-7000-8000-000000000001"

    def pilot_home(self, base: Path) -> Path:
        dirac = cusage(67322, 52868, 796)       # the pilot's Dirac: 15,250 threshold tokens
        confucius = cusage(97638, 94402, 1281)  # Confucius: 4,517
        half = cusage(30000, 20000, 400)
        return build_codex_home(base, self.ROOT, [
            {"id": "child-dirac", "parent": self.ROOT, "name": "Dirac",
             "lines": rollout("child-dirac", self.ROOT, [("r1", (half, half)), ("r1", (half, half)),
                                                         ("r2", (cusage(37322, 32868, 396), dirac))],
                              token_count=dirac),
             "tokens_used": dirac["total_tokens"]},
            {"id": "child-confucius", "parent": self.ROOT, "name": "Confucius",
             "lines": rollout("child-confucius", self.ROOT, [("q1", (confucius, confucius))]),
             "tokens_used": confucius["total_tokens"]},
            {"id": "grandchild", "parent": "child-dirac", "name": "Nested",
             "lines": rollout("grandchild", "child-dirac", [("g1", (cusage(100, 0, 10), cusage(100, 0, 10)))])},
        ])

    def test_descendants_usage_and_relationships(self):
        base = tmpdir(self)
        home = self.pilot_home(base)
        db = home / "state_5.sqlite"
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        r = codex_threads.read_descendants(home, self.ROOT)
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)   # read-only
        self.assertEqual(r["status"], "complete")
        by_id = {c["id"]: c for c in r["children"]}
        self.assertEqual(set(by_id), {"child-dirac", "child-confucius", "grandchild"})
        self.assertEqual((by_id["grandchild"]["depth"], by_id["grandchild"]["parent_id"]), (2, "child-dirac"))
        dirac = by_id["child-dirac"]
        self.assertEqual((dirac["name"], dirac["model"], dirac["effort"]), ("Dirac", "gpt-6.3-astra", "medium"))
        # The cumulative figure is the last one, never a sum of cumulative figures; a repeated
        # record of the same request is counted once.
        self.assertEqual((dirac["requests"], dirac["duplicate_records"]), (2, 1))
        self.assertEqual(tokens.normalise(dirac["usage"], CODEX)["threshold_tokens"], 15_250)
        acc = tokens.subagent_accounting(CODEX, r, None, False)
        self.assertEqual(acc["conversation"]["threshold_tokens"], 15_250 + 4_517 + 110)
        text = json.dumps(r)
        for secret in (SECRET, PROMPT, "rate_limits", "plan_type"):
            self.assertNotIn(secret, text)

    def test_incomplete_records_are_partial_never_invented(self):
        base = tmpdir(self)
        outside = base / "elsewhere.jsonl"
        outside.write_text(json.dumps({"type": "token_usage_record", "payload": {}}) + "\n", encoding="utf-8")
        home = build_codex_home(base, self.ROOT, [
            {"id": "no-rollout", "parent": self.ROOT, "lines": None, "tokens_used": 999},
            {"id": "outside", "parent": self.ROOT, "lines": None, "path": str(outside)},
            {"id": "ok", "parent": self.ROOT, "lines": rollout("ok", self.ROOT, [("a", (cusage(10, 0, 5),) * 2)])},
        ])
        zst = home / "sessions" / "2026" / "12" / "18" / "rollout-z.jsonl"
        Path(str(zst) + ".zst").write_bytes(b"\x28\xb5\x2f\xfd")
        con = sqlite3.connect(home / "state_5.sqlite")
        con.execute("INSERT INTO threads (id, rollout_path) VALUES ('zipped', ?)", (str(zst),))
        con.execute("INSERT INTO thread_spawn_edges VALUES (?, 'zipped', 'closed')", (self.ROOT,))
        con.commit()
        con.close()
        r = codex_threads.read_descendants(home, self.ROOT)
        self.assertEqual(r["status"], "partial")
        by_id = {c["id"]: c for c in r["children"]}
        for cid in ("no-rollout", "outside", "zipped"):
            self.assertEqual((by_id[cid]["usage_status"], by_id[cid]["usage"]), ("unknown", None), cid)
        self.assertIn("outside CODEX_HOME", by_id["outside"]["notes"][0])
        self.assertIn("compressed", by_id["zipped"]["notes"][0])
        self.assertEqual(by_id["no-rollout"]["provider_tokens_used"], 999)    # kept, not used as a figure
        acc = tokens.subagent_accounting(CODEX, r, None, False)
        self.assertEqual((acc["counted"], acc["unknown_usage"], acc["conversation"]["threshold_tokens"]), (1, 3, 15))

    def test_missing_database_or_thread_is_unknown_not_none(self):
        base = tmpdir(self)
        r = codex_threads.read_descendants(base, self.ROOT)
        self.assertEqual(r["status"], "unknown")
        home = build_codex_home(base, "another-root", [])
        r = codex_threads.read_descendants(home, self.ROOT)
        self.assertEqual(r["status"], "unknown")
        self.assertIn("not in this CODEX_HOME", r["notes"][0])
        self.assertEqual(codex_threads.read_descendants(home, "another-root")["status"], "none")

    def test_stream_totals_when_no_request_records(self):
        base = tmpdir(self)
        total = cusage(500, 100, 50)
        home = build_codex_home(base, self.ROOT, [
            {"id": "c", "parent": self.ROOT, "lines": rollout("c", self.ROOT, [], token_count=total)}])
        child = codex_threads.read_descendants(home, self.ROOT)["children"][0]
        self.assertEqual(child["usage"], total)
        self.assertIn("token_count", child["usage_basis"])


def agy_step(kind: str, **fields) -> dict:
    return {"type": kind, "status": "DONE", **fields}


def invoke(*roles: str, tokens_=(6, 0, 3)) -> dict:
    return agy_step("PLANNER_RESPONSE", model="gemini-4-neon-high", input_tokens=tokens_[0],
                    cache_read_tokens=tokens_[1], output_tokens=tokens_[2], thinking=PROMPT,
                    tool_calls=[{"name": "invoke_subagent",
                                 "args": {"Role": json.dumps(r), "TypeName": json.dumps("research"),
                                          "Model": json.dumps("inherit"), "Prompt": json.dumps(PROMPT)}}
                                for r in roles])


def created(cid: str) -> dict:
    return agy_step("GENERIC", content=f'Created At: x\nCreated the following subagent:\n{{"conversationId": "{cid}"}}')


class AgyBrain:
    """A synthetic agy brain folder: brain/<conversation id>/transcript.jsonl."""

    def __init__(self, testcase):
        self.dir = tmpdir(testcase) / "brain"

    def path(self, cid: str) -> Path:
        return self.dir / cid / "transcript.jsonl"

    def write(self, cid: str, steps: list[dict]) -> None:
        path = self.path(cid)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"step_index": i, **s} for i, s in enumerate(steps)]
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def child(self, cid: str, sender: str, inp: int, cache: int, out: int, extra: list[dict] | None = None) -> None:
        self.write(cid, [agy_step("SYSTEM_MESSAGE", content=f"[Message] timestamp=t sender={sender}\n{PROMPT}"),
                         agy_step("PLANNER_RESPONSE", model="gemini-4-neon-high", input_tokens=inp,
                                  cache_read_tokens=cache, output_tokens=out, content=PROMPT),
                         *(extra or [])])

    def read(self, root: str, reported: dict | None = None) -> dict:
        return agy_children.read_descendants(self.path, root, reported)


PARENT = "cc299da5-0000-4000-8000-000000000001"
CHILD_A = "90d84312-0000-4000-8000-00000000000a"
CHILD_B = "fb565a02-0000-4000-8000-00000000000b"
REPORTED = {"input_tokens": 42474, "output_tokens": 14415, "cache_read_tokens": 72046, "total_tokens": 56889}


class AgyReaderTests(unittest.TestCase):
    def pilot(self, brain: AgyBrain) -> None:
        """The pilot's conversation: two children started in one step; the parent's own requests add up
        to agy's reported totals (42,474 input, 14,415 output, 72,046 cache reads)."""
        brain.write(PARENT, [agy_step("USER_INPUT", content=PROMPT),
                             invoke("Design A Advocate", "Design B Advocate", tokens_=(40000, 70000, 14000)),
                             created(CHILD_A), created(CHILD_B),
                             agy_step("PLANNER_RESPONSE", model="gemini-4-neon-high", input_tokens=2474,
                                      cache_read_tokens=2046, output_tokens=415, content="reply")])
        brain.child(CHILD_A, PARENT, 16422, 30000, 10665)
        brain.child(CHILD_B, PARENT, 15920, 28000, 10076)

    def test_pilot_children_are_added_as_agy_leaves_them_out(self):
        brain = AgyBrain(self)
        self.pilot(brain)
        r = brain.read(PARENT, REPORTED)
        self.assertEqual((r["status"], r["children_in_provider_totals"]), ("complete", False))
        self.assertEqual(r["root_transcript_usage"]["input_tokens"], 42474)
        by_id = {c["id"]: c for c in r["children"]}
        self.assertEqual((by_id[CHILD_A]["name"], by_id[CHILD_A]["type"], by_id[CHILD_A]["model_requested"]),
                         ("Design A Advocate", "research", "inherit"))
        self.assertIn("order", by_id[CHILD_A]["name_basis"])        # results do not name the role
        acc = tokens.subagent_accounting(AGY, r, None, False)
        self.assertEqual([c["cumulative"]["threshold_tokens"] for c in acc["children"]], [27_087, 25_996])
        self.assertEqual(acc["conversation"]["threshold_tokens"], 53_083)
        text = json.dumps(r)
        self.assertNotIn(PROMPT, text)                              # no prompts, thinking or replies

    def test_totals_that_already_include_children_are_not_added_again(self):
        brain = AgyBrain(self)
        self.pilot(brain)
        including = {"input_tokens": 42474 + 16422 + 15920, "output_tokens": 14415 + 10665 + 10076,
                     "cache_read_tokens": 72046 + 30000 + 28000}
        r = brain.read(PARENT, including)
        self.assertTrue(r["children_in_provider_totals"])
        acc = tokens.subagent_accounting(AGY, r, None, False)
        self.assertEqual((acc["count"], acc["conversation"]["threshold_tokens"]), (2, 0))
        self.assertTrue(all(c["included_in_parent"] for c in acc["children"]))
        r = brain.read(PARENT, {"input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 0})
        self.assertIsNone(r["children_in_provider_totals"])
        self.assertTrue(any("match neither" in n for n in r["notes"]))

    def test_nested_and_repeated_children(self):
        brain = AgyBrain(self)
        grand = "77777777-0000-4000-8000-000000000007"
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A),
                             invoke("A again"), created(CHILD_A)])          # the same child named twice
        brain.child(CHILD_A, PARENT, 10, 0, 5, extra=[invoke("Checker", tokens_=(1, 0, 1)), created(grand)])
        brain.child(grand, CHILD_A, 7, 0, 3)
        acc = tokens.subagent_accounting(AGY, brain.read(PARENT), None, False)
        self.assertEqual([(c["id"], c["depth"]) for c in acc["children"]], [(CHILD_A, 1), (grand, 2)])
        self.assertEqual(acc["conversation"]["threshold_tokens"], 17 + 10)

    def test_duplicate_steps_count_once(self):
        brain = AgyBrain(self)
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A)])
        path = brain.path(CHILD_A)
        brain.child(CHILD_A, PARENT, 10, 0, 5)
        line = path.read_text(encoding="utf-8").splitlines()[1]
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        child = brain.read(PARENT)["children"][0]
        self.assertEqual((child["requests"], child["duplicate_records"]), (1, 1))
        self.assertEqual(child["usage"]["input_tokens"], 10)

    def test_a_step_whose_text_holds_other_line_separators_counts(self):
        """R-RUN-09: U+2028, U+2029 and U+0085 may stand unescaped in JSON text and end no line of the record."""
        brain = AgyBrain(self)
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A)])
        brain.child(CHILD_A, PARENT, 10, 0, 5, extra=[
            agy_step("PLANNER_RESPONSE", input_tokens=7, output_tokens=2, content="a\u2028b\u2029c\u0085d")])
        child = brain.read(PARENT)["children"][0]
        self.assertEqual((child["requests"], child["usage"]["input_tokens"]), (2, 17))

    def test_unidentifiable_or_foreign_children_make_it_partial(self):
        brain = AgyBrain(self)
        # Two results for one call: the results cannot be tied to the call.
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A), created(CHILD_B)])
        r = brain.read(PARENT)
        self.assertEqual((r["status"], r["children"]), ("partial", []))
        self.assertIn("not tied to its call", r["notes"][0])
        # A conversation whose first message names another sender is not this conversation's child.
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A)])
        brain.child(CHILD_A, "someone-else-0000", 10, 0, 5)
        r = brain.read(PARENT)
        self.assertEqual((r["status"], r["children"]), ("partial", []))
        self.assertIn("started by another conversation", r["notes"][0])

    def test_missing_child_transcript_and_workflows(self):
        brain = AgyBrain(self)
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A)])
        r = brain.read(PARENT)
        self.assertEqual((r["status"], r["children"][0]["usage_status"]), ("partial", "unknown"))
        brain.child(CHILD_A, PARENT, 10, 0, 5)
        workflow = agy_step("PLANNER_RESPONSE", tool_calls=[{"name": "run_workflow", "args": {}}])
        brain.write(PARENT, [agy_step("USER_INPUT"), invoke("A"), created(CHILD_A), workflow,
                             agy_step("GENERIC", content="workflow done")])
        r = brain.read(PARENT)
        self.assertEqual((r["status"], r["workflow_calls"]), ("partial", 1))
        self.assertTrue(any("run_workflow" in n and "unverified" in n for n in r["notes"]))
        brain.write(PARENT, [agy_step("USER_INPUT")])
        self.assertEqual(brain.read(PARENT)["status"], "none")
        self.assertEqual(brain.read("missing-conversation")["status"], "unknown")


class AccountingTests(unittest.TestCase):
    def reading(self, *children: tuple[str, dict | None], status: str = "complete") -> dict:
        return {"reader": "test/1", "status": status, "notes": [],
                "children": [{"id": cid, "usage": u, "usage_status": "complete" if u else "unknown",
                              "included_in_parent": False} for cid, u in children]}

    def test_run_share_is_the_growth_of_each_cumulative_figure(self):
        a1, a2 = {"input_tokens": 100, "output_tokens": 40}, {"input_tokens": 130, "output_tokens": 60}
        b = {"input_tokens": 90, "output_tokens": 50}
        previous = {"run_id": "r1", "children": {"a": a1}}
        acc = tokens.subagent_accounting(AGY, self.reading(("a", a2), ("b", b)), previous, True)
        shares = {c["id"]: (c["run"]["threshold_tokens"], c["run_basis"]) for c in acc["children"]}
        self.assertEqual(shares["a"], (50, "its figure now minus its figure after run r1"))
        self.assertEqual(shares["b"], (140, "all of it: started in this run"))
        self.assertEqual((acc["run"]["threshold_tokens"], acc["conversation"]["threshold_tokens"]), (190, 330))
        # Continuing a conversation whose earlier runs recorded no subagents: noted, not hidden.
        acc = tokens.subagent_accounting(AGY, self.reading(("a", a2)), None, True)
        self.assertIn("may include work done in earlier runs", acc["children"][0]["run_basis"])
        self.assertTrue(any("recorded no subagent figures" in n for n in acc["notes"]))

    def test_combined_figures_and_lower_bounds(self):
        parent = tokens.normalise({"input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 0}, AGY)
        conv = {**parent, "complete": True}
        acc = tokens.subagent_accounting(AGY, self.reading(("a", {"input_tokens": 1, "output_tokens": 1})), None, False)
        c = tokens.combine(parent, conv, acc, "conv")
        self.assertEqual((c["conversation"]["threshold_tokens"], c["conversation"]["complete"], c["lower_bound"]),
                         (17, True, False))
        self.assertEqual((c["conversation"]["parent_threshold_tokens"], c["conversation"]["subagent_threshold_tokens"]),
                         (15, 2))
        acc = tokens.subagent_accounting(AGY, self.reading(("a", None), status="partial"), None, False)
        c = tokens.combine(parent, conv, acc, "conv")
        self.assertEqual((c["conversation"]["threshold_tokens"], c["conversation"]["complete"], c["lower_bound"]),
                         (15, False, True))
        self.assertIn("lower bounds", c["notes"][0])
        c = tokens.combine(parent, conv, None, "conv")
        self.assertEqual((c["subagent_status"], c["lower_bound"]), ("not_read", True))

    def test_a_failing_reader_is_reported_not_raised(self):
        class Broken(drivers.DRIVERS["agy"].__class__):
            def read_subagents(self, ctx):
                raise OSError("disk gone")
        reading, warnings = runner.read_subagents(Broken(), {}, "conv", None, None)
        self.assertEqual(reading["status"], "unknown")
        self.assertIn("disk gone", warnings[0])
        self.assertIn("lower bounds", warnings[0])


class EndToEndTests(unittest.TestCase):
    def test_agy_subagents_over_a_run_and_its_continuation(self):
        sb = Sandbox(self)
        first = sb.run(scenario="subagents")
        self.assertEqual(first.code, 0, first.stdout)
        ta = first.data["token_accounting"]
        sub = ta["subagents"]
        self.assertEqual((sub["status"], sub["count"], sub["children_in_provider_totals"]), ("complete", 3, False))
        self.assertEqual([c["depth"] for c in sub["children"]], [1, 1, 2])
        self.assertEqual(sub["conversation"]["threshold_tokens"], 140 + 140 + 10)
        self.assertEqual(ta["conversation"]["threshold_tokens"], 15)             # the agent's own, unchanged
        self.assertEqual((ta["combined"]["conversation"]["threshold_tokens"], ta["combined"]["run"]["threshold_tokens"]),
                         (305, 305))
        second = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("More.", "m.md")),
                           scenario="subagents")
        ta = second.data["token_accounting"]
        self.assertEqual(ta["subagents"]["previous_run_id"], first.data["run_id"])
        self.assertEqual((ta["subagents"]["run"]["threshold_tokens"], ta["subagents"]["conversation"]["threshold_tokens"]),
                         (50, 340))
        self.assertEqual((ta["combined"]["run"]["threshold_tokens"], ta["combined"]["conversation"]["threshold_tokens"]),
                         (65, 370))
        self.assertEqual(second.data["chain"]["threshold_tokens"], 370)
        index = [json.loads(line) for line in (sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["combined_threshold_tokens"], e["combined_conversation_threshold_tokens"],
                           e["subagent_status"]) for e in index], [(305, 305, "complete"), (65, 370, "complete")])

    def test_codex_spawned_threads_are_added(self):
        sb = Sandbox(self, git=False, codex=True)
        plain = sb.run_codex()
        self.assertEqual(plain.data["token_accounting"]["subagents"]["status"], "none")
        self.assertFalse(any("native subagent" in w for w in plain.data["warnings"]))
        r = sb.run_codex(scenario="subagents")
        ta = r.data["token_accounting"]
        self.assertEqual((ta["subagents"]["status"], ta["subagents"]["count"]), ("complete", 2))
        self.assertEqual(ta["subagents"]["conversation"]["threshold_tokens"], 350 + 220)
        self.assertEqual(ta["combined"]["conversation"]["threshold_tokens"], 1300 + 570)
        self.assertNotIn("SECRET", (sb.run_dir(r) / "result.json").read_text(encoding="utf-8"))

    def test_two_tiers_gate_continuations(self):
        sb = Sandbox(self)
        first = sb.run("x", "--usage-alert", "200", "--usage-limit", "1000", scenario="subagents")
        self.assertEqual([a["kind"] for a in first.data["coordination_alerts"]], ["usage_review"])
        self.assertIn("305 threshold tokens", first.data["coordination_alerts"][0]["detail"])
        brief = str(sb.brief("Go on.", "g.md"))
        runs_before = len((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines())
        refused = sb.xagent("continue", first.data["run_id"], "--brief-file", brief)
        self.assertEqual((refused.code, refused.data["error"]["kind"]), (3, "usage_review_required"))
        self.assertEqual(len((sb.home / "runs.jsonl").read_text(encoding="utf-8").splitlines()), runs_before)
        dry = sb.xagent("continue", first.data["run_id"], "--brief-file", brief, "--dry-run")
        self.assertEqual((dry.code, dry.data["usage_gate"]["would_refuse"]["kind"]), (0, "usage_review_required"))
        note = "Two of three parts are done; the last needs one more turn; no repetition."
        second = sb.xagent("continue", first.data["run_id"], "--brief-file", brief, "--usage-review", note)
        self.assertEqual(second.code, 0, second.stdout)
        gate = second.data["token_accounting"]["gate"]
        self.assertEqual((gate["tier"], gate["review"], gate["conversation_threshold_tokens"]), ("review", note, 305))
        # The approval tier: lower it for this test, then the review alone no longer suffices.
        third = sb.xagent("continue", second.data["run_id"], "--brief-file", brief, "--usage-limit", "300",
                          "--usage-review", note)
        self.assertEqual((third.code, third.data["error"]["kind"]), (3, "usage_approval_required"))
        third = sb.xagent("continue", second.data["run_id"], "--brief-file", brief, "--usage-limit", "300",
                          "--usage-approved", "User, 2026-12-18: 'yes, finish it'")
        self.assertEqual(third.code, 0, third.stdout)
        self.assertEqual(third.data["token_accounting"]["gate"]["tier"], "approval")
        self.assertEqual([a["kind"] for a in third.data["coordination_alerts"]], ["usage_limit"])
        empty = sb.xagent("continue", third.data["run_id"], "--brief-file", brief, "--usage-approved", "  ")
        self.assertEqual(empty.code, 2, empty.stdout)

    def test_a_fresh_conversation_under_the_same_label_is_flagged(self):
        sb = Sandbox(self)
        first = sb.run("x", "--label", "feature-x", "--usage-alert", "200", scenario="subagents")
        self.assertEqual(first.code, 0, first.stdout)
        again = sb.run("x", "--label", "feature-x", "--usage-alert", "200")
        flagged = [w for w in again.data["warnings"] if "do not start a new conversation" in w]
        self.assertEqual(len(flagged), 1, again.data["warnings"])
        self.assertIn(first.data["conversation_id"], flagged[0])
        other = sb.run("x", "--label", "feature-y")
        self.assertFalse(any("do not start a new conversation" in w for w in other.data["warnings"]))


if __name__ == "__main__":
    unittest.main()
