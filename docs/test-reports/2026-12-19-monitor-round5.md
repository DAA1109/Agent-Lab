# Harness observations: DCGG-Monitor world themes, round 5 (xagent 0.11.0)

Date: 2026-12-19. The fifth collaborative development round in `%USERPROFILE%\DCGG-Projects\DCGG-Monitor`
(branch `world-themes`, from round 4's final state). Authorisation: the user's round 5 instruction,
which made Astra Art Director and lead visual designer of three world themes (Cloudline, a deep-sea
world and an outer-space world), Claude coordinator, integrator and validator, and Neon a worldbuilding
contributor and reviewer; allowed **up to 30 Codex and 15 Neon calls** ("ceilings, not targets"); set
round-only thresholds of **3,000,000 threshold tokens per conversation for the review gate and
8,000,000 for the user approval gate**; asked for the newly installed project-level skill (0.11.0) and
the `permission-parity` branch to be used; and asked for background exit handling, cache diagnostics
and request attribution, image observation, the 4K render broker, agy 1.6.1 and native subagent
observability to be validated through ordinary development activity, and for the earlier Codex image
size assessment (2048 px) to be reconciled with the source finding (6000 px) from passive
observations. "No further harness changes should be made during Round 5 unless a material blocking
issue arises": none arose, and the harness was not changed. Nothing below came from a dedicated
validation call. Evidence labels: **measured** (from the run records or run here), **inferred**,
**unverified**.

The Monitor's own results are recorded in that repository (`docs/validation/world-themes/`).
Round 4's observations: [2026-12-19-monitor-round4.md](2026-12-19-monitor-round4.md).

## 1. Runs

Stage A: independent worldbuilding by all three, then an exchange in which each read the others and
Astra wrote the art direction and drew the three signs. Stage B: Astra built the three worlds in
three new conversations, one per world, in parallel. Stage C: independent reviews by Neon and Claude.
Stage D: Astra refined each world in its own conversation, in parallel. Stage C2 and D2: a second
review and a final polish (Cloudline needed none).

| Run | Agent, stage | Purpose | Exit | Wall time | Threshold tokens (run) | Conversation after the run | Renders |
|---|---|---|---|---|---|---|---|
| `20261219-103846-codex-3a9c` | Astra, A1 | initial | 10 | 1,031 s | 182,113 | 182,113 | 55 |
| `20261219-103846-neon-f55a` | Neon, A1 | initial | 0 | 400 s | 164,266 | 164,266 | 15 (2 refused) |
| `20261219-105704-neon-5ee7` | Neon, A2 | follow-up | 0 | 159 s | 51,941 | 216,207 | 0 |
| `20261219-110019-codex-737c` | Astra, A2 | follow-up | 10 | 1,162 s | 196,797 | 378,910 | 68 |
| `20261219-112135-codex-5411` | Astra, B, Cloudline | initial | 10 | 1,226 s | 260,374 | 260,374 | 106 (1 refused) |
| `20261219-112135-codex-4249` | Astra, B, Pilgrim Sound | initial | 10 | 1,426 s | 264,289 | 264,289 | 152 |
| `20261219-112135-codex-2acf` | Astra, B, Heliotrope | initial | 10 | 1,297 s | 243,929 | 243,929 | 160 (1 refused) |
| `20261219-114622-neon-d122` | Neon, C (review) | initial | 10 | 888 s | 823,012 | 823,012 | 87 |
| `20261219-120300-codex-2a1f` | Astra, D, Cloudline | follow-up | 10 | 1,069 s | 226,002 | 486,376 | 160 |
| `20261219-120300-codex-f234` | Astra, D, Pilgrim Sound | follow-up | 10 | 1,049 s | 179,575 | 443,864 | 173 |
| `20261219-120300-codex-7c85` | Astra, D, Heliotrope | follow-up | 10 | 1,331 s | 408,622 | 652,551 | 209 (3 failed) |
| `20261219-124021-neon-e753` | Neon, C2 (review) | follow-up | 10 | 502 s | 2,294,835 | **3,117,847** | 75 |
| `20261219-125427-codex-01a0` | Astra, D2, Pilgrim Sound | follow-up | 10 | 421 s | 71,909 | 515,773 | 89 |
| `20261219-125427-codex-8b47` | Astra, D2, Heliotrope | follow-up | 10 | 747 s | 106,442 | 758,993 | 110 |

Models: gpt-6.3-astra at effort xhigh, Codex CLI 0.178.0 (validated); gemini-4-neon-high, agy
**1.6.1** throughout (registry: unvalidated; section 7). Access develop, render broker on,
`--usage-alert 3000000 --usage-limit 8000000` on every `run` (kept by every continuation), `--background`
on every call. Every exit 10 was success with self-reported, optional limitations (chiefly: Edge's
automatic `/favicon.ico` request returning 404 in the agent's renders, and the viewer's judgement
still pending), or, for Neon, agy steps left `RUNNING` (section 7). Policy consistent throughout
(charter v8). No denied actions, no leftover processes, no native subagents (section 8).

**Round call budget** (30 and 15): used **Codex 10, Neon 4**. Astra used four conversations: one for
the art direction (A1, A2) and one per world (B, D, D2), as the brief allowed for "genuinely distinct
workstreams". Total threshold tokens: Codex 2,140,052 over 10 calls (largest conversation 758,993);
Neon 3,334,054 over 4 calls (largest conversation 3,117,847). **Correction:** Claude's progress notes to
the user during the round twice gave a higher Codex count (11, then 13 of 30); the records show 10.

## 2. Background exit handling (0.11.0, Option A)

- **Measured.** All 14 calls ran with `--background`. The 12 runs with semantic exit 10 ended with
  process exit 0 and the note *"background mode: the process exited 0, but the semantic exit_code is
  10 (success with limitations)…"*; the two Neon exit-0 runs had process exit 0 without a note. Claude
  Code's task notifications labelled all 14 "completed". The semantic outcome, limitations and alerts
  were read from each result and acted on (Neon's `usage_review` alert, section 3).
- **Measured.** No run ended with 11, 13 or a failure, so the non-zero background path (refusals,
  incomplete work, failures) was not exercised in this round.

## 3. H3: usage accounting and the round's temporary gates

- **Measured.** The task-specific thresholds were passed on each `run` and kept by every continuation.
- **Measured, the review tier reached once.** Neon's review conversation passed 3,000,000 during its
  second call (3,117,847; that call alone 2,294,835). The result carried the `usage_review` alert. No
  further Neon call was needed, so the gate was not exercised by a continuation. The approval tier
  (8,000,000) was not reached. Astra's largest conversation reached 758,993.
- **Measured.** Codex's threshold tokens per call: 71,909–408,622 against 6.5–15.1 million processed
  tokens per call (cached input 6.5–14.8 million). Neon's: 51,941–2,294,835, with cached input 0.8–5.0
  million.
- **Measured, H3 combined figures.** `combined` equals the agent's own figure in every record: both
  subagent readers (`codex-threads/1`, `agy-children/1`) reported `status: none` and zero usage.

## 4. Cache diagnostics (0.11.0)

| Conversation | Requests | Hit rate (conversation) | Low-cache requests | Notes |
|---|---|---|---|---|
| Astra, art direction (A1–A2) | 150 | 98.4 % | 1 | Resumed after 272 s: cached |
| Astra, Cloudline (B–D) | 185 | 98.3 % | 1 | Resumed after 1,275 s: cached |
| Astra, Pilgrim Sound (B–D2) | 213 | 98.6 % | 1 | Resumed after 1,076 s and 2,053 s: cached |
| Astra, Heliotrope (B–D2) | 237 | 98.0 % | 2 | **Resumed after 1,205 s: severe miss** (202,571 uncached); resumed after 1,772 s: cached |
| Neon, worldbuilding (A1–A2) | 20 | 91.5 % | 1 | The new conversation's first request (expected) |
| Neon, review (C–C2) | 78 | 74.4 % | 17 | C2: 13 of 23 requests within the run low-cache |

- **Measured, Codex: one severe resumption miss.** Astra's Heliotrope conversation resumed for Stage D
  after a 1,205 s pause with 4.6 % of its first request cached (202,571 uncached input tokens, 54 % of
  that run's uncached input). The other two worlds, resumed at the same moment after 1,076 and 1,275 s
  with comparable contexts (about 212,000–229,000 tokens), hit 98.7 %. The same conversation's next
  resumption (D2, after 1,772 s) hit 97.9 %. **Unverified:** the cause; the records show only that
  Heliotrope's conversation carried the most images (159 renders in its first run). A
  cache miss on resumption is an observation, not a confirmed cache failure.
- **Measured, Neon: a run of partial misses in a long multimodal conversation.** In Neon's second review
  call 13 of 23 requests within the run were low-cache (all between 10 % and 50 % cached, none
  severe; longest streak 8); together they carried 2,199,395 of the run's 2,258,416 uncached input
  tokens (97 %), and the within-run hit rate was 61.5 %. The resumption itself hit the cache (after
  a 2,387 s pause). The first review call had 3 low-cache requests (2 severe) carrying 520,318 of
  739,029 uncached input. This repeats round 4's observation (R4-2: one Neon call with four times the
  usual uncached input), now with request-level evidence that partial cache misses, not larger
  inputs, account for most of the growth. **Inferred:** long Neon conversations with many images are
  where the threshold figures grow fastest. **Unverified:** why agy's requests missed the cache.
  Codex's conversations in the same period, with more images, kept 98 %.
- **Measured.** One `compaction request not in the CLI's run totals` warning in each of five Codex
  runs (D144); counted as before.

## 5. Image observation and the Codex image size (2048 vs 6000 px)

- **Measured (passive, usage arithmetic).** Matching each Codex model request with the renders the
  agent viewed since the previous request (render records and the exec stream's item types and times
  only; no rollout content, no image data), the requests where the two hypotheses differ give:
  Heliotrope B, requests 21 and 36, each after one 3840 × 2160 render: residual input growth 9,606
  and 9,608 tokens (an unreduced image predicts 8,160; a 2048 px cap 2,304); Pilgrim Sound B, request
  21 (1920 × 1080 + 3840 × 2160): 11,858 (10,200 against 4,344); Heliotrope B, requests 20 and 30 (one
  2560 × 1440 each): 6,069 and 6,906 (5,916 and 6,248 against 4,620 and 4,952). Small images add
  about one token per 32-pixel patch; a 4K image about 1.18.
- **Conclusion.** Codex CLI 0.178.0 with gpt-6.3-astra passes a 3840 × 2160 render to the model
  essentially unreduced (about 9,600 input tokens), consistent with the source finding (images up to
  6000 px, 10,000 patches) and **not** with a 2048 px cap. The earlier "at most 2048 px" statement
  (H6 assessment, 2026-12-18) does not hold for this CLI and model; the skill's current wording
  ("Codex: 4K unreduced") is right. **Caveats:** inferred from usage arithmetic, not from the model's
  own report; the excess of about 1,450 tokens for a 4K image over one token per patch is unexplained
  (framing, a different patch grid or rounding).
- **Measured, unexplained.** In the art-direction runs some repeat views of a render already seen
  added little or no net input (residuals from -205 to +74 tokens in eight requests). Possible:
  Codex dropping an earlier image from the context, or the per-request match being off by one. Not
  confirmed.
- **Measured, image association.** Cache diagnostics recorded the images preceding each request;
  where every render was viewed once in order (Astra A1: 55 renders, 55 views), the ordered match
  holds. Where an agent viewed existing files as well (A2: 71 views, 68 renders), only per-request
  matching is possible.

## 6. Render broker at 4K (H6, 0.11.0)

- **Measured.** 1,459 render requests in 13 runs (Astra 1,282, Neon 177): 1,452 rendered, **4
  refused**, **3 failed**, 0 cancelled; every spool removed. Both agents rendered at 2560 × 1440 and
  3840 × 2160, as viewport, element and canvas captures. R4-1 (the 2048 px width limit) is resolved.
- **Measured, refusals (correct).** Neon A1: two element captures asked for 2560 × 1440 at scale 2
  (5120 × 2880, above the 4,096 px ceiling); the refusal text suggests "or an element capture" even
  when the request already is one (wording only). Astra B (Cloudline, Heliotrope): one wait each above
  the 20-second maximum.
- **Measured, failures (correct).** Astra D (Heliotrope): `nothing_matched` (a selector on the agent's
  own probe page) and `capture_failed` twice (an element with no visible size): reported to the agent
  as its own probe mistakes.
- **Measured, recurring.** The heartbeat warning (R2-1, `[WinError 5] Access is denied` replacing
  `broker.json`) appeared in 8 of the 13 runs with renders (1 to 6 times a run; 19 in all). Every
  render still succeeded.
- **Measured.** The agents again left the authoritative layout, long-run and performance checks to
  Claude, as briefed. Claude's own captures went beyond the broker's per-request wait (for example a
  96-second cycle) with the Monitor's tools.

## 7. agy 1.6.1

- **Measured (four more real runs, two with renders).** Envelope, transcript, usage, render broker
  and attribution records parsed as before. The adapter's version warning named 1.6.1 as unvalidated
  in each record, as designed.
- **Measured, recurring (R2-2).** Both review runs ended with four agy steps `RUNNING` (recorded as
  `step_incomplete` limitations; no leftover process; the reviews were complete).

## 8. Native subagents

- **Measured.** None in any of the 14 runs (both readers `status: none`). The observability path was
  therefore not exercised in this round.

## 9. H5: change attribution during concurrent development

- **Measured.** Three Codex runs worked at the same time in Stages B and D (one world each), and two
  in D2, in the same working tree. No false `agent` attribution in any record. Files a run edited with
  its file tool were `agent` (for example Cloudline's README and `concept.js`); files edited by a
  script (the Pilgrim Sound and Heliotrope runs often wrote with scripts) and every sibling world's
  files were `possible`, from command evidence (each run's `git status`, `git diff` and searches named
  sibling folders). Claude's own tool files were `unattributed`.
- **Inferred.** Attribution stayed conservative, as designed. Authorship per world rests on the
  briefs' file ownership and each agent's own list of changed files, which matched the diffs Claude
  reviewed before each commit.

## 10. H1: requirement timing

- **Measured.** Five requirements in the 14 records, all tagged `future` (shared lettering helper,
  multi-size visual checks, a wordmark detail for Stage B, and Astra's request in Cloudline's Stage D
  to show the user the 1440 × 900 daylight view before explaining the skyline). None was current, so no
  turn ended with exit 11. Each was resolved in the stage it named or carried into Claude's report.
- **Measured.** Astra also tagged items inside its self-reported limitations with the same importance
  and timing words (for example Pilgrim Sound B: "[quality, future] … continuous visual comfort, actual
  hidden-tab resumption and runtime resource costs remain unverified in this environment"). The
  adapter records them as limitation text, not as requirements, which is correct: they were
  limitations of what the agent could verify, and Claude's final checks covered them (motion, hidden
  page, long run and cost).

## 11. Monitor-side findings (project tools, not the harness)

- **Capture determinism (fixed in the project, `84de60e`).** Capturing beyond the viewport resized the
  page and ran a concept's `resize` frame at a moment that varied, so two captures of one state could
  differ (A4's train and birds by one 0.1 s step). The capture tools now capture beyond the viewport
  only for pages taller than the window.
- **Office pixel regression in the demo is sensitive to start-up timing.** The project's
  `tools/pixel_regression.py`, run in its usual demo mode against a world page, found Pilgrim Sound's
  night office frames differing from the main interface's. In the fixed preview scenes every world's
  offices are identical to the main interface's (60 of 60 comparisons, 2,682 office frames). The demo's
  task list follows the wall clock while the offices animate on a separate step counter; in one
  browser session, in 5 of 10 identical Pilgrim Sound runs the task changes reached the offices one
  animation step earlier, so the cats and walkers followed one step apart; in a later session, 0 of
  10 (main interface and Heliotrope 0 of 20, the other pages 0 of 10). Which part of start-up moves
  the two clocks apart was not established. The drawing is the same; the comparison's assumption
  (identical timing) does not always hold. Details in the Monitor's validation report.
- **A one-off pause after loading, in every concept page.** Measured for the first time in this
  round: up to about 0.9 s without animation in the first two seconds, in the round 3 and 4
  baselines as in the new worlds (main interface about 0.1 s); no page script runs during it. A
  Monitor matter, not the harness; recorded in the Monitor's validation report (section 6), with one
  cost finding for Daniel's decision: Heliotrope repaints its world in about 0.25 s at 4K after a
  theme switch or resize step.

## 12. Maintenance notes (no change made)

| # | Note | Severity | Suggested direction |
|---|---|---|---|
| R5-1 | Long multimodal Neon conversations show runs of partial cache misses that account for almost all of their threshold-token growth (C2: 97 % of the run's uncached input) | Low; the gates worked | Keep observing; when the default thresholds are revisited, consider that a Neon review conversation can pass 3,000,000 in two calls |
| R5-2 | One severe Codex cache miss on resumption after a 20-minute pause (Heliotrope D), not repeated by two parallel conversations resumed at the same moment | Low | Keep observing; no cause in the records |
| R5-3 | Codex image size: the 2048 px statement is superseded (4K unreduced, about 9,600 tokens an image) | Documentation | Where earlier assessments quote 2048 px for Codex, mark them superseded by this report |
| R5-4 | The broker's refusal text for an element capture above the ceiling suggests "an element capture" | Cosmetic | Word the hint by capture type |
| R2-1 | Broker heartbeat `Access is denied` (19 times in 8 runs) | Low; renders unaffected | As in round 2; now frequent enough to consider a retry on the rename |
| R2-2 | agy steps left `RUNNING` (both Neon review runs) | Low; reported correctly | As in round 2 |
| R1-1 | H5 `possible` over-inclusion from command evidence (now across concurrent Codex runs) | Low | As in round 1 |
| R1-4 | agy 1.6.1 unvalidated in the registry | Decision for the user | Four more clean runs under 1.6.1 in this round (seven in all) |
