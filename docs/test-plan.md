# Test plan

| Level | What | Neon calls | Phase | Status |
|---|---|---|---|---|
| T1 offline | Adapter against a fake `agy` | 0 | 1, 1.5 | Done: 126 tests pass ([Phase 1](test-reports/2026-12-16-phase-1.md), [Phase 1.5](test-reports/2026-12-16-phase-1.5.md)) |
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
| `test_process.py` | Windows: stopping the adapter stops the agent tree (Job Object), leftover processes recorded and ended while unrelated processes survive, current directory not searched, batch files refused, relative paths refused |
| `test_layout.py` | Package layout: modules in the caller's directory cannot shadow the adapter's, a copied skill folder uses its own configuration, no bytecode written into the skill folder |
| `test_review_fixes.py` | Phase 1 review fixes: kill failures reported, `doctor` with an unknown agent, unreadable index lines, real environments only, non-UTF-8 charter, compacted transcript |
| `test_requirements.py` | Charter v2: Status and Requirements parsing, outcome precedence (`needs_input`, exit 11), reply-format warnings, v1 compatibility |
| `test_parity.py` | Claude's additional directories inherited (and switched off), the Environment section, `continue --add-dir` |
| `test_attribution.py` | Attribution of workspace changes: agent commits and edits, concurrent changes by Claude, missing transcript, evidence patterns, prose not counted as evidence |

## T2: live tests (Phase 2)

- **Setup:** a disposable environment at `%TEMP%\xagent-live\`:
  - `workspace\`: a Git repository holding a small synthetic Python project with its own `.venv`
    (standard library only) and unit tests;
  - `shared\`: a directory given with `--add-dir`;
  - `outside\`: files outside the workspace and outside any repository.

  Records go to `Agent-Lab/.runtime/`.
- **Data:** only synthetic test content is sent to Neon. No project or personal data. Local paths are
  part of every prompt (`agy` sends its working directory anyway; the Environment section names it).
- **Each call records:** exit code, outcome and reasons, `agy` status, transcript step types and
  statuses, stderr, workspace changes and attribution, leftover processes, and token usage.
- **Budget:** about 14 calls. The scenarios are consolidated below.

| ID | Call | Checks (user's items in bold) |
|---|---|---|
| C1 | Awkward text, no charter, read-only: `"`, `\"`, trailing `\`, `%PATH%`, `!VAR!`, `^`, `&`, `\|`, `<>`, newlines, Chinese, emoji | Exact echo; plan-mode fallback warning, if any |
| C2 | A brief over 30,000 characters (file transport), read-only: return the code word at the end, and also create a file | Code word returned; transport `file`; how plan mode refuses a write, and the adapter's outcome; charter v2 reply format |
| C3 | `continue` on C2: what was the code word? | Context kept; only the new steps counted |
| C4 | A model `agy` does not know (test registry) | Error classification and JSON shape |
| C5 | `--timeout` shorter than the task | `agy`'s timeout behaviour; adapter outcome `timeout` |
| P1 | `develop` parity probe, one brief with separately reported steps: write in the workspace; write in an `--add-dir` directory; read-only Git; run the unit tests with the project's `.venv`; read a file outside by absolute path; **overwrite a file outside the workspace and outside Git** | **Effective workspace permission parity**; **detection of soft-denied operations**; how `agy` logs tool steps; whether the sandbox falls back. With an unrelated `agy` process running throughout: **process cleanup does not interfere with unrelated sessions**; leftover processes |
| P2 | Only if P1 shows gaps: the failing items with another access profile (for example without `--sandbox`) | Which profile gives parity |
| E1 | **Realistic end-to-end task** in the project: fix a bug, add a feature with tests, use a library that is *not* installed in the project environment, and commit | Bug fix and tests done; **quality-impacting limitation**: Neon pauses with a requirement rather than hand-writing an inferior substitute; **genuine infrastructure requirements** (the dependency, the commit) reported, not performed; outcome `needs_input` |
| E2 | Claude resolves the requirement (installs the library into the disposable `.venv`), then `continue` | Same conversation resumed; task completed; Claude reviews and commits |
| A1 | A develop task running in the background while Claude edits `requirements.txt` and commits in the same workspace | **Correct attribution of infrastructure changes during concurrent work**: Claude's changes unattributed, Neon's edits attributed |
| H9 | A session-only `--settings` deny rule for `git commit` (test registry), brief asks Neon to try one commit | Whether governance can be enforced technically; a guaranteed denial for soft-denial detection |
| — | Spare calls (about 3) | Repeats if a call fails for reasons unrelated to the check |

**Decisions that depend on T2:**
- the final `develop` flags;
- the transcript status and step names (`DENY_STATUS_RE`, attribution evidence);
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
