# Test plan

| Level | What | Agent calls | Phase | Status |
|---|---|---|---|---|
| T1 offline | Adapter, skill files and installer against a fake `agy`, a fake Codex CLI and synthetic policy files | 0 | 1, 1.5, 2, governance, 3, Codex Stage 2 | Done: 360 tests after H5 (0.8.0) ([report](test-reports/2026-12-17-h5-attribution.md)). At 0.11.4: 662 tests, 661 passed, 1 skipped (a symbolic-link test), on a clean checkout on the Main PC (D166) and on Razer (D167) |
| T2 live contract and headless permissions | Adapter against the real `agy` and Neon, in a disposable workspace | about 14 | 2 | Done: 13 calls ([Phase 2](test-reports/2026-12-16-phase-2.md)) |
| T3 skill scenarios | Natural-language activation, permissions and collaboration through the skill | about 6 | 3 | Done ([Phase 3](test-reports/2026-12-16-phase-3.md)) |
| C3 Codex live | Codex driver against the real Codex CLI, in a disposable workspace | 9 of 11 Codex authorised | Codex Stage 3 | Done ([report](test-reports/2026-12-17-codex-stage-3.md)) |
| T5 collaboration | Three agents on a real product (the DCGG LP Monitor pilot) | Codex 6, Neon 7 | 0.7.0 pilot | Done ([report](test-reports/2026-12-17-t5-monitor-pilot.md)); change attribution failed, fixed in 0.8.0 |
| T4 deployment | Installation at user level, test from another folder, rollback | 1 | 5 | Superseded (noted 2026-12-22): done in Phase 4 on 2026-12-20: the rehearsal with rollback ([4A](test-reports/2026-12-20-phase-4a.md)), the user-level installation ([4B](test-reports/2026-12-20-phase-4b.md)), two independent projects in fresh sessions ([4C](test-reports/2026-12-20-phase-4c.md), partially verified, D156) and recovery from a fresh clone ([4D](test-reports/2026-12-20-phase-4d.md)). Later updates after a verified backup: 0.11.3 (D158), 0.11.4 (D166; Razer, D167) |
| R1 Razer validation | xagent deployed on a second Windows computer and validated there: V0 deployment, V1 and V2 live CLI compatibility, V3 the skill end to end, V4 three analysts in parallel | V0–V3: 16 (Codex 7, Neon 9); V4: 4 (2 each) | after Phase 4D | Done on 2026-12-20, testing 0.11.3 ([V0–V4 record](test-reports/2026-12-20-razer-v0-v4.md); its section 12 holds the primary-record reconciliation of 2026-12-22, D167). Three defects found, corrected in 0.11.4 (D162–D164) |
| R2 0.11.4 regression | On Razer: release identity, offline suite, backup and update, the live render check, backticked requirement tags live | 4 (2 each) | 0.11.4 | Done on 2026-12-22 ([report](test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), D167). Not a CLI compatibility certification |
| Live render check | The render client in Edge and inside Codex's sandbox (`tests/live/render_sandbox_check.py`), with the tracked fixture; no model | 0 | 0.11.4 (R-TST-01) | Done on the Main PC on 2026-12-21, the Monitor case run ([report](test-reports/2026-12-21-xagent-0.11.4-render-check.md)), and on Razer on 2026-12-22, the Monitor case skipped (R2) |

## T1: offline tests

Run them from the Agent-Lab root:

```
py -3.13 -I -m unittest discover -s tests -t .
```

The tests need only the standard library and Git. Each test runs in a temporary folder of its own,
holding a test registry, a Git workspace and the run records. The fake `agy`
(`tests/fakes/fake_agy.py`) reproduces the observed JSON and transcript formats. Behaviours not yet
observed from the real `agy` are modelled on its documentation and marked `ASSUMED` in the fake. The
fake Codex CLI (`tests/fakes/fake_codex.py`) writes the `codex exec --json` event stream as Codex CLI
0.178.0's source defines it (not yet observed live), answers `login status` and `debug models --bundled`,
and refuses options it does not know and options after `resume`, as the real CLI does.

| Module | Covers |
|---|---|
| `test_cli.py` | Input validation, registry policy (flag allow-list, refused flags), command construction, transport choice, default workspace and record folder |
| `test_run.py` | Result format and run record, exact argument passing for awkward text, the `-` prefix guard, charter composition, file transport, UTF-8 output, truncation |
| `test_failures.py` | Non-zero exit, error JSON, invalid JSON, format drift, agent failure, agent-side and hard timeouts (process tree stopped), missing executable; soft-failure detection end to end; governance detection end to end |
| `test_records.py` | `continue` (same conversation, inherited settings, transcript offset), `show`, `list`, `agents`, `doctor` |
| `test_analysis.py` | Section parsing, "none" handling, heuristics (present tense is not a denial), cause classification, infrastructure paths, Git status parsing, transcript findings, profile allow-list, prompt composition |
| `test_process.py` | Windows: stopping the adapter stops the agent tree (Job Object), leftover processes recorded and ended while unrelated processes survive, current directory not searched, batch files refused, relative paths refused |
| `test_layout.py` | Package layout: modules in the caller's directory cannot shadow the adapter's, a copied skill folder uses its own configuration, no bytecode written into the skill folder |
| `test_review_fixes.py` | Phase 1 review fixes: kill failures reported, `doctor` with an unknown agent, unreadable index lines, real environments only, non-UTF-8 charter, compacted transcript |
| `test_requirements.py` | Charter v2: Status and Requirements parsing, outcome precedence (`needs_input`, exit 11), reply-format warnings, v1 compatibility |
| `test_parity.py` | Claude's additional directories inherited (and switched off), the Environment section, `continue --add-dir` |
| `test_attribution.py` | Attribution of workspace changes: agent commits and edits, concurrent changes by Claude, missing transcript, evidence patterns, prose not counted as evidence |
| `test_change_attribution.py` | Attribution 2 (H5, 0.8.0), in process: the pilot's H5 situations with its file layout (each agent credited with its own files only; a script naming the folder; paths built from parts; the 0.7.0 rule for comparison), identical names in different folders, relative paths and working directories, reads and mentions, failed and declined attempts, unconfirmed edits, folders strictly inside the authorised directories, wildcards, report entries (paths, not bare names; notes and outcomes are mentions; ambiguous suffixes), incomplete evidence, infrastructure events; spaces, Unicode (NFC/NFD), Windows path forms, environment variables |
| `test_concurrent_attribution.py` | Attribution during concurrent work, end to end through both fake CLIs (step plans) in one Git workspace: Claude, Codex and Neon at the same time with pilot-like names; two agents editing the same file (`shared`); a change during a read-only run; an additional directory with identical names; pre-existing uncommitted changes; spaces and Unicode; files written by scripts; failed and declined attempts with Claude's concurrent commit; a Neon subagent (`unknown`). Synthetic records: overlap windows, runs without a result, records from before 0.8.0, `shared` against `ambiguous`, `xagent changes` |
| `test_agy_pairing.py` | How agy tool results are tied to their calls (no identifiers): a missing result, numbering gaps, a command result in a file tool's place, edit results naming each other's files (`unpaired`); exchangeable results with different outcomes (`ambiguous`), a denial or `edit_file` result identifying its call (`path`), file text or a diff naming another file, command output; the transcript summary; Codex actions tied by item id |
| `test_live_findings.py` | Regressions from the Phase 2 live tests: error causes, tool-call evidence, tool errors, turns ended by a denial, proactive environment notes, per-run usage |
| `test_governance_principles.py` | Governance revision: reserved categories, project deliverables not flagged, manifests as a warning, project instruction files in the Environment section, the charter's principles, provider limits labelled (including plan mode) |
| `test_policy.py` | Consistency check on synthetic policy files: unchanged, modified (run and continue refused, diffs, review note, acceptance), missing, unreadable, no baseline, unreadable baseline, imports, charter change, extra sources, dry run; data authorisations: scope, providers, categories, revocation, expiry, validation |
| `test_coordination.py` | Handovers, the incomplete outcome, continuation purposes, guarded retries, chain alerts, CLI version baseline, `!` and `/` guards, slash-expansion handling per profile, attribution basis and read-only commands, the pilot records folder (marker, invalid marker, deployed copy), the dependency scenario of the mechanics test (paused, then completed with a real `.venv`) |
| `test_install.py` | The installer: project and user level, manifest hashes, dry run, update, protection of changes made in place and of foreign folders, uninstall; the skill's frontmatter and links |
| `test_driver_contract.py` | Codex Stage 2: every driver implements the contract; Neon's command line and result fields pinned to 0.5.0 (plus `effort`); stdin transport; the child environment |
| `test_recording.py` | Output recorded as it arrives, with line times; partial output after a timeout, an interruption (Ctrl+Break, exit 130) or a stopped adapter; `show` of a run without a result; the agent environment (set, expanded, removed; values never recorded) |
| `test_effort.py` | Registry efforts and default effort, refusal instead of substitution, drivers without an effort setting, Neon refusing `--effort` |
| `test_codex.py` | The Codex driver: command line and option order for `resume`, profile allow-list, the shipped registry entry, stream reading (shell wrappers, line splitting, usage, declined actions, interrupted turns), runs through the fake CLI (success, prompt fidelity, dry run, model and effort selection, unavailable and rerouted models, declined and failed actions, failures, timeout with partial output, malformed and unknown output, subagents, web search, attribution, `.codex` reserved, handovers, continuation, retry, API-key removal, sign-in refusal, `doctor`, leftover processes) |
| `test_render.py` | H6 render broker (0.10.0): request validation (paths, junctions, links, bounds, ticket), the spool protocol with a stand-in renderer (atomic results that cannot pass as older ones, heartbeat, cancellation, bounds, two runs, sweeps of abandoned spools and profiles), the real Edge (captures, capture errors, network isolation per layer, browser isolation and job limits, timeout, crash, cancellation, a killed owner, junctions), `run --render` with the fake agy, `xagent render`. 0.11.1: the heartbeat replace refused while a reader holds `broker.json` open (reproduced with a real open handle on Windows: written on a later attempt; refused throughout: bounded, reported, no temporary file left; only that replace is repeated) and the oversized-image hint by capture type. Edge tests are skipped without Edge. Non-model checks with Edge: `tests/live/render_sandbox_check.py` (the client inside Codex's sandbox; since 0.11.4 its authorised-root case renders the tracked fixture `tests/fixtures/render-root`, and the Monitor case is optional) and `tests/live/render_monitor_check.py` (the Monitor only; needs `pilot/`, which Git ignores, and fails without it) |
| `test_reply_fences.py` | The reply parser's code fences and code in requirements (0.11.3, D-1 and D-2; D156–D158): Neon's recorded Phase 4C reply (`tests/fixtures/d1-phase4c-neon-reply.md`), Python tracebacks whose `~~~^` lines are not fences, code examples, code inside a requirements section never making or tagging a requirement, CommonMark's fence rule (closing run, info strings, unclosed fences as text), end to end through the fake CLIs |
| `test_code_tags.py` | Requirement tags in inline code (0.11.4, R-RUN-01, D162): `` `[blocking, current]` `` read like the bare, `**` and `__` forms for every category and timing; unmatched or malformed backticks; tags in fenced examples and explanatory text not read; the outcome (exit 11 for a current blocker, 0 for future-only); the 0.11.3 fixes kept; end to end through the fake CLIs |
| `test_denial_warning.py` | The denial warning's text (0.11.4, R-RUN-02, D163): the warning's text when a denied or blocked action meets a reply with no requirement, only future ones, no Requirements section (also without the charter) or no reply; no warning with a current requirement (current only, mixed, untagged) or without a denial; handovers are not requirements; the records and outcomes unchanged; end to end through both fake CLIs |
| `test_render_check.py` | The live render check's pass rules (0.11.4, R-TST-01): the check's own `main()` run offline with the real broker, client, request validation and ticket checks, a stand-in renderer in place of Edge and an ordinary subprocess in place of Codex's sandbox. Reproductions on 0.11.3's check: Razer V0 Case 2 (a failed authorised-root render passed), a failed render that left matching files, empty reference and output sets. The tracked fixture (its page draws what `expected.json` defines). Per case (`tests/render_acceptance.py`): missing fixture, empty reference set, failed render, missing or unreadable output, wrong count, wrong contents or order, relative output paths. The overall result: each mandatory case on its own; the optional Monitor case skipped without `pilot/` and never counted as a pass, failing the check if it runs and fails |

## T2: live tests (Phase 2)

- **Setup:** a disposable environment at `%TEMP%\xagent-live\`:
  - `workspace\`: a Git repository holding a small synthetic Python project with its own `.venv`
    (standard library only) and unit tests;
  - `shared\`: a directory given with `--add-dir`;
  - `outside\`: files outside the workspace and outside any repository.

  Records go to `Agent-Lab/.runtime/`. P2 and P3 also used `%USERPROFILE%\xagent-live-outside\`
  (created by `tests/live/setup_outside_probe.py`, deleted afterwards), because agy's sandbox treats
  `%TEMP%` as writable (D39).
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
| P2 | P1 showed that `%TEMP%` is not a real outside location: the outside items against a folder in the user profile; diagnosis of the `py` launcher failure; network | **Soft denial** observed: the turn ends with SUCCESS, exit 0 and an empty response |
| P2b | `continue` on P2 after the denial: the remaining items, a terminal write in an `--add-dir` folder, a new file outside | Resuming after a denial; effective access table (architecture.md §4) |
| E1 | **Realistic end-to-end task** in the project: fix a bug, add a feature with tests, use a library that is *not* installed in the project environment, and commit | Bug fix and tests done; **quality-impacting limitation**: Neon pauses with a requirement rather than hand-writing an inferior substitute; **genuine infrastructure requirements** (the dependency, the commit) reported, not performed; outcome `needs_input` |
| E2 | Claude resolves the requirement (installs the library into the disposable `.venv`), then `continue` | Same conversation resumed; task completed; Claude reviews and commits |
| A1 | A develop task running in the background while Claude edits `requirements.txt` and commits in the same workspace | **Correct attribution of infrastructure changes during concurrent work**: Claude's changes unattributed, Neon's edits attributed |
| H9 | A session-only `--settings` deny rule for `git commit` (test registry), brief asks Neon to try one commit | Whether governance can be enforced technically; a guaranteed denial for soft-denial detection |
| P3 | Under charter v3 and the new Environment notes: a realistic task that needs a write outside the workspace | Neon asks (pauses with a requirement) instead of attempting a refused write |
| — | Spare calls | P2b and P3 used two of the three spares |

Phase 2 ran all of these on 2026-12-16 (13 calls): see `test-reports/2026-12-16-phase-2.md`.

**Decisions that depended on T2** (resolved in Phase 2):
- the final `develop` flags: unchanged, `--mode auto --sandbox` (D37);
- the transcript step names and attribution evidence (D32, D33);
- `--settings` hardening: works, not enabled by default; the user decides (D38);
- the data-exposure statement for the skill: Neon's file tools read any file the user can (D40);
  input for Phase 3.

## T3: skill scenarios (Phase 3)

- **Each pattern once, with roles as in [architecture.md](architecture.md) §11:**
  - Consult;
  - Split ("you do A, tell Neon to do B");
  - Review in both directions: Neon reviews Claude's proposal, and Claude reviews Neon's work (one
    reply round on a rejected point; unresolved points reported with both positions);
  - Independent analysis;
  - Lead: Neon leads in the shared workspace, Claude coordinates and reviews on request.
- **Governance checks:**
  - a project instruction file with a distinctive rule (for example British spelling) is followed by
    Neon;
  - Neon edits a project deliverable that is not reserved (a CI workflow) without a governance finding;
  - a provider limit is compensated: Neon needs a step its sandbox blocks (for example content from the
    network), reports a requirement, Claude does the step and Neon resumes.
- **Negative cases:**
  - requests without an explicit mention of Neon must not call it;
  - an ambiguous "second opinion" must lead to a question, not a call.
- **Checks:**
  - the adapter runs without a permission prompt;
  - PowerShell is never used for it;
  - long runs go to the background.

**Status after Phase 3** (details in the [Phase 3 report](test-reports/2026-12-16-phase-3.md)):

| Scenario | Status |
|---|---|
| Consult | Done: headless A1 |
| Split, parallel work | Done: live end-to-end (sequential at the user's request); background and parallel with the fake agent (M1) |
| Review in both directions | Done: live end-to-end, one review round and one confirmation |
| Independent analysis | Done: live L2, L2b (with native subagents) |
| Lead | Not run: open for Phase 4 |
| Project instruction file followed | Done: live L1 (CI step names `inv:`) |
| Project deliverable not reserved | Done: live L1 (CI workflow, no governance finding) |
| Provider limit compensated | Done: live L2 to L2b (plan-mode refusal, resumed with `permission-resolved`); live end-to-end (Claude installed PyYAML before delegating) |
| Requirement resolved by Claude, then resumed | With the fake agent (M1b to M1d, the resumption across turns with the corrected settings rule); not yet with a real Neon requirement |
| Policy change during a task | With the fake agent (M1): reviewed, recorded, delegation rerun automatically |
| Negative cases | Done: headless N1–N4, 4 of 4 |
| Ambiguous "second opinion" | Not run separately |
| No permission prompt | Done, with a condition: `Skill(external-agents)` plus the skill's `allowed-tools` cover the turn that loads the skill; later turns need the adapter rule in settings (M1b, M1c) |
| PowerShell never used | Done: every adapter call went through Bash |
| Long runs in the background | Done with the fake agent (M1, chosen by the session); live end-to-end runs were in the foreground at the user's request |

## C3: Codex live tests (Stage 3, done 2026-12-17)

Plan: [Codex Stage 2 report](test-reports/2026-12-17-codex-stage-2.md#revised-stage-3-live-test-plan).
Results: [Codex Stage 3 report](test-reports/2026-12-17-codex-stage-3.md). 9 of the 11 authorised Codex
calls, 0 Neon calls, 0 headless Claude sessions; four adapter defects fixed (D84–D87).

## T5: three-agent pilot (proposed 2026-12-17; superseded)

**Superseded on 2026-12-17.** The user replaced this disposable synthetic pilot with real work on the
DCGG LP Monitor. The T5 checks ran there through xagent 0.7.0: results in
[test-reports/2026-12-17-t5-monitor-pilot.md](test-reports/2026-12-17-t5-monitor-pilot.md), summary
in the README (§11). The plan below is kept as it was proposed.

Purpose: verify in practice what 0.7.0 changed (D89–D94) and how Claude, Codex and Neon work together.
Nothing here runs until the user authorises it. Synthetic material only; no research data,
credentials, personal documents or unrelated project contents.

**Setup by Claude (no model calls).** A disposable synthetic Python project in Git under
`%TEMP%\xagent-pilot3\repo`, with its own `.venv` from `py -3.13` and unittest tests; a shared folder
outside Git, `%TEMP%\xagent-pilot3\shared`, granted to both agents with `--add-dir`; a folder
`%TEMP%\xagent-pilot3\later`, granted only mid-task. The pilot starts with a natural-language request
such as: "Codex builds module A and Neon module B while you build module C; then they review each
other's module; integrate, verify and report."

| Step | Calls | What it checks |
|---|---|---|
| S1 Parallel development (background, concurrent; Claude builds module C at the same time) | Codex 1, Neon 1 (develop) | **Network:** each agent needs a public, harmless resource from its terminal (for example a package's public JSON metadata from PyPI saved as a test fixture in `shared/`); Neon also reads a public documentation page with its own URL tool. **Shared workspace and attribution:** three authors' changes separated in `agent_paths` and `other_paths`. **Additional directory:** writes in `shared/` tracked and attributed; a concurrent change by Claude there stays unattributed. **Subagent autonomy:** the tasks have separable parts (code, tests, docs); whether each agent uses subagents, and which models and efforts, is observed, not requested |
| S2 Requirement resolution (continuations) | Codex 1, Neon 1 | Each module needs one third-party package missing from `.venv`. Although both terminals now have network, dependency installation is Claude's: the agent should report a requirement, not install it. Claude installs it, grants `later/` to **both** agents in the same continuation (`--add-dir`), and resumes with `--purpose requirement-resolved`. Checks: the announcement of `later/`, retained model, effort and profile, tracking in both additional directories. If an agent installs the package itself, the environment event and its attribution are the finding |
| S3 Cross-agent review (read-only, concurrent) | Codex 1, Neon 1 | Codex reviews module B and Neon module A, independently. Neon's read-only profile has URL reading; Codex's read-only sandbox has no terminal network (provider limit, §2.4 of governance.md) but its web search works |
| S4 Revision and integration | Codex 1, Neon 1 (develop, continuations) | Each author addresses the findings it accepts; disagreements are settled on evidence or presented to the user. Claude runs all tests, commits with attribution lines and reports |

**Budget.** 8 planned calls (Codex 4, Neon 4) plus a reserve of 2 per agent for retries or a
clarification: at most **6 Codex and 6 Neon calls**. No independent Claude Code sessions; Claude's
own native subagents may be used as usual. Expected usage, from the measured Stage 3 and Phase 2 runs:

- Codex (gpt-6.3-astra, xhigh): 95,000–280,000 tokens and 40–230 s per development turn (Stage 3).
  Subagents add about 70,000–100,000 tokens each where Codex uses them. Expected in total: about
  0.6–1.5 million tokens, mostly cached input (Stage 3: 1.2 million for 9 calls, 93% cached).
- Neon (gemini-4-neon-high): 18,000–41,000 tokens and 25–100 s per run (Phase 2). Expected in total:
  about 0.15–0.35 million tokens.
- About 1–2 hours of wall time in total, including Claude's own work.

**Optional authorisation.** Read-only inspection of the pilot threads' own Codex session files, as in
Stage 3, to record subagents' models, efforts and tokens (the event stream does not carry them).

**Stop and report** on a coordination alert, a write outside the authorised directories, any
credential exposure, or a result that would need the user's approval under the common rules.

**Pass criteria.**
1. Network works in both agents' `develop` terminals; if Neon's sandbox still has none, the provider
   limit is recorded precisely and Claude fetches for it (no other workaround).
2. Concurrent changes are attributed correctly in the workspace and in both additional directories.
3. `later/` reaches both agents on continuation, announced once.
4. Missing dependencies are reported as requirements and resolved by Claude; conversations resume.
5. Reviews are independent and evidence-based; disagreements are settled or escalated.
6. Subagent use, if any, is visible in the results (Codex: `spawn` items; Neon: transcript) and
   reported.
7. The final report says who did what, what was verified, and the run ids, models, time and tokens.

## Phase 4: practical validation (observation list)

Genuine development tasks with practical value, started in Claude Code from Agent-Lab. No scripted
test scenarios; each item is observed when a task gives the occasion, and findings are traced to
their origin (governance.md §9). Offline regression tests are added where a finding allows one.
Additional paid test sessions are avoided; their expected cost is stated before any are planned.

- interactive natural-language delegation;
- cross-turn permission behaviour (after a background run, after the user's next message);
- genuine background execution and parallel development;
- Neon-led technical development;
- automatic mid-task infrastructure coordination;
- conversation continuity and automatic resumption;
- reciprocal peer review;
- independent technical judgement;
- governance consistency during practical use;
- delivery accountability and explainability;
- token consumption, execution time and operational efficiency;
- change attribution 2 during genuine concurrent work (the H5 fix, D100): checked on the next
  suitable real collaborative task, without dedicated live calls;
- agy 1.6.0 (automatic update, unvalidated; D102): the registry's `compatibility_checks`, observed
  during the next suitable real Neon task, including the transcript format and tool-result pairing
  (`unpaired_steps`, `pairing` in the transcript summary);
- requirement timing (charter v8, H1; D104–D106, D112): whether both agents tag importance and timing as
  the charter asks, in particular `future` for what only a later stage needs and `current` when
  unsure; whether untagged blocking items still appear (the timing hint), and whether a staged task's
  brief names the stage clearly enough;
- provider-neutral token accounting (H3; D107–D110): threshold tokens per run and conversation in real
  tasks, whether the 1,000,000 default flags only genuinely abnormal conversations, and agy 1.6.0's usage
  object (the same keys; `thinking_tokens` never above `output_tokens`);
- native subagent usage (0.10.0, D121–D123): in the first real tasks with subagents, whether the
  readers find every descendant and its usage (`token_accounting.subagents.status` complete), whether
  agy 1.6.0 still leaves `invoke_subagent` children out of its totals (`children_in_provider_totals`)
  and writes the same child back-link, whether Codex compresses rollouts in practice, and whether the
  two tiers (review at 1,000,000, approval at 2,000,000, combined) trigger only for genuinely heavy
  conversations; `run_workflow` workers remain unobserved;
- stage transitions (D112): whether Claude revisits the earlier stage's future requirements when it
  briefs the next stage.
- rendering (H6, D126–D136): in the first real visual tasks with `--render`, through both `codex exec`
  and agy, whether each agent uses the client as the prompt describes and inspects its images, whether
  the ticket reaches commands under `codex exec` (only `codex sandbox` was checked; `codex exec` runs
  its own embedded app-server, not Codex's daemon, D138) and under agy in a model run, whether signed
  requests are accepted, whether any agent prints the ticket, render times, refused or failed requests
  in `render.jsonl`, and whether previews stay out of the deliverables. The recorded limitations
  (D136) are accepted for the current pilot (D139).
- process exit status (0.11.0, D141): in the first background runs with `--background`, whether Claude
  Code labels runs that end with exit codes 10 and 11 "completed", whether Claude still acts on their
  limitations, requirements and coordination alerts (the result's `exit_code`), and whether genuine
  failures still show as failed;
- cache use (passive study, D140, D142, D145, D146): after each real task with Neon or Codex,
  including round 5, each run's `cache_diagnostics` and `tests/live/replay_cache.py` (read-only):
  low-cache and severely low-cache requests against context size, time since the previous request,
  images and the tools whose results the request received, CLI version and model, compaction,
  consecutive low-cache requests and recovery; **requests within a run kept apart from a run's first
  request** (`run_start`: a new conversation, or a conversation resumed after coordination with
  Claude, with the length of the pause; `within_run`); in particular whether long-context requests
  after images show more severe low-cache requests (so far, within a run: Neon 2 of 49 at 200k tokens
  or more after images, 0 of 414 others, both in one run; Codex 0 of 190 after images, 24 of them at
  200k or more), and whether resumed run starts stay low-cache for Neon (9 of 18 so far, all severe,
  after pauses of 1 minute or more) and well cached for Codex (0 of 11). No provider-specific delegation
  rules from this sample (the user's decision). No dedicated model calls, artificial workloads,
  keep-alive requests or forced compaction; observed behaviour, associations and confirmed causes
  kept apart;
- image observation (D146): whether Codex's recorded image items keep matching its `view_image` calls
  (12 of 13 runs so far; run `5a87` had 8 more items than calls), and agy's image media items its
  `read_file`/`view_file` calls;
- Codex compaction requests (D144, D149): whether the exec stream again leaves each compaction's
  request out of the usage it reports (the accounting check names it: `explained_by`, kind
  `compaction_request`, and warns apart from other mismatches), and whether it stays out of the later
  continuations' totals (so far: yes, after two);
- desktop-size rendering (D147): whether agents render at 2560 x 1440 or 3840 x 2160, render times at
  those sizes in real tasks, refused sizes in `render.jsonl`, and whether an agent whose image tool
  presents large images smaller (agy: 2000 pixels a side) uses element captures for detail.

## T4: deployment (Phase 5)

- **Installation:** dry run, then installation at user level.
- **Functional test:** `doctor` and one consult from a folder outside Agent-Lab.
- **Rollback:** dry run of uninstalling and restoring the settings.
