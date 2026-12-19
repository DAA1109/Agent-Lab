# Harness observations: DCGG-Monitor interface worldbuilding, round 4 (xagent 0.10.0)

Date: 2026-12-19. The fourth collaborative development round in `%USERPROFILE%\DCGG-Projects\DCGG-Monitor`
(branch `interface-worldbuilding`, from round 3's `f4af4c2`). Authorisation: the user's round 4
instruction, which asked Claude, Astra and Neon each to develop an independent proposal on Lantern
Reef's layout (Concepts C4, A4 and N4), kept the harness, governance, permissions and the H3
accounting method unchanged, allowed **up to 8 Codex and 8 Neon calls** ("ceilings, not targets"),
and set temporary thresholds for the round: **1,500,000 threshold tokens for the review gate and
3,000,000 for the user approval gate**. Nothing below came from a dedicated validation call. Evidence
labels: **measured** (from the run records or run here), **inferred**, **unverified**. The harness
was not changed.

The Monitor's own results are recorded in that repository (`docs/validation/interface-worldbuilding/`).
Round 3's observations: [2026-12-18-monitor-round3.md](2026-12-18-monitor-round3.md).

## 1. Runs

Each agent worked in one conversation across four turns: an independent first proposal, an
individual refinement after Claude's integration checks, a cross-review of the other two proposals
(asked to change no files), and a final turn answering the critiques of its own proposal. The two
agents ran in parallel in each turn, in separate concept folders (`app/concepts/a4/`,
`app/concepts/n4/`); Claude worked on its own concept (`app/concepts/c4/`) in the same working tree.

| Run | Agent, turn | Purpose | Exit | Wall time | Threshold tokens (run) | Conversation after the run | Renders |
|---|---|---|---|---|---|---|---|
| `20261218-230214-codex-ad4f` | Astra, 1 | initial | 11 | 1025 s | 183,729 | 183,729 | 56 (3 refused) |
| `20261218-230214-neon-ac70` | Neon, 1 | initial | 10 | 936 s | 361,121 | 361,121 | 19 (1 refused) |
| `20261218-233922-codex-9f6a` | Astra, 2 | requirement-resolved | 10 | 570 s | 139,492 | 323,221 | 30 |
| `20261218-233922-neon-6783` | Neon, 2 | follow-up | 10 | 475 s | 355,590 | 716,711 | 10 |
| `20261219-000144-codex-7226` | Astra, 3 (review) | follow-up | 10 | 226 s | 114,495 | 437,716 | 0 |
| `20261219-000144-neon-fe8f` | Neon, 3 (review) | follow-up | 10 | 175 s | 361,386 | 1,078,097 | 0 |
| `20261219-001326-codex-da64` | Astra, 4 | follow-up | 10 | 536 s | 107,487 | 545,203 | 50 |
| `20261219-001326-neon-5665` | Neon, 4 | follow-up | 10 | 619 s | 1,362,049 | **2,440,146** | 12 |

Models: gpt-6.3-astra at effort xhigh, Codex CLI 0.178.0 (validated); gemini-4-neon-high, agy 1.6.0
in turn 1 and **1.6.1** from turn 2 (registry: both unvalidated; section 7). Access develop, render
broker on, `--usage-alert 1500000 --usage-limit 3000000` on both `run`s (kept by every
continuation). Every exit 10 was success with self-reported limitations (chiefly: the broker's width
limit, and that the agent cannot start Edge itself and leaves the authoritative layout and
performance measurements to Claude, as briefed). Policy consistent throughout (charter v8). No
denied actions in any record, no leftover processes, no native subagents (both readers reported
`status: none`, so the combined figures equal the agents' own).

**Round call budget** (8 and 8): used **Codex 4, Neon 4**; no fix turns were needed after the final
validation.

## 2. H3: usage accounting and the round's temporary gates

- **Measured.** The task-specific thresholds worked as designed: passed on `run`, kept by all three
  continuations of each conversation, reported in the alert text (`--usage-alert`).
- **Measured, the review tier reached.** Neon's conversation passed 1,500,000 during its fourth turn
  (2,440,146). The result carried the `usage_review` coordination alert. No further Neon call was
  needed, so the gate was never exercised by a continuation in this round; the approval tier
  (3,000,000) was not reached. Codex's conversation stayed at 545,203.
- **Measured, new: one Neon call with four times the usual uncached input.** Neon's uncached input
  per call was 256,692, 305,967, 348,901 and then **1,300,392** (cached 6.0, 6.4, 3.4 and 9.7
  million; output 104,429, 49,623, 12,485 and 61,657). The fourth turn was not longer than the
  second: 75 transcript steps against 73, 19 commands against 15, 6 file edits against 7, 12 renders
  against 10. **Unverified:** the cause. Both the uncached and the cached input rose (total input
  11.0 million against 6.7 million), so the agent may have taken larger files or images into its
  context in that turn, or agy's cache may have missed; the transcript summary does not record what
  was read. Round 3's inference (R3-2: agy re-sends history as uncached input, about 350,000–
  430,000 per follow-up) explains the first three calls but not this one.
- **Measured.** Codex's threshold tokens fell from call to call (183,729, 139,492, 114,495, 107,487),
  with cached input 2.3–9.0 million per call. Its whole conversation reached 545,203 threshold tokens
  against 24.3 million processed tokens.
- **Assessment.** For Neon a single call can now move the conversation by 1.3 million threshold
  tokens, so a 1,000,000 default alert (or even 1,500,000) can be passed in one step. The gates still
  did their job (they gate the next continuation, not a running call); worth weighing when the
  default thresholds are revisited (R3-2, R4-2).

## 3. H5: change attribution during concurrent development

| Run | `agent` | Concurrent changes by others | Correct? |
|---|---|---|---|
| Astra 1, 2, 4 | its own concept files (3 of 4 in turn 1, with `concept.js` as `possible`: changed by a command rather than a file edit) | Claude's C4 files and Neon's N4 files: `other` (Astra's record) | Yes |
| Neon 1, 2, 4 | its own 4 concept files | Claude's C4 files and Astra's A4 files: `possible` (folder-level over-inclusion, R1-1) | Yes, with over-inclusion |
| Astra 3, Neon 3 | none | none | Yes (no files changed, as briefed) |

- **Measured.** No false `agent` attribution in any of the eight records. Built pages
  (`DCGG-LP-a4.html`, `DCGG-LP-n4.html`, `DCGG-LP-c4.html`) appear as `possible` or `other`, never
  `agent`, which is correct (written by a build command, not a file tool).
- **Measured.** `xagent changes` over the turn 4 pair gives A4's files as `ambiguous` (Astra
  `agent`, Neon `possible`), N4's as Neon `agent`, and C4's as Neon `possible` only (Claude's own
  changes leave no record). Neon's `possible` claims come from unit-test and build commands it ran in
  `app/`, which name the folder (R1-1). Harmless here.
- **Measured (agy 1.6.0 and 1.6.1).** Tool calls paired with results by order 121 times, as a single
  call 62 times and by path 14 times over the four Neon runs; still no explicit call identifiers
  (D100). The file edits match the files changed in every Neon run.

## 4. Render broker (H6)

- **Measured.** 177 render requests in eight runs (Astra 136, Neon 41): 173 succeeded, 0 failed,
  **4 refused** (Astra turn 1: 3; Neon turn 1: 1), 0 cancelled; every spool removed.
- **Measured, new: the broker's width limit (2048) is below the contract's widest size (2560 × 1440).**
  The round's contract (section 8) lists 2560 × 1440 among the 13 sizes. Both agents asked for it and
  were refused; Astra turned the refusal into a **current blocking requirement** ("Claude to supply a
  2560 × 1440 A4 capture"), which ended its first turn with exit 11. Claude captured every proposal
  at 2560 × 1440 with direct DevTools and continued the conversation with `--purpose
  requirement-resolved`. Neon worked round it with 2048-wide renders. Astra also had a request for an
  animation wait above the broker's 20-second limit refused. In every later turn both agents
  reported the width limit again as a limitation (R4-1).
- **Measured, recurring.** The heartbeat warning of R2-1 (`[WinError 5] Access is denied` replacing
  `broker.json`) appeared once (Astra turn 1). Every render still succeeded.
- **Measured.** Neon's turn 1 tried to run `tools/layout_check.py` in its sandbox; headless Edge could
  not open its DevTools port there, as expected. Both agents left the authoritative layout,
  long-run and performance checks to Claude, as briefed.
- **Measured, a method note.** Claude's integration checks added a **height sweep** (every window
  height from 590 to 1100 px in 1 px steps, at three widths), which found scrolling at in-between
  heights in all three proposals that the 13 fixed sizes had missed (for example N4 at 705–735 and
  765 px). All were fixed by their designers. **Inferred:** a sweep of this kind is cheap (one browser, no
  model calls) and belongs in the standard checks for responsive layouts (R4-3).

## 5. H1: requirement timing

- **Measured.** Astra's first turn raised one requirement tagged `blocking` and `current` (recorded
  with `timing_basis: tag`): the 2560 capture above. Correctly classified: it concerned the task
  assigned in that turn. No other requirements in the eight records; handovers (integrate, measure,
  commit) were recorded as such.

## 6. Operational permissions

- **Measured.** No denied actions, no approval refusals and no sandbox bypass requests in any record.
  Round 3's R3-1 (Codex refusing to delete files the agent had created) did not recur, but the records
  do not show whether a deletion was attempted, so it was not exercised in a verifiable way.
- **Measured.** The cross-review turn ran with develop access and the instruction to change nothing;
  both agents changed nothing (empty `agent` and `possible` lists).

## 7. agy 1.6.0 → 1.6.1

- **Measured.** agy updated itself from 1.6.0 to 1.6.1 between Neon's first and second turns (turn 1
  record: 1.6.0; turns 2–4: 1.6.1). Recorded in machine-notes (documentation only, under the user's
  standing authorisation). The adapter's version warning named 1.6.1 as unvalidated in every later
  record, as designed.
- **Measured (three real develop runs under 1.6.1).** Envelope, transcript, usage, sandbox and
  attribution records parsed as before. Briefs containing non-ASCII text (`×` in window sizes),
  backticks and quotation marks reached Neon intact (its replies quote them exactly). Leading `/`,
  `@` or `!` lines were not exercised.
- **Measured, recurring.** Neon's turn 1 (agy 1.6.0) left one transcript step `RUNNING` (recorded as
  `step_incomplete`; no leftover process). Same as R2-2; not seen under 1.6.1 in this round.

## 8. Maintenance notes (no change made)

| # | Note | Severity | Suggested direction |
|---|---|---|---|
| R4-1 | The render broker's width limit (2048 px) is below the widest size in the Monitor's contract (2560 × 1440); it cost Astra one turn ending (exit 11) and both agents reported it every turn | Medium for visual work | Raise the limit to at least 2560 (the size the project tests), or let the brief say that Claude supplies captures above 2048 |
| R4-2 | A single Neon call added 1.3 million threshold tokens (4× its previous calls), cause unverified | Low; the gates worked | When the default thresholds are revisited, consider the per-call growth as well as the conversation total; if it recurs, record which files and images the agent read |
| R4-3 | Height sweeps found in-between overflows that fixed sizes missed | Low | Add a height sweep to the Monitor's standard layout tools (`tools/`), a project change for a later round |
| R3-2 | Neon's threshold tokens grow by ~350,000 per follow-up regardless of output | Low | As in round 3 |
| R3-3 | The broker cannot reveal faults that accumulate within one running page | Low | As in round 3; this round's long-run checks were again Claude's |
| R2-1 | Broker heartbeat `Access is denied` (once this round) | Low; renders unaffected | As in round 2 |
| R2-2 | agy step left `RUNNING` (once, under 1.6.0) | Low; reported correctly | As in round 2 |
| R1-1 | H5 folder-level `possible` over-inclusion | Low | As in round 1 |
| R1-4 | agy 1.6.0 and 1.6.1 unvalidated in the registry | Decision for the user | Three more clean develop runs under 1.6.1 this round |
