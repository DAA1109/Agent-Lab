# Changelog

## 0.11.4: requirement tags in inline code; what the denial warning says; the live render check's pass rules (2026-12-21, branch `xagent-0.11.4` from `main` `3ef2e96`, fast-forwarded into `main` (`e9d3705`) and installed at user level (D166); tag `xagent-v0.11.4` at `e9d3705`, pushed with `main` on 2026-12-21; installed and regression-tested on Razer on 2026-12-22 (D167))

The three planned items of the maintenance cycle that followed the Razer V0–V4 validation, each
authorised by the user: findings R-RUN-01 (D162; Razer CI-7, N5), R-RUN-02 (D163; Razer X2, N3) and
R-TST-01 (D164; Razer V0 Case 2) of the Main PC independent engineering review:
[docs/assessments/2026-12-21-main-pc-engineering-review.md](docs/assessments/2026-12-21-main-pc-engineering-review.md).
The Razer evidence (which tested 0.11.3):
[docs/test-reports/2026-12-20-razer-v0-v4.md](docs/test-reports/2026-12-20-razer-v0-v4.md).
R-TST-01 and its live validation on the Main PC:
[docs/test-reports/2026-12-21-xagent-0.11.4-render-check.md](docs/test-reports/2026-12-21-xagent-0.11.4-render-check.md).
The local release and the user-level deployment, with a verified backup first (R-INS-01):
[docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md](docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md).
The Razer regression (D167):
[docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md](docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md).

- **R-RUN-01: a requirement tag in inline code was not read.** The requirement parser accepted a tag
  bare or in bold (`**[blocking]**`, `__[blocking]__`), but not in inline code. Charter v8 itself writes
  the formats as inline code, and agents copy it.
  - An item such as ``- `[blocking, current]` the source PDF is unreadable`` therefore had no tag. It
    was recorded as an unspecified, current requirement, which gives exit 10 (success with limitations).
  - A genuine current blocker in that form gave exit 10 instead of 11 (needs input), unless the agent
    also reported its task as paused.
  - Razer N5: four `` `[blocking, future]` `` items were read as unspecified and current, so the run
    ended with exit 10 instead of 0. The V4 briefs had to tell every agent not to put backticks around
    the tag.
    *Corrected 2026-12-22 (D167), from Razer's primary records:* N5 had two `` `[blocking, future]` ``
    and two `` `[optional, future]` `` items, all read as unspecified and current. N5 had two limitations
    as well, so it would have ended with exit 10 even if parsed correctly. The reproduction below, with
    only backticked future items, does go from 10 to 0.
  - Both providers were exposed, because the parser is shared. The defect predates 0.11.3.
- **Correction** (`diagnostics._TAG_RE`, read by `parse_tag`):
  - a tag may also be wrapped in one pair of single backticks around exactly the bracketed tag, for
    every importance, timing and spelling the parser already accepted;
  - a tag opened with a backtick must close with a backtick that no other follows, so a lone, doubled
    or mismatched backtick, spaces inside the code span, or a code span that also holds the item's
    text, leaves the item untagged. An untagged item counts as current, as before.
- **Unchanged:**
  - the bare form without brackets (`_SEVERITY_RE`, e.g. `blocking: ...`), which is not accepted in
    backticks, because `blocking` is also an ordinary identifier;
  - where a tag is read: only at the start of a list item's own text, never from fenced code, a
    continuation line or the middle of a sentence (0.11.3, D-2);
  - the charter (v8), the requirement semantics, the exit codes, the result schema `xagent.result/10`,
    the registry, SKILL.md, the installer and every other module of this item;
  - existing records, which are not re-parsed.
- **Tests:** `tests/unit/test_code_tags.py`, 23 tests.
  - On 0.11.3: 15 fail (54 failing assertions, counting sub-cases) and 8 pass. The 8 are the
    safeguards (malformed backticks, fenced and quoted examples, explanatory text), which must hold
    both before and after.
  - Reproduced through the adapter for both providers: a backticked current blocker exited 10, and
    the N5 form exited 10 instead of 0.
  - On the candidate: all 23 pass.
  - Full offline suite on the R-RUN-01 commit (`db465e6`): 615 tests OK, 1 skipped. The skip is the
    symbolic-link test, which needs a Windows privilege. There is one `ResourceWarning`, an unclosed
    file in an Edge render test.
  - The same suite on `3ef2e96`, with the new file added: 54 failures, all in the new file, and the
    same skip and warning.
- **R-RUN-02: the denial warning claimed more than xagent had found.** When the adapter finds a denied
  or blocked action (a `permission` limitation) and the reply gives no requirement for the current task,
  the result carries a warning to check whether the result relies on a workaround. Its text always said
  "the agent reported no requirement", which was not what xagent had found when:
  - the agent listed requirements, but only for a later stage (Razer X2, N3). Claude could suspect that
    a denial had been silently worked around, although the agent had recorded what it needs;
  - the reply had no Requirements section (for example, in a run without the charter), or there was no
    reply text at all. xagent could then read no requirement, which does not show that the agent has none.
- **Correction** (new `runner.denial_warning`, called where the warning was built). The text says what
  xagent found:
  - no reply text: "… but the agent returned no reply, so xagent could read no requirement; …";
  - no Requirements or Infrastructure requests section: "… but the reply has no Requirements section, so
    xagent could read no requirement; …";
  - only requirements for a later stage: "… but the agent reported 2 requirement(s) for a later stage and
    none for the current task; …". They are counted, and the warning is not suppressed, because a current
    need may be mis-tagged as future;
  - otherwise (the section says none, or lists only handovers or a fenced example): the 0.11.3 text,
    "… but the agent reported no requirement; …".

  Every form ends "check whether the result relies on a workaround".
- **Unchanged:**
  - when the warning appears: no error, a permission limitation and no current requirement. So there is
    none when a current requirement exists (current only, or current and future), and none without a
    denial;
  - the requirement records, handovers, limitations, outcome and exit code;
  - an agy turn ended by a denial without a reply, which still records a current blocking requirement
    (exit 11) instead of the warning;
  - the charter (v8), the requirement semantics, the exit codes, the result schema `xagent.result/10`, the
    registry, SKILL.md and the installer.
- **Tests:** `tests/unit/test_denial_warning.py`, 22 tests. For them, the fake CLIs' denial scenarios
  (`declined`, `transcript_denied`) take an exact reply when `FAKE_CODEX_RESPONSE_FILE` or
  `FAKE_AGY_RESPONSE_FILE` is set.
  - On `db465e6`: 4 end-to-end tests fail, with 7 failing assertions counting both providers: only future
    requirements; no Requirements section, with and without the charter; Codex with no reply. Each shows
    the old text. The 8 tests of the new function fail with an error, because it does not exist yet. The
    other 10 pass: the records and outcomes; current, mixed and untagged requirements; handovers; agy's
    turn ended by a denial; no denial.
  - On the candidate: all 22 pass.
  - Full offline suite on the candidate: 637 tests OK, 1 skipped (the same symbolic-link test), and the
    same `ResourceWarning` in the same Edge render test. The 23 R-RUN-01 tests pass.
  - The same suite on `db465e6`, with the new file and the two fake changes added: 7 failures and
    8 errors, all in the new file, and the same skip and warning. Every other test passes, including
    those that use the changed fakes.
- **R-TST-01: the live render check could pass without its authorised-root case**
  (`tests/live/render_sandbox_check.py`; Razer V0 Case 2). The check runs the render client inside Codex's
  sandbox. Its second case rendered the DCGG LP Monitor through `--root`, an authorised directory outside
  the workspace, and compared the captures with reference images. Both came from `pilot/`, which Git
  ignores. On Razer, `pilot/` was missing: the render failed (`not_found`), and the check still passed,
  because:
  - the comparison accepted empty sets: zero references, zero images and zero matches (`0 == 0 == 0`);
  - the overall result required that comparison, but not the case's own `ok`.

  It is a defect of the test. The render client, broker and core behaved as designed: the client
  reported the failure.
- **Correction** (test code and a fixture only):
  - a tracked fixture, `tests/fixtures/render-root`. `site/page.html` and `site/swatches.js`, a second
    file served from the same root, draw three canvases, and a fourth outside the selector.
    `expected.json` defines the expected images (size, fill and rectangles, in opaque colours whose
    channels are 0 or 255). They are computed, never captured from a render. Their colours appear only
    with the check's query, so a pass also shows that the query arrived;
  - the mandatory authorised-root case renders the fixture through `--root` (outside the check's
    workspace, as before) and compares the three canvases exactly, in order: label, size and every RGBA
    pixel;
  - the pass rules are in a new pure module, `tests/render_acceptance.py`. A render case passes only with
    a present, non-empty expected set, a successful render (`ok` and client exit code 0), exactly as many
    images as expected, each a readable file that exists, and an exact match. Image paths are read
    relative to the client's working directory;
  - each case records its own `passed`. The check passes only if every mandatory case passed: the canvas
    page, the authorised-root fixture, the missing ticket, the forged ticket and the removed spool. A
    missing or skipped mandatory case fails it;
  - the Monitor case is optional. Without `pilot/` it is reported as skipped, with the reason, and never
    counts as a pass. If it runs, it must pass, by the same rules (one to one, in any order). It never
    stands in for the fixture.
- **Unchanged:**
  - the runtime: no file under `src/`;
  - the canvas, ticket and spool checks and their rules;
  - the Codex executable and `CODEX_HOME` that the check uses (see "Not done");
  - `tests/live/render_monitor_check.py`, which checks the Monitor only and fails, not passes, without
    `pilot/`;
  - the charter, the registry, the installer and the version.
- **Not done:**
  - the Razer regression: the same check on a machine without `pilot/`, where the Monitor case must be
    reported as skipped. It needs Edge and `codex sandbox`, but no model call, and the user's approval
    (done on 2026-12-22: below);
  - the check's hard-coded Codex path (the review's third recommendation for R-TST-01, related to
    R-DEP-05) is unchanged.
- **Tests:** `tests/unit/test_render_check.py`, 25 tests. They run the check's own `main()` offline, with
  the real broker, client, request validation and ticket checks. A stand-in renderer replaces Edge, and
  an ordinary subprocess replaces Codex's sandbox.
  - On `6ecb034`, the three reproductions fail because the old check passes (exit 0, `passed: true`):
    - V0 Case 2: `not_found`, no reference match, and `all_references_matched` true;
    - a client that failed (`stale_result`) after writing two matching images;
    - empty reference and output sets. This one is synthetic: a successful render without images,
      which the real core reports as `nothing_matched`.

    Two further end-to-end tests fail the same way. The other 20 fail with an error, because the
    fixture and the pass rules do not exist yet.
  - On the candidate: all 25 pass.
  - Full offline suite on the candidate: 662 tests OK, 1 skipped (the same symbolic-link test), and the
    same `ResourceWarning` in the same Edge render test. The R-RUN-01 and R-RUN-02 tests pass.
  - The same suite on `6ecb034`, with the new test file added: 5 failures and 20 errors, all in the new
    file, and the same skip and warning.
- **Live validation on the Main PC** (2026-12-21, on the user's authorisation; Edge and `codex sandbox`,
  no model call, outputs in scratch locations):
  - Edge alone rendered the fixture exactly as `expected.json` defines it: 3 images, 317 pixels,
    0 differing, by an independent script and by the check's pass rules;
  - the check inside Codex's sandbox (Codex 0.178.0, the dedicated `.codex-cli`): exit 0,
    `passed: true`, `failed_cases: []`. The five mandatory cases passed, and the optional Monitor case
    ran and passed (5 of 5);
  - no discrepancy from the offline results;
  - persistent side effects: Codex's daily sandbox log and its start-up helper folder in `.codex-cli`.
    Nothing in the default `.codex` and no process was left behind, and the spool and render folders
    were cleaned up.
- **Razer regression** (2026-12-22, D167, on the user's authorisations; reported from Razer's closing
  report):
  - the release verified, `main` fast-forwarded to `edb36ec`, and the offline suite: 662 tests, 661
    passed, 1 skipped, the same `ResourceWarning`, as on the Main PC;
  - a verified backup of 0.11.3, then the user-level update. The installed copy verifies against the
    tag, with the same four package files changed;
  - the live render check: exit 0, `passed: true`, `failed_cases: []`. The five mandatory cases passed
    (317 fixture pixels, 0 differing), and the Monitor case was reported as skipped, without `pilot/`;
  - four live read-only runs, two per provider (Codex CLI 0.179.0, agy 1.6.1). A backticked
    `[blocking, current]` was recorded blocking and current (exit 11). After Claude supplied the
    requested file, a continuation recorded a backticked `[blocking, future]` as future (exit 0) and
    gave the correct sum;
  - status: R-RUN-01 verified offline and live on both providers; R-RUN-02 verified offline, its live
    triggering condition not observed; R-TST-01 verified live on both machines. Not a CLI compatibility
    certification: both CLI versions stay unvalidated in the registry.

## 0.11.3: D-1 and D-2, fenced code in the agent's reply (2026-12-20, branch `xagent-0.11.3` from `permission-parity` `d4ff0ab`, fast-forwarded into `permission-parity` (`504b486`) and installed at user level (D158), where 0.11.4 replaced it (D166); tag `xagent-v0.11.3` at `332a63e`)

Phase 4C follow-up authorised by the user, correcting the reply-parser defect D-1 found in Phase 4C,
and D-2, which the user's review of the first candidate (`09b6483`) asked to be established.
Details: [docs/test-reports/2026-12-20-xagent-0.11.3.md](docs/test-reports/2026-12-20-xagent-0.11.3.md),
decision D156; the Phase 4C record: [docs/test-reports/2026-12-20-phase-4c.md](docs/test-reports/2026-12-20-phase-4c.md).

- **D-1: a traceback in a code block hid the rest of the reply.** `diagnostics.split_sections` switched
  its code-block state on every line beginning with ```` ``` ```` or `~~~`, whatever had opened the
  block. Python 3.11 and later mark error locations with lines such as `~~~~~~^^^^`. Inside a pasted
  traceback, such a line switched the state off, and the block's own closing fence switched it on for the
  rest of the reply:
  - every later section (Status, Requirements, Limitations, Files changed, Commands run) was read as code
    of the section then open;
  - the code between the caret line and the closing fence was read as reply text.

  In Phase 4C this lost Neon's Requirements (one handover) and Limitations, with a false warning that
  both were missing. A blocking requirement in the same place would have been reported as success
  (exit 0) instead of needs input (11). The parser is shared, so Codex replies are equally exposed.
- **Correction** (new `diagnostics.fenced_code_lines`, linear in the reply's length):
  - a block closes only at a line that holds nothing but a run of the opener's character, at least as
    long as the opener (CommonMark);
  - a backtick fence's info string holds no backtick;
  - a tilde run followed directly by `^` is a traceback marker, not a fence;
  - an opening fence that is never closed is ordinary text, so a stray marker cannot hide the sections
    after it.

  Indentation stays unlimited, because fences inside list items are indented and the reader does not
  track Markdown containers.
- **D-2: a code example inside the Requirements section was read as requirements.** Its code lines were
  read like the section's other lines, so a list line in an example became a requirement of its own:
  - `- [blocking] ...` in a template made the run needs input (exit 11) instead of success, and SKILL.md
    then has Claude resolve the false requirement;
  - a list in YAML (`- name: x`) became unspecified requirements;
  - a code example could add a current blocking requirement to a reply whose own requirements are only
    for a later stage.

  The defect predates 0.11.3: 0.11.2 reads such replies the same way. None of the 106 recorded replies
  has code inside the Requirements section.
- **Correction** (`diagnostics.parse_requirements`, with the existing `fenced_code_lines`):
  - `split_sections` keeps the fence lines in the text of the Requirements and Infrastructure requests
    sections only;
  - `parse_requirements` pairs the fences again, and fenced code never starts an item: it continues the
    item it follows, so a command quoted in a requirement stays in its text;
  - code before the first item belongs to no requirement;
  - whether an item says "none", and its tag (importance, timing), are read from the item's own text
    before its first line of code.
- **Unchanged:**
  - section text, which still includes the code inside it, without the fence lines (the requirements
    sections keep their fence lines, which only `parse_requirements` reads);
  - the charter (v8), the registry, the result schema `xagent.result/10`, the record layout, the
    installer, SKILL.md and every other module;
  - existing records, which are not re-parsed.
- **Tests:** `tests/unit/test_reply_fences.py`, 34 tests (22 for D-1, 12 for D-2).
  - On 0.11.2: 22 fail and 6 error (they call the new function); 6 baseline tests pass.
  - On the first candidate `09b6483`: the 9 D-2 tests that check the defect fail; every other test
    passes.
  - They cover the recorded Phase 4C reply (sanitised fixture), tracebacks inside and outside blocks,
    requirements and needs input after a traceback, code examples that must not yield requirements
    (outside and inside the Requirements section), commands quoted in a real requirement, ordinary
    fences, and both providers through the adapter.
  - Both fake CLIs gain a `response_file` scenario.
- **Verified offline:**
  - the full suite: 592 tests OK, 1 skipped (558 + 34);
  - Phase 4C's reproduction script: identical to its archived output on 0.11.2, all sections on 0.11.3;
  - a replay of all 106 recorded replies (61 Neon, 45 Codex) with both parsers: only the Phase 4C
    reply differs, and no recorded outcome changes; with the D-2 correction added, no reply differs
    from the first candidate;
  - D-2's re-pairing within a section equals the whole reply's pairing in 200,000 random replies
    (181,044 requirements sections, 41,936 of them with code);
  - an isolated rehearsal of the update of `332a63e`, 35 of 35 steps: an existing 0.11.2 user-level
    deployment, with its governance baseline and run history, updated in place; settings and records
    byte-identical; policy still consistent; D-1 corrected through the installed copy with the
    archived Phase 4C results; D-2 corrected through the installed copy for both providers; rollback
    to 0.11.2 and forward again. The first candidate `09b6483` passed the same rehearsal without the
    D-2 steps, 27 of 27.

## 0.11.2: deployment preparation, G1 and G3 (2026-12-20, branch `xagent-0.11.2` from `permission-parity` `06f16e7`, fast-forwarded into `permission-parity` (`afc59aa`) and installed at user level in Phase 4B; Phase 4C: partially verified, defect D-1 corrected in 0.11.3, which replaced it at user level; tag `xagent-v0.11.2` at `302e95c`)

Phase 4A follow-up authorised by the user: resolve gaps G1 and G3 of the Phase 4A report before the
user-level installation. Details: [docs/test-reports/2026-12-20-xagent-0.11.2.md](docs/test-reports/2026-12-20-xagent-0.11.2.md),
decisions D154 and D155; installation record [docs/test-reports/2026-12-20-phase-4b.md](docs/test-reports/2026-12-20-phase-4b.md).

- **G1: a run continues only in its own project.** `continue` and `retry` (foreground, `--background`
  and `--dry-run` alike) now check the caller's project before anything else is launched or written.
  A call from the run's workspace or a subfolder of it (the same Git top level) works as before. From
  another project, a nested repository, a folder outside any repository, or when the current folder
  cannot be established, the call is refused with `workspace_mismatch` (exit 2): nothing is launched,
  and the run, its conversation and `runs.jsonl` are unchanged. The message names both places and how
  to correct the request. A new `--workspace DIR` on both commands permits intentional cross-project
  work: it must name the run's recorded workspace (compared case-insensitively on Windows, after
  resolving), and a conflicting one is refused even from the run's own project, so a run never moves.
  The check reuses the workspace resolution of `run` (now split into `git_top` and
  `resolve_workspace`).
- **G3: the permission guidance.** SKILL.md §3 no longer names the pilot's wildcard rule. When a
  persistent Bash rule is needed, Claude asks for exactly
  `Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)`, the skill's own `allowed-tools`
  form, with the installed folder written out as Claude Code substitutes it, and never suggests a
  wildcard path or another copy's rule. SKILL.md §3 also tells Claude how to handle
  `workspace_mismatch`: work out the intended project, never copy the recorded path into
  `--workspace`.
- **Unchanged:** the charter (v8), the registry, the result schema `xagent.result/10`, the record
  layout, `run`, `list` (G2: all projects, kept), the installer and Agent-Lab's settings.
- **Verified:** 9 new offline tests (`tests/unit/test_workspace_guard.py`; 7 fail on 0.11.1), the full
  offline suite, and an isolated user-level rehearsal of the candidate: install, integrity,
  governance, G1 through the installed copy, rollback to 0.11.1 and forward again.

## 0.11.1: Phase 3A stabilisation (2026-12-20, branch `phase-3a-stabilisation`, merged into `permission-parity` as `b7eb6e7` and installed at project level in Phase 3B; tag `xagent-v0.11.1`)

General-purpose infrastructure maintenance authorised by the user (Phase 3A). Branched from
`permission-parity` (`a209a95`). Details: [docs/test-reports/2026-12-20-phase-3a.md](docs/test-reports/2026-12-20-phase-3a.md),
decision D152.

- **Render broker heartbeat on Windows** (R2-1; 19 warnings in round 5): the cause is reproduced.
  Windows refuses to replace `broker.json` ("Access is denied") while another process has it open, and
  the agent's client reads it once a second while it waits. Only that replace is now tried again,
  after pauses of 0.02, 0.05, 0.1 and 0.2 s; a render is never repeated. A failure of every attempt
  still appears in `render.warnings`, and the temporary file is removed. Limits, checks, isolation,
  time limits and cleanup are unchanged.
- **Refusal hint for an image above the ceiling** (R5-4): worded by capture type. An element or canvas
  capture is taken within the viewport, so it is no longer offered as a way round the bound; the hint
  names the largest viewport at the requested scale (2048 x 2048 at scale 2).
- **Documented, not changed:** xagent never reads agy's per-invocation logs, so two agy processes
  sharing one log (DCGG-Monitor Phase 2B) cannot affect a run's conversation, figures or attribution
  (`reference/agents/neon.md`).
- **Verified** (candidate commit `1a5ad70`): 549 offline tests; the broker browser probe; a heartbeat
  stress against 0.11.0; an isolated project-level installation checked file by file against the
  commit; and one live Neon call through it, which settled agy 1.6.1's checks 1 and 6. Check 4 stays
  open and the registry is unchanged. Result schema `xagent.result/10` and the record layout are
  unchanged.

## 0.11.0: background exit mode, read-only cache diagnostics (2026-12-19, branch `status-cache-maintenance`, merged into `permission-parity` and installed)

Harness maintenance authorised by the user after the round 4 follow-up investigation (D140). Branched
from `permission-parity` (`b0c4b08`, 0.10.0 with the investigation record). No model call. Reviewed by
the user, corrected and extended (below, "Review follow-up").

- **Background exit mode** (D140 Option A, D141): `--background` on `run`, `continue` and `retry`. The
  process then exits 0 for the semantic codes 0, 10 and 11 (a valid result, the agent's turn ended), so
  Claude Code's background notification no longer calls such runs "failed"; incomplete work (13),
  refusals before the run (2, 3, 12), genuine failures (1, 4-8) and interruption (130) keep their
  non-zero status. The result's `exit_code`, outcome, requirements, limitations, governance and
  coordination alerts are unchanged; the new field `process_exit` records the mode and the process
  code. Without `--background` nothing changes. Continuations and retries do not inherit the mode.
- **Cache diagnostics** (D140 item 3, D142): after each run, read-only from the CLI's own records,
  the run's and the conversation's request count, cached and uncached input, output, token-weighted hit
  rate, low-cache requests (under 50% cached) and their uncached input, severely low-cache requests
  (under 10%), streaks and recovery, each low-cache request with the facts the records show beside it,
  unavailable fields marked, and a check against `token_accounting.run` (`cache_diagnostics`,
  `xagent.cache/1`; the run's requests in `cache_requests.jsonl`). Usage alerts carry the
  conversation's low-cache context. Nothing is subtracted from the threshold figures; the H3 formula
  and thresholds are unchanged. New module `cache`; request readers for agy (transcript) and Codex
  (main-thread rollout: only usage records are decoded).
- **Codex rollout paths of resumed threads** (D143): Codex records them in the Windows extended-length
  form (`\\?\C:\...`), which the containment check did not recognise as inside `CODEX_HOME/sessions`,
  so they were refused. They are now compared as the same location; paths outside stay refused. The
  H3 subagent reader shares the check (none of its recorded readings was affected).
- **Finding, not changed** (D144): the `codex exec` stream leaves the context-compaction request out of
  the usage it reports, while the rollout's thread totals include it (both recorded compactions; 4,048
  and 3,313 threshold tokens). Open for the user's decision.
- Read-only replays: `tests/live/replay_exit_status.py` (process exit status of all recorded runs and
  the 46 background notifications) and `tests/live/replay_cache.py` (all recorded conversations; the
  passive cache study's tables, D145).
- Result schema `xagent.result/10` (additive). Offline suite: 529 tests (43 new).

**Review follow-up** (the user approved Option A and the diagnostics, decided D143 and D144, and
authorised desktop-size rendering; no model call):

- **Codex images and tool association corrected** (D146). In code mode Codex views images inside its
  `exec` tool, so the rollout never names `view_image`; the image is an `input_image` item in the call's
  output record. The reader now counts those items (by pattern, without reading content) and gives each
  request the calls whose results it received (the calls are recorded before a response's usage record,
  their outputs after it; checked on all 659 request gaps). A reader that cannot observe images reports
  `null`, never 0. agy counts only media with an image `mime_type`. Records: 575 Codex image items
  (567 `view_image` calls; one run has 8 more items than calls, origin unverified). D145's statement that
  Codex viewed no images is corrected where it stands.
- **Run start apart** (D146): `cache_diagnostics.run_start` (new or resumed conversation, the pause
  before it) and `within_run`, so round 5 can tell cache use within a run from resumption after
  coordination with Claude.
- **Containment confirmed and hardened** (D143, D148): a path is resolved and compared in its ordinary
  form; network, device and other-drive paths are refused before they are resolved; both readers open
  the checked path. Tested with extended-length paths outside `sessions`, `..` escapes and a real
  junction.
- **Compaction request** (D144, D149): the H3 accounting is unchanged, as the user decided. The omitted
  request stays absent from every later continuation's total (measured in both conversations); the
  accounting check now names it (`explained_by`) and warns apart. Request-level accounting is recorded
  as a future consideration for the Monitor's usage analytics.
- **Run reconciliation**: of 63 recorded runs, the two outside the checks were deliberate invalid-model
  tests that ended before any model request.
- **Render broker: desktop sizes** (D147, separate commit). Viewports up to 3840 x 2160 (either
  orientation), within a device-pixel ceiling of 4096 a side and 4096 x 4096 in all (0.10.0's maximum),
  so no combination of sides and scale exceeds what was allowed before. Sizes are checked before any
  path is resolved; an element too large for the ceiling is now refused before it is captured (before,
  a tall element at scale 2 could be rendered to 102 megapixels and refused only afterwards). Defaults
  unchanged. Measured: the Monitor at 4K in 1.8 s and 440 MB, a worst-case page in 4-6 s and 712 MB;
  three simultaneous 4K renders end cleanly. What the model then sees differs by provider (Codex: up to
  6000 pixels a side, from its source; agy: at most 2000, documented and observed).
- Offline suite: 545 tests (16 new: 10 cache and containment, 6 render), OK with 1 skip as before.
- **Merged and installed** (D150): `status-cache-maintenance` merged into `permission-parity` with
  `--no-ff` (`7c6bdfd`) and installed at project level (43 files, every hash equal to the source and
  the manifest). Governance check consistent; `doctor neon` and `doctor codex` healthy; a 4K render
  and a refused oversized request through the installed copy. Offline suite on the merged branch: 545 tests, OK (1 skipped).

## 0.10.0: H7 directory access, H3 native subagent usage, H6 render broker (2026-12-18, branch `h7-h3-h6-maintenance`)

Harness maintenance, authorised by the user after the H6/H7/observability assessment (D115-). Branched
from `permission-parity` (`76248f3`, 0.9.0). Three live Neon calls (H7 N1-N3), no live Codex call, no
rendering-specific model call. Approved after the integration review (D133-D136), merged into
`permission-parity` (`ddcb449`, `--no-ff`) and installed at project level (D137); `main` unchanged.

- **H7, directories granted on a continuation (agy):** diagnosed live on agy 1.6.0 as agy's
  continuation behaviour: the resumed terminal sandbox mounts read-write only the conversation's original
  directories (D116). Fix: on continuations of write-capable sandboxed profiles the agy driver adds
  session-only `write_file(<dir>)` allow rules for exactly the workspace and the run's additional
  directories to the profile's `--settings` (D117); validated live (N3). New conversations and the
  read-only profile are unchanged.
- **Refused writes behind exit code 0** (both drivers): structural error signatures in a normally
  ending command's output become a `permission` limitation with basis `command_output` (D118).
- **Sandbox bypass visibility (agy):** `transcript.sandbox` records every `run_command`, every
  `BypassSandbox` request and its outcome; a request that was not denied gives a warning and a
  `sandbox_bypass` limitation (D119). The Environment section tells Neon to check terminal-written files
  and not to request execution outside the sandbox (the charter's common rule).
- `tests/live/h7_fixture.py` and `tests/live/h7_probe.py`: the disposable fixture, host-side responder
  and verification, and the sandbox probe used for H7 and the H6 file-exchange check.
- **H3, native subagent usage** (D121-D122): read-only provider readers (`xagent_lib/readers/`:
  `codex_threads`, `agy_children`) read every descendant's model, effort and cumulative usage from the
  CLI's own records after each run; `token_accounting.subagents` and `.combined` (`xagent.tokens/2`)
  keep the agent's own, the subagents' and the combined figures apart, with an explicit status and
  lower bounds; agy's `invoke_subagent` children are checked per conversation to be outside agy's
  totals; the chain sums combined figures. Drivers gain `read_subagents`. Both fake CLIs record
  subagents (`subagents` scenarios; the fake Codex keeps a state database in its test `CODEX_HOME`).
- **Two-tier usage thresholds** (D123): `usage_review` at `conversation_threshold_tokens` (1,000,000)
  and `usage_limit` at the new `conversation_limit_tokens` (2,000,000), on the combined conversation
  figure, replace `high_usage`. `continue`/`retry` past a tier need `--usage-review` or
  `--usage-approved` (recorded; exit 3 `usage_review_required`/`usage_approval_required` otherwise);
  `--usage-limit` sets a task's approval threshold; `run` warns about a fresh conversation under a label
  whose earlier conversation reached a tier. Result schema `xagent.result/9` (D124).
- `tests/live/replay_usage.py --subagents`: the per-conversation comparison of all recorded runs.
- **H6, render broker** (D126-D132): `run`, `continue` and `retry` take `--render` (develop access;
  continuations of a rendering run keep it). xagent then runs a run-scoped broker (`xagent_lib/render/`)
  that renders pages with headless Microsoft Edge outside the agent's sandbox, on requests the agent
  writes with the client `dcgg_render.py` into the spool `.dcgg-render/<run-id>/`; the agent inspects
  the PNG images with its own tools. Requests are validated by the broker (untrusted workspace side,
  canonical paths, bounds, the run's ticket); the browser runs with Chromium's sandbox, a throwaway
  profile, DevTools over pipes, no network (three layers) and a job object. Results cannot be mistaken
  for older ones. Records: the run's `render.jsonl` and the result's `render` field. The spool is
  ignored by Git and by change attribution. Exit codes: `render_unavailable` (4), `render_failed` (8).
- `xagent render`: Claude's own renders, with the same checks and isolation (D129); logged in
  `<records>/render/direct.jsonl`.
- `process`: the Windows job object takes memory and process limits.
- **Review before integration** (D133-D136): xagent never opens a network or device path while it
  resolves a path, and checks each link's target before following it (a page could have made it open
  `\\host\share`); requests are signed with the ticket (HMAC-SHA-256) instead of carrying it, so the
  ticket never enters the shared spool; render spools are never served to a page; the agent note asks
  the agent not to print the ticket. `test_render.py` gains tests for each, including a real page
  trying 14 ways to read synthetic files outside its root.
- Tests: `tests/unit/test_render.py` (36: validation, spool protocol, the real Edge's captures,
  isolation and bounds, cleanup, runs, direct mode), `tests/pngdecode.py`; the fake agy's `render`
  scenario runs the client from its sandbox-less stand-in. Checks with Edge and no model:
  `tests/live/render_monitor_check.py` (the Monitor's deterministic studies against the reference
  captures, direct and through the broker) and `tests/live/render_sandbox_check.py` (the client inside
  Codex's MXC sandbox via `codex sandbox`).

## 0.9.0: requirement timing (H1) and provider-neutral token accounting (H3) (2026-12-18, branch `h1-h3-maintenance`)

Harness maintenance, authorised separately (D104–D113). Offline only: no live Codex or Neon call.
Branched from `permission-parity` (`baad3d7`, 0.8.0). Approved with amendments (D112), merged into
`permission-parity` (`5758e8a`, `--no-ff`) and installed at project level; charter v8 accepted in the
governance review; `main` unchanged.

- **H1, requirement timing (charter v8):** a requirement's importance (`blocking`, `quality`,
  `optional`; `handover`) and its timing (`current`, `future`) are independent. Only current
  requirements decide `needs_input` (exit 11) and `success_with_limitations` and count towards the
  `repeated_requirement` alert; future ones are recorded (`requirements[].timing`, `timing_basis`,
  `tag_note`; new `requirement_summary`; index `future_requirement_severities`). Timing is taken only from
  the agent's tag; a tag without one counts as current, never inferred from wording. A completed run with
  untagged blocking items gets a warning. Replay of all 41 recorded runs
  (`tests/live/replay_requirements.py`): no outcome differs from the 0.8.0 rules. Policy acceptance of
  charter v8 is deferred to the reinstall (D106).
- **H3, provider-neutral token accounting** (`tokens`): threshold tokens = uncached input + output for
  every provider (cached input excluded, reasoning counted once), from each driver's declared usage
  semantics (Codex: input includes cached, from the 0.178.0 source; agy: input excludes cache reads,
  observed). New result field `token_accounting` (`xagent.tokens/1`) per run and per conversation, with
  the original statistics; the CLI's `usage` object is unchanged. `high_usage` now compares the
  conversation's threshold tokens with `coordination.conversation_threshold_tokens` (default 1,000,000,
  replacing `chain_tokens`, which is refused); `--usage-alert TOKENS` on `run`, `continue` and `retry`
  for one task's conversation; chain `threshold_tokens`, `threshold_unknown_runs`; index
  `threshold_tokens`, `conversation_threshold_tokens`. Replay of the recorded runs
  (`tests/live/replay_usage.py`): no conversation reaches the new default (largest 697,423, Neon);
  the old rule alerted in 5 conversations.
- **Review amendments (D112):** 1,000,000 approved; the temporary pilot thresholds retired. Charter v8's
  current-quality rule now allows a workaround only where the user has already authorised the
  trade-off (previously also "or Claude"). The skill: exit 11 is coordination with Claude; quality
  requirements are resolved within existing authorisations, technically equivalent alternatives on
  evidence, no unauthorised quality reduction; future requirements are revisited at the next stage.

## 0.8.0: change attribution during concurrent work, H5 (2026-12-17, branch `h5-attribution`)

Harness maintenance, authorised separately from the Monitor pilot (D95–D102). Offline only: no live
Codex or Neon call. Branched from `permission-parity` (0.7.0); approved and merged into
`permission-parity` (`7da7185`), installed at project level in Agent-Lab; `main` unchanged. H5 is
complete, subject to validation in the next suitable real collaborative task (D102). agy 1.6.0, an
automatic update since the pilot, is not yet validated (validated: 1.5.32).

- **Root cause of H5:** 0.7.0 counted a changed path as the agent's when any of its forms, including
  the bare file name, appeared in the agent's evidence text; tool outcomes were ignored (a declined
  `git commit` counted), and the agent's report alone was full attribution. Concurrent agents were
  credited with each other's `layout.json`, `study.js`, `README.md` and `NOTES.md`.
- **Attribution 2** (`attribution`, `pathmatch`): drivers produce actions with outcomes (Codex: the
  event stream's `file_change`, `command_execution` and MCP items; Neon: transcript tool calls paired
  with their result steps). Classes `agent`, `possible`, `unattributed`, `unknown`; canonical path
  comparison (NFC, normalised separators and quoting, case-insensitive on Windows, working directory
  and `cd` resolved); read-only command parts dropped; folders count only strictly inside an
  authorised directory, narrowed to the subfolders the same text names; report entries count by path,
  never by bare name, and only the part of a line naming the change; failed or declined modifications
  kept as attempts; evidence of each decision kept in the record (`files`, with `named` and `match`).
- **Concurrent runs** (`concurrency`): at the end of a run, the xagent runs that overlapped it and the
  files they also claim, within the same project (`concurrent_runs`, `concurrent_claims`, `overlap`:
  `shared` or `ambiguous`);
  new command `xagent changes RUN_ID... [--only]` combines finished records per file. Records from
  before 0.8.0 are listed, their claims not used. No locks, worktrees or filesystem monitoring.
- **Tool-result pairing (review, D100):** agy records no tool-call identifiers, so Neon's results are
  tied to their calls by order, checked first (count, numbering, result kind, the path a result names);
  an inconsistent step, or results of different outcomes that could have been exchanged, leave the
  outcome `unknown`, so the file is at most `possible`. Evidence entries record `pairing` (`id` for
  Codex; `path`, `single`, `order`, `unpaired`, `ambiguous` for Neon); Neon's transcript summary counts
  them (`pairing`, `unpaired_steps`, `pairing_problems`). The pilot's attribution is unchanged.
- **Neon subagents:** a run in which they worked has an incomplete record (their conversations are
  separate), so unexplained changes are `unknown`, with a warning (as Codex since 0.6.0).
- **Governance:** unchanged rules; an unattributed infrastructure change stays visible as a warning
  ("check before crediting it"), `possible` and `unknown` ones are limitations.
- **Schema:** `xagent.result/7`, `xagent.attribution/2`; `path_basis` values `file_edit`, `command`,
  `tool`, `record`, `self_report` (was `tool_call`, `self_report`).
- **Tests:** `test_change_attribution.py`, `test_concurrent_attribution.py`, `test_agy_pairing.py`; both fake CLIs gained a
  step-plan scenario for concurrent work. `tests/live/replay_attribution.py` replays the attribution of
  recorded runs read-only ([test report](docs/test-reports/2026-12-17-h5-attribution.md)).

## 0.7.0: operational permission parity (2026-12-17, branch `permission-parity`)

Applies the user's decisions after Stage 3 (D89–D94). Offline only: no live Codex or Neon call; the
three-agent pilot (test plan T5) is proposed, not run. `main` holds the validated Stage 3 baseline.

- **Terminal network** for both agents through their CLIs' own per-invocation settings, without
  disabling a sandbox or bypassing approvals (D89). Codex `develop`:
  `-c sandbox_workspace_write.network_access=true` (local `codex sandbox` probe: HTTPS works; writes
  outside the workspace and `.git` still refused). Neon, both profiles: the session-only
  `--settings {"permissions":{"allow":["read_url(*)"]}}`, which agy documents as opening its sandbox's
  outbound network and which lets Neon read web pages headless (accepted by agy without a model call;
  live effect to be confirmed). The agy driver allow-lists `--settings`; both drivers' environment
  notes state the network each profile has.
- **No automatic approval reviewer** (D90); requirement reporting and resolution unchanged.
- **Change tracking in additional directories**, with the workspace's evidence and attribution rules,
  per directory (`workspace_changes.additional_dirs`): Git-limited snapshots inside repositories,
  metadata only (no file contents) outside Git. The orchestration system's own folders count as
  reserved infrastructure wherever they are (D92).
- **Directory synchronisation:** `continue` and `retry` add directories that Claude's settings
  authorise since the task began (announced; recorded as `inherit_dirs`); `retry --add-dir`; the skill
  passes a directory granted to one agent to the others (D91).
- **Charter v7:** each harness decides for itself whether to use its native subagents and chooses
  their models and efforts; optional; cross-harness participation still needs the user (D93).
  Governance consistency review recorded (governance.md §7.5).
- **Result schema** `xagent.result/6`; xagent 0.7.0 (D94).
- **Docs:** governance.md §2.4 lists what still differs between the agents, by origin; architecture,
  references and the three-agent pilot proposal (test plan T5).

## 0.6.0 (continued): Codex Stage 3 live tests (2026-12-17, branch `codex-integration`)

9 live Codex calls (of 11 authorised), 0 Neon calls; details in
[docs/test-reports/2026-12-17-codex-stage-3.md](docs/test-reports/2026-12-17-codex-stage-3.md).
Decisions D84–D88. The version stays 0.6.0 (not yet merged).

- **Usage on resumed Codex threads** is cumulative in `codex exec`; the driver now reports it as
  conversation usage and the runner subtracts the previous run's totals (D84).
- **Subagents' tokens** are not in a Codex run's usage; the subagent warning says so (D85).
- **Codex timeout** without a grace period: `codex exec` has no timeout of its own (D86).
- **Usage after a run that recorded none** (for example a timeout) carries a warning naming that run (D87).
- **Docs:** Codex reference and skill status updated with the live findings; the driver's SOURCE and
  ASSUMED marks reviewed.
- **Tests:** 305 offline tests.

## 0.6.0: Codex Stage 2, the Codex driver (2026-12-17, branch `codex-integration`)

Applies the user's Codex Stage 2 instructions. Decisions D71–D83. Offline only: no live Codex or Neon
call was made; live validation is Stage 3, after review. `main` is unchanged.

- **Driver contract (refactor, no behaviour change for Neon):** drivers turn their CLI's output into a
  normalised `AgentReport`; the runner is agent-neutral. agy's transcript reading moved to
  `drivers/agy_transcript.py`. Neon differential check: 42 fake-agy scenarios identical.
- **Generic capabilities:** output recorded as it arrives (`stdout.raw`, `stderr.txt`,
  `stdout.times.jsonl`), kept after timeouts, interruptions and a stopped adapter; Ctrl+C or Ctrl+Break
  gives exit 130 (`interrupted`); a start notice on stderr; `show --part stdout-times`; registry
  `environment` and `environment_remove` (values never recorded); `%VAR%` in executables; prompts on
  stdin; `Driver.preflight`; `Driver.error_line`.
- **Reasoning effort:** registry `efforts` and `default_effort`, `run --effort`; refused, never
  replaced, when the model does not allow it; inherited and re-checked by `continue` and `retry`.
  Field `effort` in results (schema `xagent.result/5`), invocation records, dry runs and the run index.
- **Codex driver** (`drivers/codex.py`, `drivers/codex_events.py`) and registry entry `codex`: the
  trusted `codex.exe` with an isolated `CODEX_HOME` and without API-key variables; ChatGPT sign-in
  checked before each run (`forced_login_method` evaluated and not used: it deletes the sign-in on a
  mismatch); `codex exec --json --strict-config`, prompt on stdin, `resume` after every option;
  sandbox profiles without network; stream reading for status, final message, per-run usage, declined
  actions (kept visible after success), refused writes, failed file changes, MCP refusals, model
  reroutes, subagents (ids, parents, states, arrival times; model, effort, usage marked unavailable),
  web searches and the to-do list. `.codex` reserved as agent configuration.
- **Skill:** agent-neutral wording, Codex listed as offline-validated only, `--effort`, declined actions
  after success; `reference/agents/codex.md`; `reference/adapter.md` for 0.6.0. The charter is
  unchanged.
- **Tests:** 303 offline tests (220 before), with `tests/fakes/fake_codex.py`.

## 0.5.0: Phase 3, the delegation skill (2026-12-16, branch `phase-3`)

Applies the user's Phase 3 instructions (governance, data, accountability, consistency checking,
natural-language delegation, coordination). Decisions D49–D67. Accepted by the user on 2026-12-16
as the stable pilot baseline for Phase 4 (D68–D70: governance refinement approach, production
deployment requirements, baseline).

- **Skill:** `SKILL.md` with explicit-only activation, the governance summary, adapter use, procedure,
  automatic resolution and resumption by exit code, consistency review, shared workspace and Git, and
  the accountability report. `reference/`: patterns, brief template, adapter interface, governance
  rules, Neon's provider facts. Installed at project level in Agent-Lab with `tools/install.py`.
- **Charter v5:** Claude's organisational duties and delivery accountability; the orchestration
  system and agent deployment reserved, reassignable only by the user; provider-neutral data rule;
  common rules aligned with the global CLAUDE.md after the initial consistency review; plan before
  substantial changes; `[handover]` tag.
- **Charter v6:** work the brief assigns to someone else is not a limitation when the agent leaves it
  to them (end-to-end run). Recorded through the consistency review at 22:18 UTC.
- **Governance consistency check:** SHA-256 of the global CLAUDE.md, its `@` imports and the charter
  against the reviewed baseline before every `run`, `continue` and `retry`. Exit 12
  (`policy_review_required` or `policy_unavailable`). `policy status` shows diffs; `policy accept
  --review-note` records a review.
- **Data authorisations:** `data-auth grant/revoke/list/check`, scoped by path or category, provider
  and expiry, with the user's own words.
- **Records folder:** the pilot marker `xagent.pilot.json` makes every pilot command, `doctor` included,
  use `Agent-Lab/.runtime`.
- **Outcomes:** new `incomplete` (exit 13). `[handover]` items are reported apart from requirements and
  never affect the outcome.
- **Coordination:** `continue --purpose follow-up|requirement-resolved|permission-resolved`; `retry`
  (retryable failures only; refused after a repeated failure unless forced). Chain totals and
  coordination alerts (repeated failure or requirement, no progress, long chain, high usage), with
  thresholds in the registry.
- **Diagnostics:** the CLI version of each run is compared with the validated versions, with
  recommended targeted checks. Per-file attribution basis (`tool_call` or `self_report`); read-only
  commands are no evidence.
- **Prompt handling:** the `develop` profile passes `--disable-slash-commands` again (agy expanded a
  `/plan` line in the middle of a brief, live P3-L1); `read-only` runs warn about lines starting with
  `/`; a prompt starting with `!` is guarded like `/`. The Environment section of `read-only` runs says
  that agy's plan mode refuses every terminal command (live P3-L2).
- **After the end-to-end run:** the permission heuristic needs a past tense ("was rejected"), so a
  description of validation code ("invalid values are rejected") is no longer read as a refused
  action. The skill's consistency review changes the skill's source and reinstalls it, never an
  installed copy. The fake agy has a dependency scenario (`toml_export`) for the mechanics test.
- **Permissions:** the skill says that its own permission for the adapter ends with the turn that
  loaded it, and that a refusal in a later turn is reported (the settings rule is required).
- Result schema `xagent.result/4`. 220 offline tests (159 before).

## 0.4.0: governance revision (2026-12-16, branch `governance`)

Applies the user's governance principles of 2026-12-16 (`docs/governance.md`, decisions D41–D48).

- **Charter v4:** roles (Claude's duties are organisational and give no technical superiority; the
  agent's role is set in the brief; it uses its own judgement, tools and subagents); common rules that
  bind every agent, Claude included ("where Claude would need the user's approval, report a
  requirement"); the reservation limited to the development environment's infrastructure, with a
  project's own deliverables (backend, databases, infrastructure code, CI pipelines, containers) named
  as open to every agent; the user may assign a reserved task in the brief; the research-data rule in
  the user's wording; deliberately deferred actions go under Requirements, not Limitations.
- **Detection:** reserved infrastructure is reported by category (agent configuration, Git
  configuration, dependencies, development environment, shared tooling). `.github/` is no longer
  flagged. Project manifests (`pyproject.toml`, `package.json`, `setup.py`, `setup.cfg`) changed by the
  agent give a warning to check their dependency sections instead of a governance limitation.
- **Environment section:** lists the project's instruction files (`CLAUDE.md`, `.claude/CLAUDE.md`,
  `AGENTS.md`, `GEMINI.md`). agy's notes are labelled as limits of the CLI, not rules of the user, and
  say that Claude can do a blocked step; the rule against circumventing them moved to the charter.
- No change to access profiles, flags, the result schema (`xagent.result/3`) or the command line.
- 159 offline tests (150 before).

## 0.3.0: Phase 2 live tests (2026-12-16, branch `phase-2`)

Changes driven by 13 live calls to Neon (agy 1.5.32); details in
`docs/test-reports/2026-12-16-phase-2.md`.

- **Plan mode fixed:** `--disable-slash-commands` removed; it made `--mode plan` ineffective. A brief
  starting with `/` gets a guard line instead.
- **Soft denials:** a turn that agy ends without a reply after an auto-denial now gives `needs_input`
  (exit 11) with a blocking requirement (section `agent CLI`) naming the denied action. agy's
  `denied_actions` field and its stderr notice are recognised; overlapping heuristic matches count once.
- **Proactive parity:** the Environment section names the base interpreter by path and states the
  agent's own limits (driver hook `environment_notes`; for agy's sandbox: no network, no other profile
  files, no Git writes, no `py` launcher; a refusal ends the turn). Charter v3: do not attempt an action
  you expect to be refused; report a requirement and pause instead.
- **Attribution:** evidence is the path and command arguments of state-changing tool calls; file text,
  tool output, tool summaries and read-only tools are not evidence.
- **Tool errors** without a sign of denial are counted in `transcript.tool_errors`, not reported as
  limitations.
- **Usage:** `usage` is the run's own (continuations subtract the conversation's previous totals);
  `conversation_usage` and `timing.agent_s_scope` added. Result schema `xagent.result/3`.
- **Errors:** "not recognized as a known model" → suspected cause `model`; `DEADLINE_EXCEEDED` →
  `timeout`. A failed run no longer repeats stderr in its warnings or warns about a missing transcript
  when no conversation was started.
- **Processes:** agy's self-updater (`--bg-updater`) is left running at cleanup; leftover processes
  record their command line.
- The fake agy writes the observed transcript format and cumulative usage. 150 offline tests (126 before).
- Live-test tooling: `tests/live/` (setup scripts, summariser, the 13 briefs).

## 0.2.0: Phase 1.5 (2026-12-16, branch `phase-1.5-refactor`)

- **Structure:** `xagent.py` is now a thin entry script; the code is in the `xagent_lib` package
  (common, drivers, config, process, diagnostics, governance, workspace, storage, runner, cli). The CLI
  and its behaviour were preserved; the split was mechanical. No bytecode is written into the skill folder.
- **Requirements (charter v2):** Status and Requirements sections; `[blocking]`, `[quality]`,
  `[optional]`; pause before an inferior workaround. New outcome `needs_input` (exit 11) and
  `outcome_reasons`. Result schema `xagent.result/2`: `task_status`, `requirements` and
  `outcome_reasons` replace `infrastructure_requests`.
- **Workspace parity:** Claude's `additionalDirectories` passed to the agent (`--no-inherit-dirs` to
  switch off); an Environment section in the first prompt; `continue --add-dir`.
- **Attribution:** governance findings only for changes with evidence of the agent's action (or when
  the transcript is unavailable); concurrent changes reported as unattributed. Files committed during
  a run are now included.
- **Processes:** `leftover_processes` records what the job ended when the agent CLI finished.
- **Review fixes:** kill failures, `doctor` with an unknown agent, unreadable index lines,
  non-environment `env/` folders, a non-UTF-8 charter and a compacted transcript are now reported.
- 126 offline tests (82 before).

## 0.1.0: Phase 1 (2026-12-16, branch `phase-1`)

- Invocation Adapter `xagent.py` with the commands run, continue, show, list, agents and doctor:
  - direct process start with no shell;
  - explicit UTF-8;
  - argv or file transport for the prompt;
  - layered timeouts, with a Windows Job Object so the whole process tree is ended;
  - run records and an index;
  - limitation detection from `agy`'s transcript, its JSON, stderr, the agent's own report, phrase
    heuristics and Git snapshots of the workspace.
- Agent registry with Neon (`gemini-4-neon-high` by default; `develop` and `read-only` access profiles).
- Operating charter v1: governance rules and a fixed reply format.
- 82 offline tests with a fake `agy`.
- Documentation: architecture, decision log, interface, test plan, Phase 1 test report.
