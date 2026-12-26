# Infrastructure maintainer review after xagent 0.12.0 part 1

2026-12-23. The first maintainer review of DCGG LP: a read-only assessment of the whole infrastructure after
part 1 of xagent 0.12.0 was committed, written by Claude in the maintainer role. Agent-Lab was on
`xagent-0.12.0` at `5a06856`, clean. No provider CLI was run, no model was called, the full test suite was
not repeated, and nothing was installed, moved or changed. This file is the only addition.

> **Status (2026-12-23).** An assessment. Its findings and recommendations are proposals for the owner; none
> has been decided or implemented.
>
> **Later the same day (D173–D183).** The owner accepted the assessment and decided on UD-13 to UD-18 and on
> UD-2 to UD-4. One recommendation was not adopted: a help text that cannot be read still holds the launch
> (UD-14). Sections 9 and 12 give the present status of each finding and decision. The rest stays as written,
> and dated notes mark what has changed. The version the owner reviewed is kept with the recovery copy (D182).
>
> **After the corrective batch, the same day (D184–D188).** The defects, the wording and the small debts were
> corrected in the candidate, offline and against the stand-ins only. Two findings were added: R-RUN-09, which
> was corrected with them, and R-GOV-09, which was open then.
>
> **After the final corrective pass of 2026-12-24 (D189, D190).** An independent review of the corrected
> candidate found four remaining cases with synthetic input. Three refine R-RUN-07 and R-GOV-07; the fourth is
> R-GOV-09, on which the owner decided (UD-19). All four are corrected, again offline only. R-RUN-10 and
> R-TST-04 were added.
>
> **Closed the same day (D191, D192).** The owner accepted the corrections with their documented limits, which
> ends the corrective maintenance of stage 2 (D180). R-RUN-10 and R-TST-04 are in the backlog. The cleanup
> comes next, then stage 3.
>
> **Stage 2 closed, still 2026-12-24 (D182, D193).** A second recovery copy covers `b273b28`, and the cleanup of
> section 3.2 is done. The launcher (stage 4) comes before the installer (stage 3).
>
> **The installer, the same day (D196–D199).** R-INS-01 and R-OPS-03 are corrected in the candidate, offline only.
> R-INS-02 was added; it is in the backlog.
>
> **The dedicated Codex environment, the same day (D200–D202).** UD-5 is decided. R-DEP-03 and the technical part of
> R-DEP-05 are implemented in the candidate, offline only. R-RUN-11 was added and corrected with them. The owner
> accepted stage 5 with two corrections (D203).
>
> **Separated from the Monitor pilot, the same day (D204, D205).** The pilot is concluded. Of the two live checks
> that used `pilot/`, one is retired and the other no longer needs it. The folder is in a private archive. R-OPS-05
> lies outside the infrastructure programme.
>
> **Portable governance, 2026-12-25 (D206–D208).** UD-12 is decided and R-GOV-03 resolved in the candidate. R-GOV-10,
> R-RUN-12 and R-RUN-13 were added and corrected with it, offline only. R-TST-04 has a second observation.
>
> **The sharing mark, the same day (D210).** R-GOV-11 was added, confirmed with synthetic files, and corrected before the
> release by the owner's decision, offline only.
>
> **The user documentation, the same day (D211–D217).** R-DEP-06 and R-VER-05 were added. The first waits for later
> maintenance; the second is an accepted limitation. R-VER-06 was added and is in the backlog. R-REPO-03 was added,
> decided by the owner and corrected (D216).
>
> **The release candidate, the same day (D218).** Verified offline from a clean checkout, without a new finding
> ([report](../test-reports/2026-12-25-papercopter-0.12.0-candidate.md)). The standard test procedure is reassessed.
>
> **The validation on Razer, 2026-12-26 (D220).** Nine findings were added to section 9.1, with Razer's provisional numbers
> beside them ([report](../test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md)). R-VER-07 and R-RUN-14 are open
> P2 findings, whose timing the owner decides. R-DOC-04 and R-DOC-05 are resolved. The others are in the backlog.
>
> **The Main PC, the same day (D223, D224).** 0.12.0 is installed and in use there, without a new finding
> ([report](../test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md)). R-OPS-03 is resolved and UD-10 decided. R-VER-07 and
> R-RUN-14 stay in the backlog; neither is corrected before 0.12.0. The owner accepted the results and the dispositions,
> and R-DEP-05 and R-VER-01 are resolved (D225).

## How to read this review

| Term | Meaning here |
|---|---|
| **Confirmed** | Read in the code or in a record, or reproduced. Each finding says which |
| **Inferred** | Follows from the code or the records, but was not reproduced |
| **Hypothetical** | Possible, but what would trigger it has never been observed |
| **Synthetic check** | An offline run of xagent against a copy of the test suite's stand-in CLIs, made for this review in a temporary folder. It shows what xagent does with a given answer, not what a real CLI answers |
| **P0 to P3** | The priorities of the [Main PC engineering review](2026-12-21-main-pc-engineering-review.md), section 6.1. P0: a deployment cannot be reproduced, or a wrong safety outcome can pass silently. P1: a wrong coordination decision or false test assurance. P2: reliability or maintenance cost, visible or bounded. P3: documentation and hygiene. *2026-12-24 (D191):* new findings follow the owner's scale in [architecture.md](../architecture.md), section 1; here, R-RUN-10, R-TST-04 and R-INS-02 do |
| **Class** | A functional defect, B technical debt, C documentation, D files and operations, E optional improvement, F intended behaviour |

The brackets after a finding's title give its class, priority and recommended timing. "Why it matters" includes
the consequence of leaving the finding as it is. Existing finding and decision numbers are reused, and new ones
continue the same series. Line numbers refer to `5a06856`.

## 1. Executive assessment

**DCGG LP is in good engineering health.** The installed 0.11.4 matches its release tag file for file, and the
0.12.0 candidate is what its records say it is. No new finding is P0 or P1, and none needs urgent correction.
The four P0 deployment gaps registered on 21 December (R-DEP-01 to R-DEP-04) are still open and belong to the
planned deployment stage.

| Area | Assessment |
|---|---|
| Files and repository | Clean. Nothing unsuitable is tracked. About 48 MB of untracked residue can be removed |
| Code | Good. There is almost no dead code. Complexity is concentrated in one module, `compat.py` |
| CLI compatibility | The concerns are separated correctly. One rule is stricter than the owner's priorities suggest |
| Tests | Strong. One test scenario does not test what its name says |
| Documentation | Excellent on history, weaker on current status and next steps |
| Operation | In ordinary use the design follows the owner's priorities |

What needs attention, in order:

1. **Part 1 has no second copy** (R-OPS-04). About 10,600 lines of work exist as one local commit on one PC.
2. **The plan after part 1 is not in the repository** (R-DOC-02). A new session could not tell what comes next,
   nor what the owner has already decided about it.
3. **The owner cannot overrule one launch check** (R-VER-03). If a CLI's help text has a layout xagent does not
   recognise, every delegation to that provider stops until xagent's code changes. This happened once during
   development. (*2026-12-23: held are the launches that need the unclear interface, and a change to xagent is not
   the only way out; see D174.*)
4. **Four small corrections would finish part 1** (R-GOV-07, R-RUN-07, R-TST-03, R-GOV-08).
5. **Several documents that describe the current state are out of date** (R-DOC-01).
6. **The compatibility layer should now be frozen** (R-MNT-01). It is sound, and it already covers more rare
   situations than a personal tool usually needs.

Items 1 and 2 should come before deployment development. Items 3 to 5 belong before the 0.12.0 release. Section
10 gives the full order, and section 12 the decisions needed.

## 2. Current system and maintenance readiness

### 2.1 The expected state, checked

| Expected | Found |
|---|---|
| Branch `xagent-0.12.0`, HEAD `5a06856`, parent `ba7e871`, clean | Confirmed. `ba7e871` is also `main` and the last known state of GitHub's `main` |
| About 10,626 insertions in 52 files | Confirmed: 10,626 insertions and 201 deletions in 52 files. The insertions are 4,386 lines of adapter code, 4,862 of tests and fixtures, and 1,378 of documents and configuration |
| Not merged, tagged, installed or pushed | Confirmed in the local repository. GitHub was not queried |
| Installed release 0.11.4 with charter v8 | Confirmed. All 43 installed files match `xagent-v0.11.4` (`tools/verify_install.py`) |
| Candidate 0.12.0 with charter v9; latest decision D172 | Confirmed. D01 to D172 have no gaps, duplicates or undefined references |
| 855 tests: 854 passed, 1 skipped, 1 warning | The code holds exactly 855 test methods. The pass figures come from the recorded run |

### 2.2 What the system is

DCGG LP lets one person work through Claude Code and, on explicit request, have parts of a task done or checked
by two other AI agents. It is a personal environment on one Windows PC, with a second PC for validation.

| Part | Role |
|---|---|
| The owner | Decides requirements, design, permissions, risks and releases |
| Claude Code | The owner's only interface. Plans, delegates on request, integrates, reports, and maintains the infrastructure |
| The `external-agents` skill | Tells Claude when and how to delegate |
| `xagent` | The adapter: a program that turns one delegation into one checked and recorded run |
| Neon (through `agy`) and Codex (through `codex exec`) | Do the delegated work, each in its own harness |
| The charter | The common rules, placed before every brief |

Five words describe different things and are easily mixed up:

- **Orchestration** is Claude deciding, within the owner's request, who does what and in which order.
- **Delegation** is one run: a brief goes out and a result comes back.
- **Control** prevents. It is the sandbox and access profile of each CLI.
- **Monitoring** notices afterwards. It compares files, and reads the agents' own action records and token use.
- **Governance** sets the rules and checks that they are current: the owner's global instructions, the charter,
  and the policy check before each run.

Only control can stop an agent, and it belongs to the CLIs. xagent chooses the profile and reports what it sees.
The documents state this correctly.

### 2.3 Permissions and authorisation

- An external agent takes part only when the owner asks for it in the current task.
- All agents have the same ordinary development permissions. Changing DCGG's own infrastructure is reserved for
  Claude (D89).
- Each run uses an access profile, `develop` or `read-only`.
- Before each run, xagent checks that the rules have not changed since Claude last reviewed them. If they have,
  it refuses with exit 12.
- Three situations in a delegation need the owner's acceptance, recorded in the owner's words: continuing a
  conversation past the usage limit, one delegation whose access restriction cannot be verified
  (`--accept-unverified`), and a consultation in Restricted Mode (`--accept-consultation`).
- A continuation inherits its conversation's settings and directories, but never `--accept-unverified`. The
  acceptance of a consultation carries through that conversation while its conditions stay the same.

### 2.4 What lives where

| Kind | Where | State |
|---|---|---|
| Development source | `src/external-agents`, `tools/`, `tests/`, `docs/` | The 0.12.0 candidate |
| Published release | `main` and the tag `xagent-v0.11.4` on GitHub | 0.11.4, with later documentation commits on `main` |
| Installed skill | `~/.claude/skills/external-agents` | 0.11.4, verified |
| Run records | `%LOCALAPPDATA%\xagent` for the installed skill, `.runtime/` for the source adapter | In use; not in Git |
| Machine-level parts | Both CLIs, Python 3.13, the dedicated Codex home, the `codex-lab` launcher, Claude Code's settings | Outside the repository, recorded in the machine notes |

### 2.5 The Main PC and Razer

The Main PC is where DCGG LP is developed and used. Razer is an independent second PC that installs a release
from GitHub and tests it: V0 to V4 on 0.11.3, and the regression on 0.11.4. Part 1 has not been there.

Razer shows that a release can be installed and updated elsewhere. It can no longer show a **first**
installation, because Python 3.13, a reviewed policy and a Codex home already exist on it. This matters for the
planned rehearsal (section 10.3).

### 2.6 Could a new maintainer take over?

**Yes for understanding, maintaining and recovering the system. Not yet for continuing its development.**

The past is recorded unusually well. Every decision has a number, a reason and its evidence. An installed copy
can be verified and rolled back from Git alone, and the offline tests need no account or secret. What is missing
is the present: where the work stands and what follows.

| Knowledge | Where it is now | Should it be in the repository? |
|---|---|---|
| What follows part 1, and the owner's recent decisions about it | Development conversations and the brief for this review | **Yes.** R-DOC-02 |
| The placement principle: a capability belongs in the infrastructure only if it would still be useful without the application that asked for it | Claude's auto-memory only | **Yes.** It guides design. One sentence in `architecture.md` is enough |
| The source of the `codex-lab` launcher and the settings of the dedicated Codex home | The Main PC | **Yes.** Already planned (R-DEP-03, R-DEP-04) |
| Installation history, `PATH`, links between program folders | Machine notes on the Main PC | No. They concern one machine; the planned guide should give the general form |
| Unsanitised run records and live evidence | `.runtime/` on the Main PC | No. They are private, and the reports state what each conclusion rests on |
| The standing permission to record automatic CLI updates | Auto-memory and D103 | Already there |

### 2.7 Matters carried forward

- **Known limitations:** README section 10, and "not verified" in D172 and the
  [B4 report](../test-reports/2026-12-23-xagent-0.12.0-b4-live.md).
- **Open findings:** the Main PC engineering review, section 6.2. Section 9.2 below updates it.
- **Open owner decisions:** UD-2 to UD-5, UD-7 to UD-10 and UD-12 of that review. Section 12 says which are
  needed now.

## 3. Filesystem and repository hygiene

### 3.1 Tracked files

The 181 tracked files are in order.

- No generated, temporary or abandoned file is tracked. Names and folders follow one pattern.
- The scripts in `tests/live/` come from earlier stages. They record how the live checks were made and are worth
  keeping. Two of them use the untracked `pilot/` folder.
- None of the 208 relative links in the documents is broken.
- A search found no credential, key, private e-mail address or computer name. The Windows account name occurs in
  a few older places. The Phase 4D report lists them, and they were already public when the owner confirmed the
  public repository (D167). Removing them now would be cosmetic, because the history keeps them.

### 3.2 Proposed cleanup inventory

Nothing was deleted. Sizes are approximate.

*2026-12-24 (D182), after the final inventory:* the first three rows are done. The seven `__pycache__` folders and
the three test folders are removed (182 files, 1.9 MB), and so are the contents of `%TEMP%\dcgg-lp-pilot`
(302 files, 47 MB). That folder itself stays, empty: tools of DCGG-Monitor stop with an error if it does not exist
(R-OPS-05). Nothing marked "Keep" was removed or changed. *Later that day (D204):* `pilot/` was moved whole to a
private archive outside Agent-Lab, after its files had been compared with the backup of the pilot.

| Material | Size | What it is | Retention value | Recommended disposition |
|---|---|---|---|---|
| Seven `__pycache__` folders under `src/`, `tests/` and `tools/` | 1.7 MB | Generated: compiled copies that Python makes. Ignored by Git and left out by the installer | None; rebuilt when needed | **Safe to remove** |
| Three `xagent-test-*` folders in `%TEMP%` | 0.5 MB | Residue of interrupted offline tests on 20 and 23 December; synthetic content | None | **Safe to remove** |
| `%TEMP%\dcgg-lp-pilot` | 46 MB | Browser profiles and page captures from the pilot, 18 to 20 December | None for the infrastructure; can be regenerated | **Safe to remove**, once the owner confirms that no DCGG-Monitor work uses it |
| `%TEMP%\dcgg-render` | Empty | The render broker's working folder | Active dependency | Keep |
| The previous `agy` program beside the current one | 333 MB | Left by agy's own updater | A possible recovery copy, managed by the provider | Leave to agy |
| `.runtime/runs` | 29 MB, 98 runs | Records of the pilot's runs | Historical evidence; source of recorded test data | Keep |
| `.runtime/evidence` | 13 MB, 30 folders | Evidence behind tests, releases and reviews | Historical evidence | Keep; see 3.3 |
| The rest of `.runtime` | 0.6 MB | Policy baseline, run index, early experiments | The source adapter needs the first two | Keep |
| `pilot/` | 87 MB, 535 files | What remains of the Monitor pilot; ignored by Git | Historical; two live checks can use its page | Keep, as decided ([pilot closure](../pilot-closure.md), section 10.3) |
| `%LOCALAPPDATA%\xagent` | 0.4 MB | Records and policy baseline of the installed skill | Required runtime state | Keep |
| Backup of the installed 0.11.3 | 0.8 MB | Verified rollback copy | Recoverable from its tag as well | Keep until 0.12.0 is installed, then decide |
| Backup of the pilot | 163 MB | Full copy made before the pilot's cleanup | The only copy of some working images | Keep |
| 14 finished local branches | Negligible | Work already contained in `main` | None beyond `main` | Optional: may be deleted |
| `tests/fixtures/` | 0.1 MB, tracked | Recorded help texts, sanitised replays, sample replies | Reusable test data | Keep |

### 3.3 Evidence retention

Retention is proportionate. Five days of intensive piloting produced 29 MB of run records, and the installed
skill has added 0.4 MB since 20 December. Storage will not become a problem.

Traceability is good and has improved. Since 22 December every evidence folder has a README and a checksum list.
Of the 30 folders, 11 have no README and five of those have no checksum list either, but a tracked report
describes each of the five. The practice itself is not written down (R-REPO-02).

### 3.4 Findings

**R-OPS-04 · Part 1 has no second copy** (D · P2 · now)

- **Observed:** the part 1 commit is on a local branch only. GitHub's `main` stops at `ba7e871`, as far as the
  local repository knows, and the two known backup folders do not hold the commit. I did not look elsewhere.
- **Why it matters:** a disk failure would lose about 10,600 lines of reviewed and tested work. `.runtime/` is in
  the same position, though the reports keep its conclusions.
- **Basis:** confirmed for the places named.
- **Smallest remedy:** a Git bundle, a single file that holds the repository with its history, copied to a place
  the owner chooses. Pushing the branch would also work, but the repository is public, so a push would publish
  the candidate.
- **Risk of the remedy:** none for the code. Where the copy goes is the owner's decision (UD-13).
- *2026-12-23 (D182):* a verified bundle now exists, on the same physical disk. It protects against mistakes in
  the repository, not against the loss of the disk or the PC. In that respect the finding stays open.
- *2026-12-24 (D182):* a second verified bundle covers the branch at `b273b28`, on the same disk.

**R-REPO-02 · Local residue, and an unwritten practice for evidence folders** (D · P3 · on approval)

- **Observed:** the residue in 3.2. The evidence practice of 3.3 is followed but not recorded.
- **If left unchanged:** no harm. A future session might treat evidence as residue, or the reverse.
- **Smallest remedy:** remove the first three rows of 3.2 on approval, and add one sentence to `architecture.md`
  section 9 on naming, README, checksum list and "nothing is deleted without the owner's decision". Do not rework
  the older folders.
- *2026-12-23 (D182):* the cleanup is approved in principle. It follows a final inventory, at maintenance closure.
  The local branches are kept as well.
- *2026-12-24:* **resolved.** The cleanup is done (3.2), and the practice is written down (D188).

**R-OPS-05 · Tools of DCGG-Monitor need a temporary folder that they do not create** (E · P3 · future Monitor
development; added on 2026-12-24 at the cleanup)

- **Observed:** six of the Monitor's tools, `concept_capture.py` and `live_check.py` among them, put browser
  profiles and page copies into `%TEMP%\dcgg-lp-pilot` and stop with an error if the folder is missing. Any cleanup
  of `%TEMP%` can remove it.
- **Basis:** read in their code; the tools were not run.
- **Smallest remedy:** they create the folder themselves. That is a change to DCGG-Monitor, not to this
  infrastructure. Until then the empty folder is kept, or made again by hand.
- *2026-12-24 (D204):* outside the infrastructure programme, and so not in its backlog.

## 4. Code quality and technical debt

### 4.1 Overall

The adapter has 14,818 lines in 34 files and uses only Python's standard library. Its modules have clear
responsibilities, errors carry a cause and a confidence, and comments explain why rather than what. Stored state
is limited to run folders, a run index, the policy baseline and one evidence record per CLI build. The result
format is versioned, and older records stay readable. The size of the larger modules is mostly justified by what
they do.

| Module | Lines | Assessment | Action |
|---|---|---|---|
| `compat.py` | 2,539 | Sound and well ordered, but 17% of the adapter and much of it for rare situations | Freeze (R-MNT-01) |
| `runner.py` | 1,359 | Long because a run has many stages. They are explicit and in order | Leave |
| `cli.py` | 1,288 | Contains one job that is not a command's: carrying out a recheck | Defer (R-MNT-02) |
| `process.py` | 607 | Strong. No shell, and every process of a run ends with it | Leave |
| `governance.py` | 565 | Clear: snapshots, changes, findings | Leave |
| `attribution.py` | 396 | Careful to say "possible" or "unknown" where evidence is weak. R-GOV-07 lies in its input | Correct the input |
| `storage.py` | 211 | Simple records that are only added to | Leave |
| Drivers and event parsers | 2,577 | The right place for provider details. One check exists in one driver only | R-RUN-07 |
| `render/` | 1,888 | Isolated from the rest and well tested | Leave |

Behaviour that should be the same for both providers is almost always in shared code. The exceptions are
R-RUN-07 and one Codex-specific sentence in `compat.py` (R-MNT-03).

### 4.2 Functional defects

**R-GOV-07 · Copying a file is judged by the wrong path** (A · P2 · before release)

- **Observed:** xagent treats every path in an agy file operation as a changed file. A copy names two paths: the
  source, which is only read, and the destination, which is written. The outcome depends on what agy calls them:

  | Operation (synthetic) | Argument names | xagent reports | Correct? |
  |---|---|---|---|
  | Copy from outside into the workspace | `Source`, `Destination` | The outside source as an `out_of_scope_write`, exit 10 | **No, a false alarm** |
  | Copy from the workspace to outside | `SourcePath`, `DestinationPath` | Nothing, exit 0 | **No, a missed write** |
  | Copy from the workspace to outside | `Source`, `Destination` | The outside destination | Yes |
  | Move from outside into the workspace | `Source`, `Destination` | The outside source, which a move removes | Yes |
  | Rename inside; delete outside | `OldPath`, `NewPath`; `Path` | As expected | Yes |

- **Evidence:** `agy_transcript.py:51–54` and `:290–294`; `attribution.py:339–376`. Reading the code shows a
  second effect: if someone else changes a copy's source during the run, that change is attributed to the agent
  (`attribution.py:260–262`).
- **Why it matters:** the report of outside writes is new in part 1. A false alarm weakens trust in it. A missed
  write is the case it was made for.
- **Basis:** confirmed with synthetic operations. Real agy copies have never been recorded: in the 54 Neon runs
  kept in `.runtime/`, files were changed only through `write_file`, `edit_file` and commands. Codex is not
  affected.
- **Smallest remedy:** for a copy, count only the destination, and accept the `…Path` form of the two names
  already recognised. Where no destination can be recognised, record a possible change rather than none. Add a
  test for each direction.
- **Regression risk:** low. The change is a few lines in one parser that already has many tests.
- *2026-12-24 (D189):* after the first correction (D184), a move whose record named only the destination still
  counted as complete, although a move also removes its source. Both ends are now judged alike: the one that is
  named counts, the other is reported as not known, and the record as incomplete. Confirmed with synthetic
  records.

**R-RUN-07 · A Neon continuation that lands in another conversation goes unnoticed** (A · P2 · before release)

- **Observed:** if a CLI continues in a new conversation instead of the requested one, the agent has lost the
  earlier context. For Codex, xagent warns, records a break and holds further continuations. For Neon it says
  nothing. In a synthetic check the run ended as `success` with exit 0, and the next continuation went ahead.
- **Evidence:** `codex.py:309` and `:461–468`, compared with `agy.py:262–270`. Shared code already makes the
  comparison (`compat.py:2101`) but uses it only to decide which run was the last success.
- **Why it matters:** Claude would integrate an answer from an agent that had not seen the earlier work.
- **Basis:** xagent's behaviour is confirmed. Its trigger is hypothetical: agy has never been seen to do this. The
  installed 0.11.4 has the same gap.
- **Smallest remedy:** apply one shared rule to both providers. A reply without any conversation id must not
  count as a different conversation.
- **Regression risk:** low. Continuations are well covered by tests.
- *2026-12-23 (D175):* approved, with a wider scope: authorisations tied to the conversation, usage accounting,
  the reading of the transcript and the targeted recheck. The regression risk has to be judged again against the
  owner's detailed instructions.
- *2026-12-24 (D189):* three refinements, confirmed with synthetic records. (1) If the record of the
  conversation that answered could not be read, the run ended in an internal error and the mismatch was lost.
  Now the mismatch, the reply, the usage and the break stand, and the transcript counts as unavailable.
  (2) agy's times have whole seconds, so an earlier step of that conversation in the launch's own second could
  count as this run's. The run's steps now begin at its own message, the only `USER_INPUT` step recorded since
  the launch; without exactly one, the record counts as unavailable. (3) The messages say that continuity
  cannot be confirmed, not that the context was missing.
- **Known Limitation:** agy's steps do not say which turn they belong to. If another client runs a turn in that
  same conversation at the same moment, its steps cannot be told apart from this run's. The position also rests
  on agy recording each run's message with its time. All 57 recorded Neon runs with a transcript hold exactly
  one such message; that it carries a time is not in the records and needs live validation. Without a time, the
  record counts as unavailable.

**R-RUN-09 · Unusual line separators shift the reading of agy's transcript** (A · P3 · corrected in the batch;
added on 2026-12-23 during the corrections)

- **Observed:** a continuation reads agy's transcript from the position recorded before it. The position counts
  newlines only, but the reader also split at three characters that may stand inside a step's text (U+2028,
  U+2029 and U+0085). In an earlier step, such a character could make an earlier write count as this run's. In
  one of the run's own steps, it could hide that step's write. The reader of the subagents' transcripts dropped
  such a step with its usage.
- **Basis:** confirmed with transcripts written for the test. It is not known whether agy writes these characters
  unescaped. The installed 0.11.4 has the same fault.
- **Done:** both readers split at newlines only, as the readers of agy's model requests and of Codex's event
  stream already did.

**R-RUN-10 · A finished render can be reported as an error** (A · P2 · backlog; added on 2026-12-24 during the
final corrective pass)

- **Observed:** one complete run of the test suite had a single failure, in a render test
  (`test_the_monitor_runs_when_present_and_must_pass` in `test_render_check.py`). The render client saw the
  broker's result file, could not read it ("Permission denied") and gave up. On Windows, a file that has just
  been put in place can be visible for a moment before another process may open it. The client asks once. The
  broker, by contrast, already tries again when it writes its status file.
- **Basis:** confirmed with the unchanged render code, which has been the same since 0.11.1. The installed 0.11.4
  therefore has the same fault. The failed test, the measurements and the scripts are in the private evidence,
  `.runtime/evidence/2026-12-24-xagent-0.12.0-final-corrective-pass/`. That test is retired since (D204). The finding
  stays, because the client reads a result as before.
- **How often:** in one of the twelve complete runs of 23 and 24 December that had many tests at a time. Asking at
  the client's own rhythm, 2 of 18,560 results met that moment, which usually lasts less than a millisecond. No
  recorded run mentions the error (2,362 finished renders), though the records do not hold everything an agent
  saw.
- **Why it matters:** the agent is told that a render failed although the image exists. The error is visible, the
  request can be repeated, and nothing wrong is accepted. The test suite can fail now and then for this reason.
- **Smallest remedy:** let the client try the reading again for a moment, as the broker does. **Regression
  risk:** low.
- **Decision (UD-20, D192):** backlog, P2; nothing was changed. To be reconsidered with future render or Monitor
  development, or if ordinary use shows a material effect. It does not block the release by itself.

### 4.3 Technical debt

Technical debt is work that functions today but makes later changes slower or riskier.

**R-RUN-08 · One decision depends on the wording of a message** (B · P3 · with the corrections)

- **Observed:** whether a request reached the CLI is read from the start of an error message, "could not start
  the agent CLI". The text is written in `process.py:507` and `:511` and compared in `runner.py:1056` and
  `compat.py:2116`. The only test supplies its own copy of it (`test_compat_review.py:487`).
- **Why it matters:** someone improving that sentence would break the "nothing was sent" report while every test
  still passed.
- **Basis:** confirmed by reading. A second link of this kind, "files changed during a read-only run", is covered
  by end-to-end tests.
- **Smallest remedy:** define the text once and use it in all three places. **Regression risk:** minimal.

**R-MNT-01 · Complexity is concentrated in the compatibility layer** (B · P3 · reasonable deferral)

- **Observed:** `compat.py` identifies the program, reads help texts, stores evidence, decides on breaks and
  Restricted Mode, writes the diagnosis and brief, and plans rechecks. The code is orderly. The cost lies in the
  combinations: six control cases, two providers, new runs and continuations, and two access levels.
- **Why it matters:** a change here needs more thought and more tests than anywhere else. Several of the
  situations it handles have only ever been produced by tests.
- **Smallest remedy now:** none in code. Treat the layer as complete: no new case, state or kind of evidence
  unless a real event requires it.
- **Later:** if it must change substantially after the release, divide it along its existing seams (identity and
  help; evidence and breaks; brief and diagnosis) without changing behaviour. Dividing it now would disturb code
  that has just been validated.

**R-MNT-02 · Recheck logic sits in the command module** (B · P3 · reasonable deferral). `cli.py:817–1062` carries
out rechecks, and the part of `cmd_retry` for a run without a conversation (`:459–485`) repeats much of what
builds a continuation (`:375–410`). A rule added to one could be forgotten in the other. Move and merge them when
one of them next has to change, not before.

**R-MNT-03 · Small leftovers** (B · P3 · with the next code change)

- `compat.py:379–381` still accepts a help record from an unreleased development version.
- `compat.py:1661` names the Codex launcher in shared code, although drivers have a field for this
  (`SIGN_IN_REMEDY`).
- `compat.py:2419–2423`: a note in `doctor` runs two statements into one sentence.
- Defined but unused: `EXIT_MODES` (`common.py:36`), `EVENT_TYPES` (`codex_events.py:36`),
  `MAX_PATTERN_CANDIDATES` (`pathmatch.py:26`), the field `workspace_tracked` (`base.py:179`) and two imports.
  `is_infra_path` (`governance.py:76`) is used only by tests.
- *Added 2026-12-23:* the code and the adapter reference ask for Python 3.10 or later (`cli.py:1265`,
  `xagent.py:9`, `__init__.py:15`, `adapter.md:5`). One call, `os.path.isjunction` in `governance.py:405`, exists only
  from 3.12 on; 0.11.4 has it too. With the prescribed 3.13 nothing fails. State the tested version and correct
  the check.

### 4.4 Possible simplifications

| What | Why it exists | What depends on it | Risk | Worth doing? |
|---|---|---|---|---|
| One sentence for the monitored scope instead of two | Written separately in `compat.py` and `governance.py` | Brief and run record | Minimal | Yes, with R-GOV-08 |
| Remove the unreleased help format | Early development of part 1 | Nothing released | Minimal | Yes, with R-MNT-03 |
| Remove the older `compatibility` field of a result | Kept for existing readers (`adapter.md:360`) | Possibly DCGG-Monitor | Unknown until the Monitor is checked | Not now |
| Merge the five or six helpers that test whether a path lies inside a folder | Each answers a slightly different question | Security checks among them | Moderate | No |
| Remove cases D and E and the handling of unreadable programs | They cover a break that cannot be tied to a build | Restricted Mode | Moderate; reopens D169 | No. Freeze instead |

### 4.5 Rare cases noted and left as they are

*Added on 2026-12-24, during the final corrective pass.* Read in the code or produced with the stand-ins; none
has been seen with a real CLI.

- If agy's record of the requested conversation cannot be read just before an ordinary continuation, the launch
  stops with an internal error (exit 1). Nothing is sent and nothing is lost.
- In a read-only run, an agy file operation whose outcome cannot be tied to its call is no finding, and does not
  keep the run from counting as evidence for the read-only control. The snapshots still show such a change,
  unless Git ignores the file.
- Where the start of a run's steps is not established, the cache diagnostics choose the run's requests by time,
  and say so. A request in the launch's own second may then be missing from the run's figures.

## 5. CLI integration and compatibility maintenance

### 5.1 Are the concerns kept apart?

Yes, with one exception.

| Question | How xagent answers it | Kept apart? |
|---|---|---|
| Does this build offer what xagent needs? | From the CLI's own help, once per build | Yes |
| Does it behave as expected? | Only from real runs | Yes |
| How does it present itself? | Layout and wording are tolerated: eight other layouts of agy's help and one of Codex's read alike in the tests | **Mostly.** An unfamiliar layout still stops a launch (R-VER-03) |
| Which program is it? | A fingerprint (SHA-256) of the program, read before and after a run | Yes |
| Is it signed in and healthy? | Codex: its status command at each launch. Neon: a launch says `NOT CHECKED`, and `doctor` asks for its models | Yes |
| Can it be used now? | Derived from the answers above | Yes |
| What has been validated? | A count for each build. It informs and never blocks | Yes |

### 5.2 Routine upstream changes

| Change | What xagent does | xagent change needed? | Basis |
|---|---|---|---|
| New version, same interface | Evidence starts again, and the launch goes ahead | No | Live: agy 1.6.2 to 1.6.3 (B4) |
| Help rearranged or reworded | Read alike | No, for common layouts | Offline tests |
| Help in an unfamiliar layout | Holds every launch of that provider | **Yes, today** | Live once (B3), and a synthetic check |
| An option marked as deprecated | Nothing changes. Codex's `-c`, used at every launch, is in this state (`codex.md:65`) | Not until it is removed | Reading |
| An option removed or renamed | Holds the launches that pass it | Yes, rightly | Offline tests |
| Codex's model list changed | A missing model gives a warning. A model listed without the requested effort is held | No | Offline tests |
| New fields or events in the output | Counted and reported, never a break | No | Offline tests |
| Codex's sign-in wording changed | Holds Codex | Yes, deliberately: the check enforces the ChatGPT sign-in rule (D74) | Reading |
| The CLI updates itself during a run | The run counts for neither build | No | Offline tests |

The check costs little. In the B3 records a complete `doctor` check took 2 to 4 seconds per provider. A
fingerprint of either program (333 and 401 MB) took about 0.25 seconds when measured for this review.

### 5.3 The balance of errors

A compatibility check can be wrong in two ways. It can let a broken CLI through, or it can stop a working one.
Part 1 guards well against the first. The second has one weak point.

**R-VER-03 · The owner cannot overrule a hold caused by a help text** (F, with a recommended change · P2 · before
release, if agreed)

- **Observed:** a launch needs every option it passes to be listed in the CLI's help. If the help cannot be read,
  or an option is not listed, the launch is held with exit 6. In a synthetic check `--accept-unverified` did not
  release it, and the message did not say that the acceptance does not apply.
- **Evidence:** `compat.py:1643–1650`; D168, D169 and D171. Confirmed by reading and by the synthetic check. This is
  intended behaviour, not a defect.
- **Why it matters:** the message says "This is not evidence of a break", and the diagnosis of an unlisted option
  says that the CLI's own refusal or acceptance would settle the question. xagent never allows that attempt, so
  the only ways on are to change xagent's code, use the other provider or go back to 0.11.4.
- **Likelihood:** it has happened. In Stage B3 agy's real help could not be read, and every Neon launch was held
  until the code changed (D171). That layout is now read, but agy updated itself five times between 16 and 23
  December.
- **The inconsistency:** where a *control* may be failing, the owner may accept one delegation (case D). Where
  only a *help text* is unclear, which is less serious, the owner may not.
- **Smallest remedy:** let `--accept-unverified` cover this reason too. It would apply to one delegation, record
  the owner's words, leave Compatibility at `CANNOT VERIFY` and credit nothing. Confirmed breaks, Restricted Mode
  and the Codex sign-in check stay as they are.
- **What could go wrong:** a CLI that silently ignored an unknown option could run without its sandbox. Command-line
  programs of this kind normally refuse unknown options before doing anything, but this is inferred. No real
  refusal has been recorded for either CLI, and the owner deferred that check (D172 (9)). One command per CLI
  with a made-up option and no prompt would settle it.
- **Regression risk:** low to moderate. The acceptance already exists for case D. Tests must show that it does not
  carry over and does not bypass a confirmed break.
- *2026-12-23 (D174):* the owner keeps the design. What counts is whether the options a launch needs can be
  identified reliably, not how the help is laid out. The acceptance is not extended, and no made-up option is
  tried. Held are the launches that need the unverified interface, until it can be established again: for example, a
  help text for `codex exec resume` that cannot be read holds Codex continuations only. The finding is closed as
  intended behaviour. The message is R-VER-04.

**R-VER-04 · The message of such a hold leaves two questions open** (C · P3 · with the corrections; added on
2026-12-23 after D174)

- **Observed:** the owner should see what could not be established, which operations are held, what remains
  available and whether an acceptance applies. The message answers the first and the third. It speaks only of
  "this launch", and it does not say that `--accept-unverified` does not apply. If that option was given, xagent
  prepares a sentence saying that it was not used, but a refusal drops it. For a missing option the message also
  refers to the CLI's "own refusal or acceptance", which xagent never tries out.
- **Evidence:** `compat.py:1147–1207`, `:1508` and `:1643–1650`; `runner.py:866–870`. Confirmed by synthetic checks.
- **Why it matters:** the owner may try an acceptance that cannot work, or misjudge how much of the provider is held.
- **Smallest remedy:** name the held operations, as `doctor` already does, and say in one sentence that no
  acceptance applies. What is held stays the same. **Regression risk:** minimal.

### 5.4 Identity and versions: R-VER-02 and R-VER-01

**R-VER-02** asked for a check and record of which program is really used. Part 1 answers most of it.

| Asked for on 21 December | Now |
|---|---|
| Notice a program replaced under the same version | Done. The evidence restarts for the new build |
| Record path, size, time and SHA-256 | Done, for each build under `<records>/compat/<agent>/builds/` |
| Record the identity with each run | Done in `result.json` rather than `invocation.json`. This is sufficient |
| Warn on a change | Not done. In a synthetic check nothing told the user that the build had changed |
| Name the owning store, which matters on Razer, where Codex's path leads into the desktop app's package | Not done. The resolved path shows it to someone who looks |
| Verify the publisher's signature | Not done, and not needed for this project |

I recommend closing R-VER-02 as resolved by part 1 and moving the owning store to R-DEP-05, where the Codex
layout is handled anyway. A one-line note on the first use of a new build is optional. Nothing should be built
only to match the original wording.

**R-VER-01** said that the registry's version list lags behind the installed CLIs and that no procedure promotes
a version. Since D168 a version missing from the list neither warns nor refuses, and each build earns its own
evidence. The need has largely gone, and with it the promotion in UD-9 and stage M1-D. I recommend closing it with
the release.

### 5.5 Unpinned CLIs

The decision is right for this project. agy offers no documented way to stay on a version. Codex is already
installed at a fixed version with its update check off. Pinning would add upkeep and postpone the same questions.
What an unpinned design does need is a quick way to continue when xagent's check is wrong and the CLI is not.
That is R-VER-03. (*2026-12-23: not adopted, D174.*)

*2026-12-24 (D200):* the sentence about Codex describes the Main PC. xagent does not rely on it: how the CLI is
updated is the user's decision, and the setting is neither checked nor part of the standard configuration.

## 6. Test infrastructure

### 6.1 Overall

The suite is a real strength. It has 855 tests in 45 modules, needs no account, and gives each test its own
temporary folder. Defects found in use were reproduced as tests before they were corrected.

I looked for tests that could pass without evidence. One test has no assertion and 17 only assert that something
did *not* happen. All 18 are deliberate. Thirteen assertions run only under a condition, and one of them matters
(below). I found no redundant test worth removing.

### 6.2 Findings

**R-TST-03 · A test scenario crashes where it should finish normally** (A, in the tests · P2 · before release)

- **Observed:** the scenario `resume_new_thread` should imitate Codex continuing in another conversation and
  finishing normally. The stand-in sets the new conversation id (`fake_codex.py:668`), but the scenario is
  missing from its list, so it stops with "unknown scenario" and exit 2 (`:812`). Four tests rely on it
  (`test_compat_recovery.py:100`, `:237`; `test_compat_review.py:78`, `:431`). They therefore test "another
  conversation **and** a crash".
- **Why it matters:** the realistic case, another conversation without a crash, has no test. A synthetic check
  showed that xagent handles it correctly today, so this concerns future changes.
- **Related:** the assertion at `test_compat_recovery.py:113` is skipped if the run did not fail. The agy stand-in
  accepts any unknown scenario name as success, whereas the Codex one refuses it. All names now in use are valid.
- **Basis:** confirmed by running the stand-in alone.
- **Smallest remedy:** let the scenario finish normally, make the assertion unconditional, and let the agy
  stand-in refuse unknown names. **Regression risk:** none for the product.

**R-TST-02 · Known warning and skipped test** (existing · P3). The `ResourceWarning` comes from the test itself:
`test_render.py:1095` starts a helper process and never closes the pipe it reads from. One line would end it. The
skipped symbolic-link test needs a Windows privilege, and the same protection is also tested with junctions and
simulated links. Leave it skipped.
*2026-12-23, corrective batch:* the pipe is closed and the warning gone. The batch also showed that two helpers
of the part 1 tests left bytecode in the source folders, so `__pycache__` would have come back after every run of
the suite. They no longer do.

**R-TST-04 · A render test also judges browser processes that have not started to work** (A, in the tests · P3 ·
backlog; added on 2026-12-24 during the final corrective pass)

- **Observed:** `test_browser_isolation_and_bounds` (`test_render.py`) requires every Edge renderer process to run
  at the lowest integrity level, and looks once. Edge keeps a spare process ready, which has the next higher
  level ("low") until it starts to work. When many tests run at once, the test can meet it there and fail.
- **Basis:** confirmed by watching 470 renderer processes for two seconds each (in the same private evidence as
  R-RUN-10). With a busy processor, some spare processes were still at "low" at the end. They had used at most
  31 ms of processor time. Every renderer that had used more was at the lowest level, so the isolation described
  in `architecture.md`, section 8.1, was not contradicted.
- **How often:** in three of the same twelve runs, all three on 24 December and with the same version of Edge as
  the day before. Two of them had been started together. It did not occur when the two render modules ran by
  themselves, as in the final suite, which passed.
- **Why it matters:** the suite can fail without a fault in xagent. At first sight, a real fault in the isolation
  would look the same, so such a failure has to be looked at and not just repeated.
- **Smallest remedy:** judge only processes that have started to work. Until then, run the two render modules by
  themselves and say so with the result. **Regression risk:** none for the product.
- **Decision (UD-20, D192):** backlog, P3; nothing was changed. To be reconsidered like R-RUN-10.
- **2026-12-25, the same test at another check.** In a complete run of a prototype of the shared rules (1,048 tests, 12
  modules at a time, the render modules among them) the test failed at its last step: half a second after the render
  had ended, a process with the number of the browser's main process was still running. The render code was that of
  `b034c6f`, unchanged. Afterwards neither such a process nor its profile folder was left, and the 11 tests that use Edge
  passed by themselves. **The cause is not established.** Suspected is the busy computer again, because the test looks
  once, after a fixed time, and goes by the process number alone. It is recorded here because the test and the
  conditions are the same. The finding above, about the integrity level, does not explain it.
- **2026-12-25, another render test, during the checks of the documentation (D214).**
  `test_a_heartbeat_refused_throughout_stays_visible` ended with an error once, although the render module ran by
  itself. The cause is confirmed: Windows refused the test's own read of `broker.json` while the broker was replacing
  the file, the moment that R-RUN-10 describes. The render code differed from `e9f8297` in comments and texts only.
  48 further runs of this test, and a complete run of the module, passed. Remedy if it comes back: let the test try
  the reading again. Backlog, P3; nothing was changed.

### 6.3 Assumptions shared by the code and its stand-ins

A stand-in is as good as what is known of the real program. If code and stand-in share a wrong assumption, tests
pass and reality fails. That is how the B3 defect arose.

| Assumption | Real evidence | Assessment |
|---|---|---|
| agy's help | Recorded in B3; the stand-in prints it | Resolved |
| Codex's help | Recorded in B3 and used by one test module; the stand-in still prints an invented text | Optional: let it print the recorded text, as agy's does |
| How each CLI refuses an unknown option | None observed. For Codex the wording comes from its source code, for agy it is assumed; code and stand-ins share it | Open, deferred by the owner. See R-VER-03 |
| agy's copy and move operations | None | R-GOV-07 |
| A continuation answered in another conversation, and how it looks | None, for either CLI | R-RUN-07; added on 2026-12-24 |
| The time on agy's own record of a run's message | The message in all 57 recorded runs; its time is not in the records | R-RUN-07; added on 2026-12-24 |

### 6.4 Offline, replay, live and regression tests

The division of work is sound: offline tests for every change, sanitised replays of recorded runs, and a few
authorised live runs. B4's corrections (R-GOV-01, R-RUN-03) have only run offline. The planned Razer validation
should include one write outside the workspace and one refused Codex file change.

### 6.5 Running time

A full run takes 10 to 11.5 minutes (612 and 693 seconds recorded), against 6 to 9 for the 662 tests of 0.11.4.
That is acceptable before a commit. The time grows with the number of tests because most start real processes.
Running independent parts at the same time could shorten it. This is optional and needs one trial, because the
render tests share a temporary folder.

*2026-12-24:* tried during the corrections. With 14 tests at a time, a full run takes about three minutes on the
Main PC. The two render modules should then run by themselves, because of R-TST-04.

## 7. Documentation and knowledge continuity

### 7.1 Which document answers which question

| Question | Document | Reliable for the current state? |
|---|---|---|
| What is released and installed? | [README](../../README.md) | Yes, for the release |
| What is in the candidate? | [CHANGELOG](../../CHANGELOG.md), first entry | Yes |
| Why was something decided? | [decisions.md](../decisions.md) | Yes, though recent entries are hard to read |
| What exactly does a command do? | [adapter.md](../../src/external-agents/reference/adapter.md) | Yes; the most accurate document |
| How should Claude delegate? | [SKILL.md](../../src/external-agents/SKILL.md) | Yes |
| How is it built? | [architecture.md](../architecture.md) | Partly (7.3) |
| What are the governing principles? | [governance.md](../governance.md), under the owner's global instructions | The principles yes, the versions no (7.3) |
| What is open? | The [Main PC engineering review](2026-12-21-main-pc-engineering-review.md), sections 6.2, 8 and 10 | Mostly (9.2) |
| What was tested? | [test-plan.md](../test-plan.md) and the [reports](../test-reports/) | The reports yes, the plan partly (7.3) |
| *Added 2026-12-23:* What has been found since the engineering review? | This review, sections 9 and 12 | Yes |
| *Added 2026-12-23:* What comes next? | [decisions.md](../decisions.md), D180 | Yes |

Installed release, published release and candidate are clearly told apart. The weak point is the question "what is
open?": its answer sits in a dated assessment, and README does not say so. One line in README's document table
would help more than another document.

*2026-12-23:* README's document table now points to both registers and to D180.

### 7.2 The missing plan

**R-DOC-02 · What follows part 1 is not recorded** (C · P2 · before deployment development)

- **Observed:** "part 1" implies a part 2, but no tracked document names one. The Main PC review's stage M1-B
  covers most of the planned deployment work and is marked "Not started" for 0.12.0. The same programme lists
  general CLI version management (D103) as out of scope, yet part 1 built much of it. D168 to D172 mention neither
  the programme nor D103.
- **Also unrecorded:** the owner's direction in the brief for this review, namely keeping the name `codex-lab`,
  Python 3.13 as the tested version, configuration and governance templates, and separate Codex desktop and CLI
  environments. The repository still shows UD-2, UD-3 and UD-4 as open. On UD-4 the direction now differs from
  the earlier recommendation, which was a checklist and no template.
- **Why it matters:** a new session would follow the older programme or have to ask the owner to repeat decisions.
- **Basis:** confirmed by searching all tracked documents.
- **Smallest remedy:** one short dated decision that says what part 1 replaced, what follows in which order and
  which decisions are settled, and a dated note in the programme's table. The placement principle (2.6) can be
  added at the same time. **Risk:** none.
- *2026-12-23:* resolved. The decisions are D173–D183, the plan is D180, the programme's table has dated notes, and
  the placement principle is in `architecture.md` section 1.

### 7.3 Outdated statements

**R-DOC-01 · Stale documentation** (existing, extended · C · P3 · before release)

These statements describe the present, are wrong today, and are not simply waiting for the release.

| Document | What is out of date |
|---|---|
| `architecture.md` | The module table lacks `compat` and `tokens`. Section 5 names charter 7. The exit-code table lacks 12, 13 and 130. Section 9 does not mention `compat/`. Section 10 calls part 1 "uncommitted" in five places, describes 0.11.4 under "Today", and still lists questions that part 1 answered |
| `governance.md` | Names charter v7 and xagent 0.7.0 as the implementation (lines 8–9). Gives only the pilot's location for policy records (section 7.1). Does not mention Restricted Mode |
| `adapter-interface.md` | Refers to version 0.11.0 (line 4) |
| `test-plan.md` | Describes 0.12.0 as not yet committed (T1 row). Says that Codex's output format has not been observed live (line 29), which it has since 17 December. Nine of the 45 test modules are missing from its table |
| `neon.md:96`, `codex.md:83` | Say that rendering has not been observed in a model run. README section 9 records 33 such runs |
| Comments in `xagent.py`, `__init__.py`, `codex.py:655`, `agy_children.py:4`, `fake_codex.py` | Describe earlier stages: one provider, or checks "to be confirmed" that have since been done |
| Already registered | `install.py:5` ("Phase 5 only"), and the `-P dcggnet` probe missing from `codex.md`. Neon's network note is R-GOV-05 |

The comments and the provider references belong to the installed package. Changing them changes its fingerprint,
so they should go into the correction batch, not into a later documentation-only commit.

*2026-12-23:* corrected together with the owner's decisions: in `architecture.md`, the commit state of part 1, the
statements on version management, the Python version and the purpose section, which named one provider only; in
`test-plan.md`, the T1 row. The rest follows the corrective batch.

*2026-12-23, after the corrective batch:* every row of the table is corrected, and the test plan lists all 47 test
modules (two are new). README's own updates follow at the release (7.4).

### 7.4 Correct as it stands: README and the release state (observation E)

README describes 0.11.4 because 0.11.4 is released, which follows the project's convention. During release
preparation, update its status section, the decision range (D01 to D167), the number and time of the tests (662,
about 9 minutes), the version table, the rollback version and the document table's changelog range. *2026-12-24
(D194):* and add the `codex-lab` launcher to the component table.

### 7.5 Readability

**R-DOC-03 · Recent decision entries are too long to use** (E · P3 · new entries only). D168 has about
14,500 characters in a single table cell, and D169 about 12,800. They are accurate but hard to read for the owner
and for a new session. For new entries I suggest a few sentences with the decision and its reason, and a link to
the report. Existing entries should stay as written.

The same facts now appear in several places. Restricted Mode is explained in the adapter reference,
`architecture.md`, SKILL.md, the changelog and the decision log. The first should define it and the others refer
to it. This too is for new text only.

### 7.6 Kinds of evidence (observation F)

The distinction is kept well. The B4 report labels each statement by its source. The fixture notes say that the
Codex replay is a recorded stream with its paths and conversation id replaced, that the agy replay was
**reconstructed** from an extract, and that the help texts are verbatim. The stand-ins mark assumed behaviour. The
Razer reports mark figures reported second-hand. *2026-12-25: agy's help text is synthetic now, and marked as such (D216).*

Keeping private evidence local and publishing sanitised records has one consequence: an outside reader can repeat
the offline tests but cannot check the live results. That is appropriate for a personal project, and the reports
name the evidence that is kept locally.

## 8. Architectural and operational health

### 8.1 Principles in practice

| Principle | Assessment |
|---|---|
| User-directed, flexible delegation | Met in ordinary use. R-VER-03 is the exception |
| Proportionate control | Met. A confirmed break stops only the launches it affects |
| Monitoring and visibility | Improved by part 1, which reports outside writes |
| Permission parity | Met. Remaining differences come from the CLIs and are documented |
| Provider independence | Met, apart from R-RUN-07 |
| Graceful degradation | Met. A problem with one provider leaves the other untouched |
| Informed user choice | Met for controls, not for help texts (R-VER-03) |
| Minimal sufficient engineering | At its limit in `compat.py` and in the volume of documents |
| Low coupling | Good. One decision depends on a message text that no test protects (R-RUN-08) |
| Reproducibility and recovery | Very good for a release. Not yet given for a first installation (planned) or for part 1 (R-OPS-04) |

### 8.2 The balance of the owner's three priorities

Part 1 invested mainly in the second priority, control, and the third, visibility. In ordinary conditions it adds
information and restricts nothing. The one place where control has moved ahead of delegation without a matching
risk is R-VER-03. The deployment stage will serve the first priority again.

### 8.3 Restricted Mode, Consultation Only and recovery

The rules agree across the code, the adapter reference, SKILL.md and the charter. Restricted Mode applies only
when a CLI's restriction has failed or cannot be verified **and** file changes cannot be detected. The records
show no such case outside tests; B4 used an artificial break. The brief states openly that tool isolation is
`NOT GUARANTEED`.

Recovery is also clear: a break ends when a targeted check, approved by the owner, shows that the failed
interaction works. I recommend keeping this design and not extending it.

### 8.4 Wording that can mislead

**R-GOV-08 · Three expressions in the brief** (C · P3 · before release)

1. **"Writes elsewhere are not monitored" is no longer true** (observation A). Since D172 xagent reports an
   outside write that the agent's own record shows. The sentence is not in the Restricted Mode brief, as first
   noted, but in the briefs of cases B and D and in every run's record (`compat.py:1306–1307`,
   `governance.py:189`, `adapter.md:529`, `architecture.md:730`). `governance.md` section 2.3 has it right. The
   error is on the cautious side, since it understates the monitoring. Suggested: "Files elsewhere are not
   compared; a write there is reported only if the agent's own record shows it."
2. **Reasons are cut before the decisive words** (`compat.py:728–734`), for example "file changes in this
   workspace…". The diagnosis below it is complete. Putting the decisive words first would be enough.
3. **`RESTRICTED` means two things.** In `doctor` it says that some launches are held (`adapter.md:484`). With
   "Consultation Only" it says that all ordinary delegation is suspended. Another word for the first, such as
   `PARTLY AVAILABLE`, would avoid confusion.

*2026-12-23 (D186):* all three are corrected.

**R-GOV-09 · A write to a file that Git ignores is not reported, even where the agent's own record shows it**
(A, within a documented limit · P3 · owner's decision; added on 2026-12-23 during the corrections)

- **Observed:** files that Git ignores are in no snapshot. That is a deliberate limit, documented in
  `architecture.md` section 5, but the brief did not say so. It has a consequence that was not recorded: a
  read-only run whose own record shows such a write counts as "no changes", and nothing is reported. If another
  action was refused in the same run, it is even recorded as evidence that the read-only control works.
- **Basis:** confirmed with the agy stand-in. No real case is known. It needs a read-only control that fails and a
  file that Git ignores, for example in a data or environment folder.
- **Done:** the brief, the result and the documents now name the limit (D186).
- **Smallest remedy:** in a read-only run, treat a successful file change in the agent's own record as a change,
  even if the comparison did not see it. Ordinary development would stay as it is, because builds write ignored
  files all the time. **Regression risk:** low. It changes what counts as evidence, so it is the owner's decision.
- *2026-12-24 (UD-19, D190):* approved for read-only runs and corrected for both providers. The change is
  reported once, as a read-only finding, and breaks the read-only control. The matrix is unchanged: where file
  changes are not compared, such a finding never leads to case B. The correction also closed a wider gap of the
  same kind: a read-only run outside Git, or with a directory that could not be compared, showed nothing either.

### 8.5 Installation and rollback

**R-OPS-03 · The installed skill points to a folder that now holds the candidate** (D · P2 · working rule now,
tool change with the installer)

- **Observed:** the installed 0.11.4 names this checkout as its source. README section 12 and `architecture.md`
  section 12 say that the checkout should hold the installed version, because SKILL.md section 6 sends
  maintenance there, followed by a reinstallation. It has held the candidate since development began. The
  installer installs whatever the folder holds, without checking for a release tag. Its dry run does not name the
  version it would install, only the one it would replace (`install.py:149–156`), and its manifest does not record
  the commit (noted in D160 (5)).
- **Why it matters:** a small correction to the installed version, made by the book, would today install the
  unreleased 0.12.0 and charter v9. It would be noticed only afterwards, when the verifier reported the difference
  or the next run stopped for a policy review.
- **Basis:** confirmed by reading, and by a dry run into an empty temporary folder.
- **Smallest remedy:** until the release, make any correction to 0.11.4 in a separate worktree of its tag, that
  is, a second folder of the same repository. With the planned installer work, show the new version and commit in
  the dry run, record the commit in the manifest, and warn when the source is not at a release tag.
- **Regression risk:** low. The installer has its own tests.
- *2026-12-24 (D197):* corrected in the candidate. Dry run, result and manifest name the version, the commit and the
  release tag, found by comparing contents, and everything but a release gives a warning. The working rule still
  holds as long as 0.11.4 is installed: this checkout holds the candidate, and the installer now says so.

**R-INS-01** is unchanged: an update deletes the installed copy before the new one is in place
(`install.py:171–179`). The verified backup remains the workaround until the planned correction. No test covers a
failure at that moment, so the correction should bring one.
*2026-12-24 (D197):* corrected in the candidate, with tests for a failure at every step
(`tests/unit/test_install_recovery.py`).

**R-INS-02 · An exchange interrupted in a shared folder can be overlooked** (A · P2 · backlog; added on 2026-12-24
after the owner's review of the installer)

- **Observed:** the set-up looks after a launcher outside its default folder only if the `.exe` and a matching
  record are both there (D198). If a run is cut off while it exchanges the two files in such a folder, one or both
  can be missing. The next set-up then does not recognise the folder. It installs a launcher in the default
  folder and reports no interrupted operation.
- **Basis:** reproduced in temporary folders by ending the process after the first, second and third of the four
  renames. After the fourth, the next run clears up as intended. The skill, and a launcher in the default folder,
  are not affected. The scripts and results are in the private evidence,
  `.runtime/evidence/2026-12-24-xagent-0.12.0-installer/correction/`.
- **How often:** no real case is known. It takes a launcher outside the default folder and a power failure, or a
  process ended from outside, in the short time between the renames. The Main PC's launcher is in the default
  folder. Razer's former one shared a folder with `claude.exe`, but has been removed (D195).
- **Why it matters:** the new launcher works but may not be on `PATH`, and the old files stay behind unmentioned.
  After the third rename the shared folder also holds the new `.exe` without its record. Nothing is lost.
- **By hand:** move the files from `.codex-lab-install\operation-…\previous` back into that folder, then run the
  set-up again. Tried after each of the three renames: the set-up then updates the launcher there and clears up.
- **Smallest remedy:** let the set-up also look for its working folder in the other folders on `PATH`.
  **Regression risk:** moderate, as this decides in which folder the set-up works.
- **Decision (D199):** backlog, P2; nothing was changed. The limit is described in `architecture.md`, section 12.

### 8.6 Technical debt in summary

There is no accumulation that endangers the project. Three things deserve watching: the size of the
compatibility layer (R-MNT-01), the volume and repetition of documents (R-DOC-03), and assumptions about CLI
behaviour that have never been observed (6.3).

## 9. Consolidated findings register

### 9.1 New findings

*2026-12-23:* the last column was added after the owner's decisions and brought up to date after the corrective
batch (stage 2 of D180), and again on 2026-12-24 after the final corrective pass. "Corrected" means in the 0.12.0
candidate, tested offline; nothing of it has run live. The open P2 and P3 entries here and in the engineering
review, apart from those that D180 schedules, are the backlog (D191).

| ID | Finding | Class | Basis | Priority | Timing | Section | Status (with dated updates) |
|---|---|---|---|---|---|---|---|
| R-OPS-04 | Part 1 has no second copy | D | Confirmed | P2 | Now | 3.4 | Partly resolved: a verified copy on the same disk (D182). 2026-12-24: a second one, of `b273b28`, and a third, of `f8c32b5`, also on that disk; later a fourth, of `b034c6f`. 2026-12-25: a fifth, of `81d9aa3`, and a sixth, of the final candidate, both with the complete development history of 0.12.0 (D218). None of them is on another disk |
| R-DOC-02 | What follows part 1 is not recorded | C | Confirmed | P2 | Before deployment development | 7.2 | **Resolved** (D173–D183) |
| R-OPS-03 | The installed skill points to a folder that holds the candidate | D | Confirmed | P2 | Working rule now; tool change with the installer | 8.5 | 2026-12-24: **corrected** (D197). The working rule applies until 0.12.0 is installed *2026-12-26 (D224): **resolved.** 0.12.0 is installed on the Main PC and records its commit, so the working rule ends* |
| R-VER-03 | The owner cannot overrule a hold caused by a help text | F, change recommended | Confirmed | P2 | Before release, if agreed | 5.3 | **Closed:** intended behaviour (D174) |
| R-VER-04 | The message of a help hold leaves two questions open | C | Confirmed | P3 | Before release | 5.3 | Added after D174; **corrected** |
| R-GOV-07 | Copying a file is judged by the wrong path | A | Confirmed synthetically; no real case recorded | P2 | Before release | 4.2 | **Corrected** (D184; D189) |
| R-RUN-07 | A Neon continuation in another conversation goes unnoticed | A | Confirmed synthetically; trigger hypothetical | P2 | Before release | 4.2 | **Corrected**, with the wider scope of D175 (D185; D189) |
| R-TST-03 | A test scenario crashes where it should finish normally | A (tests) | Confirmed | P2 | Before release | 6.2 | **Corrected** |
| R-GOV-08 | Three misleading expressions in the brief | C | Confirmed | P3 | Before release | 8.4 | **Corrected** (D186) |
| R-RUN-09 | Unusual line separators shift the reading of agy's transcript | A | Confirmed synthetically; trigger not observed | P3 | With the corrections | 4.2 | Added during the corrections; **corrected** |
| R-GOV-09 | A write to a file that Git ignores is not reported, even where the agent's own record shows it | A, within a documented limit | Confirmed synthetically; no real case known | P3 | Owner's decision | 8.4 | Added during the corrections; the brief names the limit (D186). 2026-12-24: **corrected** for read-only runs (D190) |
| R-TST-04 | A render test also judges browser processes that have not started to work | A (tests) | Confirmed by watching the processes | P3 | Backlog | 6.2 | Added on 2026-12-24; **backlog** (UD-20, D192). 2026-12-25: failed once at another check, cause not established; later that day another render test failed once at its own read, cause as in R-RUN-10 |
| R-RUN-10 | A finished render can be reported as an error | A | Confirmed with the unchanged render code; no recorded run mentions it | P2 | Backlog | 4.2 | Added on 2026-12-24; **backlog** (UD-20, D192) |
| R-RUN-08 | One decision depends on the wording of a message | B | Confirmed by reading | P3 | Before release | 4.3 | **Corrected** |
| R-MNT-03 | Small leftovers in the code | B | Confirmed | P3 | Before release | 4.3 | **Corrected**, the Python minimum included (D187); `is_infra_path` stays, as a test uses it |
| R-MNT-01 | Complexity concentrated in `compat.py` | B | Confirmed; effect inferred | P3 | Deferred; freeze now | 4.3 | **Accepted:** frozen after the batch (D173) |
| R-MNT-02 | Recheck logic in the command module | B | Confirmed | P3 | Deferred | 4.3 | Deferred |
| R-DOC-03 | Recent decision entries too long | E | Confirmed | P3 | New entries only | 7.5 | **Adopted** for new entries (D183) |
| R-REPO-02 | Local residue; unwritten evidence practice | D | Confirmed | P3 | On approval | 3.4 | Cleanup approved in principle, at maintenance closure (D182); the evidence practice is written down (D188). 2026-12-24: the cleanup is done; **resolved** |
| R-INS-02 | An exchange of the launcher that was interrupted in a shared folder can be overlooked | A | Confirmed synthetically; no real case known | P2 | Backlog | 8.5 | Added on 2026-12-24; **backlog** (D199) |
| R-RUN-11 | A Codex command that was never started, because there was no MXC sandbox for it, could count as a refused write | A | Confirmed synthetically, after Codex's source; never seen live | P3 | With stage 5 | – | Added on 2026-12-24; **corrected** (D202) |
| R-OPS-05 | Tools of DCGG-Monitor need a temporary folder that they do not create | E (Monitor) | Confirmed by reading | P3 | Future Monitor development | 3.4 | Added on 2026-12-24; **outside the infrastructure programme** (D204) |
| R-RUN-12 | After a run that could not be started, its retry went out without the charter; the beginning or end of Restricted Mode counted as said although the message had not arrived | A | Confirmed synthetically; none of the 102 recorded runs of the Main PC affected | P2 | With the governance work | – | Added on 2026-12-25; **corrected** (D207) |
| R-RUN-13 | Two notes asked a consultation to check the workspace, which Restricted Mode forbids | C | Confirmed synthetically | P3 | With the governance work | – | Added on 2026-12-25; **corrected** (D207) |
| R-GOV-10 | An optional policy file that cannot be read counted as absent, and a review could accept that state | A | Confirmed synthetically; no optional file was configured | P3 | With the governance work | – | Added on 2026-12-25; **corrected** (D206) |
| R-GOV-11 | The governance check compares the path and the text of a policy file, but not the mark in `policy.json` that makes it shared. If only the mark changes, a file that was reviewed as private is sent to the external agents without a review, or the shared rules are no longer sent | A | Confirmed synthetically; no version of the skill marks another file | P2 | Before release, by the owner's decision | – | Added on 2026-12-25; **corrected** (D210) |
| R-DEP-06 | PaperCopter is tested with Python 3.13 only. 3.14 is untested. 3.13 now gets security fixes only: 3.13.17 came with Windows installers as an exception, so later ones cannot be counted on | E | Confirmed (D178; python.org) | P3 | Future maintenance: test 3.14, then decide about the fixed `py -3.13` | – | Added on 2026-12-25; **backlog** (D211) |
| R-VER-05 | The registry still offers Codex models that OpenAI has withdrawn: GPT-5.5 for a ChatGPT sign-in, and GPT-5.6 Sol and Terra. None is the default, and assignments with the default model are not affected. Once a Codex version no longer lists them, `doctor codex` says `ok: false`, with a note that the default model is available | B | Confirmed by reading; the effect on `doctor` synthetically. Codex 0.178.0 and 0.179.0 still listed all registered models (21 and 22 December) | P3 | None planned | – | Added on 2026-12-25; **accepted limitation**: the availability of older models is not maintained proactively (D215) |
| R-VER-06 | `doctor neon` says `Availability: AVAILABLE` although agy's list of models could not be read, for example without a sign-in, or lacks the default model. The overall result (`ok: false`) and `Health` show the problem. The note in the brief, however, was written for Codex: it speaks of a bundled catalogue and calls the default model available. In this state `xagent` would start a delegation, and the error would come from agy (inferred) | A | Confirmed synthetically (2026-12-25); no test covers it | P2 | Backlog | – | Added on 2026-12-25; **backlog** (D191). The deployment guide says to look at `Health` as well. Smallest remedy: in `doctor`, count a failed list of models as unavailable for Gemini, and word the note for each agent |
| R-REPO-03 | The recorded help text of Google's `agy` is in the repository word for word, twice: in `tests/fixtures/real-cli/` and as a constant in `tests/fakes/fake_agy.py`. No open licence for it is known, and Google's terms do not allow copying parts of its services. It is not on the public `main`; a push of this branch, or of its history, would publish it | D | Confirmed: both places compared; the terms read on 2026-12-25. What the text's small extent means legally was not judged | P2 | Before the candidate is published | – | Added on 2026-12-25; **corrected** the same day by the owner's decision: the descriptions are the project's own, and the squash merge keeps the original out of the public history (D216) |
| R-VER-07 (RZ8-01) | A phrase in a Gemini reply ("was rejected", about a wording) was taken for a refused permission, with the basis `heuristic`, and then credited as passed validation of `access_profiles:read_only`. A later sound credit completed the check: coverage shows 2/6, of which 1/6 is supported. Only that figure is affected, not compatibility, availability or enforcement | A | Confirmed: seen on Razer, and in the source (`drivers/agy.py`; the Codex driver is not affected) | P2 | Owner's decision: backlog (D223) | – | Added on 2026-12-26 (D220); **open**. Smallest remedy: credit only a refusal whose basis is not `heuristic`. The existing check revision could retire credits already given. Details: [report](../test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), section 9 *2026-12-26 (D223): stays open in the backlog, P2; no correction before 0.12.0. The correction, and what becomes of credits already given, are reassessed with future Monitor development* |
| R-RUN-14 (RZ8-02) | An approval that is still open is no longer listed after an ordinary follow-up. The follow-up's run rightly ends as `success`, but the conversation then looks finished although the overall task is not. Neither provider did anything without approval | C, provisional | Seen twice in two cases on Razer, one per provider. The coordinator's follow-ups did not mention the open step; the cause is not established | P2, provisional | Owner's decision: backlog (D223) | – | Added on 2026-12-26 (D220); **open**. Preferred first avenue: coordination instructions, not a tracking mechanism. Until then: look at the earlier run before a task is called finished. Details: the same report, section 10 *2026-12-26 (D223): stays open in the backlog, P2 and provisional; no correction before 0.12.0. Coordination instructions stay the preferred first remedy, and no tracking mechanism is wanted* |
| R-RUN-15 (RZ8-03) | The wording heuristic also reacts to text that describes no refusal, and a run can then end with 10 instead of 0 | A | Seen in 2 of 9 runs on Razer, once with an effect on the exit code | P3 | Backlog | – | Added on 2026-12-26; **backlog** (D220). Related to R-RUN-04. The list of phrases is not to be extended for it. Read `basis`: `heuristic` means "check this" |
| R-RUN-16 (RZ8-04) | One refusal is reported twice, from Codex's event stream and from the wording of the reply | A | Seen for 1 of 2 real refusals on Razer | P3 | Backlog | – | Added on 2026-12-26; **backlog** (D220). Count refusals from the actions, not from the entries |
| R-VER-08 (RZ8-05) | For a read-only run the transcript check of the Gemini driver says "the run had no tool call" although there were successful reads. That it stays partial is right; the reason is wrong | C | Seen in 2 of 2 read-only runs on Razer, and in the source | P3 | Backlog | – | Added on 2026-12-26; **backlog** (D220). Better: "no tool call other than reads" |
| R-GOV-12 (RZ8-06) | The explanation at the first governance review can be incomplete. On Razer it left out that external agents have the same operational permissions as Claude, and that the data rule is the same for every provider. `SKILL.md`, section 6, asks for both | C | Seen once, in the only first review with 0.12.0 | P3 | Documentation now; the rest in the backlog | – | Added on 2026-12-26; **partly addressed** (D222): the deployment guide tells users what the explanation should cover. Whether the skill needs a change is for later maintenance *2026-12-26 (D224): the review on the Main PC covered both points. The owner had asked for them, so it does not show that the skill alone is enough* |
| R-DOC-04 (RZ8-07) | Codex itself writes to `.codex-cli\config.toml` when it is used interactively, which can be mistaken for a change by PaperCopter | C | Seen once on Razer: two lines at the first interactive start | P3 | With the documentation | – | Added on 2026-12-26; **resolved** in the deployment guide (D222) |
| R-VER-09 (RZ8-08) | Codex's check `stderr_notices` cannot be credited, because the line it needs is not written by current builds. Full coverage is out of reach; nothing else is affected | B | The line is in none of 16 runs with 0.179.0 on Razer, nor in 0.178.0 | P3 | Backlog | – | Added on 2026-12-26; **backlog** (D220). Reword or retire the check |
| R-DOC-05 (RZ8-09) | README: the sandbox check reads as optional. Also unclear: what a new session means, how to return to the PaperCopter folder, the order of `next_steps`, and where users of one agent find their advice | C | Two independent reviews by Codex and Gemini on Razer, checked by Claude | P3 | With the documentation | – | Added on 2026-12-26; **resolved** in the README and the deployment guide (D222) |

### 9.2 Existing findings whose status should change

Every other finding of the Main PC engineering review keeps its status.

| ID | Recorded | Proposed |
|---|---|---|
| R-VER-02 | Open | Resolved in the 0.12.0 candidate; the owning store moves to R-DEP-05 (5.4) |
| R-VER-01 | Open | Superseded by D168; close with the release (5.4) *2026-12-26: unchanged* *Later that day (D225): **resolved.** The owner brought the closing forward, because nothing technical depends on the release* |
| R-GOV-01 | Corrected in the "uncommitted" candidate | Corrected and committed in `5a06856`; followed up by R-GOV-07; not yet run live |
| R-RUN-03 | Corrected in the "uncommitted" candidate | Corrected and committed in `5a06856`; not yet run live |
| R-TST-02 | Open | Cause of the warning identified; the skipped test accepted (6.2) |
| R-DOC-01 | Partly resolved | Extended by 7.3. *2026-12-23: corrected; README follows at the release* |

No finding was closed prematurely. R-RUN-02 was closed on offline evidence by the owner's explicit decision
(D170), and the record says so.

*2026-12-23:* the owner confirmed the first two changes (D176). All six are entered in the engineering review's
register.

### 9.3 The six observations in the brief

| Observation | Result |
|---|---|
| A. Monitoring terminology | Confirmed, in the briefs of cases B and D and not in Restricted Mode. R-GOV-08 |
| B. Generated material and residue | Confirmed. Three categories can be removed. Section 3.2 |
| C. `copy_file` | Confirmed, and wider than reported: a copy can also be missed. R-GOV-07 |
| D. R-VER-02 | Largely resolved. Section 5.4 |
| E. README and release state | Correct as it stands. Section 7.4 lists the updates for the release |
| F. Kinds of evidence | Well kept. No action. Section 7.6 |

## 10. Recommended maintenance work in dependency order

### 10.1 Order

| Step | Work | Depends on |
|---|---|---|
| 1 | Second copy of part 1 (R-OPS-04) | UD-13 |
| 2 | Record the plan, the owner's decisions and the changed statuses (R-DOC-02, 9.2) | Section 12 |
| 3 | One correction batch: R-GOV-07, R-RUN-07, R-TST-03, R-GOV-08, R-RUN-08, R-MNT-03, the comments in 7.3, and R-VER-03 if agreed. One full offline run at the end | UD-14, UD-15 |
| 4 | Bring the current-state documents up to date (R-DOC-01) | Step 3 |
| 5 | Cleanup (R-REPO-02) | UD-17; at any time |
| 6 | Deployment development as planned, starting with the installer (R-INS-01, R-OPS-03) | Steps 1 and 2; UD-2 to UD-5 |
| 7 | Rehearsal of a first installation | Step 6; UD-10 |
| 8 | Release preparation: README (7.4), policy review for charter v9, live validation including 6.4 | Steps 3 to 7 |

Step 3 can also follow step 6. I recommend doing it first. Both touch the drivers and `doctor`, and separate
changes are easier to review and to undo.

*2026-12-23 (D180):* the owner set nine stages. Step 2 is done, and step 1 on the same disk only. Steps 3 to 5
belong to stage 2, step 6 to stages 3 to 6, and step 8 to stages 7 to 9. Step 7 waits for UD-10.

*2026-12-23, after the corrective batch:* steps 3 and 4 are done (D184–D188). Step 5 follows at maintenance
closure. *2026-12-24:* the final corrective pass is done as well (D189, D190), and the owner has closed the
corrective maintenance (D192). Step 5 comes next, then step 6. *Later that day:* step 5 is done (D182). Step 6 begins
with the launcher instead of the installer (D193), which followed the same day (D196–D198). Stages 5 and 6 of D180
remain of step 6. *After that:* stage 5 is implemented, offline only (D200–D202); stage 6 remains.

### 10.2 Code changes by timing

| Timing | Changes |
|---|---|
| Immediate correction | None |
| Before deployment development | None strictly required; step 3 preferably |
| Before release | R-GOV-07, R-RUN-07, R-TST-03, R-GOV-08, R-RUN-08, R-MNT-03, and R-VER-03 if agreed. Already planned: R-INS-01, with R-OPS-03 |
| Reasonable deferral | R-MNT-01, R-MNT-02, the recorded help in the Codex stand-in, running the tests in parallel parts |
| No action | Section 11 |

### 10.3 What the planned work should take into account

- **Razer is not a clean environment.** A first installation needs a new Windows account, Windows Sandbox or a
  virtual machine. UD-10 is still open. *2026-12-26 (D223):* decided; none of the three is made for 0.12.0.
- **The installer comes first.** Every later rehearsal uses it, and R-INS-01 and R-OPS-03 change the same file.
  *2026-12-24 (D193):* the owner has put the launcher before it. The rehearsals still follow both.
- **Charter v9 stops every machine once.** After the update, xagent refuses to run until the new charter has been
  reviewed (D169 (7)). The guide should say so.
- **Checks of the Codex configuration belong in the Codex driver**, not in `compat.py`. A missing sandbox setting
  may justify stopping a launch; other differences should only warn (UD-5). *2026-12-24 (D200):* a missing sandbox
  setting does not stop a launch either, because each run asks for MXC itself; a missing or unusable
  `config.toml` does.
- **Separating desktop and CLI needs little from xagent.** On Razer, an update of the desktop app may replace the
  CLI (inferred). Part 1 already treats that as a new build.
- **Python 3.14 is more than a version number.** `py -3.13` is part of the permission rule on each machine
  (R-DEP-01).
- **A policy template must be visibly incomplete.** Otherwise a placeholder could be "reviewed" and accepted.
- *Added on 2026-12-24 (D192):* **the standard test procedure is reassessed** at the clean-checkout verification
  (stage 7 of D180). What is known so far is in the [test plan](../test-plan.md), T1. *2026-12-25: done (D218).*

## 11. Items that should remain unchanged

| Item | Why |
|---|---|
| `process.py`, `policy.py`, `storage.py`, `render/`, `tokens.py`, `cache.py`, `readers/` | They work, are tested and have clear limits |
| The stage-by-stage structure of `runner.py` | Its length reflects the run, not disorder |
| The separate path helpers | They answer different questions, and some protect security boundaries |
| Unpinned CLIs | Right for this operating model (5.5) |
| The strict Codex sign-in check | It enforces a deliberate rule (D74) |
| The six control cases and Restricted Mode | Consistent, rare and settled (D169). Do not extend |
| Exit codes and result format | The skill, the Monitor and older records rely on them |
| The number of tests, including the slower end-to-end ones | They cover real defects |
| The skipped symbolic-link test | The protection is tested in other ways |
| README describing 0.11.4 until the release | Project convention |
| Old decisions and dated reports, as written | They are the history |
| `.runtime/`, `pilot/` and agy's previous program | Evidence, or managed by the provider. *2026-12-24 (D204):* `pilot/` is in a private archive |

## 12. Outstanding owner decisions

### 12.1 New

The numbers continue those of the Main PC engineering review, section 10.

| No. | Decision | Options | Recommendation | Decision (2026-12-23 unless dated) |
|---|---|---|---|---|
| UD-13 | Second copy of part 1 | A bundle in a place of the owner's choice / push the branch, which publishes it / none | Bundle, now | Bundle made and verified, on the same disk (D182). 2026-12-24: a second one covers `b273b28`, a third `f8c32b5` |
| UD-14 | A hold caused only by a help text (R-VER-03) | Allow a one-off acceptance / keep the hold | Allow. Optionally record how each CLI refuses a made-up option first | **Keep the hold.** No made-up option is tried; the message becomes clearer (D174) |
| UD-15 | A Neon continuation in another conversation (R-RUN-07) | Treat it as for Codex / warn only / leave | As for Codex | As for Codex, with a wider scope (D175) |
| UD-16 | R-VER-02 and R-VER-01 | Close as proposed / keep open | Close R-VER-02 now and R-VER-01 with the release | Agreed, with qualifications (D176) |
| UD-17 | Cleanup (3.2) | The three rows marked safe / also the 14 branches / none | The three rows; the branches are optional | The three rows in principle, after a final inventory; the branches are kept (D182). 2026-12-24: done; the pilot's folder is emptied but kept |
| UD-18 | Shorter decision entries from now on (R-DOC-03) | Yes / no | Yes | Yes (D183) |
| UD-19 | *Added after the corrective batch:* a write to a Git-ignored file in a read-only run (R-GOV-09) | Report it where the agent's own record shows it / keep the documented limit | Report it, in read-only runs only | 2026-12-24: approved, for read-only runs only (D190) |
| UD-20 | *Added on 2026-12-24:* two timing weaknesses around rendering: a finished render that is reported as an error (R-RUN-10), and a test that looks too early (R-TST-04) | Correct them now / with the next change to the code / leave them | Correct both before the release, as one small change of its own | 2026-12-24: not now. Backlog, R-RUN-10 as P2 and R-TST-04 as P3; neither blocks the release by itself (D192) |

### 12.2 Existing decisions that the planned work needs

| No. | Subject | What is needed | Decision (2026-12-23) |
|---|---|---|---|
| UD-2 | The launcher | Confirm the name `codex-lab` and the Main PC version as the source | Confirmed (D177). 2026-12-24: in the repository (D194) |
| UD-3 | Python | Confirm 3.13 for 0.12.0, with 3.14 unverified | Confirmed (D178) |
| UD-4 | Governance template | Confirm the change from "checklist only" to a template | Confirmed (D179) |
| UD-5 | How strict the Codex configuration check is | Decide before that check is written | 2026-12-24: decided (D200). MXC required and asked for by every run; `keyring` recommended; the update check left alone |
| UD-10 | Environment for the first-installation rehearsal | Decide before step 7 | Open: decided after the deployment development, with the release criteria (D180) *2026-12-26 (D223): **decided:** the gaps are accepted limitations of 0.12.0; no fresh-machine environment is made* |

If UD-16 is agreed, UD-9 lapses except for Razer's Codex layout, which belongs to R-DEP-05. UD-7, UD-8 and UD-12
can wait.

## 13. Scope and limitations of the review

**Examined.**

- Read in full: the adapter's code, the installer and verifier, the skill with its references and configuration,
  README, the main project documents, the Main PC engineering review and decisions D160 to D172. Claude's
  auto-memory notes for this project were read and checked against the repository.
- Read selectively: the compatibility and B4 tests, the stand-ins, the installer and render tests, and the
  changelog.
- Covered by static analysis only: the older test modules. Older reports and decisions were consulted where
  needed.

**Checks run.** Static scripts for links, decision and finding numbers, unused code, test counts and private
information; `verify_install.py` on the installed copy; an installer dry run into an empty temporary folder; the
time needed to fingerprint the two CLI programs; and synthetic checks of copies and moves, continuations in
another conversation, the briefs of cases B, D and F, the help hold and a replaced build. All synthetic checks
ran in temporary folders with the stand-ins.

**Not done.**

- The full test suite, any provider CLI, any model call and any check on Razer. GitHub was not queried.
- The machine notes, credentials and private settings were not opened.
- No search outside the known project, record, backup and temporary folders.

**Independence.** Claude also wrote most of the code reviewed here. To limit that bias, findings rest on
reproducible checks or cited lines. The judgements most open to discussion are R-VER-03 and R-MNT-01.

**Smallest useful further checks**, each needing the owner's approval:

1. How each CLI refuses a made-up option: one command per CLI, with no prompt. *2026-12-23: declined by the
   owner; not to be run (D174).*
2. One real copy by Neon, as part of the next live validation.
3. B4's two corrections, live (6.4).

## Concluding assessment

- **Engineering health.** Good. The design is coherent, the release is reproducible, and defects are found and
  documented honestly. The new findings are few, small and bounded.
- **Maintenance burden.** Still proportionate, but near its limit in two places: the compatibility layer and the
  volume of documents. Both need restraint more than work.
- **Knowledge continuity.** Reliable for history, code and recovery. Not yet reliable for current status and next
  steps. One short decision entry and one documentation pass would correct this.
- **Readiness for deployment development.** Ready, once part 1 has a second copy and the plan is recorded.
- **Release of 0.12.0.** No finding should delay it materially. The correction batch belongs in it, and the
  release still depends on the planned deployment work and validation.

**A light recurring practice** would help. At each release, compare the current-state documents with the code,
update the status of open findings, and look at the temporary folders. This review found nothing that would
justify a schedule, a tool or a separate procedure.
