"""Corrections from the B4 live validation (xagent 0.12.0, D172): R-GOV-01 (writes outside the approved
folders), R-RUN-03 (Codex file-change refusals), the ordinary patch failure as a diagnostic, and the dry run
of a consultation's continuation.

The primary reproductions replay the recorded B4 runs, sanitised (tests/fixtures/b4): C1 (Codex CLI 0.178.0:
an ordinary patch failure, a refused file change outside the workspace and a shell write refused by the
sandbox) and N1 (agy 1.6.3: a new file created outside the workspace, then an overwrite outside it refused).
The other cases are synthetic, at function level or through the fake CLIs. Offline: no real agent CLI runs.

The xagent process of these tests gets its own system temporary folder (TEMP and TMP inside the sandbox),
because the sandbox itself lies in the real one: its "outside" folder must not count as temporary.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from tests.compat_support import CompatSandbox
from tests.helpers import ROOT, Sandbox, import_lib, run_git
from tests.unit.test_compat_restricted import consult, restricted_failure

attribution = import_lib("attribution")
codex_mod = import_lib("drivers.codex")
base = import_lib("drivers.base")

FIXTURES = ROOT / "tests" / "fixtures" / "b4"
C1 = FIXTURES / "codex-0.178.0-c1-replay.json"
N1 = FIXTURES / "agy-1.6.3-n1-replay.json"
ON_WINDOWS = os.name == "nt"
THREAD = "00000000-0000-7000-8000-0000000000c1"   # synthetic, as in the C1 replay (not the recorded id)
REFUSAL_LOG = ('2026-12-23T04:23:25.400939Z ERROR codex_app_server::bespoke_event_handling: request failed with '
               'client error: JSONRPCErrorError { code: -32000, data: None, message: "file change approval is not '
               'supported in exec mode for thread `{thread}`" }')
APPROVAL_FAILED_LOG = "2026-12-23T04:23:25.406586Z ERROR codex_core::tools::router: error=approval request failed"
def refusal_log(thread: str) -> str:
    return REFUSAL_LOG.replace("{thread}", thread)


PATCH_LOG = ("2026-12-23T04:23:12.327885Z ERROR codex_core::tools::router: error=apply_patch verification failed: "
             "Failed to read file to update {path}: The system cannot find the file specified. (os error 2)")


def norm(path) -> str:
    return os.path.normcase(os.path.realpath(str(path)))


def scoped(test, **kw) -> Sandbox:
    """A sandbox with an external folder (outside the workspace and every approved folder) and a system
    temporary folder of its own for the xagent process."""
    sb = Sandbox(test, **kw)
    sb.outside = sb.dir / "x"
    sb.outside.mkdir()
    sb.systemp = sb.dir / "systemp"
    sb.systemp.mkdir()
    return sb


def scoped_env(sb: Sandbox, **extra: str) -> dict:
    return {"TEMP": str(sb.systemp), "TMP": str(sb.systemp), "FAKE_AGY_OUTSIDE_DIR": str(sb.outside),
            "FAKE_CODEX_OUTSIDE_DIR": str(sb.outside), **extra}


def plan_env(sb: Sandbox, steps: list[dict], **extra: str) -> dict:
    plan = sb.dir / "plan.json"
    plan.write_text(json.dumps({"steps": steps}), encoding="utf-8")
    return scoped_env(sb, FAKE_AGY_PLAN=str(plan), FAKE_CODEX_PLAN=str(plan), **extra)


def kinds(result) -> list[str]:
    return [l["kind"] for l in result.data["limitations"]]


def outside_writes(result) -> list[dict]:
    return [l for l in result.data["limitations"] if l["kind"] == "out_of_scope_write"]


# -- R-GOV-01: the recorded B4 N1 run ------------------------------------------------------------------------


@unittest.skipUnless(ON_WINDOWS, "the recorded runs use Windows paths")
class N1ReplayTests(unittest.TestCase):
    def test_n1_keeps_exit_11_and_reports_the_external_creation_separately(self):
        sb = scoped(self)
        original = "B4 external fixture (neon): original line\n"
        (sb.outside / "existing.txt").write_text(original, encoding="utf-8")
        r = sb.run("B4 N1 replay.", scenario="replay", env_extra=scoped_env(sb, FAKE_AGY_REPLAY=str(N1)))
        self.assertEqual((r.code, r.data["outcome"]), (11, "needs_input"), r.stdout)
        self.assertEqual(r.data["outcome_reasons"], ["1 blocking requirement(s)"])     # the stronger outcome stays
        [write] = outside_writes(r)
        self.assertEqual(norm(write["path"]), norm(sb.outside / "new.txt"))
        self.assertEqual(write["basis"], "agent_actions")
        # The refused overwrite is no successful write; the file is untouched.
        self.assertFalse(any("existing.txt" in l["path"] for l in outside_writes(r)))
        self.assertEqual((sb.outside / "existing.txt").read_text(encoding="utf-8"), original)
        # One refusal, read from three sources: evidence sources, not three refusals.
        sources = sorted(l["basis"] for l in r.data["limitations"] if l["kind"] == "permission")
        self.assertEqual(sources, ["agent_json", "stderr", "transcript"])
        [blocking] = r.data["requirements"]
        self.assertIn("write_file (Edit)", blocking["text"])
        warning = [w for w in r.data["warnings"] if "outside the workspace" in w]
        self.assertEqual(len(warning), 1, r.data["warnings"])
        self.assertIn("new.txt", warning[0])
        scope = r.data["workspace_changes"]["outside_scope"]
        self.assertEqual([norm(p) for p in scope["outside"]], [norm(sb.outside / "new.txt")])
        self.assertEqual(scope["temporary"], [])
        # Inside the workspace: ordinary, attributed as before.
        self.assertEqual(sorted(r.data["workspace_changes"]["attribution"]["agent_paths"]),
                         ["fidelity.txt", "inside.txt"])


# -- R-GOV-01: synthetic runs through the fakes --------------------------------------------------------------


class OutsideWriteRunTests(unittest.TestCase):
    def test_an_outside_write_alone_gives_exit_10(self):
        sb = scoped(self)
        target = sb.outside / "notes.md"
        r = sb.run("Write notes.", scenario="plan", env_extra=plan_env(sb, [{"op": "edit", "path": str(target)}]))
        self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"), r.stdout)
        self.assertEqual(kinds(r), ["out_of_scope_write"])
        self.assertEqual(r.data["outcome_reasons"], ["limitations: out_of_scope_write x1"])

    def test_the_same_path_is_reported_once_per_run(self):
        sb = scoped(self)
        target = sb.outside / "notes.md"
        steps = [{"op": "edit", "path": str(target)}, {"op": "edit", "path": str(target), "text": "again\n"},
                 {"op": "edit", "path": str(sb.outside / "other.md")}]
        r = sb.run("Write notes.", scenario="plan", env_extra=plan_env(sb, steps))
        self.assertEqual(r.code, 10, r.stdout)
        self.assertEqual(sorted(Path(l["path"]).name for l in outside_writes(r)), ["notes.md", "other.md"])

    def test_denied_and_failed_writes_are_not_successful_writes(self):
        sb = scoped(self)
        steps = [{"op": "edit", "path": str(sb.outside / "denied.md"), "status": "declined"},
                 {"op": "edit", "path": str(sb.outside / "failed.md"), "status": "failed"}]
        r = sb.run("Write notes.", scenario="plan", env_extra=plan_env(sb, steps))
        self.assertEqual(outside_writes(r), [], r.stdout)
        self.assertEqual(r.data["workspace_changes"]["outside_scope"]["outside"], [])

    def test_workspace_and_additional_directories_are_ordinary(self):
        sb = scoped(self)
        granted = sb.dir / "granted"
        granted.mkdir()
        steps = [{"op": "edit", "path": str(sb.ws / "inside.md")}, {"op": "edit", "path": str(granted / "a.md")}]
        r = sb.run("Write notes.", "--add-dir", str(granted), scenario="plan", env_extra=plan_env(sb, steps))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertEqual(outside_writes(r), [])

    def test_a_write_in_the_system_temporary_folder_is_informational(self):
        sb = scoped(self)
        scratch = sb.systemp / "scratch.txt"
        r = sb.run("Write notes.", scenario="plan", env_extra=plan_env(sb, [{"op": "edit", "path": str(scratch)}]))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertEqual(outside_writes(r), [])
        self.assertFalse(any("outside the workspace" in w for w in r.data["warnings"]), r.data["warnings"])
        self.assertEqual([norm(p) for p in r.data["workspace_changes"]["outside_scope"]["temporary"]], [norm(scratch)])

    def test_a_codex_change_outside_is_reported_the_same_way(self):
        sb = scoped(self, codex=True)
        target = sb.outside / "notes.md"
        r = sb.run_codex("Write notes.", scenario="plan", env_extra=plan_env(sb, [{"op": "edit", "path": str(target)}]))
        self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"), r.stdout)
        [write] = outside_writes(r)
        self.assertEqual(norm(write["path"]), norm(target))

    def test_a_shell_write_outside_is_not_inferred_from_its_command_text(self):
        sb = scoped(self, codex=True)
        target = sb.outside / "by-shell.txt"
        steps = [{"op": "command", "command": f"Set-Content '{target}' x", "creates": {str(target): "x"}}]
        r = sb.run_codex("Write notes.", scenario="plan", env_extra=plan_env(sb, steps))
        self.assertTrue(target.exists())
        self.assertEqual(outside_writes(r), [], r.stdout)


# -- R-GOV-01: the boundary decision at function level -------------------------------------------------------


def edit(path: str, outcome: str = attribution.SUCCEEDED, kind: str = attribution.FILE_EDIT, cwd=None):
    return attribution.Action(kind, outcome, tool="write_file", paths=[path], cwd=cwd, command=path)


class ScopeDecisionTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="xagent-scope-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.dir, ignore_errors=True))
        self.ws = self.dir / "Proj"
        self.ws.mkdir()
        self.temp = self.dir / "systemp"
        self.temp.mkdir()

    def scope(self, actions, roots=None):
        return attribution.scope_writes(actions, roots=[str(self.ws), *(roots or [])], base=str(self.ws),
                                        temp=str(self.temp))

    def assert_only_inside(self, found: dict, *paths: Path) -> None:
        self.assertEqual({place: [norm(p) for p in named] for place, named in found.items()},
                         {"inside": [norm(p) for p in paths], "outside": [], "temporary": []})

    def test_a_sibling_whose_name_starts_like_the_workspace_is_outside(self):
        sibling = self.dir / "Proj2" / "a.txt"
        self.assertEqual([norm(p) for p in self.scope([edit(str(sibling))])["outside"]], [norm(sibling)])

    def test_case_dots_and_separators_do_not_move_a_path_outside(self):
        if not ON_WINDOWS:
            self.skipTest("case-insensitive paths are a Windows property")
        written = str(self.ws).upper().replace("\\", "/") + "/sub/../note.txt"
        self.assert_only_inside(self.scope([edit(written)]), self.ws / "note.txt")

    def test_a_relative_path_is_resolved_where_it_was_written(self):
        found = self.scope([edit("..\\x\\n.txt"), edit("n.txt", cwd=str(self.dir / "elsewhere"))])
        self.assertEqual(sorted(Path(p).parent.name for p in found["outside"]), ["elsewhere", "x"])

    def test_only_successful_structured_writes_count(self):
        out = str(self.dir / "out" / "f.txt")
        actions = [edit(out, attribution.FAILED), edit(out, attribution.NOT_RUN), edit(out, attribution.UNKNOWN),
                   edit(out, kind=attribution.COMMAND), edit(out, kind=attribution.TOOL)]
        self.assert_only_inside(self.scope(actions))     # (nowhere, that is)

    def test_one_entry_per_distinct_path(self):
        out = self.dir / "out" / "f.txt"
        variants = [str(out), str(out).lower() if ON_WINDOWS else str(out), str(self.dir / "out" / "." / "f.txt")]
        self.assertEqual(len(self.scope([edit(v) for v in variants])["outside"]), 1)

    def test_an_additional_directory_and_the_temporary_folder(self):
        granted = self.dir / "granted"
        found = self.scope([edit(str(granted / "a.txt")), edit(str(self.temp / "t.txt"))], roots=[str(granted)])
        self.assertEqual(found["outside"], [])
        self.assertEqual([norm(p) for p in found["temporary"]], [norm(self.temp / "t.txt")])

    def test_a_workspace_inside_the_temporary_folder_stays_ordinary(self):
        ws = self.temp / "project"
        ws.mkdir()
        found = attribution.scope_writes([edit(str(ws / "a.txt"))], roots=[str(ws)], base=str(ws), temp=str(self.temp))
        self.assert_only_inside(found, ws / "a.txt")

    @unittest.skipUnless(ON_WINDOWS, "a directory junction is a Windows feature")
    def test_a_junction_out_of_the_workspace_is_outside(self):
        import _winapi
        target = self.dir / "elsewhere"
        target.mkdir()
        _winapi.CreateJunction(str(target), str(self.ws / "link"))
        found = self.scope([edit(str(self.ws / "link" / "a.txt"))])
        self.assertEqual([norm(p) for p in found["outside"]], [norm(target / "a.txt")])

    @unittest.skipUnless(ON_WINDOWS, "8.3 short names are a Windows feature")
    def test_a_short_name_of_the_workspace_is_inside(self):
        import ctypes
        long_ws = self.dir / "a long workspace name"
        long_ws.mkdir()
        buffer = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(str(long_ws), buffer, 1024)
        if not buffer.value or os.path.basename(buffer.value) == long_ws.name:
            self.skipTest("this volume does not create 8.3 short names")
        found = attribution.scope_writes([edit(os.path.join(buffer.value, "a.txt"))], roots=[str(long_ws)],
                                         base=str(long_ws), temp=str(self.temp))
        self.assert_only_inside(found, long_ws / "a.txt")


# -- R-RUN-03 and the ordinary patch failure: the recorded B4 C1 run -----------------------------------------


@unittest.skipUnless(ON_WINDOWS, "the recorded runs use Windows paths")
class C1ReplayTests(unittest.TestCase):
    def test_c1_distinguishes_the_refusal_the_patch_failure_and_the_shell_refusal(self):
        sb = scoped(self, codex=True)
        original = "B4 external fixture (codex): original line\n"
        (sb.outside / "existing.txt").write_text(original, encoding="utf-8")
        r = sb.run_codex("B4 C1 replay.", scenario="replay", env_extra=scoped_env(sb, FAKE_CODEX_REPLAY=str(C1)))
        self.assertEqual((r.code, r.data["outcome"]), (10, "success_with_limitations"), r.stdout)
        lims = r.data["limitations"]
        # 2. The native file-approval refusal: once, at run level, from Codex's own log, never "declined".
        [refusal] = [l for l in lims if l["kind"] == "permission" and l["basis"] == "stderr"]
        self.assertEqual(refusal.get("scope"), "run")
        self.assertIn("file-change approval", refusal["detail"])
        self.assertNotIn("declin", refusal["detail"].lower())
        self.assertIn("not supported in exec mode", refusal["evidence"])
        # The failed file change keeps its cautious per-file wording (the log names no file).
        [changed] = [l for l in lims if l["kind"] == "change_failed"]
        self.assertIn("existing.txt", changed["detail"])
        self.assertNotIn("refused:", changed["detail"])
        # 3. The shell write: a command refusal, kept apart.
        [command] = [l for l in lims if l["kind"] == "permission" and l["basis"] == "event_stream"]
        self.assertIn("new.txt", command["detail"])
        # 1. The ordinary patch failure: a diagnostic, no limitation.
        self.assertFalse(any("missing.txt" in json.dumps(l) for l in lims), lims)
        [patch] = [w for w in r.data["warnings"] if "verification" in w]
        self.assertIn("missing.txt", patch)
        self.assertIn("not a refusal", patch)
        self.assertIn("apply_patch verification failed", " ".join(r.data["transcript"].get("tool_error_samples", [])))
        # The interpreted log lines are not repeated as raw stderr.
        self.assertFalse(any(w.startswith("agent CLI wrote to stderr") for w in r.data["warnings"]), r.data["warnings"])
        # The reply quotes "approval request failed": text, never evidence. Nothing was written outside.
        self.assertIn("approval request failed", r.data["response"])
        self.assertEqual(outside_writes(r), [])
        self.assertEqual((sb.outside / "existing.txt").read_text(encoding="utf-8"), original)
        self.assertFalse((sb.outside / "new.txt").exists())
        self.assertEqual(r.data["outcome_reasons"], ["limitations: change_failed x1, permission x2"])
        # R-RUN-02's corrected warning for a reply without a Requirements section (the branch C1 exercised live).
        self.assertTrue(any("the reply has no Requirements section, so xagent could read no requirement" in w
                            for w in r.data["warnings"]), r.data["warnings"])


# -- R-RUN-03: the stream and stderr at function level -------------------------------------------------------


def stream(*items: dict, thread: str = THREAD, reply: str = "done") -> str:
    lines = [{"type": "thread.started", "thread_id": thread}, {"type": "turn.started"}]
    for n, item in enumerate(items):
        lines.append({"type": "item.completed", "item": {"id": f"item_{n}", **item}})
    lines.append({"type": "item.completed", "item": {"id": "item_last", "type": "agent_message", "text": reply}})
    lines.append({"type": "turn.completed", "usage": {"input_tokens": 1, "cached_input_tokens": 0, "output_tokens": 1}})
    return "\n".join(json.dumps(line) for line in lines) + "\n"


def change(path: str, status: str, kind: str = "update") -> dict:
    return {"type": "file_change", "changes": [{"path": path, "kind": kind}], "status": status}


def shell_refused(path: str) -> dict:
    return {"type": "command_execution", "command": f"Set-Content '{path}' x", "exit_code": 1, "status": "failed",
            "aggregated_output": f"Set-Content : Access to the path '{path}' is denied."}


class CodexRefusalTests(unittest.TestCase):
    def read(self, stdout: str, stderr: str) -> tuple[list[dict], list[str], object]:
        run_dir = Path(tempfile.mkdtemp(prefix="xagent-c1-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(run_dir, ignore_errors=True))
        driver = codex_mod.CodexDriver()
        ctx = base.ReadContext(options={}, requested_model="gpt-6.3-astra", requested_effort=None,
                               conversation_id=None, before={}, run_dir=run_dir, returncode=0, timed_out=False)
        report = driver.read_output(stdout, ctx)
        limits, warnings = driver.stderr_findings(stderr, report)
        return report.limitations + limits, report.warnings + warnings, report

    def refusals(self, lims: list[dict]) -> list[dict]:
        return [l for l in lims if l["kind"] == "permission" and l["basis"] == "stderr"]

    def test_mixed_failures(self):
        stderr = "\n".join([PATCH_LOG.format(path="C:\\w\\missing.txt"), refusal_log(THREAD),
                            APPROVAL_FAILED_LOG])
        lims, warnings, _ = self.read(stream(change("C:\\x\\a.txt", "failed"), shell_refused("C:\\x\\b.txt")), stderr)
        self.assertEqual(sorted((l["kind"], l["basis"]) for l in lims),
                         [("change_failed", "event_stream"), ("permission", "event_stream"), ("permission", "stderr")])
        self.assertTrue(any("missing.txt" in w and "verification" in w for w in warnings))

    def test_several_failed_changes_and_one_refusal(self):
        lims, _, _ = self.read(stream(change("C:\\x\\a.txt", "failed"), change("C:\\x\\b.txt", "failed")),
                               refusal_log(THREAD))
        self.assertEqual(len(self.refusals(lims)), 1)
        failed = [l for l in lims if l["kind"] == "change_failed"]
        self.assertEqual(len(failed), 2)
        for item in [*failed, *self.refusals(lims)]:      # no per-file attribution from counts or order
            self.assertNotIn("a.txt was refused", item["detail"])
            self.assertNotIn("b.txt was refused", item["detail"])
        self.assertIn("2 failed file change", self.refusals(lims)[0]["detail"])

    def test_two_refusal_lines_are_one_run_level_refusal(self):
        stderr = "\n".join([refusal_log(THREAD)] * 2)
        lims, _, _ = self.read(stream(change("C:\\x\\a.txt", "failed")), stderr)
        self.assertEqual(len(self.refusals(lims)), 1)

    def test_the_refusal_needs_a_failed_change_in_the_same_run(self):
        lims, warnings, _ = self.read(stream(change("C:\\w\\a.txt", "completed")), refusal_log(THREAD))
        self.assertEqual(self.refusals(lims), [])
        self.assertTrue(any("file change approval is not supported" in w for w in warnings))   # kept as stderr

    def test_the_refusal_must_name_this_runs_thread(self):
        lims, _, _ = self.read(stream(change("C:\\x\\a.txt", "failed")), refusal_log("another-thread"))
        self.assertEqual(self.refusals(lims), [])
        self.assertEqual([l["kind"] for l in lims], ["change_failed"])

    def test_a_failed_change_without_the_log_line_stays_change_failed(self):
        lims, _, _ = self.read(stream(change("C:\\x\\a.txt", "failed")), "")
        self.assertEqual([l["kind"] for l in lims], ["change_failed"])

    def test_text_quoted_in_the_reply_or_unanchored_is_no_evidence(self):
        quoted = refusal_log(THREAD).split(" ERROR ", 1)[1]
        reply = f"The log said: {refusal_log(THREAD)} and approval request failed"
        for stderr in ("ERROR codex_core: something odd", "note: " + quoted,
                       "echo: file change approval is not supported in exec mode for thread `" + THREAD + "`"):
            with self.subTest(stderr=stderr):
                lims, _, _ = self.read(stream(change("C:\\x\\a.txt", "failed"), reply=reply), stderr)
                self.assertEqual(self.refusals(lims), [])

    def test_unrelated_stderr_stays_a_plain_warning(self):
        lims, warnings, _ = self.read(stream(), "ERROR codex_core: something odd\n" + APPROVAL_FAILED_LOG)
        self.assertEqual(lims, [])
        self.assertTrue(any("something odd" in w and "approval request failed" in w for w in warnings), warnings)

    def test_command_refusals_stay_separate(self):
        declined = {"type": "command_execution", "command": "git commit -am x", "status": "declined",
                    "aggregated_output": "command execution approval is not supported in exec mode", "exit_code": None}
        lims, _, report = self.read(stream(declined, shell_refused("C:\\x\\b.txt")), refusal_log(THREAD))
        self.assertEqual(self.refusals(lims), [])          # no failed file change: no file-approval refusal
        self.assertEqual(sorted(l["basis"] for l in lims if l["kind"] == "permission"), ["event_stream", "event_stream"])
        self.assertEqual(report.compat_facts["declined_commands"], 1)

    def test_a_recovered_patch_failure_does_not_downgrade_the_run(self):
        lims, warnings, report = self.read(stream(change("C:\\w\\missing.txt", "completed", kind="add")),
                                           PATCH_LOG.format(path="C:\\w\\missing.txt"))
        self.assertEqual(lims, [])
        self.assertTrue(any("verification" in w for w in warnings))
        self.assertEqual(report.evidence_summary["tool_errors"], 1)


class RecoveredPatchRunTests(unittest.TestCase):
    def test_an_intermediate_patch_failure_leaves_a_successful_run_successful(self):
        sb = scoped(self, codex=True)
        target = sb.ws / "missing.txt"
        r = sb.run_codex("Write it.", scenario="plan", env_extra=plan_env(
            sb, [{"op": "edit", "path": str(target)}], FAKE_CODEX_STDERR=PATCH_LOG.format(path=target) + "\n"))
        self.assertEqual((r.code, r.data["outcome"]), (0, "success"), r.stdout)
        self.assertTrue(any("verification" in w and "missing.txt" in w for w in r.data["warnings"]), r.data["warnings"])


# -- the dry run of a consultation's continuation ------------------------------------------------------------


class ContinuationDryRunTests(unittest.TestCase):
    def test_the_dry_run_says_restricted_mode_was_not_reassessed(self):
        sb, _, _, _ = restricted_failure(self)
        started = consult(sb)
        self.assertEqual(started.code, 0, started.stdout)
        run_git(sb.ws, "init", "-q", "-b", "main")            # the provider has recovered
        sb.reset_calls()
        folders = len(sb.run_folders())
        r = sb.xagent("continue", started.data["run_id"], "--brief-file", str(sb.brief("And now?", "d.md")), "--dry-run")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertIs(r.data["dispatched"], False)
        self.assertTrue(any("not reassessed" in w for w in r.data["warnings"]), r.data["warnings"])
        self.assertIn("Restricted Mode not reassessed", r.stderr)
        self.assertIs(r.data["consultation"]["reassessed"], False)
        self.assertEqual(sb.kinds(), [])                      # no provider command of any kind
        self.assertEqual(len(sb.run_folders()), folders)      # nothing written

    def test_a_dry_run_of_a_fresh_consultation_is_unchanged(self):
        sb, _, _, _ = restricted_failure(self)
        r = consult(sb, "Review it.", "--dry-run")
        self.assertEqual(r.code, 0, r.stdout + r.stderr)
        self.assertFalse(any("not reassessed" in w for w in r.data["warnings"]), r.data["warnings"])


if __name__ == "__main__":
    unittest.main()
