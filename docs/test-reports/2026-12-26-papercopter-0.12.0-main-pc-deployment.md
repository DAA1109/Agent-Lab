# PaperCopter 0.12.0: update and final validation on the Main PC (stage 8)

Date of the work: 2026-12-26, 01:32 to 01:47, on the Main PC, the computer on which PaperCopter is developed and used. All
times are UTC. Installed from `main` at `07bbc6fdd574924ce7c0afb13f3c3ec0dbac70cf`: xagent 0.12.0 with charter v10, the
package that Razer had tested. By Claude Code as the maintainer, on the owner's authorisation of each step (D223, D224).

**Result.**

- **The update from 0.11.4 to 0.12.0 succeeded** on the first attempt, with Claude Code open and without `--force`. The
  installed package is the one tested on Razer, byte for byte.
- **Everything that should stay as it was did:** the Codex environment and its `config.toml`, the sign-ins, the launcher,
  both `PATH` values and the owner's `CLAUDE.md`.
- **The owner adopted charter v10 together with shared rules of their own.** These now hold the ArcGIS protection that the
  charter no longer contains.
- **Both agents are ready:** `doctor codex` and `doctor neon` report no obstacle, and the repeated setup found nothing to do.
- **No model was called and nothing was delegated.** Two files of other programs changed during the work, without a
  noticeable effect ([section 7](#7-unexpected-behaviour)).
- **No new finding.** From the Main PC's results nothing stands in the way of the final release review.

## 1. Before and after

| | Before | After |
|---|---|---|
| Installed skill | xagent 0.11.4, tag `xagent-v0.11.4`, 43 files, fingerprint `c1d3580f1c3044ac722cad8696ff1345f61500c639d94a46cdc0b9dc7938b024` | xagent 0.12.0, commit `07bbc6f`, 45 files, fingerprint `5f4149dbca39b6ad369526bf04525bbaab13520da42cf3e74f54074d70b09c5b` |
| Installed at | 2026-12-21, 21:01:50 | 2026-12-26, 01:41:28 |
| Charter | v8 | v10 |
| Shared rules | None | `~\.claude\rules\papercopter-shared.md` |
| Governance baseline | 2026-12-20, 03:43:03 | 2026-12-26, 01:45:23, status `consistent` |
| Access rules of the skill's folder | Rules of its own: the system, the administrators, the owner of the files | Inherited from the folder around it: the system, the administrators, the user |
| Launcher `codex-lab` | Built on 2026-12-17 | The same file |
| `~\.codex-cli\config.toml` | 990 bytes, with `mxc` and `keyring` | The same content and time |
| The owner's `CLAUDE.md` | 9,078 bytes | The same content and time |
| `PATH` of the user and of the computer | – | Unchanged, compared by hash |
| Codex CLI | 0.178.0 | The same file |
| Antigravity CLI (`agy`) | 1.6.3 | 1.6.4, by its own update ([section 7](#7-unexpected-behaviour)) |

The source identity is `development`, with the warning `not a release`. That is expected: there is no release tag yet.

Before the update, the installed 0.11.4 matched its tag, its governance status was `consistent`, and no agent was running.
The repository had no local changes and was level with GitHub.

## 2. Recovery

Before anything was changed, a recovery copy was made outside the skills folder: the installed skill with its manifest,
xagent's records with the governance baseline, the launcher, the owner's `CLAUDE.md` and Codex's `config.toml`. It has 95
files, a checksum list and a description of the way back. No credential was copied.

Every copy was compared with its original. The skill was also restored into a temporary folder, where it matched the tag
`xagent-v0.11.4`. A real return to 0.11.4 was not rehearsed. Earlier backups are untouched.

## 3. The shared rules

Charter v10 holds no rule that belongs to one user (D206). The earlier charter and the owner's `CLAUDE.md` were therefore
compared with it. One protection was missing, that of the ArcGIS Pro installation. Everything else that external agents
need is in the charter.

- **The file** states this protection completely: the installation, its Python environment and every clone, the conda
  tooling, what may be inspected, and what needs approval beforehand. It repeats nothing from the charter.
- **Agreement:** the owner saw the exact text and agreed that it may be sent to OpenAI and Google when Codex or Gemini is
  involved. The file was made only after that, with exactly that text.
- **Delivery:** the rules apply throughout a conversation with an external agent, but their text is not sent with every
  message ([governance](../governance.md#26-the-users-shared-rules-0120-candidate-d208), section 2.6):
  - A new conversation gets the full text once, after the charter.
  - A follow-up does not repeat it while the rules are the same and are known to have arrived.
  - New or changed rules are sent in full to an open conversation, with the note that they replace earlier ones. If the
    rules are withdrawn, the agent gets a short notice that they no longer apply. Neither is sent before the next review.
  - If it is not certain that such a message arrived, for example after a failed turn, the next one says it again.
- **Order:** it was in place before the update, so the protection was never missing from what applies here.

## 4. The update

| Step | Result |
|---|---|
| Dry run, 01:41:17 | Exit code 0, `planned`: the skill from 0.11.4 to 0.12.0; the Codex environment and the launcher `up to date`. It changed nothing |
| `install.py --user --setup`, 01:41:28 | Exit code 3, `incomplete`: the skill `updated`, the other two `up to date`. The one step left was the governance review |
| `verify_install.py` against the commit | 45 of 45 files match; nothing missing or additional |
| Leftovers of the installer | None |

Exit code 3 was the expected result: the components were in place, and the governance review was still to be done.

## 5. The governance review

After the update xagent asked for a review (exit code 12): the charter had changed, and the shared rules were new. One
review covered both, and the unchanged `CLAUDE.md`. No contradiction was found between them. What the owner was told
included:

- **Operational parity:** external agents have the same operational permissions as Claude, within the access of their run.
- **One data rule for every provider:** what may be sent depends on the data and the owner's approval, not on the provider.
- **Sharing:** accepting the shared rules releases their full text to OpenAI and Google when Codex or Gemini is involved.
  When it is sent is described in section 3. PaperCopter does not send the `CLAUDE.md`.
- **Restricted Mode,** and that an agent's reply keeps all its sections whatever an instruction says about brevity.
- **Limits:** a shared rule is an instruction. Not every rule is technically enforced or monitored.

The owner accepted in their own words, and only then was the baseline recorded. Nothing was delegated before that.

## 6. The checks of the test plan

[Test plan](../test-plan.md), T7 and T6, the rows for the Main PC and for both computers.

| Check | Result |
|---|---|
| T7: dry run, then the setup, with Claude Code open | **Passed.** Exit codes 0 and 3, as expected |
| T7: `config.toml` before and after | **Passed.** The same SHA-256 and time |
| T7: `CLAUDE.md` and the `rules` folder before and after | **Passed.** The setup changed neither. The shared rules had been made before it, by a separate step |
| T7: the installed files against the commit | **Passed.** 45 of 45 |
| T7: access rules | **Passed.** Inherited everywhere. Nobody but the user, the administrators and the system can write |
| T7: the setup repeated after the review | **Passed.** Exit code 0, `complete`; all three `up to date`, no next step. A comparison before and after shows that nothing was written |
| T6: `xagent doctor codex` | **Passed.** See below |
| T6: `codex-lab --version`, and the same program started directly | **Passed.** Both 0.178.0, exit code 0. `codex-lab` starts by its name |
| T6: the existing sign-in through `codex-lab` | **Passed.** `login status` gives the same answer both ways |
| The sandbox check of the [deployment guide](../deployment.md) | **Passed.** It ran in a disposable folder, without a model |
| `xagent doctor neon` (not in T6 or T7) | **Passed** for `agy` 1.6.3, and again for 1.6.4 after its update |

**`doctor codex`** named what Razer could not show, because its layout differs: here the Codex package store lies in the
dedicated environment `.codex-cli`, there in the default `.codex`. The report names the program, the store, `mxc`,
`keyring` and the launcher correctly, with no findings. The sign-in is valid, and a delegation is available.

**Both providers** are `COMPATIBLE` and `AVAILABLE`. How many of the passive checks real use has covered on this computer
is 2 of 8 for Codex and 0 of 6 for Gemini. That is information, not an obstacle: these checks fill up during ordinary use.

## 7. Unexpected behaviour

Two files outside PaperCopter changed during the work. No adverse effect of either change was found.

1. **The Antigravity CLI changed** from 1.6.3 to 1.6.4 at 01:45:38, just after `doctor neon` had started it. No update had
   been asked for; as with its earlier updates, this points to the CLI's own updater. The new file has a valid signature
   of Google and begins with the same hash as the 1.6.4 on Razer. xagent recognised it as a new build. The check was
   therefore run for it as well, and passed.
2. **Claude Code's `settings.json` changed** at 01:45:07, by 34 bytes. **The cause is not confirmed.** No PaperCopter command
   was observed writing the file, and no adverse effect was found: the two permission rules for xagent are still in it, and
   the checks that followed passed.

**For comparison between computers:** the short build number in xagent's reports is formed from the program's path as well
as from its content. The same `agy` 1.6.4 is therefore `cc67e6139dd7` here and `1c389d0e1b96` on Razer. This is as designed.

## 8. What this means for the findings

The dated notes in the [engineering review](../assessments/2026-12-21-main-pc-engineering-review.md), section 6.2, and the
[maintainer review](../assessments/2026-12-23-infrastructure-maintainer-review.md), section 9, are decisive. Earlier grades
stay as they were given.

**R-DEP-01, R-DEP-03 and R-DEP-04, reassessed (D191, D223).** All three were graded P0 on 2026-12-21, because a deployment
could not be reproduced from the repository. That deficiency is remedied. What remains is a gap in the live verification,
not a known defect. Under today's scale it would be a P0 or P1 finding only if a first installation really failed. The owner
accepts these gaps as documented limitations of 0.12.0. **None of these scenarios counts as passed: none was tried in
this validation.**

| Finding | The original deficiency | Its remedy | Not verified live |
|---|---|---|---|
| R-DEP-01 | Python 3.13 could not be bootstrapped from the repository | The README and the deployment guide say how to get and check it. On Razer they led to 3.13 beside another default | Installing Python 3.13 where it is absent |
| R-DEP-03 | No template and no check for the dedicated Codex environment | A standard configuration; the setup makes it if it is missing; `doctor` checks it, on both layouts | Making a missing environment on a real computer. Tested offline only |
| R-DEP-04 | `codex-lab` was outside the repository | Source, build and guide are in the repository. Built and used on Razer; found current and working here | The first sign-in to a new environment. The sign-in here dates from 2026-12-17, before the candidate |

The owner accepted the following on the same day (D225).

| Finding | Disposition |
|---|---|
| R-INS-01, an update can leave no skill | **Resolved.** The corrected installer has now updated a real installation. Its rollback after a failure is tested offline only, because no failure occurred |
| R-OPS-03, the installed skill points to a changing folder | **Resolved.** The working rule ends, now that 0.12.0 is installed and records its commit |
| R-DEP-05, Codex installation and store | **Resolved.** Both layouts are named correctly. What OpenAI's installer did to the user's `PATH` was seen on this computer on 2026-12-17, not in this validation. The last gap was that the deployment guide did not describe it; now it does, as one observation |
| R-VER-01, baselines behind the CLIs | **Resolved,** earlier than D176 had planned. Evidence now belongs to the build in use (D168), and this has been validated on both computers: on Razer in nine delegations with newer CLIs, here by the readiness checks, which also recognised the new build of `agy` |
| R-GOV-12, incomplete explanation at the first review | Stays in the backlog. This review covered both points that were missing on Razer, but the owner had asked for them. It does not show that the skill alone leads to a complete explanation |
| R-VER-07 and R-RUN-14 | Open, P2, in the backlog. The owner requires no correction before 0.12.0 (D223) |

## 9. Not tested here

- **Model calls and delegations:** not requested. Razer's live regression counts for this release.
- **The live render check** with 0.12.0: it passed on Razer, with five of five cases.
- **Interactive sessions through `codex-lab`,** and replacing the launcher. It is current, and the owner did not want a
  forced replacement.
- **The way back to 0.11.4** on the real installation.
- **An update of the Codex CLI:** none was due.
- **The three fresh-machine cases** of section 8 (UD-10).

## 10. Readiness for the first formal release

**From the results of both computers, 0.12.0 is ready for the final release review, with the tested package unchanged.** No
P0 or P1 defect is known. The accepted limitations are documented, and the open P2 findings have workarounds.

Still to come, each with the owner's go-ahead:

1. The final release review ([test plan](../test-plan.md#from-the-candidate-to-the-first-formal-release-d214), step 8).
2. The tag `xagent-v0.12.0` and the first formal GitHub Release (step 9).

## 11. Evidence

The raw outputs, the comparison of the states and the scripts are kept locally, with a checksum list, in
`.runtime/evidence/2026-12-26-main-pc-0.12.0-deployment/`. They are not published. They name files, hashes and access rules,
and contain no credentials.
