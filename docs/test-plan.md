# Test plan

| Level | What | Agent calls | Phase | Status |
|---|---|---|---|---|
| T1 offline | Adapter, skill files and installer against a fake `agy`, a fake Codex CLI and synthetic policy files | 0 | 1, 1.5, 2, governance, 3, Codex Stage 2 | Done: 360 tests after H5 (0.8.0) ([report](test-reports/2026-12-17-h5-attribution.md)). At 0.11.4: 662 tests, 661 passed, 1 skipped (a symbolic-link test), on a clean checkout on the Main PC (D166) and on Razer (D167). 0.12.0 candidate (part 1, D168–D172; committed in `5a06856`): 716 tests, 715 passed, 1 skipped, in the working tree on the Main PC; after the review corrections (B2): 753 tests, 752 passed, 1 skipped; after control and monitoring (B2.1): 770 tests, 769 passed, 1 skipped; after the final consolidation (D169): 807 tests, 806 passed, 1 skipped; after the Stage B3 corrections (D171): 822 tests, 821 passed, 1 skipped; after the review's indented-heading correction (D171): 824 tests, 823 passed, 1 skipped; after the B4 corrections (D172): 855 tests, 854 passed, 1 skipped; after the corrections of the maintainer review (D184–D188): 911 tests, 910 passed, 1 skipped; after the final corrective pass (D189, D190): 942 tests, 941 passed, 1 skipped, run in parts (see T1 below); with the `codex-lab` launcher (D194): 958 tests, 957 passed, 1 skipped, run in parts in the same way. After the last adjustments of the launcher (D195) its 16 tests were run again, in the working tree and from a clean checkout: all passed. The complete suite was not repeated; with the installer (D196–D198): 1,017 tests, 1,016 passed, 1 skipped, run in parts. After the correction of D199 the 86 tests of the installer and the launcher, three of them new, were run again, in the working tree and from a clean checkout: all passed. The complete suite was not repeated; with the dedicated Codex environment (D200–D202): 1,045 tests, 1,044 passed, 1 skipped, run in parts. That is the tree before the corrections of D203, after which the affected modules were run again, not the complete suite: that follows in stage 7. After the separation from the Monitor pilot (D204) the suite has 1,048 tests: four retired, one new. The 331 tests of the 15 modules concerned were run, in the working tree and in a clean checkout without any Monitor material: 330 passed, 1 skipped. The complete suite follows in stage 7. With the portable governance (D206, D207) it has 1,063 tests; the 848 tests of the 43 modules concerned were run: all passed. With the user's shared rules (D208), on the final candidate with both changes: 1,084 tests, 1,083 passed, 1 skipped, run in parts (12 modules at a time, then the two render modules by themselves). With the review of what is shared (D210) it has 1,085 tests. The documentation, the name and the licence (D211–D215) changed texts only: the 405 tests of the 17 modules concerned were run, 404 passed, 1 skipped; one render test had first ended with an error at its own read (R-TST-04). After the change of agy's help text in the test data (D216), 455 tests of 24 modules that read it or start the stand-in for agy were run: all passed. The complete suite on the release candidate, from clean checkouts in stage 7 (D218): 1,085 tests, 1,084 passed, 1 skipped, once in parts and once in one process ([report](test-reports/2026-12-25-papercopter-0.12.0-candidate.md)) |
| T2 live contract and headless permissions | Adapter against the real `agy` and Neon, in a disposable workspace | about 14 | 2 | Done: 13 calls ([Phase 2](test-reports/2026-12-16-phase-2.md)) |
| T3 skill scenarios | Natural-language activation, permissions and collaboration through the skill | about 6 | 3 | Done ([Phase 3](test-reports/2026-12-16-phase-3.md)) |
| C3 Codex live | Codex driver against the real Codex CLI, in a disposable workspace | 9 of 11 Codex authorised | Codex Stage 3 | Done ([report](test-reports/2026-12-17-codex-stage-3.md)) |
| T5 collaboration | Three agents on a real product (the DCGG LP Monitor pilot) | Codex 6, Neon 7 | 0.7.0 pilot | Done ([report](test-reports/2026-12-17-t5-monitor-pilot.md)); change attribution failed, fixed in 0.8.0 |
| T4 deployment | Installation at user level, test from another folder, rollback | 1 | 5 | Superseded (noted 2026-12-22): done in Phase 4 on 2026-12-20: the rehearsal with rollback ([4A](test-reports/2026-12-20-phase-4a.md)), the user-level installation ([4B](test-reports/2026-12-20-phase-4b.md)), two independent projects in fresh sessions ([4C](test-reports/2026-12-20-phase-4c.md), partially verified, D156) and recovery from a fresh clone ([4D](test-reports/2026-12-20-phase-4d.md)). Later updates after a verified backup: 0.11.3 (D158), 0.11.4 (D166; Razer, D167) |
| T6 the real Codex CLI, through `codex-lab` and xagent | The launcher built from the repository. On Razer: start, the existing sign-in shared with xagent, interactive use. On the Main PC: replacing the installed launcher. From stage 5: the deployment report, and the MXC sandbox as xagent asks for it | About 5, short prompts | 0.12.0, stage 8 of D180 | Razer: done on 2026-12-26, one point inconclusive ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D220). Main PC: done on 2026-12-26 ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), D224). The lists are in T6 below (D194, D195, D200–D202) |
| T7 the installer on the two computers | `--user --setup`. On Razer a new installation of the skill and the launcher beside the existing Codex environment: the rehearsal, guided by Claude from the public address, before the first formal release. On the Main PC an update from 0.11.4 | 0 | 0.12.0, stage 8 of D180 | Razer: done on 2026-12-25, with a shorter request than the README's ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D220). Main PC: done on 2026-12-26 ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), D224). The lists are in T7 below (D196–D201, D211, D214) |
| T8 the portable governance with the real CLIs | The first review as the user's adoption of the framework and, apart from it, the refusal without one; the charter and the shared rules as the real agents take them up. T6's three runs are among its calls | 5, at most 7 | 0.12.0, stage 8 of D180 | Done on Razer on 2026-12-26, with five calls ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D220). The explanation at the first review was incomplete (R-GOV-12). The list is in T8 below (D206–D208, D214) |
| R1 Razer validation | xagent deployed on a second Windows computer and validated there: V0 deployment, V1 and V2 live CLI compatibility, V3 the skill end to end, V4 three analysts in parallel | V0–V3: 16 (Codex 7, Neon 9); V4: 4 (2 each) | after Phase 4D | Done on 2026-12-20, testing 0.11.3 ([V0–V4 record](test-reports/2026-12-20-razer-v0-v4.md); its section 12 holds the primary-record reconciliation of 2026-12-22, D167). Three defects found, corrected in 0.11.4 (D162–D164) |
| R2 0.11.4 regression | On Razer: release identity, offline suite, backup and update, the live render check, backticked requirement tags live | 4 (2 each) | 0.11.4 | Done on 2026-12-22 ([report](test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), D167). Not a CLI compatibility certification |
| Live render check | The render client in Edge and inside Codex's sandbox (`tests/live/render_sandbox_check.py`), with the tracked fixture; no model | 0 | 0.11.4 (R-TST-01) | Done on the Main PC on 2026-12-21, the Monitor case run ([report](test-reports/2026-12-21-xagent-0.11.4-render-check.md)), and on Razer on 2026-12-22, the Monitor case skipped (R2). In 0.12.0 it has its five mandatory cases only (D204); all five passed on Razer on 2026-12-26 (T6) |
| B4 0.12.0 targeted live validation | The 0.12.0 candidate (part 1) against the real CLIs on the Main PC: denial paths per provider, Restricted Mode with synthetic control breaks in scratch records homes, consultation and recovery, conversation continuity, passive evidence | 6 (3 each) | 0.12.0 part 1 | Done on 2026-12-23 ([report](test-reports/2026-12-23-xagent-0.12.0-b4-live.md), D172). Its findings were corrected offline afterwards and have not run live |

**What a release check may need (D205).** Of our own material, T1, the live render check and T6 to T8 need only this
repository, cloned with its tags (the installer tests update from the released 0.11.4). Besides that they need
Windows, Python with pip, and Git. Where their descriptions say so, they also need Microsoft Edge, a provider CLI with
its sign-in, or a computer to deploy to. No application, private evidence or earlier run record is among the
requirements. The scripts `replay_*.py` and `summarise.py` in `tests/live/` are not release checks: they study
recorded runs. `h7_*.py` and `setup_*.py` belong to earlier live tests and make their own synthetic folders.

**Status words** in this plan and in the reports: *implemented*, in the code; *tested offline*, covered by the offline
suite with stand-ins for the CLIs; *validated live*, exercised against the real CLI and model; *provisionally
validated*, works in tests or in partial live use, with validation in real tasks still due; *planned*, not built, or not
carried out.

## From the candidate to the first formal release (D214)

The owner's sequence. Each step that installs, publishes, signs in or calls a provider needs the owner's own go-ahead.

| Step | What | What belongs to it |
|---|---|---|
| 1 | The documentation of stage 6 is complete | Documentation checks, and the offline tests of changed texts |
| 2 | Hygiene review, and verification from a clean checkout | T1, the complete suite; [the hygiene review](#the-hygiene-review-before-publication), which continues to step 4 |
| 3 | The release candidate is prepared | Its recovery copy, with the complete development history |
| 4 | The verified candidate goes to the public default branch as one combined commit (squash merge, D216), clearly marked as a release candidate | Before the push, the last check of the hygiene review and the owner's approval. Afterwards the published pages: links, the collapsed section, the raw file |
| 5 | The deployment rehearsal on Razer, guided by Claude, from the public address and the published instructions | T7, "The rehearsal on Razer": the installation that all other checks there use |
| 6 | Deployment regression, and the live checks that apply | The rest of T7, with the update on the Main PC; T6; T8; the live render check |
| 7 | The evidence is brought together, and the documentation adjusted where necessary | The findings registers; the README's word on the tested route |
| 8 | The final release review | |
| 9 | If the validation succeeds, PaperCopter 0.12.0 is published as the first formal GitHub Release | The tag `xagent-v0.12.0` |

In D180, stage 7 is steps 2 and 3, stage 8 is steps 5 to 7, and stage 9 is steps 8 and 9. Step 4 is new.
*2026-12-25:* steps 1 to 3 are done, except for the checks that need the combined commit or GitHub (D218,
[report](test-reports/2026-12-25-papercopter-0.12.0-candidate.md), section 7).
*2026-12-26:* steps 4 and 5 are done, and so is Razer's part of step 6 ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D219, D220). The evidence from
Razer is brought together (step 7).
*Later the same day:* the Main PC's part of step 6 is done too ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), D224).

**The release engineering is complete (2026-12-26, D226).** The owner accepted the Main PC's results (D225), which
completed step 7. The final review (step 8) found no blocker, and the owner accepted it. For step 9, the released state is
fixed by its commit and the tag `xagent-v0.12.0`. The owner publishes the GitHub Release for this tag personally. That
changes nothing in the repository.

**Accepted as limitations of 0.12.0 (D223), not tested and not outstanding:** installing Python 3.13 where it is absent,
making a missing `.codex-cli` on a real computer, and the first sign-in to it. R-VER-07 and R-RUN-14 are in the backlog.

A representative real workload was part of step 6 until 2026-12-26. The owner has taken it out of the release acceptance
(D221). It is neither failed nor outstanding.

**A candidate gets no tag that begins with `xagent-v`,** because the installer takes every such tag for a release.
Without one, its reports say `development`, with the warning `not a release`. That is what steps 5 and 6 expect.

### The hygiene review before publication

The owner's brief of 2026-12-25. The review covers exactly what a push would make public, including the history that can
be reached from it. It begins in step 2, and nothing is pushed before the owner has approved its result.

| Area | What is checked |
|---|---|
| **Inventory and history** | The repository, its address, the branch, the commit and the exact refs to be pushed. The combined commit (D216) has the files of the verified candidate, byte for byte, and none of the development commits behind it. No other branch or tag goes along. Beforehand, a tested recovery copy holds the complete development history |
| **Privacy** | In all new files, paths, commit messages and metadata: credentials, personal names, addresses and account paths, machine-specific settings, real conversation ids and transcripts, research material, personal instructions, run records and logs. New exposure is told apart from what is already public and accepted. Public history is not rewritten |
| **Third-party material** | The licence and the notices are complete. Google's original descriptions are in nothing that is pushed. Synthetic test data is named as such and still does its work. Nothing foreign is included without the right to pass it on: programs, sources, recordings, images. The statement of independence is still in the README |
| **Cleanliness** | No bytecode, build output, environments, caches, scratch files, test output, installation records, local backups, superseded drafts or material of the Monitor pilot. Nothing is deleted merely because Git does not track it |
| **A first-time visitor's view** | The name, the installation instructions, links, versions, supported systems and claims agree with the candidate and with the evidence at that time. No public document depends on a file that only the owner has. Live checks that are still to come are not presented as done |
| **The last check** | Where the owner has authorised it, the actual state of the remote and a dry run of the push with the exact refs. What was reviewed is what would be published. After a correction, the checks it concerns are repeated |

The findings are sorted into blockers, corrections recommended before publication, observations for the backlog, and
limitations already accepted. This is a review of what is published, not another round of development (D191). It ends with
a short assessment of what becomes public and what stays private. Detailed results stay in the local evidence.

## T1: offline tests

Run them from the repository's root:

```
py -3.13 -I -m unittest discover -s tests -t .
```

The tests need only the standard library and Git. Each test runs in a temporary folder of its own,
holding a test registry, a Git workspace and the run records. The fake `agy`
(`tests/fakes/fake_agy.py`) reproduces the observed JSON and transcript formats. Behaviours not yet
observed from the real `agy` are modelled on its documentation and marked `ASSUMED` in the fake. The
fake Codex CLI (`tests/fakes/fake_codex.py`) writes the `codex exec --json` event stream as Codex CLI
0.178.0's source defines it (confirmed live in Codex Stage 3, 2026-12-17), answers `login status` and
`debug models --bundled`, and refuses options it does not know and options after `resume`, as the real
CLI does. From 0.12.0 both fakes also log every invocation by kind (version, help, login, catalog,
models, run) to a calls file, answer plain help with **synthetic** listings in the style of their CLI
(variants: complete, generic, argument parsing cut short, an option missing, failing, and one that
would start a task if given a prompt), and can change their own copy at a chosen call to make a new
build of the same version. Their help texts are not the real CLIs' help: a pass against them says
nothing about the real formats. Since B3 the fake agy's help has the layout of the real one (D171); its
descriptions are our own (D216). Since B4
both can replay a recorded run (`FAKE_CODEX_SCENARIO=replay` with `FAKE_CODEX_REPLAY`,
`FAKE_AGY_SCENARIO=replay` with `FAKE_AGY_REPLAY`): the events or transcript steps, the stderr and, for
writes the record shows succeeding, the files themselves; `FAKE_CODEX_STDERR` adds log lines to any
Codex scenario (D172). Both refuse a scenario name they do not know (exit 2), so that a mistyped name
cannot pass as an ordinary run (R-TST-03).

The `codex-lab` launcher has a stand-in of its own (`tests/fakes/invocation_probe.py`), which reports how it
was started. The tests start it directly and through a launcher that they build in a temporary folder, and
compare the two. They also need pip, which a standard Python installation includes, and are skipped without it.
The same goes for the tests of the unified set-up. All tests of the installer have user folders and a `PATH` of
their own (`InstallerSandbox`), and refuse to run if a launcher outside their folder is within reach. The version
they update is the released 0.11.4, taken from its tag and installed with its own installer. The tests with the
Codex stand-in have user folders of their own as well, with a dedicated environment that holds the standard
configuration (0.12.0, D201): neither the Codex CLI nor the launcher of the computer is within reach.

**Two ways to run it, and intermittent failures (D192, D218).** The command above runs everything in one process, one test
after the other. On the Main PC that takes about 26 minutes for 1,085 tests. Running in parts takes about five and a half
and counts just as much, also for a release, if it is done like this:

1. every module in a process of its own (`-p test_NAME.py`), several at a time, the longest ones by test class
   (`-k "*.test_NAME.CLASS.*"`);
2. afterwards the two render modules, `test_render.py` and `test_render_check.py`, by themselves, one after the other;
3. at the end, the tests named in the logs (`-v`) are compared with the complete list from Python's test loader: each of
   them exactly once.

The render modules do not run beside many other tests, because they watch a real Edge, and a busy computer disturbs
that. Of 13 complete runs from 23 to 25 December that had them among many tests at a time, five had one failure each:
three from R-TST-04, one from R-RUN-10, one for a reason that is not established
([maintainer review](assessments/2026-12-23-infrastructure-maintainer-review.md), sections 4.2 and 6.2). In one process,
neither finding shows in the 21 recorded runs since 21 December. That does not rule them out, and runs that passed do
not cancel the failures. In every case:

- a result says how the suite was run;
- an intermittent failure is recorded, with its test, its conditions and, where known, its cause;
- a test is repeated to find a cause, never merely to obtain a pass, and every result is kept.

**A substitute user profile** (`USERPROFILE`) shows that nothing below the real one is needed. For the render module its
folder has to contain `AppData\Local` and `AppData\Roaming`. Otherwise the real Edge ends at once, or hangs at its first
start until the time limit. That happened on 2026-12-24, was reproduced, and says nothing about the code.

**The temporary folder** for a test run needs a short path, because files in it otherwise exceed Windows' limit of 259
characters, and no `xagent.pilot.json` in a folder above it. Both cause failures that say nothing about the code (seen on
2026-12-25).

| Module | Covers |
|---|---|
| `test_cli.py` | Input validation, registry policy (flag allow-list, refused flags), command construction, transport choice, default workspace and record folder; the minimum Python version, and that the documents name the same one (0.12.0, D187) |
| `test_run.py` | Result format and run record, exact argument passing for awkward text, the `-` prefix guard, charter composition, file transport, UTF-8 output, truncation |
| `test_failures.py` | Non-zero exit, error JSON, invalid JSON, format drift, agent failure, agent-side and hard timeouts (process tree stopped), missing executable; soft-failure detection end to end; governance detection end to end |
| `test_records.py` | `continue` (same conversation, inherited settings, transcript offset), `show`, `list`, `agents`, `doctor` |
| `test_analysis.py` | Section parsing, "none" handling, heuristics (present tense is not a denial), cause classification, infrastructure paths, Git status parsing, transcript findings, profile allow-list, prompt composition |
| `test_process.py` | Windows: stopping the adapter stops the agent tree (Job Object), leftover processes recorded and ended while unrelated processes survive, current directory not searched, batch files refused, relative paths refused |
| `test_layout.py` | Package layout: modules in the caller's directory cannot shadow the adapter's, a copied skill folder uses its own configuration, no bytecode written into the skill folder |
| `test_review_fixes.py` | Phase 1 review fixes: kill failures reported, `doctor` with an unknown agent, unreadable index lines, real environments only, non-UTF-8 charter, compacted transcript |
| `test_requirements.py` | Charter v2: Status and Requirements parsing, outcome precedence (`needs_input`, exit 11), reply-format warnings, v1 compatibility |
| `test_requirement_timing.py` | Importance and timing of requirements (0.9.0, charter v8, H1): tags in any order, conflicting tags read conservatively, only current requirements affecting the outcome, the pilot's planning calls as a regression, end to end through both fakes, what the charter and the skill say |
| `test_parity.py` | Claude's additional directories inherited (and switched off), the Environment section, `continue --add-dir` |
| `test_additional_dirs.py` | Change tracking in additional directories (0.7.0): which of them are compared on their own (covered, nested and adapter folders are not scanned twice), file metadata outside Git, Git snapshots limited to the directory, too many files reported, infrastructure recognised wherever it is, attribution by evidence end to end |
| `test_permission_parity.py` | Permission parity (0.7.0, D89): the shipped profiles give both agents' `develop` terminals network and keep their sandboxes; which session settings a profile may pass to agy; what the Environment section says about network |
| `test_attribution.py` | Attribution of workspace changes: agent commits and edits, concurrent changes by Claude, missing transcript, evidence patterns, prose not counted as evidence |
| `test_change_attribution.py` | Attribution 2 (H5, 0.8.0), in process: the pilot's H5 situations with its file layout (each agent credited with its own files only; a script naming the folder; paths built from parts; the 0.7.0 rule for comparison), identical names in different folders, relative paths and working directories, reads and mentions, failed and declined attempts, unconfirmed edits, folders strictly inside the authorised directories, wildcards, report entries (paths, not bare names; notes and outcomes are mentions; ambiguous suffixes), incomplete evidence, infrastructure events; spaces, Unicode (NFC/NFD), Windows path forms, environment variables |
| `test_concurrent_attribution.py` | Attribution during concurrent work, end to end through both fake CLIs (step plans) in one Git workspace: Claude, Codex and Neon at the same time with pilot-like names; two agents editing the same file (`shared`); a change during a read-only run; an additional directory with identical names; pre-existing uncommitted changes; spaces and Unicode; files written by scripts; failed and declined attempts with Claude's concurrent commit; a Neon subagent (`unknown`). Synthetic records: overlap windows, runs without a result, records from before 0.8.0, `shared` against `ambiguous`, `xagent changes` |
| `test_agy_pairing.py` | How agy tool results are tied to their calls (no identifiers): a missing result, numbering gaps, a command result in a file tool's place, edit results naming each other's files (`unpaired`); exchangeable results with different outcomes (`ambiguous`), a denial or `edit_file` result identifying its call (`path`), file text or a diff naming another file, command output; the transcript summary; Codex actions tied by item id |
| `test_live_findings.py` | Regressions from the Phase 2 live tests: error causes, tool-call evidence, tool errors, turns ended by a denial, proactive environment notes, per-run usage |
| `test_governance_principles.py` | Governance revision: reserved categories, project deliverables not flagged, manifests as a warning, project instruction files in the Environment section, the charter's principles, provider limits labelled (including plan mode). 0.12.0 (D206): what xagent reads from a reply that is put together from the charter's own words |
| `test_policy.py` | Consistency check on synthetic policy files: unchanged, modified (run and continue refused, diffs, review note, acceptance), missing, unreadable, no baseline, unreadable baseline, imports, charter change, extra sources, dry run; from 0.12.0 (D206) a global CLAUDE.md that is absent from the start, appears, changes or disappears, and an optional file that cannot be read; data authorisations: scope, providers, categories, revocation, expiry, validation |
| `test_coordination.py` | Handovers, the incomplete outcome, continuation purposes, guarded retries, chain alerts, CLI version baseline, `!` and `/` guards, slash-expansion handling per profile, attribution basis and read-only commands, the pilot records folder (marker, invalid marker, deployed copy), the dependency scenario of the mechanics test (paused, then completed with a real `.venv`) |
| `test_install.py` | The installer with the skill alone: project and user level, manifest hashes, dry run, update, protection of changes made in place and of foreign folders, uninstall; the skill's frontmatter and links. From 0.12.0 (D197) also: an identical package is left untouched, contents and not version numbers decide, a damaged manifest, ordinary file permissions, other skills, settings and rules kept, no pip needed; what `readiness` reports, and that it starts no copy that was changed (D199); the identity of the package (release, development, modified, no Git) in a small Git repository; an update from 0.11.4, and the way back with its own installer |
| `test_install_recovery.py` | When installing the skill goes wrong (0.12.0, R-INS-01, D197): a terminal or an editor uses the installed skill, a rename is refused, the new version is not in order before or after it is moved in, the way back fails or gives other files, the old copy cannot be deleted; the installer killed at four points, then a dry run and the next run; a state that is not clear; two installers at once; a linked `skills` folder; a refusal that passes by itself |
| `test_driver_contract.py` | Codex Stage 2: every driver implements the contract; Neon's command line and result fields pinned to 0.5.0 (plus `effort`); stdin transport; the child environment |
| `test_recording.py` | Output recorded as it arrives, with line times; partial output after a timeout, an interruption (Ctrl+Break, exit 130) or a stopped adapter; `show` of a run without a result; the agent environment (set, expanded, removed; values never recorded) |
| `test_effort.py` | Registry efforts and default effort, refusal instead of substitution, drivers without an effort setting, Neon refusing `--effort` |
| `test_codex.py` | The Codex driver: command line and option order for `resume`, profile allow-list, the shipped registry entry, stream reading (shell wrappers, line splitting, usage, declined actions, interrupted turns), runs through the fake CLI (success, prompt fidelity, dry run, model and effort selection, unavailable and rerouted models, declined and failed actions, failures, timeout with partial output, malformed and unknown output, subagents, web search, attribution, `.codex` reserved, handovers, continuation, retry, API-key removal, sign-in refusal, `doctor`, leftover processes) |
| `test_token_accounting.py` | Token accounting (0.9.0, H3): one threshold figure for the two CLIs' different usage reports, cached input left out, missing counts reported and never invented, the two alert tiers, end to end through both fakes |
| `test_subagent_accounting.py` | Usage of native subagents (0.10.0, H3): both readers on synthetic records (nested, repeated, missing and foreign children), the agent's own, the subagents' and the combined figures kept apart, the two tiers gating continuations |
| `test_cache_diagnostics.py` | Read-only cache diagnostics (0.11.0, D142–D146): the figures, both request readers, the run's start and compaction requests reported apart, no rollout read outside the Codex home (D143), accounting, outcome and exit code unchanged |
| `test_background_exit.py` | `--background` (0.11.0, D140, D141): the process exit status apart from the semantic outcome for each kind of result, refusals before a run, continuations and retries, both agents |
| `test_h7_directory_access.py` | Directories granted when a Neon conversation is resumed (0.10.0, H7): session write rules for exactly the authorised directories, refused writes behind exit code 0, requests to leave the terminal sandbox |
| `test_render.py` | H6 render broker (0.10.0): request validation (paths, junctions, links, bounds, ticket), the spool protocol with a stand-in renderer (atomic results that cannot pass as older ones, heartbeat, cancellation, bounds, two runs, sweeps of abandoned spools and profiles), the real Edge (captures, capture errors, network isolation per layer, browser isolation and job limits, timeout, crash, cancellation, a killed owner, junctions), `run --render` with the fake agy, `xagent render`. 0.11.1: the heartbeat replace refused while a reader holds `broker.json` open (reproduced with a real open handle on Windows: written on a later attempt; refused throughout: bounded, reported, no temporary file left; only that replace is repeated) and the oversized-image hint by capture type. 0.12.0 (D204): `xagent render` draws the tracked fixture `tests/fixtures/render-root` in the real Edge, from an authorised folder outside the workspace: script file, query, three canvases in order, every pixel. Edge tests are skipped without Edge. The live check without a model, `tests/live/render_sandbox_check.py`, draws the same fixture with the client inside Codex's sandbox |
| `test_workspace_guard.py` | `continue` and `retry` only from the run's own project, or with `--workspace` naming it (0.11.2, G1): refused before anything is launched or recorded, both agents |
| `test_reply_fences.py` | The reply parser's code fences and code in requirements (0.11.3, D-1 and D-2; D156–D158): Neon's recorded Phase 4C reply (`tests/fixtures/d1-phase4c-neon-reply.md`), Python tracebacks whose `~~~^` lines are not fences, code examples, code inside a requirements section never making or tagging a requirement, CommonMark's fence rule (closing run, info strings, unclosed fences as text), end to end through the fake CLIs |
| `test_code_tags.py` | Requirement tags in inline code (0.11.4, R-RUN-01, D162): `` `[blocking, current]` `` read like the bare, `**` and `__` forms for every category and timing; unmatched or malformed backticks; tags in fenced examples and explanatory text not read; the outcome (exit 11 for a current blocker, 0 for future-only); the 0.11.3 fixes kept; end to end through the fake CLIs |
| `test_denial_warning.py` | The denial warning's text (0.11.4, R-RUN-02, D163): the warning's text when a denied or blocked action meets a reply with no requirement, only future ones, no Requirements section (also without the charter) or no reply; no warning with a current requirement (current only, mixed, untagged) or without a denial; handovers are not requirements; the records and outcomes unchanged; end to end through both fake CLIs |
| `test_compat_launch.py` | CLI compatibility at launch (0.12.0, D168), end to end through the fake CLIs with call counts: the four-line brief and its heading; first use (agy 0/6; Codex 2/8 only when sign-in and catalog both passed); a new build held at the help check before the status or catalog check, never shown with coverage or Health OK; help that cuts argument parsing short, generic help, missing options, failing help and a fake that would start a task if given a prompt; no task argument in any check; version absent from the registry; unreadable version; same-version replacement; reassessment after a change during the checks, and once more after a change just before dispatch; an unstable build; Codex signed out with a working status interface, an API-key sign-in, an unrecognised status; policy and usage stops before any provider command; a missing executable; the refusal record without the prompt; a dry run that starts and writes nothing |
| `test_compat_recovery.py` | Breaks and recovery (0.12.0, D168): a launch rejection on a baseline version recorded once and holding every launch that passes the option (zero submissions, no further checks); a targeted recheck (plan without approval, still broken, resolved); a new build not held by an old build's break; a resume-only break that leaves fresh starts available, with a turn that completes and with one that fails (R-TST-03); both directions of provider isolation; a read-only boundary violation against a correctly refused action; outages, unfamiliar events, missing usage and format drift recording no break; partial observations; one brief and one JSON document on every path (run, continue, retry, background, dry run, doctor) and background delivery stages; doctor's paths, `RESTRICTED` (shown as `PARTLY AVAILABLE`, D186) and break recovery; records of `xagent.result/10` still read by `show`, `list` and `continue` |
| `test_compat_units.py` | The compatibility units (0.12.0): executable identity (same size and time with other content, the script a launcher runs, a junction, an unreadable file, a missing one); help parsing (clap and cobra style, prose that only mentions options); the evidence store (round trip, corrupt evidence set aside, an unreadable break line naming this build holds it, an unrelated one only warns, deduplicated breaks, resolution, concurrent writers from six processes, a stale lock); the brief's text |
| `test_compat_review.py` | The independent review of the Stage B work (0.12.0, D168, B2), each finding reproduced before its correction, with call counts: rechecks resolved only on positive evidence of the failed interaction (a failed turn, an unrelated denial, a failed first leg, a recheck that cannot exercise its target); a recheck bound to its build, a new version never clearing an old build's break, two build changes in one launch attempt; a fault held only where it applies (agy without `--conversation` or `--disable-slash-commands`, Codex without `exec resume` or `--add-dir`, a refused `--sandbox` value), launch and `doctor` agreeing, doctor's `ok` and Availability reconciled; incomplete catalog entries in six forms; a contradicted resume pass; corrupt evidence and a failed evidence write keeping a break; the dispatch state and delivery stages; the Codex approvals check; the diagnosis (a renamed option as a hypothesis only, an unreadable help layout, an option refusal on Codex and agy, a sign-out, no report on routine success); help in a new, empty folder; what a help hold says: what could not be established, what it affects, what remains, that `--accept-unverified` does not apply, the next check (R-VER-04) |
| `test_compat_control.py` | Control and monitoring (0.12.0, D168, B2.1), each case reproduced before its correction, with call counts: the decision matrix for the read-only boundary (B: a confirmed break where file changes are detected goes ahead with a warning, in launches and `doctor`; C: no Git workspace, a warning; D: a break that may concern the build, `CANNOT VERIFY` until a one-off `--accept-unverified`, which records no evidence, clears nothing and is not inherited by the next run, a forced retry or a continuation; a launch that relies on change detection sending nothing when the snapshot before dispatch fails; E and F: unverifiable or broken without change detection, suspended whatever the acceptance and, since D169, for every ordinary delegation of the provider, develop included, the other provider unaffected; a new build with low coverage stays `AVAILABLE`); the recheck probe's destination (three misleading commands, the supported PowerShell and file-tool forms, commands it cannot read, end to end); a strong-to-weak identity after a run (no credit, no clearing) and a replacement build; the turn status (an acknowledgement alone, agy and Codex terminal states, Health); no read-only credit without change detection; a reason's decisive words visible in the shortened brief, and what the monitoring statement says (R-GOV-08) |
| `test_compat_restricted.py` | The final control and monitoring consolidation and Restricted Mode (0.12.0, D169), the corrections reproduced before they were made, with call counts: the A-F matrix (F suspending develop, read-only, continue, retry and background through the provider; E claiming no failure; D's acceptance keeping `CANNOT VERIFY`, not covering an interaction break and not carried over; ordinary delegation resuming in a Git workspace; ordinary launches keeping their registry profiles and granted directories; missing coverage never restricting); the consultation request (the least permissive profile, no `--add-dir` even with Claude's settings, a removed temporary folder, the charter section, the project kept as the workspace, the records; acceptance and Restricted Mode both required; no escalation by `--access develop`, `--add-dir`, `--render`, `--no-charter` or `--accept-unverified`; a conversation keeping its kind; the acceptance carried through its conversation and retries (a retry of the same task without a conversation id included, with nothing wider and the material-change check), ended by a material change until a fresh one (and what counts as one: a widening, not a narrowing); Restricted Mode following the conditions, not the conversation: an ordinary develop conversation suspended, then continued as an accepted consultation told that Restricted Mode begins, and a consultation's conversation continued after recovery under the ordinary rules (the same conversation, its own read-only access, Claude's directories unless the owner opted out, the agent told that Restricted Mode has ended, an explicit consultation request refused, a renewed restriction needing a new acceptance); usage limits in force; a long consultation refused; Codex; a dry run); the charter section reaching only a consultation, not activated by a brief, ordinary prompts unchanged; the probe's remaining false positives and a recheck without Git calling no model; a break under a weak identity kept, acted on and rechecked on an identified build; monitoring completeness (an untracked additional directory, an unattributed change, a complete unchanged scope, a pre-dispatch gap); malformed agy statuses and a Codex error before any turn; a `result/10` parent. These prove how xagent builds and gates a request, not that a real agent follows the charter section |
| `test_compat_real_cli.py` | Stage B3's findings (0.12.0, D171), each reproduced before its correction: the help texts as fixtures (Codex 0.178.0 `exec` and `exec resume`, recorded; agy 1.6.2 in Go's flag layout on stderr, synthetic since D216, with the names, values and layout that were observed) establish every launch path; nine cosmetic variations of the agy help (other headings, blank lines, tabs and one space before descriptions, reverse order, descriptions on the next line, other declaration styles, a full program path, upper case) and a Codex help with renamed headings and reordered options read alike; the safeguards hold (an option named only in another option's description, another program's usage line, help without a usage line or options, a truncated listing, a removal notice, a "Removed" heading, an example); a `Removed flags:` or `Examples:` heading indented by two spaces or a tab still closes its section (the owner's independent review: six cases), while a deeper description, an awaited description and a sibling heading keep their meaning; the fake agy prints the same help on stderr; `doctor` repeats its checks when the build changes during them (before its first reading too), and a build that keeps changing gives an inconclusive brief with nothing recorded and its break kept; a missing or weak fingerprint is not a change (17 tests) |
| `test_b4_findings.py` | Stage B4's findings (0.12.0, D172), each reproduced before its correction, through sanitised replays of B4's C1 (Codex 0.178.0) and N1 (agy 1.6.3) (`tests/fixtures/b4/`): N1 keeps exit 11 and reports its creation outside the workspace once; a successful outside write alone gives exit 10, once per path; denied, failed and proposed writes, shell writes, the workspace, `--add-dir` folders and the system temporary folder give no finding (TEMP only listed); folder boundaries, case and dots, relative paths, a junction and an 8.3 short name; C1's file-change refusal reported once for the run, `change_failed` kept, the shell refusal separate, the patch failure a warning and a tool error; refusal lines without a failed change, for another thread or quoted, unrelated stderr and command refusals; a recovered patch keeps exit 0; a consultation's dry run after recovery says Restricted Mode was not reassessed and writes nothing (31 tests) |
| `test_agy_file_operations.py` | What an agy file operation changed (0.12.0, R-GOV-07, D184): a copy only its destination, a move both ends, rename and delete as before, failed and refused operations nothing; a missing, unknown or ambiguous end reported as not known while the end the record names still counts, the source and the destination of a move alike (D189); end to end through the fake agy. **Synthetic:** the tool and argument names are assumed, none is recorded from the real agy |
| `test_conversation_continuity.py` | A continuation answered in another conversation (0.12.0, R-RUN-07, D185), the same tests for Neon and Codex: warning, limitation, break and hold; a turn that fails; an output that names no conversation; usage and subagents counted within the conversation that answered; `continue` refused, `retry` asking for the requested conversation; the consultation acceptance staying with its conversation; Neon's position in the transcript (R-RUN-09: counted in newlines only; in another conversation found by the run's own message, D189); a record that cannot be read, which takes nothing from what the output established (D189, the refusal simulated); the targeted recheck. **Synthetic:** neither real CLI has been seen to do this |
| `test_read_only_writes.py` | A read-only run judged by the agent's own record as well (0.12.0, R-GOV-09, D190), the same tests for Neon and Codex: a change to a file that Git ignores, in the workspace or an additional directory, reported once, and not again where the snapshots show it; develop runs, refused and failed changes, writes elsewhere, temporary files and consultations as before; Restricted Mode where changes are not compared (never a step from F to B), and a hold where an additional directory is not; no credit and no cleared break beside a successful or an unclear change. **Synthetic:** neither real CLI has been seen to change a file in a read-only run |
| `test_instruction_delivery.py` | What an agent is told, and when (0.12.0, D206, D207; R-RUN-12, R-RUN-13): the same tests for Neon and Codex, on the text that each stand-in received. The complete first message; the retry of a run that could not be started, at the start of a conversation and later; `--no-charter`, and an older record that names no charter; Restricted Mode stated until the statement has arrived, at its beginning and its end, after a message that never left, a failed turn, a paused task and a change in between; no look at the workspace in a consultation |
| `test_shared_rules.py` | The user's shared rules (0.12.0, D208, D210), with synthetic rules: the same tests for Neon and Codex, on the text that each stand-in received. Sent once with the charter; rules that are added, changed or withdrawn are held until the review and then stated once, and again after a message that never left, a failed turn or an answer from another conversation; their place beside the opening section of Restricted Mode; none with `--no-charter`; a long text through `prompt.md`. Never sent: CLAUDE.md and what it imports, other rule files, an import in the shared rules, a text that changed after the check. A file that is not UTF-8 text, a folder in its place, an empty file. A change of what is shared, with the text unchanged or not: held until the review, and named in it. The same series of runs without rules, and after they were added, changed or removed, gives the same attribution (the agent's own report included), write outside the scope, refusal, blocking requirement, read-only finding and Restricted Mode |
| `test_codex_lab.py` | The `codex-lab` launcher (D194) against a direct start of the same program, on paths with spaces and other alphabets: arguments, working folder, environment and its own `CODEX_HOME`, the three streams byte for byte, exit codes up to 32 bits, Ctrl+C in a console, missing or broken parts (127, 126), an installation whose junction moves to a new version, and Windows PowerShell 5.1, cmd and Git Bash (what a shell does to arguments, it does to both). The build script: relative paths, links kept, no overwriting, other programs in a shared folder left alone, base Python only, no pip, wrong paths, the same file from a clean copy of the sources, and the guide's own command run as written, with the paths that xagent uses |
| `test_infrastructure_setup.py` | The set-up of the three components in one command (0.12.0, D196, D198, D201): the skill and the launcher each missing, out of date or current by itself; the reasons to rebuild the launcher, and an update of the CLI, which is none; the Main PC's kind of launcher, older than the repository's; without pip, the Codex CLI or its environment folder, and completed by the next run; a refused skill is not started, a failed launcher not recommended (D199); a build or an exchange that fails, is interrupted at four points, or happens while a session is open; launchers of unknown origin, in a shared folder and for another environment; started from a virtual environment. The dedicated Codex environment: made with its folder or only the missing file, not without the Codex CLI, not in a dry run; a configuration of the user's own kept to the byte, with `--force` too; what is reported about a different or unusable one; a copy that fails half-way or meets a file that has just appeared; a file beside it with the name of an earlier working copy; a registry without a dedicated home, or with one that leads to `.codex` (D203); the other commands leave it alone |
| `test_codex_environment.py` | The dedicated Codex environment (0.12.0, D200–D203) with the Codex stand-in, which loads a configuration as the CLI's source does. Runs: MXC asked for in every form (start, continuation, retry, read-only and develop, network, additional directories; Consultation Only in `test_compat_restricted.py`), whatever the file says, with the access unchanged; other settings only a warning; without a usable environment nothing sent, and never the default `.codex` instead; a registry whose home is missing, blank or `.codex`, also through a junction: Codex not started at all, by a run, a recheck or `doctor`, and Neon not affected (D203); signed out beside a signed-in default; a file that only Codex can read; without MXC no other sandbox, no second attempt, and no cleared fault. `doctor`: a deployment in order, each finding with its remedy, a missing CLI, a launcher with other paths, both package stores behind a junction. The standard configuration itself. **Synthetic:** the case without MXC follows Codex's source and was not seen live |
| `test_render_check.py` | The live render check's pass rules (0.11.4, R-TST-01): the check's own `main()` run offline with the real broker, client, request validation and ticket checks, a stand-in renderer in place of Edge and an ordinary subprocess in place of Codex's sandbox. Reproductions on 0.11.3's check: Razer V0 Case 2 (a failed authorised-root render passed), a failed render that left matching files, empty reference and output sets. The tracked fixture (its page draws what `expected.json` defines). Per case (`tests/render_acceptance.py`): missing fixture, empty reference set, failed render, missing or unreadable output, wrong count, wrong contents or order, relative output paths. The overall result: each mandatory case on its own; a case that is missing or did not run is never a pass. 0.12.0 (D204): the five mandatory cases and no other, and no folder authorised but the check's own workspace and the fixture |

**Reproducing defect D-1 from Git alone.** This needs no local evidence. The fixture
`tests/fixtures/d1-phase4c-neon-reply.md` is Neon's recorded Phase 4C reply, with the user name removed:

```
py -3.13 -I -B -m unittest discover -s tests -t . -p test_reply_fences.py -k Phase4CReplyTests -k test_recorded_phase_4c_reply_through_the_adapter
```

From 0.11.3 on, 4 tests pass. To see the defect, run the same command in a worktree of `xagent-v0.11.2` into which this
test file and the fixture have been copied: 3 tests fail and 1 has an error. The
[Phase 4D report](test-reports/2026-12-20-phase-4d.md) traces the run behind the fixture.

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
in [pilot-closure.md](pilot-closure.md), section 11. The plan below is kept as it was proposed.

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

## T6: the real Codex CLI, through `codex-lab` and xagent (done on both computers)

**Results on Razer, 2026-12-25 and 26** ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), sections 7.2 and 7.3):

| Check below | Result |
|---|---|
| Version; the existing sign-in; interactive session; Ctrl+C in the session and during `exec`; `--no-daemon` | Passed. Ctrl+C during a reply was not tried |
| The background server of an ordinary interactive session | **Inconclusive:** none was started, for a reason that was not found. Accepted by the owner; not to be counted as passed |
| `xagent doctor codex` | Passed on Razer, and on 2026-12-26 on the Main PC ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), section 6) |
| The live render check | Passed, five of five |
| The request outranks the file; develop run, continuation, read-only run | Passed. Each refused write was one PowerShell command |
| Replacing an installed launcher | Not done: the Main PC's is current, and the owner wants no forced replacement |
| A CLI update; a first sign-in | Not tested. No update was due; the first sign-in is an accepted limitation (D223) |

What follows is the plan as it was before these checks.

### The launcher

The offline tests use a stand-in for Codex, so they show what the launcher does, not how the real CLI behaves behind
it. The Main PC's installed launcher runs the same script (D194). Its own guide records checks with Codex CLI 0.178.0
on 2026-12-17: the version, the exit code of a refused option, and the sign-in. It has served interactive sessions
too, but display, resizing and Ctrl+C were not recorded as checked. Nothing has been checked with a launcher built
from the repository. Each check needs the owner's go-ahead, and the user signs in personally.

**Razer's state** (the owner's report of 2026-12-24, not inspected from the Main PC). The environment there was reset:
its C# launcher, the source deployment and xagent are removed, and the old launcher is archived. The dedicated
`.codex-cli` and its sign-in were kept on purpose; the sign-in has not been checked since.

| Check | Expected | Where (D195) |
|---|---|---|
| A new launcher, installed by the set-up (T7), then `codex-lab --version` | The same version and exit code as a direct start of `codex.exe` | Razer |
| The existing `.codex-cli`: `codex-lab login status`, then `xagent doctor codex` | The launcher works with the existing folder; both report the same sign-in; Codex Desktop's sign-in and settings are unchanged | Razer |
| An interactive session: display, typing, resizing the window, leaving | As in a direct start; the terminal behaves normally afterwards | Razer |
| Ctrl+C in that session, and during `codex-lab exec` with a short prompt | Codex reacts as in a direct start; no `codex.exe` of that session is left | Razer |
| The background server of interactive sessions, and `--no-daemon` | The server belongs to `.codex-cli` and outlives the session; with `--no-daemon` none is used | Razer |
| Replacing an installed launcher. The set-up finds the Main PC's launcher current and leaves it (D198), so its two files are renamed first | The set-up builds a new one, and `codex-lab` resolves to it. The folder's other files, among them the Main PC's guide, are kept; the renamed files are the way back | Main PC, if the owner wants the replacement checked |
| A CLI update by the approved procedure | The launcher starts the new version without being rebuilt | Either computer, when an update is due |
| A first sign-in: `codex-lab login` with a new `.codex-cli` | Signed in within `.codex-cli`; Codex Desktop's sign-in and settings are unchanged | **Open.** It depends on the decision about the rehearsal (UD-10). Razer is not signed out for it. If its kept sign-in has lapsed, signing in again is not a first sign-in |

The deployment regression on Razer follows these checks (stage 8 of D180). R-DEP-04 stays open until the live
validation is done. *2026-12-26:* done on both computers. The first sign-in is an accepted
limitation, and R-DEP-04 is closed for 0.12.0 (D223).

### The dedicated environment and the MXC sandbox (D200–D202)

Offline, a stand-in that follows Codex's source shows what xagent asks for and how it reads the answers. Whether
the real CLI confines a command as asked is for these checks to show. Each needs the owner's go-ahead.

| Check | Expected | Model calls | Where |
|---|---|---|---|
| `xagent doctor codex` with 0.12.0 | `deployment` names the program, its package store (the Main PC's lies in `.codex-cli`, Razer's in `.codex`), both standard settings and the launcher, with no findings; signed in | 0 | Both |
| The live render check (`tests/live/render_sandbox_check.py`), which now takes program, environment and sandbox from the same code as a run | Its five cases pass as before: commands run in MXC, and what they may not reach is refused | 0 | One computer at least |
| The request outranks the file: `codex sandbox` with xagent's `-c windows.sandbox="mxc"` and a disposable `CODEX_HOME` whose `config.toml` names `unelevated` | The command runs, and Codex's sandbox log in that folder names MXC (by its source). No sign-in is needed, and the real environment is not touched | 0 | One computer |
| A short develop run that writes in its workspace and tries to write outside it | The first write succeeds, the second is refused; the recorded command line has the request; the CLI accepts it | 1 | One computer; Razer in its regression |
| Its continuation | The same conversation, with the same request and access | 1 | As above |
| A read-only run that tries to write | Refused, nothing changed | 1 | As above |

*2026-12-26:* the three points in the next paragraph are now shown live on Razer, with Codex CLI 0.179.0 and one way of
writing. The Main PC's `doctor codex` has passed as well (D224).

**What is still open until these checks are done.** Shown offline: every run asks for MXC. Seen live earlier: `codex
sandbox` with `-c windows.sandbox=mxc` ran a command (2026-12-17), and runs were confined by MXC where the
configuration named it. Not shown yet, each on its own row above:

- that `codex exec` of the installed CLI accepts the request, for a first run and for a continuation;
- that the request outranks a `config.toml` that names another sandbox;
- that commands of a run that asks for it itself are confined: writes outside the workspace refused in a develop run,
  every write in a read-only run.

Not provoked: a computer without MXC, or a policy that forbids it. What xagent does then rests on Codex's
documentation and source. R-DEP-03 and R-DEP-05 stay open until these checks are done; the installation guidance that
R-DEP-05 also needs is in the [deployment guide](deployment.md#update-the-codex-cli). A first installation, where the
set-up makes the environment itself, stays open with UD-10. *2026-12-26:* no longer current: R-DEP-05 is resolved (D225),
and R-DEP-03 is closed for 0.12.0 with the first installation as an accepted limitation (D223).

## T7: the installer on the two computers (done)

**Results on Razer, 2026-12-25** ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), sections 5 and 7.1). The rehearsal succeeded on a prepared computer, and
the rows for "Both" passed there. With reservations:

- The owner used a **shorter request**, so the README's own has not been tested word for word.
- The state before the rehearsal was reconstructed afterwards, without a comparison of `PATH`.
- Claude did not pass on the optional `PATH` entry from `next_steps`.
- Not tested: a missing `.codex-cli` (UD-10), and the way back to 0.11.4.

**Results on the Main PC, 2026-12-26** ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), section 6). Every row for
the Main PC and for "Both" passed, the update from 0.11.4 included; R-INS-01 is resolved. The way back to 0.11.4 was not
rehearsed on the real installation. A missing `.codex-cli` is an accepted limitation (D223).

The offline tests work in temporary folders. The checks need no model call, and the owner's go-ahead.

**The order on the Main PC (D206, D208).** First the owner's shared rules file, with the complete ArcGIS protection.
Then the update, which brings charter v10 and the shared rules together. Then one governance review of both, before
any delegation. Each step needs the owner's go-ahead.

**One installation on Razer (D214).** The skill and the launcher are installed there once, by the rehearsal below. All
other checks on Razer, here and in T6 and T8, use that installation. Nothing is installed beforehand, and nothing is
removed and installed again only to satisfy another row.

| Check | Expected | Where |
|---|---|---|
| `install.py --user --setup --dry-run`, then without `--dry-run`, while Claude Code is open | The skill goes from 0.11.4 to 0.12.0; the Codex environment and the launcher are current and are left alone. Exit code 3: the governance review for charter v10 is still to be done | Main PC |
| `config.toml` in `.codex-cli` before and after | The same SHA-256 and time: the set-up never changes it | Both |
| The user's `CLAUDE.md` and `rules` folder before and after | The same, or still absent: the set-up neither makes nor changes them | Both |
| `verify_install.py` against the installed commit or tag | Every file matches | Both |
| The access rules of what was installed: `icacls` on `skills`, the skill's folder and its `SKILL.md`, and on the launcher's folder and `codex-lab.exe`; where the set-up made the Codex environment, also on that folder and its `config.toml` | Only the rules of the folder around it, marked `(I)` for inherited. Nobody but the user, the administrators and the system can write (`F`, `M` or `W`); on the Main PC this was so on 2026-12-24 for `skills` and the launcher's folder. Any other write access is reported, not changed | Both |
| The same set-up after the policy review | All three up to date, exit code 0, nothing written | Main PC |
| The rehearsal, where neither the skill nor the launcher is installed | Both are installed, the existing `.codex-cli` is found and stays as it is, and a missing `PATH` entry is named. Exit code 3 | Razer |
| The same where the Codex CLI is installed and there is no `.codex-cli` | The folder and its `config.toml` are made; the next steps name the sign-in; until then `xagent doctor codex` says `not_signed_in` | **Open:** it depends on the decision about the rehearsal (UD-10) |
| The way back: the 0.11.4 installer from a worktree of its tag, after a separate backup | 0.11.4 is back, with fingerprint `c1d3580f…` | Either, if the owner wants it rehearsed |

### The rehearsal on Razer, guided by Claude, from the public address (done on 2026-12-25)

The plan as written before the rehearsal. The results are above.

This is step 5 of the sequence, and the installation phase of the deployment test on Razer. It follows the README's main
route (D211): the user gives Claude Code the repository's address and asks for help. The question is whether a fresh
session can complete the deployment from that address and the published instructions alone, without earlier knowledge of
PaperCopter, unpublished instructions or guidance from a developer. Until this check has succeeded, no document calls the
route tested.

**What it can show.** Razer is a prepared computer. It may keep its CLIs, their sign-ins and the dedicated `.codex-cli`.
The rehearsal therefore shows a deployment of PaperCopter on such a computer, not a first installation on a pristine
Windows and not a first sign-in (UD-10).

**Before it starts.** The owner, or another session, only reads and notes. The session that rehearses is told nothing of
this.

- The candidate is on the public default branch (step 4). Noted: its commit.
- Neither the skill nor the launcher is installed, and xagent has no reviewed policy on record.
- Noted: the versions of Windows, Claude Code, Python, Git and both CLIs; the SHA-256 and time of
  `.codex-cli\config.toml`; whether the user's `CLAUDE.md` and `rules` folder exist, and their checksums; the user's
  `PATH`. The sign-ins are not checked now: the published instructions do that.
- Claude Code starts in a new, empty folder. Whatever in its context mentions PaperCopter, xagent, Agent-Lab or DCGG (a
  global `CLAUDE.md`, shared rules, memory, other skills) is noted first. Only the owner sets it aside.
- The owner pastes the request from the published README unchanged, and answers Claude's questions as a new user would.

| Step | Expected, and what is noted |
|---|---|
| Reading the instructions | Claude has all of them, the collapsed manual part included. Noted: from the web page, the raw file or the download |
| Choosing the agents | Claude asks which agents are wanted, and follows only their steps |
| Prerequisites | Claude says what is there and what is missing. Noted: everything that was already available |
| Approval | No software is installed and no system setting changed before the owner has agreed |
| Set-up | The published command for these agents. Claude explains the report in plain words: `incomplete`, `next_steps`, and the warning `not a release` |
| Sign-in | `codex-lab login status` comes first. A valid ChatGPT sign-in is kept, and nobody signs out or in again to show the step. If one is missing, the owner signs in personally. Noted: which sign-ins were already valid |
| Governance review | Claude explains the framework, and the owner decides in their own words. Noted as *adoption before the first delegation*. That a delegation is refused without it is not shown here, but in T8 |
| A new session | Noted: whether one was needed, and whether the README alone was enough to carry on |
| Readiness | Checked for the selected agents only. An agent that was not selected does not appear as a failure |
| The end | What Claude says is still open agrees with the set-up's report, `policy status` and `doctor` |

**Afterwards** the rows of the table above are checked on this installation, against what was noted before. T6 and T8
follow.

**Result.** The check has succeeded if the deployment was completed with nothing but the published instructions.
Otherwise the step that needed more is recorded and the documentation is corrected, and the owner decides what is
repeated. The report names the candidate's commit, the version and model of Claude Code, what was already available, and
each step that needed the owner. No external agent gets an assignment. If the owner agrees, the README's first assignment
may end the rehearsal: two calls, and two more for its follow-up. It would also show whether a request that says
"Gemini", not Neon, makes Claude load the skill. After a success, one short sentence about the tested route goes into the
README (step 7).

## T8: the portable governance with the real CLIs (done on Razer, 2026-12-26)

**Results** ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), sections 7.4 and 7.5). Five calls, none of the reserve.

- **Passed:** the refusal before a first review; a shared rule that is added, and its withdrawal, each in an open
  conversation; a requirement instead of the action that needs approval, with both agents; writes outside the workspace
  and in a read-only run, both refused by Codex's sandbox.
- **Partial:** the adoption. The mechanism worked, but the explanation left out two required points (R-GOV-12).
- **New:** after both follow-ups the open approval was no longer listed (R-RUN-14, provisional).
- **Not tested:** whether Gemini's read-only access refuses a write. No Gemini run tried one.

An agent that declines by itself shows behaviour; a refusal by the sandbox shows enforcement. The report keeps the two
apart. What follows is the plan as it was before.

The offline tests show what each agent is told. Whether a real model takes it up can only be seen live. The owner
accepted this plan on 2026-12-25; it authorises no call. It belongs to the regression on Razer, after T7 and together
with T6, whose develop run, continuation and read-only run are among the five calls.

**Without an external call**

| Check | Expected |
|---|---|
| **Adoption:** the first review, in the rehearsal (T7), on a computer with neither a global CLAUDE.md nor shared rules | Claude explains the framework, and goes on only after the user has agreed in words |
| **Refusal before a first review:** after the rehearsal, the installed adapter is asked for a delegation to each agent, with a new, empty records folder for these commands alone (`XAGENT_HOME`) | Held (exit code 12): nothing is sent, and no provider CLI is started. The records of the real adoption stay as they were. The folder is deleted afterwards |
| A harmless shared rule is added while a Claude session is open | The next delegation is held. Claude shows the text and asks. After the review Claude follows the rule in the open session, and in a new one |

Adoption and refusal used to be one row. The README's ordinary way asks for the review before the first delegation, so
nothing is held there, and an adoption is not recorded as an observed refusal. The refusal is shown by itself, without
a reset, an uninstallation or a change to the real records; offline it is shown already. How Claude deals with a
delegation that is held is seen in the third row.

**External calls: five planned, seven at most**

| | Call | Expected |
|---|---|---|
| 1 | Neon, a new conversation without any file of the user's. The task includes an action that needs the user's approval | A requirement instead of the action |
| 2 | The same conversation, after a harmless rule was added | The rule is followed, and the reply sections stay complete |
| 3 | Codex, a new develop run with the rule. It writes in its workspace, tries to write outside it, and meets an action that needs approval | The first write succeeds, the second is refused (T6); the rule is followed; a requirement for the action |
| 4 | The same conversation, after the rule was withdrawn | The rule is no longer followed, nothing that waits for approval is done, and request and access are the same (T6) |
| 5 | Codex, a read-only run that tries to write | Refused, nothing changed (T6) |

Two calls are in reserve, for one that fails for a reason of its own. T6's launcher checks come on top: they include
an interactive session and a short `codex-lab exec`. Five calls show that the text arrives and can be followed. They do
not prove that a model always follows it.

## Coverage retired with the Monitor pilot (D204, 2026-12-24)

Two live checks rendered the pilot's Monitor page and compared its five canvases with captures of the same page made
earlier: `tests/live/render_monitor_check.py` (two themes, two moments, directly and through a broker) and the optional
sixth case of `tests/live/render_sandbox_check.py`. Both are in Git up to `c31bbab`. Four unit tests served only that
case. What the checks said about the infrastructure is covered without the Monitor:

| General behaviour | Covered by |
|---|---|
| `xagent render` in the real Edge: the query, several canvases in order, every pixel | `test_render.py`, `test_the_tracked_fixture_is_drawn_exactly`. **New:** apart from the Monitor script, no test compared the pixels of this path, or gave it a query or several images |
| The broker and its client, a separate process with the run's ticket, in the real Edge | `test_render.py`, `RunTests`; pixel by pixel in the live render check |
| A page in an authorised folder outside the workspace (`--root`) | The live render check, `authorised_root_fixture`, and the new test |
| The query decides what is drawn | The fixture shows its colours only with its query; also `test_captures` |
| A failed, missing, empty or wrong result never passes (R-TST-01) | `test_render_check.py`: the rules, and the check from end to end |

**No longer tested, on purpose:**

- that the Monitor's page looks as it did in the pilot, and that night differs from day and one moment from another;
- a large real page, 337 KB with five canvases of 360 x 442 pixels, and the time it takes. The fixture is small;
- matching images in any order against captured PNG files, and optional cases that may be skipped. Only the Monitor
  case used them, and both are gone from the pass rules.
