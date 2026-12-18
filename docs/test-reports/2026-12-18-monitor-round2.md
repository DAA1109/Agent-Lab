# Harness observations: DCGG-Monitor aesthetic refinement, round 2 (xagent 0.10.0)

Date: 2026-12-18. The second collaborative development round in `%USERPROFILE%\DCGG-Projects\DCGG-Monitor`
(branch `aesthetic-refinement`). Authorisation: the user's round 2 instruction, which named Astra and
Neon "within the remaining approved call budget", kept the existing harness, governance, thresholds
and budget, and asked to "observe and record any previously untested harness behaviour that occurs
naturally" without manufacturing test scenarios. Nothing below came from a dedicated validation call.
Evidence labels: **measured** (from the run records or run here), **inferred**, **unverified**. The
harness was not changed.

The Monitor's own results are recorded in that repository
(`docs/validation/aesthetic-refinement/round2/`). Round 1's observations:
[2026-12-18-monitor-round1.md](2026-12-18-monitor-round1.md).

## 1. Runs

| | Astra | Neon |
|---|---|---|
| Run | `20261218-175030-codex-c62f` | `20261218-175030-neon-bdc0` |
| Model, CLI | gpt-6.3-astra, effort xhigh; Codex CLI 0.178.0 (validated) | gemini-4-neon-high; agy 1.6.0 (registry: unvalidated) |
| Access, workspace | develop, render broker; `--workspace` DCGG-Monitor; `--timeout` 3000 | develop, render broker; the same; `--timeout` 3600 |
| Started, wall time | 17:50:30 UTC, 798 s | 17:50:30 UTC, 929 s |
| Outcome | exit 10: self-reported limitations; task completed | exit 10: self-reported limitations and one step left `RUNNING` (section 7); task completed |
| Work | Gait `astra` (walk toward and away from the viewer) | Garden Conservatory lamp alternatives; gait `neon` |
| Tool activity | 102 commands (1 failed), 7 file edits; 502 stream events | 17 commands (16 succeeded, 1 unknown), 11 file edits; 150 transcript steps |
| Usage (measured) | uncached input 133,579; cached input 6,384,569; output 25,311 (reasoning 7,421) | input 271,663; cache reads 6,590,556; output 98,192 (thinking 41,846) |
| Threshold tokens (H3) | 158,890 | 369,855 |
| Denied actions, coordination alerts, leftover processes | none | none |
| Policy | consistent (charter v8, baseline 2026-12-18 01:18:25 UTC) | the same |

The two runs started together and worked in parallel in separate folders (`app/gaits/astra/`;
`app/rooms/garden-conservatory/` and `app/gaits/neon/`). Before them, Claude committed the round's
engine changes (`6d8c874`, `ae46212`, `bac2616`), so that each run started from a clean tree. During
them, Claude worked on the task board in a separate Git worktree of the same repository, outside the
agents' workspace folder (section 4).

**Pilot call budget** (12 Codex and 12 Neon calls): before this round 7 and 8 were used; after it, 8
and 9. **4 Codex and 3 Neon calls remain.** No follow-up call was needed.

## 2. Render broker (H6)

- **Measured.** Astra: 70 requests, 70 rendered, 0 failed, refused or cancelled; 71 images. Neon: 44
  requests, 44 rendered; 56 images. Edge 159.0.4402.55; both spools removed at the end.
- **Measured.** Both agents used the Studies view's new filmstrip (`&frames=N`), which puts a sequence of
  consecutive animation frames into one capture, to judge motion. Neither could play an animation; both said so as a
  limitation and left the looping comparison to Claude, as briefed.
- **Measured, new.** Astra's run carries one broker warning: the broker "could not write its
  heartbeat" (`[WinError 5] Access is denied` when replacing `broker.json` in the spool with its
  temporary file). Every render still succeeded. **Inferred:** a transient Windows sharing conflict
  while the agent's client was reading `broker.json` at the moment of the atomic replace. Not seen
  in round 1 (97 renders) or in Neon's 44.
- **Measured.** The missing `/favicon.ico` request (R1-3) appeared again in Astra's report.

## 3. H1: requirement timing

- **Measured, exercised for the first time in a real task.** Astra raised one requirement, written as
  `[optional, future]` and recorded with `timing: future`, `timing_basis: tag`. The requirement
  is to give monitor walks their route length if Astra's walk is chosen. This is correct use of the
  tag: the need is conditional and later, and it did not block the run. Claude met it anyway during
  integration (a one-line engine change, `a.distance`).
- **Measured.** Both agents also reported a handover, asking Claude to integrate, validate and commit.
  Both carry `timing: current` with basis `default`. No tag was written, as for handovers in round 1.
- **Assessment.** Codex's timing-tag compliance is confirmed for one real requirement. Neon raised no
  requirement, so its compliance remains **not exercised**.

## 4. H5: change attribution during concurrent development

| File group | In Astra's record | In Neon's record | Correct? |
|---|---|---|---|
| `app/gaits/astra/` (2 files) | `agent` (file_edit, paired by id) | `possible` (commands naming the folder `app`) | Yes for Astra; Neon's `possible` is over-inclusive (R1-1) |
| Neon's 6 files (Garden 4, `app/gaits/neon/` 2) | `unattributed` | `agent` (file_edit) | Yes |
| Claude's work in a separate worktree | not a workspace file | not a workspace file | Yes (below) |

- **Measured.** No false `agent` attribution in either record. This time Astra's record shows Neon's
  concurrent files as `unattributed`, not `possible`. **Inferred:** none of Astra's commands named a
  folder containing them. Neon's did: its evidence for Astra's two files is commands naming `app`
  (for example a command running `app/layouts.py` and render calls on `app/.preview/...`). So Astra's
  two files appear as `possible` in Neon's record (R1-1 again).
- **Measured.** Neon's record, written after Astra's run had finished, lists that run under
  `concurrent_runs` (`attribution_used: true`, `ambiguous_paths`: Astra's two files). Astra's record,
  written first, lists Neon's run as `no_result_yet`.
- **Measured, new.** Claude's separate worktree (in the session scratchpad) added the branch
  `board-layout` to the shared repository during the runs. Both records report "Git references
  changed: refs/heads/board-layout (added)" among changes with no evidence that the agent made them,
  so the shared reference change was noticed and correctly not credited to either agent. The
  worktree's files were outside the workspace folder and did not appear in either record. This is
  a clean way for Claude to work in parallel without touching the agents' working tree.
- **Measured (agy 1.6.0).** Neon's tool calls were paired with their results by order 74 times, as a
  single call 21 times and by path 5 times. There are still no explicit call identifiers (D100). No
  mispairing was evident: the 11 file edits match the 6 files changed.
- **Measured.** Independence of the two solutions: neither agent's event stream mentions the other
  agent's gait folder. Both built previews with only their own gait (`build.py --gaits <id>`), as
  briefed.

## 5. H3: usage accounting

- **Measured.** Codex: `input_tokens` 6,518,148 includes `cached_input_tokens` 6,384,569. Threshold
  tokens = 133,579 + 25,311 = 158,890.
- **Measured (agy 1.6.0).** `input_tokens` excludes `cache_read_tokens`; `total_tokens` 369,855 =
  input + output (271,663 + 98,192); thinking 41,846 ≤ output. These are the same semantics as round 1
  and as 1.5.30–1.5.32. Threshold tokens = 369,855.
- Both are far below the 1,000,000 review alert. No gate applied. Neither used subagents, so combined
  usage equals the parent's (section 6).

## 6. Native subagents

- **Measured.** Neither Astra, Neon nor Claude used native subagents in this round (both readers:
  `status: none`). Visibility remains **not exercised**.

## 7. agy 1.6.0 compatibility

- **Measured (second real develop run).** The envelope, transcript, usage and sandbox records parsed as
  in round 1. Of 17 commands, none requested `BypassSandbox`. Develop mode ran the project's tests
  and builds, and the render broker worked.
- **Measured, new.** One transcript step ended with status `RUNNING`: an agy background task started by
  a terminal command at 18:02:48 UTC (a Python render or check). xagent reported it as a
  `step_incomplete` limitation, and the command's outcome as `unknown`. `leftover_processes` is empty
  after the run. **Inferred:** the agent started the command as a background task and moved on, and agy
  recorded no completion for it. The agent's report does not depend on it. This is correct reporting
  by xagent; whether agy 1.6.0 marks such tasks differently from 1.5.32 is **unverified**.
- **Not exercised.** Prompt fidelity with special characters, soft denial, read-only plan mode,
  slash-command expansion. The registry still reports 1.6.0 as `unvalidated` (R1-4).

## 8. Maintenance notes (no change made)

| # | Note | Severity | Suggested direction |
|---|---|---|---|
| R2-1 | Render broker: heartbeat write failed once with `Access is denied` on Windows (Astra's run) | Low; renders unaffected | Retry the heartbeat replace briefly on `PermissionError` and log only after repeated failure |
| R2-2 | agy: a background terminal task left `RUNNING` in the transcript at the end of a successful run | Low; reported correctly | Keep reporting it. If it recurs, consider noting in the charter that background commands should be awaited before the final reply |
| R1-1 | H5 folder-level `possible` over-inclusion (seen again, in Neon's record only) | Low | As in round 1 |
| R1-3 | Missing `/favicon.ico` noise | Cosmetic | As in round 1 |
| R1-4 | agy 1.6.0 unvalidated in the registry | Decision for the user | As in round 1; this round adds a second clean develop run |
