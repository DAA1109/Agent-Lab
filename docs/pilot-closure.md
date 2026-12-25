# DCGG pilot closure (Phase 3B)

Date: 2026-12-20. Machine: Main PC (Windows 11 Pro). Closed locally by Claude on the user's decisions
after Phase 3A (D153). No live model call was made.

**Closure statement.** The joint DCGG pilot ran from 2026-12-17 to 2026-12-20:
- the Monitor pilot (T5) and Monitor rounds 1 to 5;
- Monitor Phases 1 and 2B;
- harness maintenance H1 to H7, 0.11.0 and Phase 3A.

It is closed on the accepted local evidence below and on the explicit limitations in section 4. It shows
the harness working on this machine as a project-level installation in Agent-Lab, with real work in a
separate project. It does **not** yet show that the harness works as a global skill in a fresh session
(portability). That claim stays open until the independent CSV verification of Phase 4C.

From here on, infrastructure maintenance continues in Agent-Lab and product development in
DCGG-Monitor.

*2026-12-24 (D204):* what sections 7 and 10.3 place in `pilot/` is no longer in Agent-Lab. The folder was moved
whole, 536 files, to `%USERPROFILE%\DCGG-Projects\_backups\2026-12-24_agent-lab-pilot-folder\`, which
has a checksum list and a recovery note. 535 of the files are also in the backup of 2026-12-18; the other is the
folder's own `README.txt`. Of the two live probes named in section 10.1, `render_monitor_check.py` is retired, and
`render_sandbox_check.py` no longer renders the Monitor. Git has both as they were up to `c31bbab`.

## 1. The two baselines

| Repository | Baseline (local, annotated tag) | Commit | Recorded in |
|---|---|---|---|
| Agent-Lab | `agent-lab-pilot-baseline` | `cea28e5`, the commit that adds this note, on `permission-parity` | This note |
| Agent-Lab | `xagent-v0.11.1` | `b7eb6e7`: `phase-3a-stabilisation` merged into `permission-parity`; its tree equals `a014e2b`, its `src/` equals the candidate `1a5ad70` | [CHANGELOG](../CHANGELOG.md), D152, D153 |
| DCGG-Monitor | `v0.2.0-pilot` | `cd0f9a8` on its `main`, after the merge `1b4dfb4` of `live-monitor` (`2cadadd`) | That repository: `docs/validation/v0.2.0-pilot/README.md`, D34 |

- **`main`** stays at `74c3ece` (0.6.0). Integrating into it, and GitHub publication, are decided in
  Phase 4D.
- **History kept.** Every earlier branch of both repositories is kept, as is the Monitor's
  `v0.1.0-prototype` tag. Neither repository has been pushed in 3B; the Monitor has no remote.
- **References only.** The references between the two repositories are text: neither depends on the
  other at run time.

## 2. Agent-Lab: the general infrastructure

| Item | At the close |
|---|---|
| Source | `src/external-agents/`: SKILL.md; `reference/`; `scripts/` (xagent 0.11.1, result schema `xagent.result/10`); `config/` (registry `agents.json`, charter v8, `policy.json`). Installer: `tools/install.py`. Offline tests: `tests/` |
| Project-level installation | `.claude/skills/external-agents/` (ignored by Git): manifest version 0.11.1, installed 2026-12-20 02:09:00 UTC, 43 files, manifest SHA-256 `a0b20e439115d96b7eb475d0df938237e4ee6e818ec8944f6ed45d4efdb71a03`. Every file equals `b7eb6e7` |
| Records home | `.runtime/` (ignored by Git), found through the pilot marker `xagent.pilot.json` (tracked) |
| Permission rule | `.claude/settings.json` (project level) |
| Governance | Global `CLAUDE.md` `f62e75e35edb…` (9,078 bytes) and charter v8 `d0d3fa80acdf…`, consistent with the baseline reviewed 2026-12-18 01:18:25 UTC |

**Versions:**

| Component | Version | Status |
|---|---|---|
| xagent / charter | 0.11.1 / v8 | Installed at project level |
| Codex CLI | 0.178.0 | Validated live (Codex Stage 3); in the registry |
| Antigravity CLI (agy) | 1.6.1 | In use. Registry unchanged: validated 1.5.32 only (D153). Checks 1, 2, 3, 5 and 6 pass on 1.6.1 (Phase 1 report, Phase 3A report section 6.1). Check 4, agy's own refusal of an action, is unexercised |
| Claude Code | 2.1.353 (VS Code extension); 2.1.332 (standalone) | Not driven by xagent; recorded in the machine notes |
| Python | 3.13.17 | Standard library only |
| Microsoft Edge | 159.0.4402.72 | Used headless by the render broker |
| Git | 2.56.1 | — |

## 3. Validation status at the close

| Area | Status | Evidence |
|---|---|---|
| Delegation, continuation, requirement resolution | Validated live | Phase 2; Codex Stage 3; the Monitor rounds |
| H1 requirement timing | Validated in real tasks | Rounds 1–5. Phase 3A section 5: all 19 requirements of the 35 runs on 0.11.0 tagged; no success hid a current blocking one |
| H3 combined accounting with native subagents | Validated in real tasks, with an exact independent recount | Phase 1 report section 2 (both providers, continuations included); Monitor Phase 2B; Phase 3A section 5 |
| H5 attribution during concurrent work | Validated in real tasks | Rounds 1–5. Phase 3A section 5: 12 overlapping pairs in Git workspaces, no file credited to two runs |
| H6 render broker through `codex exec` and agy | Validated in real tasks | From round 1: 33 runs and 2,368 requests, including 176 renders with a side above 2048 pixels (D147). 0.11.1's heartbeat retry is verified offline, by the browser probe and by a stress test (Phase 3A), not yet in a live agent run |
| H7 directories granted on agy continuations | Validated live | 0.10.0 (H7, H3, H6 report) |
| Native subagents | Accounting validated live for both providers | Phase 1 report section 2. Spontaneous delegation not observed |
| Background exit mode (0.11.0) | Validated live | Phase 1 report section 3; Phase 3A section 5 (35 runs) |
| Cache diagnostics (0.11.0) | Present in every run; observations only | Phase 3A section 5 |
| Governance consistency check | Runs before every `run`, `continue` and `retry` | Every live phase |
| Portability (global skill, fresh session) | **Open**; Phase 4C: partially verified (every functional check passed; defect D-1 corrected in 0.11.3, installed at user level on 2026-12-20, D158) | Phase 4C; [Phase 4C report](test-reports/2026-12-20-phase-4c.md) |

## 4. Known limitations (explicit)

1. **agy 1.6.1's native refusal is unexercised** (check 4). The registry stays at 1.5.32, so every Neon
   run warns that 1.6.1 is not validated. The agy subagent reader's own list also stays at 1.5.32; it is
   reported in results and drives nothing. To decide in Phase 4A.
2. **The render client's own read of `broker.json`** can be refused by the same Windows race as the
   heartbeat. Measured under stress only, never seen in use. If it appears: a bounded retry of that
   read, and cancelling the submitted request when the client gives up (D152 (7)).
3. **The render broker's accepted limitations** (D136, D139):
   - the ticket sits in the agent CLI's environment while the run lasts;
   - a narrow time-of-check window for links;
   - mapped network drives written directly into a request path are not refused;
   - symbolic links are tested by simulation only.
4. **A new agy conversation's id is unknown** if xagent has to stop agy before agy writes its envelope.
5. **agy steps left `RUNNING`** in successful runs (R2-2) are reported as `step_incomplete`.
6. **Codex compaction** requests fall outside the CLI's totals (D144).
7. **Provider limits:**
   - Codex's read-only sandbox has no network;
   - Neon's plan mode cannot list folders (H2);
   - `codex exec` does not report the effective reasoning effort (H4).
8. **Attribution limits:**
   - Claude's own edits leave no record;
   - subagents' and scripts' edits are at best `possible`;
   - folder-level `possible` can over-include (R1-1).
9. **Spontaneous native subagent delegation** has not been observed.

## 5. User-level deployment prerequisites (Phases 4A and 4B)

From Phase 3A report section 7 and architecture.md section 12:

1. **Render broker limitations** (item 3 above): accepted for the pilot only. Re-accept them for a
   user-level scope, or narrow rendering.
2. **Records home.** A user-level copy uses `%LOCALAPPDATA%\xagent`, with no policy baseline, data
   authorisations or run history. Start fresh, or carry the baseline and grants over.
3. **Permission rules** go into `~/.claude/settings.json`: a user-configuration change that needs the
   user's approval. D69 prefers an exact rule naming the installed adapter.
4. **The project copy** in Agent-Lab is uninstalled at deployment
   (`tools/install.py --project . --uninstall`), because a user-level skill overrides it.
   **Superseded** (Phase 4A §1.5, D154). The 0.11.1 project copy is kept through Phase 4C as the
   fallback, with the pilot history. **Retired in Phase 4D** (D159): uninstalled with the project
   settings; the pilot history stays in `.runtime/` (section 10.6).
5. **Codex project trust:** whether `codex exec` behaves differently in an untrusted project is open.
6. **agy 1.6.1:** item 1 of section 4.
7. **Additional working directories:** granted per session, per project or per user.

**Status after Phase 4B (2026-12-20, D155).** xagent 0.11.2 is installed at user level and awaits the
Phase 4C verification ([Phase 4B record](test-reports/2026-12-20-phase-4b.md)). The items above were
settled as follows:
- **Item 1:** the render broker limitations were re-accepted for normal local development projects.
- **Item 2:** a fresh records home was started.
- **Item 3:** the exact permission rule was used.
- **Item 4:** the project copy was kept.
- **Item 5:** Codex project trust was closed on evidence in Phase 4A.
- **Item 6:** agy 1.6.1's status is unchanged.
- **Item 7:** no additional directories were needed.

*Moved 2026-12-22 (D167, R-DOC-01):* this status paragraph used to sit between items 4 and 5, which
broke the numbered list; its text is unchanged.

## 6. Checks at the close

| Check | Result |
|---|---|
| Starting state | As accepted: `phase-3a-stabilisation` `a014e2b` (on `1a5ad70`, on `a209a95`); `permission-parity` `a209a95`; `main` `74c3ece`; one worktree; clean; installed 0.11.0 (manifest `e5ccf8f7968b…`) |
| Integrated tree | `b7eb6e7` equals `a014e2b`; `src/` equals `1a5ad70`. No material change, so the Phase 3A verification stands |
| Offline suite on `b7eb6e7` | 549 tests passed, 1 skipped (as before), 334 s; the one ResourceWarning predates 0.11.0 |
| Reinstall | Dry run first (an update of 43 files from 0.11.0), then the update. Version 0.11.1; all 43 SHA-256 equal `b7eb6e7`; no file outside the manifest; it differs from 0.11.0 in exactly the five files Phase 3A changed |
| Governance consistency | Consistent (installed copy): the global `CLAUDE.md` and charter v8 are unchanged since the 2026-12-18 baseline |
| CLI health, no model call | `doctor neon`: agy 1.6.1, unvalidated (as decided), signed in, model listed. `doctor codex`: 0.178.0, validated, ChatGPT sign-in, model listed. Both: xagent 0.11.1, records home `.runtime` |
| DCGG-Monitor | Unit tests (127), pages and layouts (9 of 9) passed before and after its merge; the office page loaded from `main`. Details in its own record |

## 7. Evidence

- **In Git:**
  - `docs/test-reports/`: one report per phase;
  - `docs/decisions.md` (D01–D153), `docs/assessments/` and `CHANGELOG.md`.
- **Local only, never committed or published:**
  - `.runtime/runs/<date>/<run id>/`: every run's records (retrieval: section 10.6);
  - `.runtime/evidence/`: `2026-12-18-h7-h6-fixtures`, `2026-12-20-phase-3a`, `2026-12-20-phase-3b`
    and `2026-12-20-post-pilot-cleanup`. The third holds this closure's outputs and both manifests
    (0.11.0 before the reinstall, 0.11.1 after it); the fourth, the cleanup's inventory and deletion
    manifest (section 10);
  - `.runtime/policy/`: the governance baseline and reviews;
  - the other `.runtime/` folders;
  - what remains of the pilot in `pilot/prototype/` after the cleanup (section 10.3). The supplied
    `DCGG-LP.zip` is no longer in Agent-Lab; its identical copy is in the backup (section 10.4).

## 8. Returning to the known-good state

- **Look at the baseline:** `git switch --detach agent-lab-pilot-baseline`.
- **Continue from it on a new branch:** `git switch -c <name> agent-lab-pilot-baseline`.
- **Reinstall the baseline's adapter at project level, without changing branches** (from Git Bash):
  ```
  git worktree add <scratch>/pilot agent-lab-pilot-baseline
  py -3.13 -I <scratch>/pilot/tools/install.py --project "$HOME/Agent-Lab"
  git worktree remove <scratch>/pilot
  ```
  Then check that the manifest's version is 0.11.1, and run `policy status`, `doctor neon` and
  `doctor codex` with the installed copy.

  **Since Phase 4B**, a project copy is inactive while the user-level copy exists ("personal over
  project"). **Since Phase 4D** Agent-Lab has none (D159). README §12 gives the current procedures:
  restoring the retired copy, verifying it against its tag, and rolling the user-level copy back.

  *2026-12-25 (D214):* the README no longer has these procedures. In their general form they are in the
  [deployment guide](deployment.md#updating-recovery-and-removal). The retired copy is restored in this order:
  `git worktree add <folder> xagent-v0.11.1`; the installer of that worktree as above, dry run first; then the check
  `py -3.13 -I -B tools/verify_install.py --target "$HOME/Agent-Lab/.claude/skills/external-agents" --ref xagent-v0.11.1`,
  with fingerprint `da662be9…`. Its project settings are in Git, at `991021d:.claude/settings.json`.
- **The state before the close:** `a209a95`, with xagent 0.11.0 (manifest `e5ccf8f7968b…`), installed
  the same way from a worktree of `a209a95`.
- **`main`:** unchanged at `74c3ece`.
- **Records:** `.runtime/` is not versioned, so returning to a commit leaves it as it is.
- **The tag stays fixed.** `agent-lab-pilot-baseline` keeps pointing here even if the deployment
  candidate changes later; a new candidate gets its own tag.

## 9. Pending

- **Phase 4A:** the decisions in section 5.
- **Phase 4B:** the user-level installation (`tools/install.py --user`, with the user's approval).
- **Phase 4C:** the independent CSV verification with the global skill in a fresh session. The
  portability claim stays open until then.
- **Phase 4D:** the private Agent-Lab GitHub checkpoint (`origin/permission-parity` is behind the local
  branch), and the decision on `main`. Done on 2026-12-20:
  - **locally (D159):** `main` was fast-forwarded;
  - **on the user's approval (D160):** both branches and the four tags were pushed, and `main` was made
    the default branch.
- **After this closure:** the cleanup of Monitor pilot products inside Agent-Lab, a separate
  instruction and commit. Done on 2026-12-20: section 10.

## 10. Post-pilot cleanup of Monitor products (2026-12-20)

Done after the close, on the user's separate instruction, by Claude, on `permission-parity`, continuing
from `agent-lab-pilot-baseline` (`cea28e5`). Both baseline tags, the DCGG-Monitor repository and the
external backup were left unchanged. No model call was made.

### 10.1 Method

1. **Inventory.** Every file under `pilot/` and the supplied `DCGG-LP.zip` (853 files, 167.8 MB) was
   hashed (SHA-256). Each hash was compared with:
   - the external backup `%USERPROFILE%\DCGG-Projects\_backups\2026-12-18_monitor-pilot\`, by path
     and hash, against its `MANIFEST.sha256`;
   - every blob in the DCGG-Monitor repository's history;
   - the entries of `DCGG-LP.zip`;
   - the other files in the inventory.
2. **Backup re-verified the same day.** 853 manifest entries, no failure, no extra file. Every
   inventoried file has an identical copy at the same relative path there.
3. **Dependencies.** Checked before removal:
   - The two live probes need `pilot/prototype/app/DCGG-LP.html` and some of Claude's review
     captures: `tests/live/render_monitor_check.py` and `tests/live/render_sandbox_check.py`
     (`review/claude/final/{night,day}/…`). Both were kept.
   - The unit tests use pilot-like paths only in temporary folders.
   - No code, test, installer or record tool reads `DCGG-LP.zip`.
   - `xagent list` and `show` read only `.runtime/`.
4. **Removal.** A script re-hashed each file and its backup copy immediately before removing it,
   and would have stopped on any mismatch. There was none.

### 10.2 Removed: 318 files, 78.9 MB

All of these were untracked (`pilot/` and the ZIP are ignored by Git), so the removal appears in no
commit.

| Item | Files | Size | Where an identical copy remains |
|---|---|---|---|
| `DCGG-LP.zip` | 1 | 14.4 MB | Backup (section 10.4) |
| `pilot/prototype/baseline/DCGG-LP/` and `pilot/prototype/verify/DCGG-LP/`: unpacked copies of the supplied package | 113 | 30.0 MB | Every package file is in the ZIP and the backup; the 5 `__pycache__` files are in the backup |
| `pilot/prototype/app/` except `DCGG-LP.html`: the pilot's build of the Monitor (sources, assets, variants, docs, tests, scripts) | 48 | 7.1 MB | Each file is in the DCGG-Monitor history and the backup |
| `pilot/prototype/app/.preview/`: generated study pages and the agents' working renders | 147 | 27.3 MB | 80 also kept in `pilot/prototype/review/`. 67 only in the backup: 5 generated study pages and 62 working renders by Astra and Neon |
| `__pycache__` under `app/` and `tools/` | 9 | 0.1 MB | Backup |

The 62 working renders were intermediate products, not cited by any test report. The run records of
2026-12-17 still name them by path (section 10.6).

### 10.3 Kept in `pilot/prototype/`: 535 files, 88.9 MB

| Item | Files | Why |
|---|---|---|
| `DCGG-LP-Implementation-Report.md` | 1 | The pilot's implementation report |
| `app/DCGG-LP.html` | 1 | Input of both live render probes |
| `planning/` | 14 | Brief, proposals (English and Chinese), study interface v1, consultations |
| `records/` | 41 | T5 results, usage ledger, harness observations, idle, replay, pixel-regression and performance checks, portability and render baselines |
| `review/` | 470 | The cross-review and every author's review captures. The probes need part of `review/claude/final/` |
| `tools/*.py` | 8 | The pilot's measurement tools, for reproducing `records/` |

**Kept although uncertain.** 126 kept files (15.3 MB) are byte-identical to other kept files, mostly
the same capture at successive review checkpoints (`review/claude/integration-1`, `integration-2`,
`final`, `review/astra/snapshot-1`). A repeat shows that a study did not change between checkpoints,
and each checkpoint folder is cited as a complete set. Removing the repeats would save little and
break that.

### 10.4 The supplied package

`DCGG-LP.zip` in Agent-Lab (SHA-256 `3e43d4203bc0ddb5d1183be47f7cd91f32ec8b57d31044965b8993213f85a9ba`,
14,373,995 bytes) was identical to `_backups\2026-12-18_monitor-pilot\DCGG-LP.zip`, outside Agent-Lab.
The local duplicate was removed. No copy was saved to DCGG-Monitor, because an identical external copy
exists. The backup's README notes that the package contains third-party reference images without
publication rights, so it stays local.

### 10.5 Checks after the cleanup

| Check | Result |
|---|---|
| Live render probe `render_monitor_check.py` (headless Edge, no model) | Passed: 8 of 8 cases matched, no broker warning |
| Full offline suite | 549 tests OK, 1 skipped, 331 s, as at the close. The same single `ResourceWarning` as at the close |
| `src/`, `tools/` and `tests/` | Identical to `agent-lab-pilot-baseline` |
| Installed skill | Manifest SHA-256 `a0b20e439115…` unchanged; 43 of 43 files equal `b7eb6e7` |
| `xagent list` (installed copy) | Exit 0; reads the run index as before |
| DCGG-Monitor | `HEAD` `cd0f9a8`, clean, tags unchanged |
| Backup | 856 files; `MANIFEST.sha256` unchanged |
| Agent-Lab tags | `agent-lab-pilot-baseline` and `xagent-v0.11.1` unchanged |

**Evidence** (local): `.runtime/evidence/2026-12-20-post-pilot-cleanup/`. It holds:
- `pilot-inventory-before.json`;
- `deletion-manifest.json`: for every removed file, its hash, size, backup path and any other copies;
- the two scripts used;
- the suite and render-probe outputs after the cleanup.

**Restoring a removed file.** Copy it from the backup at the same relative path, then compare its hash
with the deletion manifest.

### 10.6 Where the run history is

Run records stay where xagent keeps them, so the lookup tools work unchanged. Nothing was moved or
deleted from `.runtime/`.

- **Run records:** `.runtime/runs/<date>/<run id>/`, 98 runs from 2026-12-16 to 2026-12-20, indexed in
  `.runtime/runs.jsonl`. This covers the Monitor runs too: their workspace was DCGG-Monitor, but the
  records home is Agent-Lab's (`xagent.pilot.json`).
- **Reading them** (from Git Bash, in Agent-Lab, no model call). Until Phase 4D this went through the
  project copy; it now uses either of two routes (until 2026-12-25 also in README §12):
  - the source adapter, which finds the pilot marker:
    `py -3.13 -I src/external-agents/scripts/xagent.py list --last 20`;
  - the installed adapter, with the records home set for that command only:
    `XAGENT_HOME="$PWD/.runtime" py -3.13 -I "$HOME/.claude/skills/external-agents/scripts/xagent.py" show RUN_ID`;
  - then `… show RUN_ID`, or `… show RUN_ID --part response` for the agent's reply.
- **Elsewhere:**
  - the earlier mechanics tests (`.runtime/mechanics/`) and Phase 2 outputs (`.runtime/phase2/`);
  - Claude's own renders (`.runtime/render/`);
  - the Phase 3A run `20261220-014727-neon-4db9`, which ran through an isolated installation:
    `.runtime/evidence/2026-12-20-phase-3a/isolated-install/`.
- **Paths named in older records.** The pilot runs of 2026-12-17 name files under
  `pilot/prototype/app/` that no longer exist in Agent-Lab. The backup has each one at the same
  relative path under `_backups\2026-12-18_monitor-pilot\`.

## 11. What the pilot found (added 2026-12-25, D214)

Until 2026-12-25 this overview was section 11 of the README. The table is unchanged.

The DCGG LP Monitor, a read-only desktop view of the three agents' activity, was the first real project built through
this infrastructure. Building it served as the joint pilot, in place of a synthetic test with three agents. On 2026-12-18
it became an independent project with a repository of its own.

| | Problem | Status at the close |
|---|---|---|
| H1 | Future-stage requirements reported as blocking the current task | Fixed in 0.9.0 (timing tags, charter v8); validated in real tasks |
| H2 | Neon's plan mode cannot list folders | Provider limit; briefs name the files |
| H3 | Usage thresholds counted tokens differently per provider | Fixed in 0.9.0/0.10.0; validated in real tasks, with an exact recount |
| H4 | Codex's effective reasoning effort cannot be verified | Provider limit; open |
| H5 | Change attribution credited same-named files to the wrong agent | Fixed in 0.8.0; validated in real tasks |
| H6 | Agents could not render their own visual work in their sandboxes | Render broker in 0.10.0; validated in real tasks |
| H7 | Neon's terminal could not write to a directory granted on continuation | Fixed in 0.10.0; validated live |
| R4-1 | Background runs with limitations or a request for input were labelled "failed" | `--background` in 0.11.0; validated live |
| R4-2 | A few Neon requests with almost nothing cached made most of a turn's usage | Explained (D140); cause unverified; cache diagnostics in 0.11.0 |
