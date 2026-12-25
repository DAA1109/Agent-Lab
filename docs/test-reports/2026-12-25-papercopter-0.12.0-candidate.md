# PaperCopter 0.12.0: the release candidate, verified offline (stage 7)

Date: 2026-12-25. Machine: Main PC. By Claude, on the owner's authorisation of stage 7 of D180, which allows local and
offline work only. Examined: commit `81d9aa3` of the local development branch `xagent-0.12.0`. The owner accepted the
results the same day (D218).

The candidate was not changed during this work. Nothing was installed, merged, tagged or pushed. GitHub was not
contacted, and no real provider CLI was started. Evidence (local, not in Git):
`.runtime/evidence/2026-12-25-stage-7-candidate/`, and for the final candidate
`.runtime/evidence/2026-12-25-stage-7-final-candidate/`.

**Result.**

- **No release blocker was found.** The candidate is ready to become one combined commit and then, after the checks in
  section 7, to be published as a release candidate. It is not a formal release yet: the rehearsal on a second computer
  and the live checks are still to come.
- **The complete offline suite** ran twice from clean checkouts, once in parts and once in one process. Each time: 1,085
  tests, 1,084 passed, 1 skipped for a known reason, without a failure, an error or a warning.
- **The candidate stands on its own.** It passed without earlier material, run records, an installed skill or personal
  files.
- **The hygiene review** found nothing new that should not become public. It led to one correction before the
  publication, of three passages that would no longer be true on `main` (section 6).
- **A tested recovery copy** holds the complete development history. The final candidate has one of its own.

## 1. What was examined

These values identify the candidate as it was tested. They serve for comparison at the combined commit, at the
publication and at the installations that follow.

| What | Value |
|---|---|
| Commit | `81d9aa34572e190280e4ecffc5ebc4d1f4405bed` |
| Tree | `f9018c2a931e8a00dab949dd5c4e26eb7cf0bde4` |
| Files | 205 |
| Installable package | `src/external-agents`: 45 files, version 0.12.0, charter v10 |
| Fingerprint of the package | `5f4149dbca39b6ad369526bf04525bbaab13520da42cf3e74f54074d70b09c5b` |
| Git's tree of the package | `1761af07fa15e9a397042c7e302a467090e2be1d` |
| Compared with the package of 0.11.4 (43 files) | 2 files new, none removed, 30 changed, 13 the same |
| Base | The public `main`, `ba7e871` |

The **tree** is Git's checksum of the complete content. Two commits with the same tree hold exactly the same files,
whatever their history. The **fingerprint** covers only what is installed. It is the value that the installer and
`verify_install.py` report. A change of documents changes the tree, but not the fingerprint. That applies here: the
**final candidate** is one commit later. That commit adds this report, the related entries and the correction in section
6, and concerns documents only. The final candidate therefore has the same fingerprint, and a tree of its own. Because a
commit cannot contain its own checksum, that value is noted with its recovery copy (section 2).

The fingerprint was calculated by the installer's own function, a second time from Git's objects, and a third time by
`verify_install.py` on a trial installation in an isolated temporary folder. All three agree. For 0.11.4 the same
calculation gives the recorded value. The installer reports the candidate as `development`, with the warning `not a
release`, as intended (D214).

## 2. The recovery copy

It was made before everything else, in the way of the earlier copies (D182): a Git bundle, a single file that holds a
repository with its history. It covers the branch with all 144 commits, seven of them new since the last copy, and the
five tags.

- **Tested by restoring it** into a new, empty repository: the same commit and tree, the same 144 commits and five tags,
  all 205 files identical byte for byte, and no complaint from Git's own check (`git fsck --full --strict`). Both
  procedures in its README were carried out as written.
- **The earlier copies are unchanged:** all their files were compared before and after.
- **The final candidate has a copy of its own,** made after its commit and tested in the same way. Its README names the
  commit and the tree to compare with.
- **Limits:** the copy is on the same disk as the repository (R-OPS-04). Its history contains Google's original help
  text, so it is never uploaded (D216). The same goes for the copy of the final candidate.

## 3. The complete suite from a clean checkout

**How it was run.** A new clone, with the five tags that the installer's tests need, and cut off from the repository it
came from. All its files are identical to those of the commit. Every test process got only the variables that Windows
itself needs, an empty user profile, a temporary folder of its own, and a `PATH` with Windows, the Python launcher and
Git. Nothing in that environment led to an installed skill and its records, personal governance files, the real provider
CLIs and their settings, private evidence, the Monitor or the material of its pilot. Windows 11 (build 26300), Python
3.13.17, Git 2.56.1, Microsoft Edge 159.

| Part | Tests | Result | Time |
|---|---|---|---|
| 52 modules, each in a process of its own, long ones by test class; 14 processes at a time | 1,015 | All passed | 3 min 55 s |
| Then `test_render.py` and `test_render_check.py` by themselves, one after the other | 70 | 69 passed, 1 skipped | 1 min 33 s |
| **Together** | **1,085** | **1,084 passed, 1 skipped** | **about 5.5 min** |

- **Inventory:** Python's own test loader finds 1,085 tests in 54 modules, the number expected. The logs name each of
  them exactly once.
- **The skipped test** is `test_symbolic_links_cannot_lead_outside` in `test_render.py`. Windows does not let this
  account create symbolic links. It is the same test as in all earlier runs on this computer, and accepted (R-TST-02).

**A second run in one process,** with the single command of the [test plan](../test-plan.md#t1-offline-tests). It was
planned from the start, to see whether that way still works with this number of tests (section 4), and not to obtain a
pass. From a second clean checkout, isolated in the same way: again 1,085 tests, 1,084 passed, the same one skipped,
without a failure, error or warning, in 26 min 23 s. For the tested state, no other test was run twice.

**The final candidate** has the same `src`, `tests`, `tools` and `examples` as the tested state, so the complete suite
was not repeated for it. The 136 tests that depend on the repository as a whole were repeated, and all passed. An
earlier attempt, on the finished text but before the commit, had ended with 8 errors and 2 failures in 9 of these tests.
The cause was the folder chosen for that attempt, not the candidate:

- **Paths that were too long** (8 errors, 1 failure). The path of the temporary folder was 11 characters longer than
  before. Some of the installer's files in it then exceeded the 259 characters that Windows allows on this computer, and
  could not be deleted. An installation in an ordinary user profile is far from this limit.
- **An old marker file** (1 failure). The folder lay inside another one with a left-over `xagent.pilot.json`, and the
  adapter follows such a marker, as it should.

In a short folder without a marker above it, all 136 passed, with nothing else changed.

**What the runs left behind.**

- In the checkouts, only the bytecode folders of the tests, which Git ignores.
- In each temporary folder, four empty folders: the render broker's own, which is meant to stay, and three called
  `Importer_0_4`. That name does not occur in PaperCopter. The suspected author is Edge, which was starting for the
  first time with the empty profile at that moment.
- The repository, its private records, the installed skill with its records, the launcher, the personal governance
  files, the dedicated Codex environment and the Monitor's folder were compared before and after: unchanged. Only files
  that Claude Code and the Codex app keep for themselves had changed, two and six; suspected cause: those programs.

**What the code needs.** The import lists were read as well: xagent, the installer and the tests use Python's standard
library only. The builder of `codex-lab` also uses pip, which belongs to a standard Python installation. That is what
the README states.

## 4. The render findings and the test procedure (D192)

D192 left two weaknesses around rendering in the backlog and asked for the standard test procedure to be reassessed
here. **R-RUN-10:** a finished render can be reported as an error, if its result is read in the moment in which Windows
still refuses that. **R-TST-04:** a render test also judges spare browser processes that have not started to work.

| How the render modules ran on the Main PC | Recorded runs | Failures in them |
|---|---|---|
| Beside many other tests at the same time, 23 to 25 December | 13 | 5 runs with one failure each: R-TST-04 three times, R-RUN-10 once, and once the same test at another check, cause not established |
| By themselves, since 24 December | 12 | 2 runs: once because the test's user profile lacked a folder, and once when the test itself read a file in the moment that R-RUN-10 describes |
| In one process, one test after the other, since 21 December | 21 | None |

Runs that were meant to fail, with new tests before a correction, are not counted.

**Conclusion.** R-TST-04, as it was first described, has appeared only beside many other tests. R-RUN-10 is a rare
moment that no arrangement excludes. Nothing in this stage gives either finding more weight, so both stay in the backlog
and block nothing.

**The procedure from now on** ([test plan](../test-plan.md#t1-offline-tests)). The complete suite counts in either of
two ways, also for a release:

- **with the single command,** one test after the other: simple, but slow;
- **in parts,** as in section 3: quicker, and on two conditions. The two render modules run by themselves, and the tests
  in the logs are compared with the complete list.

The rules of D192 stay: a result says how the suite was run, every intermittent failure is recorded, and no test is
repeated merely to obtain a pass.

## 5. The hygiene review before publication

By the owner's brief in the [test plan](../test-plan.md#the-hygiene-review-before-publication), as far as it goes
without the combined commit and without GitHub.

| Area | Result |
|---|---|
| **Inventory and history** | One ref is to be pushed, `main`, and no tag. The combination was calculated in a disposable copy, for the tested state and again for the final candidate: no conflict, and each time exactly the candidate's tree. Against the public `main`, the final candidate adds 44 files, changes 62 and removes 1. The 15 development commits, with 173 older versions of files and the folder listings that belong to them, exist only in the development history and would not go along. No setting, hook or second worktree would add anything to a push |
| **Privacy** | No new exposure. The new lines of text, almost 19,000, contain no personal name, account path, computer name, key or token, and no complete id of a real conversation. The only new mail address is an invented one in a test. The commits and tags use the address that GitHub provides for privacy. Known places in the public history stay as they are. One of them was missing from the list in the [Phase 4D report](2026-12-20-phase-4d.md), section 8; the owner has accepted it |
| **Third-party material** | The MIT License is there, and so are the licence and notice of the recorded Codex help texts. The synthetic help text of agy is marked as synthetic. Google's original is in no file of the candidate and in no commit of the public `main` or its tags. No foreign code, program, image or font. The statement of independence is in the README |
| **Cleanliness** | No bytecode, build output, caches, scratch files, installation records, backups or unfinished marks. No material of the Monitor pilot apart from historical records |
| **A first-time visitor's view** | README and deployment guide agree with each other and with the code: commands, options, paths, models, limits and the words of the reports. All internal links and anchors work. No instruction depends on a file that only the owner has; where an engineering record names private evidence, it says that it is local. Live checks that are still to come are not presented as done. Three passages in the engineering documents, which would no longer be true on `main`, are corrected (section 6) |
| **The last check** | Not possible yet (section 7) |

## 6. Readiness

Measured against the product boundary (D205) and the priorities (D191).

**Release blockers:** none. The five deployment findings of priority P0 and P1, R-DEP-01 to R-DEP-05, are dealt with in
the candidate and stay open until the rehearsal shows that the result works on another computer. The rehearsal uses the
public address, so it comes after the publication of the candidate and before the formal release (D214).

**Corrections before publication:** one, in documents only, approved by the owner and made in the commit that adds this
report. The status passages of [architecture.md](../architecture.md), [adapter-interface.md](../adapter-interface.md)
and the [changelog](../../CHANGELOG.md) said that the candidate is on the branch `xagent-0.12.0` and not merged. After
the combined commit that would be wrong, and the branch is not public. No program file is concerned, so the package and
its fingerprint stay the same.

**Decided by the owner:**

- **How the candidate is marked (D214).** The README keeps the presentation and wording meant for the formal release. A
  notice at the beginning of "Getting Started" was considered and declined. The explanation of versions at the end of
  the README, the changelog, the message of the combined commit and the installer's warning say accurately that this is
  a candidate, and stay until the formal release. The statements about validation and the release status are brought up
  to date once deployment and regression testing have succeeded.
- **The test procedure** of section 4 is accepted, and both render findings stay in the backlog.
- **The known place in the public history** (section 5) stays as it is.

**Accepted limitations:** withdrawn Codex models in the registry (R-VER-05), the size of the compatibility layer
(R-MNT-01), access entries that agy leaves on parent folders (R-GOV-06), and the skipped symbolic-link test (R-TST-02).

**Backlog, unchanged:**

- P2: R-RUN-04, R-RUN-10, R-GOV-02, R-INS-02, R-VER-06, R-ACC-02 (the owner's decision UD-8), R-OPS-04.
- P3: R-TST-04, R-GOV-04, R-GOV-05, R-ACC-01, R-ACC-03, R-OPS-01, R-MNT-02, R-DEP-06, and the rest of R-DOC-01.

R-VER-01 and R-VAL-01 close with the release and its regression. This stage added no finding to the registers.

**Confirmed offline, to be confirmed live** ([test plan](../test-plan.md), T6 to T8 and the live render check):

- the installation on a second computer, guided by Claude, from the public address (R-DEP-01 to R-DEP-05), and the
  update from 0.11.4 with its way back (R-INS-01);
- the `codex-lab` launcher and the MXC sandbox with the real Codex CLI;
- the first governance review, the refusal without one, and the charter and shared rules with the real agents;
- the corrections made after the live runs of 23 December, among them the reports of writes outside the project
  (R-GOV-01) and of refused file changes (R-RUN-03);
- rendering in the sandbox, and a representative real assignment.

## 7. Still to be checked

| When | What |
|---|---|
| At the combined commit | It is a single commit on `ba7e871`. Its tree is that of the final candidate. Its message is written by hand, because Git's suggestion would copy all development messages. Nothing that exists only in the development history can be reached from `main` |
| Before the push, with the owner's authorisation to contact GitHub | `main` there is still at `ba7e871`, and nothing unexpected is there. A dry run of the push names exactly one ref, `main` |
| After the push | The published pages: the diagram, the collapsed section, the raw file, external links and the repository's description |
| Then | The rehearsal, the live checks and the final review, in the order of the [test plan](../test-plan.md#from-the-candidate-to-the-first-formal-release-d214) |

If the candidate changes again before that, the checks concerned are repeated, and the changed state gets a recovery
copy of its own.

## 8. Limits of this verification

- The tests use stand-ins for both provider CLIs. They show how PaperCopter behaves, not how the real programs behave.
- An empty user profile is not a new computer. Windows, Python, Git and Edge were those of the Main PC, and the tests
  ran under the owner's Windows account. They were kept apart by their environment, not by access rights.
- Nothing was installed for use. The trial installation in section 1 was in an isolated temporary folder.
- The search for private content used patterns and lists of known names and ids, and the new user documents were read in
  full. It cannot prove that nothing was overlooked.
- External links were listed, not opened.
