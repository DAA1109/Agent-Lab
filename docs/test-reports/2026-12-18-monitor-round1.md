# Harness observations: DCGG-Monitor aesthetic refinement, round 1 (xagent 0.10.0)

Date: 2026-12-18. The first real collaborative development task after 0.10.0, and the first in the
independent project `%USERPROFILE%\DCGG-Projects\DCGG-Monitor` (branch `aesthetic-refinement`).
Authorisation: the user's round 1 instruction, which named Astra and Neon, enabled the render broker
and asked for the H1, H3, H5, native-subagent and agy 1.6.0 observations below. Those observations
were made without dedicated validation calls (D102, D113, D139). Evidence labels: **measured** (from
the run records or run here), **inferred**, **unverified**. The harness was not changed.

The Monitor's own results are recorded in that repository (`docs/validation/aesthetic-refinement/`).

## 1. Runs

| | Astra | Neon |
|---|---|---|
| Run | `20261218-162413-codex-6785` | `20261218-162413-neon-e15e` |
| Model, CLI | gpt-6.3-astra, effort xhigh; Codex CLI 0.178.0 (validated) | gemini-4-neon-high; agy 1.6.0 (registry: unvalidated) |
| Access, workspace | develop; `--workspace` DCGG-Monitor; no additional directories | the same |
| Started, wall time | 16:24:13 UTC, 687 s | 16:24:13 UTC, 602 s |
| Outcome | exit 10: self-reported limitations only; task completed | exit 10: self-reported limitations only; task completed |
| Work | Sunlit Atelier and City Observatory rooms | Garden Conservatory room |
| Tool activity | 104 commands (1 failed), 19 file edits; 624 stream events | 24 commands, 4 file edits; 117 transcript steps, all DONE |
| Usage (measured) | uncached input 151,973; cached input 6,515,255; output 21,946 (reasoning 7,149) | input 220,574; cache reads 4,462,646; output 59,870 (thinking 26,610) |
| Threshold tokens (H3) | 173,919 | 280,444 |
| Denied actions, coordination alerts, leftover processes | none | none |
| Policy | consistent (charter v8, baseline 2026-12-18 01:18:25 UTC) | the same |

The two runs started together and worked in parallel on separate room folders. Claude changed
other files meanwhile: `docs/DESIGN-DECISIONS.md`, `tools/capture.py` and `tools/room_matrix.py`.

**Pilot call budget** (12 Codex and 12 Neon calls for planning and build, from the pilot's ledger
before this round): Codex 6 used and Neon 7 used before this round. After it, 7 and 8 are used, so
**5 Codex and 4 Neon calls remain**. The three H7 Neon calls ran under a separate maintenance
authorisation and are not counted.

## 2. Render broker (H6) through both providers

- **Measured.** Astra: 78 requests, 78 rendered, 0 failed, refused or cancelled; 192 images. Neon: 19
  requests, 19 rendered; 23 images. Both used Edge 159.0.4402.55, recorded no broker warnings, and had
  their spool removed at the end.
- **Measured.** Both agents completed their own loop of editing, rendering, inspecting and revising
  before reporting. Astra rendered far more, including clearance studies at several replay moments.
- **Measured (agent report).** Every broker capture logged a missing `/favicon.ico`. The page
  declares no favicon, and the broker serves pages over a local web server, so the browser requests
  one. It is harmless but adds noise to every console log.
- **Measured.** Claude's direct `xagent render` calls before the runs worked the same way.

## 3. Cross-repository workspace

- **Measured.** The session ran in Agent-Lab, with DCGG-Monitor as a session-scoped additional working
  directory. Both runs used `--workspace` DCGG-Monitor. Records went to `Agent-Lab/.runtime` as usual.
  `workspace_changes` tracked the DCGG-Monitor repository: HEAD `c900ec4` and branch
  `aesthetic-refinement` were unchanged before and after both runs, since the agents do not commit.
- **Measured.** Attribution paths are relative to DCGG-Monitor. The render broker's spool was created
  in the DCGG-Monitor workspace (`.dcgg-render/`, ignored there) and removed afterwards. No additional
  directories were needed.

## 4. H1: requirement timing

- **Measured.** Neither agent raised a requirement. Each reported one handover, asking Claude to
  integrate, validate and commit, as the briefs assigned. Both handovers carry timing `current` with
  basis `default`: no timing tag was written, and the default applied.
- **Assessment.** H1 compliance was **not exercised**: there was no requirement to tag. It remains to
  be observed in a task where an agent needs something.

## 5. H3: combined parent and native subagent usage

- **Measured.** Neither agent used native subagents. The Codex stream covers the main agent only and
  reported no subagent; agy's transcript names one model. The combined usage therefore equals the
  parent's usage.
- **Measured.** Codex: `input_tokens` includes the cached input (6,667,228 = 151,973 uncached +
  6,515,255 cached). `total_tokens` = input + output = 6,689,174. Threshold tokens = uncached input +
  output = 173,919.
- **Measured (agy 1.6.0).** `input_tokens` excludes `cache_read_tokens`, and `total_tokens` =
  input + output (220,574 + 59,870 = 280,444): the same semantics observed under 1.5.30–1.5.32.
  Threshold tokens = 280,444.
- Both are far below the 1,000,000 review alert. No gate applied.
- **Assessment.** H3 accounting under agy 1.6.0 is consistent with the documented semantics for a
  parent-only run. Subagent usage was **not exercised**.

## 6. H5: change attribution during concurrent development

| File group | In Astra's record | In Neon's record | Correct? |
|---|---|---|---|
| Astra's `study.js`, `layout.json` (2 rooms) | `agent` (file_edit) | `possible` (command naming the folder `app`) | Yes for Astra; Neon's `possible` is over-inclusive |
| Astra's two READMEs (written by a PowerShell script) | `possible` (command) | `possible` | Weak but not wrong (known script limitation, D101) |
| Neon's three room files | `possible` (command naming `app\`) | `agent` (file_edit) | Yes for Neon; Astra's `possible` is over-inclusive |
| Claude's three files | `unattributed` | `unattributed` | Yes |

- **Measured.** There were no false `agent` attributions. Each run's `agent_paths` holds only its own
  edited files. Claude's concurrent changes were correctly left unattributed in both records.
- **Measured.** The over-inclusive `possible` entries come from commands that name a folder
  containing the other agent's files. Examples: `Push-Location app; ... -m unittest` (Neon) and a
  preview build script naming `app\` (Astra). Folder-level evidence is weak by design, but under
  concurrency it puts another agent's files in each record.
- **Measured.** Astra's record, written after Neon's run had finished, lists Neon's run under
  `concurrent_runs` with eight `ambiguous_paths`. Neon's record, written first, lists Astra's run as
  `no_result_yet` and names `xagent changes` to combine the two records.
- **Measured (agy 1.6.0).** Neon's tool calls were paired with their results by order 63 times, as a
  single call 11 times and by path twice. agy 1.6.0 still gives no explicit call identifiers (compare
  D100, measured on 1.5.32). No mispairing was evident: the file edits matched the files changed.

## 7. Native subagents

- **Measured.** Neither Astra, Neon nor Claude used native subagents in this round, so their visibility
  was **not exercised**. Nothing was forced, as instructed.

## 8. agy 1.6.0 compatibility

- **Measured (exercised in a real develop run).** The JSON envelope fields (`conversation_id`,
  `status`, `response`, `usage`) were present and parsed. No `denied_actions` arose. The transcript was
  found and parsed (117 steps; tool calls with JSON-encoded arguments). Usage semantics are unchanged
  (section 5). Develop mode ran the project's unit tests and Python builds through the terminal. The
  sandbox record shows 27 commands, none requesting `BypassSandbox`. The render broker worked
  through Neon's terminal.
- **Not exercised.** Prompt fidelity with special characters (beyond what the brief contained),
  soft denial, read-only plan mode, slash-command expansion.
- **Measured.** xagent still reports 1.6.0 as `unvalidated` (validated: 1.5.32) and repeats the
  recommended checks in `warnings`. This is correct registry behaviour. Changing the validated list is
  a harness change and was not made.

## 9. Maintenance notes (no change made)

| # | Note | Severity | Suggested direction |
|---|---|---|---|
| R1-1 | H5: folder-level command evidence marks a concurrent agent's files as `possible` | Low; records stay correct at the `agent` level | When an overlapping run holds `agent` evidence for a file, show it as claimed by that run rather than as plain `possible` |
| R1-2 | H5: files an agent writes through a script are only `possible` | Low; known (D101) | No change proposed; the agent's report names them |
| R1-3 | Render broker: missing `/favicon.ico` in every capture log | Cosmetic | Serve an empty favicon or filter that request from the reported console errors |
| R1-4 | agy 1.6.0 remains unvalidated in the registry | Decision for the user | Targeted checks for the unexercised items, then a registry update, if wanted |
| R1-5 | Coordination: Neon did not render its room in the other two offices. It read the office assignment as Claude's file, although a temporary preview build would have been within its permissions | Brief clarity, not a harness defect | Briefs that ask for cross-office checks should say that temporary preview builds are fine |
