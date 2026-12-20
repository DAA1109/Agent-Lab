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

## 1. The two baselines

| Repository | Baseline (local, annotated tag) | Commit | Recorded in |
|---|---|---|---|
| Agent-Lab | `agent-lab-pilot-baseline` | The commit that adds this note, on `permission-parity` | This note |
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
| Portability (global skill, fresh session) | **Open** | Phase 4C |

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
5. **Codex project trust:** whether `codex exec` behaves differently in an untrusted project is open.
6. **agy 1.6.1:** item 1 of section 4.
7. **Additional working directories:** granted per session, per project or per user.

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
  - `.runtime/runs/<date>/<run id>/`: every run's records;
  - `.runtime/evidence/`: `2026-12-18-h7-h6-fixtures`, `2026-12-20-phase-3a` and `2026-12-20-phase-3b`.
    The last holds this closure's outputs and both manifests (0.11.0 before the reinstall, 0.11.1
    after it);
  - `.runtime/policy/`: the governance baseline and reviews;
  - the other `.runtime/` folders;
  - the frozen pilot `pilot/` and the supplied `DCGG-LP.zip`, whose assessment is the separate
    post-3B instruction.

## 8. Returning to the known-good state

- **Look at the baseline:** `git switch --detach agent-lab-pilot-baseline`.
- **Continue from it on a new branch:** `git switch -c <name> agent-lab-pilot-baseline`.
- **Reinstall the baseline's adapter at project level, without changing branches** (from Git Bash):
  ```
  git worktree add <scratch>/pilot agent-lab-pilot-baseline
  py -3.13 -I <scratch>/pilot/tools/install.py --project "C:/Users/Daniel Xianzhao Xia/Agent-Lab"
  git worktree remove <scratch>/pilot
  ```
  Then check that the manifest's version is 0.11.1, and run `policy status`, `doctor neon` and
  `doctor codex` with the installed copy.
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
  branch), and the decision on `main`.
- **After this closure:** the cleanup of Monitor pilot products inside Agent-Lab (a separate
  instruction and commit), recorded below when done.
