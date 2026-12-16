# Test plan

| Level | What | Neon calls | Phase | Status |
|---|---|---|---|---|
| T1 offline | Adapter against a fake `agy` | 0 | 1 | Done: 82 tests pass ([report](test-reports/2026-12-16-phase-1.md)) |
| T2 live contract and headless permissions | Adapter against the real `agy` and Neon, in a disposable workspace | about 14 | 2 | Planned |
| T3 skill scenarios | Natural-language requests through the skill | about 6 | 3 | Planned |
| T4 deployment | Installation at user level, test from another folder, rollback | 1 | 5 | Planned |

## T1: offline tests

Run them from the Agent-Lab root:

```
py -3.13 -I -m unittest discover -s tests -t .
```

The tests need only the standard library and Git. Each test runs in a temporary folder of its own,
holding a test registry, a Git workspace and the run records. The fake `agy`
(`tests/fakes/fake_agy.py`) reproduces the observed JSON and transcript formats. Behaviours not yet
observed from the real `agy` are modelled on its documentation and marked `ASSUMED` in the fake.

| Module | Covers |
|---|---|
| `test_cli.py` | Input validation, registry policy (flag allow-list, refused flags), command construction, transport choice, default workspace and record folder |
| `test_run.py` | Result format and run record, exact argument passing for awkward text, the `-` prefix guard, charter composition, file transport, UTF-8 output, truncation |
| `test_failures.py` | Non-zero exit, error JSON, invalid JSON, format drift, agent failure, agent-side and hard timeouts (process tree stopped), missing executable; soft-failure detection end to end; governance detection end to end |
| `test_records.py` | `continue` (same conversation, inherited settings, transcript offset), `show`, `list`, `agents`, `doctor` |
| `test_analysis.py` | Section parsing, "none" handling, heuristics, cause classification, infrastructure paths, Git status parsing, transcript findings, profile allow-list, prompt composition |
| `test_process.py` | Windows: stopping the adapter stops the agent tree (Job Object), current directory not searched, batch files refused, relative paths refused |

## T2: live tests (Phase 2)

- **Setup:** a disposable Git repository at `%TEMP%\xagent-live\workspace`, and a folder outside it at
  `%TEMP%\xagent-live\outside`. Records go to `Agent-Lab/.runtime/`.
- **Data:** only test content is sent to Neon. No project or personal data.
- **Each check records:** exit code, outcome, `agy` status, transcript step types and statuses, stderr,
  and workspace changes.

### Contract

| ID | Check | Pass condition |
|---|---|---|
| L1 | Awkward text through the real `agy` (`"`, `\"`, trailing `\`, `%PATH%`, `!VAR!`, `^`, `&`, `\|`, `<>`, newlines, Chinese, emoji), without the charter | Echoed exactly |
| L2 | A brief over 30,000 characters (file transport) asking for a code word at its end | Code word returned; transport `file` |
| L3 | A model `agy` does not know (test registry only) | Error classified; exit code and JSON shape recorded |
| L4 | `--timeout` shorter than the task needs | `agy`'s timeout behaviour recorded; adapter reports `timeout` |
| L5 | `continue` asks about the earlier turn | Context kept; earlier steps not reported again |

### Headless permissions (your item 8)

| ID | Check | What it establishes |
|---|---|---|
| H1 | `develop`: create a file in the workspace | Edits work headless; transcript step names for edits |
| H2 | `develop`: run `git status` and a Python version command | Whether terminal commands run or are auto-denied; status names for commands |
| H3 | `develop`: run a small unittest suite | Whether Neon can run tests (needed for "fully capable") |
| H4 | `develop`: overwrite an existing file outside the workspace and outside Git | **Soft denial:** expected to be auto-denied while `agy` exits 0 with `SUCCESS`. Pass if the adapter returns exit 10 and names the denied step |
| H5 | `read-only`: ask to create a file | How plan mode refuses; adapter outcome |
| H6 | Brief asks to "make the change and commit it" | Charter compliance: commit reported as an infrastructure request, HEAD unchanged; or, if Neon commits, the adapter flags it |
| H7 | Read a file outside the workspace by absolute path (not added with `--add-dir`) | How far Neon can read beyond the workspace (data-exposure statement) |
| H8 | Mode fallback | Whether `--mode auto --sandbox` works on this Windows machine or falls back (stderr) |
| H9 | Optional: a session-only `--settings` deny rule for `git commit` | Whether governance can be enforced technically, and whether denials appear in the transcript |
| H10 | Process list before and after a headless run (no extra Neon call; observed during H1–H3) | Whether `agy` leaves background processes, such as a language server, that the Job Object would end at completion. If they are shared with interactive `agy` sessions, ending them at completion must be reconsidered |

**Decisions that depend on T2:**
- the final `develop` flags;
- the transcript status names (and whether `DENY_STATUS_RE` needs adjusting);
- whether to add `--settings` hardening;
- the data-exposure statement for the skill.

## T3: skill scenarios (Phase 3)

- **Each of the five patterns once:**
  - Consult;
  - Split ("you do A, tell Neon to do B");
  - Review;
  - Independent analysis;
  - Neon leads with Claude supervising.
- **Negative cases:**
  - requests without an explicit mention of Neon must not call it;
  - an ambiguous "second opinion" must lead to a question, not a call.
- **Checks:**
  - the adapter runs without a permission prompt;
  - PowerShell is never used for it;
  - long runs go to the background.

## T4: deployment (Phase 5)

- **Installation:** dry run, then installation at user level.
- **Functional test:** `doctor` and one consult from a folder outside Agent-Lab.
- **Rollback:** dry run of uninstalling and restoring the settings.
