# Phase 1 of the DCGG transition: native subagents, agy 1.6.1 and live record observation

Date: 2026-12-19.

**Scope.** Phase 1 of the five-phase DCGG transition plan: a real architectural consultation on the
DCGG-Monitor's observability of all three agent ecosystems. The Monitor-side findings and the recommended
architecture are recorded in the DCGG-Monitor repository, `docs/observability/README.md` (branch
`live-monitor`, commit `44ae71c`). This report covers the harness side:

- the runs;
- native subagent accounting and its independent reconciliation;
- background exit handling;
- process cleanup;
- agy 1.6.1 against the registry's compatibility checks;
- harness observations;
- a correction to the Phase 1 plan.

**Authorisation** (the user's Phase 1 instruction):

- "up to two xagent calls each to Astra and Neon, using the normal usage thresholds", approved models and
  efforts, read-only access, background execution;
- two native subagents explicitly requested from each provider in the initial consultation, and Claude
  exercising its own;
- a temporary read-only live observer;
- "a short same-conversation continuation for each external provider", verifying that completed subagents
  are not counted again;
- "If agy 1.6.1 meets the existing validation criteria, including the native subagent accounting checks,
  I am happy to accept it as validated. Document the evidence and defer any registry modification to the
  maintenance phase."

**What was not changed:** the harness, the installed skill (xagent 0.11.0, charter v8), user-level
configuration and the Monitor implementation. There was no merge, push, deployment or release.

**Evidence labels:** **live** (observed while it happened), **retro** (read from records afterwards),
**inferred**, **unverified**.

## 1. Runs

All four runs were read-only, in the background (`--background`), labelled `p1-observability`, in
`DCGG-Monitor` with Agent-Lab and the dossier folder as additional directories.

| Run | Agent, purpose | Model, effort | Semantic exit (process) | Wall time | Threshold tokens, own run | Subagents in the run | Conversation, combined |
|---|---|---|---|---|---|---|---|
| `20261219-180952-codex-3033` | Astra, consultation | gpt-6.3-astra, xhigh | 10 (0) | 506.8 s | 113,967 (97,344 uncached + 16,623 output; 3,574,054 cached; 54 requests) | Bacon 60,923 (29 requests), Tesla 67,180 (14); both gpt-6.3-astra xhigh | 242,070 |
| `20261219-180952-neon-3173` | Neon, consultation | gemini-4-neon-high | 10 (0) | 444.4 s | 174,355 (153,585 + 20,770; 907,926 cached; 11 requests) | Evidence Analyst 208,780 (10), Monitor Architect 227,132 (9); type research, gemini-4-neon-high | 610,267 |
| `20261219-182142-codex-8384` | Astra, follow-up | gpt-6.3-astra, xhigh | 10 (0) | 44.3 s | 7,332 (6,066 + 1,266; 1 request) | none new (0) | 249,402 (121,299 own + 128,103 subagents) |
| `20261219-182142-neon-0e3f` | Neon, follow-up | gemini-4-neon-high | 10 (0) | 54.4 s | 18,180 (13,128 + 5,052; 1 request) | none new (0) | 628,447 (192,535 own + 435,912 subagents) |

- All four authorised calls were used.
- Both conversations stayed below the review tier (1,000,000 threshold tokens); no usage note was needed.
- No coordination alerts were raised, and no run changed any workspace file (`changed_count` 0).
- **Exit 10, all four:** self-reported limitations only.
  - Astra: a subagent could not open Codex's WAL-mode `state_5.sqlite` inside the read-only sandbox.
  - Neon: plan mode had no terminal, and by the brief's data rule it did not inspect raw records.
  - In the follow-ups, both relied on Claude's measurements.
- **Cache (H3 diagnostics):** Codex hit rates of 97.4% and 94.3%. Neon 85.5% in the first run, with
  2 low-cache requests: the conversation's first request (cold) and the next one, which recovered at once.
  Neon's follow-up hit rate was 92.1%. An observation only; no cause is attributed.

**Claude's own native subagents**, both started in the background during the same window:

- claude-code-guide (claude-haiku-5-5, 87,979 tokens): hooks and telemetry documentation;
- Explore (claude-opus-5-5, 88,686 tokens): a map of the Monitor's code.

## 2. Native subagent accounting

- **Discovery (retro and live):** xagent's readers found both subagents of each conversation, with
  `status: complete` and `lower_bound: false`.
  - Codex: reader `codex-threads/1`.
  - agy: reader `agy-children/1`, `children_in_provider_totals: false`. Neither CLI counts its subagents in its
    own totals, as before.
- **Independent reconciliation (retro):** two scripts written for Phase 1 recounted every figure from the
  CLIs' own records. They are kept in DCGG-Monitor `docs/observability/probes/`.
  - Codex: only `token_usage_record` lines, one per response id, filtered by thread.
  - agy: token fields of each PLANNER_RESPONSE step, once per step index.
  - The parents' per-request sums equal the CLI-reported run totals, and the children's sums equal xagent's
    subagent figures: **exact agreement for all four runs and all four subagents.**
- **No double counting in the continuations (retro):**
  - Both follow-ups report subagent usage of 0 for the run, while the conversation keeps the earlier
    subagent totals (128,103 Codex; 435,912 Neon).
  - The combined conversation figures equal own + subagents (121,299 + 128,103 = 249,402;
    192,535 + 435,912 = 628,447). The recount confirmed that no new child requests occurred.
- **Spontaneous native subagent delegation: untested.** Every subagent in Phase 1 was explicitly requested.

## 3. Background exit handling and process cleanup

- **D141 (live):** all four runs had semantic exit 10 and process exit 0. Claude Code's task notifications
  therefore labelled them "completed", not "failed", and each result's `process_exit.note` said to act on the
  semantic code. Working as designed.
- **Process cleanup (live,** the observer's process listing every 2 s**):**
  - 37 processes started during the window and all 37 ended. They were mostly short codex.exe command
    runners, plus agy.exe (two runs, and the auto-updater, which ran for 2.4 s) and Python.
  - `leftover_processes` was empty in every result.
  - The pre-existing Codex app-server daemon processes and the user's own processes were untouched.

## 4. agy 1.6.1 against the registry's compatibility checks

**Evidence base:**

- 19 Neon runs on agy 1.6.x: 10 on 1.6.0 and 9 on 1.6.1, including Phase 1's two runs;
- comparison with the 15 conversations recorded on 1.5.32.

| # | Check (registry `compatibility_checks`) | Result on 1.6.1 | Evidence |
|---|---|---|---|
| 1 | Prompt fidelity: quotes, backslashes, leading `/`, `@` and `!` lines, non-ASCII | **Partly exercised** | All 9 prompts sent on 1.6.1 appear verbatim in `transcript_full.jsonl`, with quotes, backslashes (up to 31) and non-ASCII (× – … · → ’ § —). **No 1.6.x prompt contained a line starting with `/`, `@` or `!`**, not even indented, so that part was not exercised. (`transcript.jsonl` truncates long inputs, for example 4,121 of 21,812 characters; `transcript_full.jsonl` is complete) |
| 2 | JSON envelope | **Pass** | Same keys as 1.5.32. `denied_actions` appears only when there are denials, as on 1.5.32 (1 of 13 runs there) |
| 3 | Transcript location, step format, tool calls | **Pass** | Same location and keys. Tool-call arguments are JSON objects in every version (373 calls on 1.5.32, 590 on 1.6.0, 499 on 1.6.1). Pairing works; the `ambiguous` pairings (51 of 424) occur only in two round 5 conversations with mixed-outcome parallel calls, which is conservative by design, not a format change |
| 4 | Soft denial | **Not exercised** | No agy denial (`denied_actions`) in any 1.6.x run. The two 1.6.0 runs with permission limitations (H7 tests N1/N2, 2026-12-18) were Windows sandbox refusals found heuristically in the reply text; their envelopes had no `denied_actions` |
| 5 | Access profiles | **Pass** | Plan mode stayed read-only (Phase 1: no workspace change). Develop runs on 1.6.1 (round 5) ran commands, tests and edits under the sandbox |
| 6 | Slash-command expansion | **Partly exercised** | Develop runs with `--disable-slash-commands` ran in auto mode; read-only runs without it stayed in plan mode. No brief contained a `/plan` line, so non-expansion was not exercised |
| — | Native subagent accounting | **Pass** | Section 2: discovery complete, children outside the CLI's totals as on 1.5.32, the child back-link (`sender=`) unchanged, exact reconciliation, no recount in continuations |

**Conclusion.**

- agy 1.6.1 passes every check that 1.6.x activity exercised, including the native subagent accounting
  checks. No incompatibility was found.
- It does **not yet meet all the existing criteria**. Three parts are unexercised: leading `/`, `@` and `!`
  lines (check 1), `/plan` non-expansion (check 6) and the soft denial (check 4).
- An earlier working note of mine counted checks 1 and 6 as passed. Re-checking the prompts for this report
  showed that their special-line parts were never exercised, so they are reported here as partly exercised.
- The decision is the user's (see the final report): accept 1.6.1 now with these three parts recorded as
  unexercised, or close them during the maintenance phase. Checks 1 and 6 could share one short brief; the
  soft denial needs an action that agy auto-denies.
- Per the user's instruction, the registry (`validated_cli_versions` and the subagent reader's
  `validated_cli_versions`, still `1.5.32`) is unchanged; that modification is deferred to the maintenance
  phase.

## 5. Harness observations

- **H1, requirement timing:** both agents tagged every requirement with importance and timing. That is
  10 requirements, all `future`:
  - Astra: blocking 2, quality 2, optional 2;
  - Neon: quality 1, optional 3.
  - Neon also listed a handover.
  - No untagged blocking item; no timing warning.
- **H3, accounting under agy 1.6.1:** consistent (section 2). The thinking tokens stayed within the output
  figures (run level: 8,216 of 20,770; 3,024 of 5,052).
- **H5, attribution:** not exercised (read-only runs, no changes). The two runs in each pair overlapped in
  time; nothing changed.
- **Native subagent observability:** all six provider × role combinations (main agent and subagent for
  Claude Code, Codex and agy) were observed live by a read-only observer. Details and latencies are in the
  Monitor document, §3.
  - In brief: Claude and Codex discovery and completion within about 1 s. agy discovery about 3 s after start
    and children within 0.1 s, with completion lines per conversation in agy's per-invocation log.
  - xagent learns a *new* agy conversation's id only at the end of the run: 7 min 22 s after it was natively
    discoverable.
- **A general-purpose option, not needed now:** xagent starts `agy.exe` directly, and agy's log names that
  process's id in an early line (31492 in run 1; live).
  - Recording the CLI's process id in `invocation.json` would let any reader join a run to its agy
    conversation within about 3 s.
  - It would also serve crash forensics and leftover-process checks.
  - Not proposed for implementation now; see the Monitor document, §8.

## 6. Correction to the Phase 1 plan

The plan, and the dossier given to the consultants, said that an xagent run's label could be recovered
early from `invocation.json`'s `argv`. That is wrong:

- `argv` is the **agent CLI's** command line, not xagent's, and contains no label.
- The label appears only in `result.json` at the end.
- For a continuation, `argv` does contain the conversation id (`resume <thread>` for Codex,
  `--conversation <id>` for agy).

Neon pointed this out in its first reply and it was confirmed. The corrected dossier is in DCGG-Monitor
`docs/observability/phase1-dossier.md`.

## 7. Records

- Run records: `.runtime/runs/2026-12-19/<run>/` (unchanged; not in Git).
- Sanitised fixtures, the observer and the recount scripts: DCGG-Monitor `docs/observability/`. Raw session
  records were not committed anywhere.
- Claude Code's automatic extension update (2.1.348 → 2.1.352, 2026-12-18) was recorded in
  `C:\Research\Main PC\machine-notes.md` under the standing documentation authorisation.
