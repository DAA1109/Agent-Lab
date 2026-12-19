# Round 4 follow-up: background task status and Neon's low-cache requests

2026-12-19. A read-only investigation of two observations from DCGG-Monitor round 4
([harness report](../test-reports/2026-12-19-monitor-round4.md), which stays as written). Agent-Lab
was on `permission-parity` at `8a1c4b1`, with xagent 0.10.0 installed at project level. No model
call, no implementation, no configuration change, and no historical record modified.

> **Status.** The findings were accepted by the user, who authorised the maintenance described in
> section 6 (D140). The investigation below is kept as written.

## Evidence labels

| Label | Meaning |
|---|---|
| **measured** | Read from records or computed from them here; reproducible from the evidence files |
| **inferred** | A conclusion drawn from measured facts that the records do not state directly |
| **unverified** | A possible explanation without evidence for or against it in the local records |
| **reported** | Reported to Claude by the user from outside sources; not checked here |

Evidence files (numbers, run ids, task ids, descriptions and tool names only; no message text):

- [background-task-notifications.csv](2026-12-19-round4-evidence/background-task-notifications.csv):
  every xagent background task of the session that ran rounds 1-4, with the status Claude Code
  delivered and, for round 4, the run record's outcome.
- [neon-round4-requests.csv](2026-12-19-round4-evidence/neon-round4-requests.csv): every model request
  of Neon's round 4 conversation, with uncached and cached input, output, the time since the previous
  request, the images added since then and the previous request's tool calls.

Sources read: this Claude Code session's own task notifications; the eight round 4 run records in
`.runtime/runs`; Neon's round 4 conversation transcript (`transcript.jsonl` and
`transcript_full.jsonl` of that one conversation, which xagent's records reference); xagent's source.

## 1. Summary

| Question | Finding |
|---|---|
| Did Claude Code classify xagent's exit 10 and 11 as failed tasks? | **Yes** (measured). It labels a background task by its process exit code alone: 0 is "completed", anything else "failed". All 8 round 4 calls were labelled failed; none failed |
| Is the exit-code design misleading? | **Yes, for the user's task list** (inferred). Exit 10 has become the normal outcome, so "failed" no longer separates real failures from successful runs. Claude acts on the printed result, not on the label |
| Is Neon's turn-4 figure of 1,300,392 uncached input tokens explained? | **Yes** (measured): by three model requests in which almost none of the input was read from the cache. Without them the turn used about as much uncached input as turn 2. **Why** those requests found no cache is unverified |
| Is an accounting anomaly plausible? | **Not in xagent** (measured: its figures equal the sum of agy's per-request records exactly). In agy's or the provider's reporting it cannot be excluded from local records, but nothing points to one |

## 2. Background task status

### 2.1 Round 4 (measured)

| Run | Claude Code status (process exit code) | xagent outcome | What produced the exit code |
|---|---|---|---|
| `20261218-230214-codex-ad4f` | failed (11) | needs_input | Astra paused with one current blocking requirement: a 2560 × 1440 capture the render broker could not make |
| `20261218-230214-neon-ac70` | failed (10) | success_with_limitations | Neon's own Limitations section, and `step_incomplete` (step 113 still marked RUNNING at the end of the turn) |
| `20261218-233922-codex-9f6a`, `20261218-233922-neon-6783`, `20261219-000144-codex-7226`, `20261219-000144-neon-fe8f`, `20261219-001326-codex-da64`, `20261219-001326-neon-5665` | failed (10) | success_with_limitations | Only the agent's own Limitations section (`self_reported`) |

Every agent turn ended normally (`agent_status` SUCCESS or `turn.completed`, `error` null). The
self-reported limitations were scope notes: the broker's 2048-pixel width limit, headless Edge not
starting inside the agent's terminal sandbox, and reviews made from supplied captures.

### 2.2 The whole session (measured)

46 xagent background tasks ran in this Claude Code session (phases 2-3, the Codex stages, the
Monitor pilot and rounds 1-4):

| Process exit code | Claude Code status | Tasks | Genuine execution failures among them |
|---|---|---|---|
| 0 | completed | 13 | 0 |
| 10 | failed | 26 | 0 |
| 11 | failed | 7 | 0 |
| 1, 4-8, 13, 130 | failed | 0 | – |

Since the Monitor pilot started on 2026-12-17, every background run has been labelled failed.

### 2.3 Why (measured, from the source)

`runner.decide_outcome` gives `success_with_limitations` (10) when a run has **any** limitation,
including the agent's own Limitations section (`self_reported`), and `needs_input` (11) when the agent
paused or listed a current blocking requirement. Codes 10 and 11 are deliberate signals to Claude
("read the limitations"; "resolve the requirement and continue"), and Claude reads them from the
printed result. Claude Code's background-task notification knows only the process exit code.

### 2.4 Assessment (inferred)

- For the user, the task list shows failures that did not happen. A genuine failure (a timeout, a
  CLI crash, unreadable output) looks exactly the same, so the label carries no information.
- For Claude, the label is noise: the result's `exit_code`, `outcome`, requirements and limitations
  decide what happens next.
- Because the agents almost always write a Limitations section, exit 10 has become the normal outcome
  and no longer marks the runs that need attention.

Options considered: (A) a background mode in which the process exits 0 for success, success with
limitations and needs input, keeping the semantic code in the result; (B) exit 0 when the only
limitations are the agent's own notes; (C) a shell wrapper forcing exit 0, rejected because the skill
forbids compound commands and it would hide real failures; (D) renumbering, rejected because Claude
Code treats only 0 as success; (E) documenting the behaviour only. **The user chose A only** (D140).

## 3. Neon's turn-4 usage

### 3.1 Turn 2 and turn 4 compared (measured)

Both turns ran under agy 1.6.1 (agy updated itself from 1.6.0 between turns 1 and 2).

| | Turn 2 (`20261218-233922-neon-6783`) | Turn 4 (`20261219-001326-neon-5665`) |
|---|---|---|
| Transcript steps / model requests | 73 / 27 | 75 / 27 |
| Input per request, first → last (uncached + cached) | 202,494 → 273,605 | 352,337 → 431,370 |
| `read_file` calls (of which images) | 15 (14) | 14 (14) |
| `run_command` calls | 15 | 19 |
| Text returned by tools, excluding the brief | 22,193 characters | 22,313 characters |
| Errors and repeated requests | one rejected `edit_file` (step 134), sent again; no repeated request | none |
| Context decreases (compaction or truncation) | none | none |
| Requests with less than 50% of their input cached | 1 (step 125, the turn's first request, 1,317 s after the previous request) | 3 (steps 287, 300 and 307, 10, 11 and 8 s after the previous request) |
| Uncached input in those requests | 202,494 | **1,192,368** |
| Uncached input in the other requests | 103,473 (26 requests) | 108,024 (24 requests) |
| **Uncached input of the turn** | **305,967** | **1,300,392** |
| Output | 49,623 | 61,657 |

The three turn-4 requests:

| Step | Time (UTC) | Uncached | Cached | Input | Cached share | Images added since the previous request | Next request's cached input |
|---|---|---|---|---|---|---|---|
| 287 | 00:20:30 | 416,256 | 0 | 416,256 | 0.0% | 6 | 416,254 (99.2%) |
| 300 | 00:21:45 | 410,856 | 12,542 | 423,398 | 3.0% | 3 | 421,349 (99.2%) |
| 307 | 00:22:23 | 365,256 | 60,333 | 425,589 | 14.2% | 1 | 425,587 (99.1%) |

### 3.2 What is established (measured)

- For each of the four turns, the sum of agy's per-request records equals xagent's run figures
  exactly (uncached input, cached input and output). xagent computes a continuation's share as the
  conversation's cumulative totals minus those after the previous run (`run_basis: difference`); the
  arithmetic is correct.
- Excluding the low-cache requests, turns 2 and 4 used almost the same uncached input (103,473 and
  108,024). File reads, image count, tool-output size, repeated operations and retries do not explain
  the difference, and the context never shrank in any of the conversation's 112 requests.
- The content of the three requests was cacheable: the request after step 287 read 416,254 tokens
  from the cache, the whole input of step 287 less two tokens. The conversation had not changed; those
  requests did not use the cache.
- The time since the previous request was 8-11 s, so the cache had not been left idle.
- Over the whole conversation, seven of 112 requests had less than 50% of their input cached: the
  conversation's first request (10,630 tokens, nothing cached yet), one early partial miss in turn 1
  (step 8: 30,221 uncached of 51,403), the first requests of turns 2 and 3, and the three in turn 4.
  The last five account for 1,672,803 uncached tokens, 75.6% of the conversation's 2,211,952 uncached
  input and 68.6% of its 2,440,146 threshold tokens.
- **H3 under agy 1.6.1:** `input_tokens` still excludes cached input. Uncached plus cached input grows
  smoothly from request to request across the low-cache requests (410,019 → 416,256 → 419,416), so the
  reading xagent validated on agy 1.5.30-1.5.32 holds for these 1.6.0 and 1.6.1 records.

### 3.3 What is inferred

- Had the three turn-4 requests been cached like their neighbours (about 3,000 uncached tokens each),
  the conversation would have reached about 1.26 million threshold tokens, below the round's review
  threshold of 1.5 million (estimate).
- The turn-start low-cache requests are consistent with a cache that expires after a quiet period:
  turns 2 and 3 began 22 and 15 minutes after the previous request and found nothing cached; turn 4
  began after 9.4 minutes and found 97.9% cached. One case each; the expiry time is not known.
- Each image added about 900-1,100 tokens to the input (from the growth between requests; the images
  of turns 2-4 are not kept in agy's media folder, so their sizes cannot be measured directly). Images
  are a small part of a 400,000-token input.

### 3.4 What is unverified

- **Why the three mid-turn requests found little or nothing cached.** Two found a partial prefix
  (12,542 and 60,333 tokens). 12,542 is close to the size of the conversation's fixed opening (its
  first request was 10,630 tokens), which fits a request served from a cache holding only an older,
  shorter prefix; the records cannot show that.
- **Images.** All three followed image reads, but so did 15 other requests, which were cached
  normally. In turn 4, 3 of 4 requests after image reads found little cache; in turns 1-3, none of 14
  did. The turn-4 requests were also the longest of the conversation (above 400,000 tokens). Too few
  cases to separate the two.
- **Reporting.** Whether agy or the provider reports these figures accurately, and whether they count
  differently against the user's Google AI Pro allowance, cannot be observed locally. A full miss
  followed at once by a full hit on the same prefix is what a genuine miss would look like.
- **Reported (from the user):** other Antigravity users have recently described similar cache
  collapses, including on Windows with agy 1.6.0 and Gemini 4 Neon High, particularly during long
  conversations. Treated as a potential provider-side reliability issue; the precise cause is
  unconfirmed.

## 4. R4-2

R4-2 of the round 4 report ("a single Neon call added 1.3 million threshold tokens, cause
unverified") is **explained by three exceptional low-cache requests** in that call (section 3). The
underlying cause of those low-cache requests remains unverified. The round 4 report keeps its wording;
this assessment records the explanation.

## 5. Implications

**For the future DCGG Monitor's observability.**
- Usage should be shown as cached and uncached input and output, not only as one total: the same
  work can cost 100,000 or 1,300,000 threshold tokens depending on the cache.
- Per-request records exist for both external agents (agy's transcript; Codex's rollout records,
  already read for native subagent usage). A low-cache request is an event worth showing on a timeline,
  with the context size and the time since the previous request, but not labelled as a failure.
- The cost of a low-cache request grows with the conversation: the same event cost 202,494 tokens at
  the start of turn 2 and up to 416,256 in turn 4. Long conversations make usage figures spikier.

**For cross-provider usage comparisons.**
- Threshold tokens (uncached input plus output) depend on each provider's cache behaviour and on the
  conversation's length, not only on the work. A single run's figure can mislead; compare cache hit
  rates, context sizes and per-request figures alongside it.
- The providers report differently: agy's `input_tokens` excludes cached input, Codex's includes it;
  agy reports per request in its transcript, `codex exec` per turn in its stream (per request in its
  rollout). Codex also compacts long contexts, a recorded event after which a low-cache request is
  expected; agy recorded no compaction here.
- These figures are operational measures. They are not the subscription allowance or a monetary cost.

## 6. Decisions (D140)

The user accepted these findings and authorised, on a separate maintenance branch with separate
commits:

1. **Option A only:** an explicit background mode in which the process exits 0 for success (0),
   success with limitations (10) and needs input (11), and keeps non-zero codes for incomplete work
   (13), refusals before execution (2, 3, 12), genuine execution failures and interrupted or otherwise
   unsuccessful runs. The structured result keeps the semantic outcome, exit code, requirements,
   limitations and governance information; Claude keeps acting on it. Ordinary use is unchanged unless
   the mode is selected. Option B is not implemented, and the meaning of exit 10 is unchanged.
2. **Read-only cache diagnostics** where the providers' existing records allow, in a provider-neutral
   structure with unavailable fields marked. The H3 formula and the permanent default thresholds stay;
   no tokens are subtracted. When reviewing a usage alert, Claude considers whether low cache use
   contributed materially to the crossing.
3. **Passive observation** of cache behaviour in later real tasks, including round 5: its relation to
   context size, the time between requests, the preceding tools (image reads in particular), CLI
   version and model configuration, consecutive low-cache requests and recovery, with comparable
   Codex observations. No dedicated model calls, artificial workloads, keep-alive requests or forced
   compaction; no change to the accounting formula; no provider-specific restrictions.
