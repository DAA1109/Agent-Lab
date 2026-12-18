# Harness observations: DCGG-Monitor interface concepts, round 3 (xagent 0.10.0)

Date: 2026-12-18. The third collaborative development round in `%USERPROFILE%\DCGG-Projects\DCGG-Monitor`
(branch `interface-concepts`, from round 2's `1fc9d89`). Authorisation: the user's round 3
instruction, which asked Claude, Astra and Neon each to develop an independent interface proposal
(Concepts C, A and N), kept the harness, governance, token accounting and permissions unchanged, and
approved **6 Codex and 6 Neon calls for this round** "as ceilings, not targets". Nothing below came
from a dedicated validation call. Evidence labels: **measured** (from the run records or run here),
**inferred**, **unverified**. The harness was not changed.

The Monitor's own results are recorded in that repository (`docs/validation/interface-concepts/`).
Round 2's observations: [2026-12-18-monitor-round2.md](2026-12-18-monitor-round2.md).

## 1. Runs

Each agent worked in one conversation across three turns: an independent first proposal, a
cross-review of the other two proposals with fixes and refinement, and a final turn answering the
critiques of its own proposal. Neon had one more call to fix two regressions found in integration.
The two agents ran in parallel in each turn, in separate concept folders (`app/concepts/a/`,
`app/concepts/n/`); Claude worked on its own concept (`app/concepts/c/`) in the same working tree.

| Run | Agent, turn | Exit | Wall time | Threshold tokens (run) | Conversation after the run | Renders |
|---|---|---|---|---|---|---|
| `20261218-192116-codex-2daa` | Astra, 1 | 10 | 839 s | 139,399 | 139,399 | 48 |
| `20261218-192116-neon-de8f` | Neon, 1 | 10 | 791 s | 305,216 | 305,216 | 22 |
| `20261218-195353-codex-9b27` | Astra, 2 | 10 | 553 s | 124,803 | 264,202 | 90 |
| `20261218-195353-neon-bed4` | Neon, 2 | 10 | 490 s | 356,844 | 662,060 | 14 |
| `20261218-201610-codex-9ec4` | Astra, 3 | 10 | 780 s | 147,329 | 411,531 | 92 |
| `20261218-201610-neon-f2f0` | Neon, 3 | 10 | 558 s | 441,793 | **1,103,853** | 11 |
| `20261218-202854-neon-9fec` | Neon, fix | 10 | 295 s | 436,037 | **1,539,890** | 12 |

Models: gpt-6.3-astra at effort xhigh, Codex CLI 0.178.0 (validated); gemini-4-neon-high, agy 1.6.0
(registry: unvalidated). Access develop, render broker on, `--timeout` 4800 (fix: 2400). Every exit 10
was success with self-reported limitations (chiefly: the agent cannot start Edge itself and leaves the
authoritative layout and performance measurements to Claude, as briefed). Policy consistent
throughout (charter v8). No denied actions in any record, no leftover processes, no native subagents.

**Round call budget** (6 and 6): used **Codex 3, Neon 4**; remaining 3 and 2.

## 2. H3: usage accounting and the review gate

- **Measured, exercised for the first time in a real task.** Neon's conversation crossed the
  1,000,000 review alert during its third turn (1,103,853). The result carried the `usage_review`
  coordination alert. The next `continue` (the fix) was made with `--usage-review`, Claude's written
  assessment; the gate recorded tier `review` and the text, and the call ran. No approval was needed
  (below 2,000,000).
- **Measured, new.** Neon's uncached input grows with the conversation and dominates its threshold
  tokens: 222,160, 311,394, 388,490 and 425,637 uncached input in its four calls, against 83,056,
  45,450, 53,303 and **10,400** output. The fix call wrote little but still cost 436,037 threshold
  tokens. Cache reads were 5.0–6.6 million per call. **Inferred:** agy re-sends most of the
  conversation's history as uncached input on every turn, so a Neon conversation reaches the review
  alert after about three substantial calls almost regardless of the work done in them.
- **Measured.** Codex's threshold tokens stayed between 125,000 and 150,000 per call (uncached input
  about 110,000–125,000; cached input 3.6–8.5 million per call; output 17,000–30,000). Its whole
  conversation reached 411,531 threshold tokens against 19,027,915 total tokens (cached included).
- **Measured.** Semantics unchanged under agy 1.6.0: `input_tokens` excludes `cache_read_tokens`;
  `total_tokens` = input + output; thinking ≤ output. Codex: `input_tokens` includes
  `cached_input_tokens`; reasoning within output.
- **Assessment.** The metric works as intended for Codex. For Neon it measures conversation length
  more than work, because of how agy reports re-sent context. Worth considering when the default
  thresholds are revisited (section 8, R3-2).

## 3. H5: change attribution during concurrent development

| Run | `agent` | Concurrent changes by others | Correct? |
|---|---|---|---|
| Astra 1 | its 4 concept files | Claude's edit to `app/docs/CONCEPT-INTERFACE.md`: `unattributed` | Yes |
| Neon 2 | its 4 concept files | Claude's new `tools/concept_sheet.py`: `unattributed` | Yes |
| Astra 3, Neon 3 | each its own 4 files | Claude's two Concept C files and the other agent's files: `possible` | Yes, with folder-level over-inclusion (R1-1) |
| Neon fix | `n/concept.css` | none | Yes |

- **Measured.** No false `agent` attribution in any of the seven records. Each built page
  (`DCGG-LP-A.html`, `DCGG-LP-N.html`) appears as `possible` (written by the agent's build command,
  not by a file tool), which is correct.
- **Measured.** In turn 3 both records list the other run under `concurrent_runs` with
  `ambiguous_paths`, as in round 2. Claude edited Concept C's files while both agents ran; these
  appear as `possible` in both records, because both agents ran commands naming the `app` folder
  (`build.py`). This is the known over-inclusion R1-1, harmless here.
- **Measured (agy 1.6.0).** Tool calls paired with results by order 157 times, as a single call 40
  times and by path 5 times over the four Neon runs; still no explicit call identifiers (D100). The
  file edits match the files changed in every run.

## 4. Render broker (H6)

- **Measured.** 289 renders in seven runs (Astra 230, Neon 59), 0 failed, refused or cancelled; every
  spool removed.
- **Measured, recurring.** The heartbeat warning of R2-1 (`[WinError 5] Access is denied` replacing
  `broker.json`) appeared 4 times: Astra turn 2 (twice), Astra turn 3, Neon turn 2. Every render still
  succeeded. Now seen with both agents.
- **Measured.** Both agents used the broker for their own measurement probes (layout sweeps with
  11,214 state checks, contrast sampling, element sizes), as well as for screenshots.
- **Measured, a limit of the method.** Each render loads a fresh page, so a fault that builds up
  within one running page cannot be seen through the broker. Neon's turn 3 introduced such a fault (a
  canvas that grew by 3 px on every repaint at 1920 × 1080: 418 layout shifts). Neon's own broker
  renders could not show it. Claude's `layout_check.py`, which drives one page through the whole
  demo, found it. **Inferred:** this is the right division of work (the broker for looking, Claude's
  tools for authoritative checks), but agents should be told that cumulative behaviour needs Claude's
  run-time checks (R3-3).
- **Measured.** The `/favicon.ico` 404 (R1-3) appeared again in both agents' reports.

## 5. H1: requirement timing

- **Measured.** Neon's first turn raised one optional requirement tagged `future` (recorded with
  `timing: future`, `timing_basis: tag`). Neon's timing-tag compliance is now **confirmed for one real
  requirement**, as Codex's was in round 2. All other items in the seven records were handovers
  (integrate, measure, commit), recorded as `current` by default.

## 6. Operational permissions

- **Measured, new.** In turn 1 Astra tried to delete its own temporary review files
  (`app/concepts/a/.review/`, 17 files it had created in its folder). The command was rejected before
  execution by the Codex CLI's automatic approval review ("client approval request failed"); the run
  record shows no `denied_actions` entry, and the refusal is known from Astra's report. Claude moved
  the files out of the repository. **Assessment:** an ordinary operation that Claude may perform
  (deleting files the agent itself created inside its own folder) was refused by the provider's
  approval layer, not by any of the user's rules. This is an operational difference to review under
  the permission-parity principle (R3-1). No workaround was attempted by the agent.
- **Measured.** Neither agent could start Edge directly; both used the broker, as designed. Both asked
  Claude to run `layout_check.py` and `perf.py`, as briefed.

## 7. agy 1.6.0 compatibility

- **Measured (four more real develop runs).** Envelope, transcript, usage and sandbox records parsed as
  before. Briefs containing non-ASCII text (`×`, `—`, `·`), backslash paths, backticks and quotation
  marks reached Neon intact (its replies quote them exactly): partial evidence for prompt fidelity.
  Leading `/`, `@` or `!` lines were not exercised.
- **Measured, recurring.** The fix run again left one transcript step `RUNNING` (a background terminal
  task, recorded as `step_incomplete`; command outcome `unknown`; no leftover process). Same as R2-2.
- The registry still reports 1.6.0 as `unvalidated` (R1-4).

## 8. Maintenance notes (no change made)

| # | Note | Severity | Suggested direction |
|---|---|---|---|
| R3-1 | Codex's approval layer refused deleting files the agent created in its own folder ("client approval request failed") | Medium: a parity difference with Claude | Review the Codex approval and sandbox configuration for develop runs, so that ordinary in-workspace file removal is allowed as it is for Claude |
| R3-2 | Neon's threshold tokens grow by ~400,000 per follow-up regardless of output, because agy reports re-sent history as uncached input | Low; the gate worked | When the default thresholds are revisited, consider a per-agent alert, or an alert on the growth per call, for agy conversations |
| R3-3 | The broker cannot reveal faults that accumulate within one running page | Low | Mention in the charter or briefs that run-time behaviour over time is checked by Claude, and that agents should reason about repaint and resize feedback |
| R2-1 | Broker heartbeat `Access is denied` (4 times this round, both agents) | Low; renders unaffected | As in round 2: retry the replace briefly before warning |
| R2-2 | agy background task left `RUNNING` (again in the fix run) | Low; reported correctly | As in round 2 |
| R1-1 | H5 folder-level `possible` over-inclusion | Low | As in round 1 |
| R1-3 | Missing `/favicon.ico` noise | Cosmetic | As in round 1 |
| R1-4 | agy 1.6.0 unvalidated in the registry | Decision for the user | Four more clean develop runs this round |
