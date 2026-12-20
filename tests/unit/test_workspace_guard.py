"""G1 (0.11.2): continue and retry only from the run's own project, or with --workspace naming it.

A refusal happens before any provider is launched or anything is recorded, so the run and its
conversation stay as they were. An intentional call from elsewhere names the run's workspace
explicitly; a different explicit workspace is refused.
"""

from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import Sandbox, import_lib, run_git


def git_project(path: Path) -> Path:
    path.mkdir(parents=True)
    run_git(path, "init", "-q", "-b", "main")
    (path / "README.md").write_text("other\n", encoding="utf-8")
    run_git(path, "add", "README.md")
    run_git(path, "commit", "-q", "-m", "initial")
    return path


class Guarded:
    """What a refused call must leave as it was: the records and the fake CLIs' traces."""

    def __init__(self, sb: Sandbox, run) -> None:
        self.sb, self.run = sb, run
        self.started = sb.dir / "started.txt"
        self.parent_result = (sb.run_dir(run) / "result.json").read_bytes()
        self.index = (sb.home / "runs.jsonl").read_bytes()
        self.folders = sorted(p.name for p in (sb.home / "runs").glob("*/*"))
        sb.argv_out.unlink(missing_ok=True)

    def env(self) -> dict:
        return {"FAKE_AGY_STARTED_FILE": str(self.started), "FAKE_CODEX_STARTED_FILE": str(self.started)}

    def assert_refused(self, tc: unittest.TestCase, r, code: int = 2) -> None:
        tc.assertEqual((r.code, r.data["exit_code"], r.data["error"]["kind"]), (code, 2, "workspace_mismatch"),
                       r.stdout)
        tc.assertIn(self.run.data["run_id"], r.data["error"]["message"])
        tc.assertIn("Nothing was launched", r.data["error"]["message"])
        tc.assertFalse(self.started.exists(), "a provider was launched")
        tc.assertFalse(self.sb.argv_out.exists(), "a provider was invoked")
        tc.assertEqual((self.sb.run_dir(self.run) / "result.json").read_bytes(), self.parent_result)
        tc.assertEqual((self.sb.home / "runs.jsonl").read_bytes(), self.index)
        tc.assertEqual(sorted(p.name for p in (self.sb.home / "runs").glob("*/*")), self.folders)


class ContinueTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self)
        self.first = self.sb.run("Do it.")
        self.assertIn(self.first.code, (0, 10), self.first.stdout)
        self.other = git_project(self.sb.dir / "other")

    def cont(self, *extra: str, cwd: Path | None = None, env: dict | None = None):
        return self.sb.xagent("continue", self.first.data["run_id"], "--brief-file", str(self.sb.brief("Go on.")),
                              *extra, cwd=cwd, env_extra=env)

    def test_from_the_project_and_a_subfolder_as_before(self):
        sub = self.sb.ws / "src" / "deep"
        sub.mkdir(parents=True)
        for cwd in (self.sb.ws, sub):
            r = self.cont(cwd=cwd)
            self.assertIn(r.code, (0, 10), r.stdout)
            self.assertEqual(r.data["conversation_id"], self.first.data["conversation_id"])
            self.assertEqual(Path(r.data["workspace"]), self.sb.ws.resolve())

    def test_from_another_project_is_refused_before_anything_is_launched(self):
        """The original problem: a run of one project continued from another one's session."""
        g = Guarded(self.sb, self.first)
        for extra in ((), ("--background",), ("--dry-run",)):
            r = self.cont(*extra, cwd=self.other, env=g.env())
            g.assert_refused(self, r)   # background keeps the refusal's non-zero status
            self.assertIn(str(self.sb.ws.resolve()), r.data["error"]["message"])
            self.assertIn("--workspace", r.data["error"]["message"])

    def test_a_nested_repository_or_a_plain_folder_is_another_project(self):
        nested = git_project(self.sb.ws / "nested")
        plain = self.sb.dir / "plain"
        plain.mkdir()
        g = Guarded(self.sb, self.first)
        for cwd in (nested, plain):
            g.assert_refused(self, self.cont(cwd=cwd, env=g.env()))

    def test_an_explicit_matching_workspace_allows_intentional_cross_project_work(self):
        for given in (str(self.sb.ws), str(self.sb.ws).upper() if os.name == "nt" else str(self.sb.ws)):
            r = self.cont("--workspace", given, cwd=self.other)
            self.assertIn(r.code, (0, 10), r.stdout)
            self.assertEqual(Path(r.data["workspace"]), self.sb.ws.resolve())
            self.assertEqual(r.data["conversation_id"], self.first.data["conversation_id"])

    def test_an_explicit_workspace_that_conflicts_is_refused(self):
        g = Guarded(self.sb, self.first)
        for cwd in (self.sb.ws, self.other):   # even from the run's own project
            r = self.cont("--workspace", str(self.other), cwd=cwd, env=g.env())
            g.assert_refused(self, r)
            self.assertIn("is not the workspace of run", r.data["error"]["message"])


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.sb = Sandbox(self)
        self.failed = self.sb.run("Do it.", scenario="print_timeout")
        self.assertEqual((self.failed.code, self.failed.data["error"]["retryable"]), (5, True), self.failed.stdout)
        self.other = git_project(self.sb.dir / "other")

    def test_retry_takes_the_same_check(self):
        g = Guarded(self.sb, self.failed)
        for extra in ((), ("--background",)):
            g.assert_refused(self, self.sb.xagent("retry", self.failed.data["run_id"], *extra, cwd=self.other,
                                                  env_extra=g.env()))
        g.assert_refused(self, self.sb.xagent("retry", self.failed.data["run_id"], "--workspace", str(self.other),
                                              env_extra=g.env()))
        r = self.sb.xagent("retry", self.failed.data["run_id"], "--workspace", str(self.sb.ws), cwd=self.other)
        self.assertEqual((r.code, r.data["purpose"]), (0, "retry"), r.stdout)
        self.assertEqual(Path(r.data["workspace"]), self.sb.ws.resolve())

    def test_retry_from_the_project_as_before(self):
        r = self.sb.xagent("retry", self.failed.data["run_id"], cwd=self.sb.ws)
        self.assertEqual((r.code, r.data["purpose"]), (0, "retry"), r.stdout)


class CodexTests(unittest.TestCase):
    def test_codex_continuation_takes_the_same_check(self):
        sb = Sandbox(self, codex=True)
        first = sb.run_codex("Do it.")
        self.assertIn(first.code, (0, 10), first.stdout)
        other = git_project(sb.dir / "other")
        g = Guarded(sb, first)
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Go on.")), cwd=other,
                      env_extra=g.env())
        g.assert_refused(self, r)
        r = sb.xagent("continue", first.data["run_id"], "--brief-file", str(sb.brief("Go on.")),
                      "--workspace", str(sb.ws), cwd=other)
        self.assertIn(r.code, (0, 10), r.stdout)


class UnknownProjectTests(unittest.TestCase):
    def test_a_current_folder_that_cannot_be_established_is_refused(self):
        runner, common = import_lib("runner"), import_lib("common")
        recorded = Path(__file__).resolve().parents[2]
        with mock.patch.object(runner.Path, "cwd", side_effect=FileNotFoundError("the folder was removed")):
            with self.assertRaises(common.XagentError) as ctx:
                runner.check_caller_workspace(recorded, None, "20261220-000000-neon-abcd")
            self.assertEqual(ctx.exception.kind, "workspace_mismatch")
            self.assertIn("could not be established", ctx.exception.message)
            runner.check_caller_workspace(recorded, str(recorded), "20261220-000000-neon-abcd")  # explicit: fine


if __name__ == "__main__":
    unittest.main()
