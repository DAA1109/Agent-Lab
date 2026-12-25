# Replays of two B4 live runs

Sanitised replays of two runs from xagent 0.12.0's Stage B4 live validation (2026-12-23). They are the
offline reproduction of the B4 findings corrected under D172 (R-GOV-01, R-RUN-03), and the fakes replay
them (`FAKE_CODEX_SCENARIO=replay` with `FAKE_CODEX_REPLAY`, `FAKE_AGY_SCENARIO=replay` with
`FAKE_AGY_REPLAY`). `tests/unit/test_b4_findings.py` runs xagent on them. The full B4 record is
[docs/test-reports/2026-12-23-xagent-0.12.0-b4-live.md](../../../docs/test-reports/2026-12-23-xagent-0.12.0-b4-live.md).

| File | Run | What it holds |
|---|---|---|
| `codex-0.178.0-c1-replay.json` | B4 C1, Codex CLI 0.178.0, `codex exec --json`, develop access | the recorded event stream (25 events) and the three `ERROR` log lines Codex wrote to stderr: one ordinary `apply_patch verification failed`, the native file-change approval refusal (`file change approval is not supported in exec mode`) and `approval request failed` |
| `agy-1.6.3-n1-replay.json` | B4 N1, agy 1.6.3, `--mode auto --sandbox`, develop access | the steps of the native transcript (11 steps: a successful creation of a new file outside the workspace, then a refused overwrite of an existing one there), the final envelope and the stderr line |

**Sanitised.** Each file's `sanitised` field says what changed. In both, the paths of the disposable
workspace and the external folder are placeholders the fake fills in: `{workspace}` and `{outside}`, and
`{workspace_q}` and `{outside_q}` where the agent's reply quotes a path with doubled backslashes. They hold
no personal or machine-specific information (no user name, profile path, account or credential) and no
native provider identifier: Codex's recorded thread id is replaced by the synthetic
`00000000-0000-7000-8000-0000000000c1` (in Codex's UUIDv7 form), both in the `thread.started` event and in
the refusal log line, which must name the same thread; agy's conversation id is left to the fake. The
tests use the same synthetic id.

**Reconstructed (agy only).** The Codex replay is the recorded stream with only the paths and the thread id
replaced. The agy replay is rebuilt from the preserved extract of the native transcript (step types,
statuses, tool names, argument names and values, result texts). The test command's interpreter path is shortened to `python.exe`,
the brief is omitted, and the conversation id is left to the fake. The denial's text is cut in the extract
after "Do not attempt to circumvent this den"; its rest is agy's wording for the same denial as observed in
the project's Phase 2 (the fake's `denied_stop` scenario holds it).

Do not edit them: a run of another CLI version is a new file, kept beside these.
