# Main PC independent engineering review after Razer V0–V4

2026-12-21. A read-only review on the Main PC of xagent 0.11.3 and the DCGG LP deployment, after the
independent deployment and validation on Razer ([Razer V0–V4 record](../test-reports/2026-12-20-razer-v0-v4.md)).
Agent-Lab was on `main` at `3ef2e96`; the shipped skill was identical to tag `xagent-v0.11.3`. No model
call, no live check, no installation, and no change to the repository, the installed skill or any
setting.

> **Status (2026-12-21, at the documentation consolidation, D165).** This is an assessment. Its
> recommendations are proposals for the user, except where a decision is recorded:
> - **Implemented, as the user decided:** R-RUN-01, R-RUN-02 and R-TST-01 were corrected first, as the
>   xagent 0.11.4 candidate (D162–D164; branch `xagent-0.11.4`; not installed, tagged, merged or pushed).
> - **Settled:** UD-11 (the review folder). Its engineering content was consolidated into this
>   assessment, the Razer record and local evidence, and the folder was then to be removed (D165).
> - **Open:** every other finding, the development programme (section 8) and decisions UD-1 to UD-10
>   and UD-12 (section 10). UD-1 is settled only as far as the 0.11.4 items came first.
> - **Later the same day (D166):** 0.11.4 was released locally (tag `xagent-v0.11.4`, `e9d3705`) and
>   installed at user level on the Main PC, with a verified backup first (R-INS-01, still open). Its Razer
>   regression (M1-E) is pending. R-DOC-01 stays open, deferred by the user.
> - **2026-12-22 (D167):** 0.11.4 was published (2026-12-21; the repository is public by the owner's
>   decision) and regression-tested on Razer
>   ([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md)). R-RUN-01 and R-TST-01 are
>   resolved; R-RUN-02 is verified offline only (*2026-12-23, D170: closed on that offline verification by the
  >   owner's decision; not live-verified*). M1-E and R-VAL-01 are partly done, and R-DOC-01 partly
>   resolved. Razer's historical evidence report has checked the V0–V3 statements marked [REP-R]
>   against Razer's primary records ([Razer V0–V4 record](../test-reports/2026-12-20-razer-v0-v4.md),
>   section 12). Eight statements of this assessment or the record were corrected; dated notes mark
>   each correction here (section 11). No other finding, proposal or decision below changes.
> - **2026-12-23 (D172):** after xagent 0.12.0's Stage B4 live validation
>   ([report](../test-reports/2026-12-23-xagent-0.12.0-b4-live.md)), R-GOV-01 and R-RUN-03 are corrected
>   offline in the uncommitted 0.12.0 candidate, and UD-6 is settled by the owner (a warning, TEMP
>   informational). Neither correction is installed or verified live after the change. R-RUN-02 gained
>   live evidence for one branch of its warning (B4 C1); D170's closure is unchanged.
> - **2026-12-23, after the [maintainer review](2026-12-23-infrastructure-maintainer-review.md)
>   (D173–D183):** UD-1 to UD-4 are settled, and UD-9 except for Razer's Codex layout. UD-5, UD-7, UD-8,
>   UD-10 and UD-12 stay open. For 0.12.0 the owner's nine stages (D180) replace the programme of
>   section 8. R-VER-02 is resolved in the candidate; R-VER-01 closes with its release. Later findings
>   are registered in the maintainer review, section 9.
> - **2026-12-24 (D200–D202):** UD-5 is decided, in part differently from the recommendation here: MXC is
>   required and asked for by each run, `keyring` is recommended, and the update check is left alone.
>   R-DEP-03 and the technical part of R-DEP-05 are implemented in the 0.12.0 candidate, offline only.
> - **2026-12-24 (D204):** the Monitor pilot is concluded, and the Monitor is no part of this programme. R-RUN-05 and
>   R-RUN-06 are left to its development, and so is what section 8.6 and section 10 defer until the Monitor. Of
>   R-ACC-03 only the live display is the Monitor's; R-ACC-02 stays an open question of accounting (UD-8).
> - **2026-12-25 (D206):** UD-12 is decided, and R-GOV-03 is resolved in the 0.12.0 candidate: the charter contains no
>   machine-specific rule any more.
> - **2026-12-26 (D219–D221):** the candidate is published and was validated on Razer
>   ([report](../test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md)). R-DEP-02 is resolved. R-DEP-01, R-DEP-03,
>   R-DEP-04, R-DEP-05, R-INS-01 and R-VAL-01 stay open for the parts that Razer did not show; the rows of section 6.2 name
>   them. New findings are registered in the maintainer review, section 9.1.
> - **2026-12-26 (D223, D224):** the Main PC is updated to 0.12.0 ([report](../test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md)).
>   R-INS-01 is resolved. UD-10 is decided: R-DEP-01, R-DEP-03 and R-DEP-04 are closed for 0.12.0 with accepted
>   limitations, which are not passed tests. R-DEP-05 and
>   R-VER-01 are resolved (D225).
>
> This is a consolidated, sanitised version of the review as written. The original is kept locally in
> `.runtime/evidence/2026-12-21-main-pc-engineering-review/original/`. Changes from it: references to the
> transferred folder are replaced by the tracked records; status columns are added; one citation is
> corrected (section 11); the Phase A notes are summarised. **Line numbers refer to `3ef2e96`**, the
> release tested on Razer; the 0.11.4 candidate has moved some of them.

## Evidence labels

| Label | Meaning |
|---|---|
| [OBS-R] | Recorded on Razer in a transferred primary record (V4) |
| [REP-R] | Reported in the review brief's summary of Razer records that were not transferred (V0–V3) |
| [OBS-M] | Observed on the Main PC during this review (read-only) |
| [SRC] | Behaviour confirmed by reading the source at `3ef2e96` |
| [DOC] | Recorded in the repository's documentation or decisions |
| [INF] | Inference, not directly observed |
| [SUS] | Suspected defect, needing investigation |
| [REC] | Recommendation of this review, awaiting the user |
| [DEC] | A decision that belongs to the user |
| [PRI-R], [CON-R] | *Added 2026-12-22.* A primary Razer record examined on Razer by its historical evidence report, or Razer's contemporaneous account only; not inspected on the Main PC (Razer V0–V4 record, evidence labels and section 12) |

Path abbreviations: `skill/` is `src/external-agents/`; `xagent_lib/` is
`src/external-agents/scripts/xagent_lib/`. "The consultation" is Part B of the review brief: proposals
from a separate technical consultation, assessed here and not adopted.

## 1. Summary

**The infrastructure did what it was designed to do on Razer.** xagent 0.11.3 ran the same way on a
second machine. V4 ran three analysts in parallel over two rounds, two of them external agents in the
background, with no infrastructure failure, retry or lost result. The six deliverables are byte-identical
everywhere they were copied, and every token figure re-computes exactly. The architecture remains
appropriate: Claude Code coordinates, Codex and Neon run through their native CLIs, and xagent provides
the common governance and audit layer.

**The weak area is deployment, not runtime.** The repository reproduces the skill's files on a new
machine, not the environment the skill depends on. Razer works because each gap was resolved by hand, so
the four original workstreams remain open:

| Workstream | What the repository lacks |
|---|---|
| Python 3.13 | It is hard-coded into the skill's permission rule, but nothing explains how to reach it from a machine without it |
| Global `CLAUDE.md` | It is a required governance source, but there is no first-install procedure |
| Dedicated `.codex-cli` | No settings template, and nothing checks the settings |
| `codex-lab` | It exists only outside the repository (the Main PC's source, build script and 26 KB guide; Razer built a different one), yet xagent tells users to run `codex-lab login` |

**The most important runtime finding (R-RUN-01, now corrected in the 0.11.4 candidate).** A requirement
tag wrapped in backticks was not recognised. A genuine `` `[blocking, current]` `` then gave exit 10
("success with limitations") instead of 11 ("needs input"). The charter itself shows the tag formats
as inline code, and V4 avoided the problem only because every brief said "no backticks around the
tag".

**Other material findings:** a false pass in the live render check (R-TST-01, corrected in the
candidate); writes outside the approved folders are not reported (R-GOV-01); an installer failure window
can leave no installed skill (R-INS-01); the Codex executable lies in different package stores on the two
machines (R-DEP-05).

**Accounting is sound for after-the-fact review, not yet for a live Monitor.** V4's "suspected defect" is
the known compaction omission (D144, kept by D149): 4,421 tokens, 1.3% of Astra's total. Two conventions
are missing: Claude's figures are dominated by cache creation and so are not comparable with the external
agents', and coordination overhead (at least a quarter of analyst usage) is unmeasured.

**Recommended order [REC]:** (1) a small offline correctness release (done as the 0.11.4 candidate);
(2) the deployment contract; (3) observability of out-of-scope writes, CLI baseline promotion, a
fresh-profile rehearsal and a Razer regression; (4) the Monitor only after (1), the `doctor` part of (2)
and the accounting conventions.

## 2. Scope, method and limitations

**Scope:** deployment and portability; architecture and layering; CLI compatibility and versions;
runtime behaviour; governance and sandboxing; usage accounting and observability; multi-agent
collaboration as V4 exercised it. The V4 research was read only to judge compliance with the task,
delivery and file integrity, not its analytical quality.

**Method:**
1. **Inventory:** the transferred folder (1,281 files) was hashed into a baseline, and the repository's
   state was recorded before any reading.
2. **Repository context:** README, `docs/decisions.md` (D01–D161), `docs/architecture.md`, the Codex
   feasibility assessment, `docs/pilot-closure.md`, `docs/governance.md`, the skill and its references,
   the xagent modules relevant to each finding, `tools/install.py`, `tools/verify_install.py`, the live
   checks and the Phase 4A–4D reports.
3. **Phase A, independent:** only Part A of the review brief (its instructions, constraints and evidence)
   was read. Conclusions were written to a scratch file before Part B was opened.
4. **Phase B, comparison:** Part B was read and compared item by item (section 5). Every source-based
   claim in it was re-checked in the code.
5. **Verification:** every V4 token figure re-computed; SHA-256 of every deliverable, the source PDF and
   the page renders; the Main PC's installed skill compared byte for byte with the tag; the installed CLI
   and launcher layout inspected through metadata and junction targets only.

**Disclosures.** The separation was clean as far as Part B goes, but Part A is not neutral: it says the
user "wants the first-install gaps counted as deployment P0", and that framing was known during Phase A.
The session's context was summarised once during the review; the Phase A conclusions were written after
that, from re-read files and notes, before Part B was opened. The review is independent, not blind.

**Boundaries kept:** no file modified; nothing installed; no model call or live check; no transferred
script executed (they were read as evidence); the offline suite not run on the Main PC (it writes files);
no credential, authentication file, `config.toml`, global `CLAUDE.md` or machine-notes content opened.
The Main PC launcher's folder (README, deployment record, two Python sources) was read, as operator
tooling needed to assess the consultation's P0-04.

**Evidence limitations:**

| Missing | Consequence |
|---|---|
| The Razer deployment record, V3 summary, Main PC handoff and V4 prompt | V0–V3 facts rest on the brief's summary [REP-R] |
| xagent result files for the four V4 runs | Whether the D144 warning was printed for Astra's Round 2 cannot be confirmed |
| Agent transcripts and the Codex rollout | V4's compaction figures and Neon's tool counts come from the run record |
| Live behaviour on the Main PC | Sandbox statements come from earlier records |
| The source of Razer's C# launcher | It cannot be compared with the Main PC launcher |

## 3. State reviewed

- **Repository [OBS-M]:** `main` at `3ef2e96`, tracking `origin/main`; tag `xagent-v0.11.3` at
  `332a63e` (`git describe`: `xagent-v0.11.3-8-g3ef2e96`). The 8 commits since the tag change
  documentation, `tools/`, `tests/` and project settings, **nothing under `src/`**. So there was no source
  drift between the release tested on Razer and the Main PC.
- **Installed state:**

  | Component | Main PC [OBS-M] | Razer | Registry baseline |
  |---|---|---|---|
  | xagent | 0.11.3; 43 managed files match the tag; manifest `xagent.install/1`, 2026-12-20 14:25 UTC | 0.11.3, 43 files [REP-R] | — |
  | Codex CLI | 0.178.0 (release folder name; not executed) | 0.179.0 [OBS-R] | 0.178.0 |
  | Codex executable | `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin` → `%USERPROFILE%\.codex-cli\packages\standalone\current\bin` → `releases\0.178.0-…`. No default package store; `codex` not on `PATH` | resolves into the default home's store [REP-R] | path fixed (`agents.json:67`) |
  | agy | 1.6.1 (README §13) | 1.6.1 [OBS-R] | 1.5.32 |
  | Python | 3.13.17 standalone | 3.13.17 beside 3.14.3 (default) [REP-R] | — |
  | `codex-lab` | `%LOCALAPPDATA%\Programs\codex-lab\`, built 2026-12-17 from a Python template | C# launcher [REP-R] | not in the repository |
  | Claude Code | 2.1.353 | 2.1.353 | — |

## 4. Findings by area (Phase A, refined in Phase B)

### 4.1 Deployment and portability

**The repository reproduces the skill, not the environment.** `tools/install.py` copies the skill's
files, verifies each by hash and writes a manifest [SRC]. It neither checks nor provides any
prerequisite (Python, the global `CLAUDE.md`, Codex CLI and its dedicated home, the launcher, agy, Git
Bash, Edge), and resolves no machine-specific path. The documentation describes the Main PC's move to a
user-level installation, not a first installation. Two earlier promises were never implemented [DOC]: the
Codex feasibility assessment and D69 / `architecture.md` §12 say that machine-specific installation paths
are resolved at deployment time, and the feasibility assessment describes `codex-lab` as the pinned,
self-update-free entry point.

- **Python.** The skill's permission grant is the literal `Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)`
  (`skill/SKILL.md:4`; also `:87`, `:155`, `skill/reference/adapter.md:3` and every README §12 command)
  [SRC]. It is exact by design (D09: `python3` in Git Bash is the Store alias; G6 relies on the exact
  rule). On Razer only 3.14.3 existed, so nothing in the repository, not even the installer, could run
  [REP-R]. Unverified: whether the Python Install Manager's `py -3.13` can trigger an automatic runtime
  installation.
- **Global `CLAUDE.md` and the first review.** The code fails closed: the policy names
  `{claude_config_dir}/CLAUDE.md` as required (`skill/config/policy.json:4-8`); a missing source raises
  `policy_unavailable`, exit 12 (`xagent_lib/policy.py:210-213`); acceptance is refused while problems
  exist (`policy.py:247-257`) [SRC]. Razer exercised the real first-install path [REP-R]. (*2026-12-22:*
  from `no_baseline` through one review to `consistent` [PRI-R]; a refusal for a missing source was not
  observed there, so that part rests on the source only: Razer record section 12.6, no. 6.) The gap is
  documentation: nothing tells a new operator to bring their own policy, or warns that an empty
  placeholder would satisfy the presence check while making the review meaningless. README §12 step 4
  expects `consistent`.
- **The dedicated `.codex-cli`.** The registry sets `CODEX_HOME=%USERPROFILE%\.codex-cli` for the child
  only (`agents.json:67-69`), as intended. The settings the design depends on (keyring credential store,
  no startup update check, explicit MXC) are recorded only in the out-of-repository launcher README.
  `xagent doctor codex` checks only the sign-in and the bundled model catalogue
  (`xagent_lib/drivers/codex.py:361-386`); the pre-run check only the sign-in (`codex.py:146-163`) [SRC].
  Consequences [INF]: a dedicated home without `[windows] sandbox = "mxc"` would run every xagent Codex
  task under Codex's default Windows sandbox, unreported. And the two entry points read the same file
  differently: xagent passes `--strict-config` (`codex.py:128`, D73), while the launcher README records
  that Codex otherwise silently ignores unknown keys; the effect of a typo under each was not tested.
- **`codex-lab`.** When Codex is not signed in, xagent tells the user to run `codex-lab login`
  (`codex.py:158`, `:161`; `skill/reference/agents/codex.md:17`) [SRC]. The Main PC has a complete,
  documented launcher [OBS-M]: a deployment record (built 2026-12-17 with Python 3.13.17; interpreter
  line and SHA-256 of the executable and template), a template that sets `CODEX_HOME` for the child only,
  ignores Ctrl+C in the parent, starts Codex without a shell, passes the exit code through and exits 127
  if the executable or home is missing, a build script using pip's vendored `distlib` ScriptMaker, and a
  26 KB README (configuration, upgrade, rebuild, the app-server daemon; removal untested). Razer built a
  different C# launcher [REP-R]. Two implementations of one role exist with no shared source, and the
  Main PC's cannot be rebuilt from Git.
- **The Codex executable and its installer.** The registry fixes the executable path (`agents.json:67`)
  [SRC]. On the Main PC it is a junction into the dedicated home's package store [OBS-M]; on Razer it
  reportedly resolves into the default store [REP-R]. On a Razer-style layout, an update made through the
  default environment could replace the binary xagent runs, so "dedicated" would hold for configuration
  and sign-in but not for the binary [INF]. Per the launcher README, the vendor installer adds `codex` to
  `PATH` and rewrites the user `PATH`, changing its registry type from `REG_EXPAND_SZ` to `REG_SZ`; the
  README prescribes a snapshot and restore. The user's global rules require approval for persistent
  environment changes, and this procedure is nowhere in the repository.
- **Other.** The shipped charter carries the Main PC's protected-installation rule
  (`skill/config/charter.md:22`), which Razer had to accept. It is harmless where the path is absent but
  ties the portable skill to one machine's governance. The installer has no prerequisite stage.

### 4.2 Architecture and maintainability

The layering is sound: Claude Code coordinates; the skill gives operating instructions; xagent provides
delegation, the governance check, audit and accounting; drivers translate per provider; the CLIs run
natively in their sandboxes; `tools/` installs and verifies; `codex-lab` is for humans. The weaknesses
are at the edges:

1. **Operator tooling outside version control.** The launcher and its runbook are the only important
   operational knowledge not in Git: the root cause behind workstreams 3 and 4.
2. **Machine specifics have no designated home:** the fixed Codex path (registry), the ArcGIS rule
   (charter), the absolute Python path (inside the launcher binary). Each is acceptable alone; together
   they show that D69's "resolved at deployment" has no mechanism. A general overlay system is not
   recommended yet, because each item has a cheaper local fix.
3. **Two Codex entry points with different strictness** (`--strict-config` in xagent only).
4. **Usage reading duplicated in coordination tooling.** V4's coordinator tool re-implements xagent's
   readers and passes over errors silently, contrary to the user's global rules [OBS-M]. It shows a real
   need for mid-run readings (deferred in D152(6)) without justifying a product change yet.

### 4.3 CLI compatibility and version management

| Version state | Codex | agy |
|---|---|---|
| Registry `validated_cli_versions` | 0.178.0 (`agents.json:203-204`) | 1.5.32 (`agents.json:39-40`) |
| In use per README §13 | 0.178.0 | 1.6.1 |
| Main PC | 0.178.0 [OBS-M] | 1.6.1 |
| Razer (V4) | 0.179.0 [OBS-R] | 1.6.1 [OBS-R] |
| Observed compatible | 0.179.0: V3 and V4 runs, continuation, the `-P dcggnet` probe [REP-R, OBS-R] | 1.6.1: six checks including N4 [REP-R]; V4 runs [OBS-R] |
| Not yet exercised | a command refusal (`declined`); native subagents on 0.179.0 | agy check 4 (D160); terminal network under pip/TLS. *Corrected 2026-12-22 (Razer record section 12.6, nos. 2 and 4):* check 4 was exercised on Razer with 1.6.1 (N4, a soft denial, exit 11) [PRI-R] and remains unexercised on the Main PC; the TLS failure was in PowerShell's `Invoke-WebRequest` (.NET), not pip |

*2026-12-22:* Razer's regression of 0.11.4 adds evidence for Codex CLI 0.179.0 and agy 1.6.1: health
checks, the render check inside `codex sandbox`, and four live runs with a continuation per provider
([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), section 10). It covers a few of
the registry's checks, is not a certification, and promoted no version.

xagent records each run's CLI version and marks an unlisted version "unvalidated", attaching the
registry's `compatibility_checks` (`runner.py:357-366`) [SRC]. It records neither which checks a version
has passed nor the binary's identity (`process.resolve_executable` only checks existence,
`process.py:43-48`).

Three compatibility questions are mixed in practice and need separate checks: the **provider contract**
(event format, flags, sign-in output, resume), the **diagnostic tools** (`codex debug models --bundled`,
the `codex sandbox` probe syntax) and the **sandbox behaviour** (MXC, agy's terminal sandbox and network).
A new version can keep one and change another.

**How Claude should respond to a newly detected CLI version [REC]:**
1. Record the version and the resolved binary; do not change the registry.
2. Run the offline suite (fake CLIs: it tests xagent, not the CLI).
3. Run the registry's `compatibility_checks` that need no model call: help and flag parsing, `login
   status`, the model catalogue, the sandbox probe.
4. With the user's authorisation, run a minimal live run, continuation and refusal per profile.
5. Only then promote the version, in a separate registry commit with a test report.
6. If something fails, leave the registry alone, keep the previous version if still installed, and
   decide on a driver change.

### 4.4 Runtime behaviour and reliability

- **R1, backticked tags (N5).** `_TAG_RE` and `_SEVERITY_RE` accepted a tag only at the start of an item,
  optionally after `**` or `__` (`diagnostics.py:196`, `:200`); the fallback is "unspecified, current"
  (`:310-312`). `decide_outcome` gives `needs_input` (11) only for a current *blocking* requirement or a
  paused status (`runner.py:330-338`); an unspecified one only adds a reason (`:344-346`). So a
  backticked current blocker lost its pause, and SKILL.md's handling for 10 ("resolve what materially
  affects the result", `:191`) replaced the handling for 11 ("resolve each current blocking or quality
  requirement", `:192`) [SRC]. N5 showed the opposite direction, future items made current [REP-R]. The
  charter writes the formats as inline code (`charter.md:61`, `:89`). **Corrected in the 0.11.4 candidate
  (D162).** *2026-12-22:* N5's backticked items were two `[blocking, future]` and two `[optional, future]`,
  all recorded unspecified and current [PRI-R]; N5 would have ended with exit 10 even if parsed
  correctly, because of its two limitations. The pause loss rests on the source and the offline
  reproduction, not on N5 (Razer record section 12.6, no. 1). Verified live on Razer on both providers
  (D167).
- **R2, the warning for future-only requirements (X2, N3).** The condition (`runner.py:843-846`) is no
  current requirement plus a permission limitation; the text "the agent reported no requirement" was
  false when future ones existed. A wording defect, but in the one place that tells Claude an agent may
  have worked around a denial. **Corrected in the 0.11.4 candidate (D163).**
- **R3, a refused Codex file change looks like an ordinary failure.** A failed `file_change` event becomes
  `change_failed` (`drivers/codex_events.py:298-302`), not `permission`; per X2 the cause is only on
  stderr [REP-R]. The refusal is missing from `denied_actions`, does not trigger R2's warning, and cannot
  be told from a broken patch. A provider-native limitation that xagent does not compensate for.
  *2026-12-22:* X2's stderr on Razer shows "file change approval is not supported in exec mode" at the
  same milliseconds as the two failed items [PRI-R] (Razer record section 12.5, F3).
- **R4, exit 10 is routine.** V3 gave 10 on all four runs, V4 on all four [REP-R, OBS-R]. The reasons are
  recorded (`outcome_reasons`, `runner.py:878`), but 10 no longer separates "the agent noted a caveat"
  from "xagent detected a problem". A Monitor showing 10 everywhere would carry no signal.
- **R5, background exit 0 versus result 10 (V4 #22).** Designed: D141 and `common.BACKGROUND_ZERO`
  map 0, 10 and 11 to process exit 0 [SRC, DOC]. SKILL.md tells Claude that a notification's label is not
  the outcome (`:125-129`). V4 handled it correctly. Not a defect.
- **R6, usage of timed-out runs.** A Codex run killed by the timeout has no completed turn, so its usage
  is `None` (`codex_events.py:211-231`), and threshold sums mark themselves a lower bound
  (`runner.py:476-478`). Both CLIs report cumulative totals per conversation, and `usage_delta` subtracts
  the last recorded totals (`runner.py:571-587`), so the next completed continuation absorbs the missing
  usage [SRC]. Only a conversation that *ends* in a timeout stays a lower bound; this is not documented
  for operators.
- **R7, elapsed time includes idle time.** For a continuation, xagent records the conversation's elapsed
  time (`agent_s_scope: "conversation"`, `runner.py:889`) [SRC]; agy's figure then spans the idle gap
  between turns, as V3 (1,014.7 s against about 697 s) and V4 (1,597.0 s against 1,460.2 s of wall time)
  show [REP-R, OBS-R]. Designed behaviour, not a hypothesis. (Correction: the original review called this
  documented in D34; it is not, section 11.)
- **R8, the false pass.** `tests/live/render_sandbox_check.py` built its reference set from the untracked
  `pilot/` (`:42`, `:95`), declared a match when the counts were equal (`:99`), true when both are zero,
  and its overall `passed` ignored the Monitor case's own `ok` (`:123-124`) [SRC]. The sibling
  `render_monitor_check.py` requires `ok` and fails on empty references. **Corrected in the 0.11.4
  candidate (D164).**
- **R9, the installer's update window.** `tools/install.py:172-178`: on update the installed copy is
  deleted first, then the staged copy renamed into place; if the rename fails, the `except` branch
  deletes the staged copy too [SRC]. The result is no installed skill. It is recoverable by re-running the
  installer, but contradicts D69's "replacement with rollback".

### 4.5 Governance, sandboxing and permissions

**Effective capabilities, by origin** (from `docs/governance.md` §2.3–2.4, `architecture.md` §4,
`skill/reference/agents/neon.md` and the V0–V4 evidence):

| Capability | Codex (MXC, `develop`) | Neon (agy auto mode and terminal sandbox, `develop`) | Claude analyst (Claude Code subagent) | Origin |
|---|---|---|---|---|
| Write in the workspace and `--add-dir` folders | yes | yes | yes | — |
| Write in TEMP | yes, terminal [REP-R] | yes, terminal [REP-R] | yes | Provider-native |
| Create a new file elsewhere in the profile | no | **yes, with file tools** (D40; Razer [REP-R]) | subject to Claude Code's prompts | Provider-native |
| Overwrite a file outside the approved roots | no | no (refused; ends the turn) | prompts | Provider-native |
| Read any user file | yes; the sandbox limits writes [INF] | yes with file tools (D40); not from the terminal | yes | Provider-native |
| `.git` writes | no | not from the terminal | yes | Provider-native and our design |
| Terminal network | yes (`network_access=true`, D89) | V4: HTTPS through full-path Python `urllib` [OBS-R]; earlier DNS (Main PC) and TLS (Razer V2, pip) failures. *Corrected 2026-12-22:* the Razer TLS failure was PowerShell's `Invoke-WebRequest` (.NET), not pip; the same command returned 200 under Codex [PRI-R] | yes | Provider-native; not fully explained |
| Git Bash / MSYS in the terminal | no [REP-R] | no [REP-R] | yes | Provider-native |
| `py` launcher (WindowsApps alias) | no [REP-R] | no (`neon.md:73`) | yes | Provider-native |
| Full-path Python and project `.venv` | yes | yes | yes | — |
| Install packages | must ask Claude | must ask Claude (`neon.md:71`) | **did so itself** in V4 | Our governance |
| Budget gate and audit record | xagent | xagent | **none** | Our design |

- **G-a. Writes outside the approved folders are neither detected nor reported** [SRC; new]. xagent
  attributes changes in the workspace and the additional folders (`runner.py:835-839`); no module
  compares the targets of structured write events (agy `write_file`/`edit_file`, Codex `file_change`)
  with the approved folders. D40 and `architecture.md` §4 say such writes are possible, and Razer showed
  one. The user's rules ("keep outputs separate", raw data immutable) then rely on the agent's own
  report. Terminal writes cannot be attributed in general; structured file-tool writes can.
- **G-b. The Claude analyst works under different rules** [OBS-R; new]. In V4 it had no OS sandbox, no
  budget gate and no xagent record, was kept independent by instruction only, and created a virtual
  environment and installed a package, which Astra or Neon would have had to request.
  `skill/reference/patterns.md` defines two-party independent analysis but no three-way peer pattern in
  which Claude is both coordinator and peer. Nothing malfunctioned, but "equivalent governance" is not met
  for Claude's analyst role, and the comparison of effort between analysts is distorted.
- **G-c. Information separation in V4 was by instruction, not enforcement** [INF]. Both external agents
  can read anywhere, so any analyst could have read another's workspace. The records show compliance, not
  isolation.
- **G-d. agy's traverse-only ACL entries** recurred on the assignment and workspaces folders with the same
  capability as in V3. Known and accepted (D120); only accumulation is open.
- **G-e. The Environment notes are incomplete.** They do not tell agents that Git Bash and MSYS are
  unavailable in either sandbox (`drivers/agy.py:336-378`; Codex equivalent).
- **G-f. Neon's terminal network.** D89's "to be confirmed live" remains in `architecture.md` §4 and the
  registry notes. V4 shows HTTPS working through `urllib` with certificate checks; the earlier pip (TLS)
  and DNS failures are unexplained. A hypothesis, unverified: pip's `truststore` builds certificate chains
  with Windows CryptoAPI, which may behave differently inside an AppContainer. Testing it needs a matched
  comparison: the same endpoint and client on the host, in native agy and under xagent.
  *Corrected 2026-12-22 (Razer record section 12.6, no. 2):* the failing client on Razer was PowerShell's
  `Invoke-WebRequest` (.NET `HttpWebRequest`), not pip, so the `truststore` hypothesis concerns a component
  that did not fail. A same-client, same-endpoint comparison already exists: the identical command failed
  on TLS trust in Neon's sandbox (N3), returned 200 in Codex's (X2) [PRI-R] and on the host [CON-R].
  Native agy outside xagent was not compared. The cause remains unexplained.

### 4.6 Usage accounting and observability

**Every V4 figure re-computes exactly** (appendix A).

| Figure | Value | Class | Why |
|---|---:|---|---|
| Astra, xagent `token_accounting` | 336,648 | Measured (Codex exec totals) | Excludes one compaction request by design (D144, D149) |
| Astra, request records | 341,069 | Measured (rollout request records) | Includes the compaction request: uncached 258, output 4,163 |
| Neon | 701,368 | Measured (agy transcript through xagent) | Complete |
| Claude analyst | 726,868 | **Lower bound** | WebFetch's internal requests are invisible; uncached = input + cache creation |
| Coordinator administration | 457,917 | **Lower bound** | To 23:16:09 UTC: main 428,634 + own compaction 12,179 + helper 17,104 |

**The V4 "suspected defect (new)" is D144, made permanent by D149.** D144 measured two earlier compactions
at 2.7% and 2.4% of their runs; V4's is 4,421 / 143,750 = 3.1% of the run and 1.3% of the two-round
total. xagent 0.11.3 detects exactly this case: `cache.compaction_explanation`
(`xagent_lib/cache.py:241-253`) looks for a single request, recorded just before a compaction, whose
counts equal the difference between the request records and the run totals, and the runner then prints a
warning naming D144 (`runner.py:558-565`) [SRC]. V4's figures fit that condition exactly (16,804 − 12,641
= 4,163). Whether the warning fired cannot be confirmed. That the coordinator called it "new" is a
discoverability problem, not an accounting defect. **What would change this judgement:** an
`accounting_check` mismatch without `explained_by`; several compactions in one run; or an uncounted share
deciding between "review" and "continue" near 1M or 2M.

**Claude's figure is not comparable with the external agents'.** 633,392 of its 633,602 uncached input
tokens (99.97%) were cache creation. Round 2 rebuilt 343,658 cached tokens after 6.5 minutes idle, 92.5%
of its Round 2 figure; prompt caches expire after about five minutes. Codex and agy report cached input
but no separate cache-write figure, so their threshold is closer to "new work". Under one rule, Claude's
analyst is charged for cache rebuilds that depend on idle time. A convention choice, not an error, but it
matters for any Monitor that ranks or gates agents.

**Coordination overhead** was at least 457,917 against 1,769,305 for the three analysts, about 26%.
xagent cannot measure it (it is Claude's own conversation); an assignment budget needs a rule for it.

**Readiness for the Monitor.** The records support per-run and per-conversation accounting after the
fact, with known, labelled exclusions: compaction (D144), lower bounds after a final timeout, and the
subagent sources. They do not yet support live or assignment-level totals without reconciliation rules, a
defined treatment of Claude's cache creation and of coordination overhead, or a mid-run reading.

### 4.7 Practical multi-agent collaboration (V4)

| Aspect | Demonstrated | Owner of any shortfall |
|---|---|---|
| Independent analysis | Yes, procedurally: separate workspaces, identical inputs | Separation not enforced (G-c): a design property |
| Concurrent execution | Yes: three analysts in parallel in both rounds; two background xagent runs at once | — |
| Information separation | Yes in the records, by instruction | Enforcement untested |
| Inter-agent communication | Hub and spoke through Claude, as designed | — |
| Assistance requests and escalation | **Not exercised** (no requirement, no assisted retrieval, no gate) | Assignment design: no forced need |
| Peer review | Yes: Round 2 reviews of both peers through a continuation | — |
| Task-level budget | Thresholds far from reached; gates not exercised | Assignment design |
| Deliverable verification | Yes: hashes, word counts, links. One defect escaped freezing: Astra's workspace-relative links | Coordination workflow: no staged-layout link check before freezing |
| Reproducibility | Partly: briefs, the generator, the render tool and page hashes kept. Brief errors ("2000 px"; bare `python`); a generator check that cannot fail; a hash file with BOM and CRLF; undocumented trial renders | Coordination workflow |

**What V4 did not test:** the requirement channel and assisted retrieval (request, relay, continuation,
acknowledgement); usage gates; native subagents; a command decline on Codex 0.179.0; authorship of
concurrent writes in a shared workspace; attempts to cross into another workspace; resumption of a
background run in a later turn under the exact permission rule; the launcher's TUI and Ctrl+C.

**Where the V4 shortfalls belong:** xagent: the backtick workaround (R1), routine exit 10 (R4).
Coordination workflow: the brief errors, link checks after freezing, the hash file format, ad hoc usage
tooling. Individual agents: Astra's workspace-relative links; Neon's background fetch left RUNNING
(`step_incomplete`, reported correctly by xagent). Assignment design: no forced need for assistance and
separate workspaces, both deliberate, so the requirement channel, the gates and shared-workspace
attribution went untested.

### 4.8 What V0–V4 demonstrated

The stage-by-stage record is in the [Razer V0–V4 record](../test-reports/2026-12-20-razer-v0-v4.md);
this is the review's assessment of it.

| Stage | Demonstrated | Not demonstrated or open | Assessment |
|---|---|---|---|
| V0, deployment | 0.11.3 installed and verified; 3.13.17 beside 3.14.3; global policy reviewed and accepted; dedicated home signed in separately; a C# launcher; no permanent permission rule added [REP-R] | Reproduction from the repository: every prerequisite resolved by hand | Proves **feasibility**, not **reproducibility**; the deployment P0s stay open |
| V1, offline | 592 tests: 591 passed, 1 skipped, one known ResourceWarning [REP-R] | The live render check can pass falsely (R8) | Good offline coverage; one live-check defect found (R-TST-01) |
| V2, compatibility | Codex 0.179.0 compatible on the tested paths; agy 1.6.1 passed six checks; N5, X2/N3, X3, X5 recorded [REP-R] | Command decline; native subagents on new versions; Neon pip TLS | Found real defects (N5, X2) and confirmed known limits |
| V3, end to end | Two runs per provider; cross-project continuation refused before launch; both conversations resumed; a later-turn `show` in Auto mode [REP-R] | Whether the exact rule or Auto mode allowed that `show`; exit 10 on every run | Skill-level behaviour holds on a second machine |
| V4, assignment | Two rounds, three analysts, six deliverables hash-matched and accounting reconstructed on the Main PC; no infrastructure failure [OBS-R, OBS-M] | The safety paths listed in 4.7 | Proves ordinary operation under realistic load, **not** the safety mechanisms: nothing triggered them |

*Corrected 2026-12-22 (Razer record section 12.6, nos. 2, 3 and 7):*
- **Stage labels.** In Razer's own record, the offline suite was pre-installation verification, and the
  render check belonged to V0. V1 was live CLI compatibility (the 12 invocations), and V2 the sandbox
  questions answered inside V1's runs. The rows above keep the labels of the review brief.
- **V2's "Neon pip TLS."** The failing client was PowerShell's `Invoke-WebRequest` (.NET), not pip.
- **V3's later-turn `show`.** The retrieval is supported [PRI-R]. Auto mode was declared [CON-R], but
  whether a prompt appeared, and which permission path allowed the lookup, are unknown.

The assessments in the right-hand column stand.

## 5. Comparison with the consultation (Phase B)

### 5.1 Architecture options

The consultation offered A (documented manual setup), B (guided setup with pre-Python entry points and
helpers, its preference) and C (integrated setup). **Recommended: A+, A plus runtime verification** [REC]:
- before Python exists, a script adds nothing: only detecting Python cannot use Python, which is two or
  three native commands, and a `.ps1` adds execution-policy friction;
- everything after Python should reuse `xagent doctor`, which already resolves the registry, the policy
  paths and the CLI. Settings verification is needed at runtime anyway, because drift happens after
  installation, so it belongs in the driver, not in setup-only tools;
- writes to user-owned configuration stay manual, one-time steps with approval: an example plus a
  "compare these three keys" step is safer than a helper that edits TOML;
- C is out of proportion for two machines and occasional new ones.

**What would prove A+ wrong:** in a fresh-profile rehearsal, an operator following the guide makes a
mistake a helper would have prevented, or the command sequence differs between Windows editions. Either
would justify B's helper for that step only.

### 5.2 The four P0s

| ID | Verdict | Strongest objection | Alternative [REC] | Acceptance evidence | Stays explicit for the operator |
|---|---|---|---|---|---|
| P0-01 Start before Python 3.13 | **Revise** | A pre-Python script adds an execution-policy dependency for two or three commands; Install Manager behaviour is unverified | A guide section with native commands only: detect the launcher type, check `py -3.13`, install branches for python.org and the Install Manager; keep the exact pin | Disposable profile: no launcher, only 3.14, 3.13 present, both; the resolved interpreter printed; the default `py` unchanged; no global site-packages change | Installing Python; choosing the installer; any change of default |
| P0-02 Global policy and first review | **Accept with modification** | The code already handles every listed state; a neutral example policy risks a vacuous review | A guide section; an explicit "no placeholder policy" rule; check the unit tests cover the five states and add only missing ones; a checklist, no example `CLAUDE.md` [DEC] | Disposable config root: missing, unreadable, imported, custom, changed after acceptance; no automatic acceptance; real home untouched | Writing the policy; the review; `policy accept --review-note` |
| P0-03 Isolated Codex environment | **Accept with modification** | Without runtime verification a correct set-up can drift silently; "check the effective backend" belongs in `doctor`, not a setup helper | A version-labelled `examples/codex-cli/config.toml` and a guide procedure; `doctor codex` reads `CODEX_HOME/config.toml` (never `auth.json` or `secrets/`): the three keys, the resolved home, binary and store. Optional per-run `-c windows.sandbox="mxc"` [DEC]. *2026-12-24 (D200, D201): two keys, the update check not being one of them; the per-run request is part of every run; the set-up makes a missing `config.toml`* | Fixtures: missing file, missing key, wrong value, unknown key, valid with trust sections; a signed-out dedicated home beside a signed-in default reports `not_signed_in`; default home unchanged | Creating or editing `config.toml`; signing in; credential-store changes |
| P0-04 The repository owns `codex-lab` | **Revise** | The proposal plans a new C# launcher or a review of Razer's unseen one; a complete, documented Main PC implementation exists; a compiler dependency is avoidable | Bring the Main PC template, build script and README into `tools/codex-lab/`, without account paths, built with the target's `py -3.13`; no binaries in Git; xagent's remediation names the guide and a launcher-independent one-off sign-in with process-scoped `CODEX_HOME`; compare Razer's C# if transferred [DEC] | Build from a clean checkout in a disposable profile; argument matrix in PowerShell, cmd and Git Bash; TUI and Ctrl+C by hand; xagent works with the launcher absent | Building and installing; signing in; removing an existing launcher |

A risk in the P0-04 alternative: pip's vendored `distlib` is an internal API that can change between pip
versions. The build script should check it and record the pip version; if the risk proves real, Razer's
C# approach, or C# compiled with the .NET Framework compiler that ships with Windows (path to verify), is
the fallback.

**The consultation's combined release test: accept with modifications.** Agreed: steps 1–7, especially
not claiming zero side effects (`doctor` creates the records folder and tests write access,
`cli.py:565-566`) and verifying by the target release's fingerprint. Modifications: a disposable
Windows profile is a new local account or Windows Sandbox, a system-level change needing the user's
approval [DEC]; step 6 should test the installer failure window, confirmed as a defect (R-INS-01); the
leakage check must also cover an untracked review folder in the working tree (R-REPO-01) and generated
launcher deployment records, which hold absolute paths.

### 5.3 The remaining consultation items

| Item | Its priority | Verdict | Register | Reasoning |
|---|---|---|---|---|
| #01 CI-7 backtick tags | P1 | Agree, with a correction | R-RUN-01 · P1 | The source shows a backticked current blocker loses its pause; "did not demonstrate a missed current pause" is true of what was observed but understates the risk. The charter's formatting is a cause |
| #02 D39 TEMP and profile writes | P1 | Agree with modification | R-GOV-01 · P2 | Access is largely modelled and documented (D40; `architecture.md` §4; `governance.md` §2.3–2.4). The missing part is detection. No incident observed; overwrites are refused |
| #03 traverse ACEs | P1 | Agree, lower priority | R-GOV-06 · P3 | Known and accepted (D120); only accumulation needs checking |
| #04 render check | P1 | Agree | R-TST-01 · P1 | Confirmed (`render_sandbox_check.py:95-99`, `:123-124`) |
| #08 accounting investigation | P1 (raised from P2) | **Disagree** with a P1 investigation | R-ACC-01 · P3; R-ACC-02 · P2 | Identified and decided (D144, D149); V4 is a third exact instance. Re-opening it is a decision against D149, not an engineering need. Timeout usage self-heals on continuation (R6). Subagent readers belong to version validation. Its step 5 (Claude's analysis apart from administration) is valid: R-ACC-02 |
| #05 CI-8 Codex file approval | P2 | Agree | R-RUN-03 · P2 | Confirmed classification; needs X2's stderr or an authorised live test before choosing a correlation method. *2026-12-22:* X2's stderr exists on Razer and matches the failed items to the millisecond [PRI-R] |
| #06 X2/N3 warning | P2 | Agree | R-RUN-02 · P2 | Confirmed; group with #01 |
| #09 H5 concurrent attribution | P2 | Agree, as a validation gap | R-VAL-01 · P2 | V4 avoided it deliberately; test with snapshots, keep "unknown" when evidence is lacking |
| #10 K1/CI-5 provenance | P2 | Agree with modification | R-DEP-05 · P1; R-VER-02 · P2 | The concrete risk is the package-store difference between the machines; add binary identity to `doctor` and each run; pinning is a separate decision |
| #11 CI-1/CI-2 baselines | P2 | Agree | R-VER-01 · P2 | Define the promotion procedure (section 4.3) before any registry edit |
| #12 CI-3/CI-4 MSYS, `py` alias | P2 | Agree, lower priority | R-GOV-04 · P3 | Documentation of the Environment notes; behaviour provider-native and compensated |
| #13 exit 10 | P2 | Agree | R-RUN-04 · P2 | Keep the exit semantics; categorise reasons; investigate the recurring interpreter warning |
| #22 notification 0, result 10 | P2 | **Disagree** that it needs a product change | R-RUN-05 · P3 | Designed (D141); the skill instructs on it; V4 handled it. A Monitor requirement |
| #23 links after delivery | P2 | Agree, as workflow | R-OPS-01 · P3 | A delivery checklist, not xagent |
| #07 CI-6 network | P3 | Agree | R-GOV-05 · P3 | V4 is the first live evidence for D89 on Neon's terminal. *2026-12-22:* CI-6's client was PowerShell/.NET, not pip (section 4.5, G-f) |
| #15 idle time | P3 | Agree, with a correction | R-RUN-06 · P3 | Not a hypothesis: the scope is source-confirmed (R7). Monitor: derive active time from event times |
| #16 K2 machine-specific charter | P3 | Agree | R-GOV-03 · P3 | Options in section 7.3 [DEC] |
| #17 process-name checks | P3 | Agree with modification | R-OPS-02 · P3 | It is README §12 step 1, not code. The real conflict is an active xagent run, identified by a run folder without a result (`concurrency.py`), not by `xagent list` (which shows finished runs) |
| #18 G6 later-turn retrieval | P3 | Agree | R-VAL-01 | Record only; test resumption after a notification in Manual mode in the Razer regression |
| #20 `codex sandbox` probe | P3 | Agree | R-DOC-01 · P3 | Cross-reference the probe in `codex.md` |
| #21 test hygiene | P3 | Agree | R-TST-02 · P3 | — |
| #24 brief generation | P3 | Agree, extended | R-OPS-01 · P3 | Add the generator check that cannot fail, and the brief inconsistencies |

### 5.4 What the consultation overlooked

1. The pause-loss consequence of backticked tags, and the charter's formatting as a cause (R-RUN-01).
2. The Main PC's complete `codex-lab` implementation and runbook (R-DEP-04).
3. `doctor codex` verifies none of the dedicated settings, and the two entry points read the file with
   different strictness (R-DEP-03).
4. The package-store layout differs between the machines; the installer's `PATH` rewrite is documented
   only outside the repository (R-DEP-05).
5. The installer failure window is confirmed, and the `except` branch also deletes the staged copy
   (R-INS-01).
6. The unequal governance of the Claude analyst (R-GOV-02).
7. Claude's threshold figure is dominated by cache creation (R-ACC-02).
8. Timeout usage self-heals on continuation (R6).
9. The review folder sat untracked inside the working tree: one broad `git add` would have staged it
   (R-REPO-01).
10. The quality of the V4 workflow tooling (R-OPS-01).

**Answers to the consultation's V4 questions.** *What belongs where:* xagent: tag parsing, warning text,
out-of-scope write detection, `doctor` checks, binary identity. The skill: the peer-analyst pattern and the
Environment notes. A future Monitor: exit and notification display, active versus elapsed time,
reconciliation rules. A delivery checklist: link checks on the staged layout, brief manifests, hash file
format. No V4 item justifies a product change except R-RUN-01, R-RUN-02 and R-GOV-01. *Does #08 warrant a
P1 investigation?* No. *Deployment P0s against a fresh installation:* none can close without a
fresh-profile rehearsal; Razer proves feasibility only.

## 6. Engineering register

### 6.1 Criteria

| Priority | Criterion |
|---|---|
| P0 | Without it the repository cannot reproduce a working deployment on a new machine, or it can silently cause a wrong governance or safety outcome. Before the next new-machine deployment |
| P1 | Can produce a wrong coordination decision or false test assurance, or a deployment step with unapproved side effects; the workaround depends on what the operator knows. In the next maintenance cycle, before new features |
| P2 | Reliability, observability or maintenance cost; failure is visible or bounded. Within the cycle |
| P3 | Documentation, hygiene, monitoring, or validation on demonstrated need |

Two further ratings: **deployment readiness** (Blocker: a fresh deployment cannot complete from the
repository; Degrades: completes with avoidable risk or manual discovery) and **runtime severity** (High: a
wrong decision is possible with a weak signal; Medium: a signal is missing or wrong but the evidence exists
elsewhere; Low).

*2026-12-24 (D191):* the priorities in this register keep these criteria. New findings are graded by the owner's
scale in [architecture.md](../architecture.md), section 1, which also says what the backlog is.

### 6.2 Summary register

| ID | Title | Class | Priority | Deploy | Runtime | Status (2026-12-21) | Status from 2026-12-22 (D167); later updates carry their own date |
|---|---|---|---|---|---|---|---|
| R-DEP-01 | Python 3.13 cannot be bootstrapped from the repository | Deployment prerequisite gap | **P0** | Blocker | — | Open | Open. The default `py` on Razer is still 3.14.3; the regression used `py -3.13` throughout *2026-12-23 (D178): 3.13 stays for 0.12.0; the guide is stage 6 of D180* *2026-12-25 (D214): the README and the [deployment guide](../deployment.md) say how to get and check Python 3.13. Open until the rehearsal ([test plan](../test-plan.md), T7)* *2026-12-26 (D220): partly shown. On Razer the published instructions led a fresh session to 3.13 beside a default of 3.14.3. Getting 3.13 on a computer without it was not rehearsed and stays open with UD-10; whether that rest is still P0 is the owner's decision* *2026-12-26 (D223, D224), reassessed under D191: the deficiency is remedied, since the instructions exist and worked on Razer. The rest is a gap in live verification, not a known defect: installing 3.13 where it is absent was not tried in this validation. **Closed for 0.12.0 as an accepted limitation;** the grade P0 of 2026-12-21 stays as history* |
| R-DEP-02 | No first-install governance procedure | Deployment gap / documentation | **P0** | Blocker | — | Open | Open. On Razer a refusal for a missing source was not observed; fail-closed rests on the source *2026-12-23 (D179): a general `CLAUDE.md` template joins the guide; stage 6 of D180* *2026-12-25 (D206, D214): the framework needs no file of the user's; the README and the deployment guide describe the first review, and two templates are optional. Open until T7 and T8* *2026-12-26 (D220): **resolved.** Adoption without personal files, the refusal without a review and renewed reviews were seen live on Razer. The explanation was incomplete: R-GOV-12* |
| R-DEP-03 | Dedicated `.codex-cli`: no template, no verification | Deployment gap + diagnostic deficiency | **P0** | Blocker | Medium | Open | Open. Razer's three keys dated (20:13:27), unchanged since *2026-12-23 (D179): a documented settings example; stage 5 of D180; UD-5 open* *2026-12-24 (D200, D201): implemented in the candidate: the standard configuration, the set-up, the checks before a run and in `doctor`. Offline only; open until the live checks ([test plan](../test-plan.md), T6 and T7)* *2026-12-26 (D220): Razer's part is done: `doctor`, the untouched `config.toml`, the MXC request and the confined runs passed. Open: `doctor` on the Main PC, and the making of a missing environment (UD-10)* *2026-12-26 (D223, D224), reassessed under D191: the deficiency is remedied: standard configuration, set-up and `doctor`, which passed on both computers and both layouts. The rest is a gap in live verification: making a missing environment on a real computer is tested offline only. **Closed for 0.12.0 as an accepted limitation;** the grade P0 stays as history* |
| R-DEP-04 | `codex-lab` outside the repository; xagent points to it | Deployment gap / architectural | **P0** | Blocker | Low | Open | Open *2026-12-23 (D177): the Main PC launcher is the starting point and the name stays; stage 4 of D180* *2026-12-24 (D194): source, build script and README are in `tools/codex-lab/`, tested offline. Open until the live validation on Razer and the Main PC; a first sign-in stays unverified until UD-10 is decided ([test plan](../test-plan.md), T6; D195)* *2026-12-26 (D220): Razer's part is done: built by the published command and checked in use. The background server is inconclusive, which the owner accepts. Open: the Main PC, and a first sign-in (UD-10)* *2026-12-26 (D223, D224), reassessed under D191: the deficiency is remedied: the launcher is in the repository, was built and used on Razer, and was found current and working on the Main PC. The rest is a gap in live verification: a first sign-in was not part of this validation (the Main PC's dates from 2026-12-17, before the candidate). **Closed for 0.12.0 as an accepted limitation;** the grade P0 stays as history* |
| R-RUN-01 | Backticked requirement tags lose their meaning, including the pause | Confirmed defect | **P1** | — | High | **Corrected in the 0.11.4 candidate** (D162); released and installed on the Main PC (D166) | **Resolved:** released (D166); verified live on Razer, both providers: a backticked current blocker gave exit 11 (D167) *2026-12-26 (D220): two more current blockers gave exit 11 on Razer, one per provider* |
| R-TST-01 | Live render check passes without its reference data | Confirmed defect (test) | **P1** | — | (release integrity) | **Corrected in the 0.11.4 candidate** (D164); released in 0.11.4 (D166); Razer regression pending | **Resolved:** passed live on Razer with the Monitor case skipped, as on the Main PC with it run. The hard-coded Codex path stays with R-DEP-05 *2026-12-24 (D201): removed; the check has not been run live since* *2026-12-24 (D204): the optional Monitor case is retired; the five mandatory cases and every rule against a false pass stay* *2026-12-26 (D220): run live again on Razer with 0.12.0: five of five passed* |
| R-DEP-05 | Codex install side effects and package-store layout undocumented | Deployment gap / governance | **P1** | Degrades | Low | Open | Open. On Razer the render check's path worked through the junction into the desktop app's store *2026-12-23 (D176): now also covers the store that owns the Codex program (from R-VER-02); stages 5 and 6 of D180* *2026-12-24 (D201): `doctor` and the set-up name the program and its store, and the fixed path is gone; offline only. The installation guidance is stage 6* *2026-12-25 (D214): the guidance on installing and updating the CLI is in the deployment guide. Open until the live checks (T6)* *2026-12-26 (D220): the set-up and `doctor` name Razer's program and store correctly, and the render check ran without a fixed path. Open: `doctor` on the Main PC, whose layout differs. The effect of OpenAI's installer on `PATH` was not seen* *2026-12-26 (D224): `doctor` on the Main PC names the program and its store in `.codex-cli` correctly, so both layouts are shown. The effect of OpenAI's installer on `PATH` was not part of this validation; it was seen on the Main PC on 2026-12-17 (section 4.1). The deployment guide said that the installer adds its folder, but not that it rewrote the whole value.* *Later that day (D225): **resolved.** The guide now describes that as one observation* |
| R-RUN-02 | "No requirement" warning when only future requirements exist | Confirmed defect (wording) | P2 | — | Medium | **Corrected in the 0.11.4 candidate** (D163); released and installed on the Main PC (D166) | Released (D166); verified offline on both machines. The live condition did not occur; accepting the offline coverage or planning a live observation is the user's decision. *2026-12-23 (D170): closed by the owner's acceptance of the offline verification; not live-verified, the live condition still unobserved*. *2026-12-23 (D172): B4 C1 showed one other branch live (denied actions, a reply without a Requirements section); the future-only branch is still unobserved* |
| R-RUN-03 | A refused Codex file change looks like `change_failed` | Provider-native + diagnostic | P2 | — | Medium | Open | Open. X2's stderr exists on Razer (no longer a prerequisite to obtain). *2026-12-23 (D172): reproduced live in B4 C1 (Codex 0.178.0); corrected offline in the 0.12.0 candidate (uncommitted): one confirmed refusal at run level, per-file `change_failed` kept; not installed, not re-run live* *Committed in `5a06856` (2026-12-23)* *2026-12-26 (D220): not exercised on Razer, where the refused writes were shell commands; still not seen live after the correction* |
| R-RUN-04 | Exit 10 routine; reasons not categorised; recurring interpreter warning unexplained | Observability / suspected defect | P2 | — | Low | Open | Open. Supported for V3 by primary evidence; did not occur in the regression *2026-12-26 (D220): 4 of 9 runs on Razer ended with 10: twice only for the agent's own remark, once for a false positive (R-RUN-15), once for a real refusal* |
| R-GOV-01 | Writes outside the approved roots are not reported | Governance / observability | P2 | — | Medium | Open | Open. *2026-12-23 (D172): observed live in B4 N1 (agy 1.6.3 created a file outside; xagent was silent); corrected offline in the 0.12.0 candidate (uncommitted) as UD-6 decided: `out_of_scope_write`, a warning, exit 10; not installed, not re-run live* *Committed in `5a06856` (2026-12-23); file copies: R-GOV-07, maintainer review* *Copies and moves corrected offline (2026-12-23, D184)* |
| R-GOV-02 | Claude analyst outside xagent's controls in peer assignments | Governance | P2 | — | Medium | Open | Open |
| R-VER-01 | Registry baselines lag installed CLIs; no promotion procedure | Validation gap | P2 | Degrades | Low | Open | Open. The regression adds evidence for 0.179.0 and 1.6.1; agy check 4 was exercised on Razer (N4); no promotion *2026-12-23 (D176): superseded by D168; closes with the 0.12.0 release* *2026-12-26 (D220): Codex 0.179.0 and agy 1.6.4 worked on Razer without a registry change* *2026-12-26 (D224): Codex 0.178.0 and agy 1.6.4 are compatible on the Main PC; still closes with the release* *Later that day (D225): **resolved,** before the release. What replaced the version list is implemented and validated on both computers* |
| R-VER-02 | No binary identity check or record | Observability | P2 | — | Low | Open | Open *2026-12-23 (D176): **resolved** in the 0.12.0 candidate for identity and attribution; the owning store moves to R-DEP-05* *2026-12-26 (D220): seen live: agy's change to 1.6.4 was recognised by its hash* |
| R-INS-01 | Installer update can leave no installed skill | Confirmed defect | P2 | Degrades | — | Open; the 0.11.4 update worked around it with a verified backup (D166) | Open. Razer's update also used a verified backup first *2026-12-23: stage 3 of D180* *2026-12-24 (D197): corrected in the 0.12.0 candidate, tested offline only* *2026-12-26 (D220): Razer had a first installation only; open until the update on the Main PC* *2026-12-26 (D224): **resolved.** The corrected installer updated the Main PC from 0.11.4 to 0.12.0. The rollback after a failure is tested offline only; no failure occurred* |
| R-ACC-02 | Claude cache creation and coordination overhead: no convention | Accounting design | P2 | — | Low | Open (user decision) | Open (user decision) *2026-12-26 (D220): the coordinator's usage on Razer is recorded per phase; the decision (UD-8) is open* |
| R-VAL-01 | Safety paths untested on Razer | Validation coverage gap | P2 | — | — | Open | Partly addressed: the requirement channel ran end to end on Razer, once per provider; the other paths remain *2026-12-23: the next regression is stage 8 of D180* *2026-12-26 (D220): now live on Razer: refusal without a review, governance change, a write outside, a write in a read-only run, an approval step. Open: Gemini's read-only enforcement, soft denial, timeout, retry, usage thresholds, background runs, additional directories, Restricted Mode, rendering in a run* *2026-12-26 (D226): stays in the backlog as the list of paths not yet seen live on Razer; no known defect, and it does not block 0.12.0* |
| R-ACC-01 | Known accounting exclusions not discoverable | Documentation | P3 | — | Low | Open (D144, D149 stand) | Open. X4's and X5's usage unavailable, not zero; X5 estimated from its cache diagnostics |
| R-ACC-03 | No mid-run usage reading; ad hoc tooling duplicates the readers | Operational | P3 | — | — | Deferred to the Monitor | Deferred *2026-12-24 (D204): a live display is the Monitor's matter; a read-only usage command stays an idea for the backlog* |
| R-RUN-05 | Background process exit versus result exit (display) | By design → Monitor requirement | P3 | — | — | Monitor | Monitor *2026-12-24 (D204): outside the infrastructure programme* |
| R-RUN-06 | Elapsed time includes idle time (display) | By design → Monitor requirement | P3 | — | — | Monitor | Monitor. Supported for V3 by primary evidence *2026-12-24 (D204): outside the infrastructure programme* |
| R-GOV-03 | Charter contains a machine-specific rule | Governance / architectural | P3 | Degrades | — | Open (UD-12) | Open (UD-12) *2026-12-25 (D206): **resolved** in the 0.12.0 candidate* |
| R-GOV-04 | Sandbox tool availability not in the Environment notes | Documentation | P3 | — | Low | Open | Open. Supported by primary evidence (MSYS, `py` alias) |
| R-GOV-05 | Neon terminal network: documentation not updated; TLS failure unexplained | Provider-native / validation gap | P3 | — | Low | Open | Open. Corrected: the failing client was PowerShell/.NET, not pip *2026-12-23: the documentation is up to date, the registry note included; the cause of the TLS failure is still not known* |
| R-GOV-06 | agy traverse-only ACL entries: accumulation unknown | Provider-native | P3 | — | — | Accepted (D120); check open | Accepted (D120); three entries on Razer from V2 and V3; accumulation still unknown |
| R-TST-02 | Symlink skip, ResourceWarning, test bytecode | Test hygiene | P3 | — | — | Open | Open. Corrected: the bytecode came from the agents' own test runs, not the offline suite *2026-12-23 (maintainer review, 6.2): the warning comes from one test that leaves a pipe open; the skipped test is accepted* *2026-12-23, corrective batch: **corrected**; the warning is gone. Two helpers of the later 0.12.0 tests also left bytecode in the source folders; corrected too* |
| R-OPS-01 | Delivery and brief workflow defects | Workflow | P3 | — | — | Open | Open. The V3 hash list on Razer also starts with a byte-order mark |
| R-OPS-02 | The update procedure's process check is too broad | Documentation | P3 | — | — | Open | Open *2026-12-25 (D214): **resolved**: the procedure with that check is retired; the deployment guide asks only that no agent is working* |
| R-DOC-01 | Stale or inconsistent documentation | Documentation | P3 | — | — | Open | Partly resolved (D167): the README's decision range and report indexes, and the numbering of `pilot-closure.md` §5. Open: `install.py:5` and `codex.md`, which a documentation-only change cannot touch *2026-12-23: extended by the maintainer review, 7.3; partly corrected the same day, the rest follows the corrective batch* *2026-12-23, after the corrective batch: **corrected**, `install.py:5` and `codex.md` included; README's own updates follow at the release* *2026-12-25 (D214): the README describes 0.12.0, and its part about 0.11.4 is retired; **resolved*** |
| R-REPO-01 | Untracked private review folder inside the working tree | Operational risk | P3 | — | — | **Resolved** by the consolidation (D165) | Resolved (D165) |

P0 4 · P1 3 · P2 10 · P3 13: thirty findings. 27 relate to consultation items (some merged, some in
part); R-GOV-02, R-ACC-03 and R-REPO-01 have no counterpart; R-INS-01 and R-ACC-02 materially extend one.

*2026-12-23:* findings made after this register are in the [maintainer review](2026-12-23-infrastructure-maintainer-review.md),
section 9.

### 6.3 Detailed entries

**R-DEP-01 · Python 3.13 cannot be bootstrapped from the repository** (P0 · Blocker).
Evidence: Razer had only 3.14.3; the documented command failed until 3.13.17 was added beside it [REP-R].
Source: `skill/SKILL.md:4`, `:87`, `:155`; `skill/reference/adapter.md:3`; README §12; D09. Consequence: a
new operator meets "no suitable runtime" with no guidance; changing the interpreter is not a local fix,
because the permission rule (G6) names `py -3.13`. Root cause: the exact interpreter is part of the
runtime contract by design; the first-install guide was never written. Confidence: high for the gap;
Install Manager behaviour unverified. Remedy [REC]: a "Python" section in a Windows first-install guide
(identify the launcher: classic `py -0p` or the Install Manager's list command; check
`py -3.13 -c "import sys; print(sys.executable)"`; installation branches; preserve other runtimes and the
default; no global packages). Alternatives: move the pin to 3.14 (needs the full suite and live checks
under 3.14 and a permission-rule change on both machines; defer); a `.cmd` shim (rejected: quoting, D02,
and the exact rule). Acceptance: on a disposable profile, the four starting states end with the check
printing a standalone 3.13 path, and the default `py` is unchanged. Decision: keep `py -3.13` exact
(UD-3).

**R-DEP-02 · No first-install governance procedure** (P0 · Blocker). Evidence: Razer, user-supplied file,
`no_baseline` → review → accept → `consistent`; a missing source blocked acceptance [REP-R]
(*corrected 2026-12-22:* not observed on Razer, where `CLAUDE.md` predated the installation; the
fail-closed behaviour rests on the source [PRI-R; Razer record section 12.6, no. 6]). Source:
`policy.json:4-8`; `policy.py:210-213`, `:247-257`; `SKILL.md:284-302`; README §12 step 4. Consequence:
exit 12 with no documented path; risk of a placeholder policy "reviewed" vacuously. Remedy [REC]: a
"Governance" section: the user writes or confirms the policy and its imports; install; `policy status`;
Claude reviews per SKILL.md §6; the user runs `policy accept --review-note`; verify `consistent`; state that
a placeholder is not acceptable; add only the missing policy-state unit tests. Alternatives: a neutral
example `CLAUDE.md` (not recommended: the user owns policy content); a size heuristic (arbitrary).
Acceptance: a rehearsal reaches `consistent` only after a real review; no test writes a baseline in the
real home. Decision: UD-4.
*2026-12-23 (D179):* the owner chose a general, editable template beside the guide. It must plainly
require personal review and completion, and the first review and acceptance stay as described here.

**R-DEP-03 · Dedicated `.codex-cli`: no template, no verification** (P0 · Blocker · Medium). Evidence:
on Razer the dedicated home was signed out while the default one was signed in; configuration and
sign-in were done by hand [REP-R]; the launcher README lists the keys and notes that unknown keys are
ignored [OBS-M]. Source: `agents.json:67-69`; `codex.py:128`, `:146-163`, `:361-386`. Consequence: a fresh
machine cannot reproduce the tested set-up; a home without MXC would run under the default sandbox,
undetected [INF]; the launcher and xagent may disagree about one file. Root cause: the contract was set
by hand in Stages 2–3 (D73, D74) and never versioned. Confidence: high for the absence; medium for the
strict-config and default-sandbox effects (untested). Remedy [REC]: (1) a version-labelled
`examples/codex-cli/config.toml`; (2) a guide procedure (create with approval if absent; otherwise compare
the three keys read-only and propose a minimal edit that keeps trust sections and comments); (3) extend the
driver's health check to read `CODEX_HOME/config.toml` with `tomllib` (never `auth.json` or `secrets/`),
report the three keys and the resolved home, fail on missing MXC or keyring and warn on the update check;
(4) binary identity (R-VER-02). Alternative: a per-run `-c windows.sandbox="mxc"` as defence in depth (does
not cover human sessions) [DEC]. Risk: key names change across versions, so tie the example and the check
to `validated_cli_versions`. Acceptance: offline fixtures (missing file, missing key, wrong value, unknown
key, valid with trust entries); a live `doctor codex` on the Main PC shows the three keys; default home
unchanged; signed-out dedicated beside signed-in default reports `not_signed_in`. Decision: UD-5.
*2026-12-24 (D200, D201):* implemented, with four differences from the remedy above. The set-up makes a missing
folder or `config.toml` itself; an existing file is only reported on. The update check is not looked at. A file
that does not name MXC does not fail, because each run asks for MXC itself; a missing or unusable file stops a
delegation. The example is not tied to `validated_cli_versions`, which no longer decide anything (D176): it names
the version it was tested with, and Codex itself says whether it can load a file. The offline part of the
acceptance is done; the live part is in the [test plan](../test-plan.md), T6.

**R-DEP-04 · `codex-lab` outside the repository; xagent points to it** (P0 · Blocker · Low). Evidence: the
Main PC launcher folder (template, build script, deployment record, README) [OBS-M]; Razer's C#
launcher with 9/9, 9/9 and 8/8 argument tests, TUI and Ctrl+C untested [REP-R]. Source: `codex.py:158`,
`:161`; `skill/reference/agents/codex.md:12`, `:17`; no launcher file in `git ls-files`. Consequence: on a
new machine the documented "not signed in" recovery cannot be followed, and the Main PC launcher cannot be
rebuilt from Git. Root cause: built as Main PC tooling before D69's deployment requirement. Remedy [REC]:
version the Main PC implementation under `tools/codex-lab/` (no account paths; interpreter from the target
machine; no generated executables or deployment records in Git); change the remediation text to the guide
and a launcher-independent one-off sign-in; keep xagent independent of the launcher (D73). Alternatives:
adopt Razer's C# launcher once its source is transferred, or C# compiled with the in-box .NET Framework
compiler; both avoid pip's internal `distlib` but add a compiler dependency [DEC]. Acceptance: clean
build in a disposable profile; argument matrix in three shells; TUI and Ctrl+C by hand; `doctor codex` OK
with the launcher absent; removal without touching the shared home or credentials. Decision: UD-2.
*2026-12-23 (D177):* the Main PC implementation and the name `codex-lab` stay. The launcher is the
standard procedure for the first sign-in, so the launcher-independent sign-in proposed above is not
adopted, nor is a second implementation. xagent keeps starting Codex without the launcher (D73).
*2026-12-24 (D194):* implemented in `tools/codex-lab/`. Of the acceptance above, a build from a clean copy of
the sources, the argument matrix in three shells and Ctrl+C are done offline, with a stand-in for Codex. The
rest needs the real CLI or another computer and is listed in the [test plan](../test-plan.md), T6 (D195).

**R-DEP-05 · Codex install side effects and package-store layout undocumented** (P1 · Degrades · Low).
Evidence: the Main PC junction chain into the dedicated store, no default store, `codex` not on `PATH`
[OBS-M]; the launcher README's record of the `PATH` rewrite; Razer's default-store layout [REP-R].
Consequence: an operator following the vendor's instructions makes an unapproved persistent environment
change; on a Razer-style layout, binary updates through the default environment reach xagent [INF].
Confidence: medium (the Razer layout is second-hand; the installer mechanism inferred). Remedy [REC]: a
"Codex CLI" guide section (snapshot `PATH` value and type; install so the package lands in the dedicated
store, verified on a disposable profile; restore `PATH`; record the resolved path and version); `doctor`
reports the owning store. Alternative: accept either layout and only report it (adequate for Razer's
role). The live render check's fixed Codex path belongs here too. Decision: whether Razer keeps its
layout.
*2026-12-23 (D180):* stage 5 identifies the Codex program in use and its owning store, adds the matching
`doctor` and environment diagnostics, and takes the fixed path out of the live render check, using the
existing trusted configuration. Stage 6 documents the installation and its known side effects, `PATH`,
the difference between where the program is stored and the dedicated CLI configuration home, and the
relevant layout differences between the Main PC and Razer in a portable form. The storage layout need not
be identical on every machine; the dedicated `.codex-cli` stays an architectural requirement. UD-5 decides
how strict the checks are.
*2026-12-24 (D201):* the technical part is implemented, offline only. Both known layouts are accepted and named;
a store that cannot be identified is reported as that. The guidance follows in stage 6.

**R-RUN-01 · Backticked requirement tags** (P1 · High) — **corrected in the 0.11.4 candidate (D162)**.
Evidence: N5 [REP-R]; the V4 briefs' workaround [OBS-R]. Source and consequence: section 4.4, R1.
Example: Neon writes `` - `[blocking, current]` the source PDF is unreadable `` and xagent returned 10, so
Claude read "limitations" instead of "needs input". The review recommended accepting one matched backtick
wrapper and leaving the charter unchanged (a charter edit forces a governance re-review on every machine;
reconsider with R-GOV-03), and rejected stripping all inline markup. The candidate accepts one pair of
single backticks around exactly the bracketed tag; the charter is unchanged. *2026-12-22:* released in
0.11.4 (D166) and verified live on Razer for both providers: a backticked `[blocking, current]` was
recorded blocking and current (exit 11), a backticked `[blocking, future]` blocking and future (exit 0)
([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), section 7). **Resolved** (D167).

**R-TST-01 · The live render check's false pass** (P1) — **corrected in the 0.11.4 candidate (D164)**.
Evidence: V0 Case 2 [REP-R]; source in section 4.4, R8. The review recommended requiring `ok`, a non-empty
expected set and a full match, a small tracked fixture, an explicit skip for the optional case, and the
Codex path from the registry. The candidate does all but the last (left with R-DEP-05); it was validated
live on the Main PC ([report](../test-reports/2026-12-21-xagent-0.11.4-render-check.md)). *2026-12-22:* on
Razer, without `pilot/`, the check passed with the five mandatory cases and the Monitor case reported as
skipped ([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), section 6). **Resolved**
(D167); the Codex path stays with R-DEP-05. *2026-12-24 (D201):* that path now comes from the registry, through
the same code as a run.

**R-RUN-02 · The denial warning's text** (P2 · Medium) — **corrected in the 0.11.4 candidate (D163)**.
The review recommended naming the count of future items and saying none is current, and rejected
suppressing the warning (a current need may be mis-tagged as future). *2026-12-22:* released in 0.11.4
(D166); its 22 offline tests pass on both machines. The live condition (a permission limitation with no
current requirement) did not occur in Razer's regression and was not manufactured, so the corrected text
has not been observed live. Whether to accept the offline coverage is the user's decision. *2026-12-23 (D170):* the
owner accepted it; R-RUN-02 is closed as verified offline, not live-verified. *2026-12-23 (D172):* in
xagent 0.12.0's B4 C1 (Codex 0.178.0) the corrected warning appeared live in one of its four branches:
permission limitations and a reply with no Requirements section gave "denied or blocked actions were
detected but the reply has no Requirements section, so xagent could read no requirement". The branches
for no reply, only future requirements (the condition of the original finding) and none reported remain
verified offline only. D170 stands.

**R-RUN-03 · A refused Codex file change looks like `change_failed`** (P2 · Medium). Evidence: X2 [REP-R].
Source: `codex_events.py:298-302`; documented in `codex.md`. Consequence: no `permission` limitation, no
`denied_actions` entry, no denial warning; a refusal cannot be told from a broken patch. Root cause: the
provider's event schema. Remedy [REC]: first obtain X2's stderr text or an authorised live reproduction;
if correlation is reliable, classify as `permission`; if not, classify failures whose paths lie outside
writable roots as "possible permission refusal". Alternative: leave it documented. Acceptance: a replayed
mixed stream (ordinary failure, refusal, declined command) classified distinctly. Decision: authorise a
live reproduction or transfer X2's records. *2026-12-22:* the first step is met on Razer: X2's stderr
holds "file change approval is not supported in exec mode", followed by "approval request failed", at
the same milliseconds as the two failed items [PRI-R] (Razer record section 12.6, no. 5). The choice of
remedy, and whether to transfer X2's records, remain the user's. *2026-12-23 (D172):* reproduced live on
the Main PC in B4 C1 (Codex 0.178.0): a file change outside the workspace failed in the stream, and stderr
held the same two lines, naming the run's thread but no file; an ordinary patch failure left no
`file_change` at all, only "apply_patch verification failed" on stderr; a shell write was refused by the
sandbox without an approval request. The owner chose the run-level remedy: when the log line and a failed
file change occur in the same run, one confirmed refusal is reported for the run; each failed change keeps
`change_failed`; no attribution by count, order or timing; the patch failure is a warning. Corrected
offline in the uncommitted 0.12.0 candidate, with a replay of C1; not re-run live.

**R-RUN-04 · Exit 10 routine** (P2 · Low). Evidence: V3 4/4, V4 4/4. Source: `runner.py:339-354`, `:878`.
Consequence: warning fatigue; a Monitor showing uniform 10. Root cause: the exit code combines
agent-reported caveats, xagent detections and environment notes; the interpreter warning's cause is
unknown [SUS]. Remedy [REC]: group `outcome_reasons` by origin (agent, xagent, environment) in the result
and `show`; investigate the warning from recorded stderr; keep the exit semantics. Alternative rejected: a
new exit code (breaks D141 and the coordinator contract).

**R-GOV-01 · Writes outside the approved roots are not reported** (P2 · Medium). Evidence: D40,
`architecture.md` §4 [DOC]; Razer's profile-folder file creation [REP-R]. Source: `runner.py:835-839`; no
target-path check anywhere. Example: Neon writes `notes.md` into `Documents\` and the result does not
mention it. Remedy [REC]: from structured events, add an `out_of_scope_write` limitation and a warning for
any path outside the workspace and additional folders; report TEMP writes as informational; document that
terminal writes cannot be attributed. Alternatives: treat them as needs input, exit 11 (stronger, possibly
noisy) [DEC]; profile snapshots (too costly). Risk: path normalisation (junctions, 8.3 names). Acceptance:
replayed transcripts with inside, outside and TEMP writes. Decision: UD-6. *2026-12-23 (D172):*
observed live in xagent 0.12.0's B4 N1: agy 1.6.3's `write_file` created a new file outside the
workspace (its transcript shows it succeeding), then the overwrite of an existing file there was refused;
xagent reported the refusal (exit 11) and nothing about the creation. The owner approved the warning
(UD-6). Corrected offline in the uncommitted 0.12.0 candidate as recommended, from the agent's own
successful structured modifications, with junctions and 8.3 names resolved; replayed on N1 (exit 11
kept, the creation reported) and on synthetic inside, outside, TEMP, denied and command writes. Terminal
writes remain unattributed. Not re-run live.

**R-GOV-02 · Claude analyst outside xagent's controls** (P2 · Medium). Evidence: V4 [OBS-R]. Source:
`patterns.md:26-33` (two-party only); `neon.md:71`. Consequence: unequal conditions; unreliable comparison
of effort and budget; isolation by instruction only. Remedy [REC]: a "peer analysts" pattern in
`patterns.md`: resources prepared equally before dispatch, written constraints equal to the charter's for
Claude's analyst, usage recorded the same way, remaining asymmetry declared. Alternatives: accept and
declare it; exclude Claude from peer roles when strict comparability matters. Decision: UD-7.

**R-VER-01 · Baselines lag the installed CLIs** (P2 · Degrades · Low). Evidence: README §13; D160 (agy
check 4 open); Razer's checks [REP-R]. Source: `agents.json:39-40`, `:203-204`; `runner.py:357-366`.
Consequence: a version warning on every Neon run hides real version problems. Root cause: D103 deferred
version management. Remedy [REC]: the sequence of section 4.3; promotion by a test report plus a separate
registry commit; record which checks each version passed. Alternative: pin versions on the Main PC [DEC].
Decision: UD-9. *2026-12-22:* agy check 4 was exercised on Razer with 1.6.1 (N4) [PRI-R]. With the
0.11.4 regression, that is evidence for the decision, not a promotion (section 4.3).
*2026-12-23 (D176):* superseded. Since D168 each build is assessed as it is used, and versions are no
longer promoted.

**R-VER-02 · No binary identity check or record** (P2 · Low). Source: `process.py:43-48`; `codex.py:350`.
Consequence: a binary replaced under the same version, or from an unexpected store, goes unnoticed.
Remedy [REC]: `doctor` reports the resolved path, owning store, size, time and optionally SHA-256; each
run records them in `invocation.json`; warn on change. Alternative: signature verification (heavier).
*2026-12-23 (D176):* resolved in the 0.12.0 candidate (D168–D171). The maintainer review, section 5.4,
compares the result with this remedy; the owning store moves to R-DEP-05.

**R-INS-01 · Installer update can leave no installed skill** (P2 · Degrades). Source: `install.py:172-178`
[SRC]. Consequence: a rename failure (antivirus, an open handle) leaves no skill; recovery is a re-run.
Remedy [REC]: rename the old copy to a backup beside the target (not under `skills/`, where it would load
as a second skill), move the staged copy in, delete the backup only on success, restore it on failure.
Acceptance: an injected rename failure leaves the previous version installed and verifiable.
*2026-12-24 (D197):* corrected in the 0.12.0 candidate as proposed here. Reproduced first with the released
0.11.4 and its own installer, in a temporary folder: an open terminal in the skill's folder cost all 44 files, a
refused last rename left no skill. After the same two failures the new installer leaves 0.11.4 byte for byte.
How it works: [architecture.md](../architecture.md), section 12.

**R-ACC-02 · Claude cache creation and coordination overhead** (P2 · Low). Evidence: section 4.6
[OBS-M, re-computed]. Root cause: H3 was defined for external agents; Claude's role was not. Remedy
[REC]: before the Monitor, decide (a) whether cache creation is reported separately and whether it counts
towards thresholds, and (b) overhead as its own budget line. Alternative: keep the V4 convention and
document it. Decision: UD-8.

**R-VAL-01 · Safety paths untested on Razer** (P2): the requirement channel end to end, the usage gates,
assisted retrieval, native subagents on new versions, shared-workspace writes (H5), a command decline on
0.179.0, resumption after a notification under the exact rule (G6). Remedy [REC]: a targeted Razer
regression after the next release (section 8.5). Depends on R-RUN-01 (done in the candidate).
*2026-12-22:* the regression of 0.11.4 ran the requirement channel end to end once per provider
(read-only runs on a small task). The other paths, and the rest of the section 8.5 plan, were not run
([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), section 10). Partly addressed;
open.

**Compact entries (P3):**

| ID | Description and evidence | Remedy [REC] | Decision |
|---|---|---|---|
| R-ACC-01 | Compaction (D144/D149), the lower bound after a final timeout and invisible WebFetch are not discoverable; V4 called the compaction "new" (`runner.py:558-565`, `cache.py:241-278`) | An "accounting exclusions" table in README §7 and SKILL.md; investigate only an unexplained mismatch | Re-opening D149 is the user's call |
| R-ACC-03 | No mid-run usage reading; the V4 tool re-implements the readers and swallows errors | Defer to the Monitor; if needed sooner, a read-only `xagent usage <run>` reusing the readers | — |
| R-RUN-05 | Notification exit 0 versus result 10/11 (D141; `SKILL.md:125-129`) | The Monitor shows the result's `exit_code` and `process_exit` separately | — |
| R-RUN-06 | `agent_s` for continuations is the conversation's elapsed time (`runner.py:889`) | The Monitor derives active time from event times | — |
| R-GOV-03 | The ArcGIS rule in the shipped charter (`charter.md:22`) | Keep the union charter for now; revisit with a third machine (section 7.3) | UD-12 |
| R-GOV-04 | Git Bash, MSYS and the `py` alias fail in both sandboxes; not in the Environment notes (`drivers/agy.py:336-378`) | One line per driver, with a unit test of the text | — |
| R-GOV-05 | D89's Neon terminal network still "to be confirmed live" (`architecture.md` §4; `agents.json:61`); earlier TLS and DNS failures unexplained. *2026-12-22:* the Razer TLS failure was PowerShell's `Invoke-WebRequest` (.NET), not pip; `architecture.md` §4 now records the Razer evidence; the registry note is unchanged (package file) | Record V4 as live evidence; a matched test only on recurrence | — |
| R-GOV-06 | agy traverse ACL entries recur (D120) | Check accumulation in the next disposable test (snapshot before, after a repeat, after cleanup) | — |
| R-TST-02 | Symlink skip; ResourceWarning; ignored bytecode in a test workspace. *2026-12-22:* on Razer the bytecode came from the agents' own test runs in the V3 projects, not from the offline suite (Razer record section 12.6) | Track skips and warnings separately in reports | — |
| R-OPS-01 | Links broke after freezing; "2000 px" and bare `python` in briefs; a generator check that cannot fail; a hash file with BOM and CRLF; silent exceptions in the usage tool | A delivery checklist in the skill's patterns or brief template: link check on the staged layout before freezing, briefs from a checked manifest, UTF-8 without BOM and LF for hash files | — |
| R-OPS-02 | README §12 step 1 "no agy or Codex CLI process" also matches the Desktop app and daemon | Check for active xagent runs (folders without a result); name the Desktop processes as not relevant | — |
| R-DOC-01 | README "D01–D153" (lines 79, 334); `pilot-closure.md` §5 numbering; `install.py:5` "Phase 5 only" (G7); `codex.md` lacks the `-P dcggnet` probe | Fix in the documentation commit of the next release | Deferred by the user (D166). *2026-12-22 (D167):* the README range and indexes and the `pilot-closure.md` numbering are fixed; `install.py:5` and `codex.md` remain, for a change that may touch `tools/` and the package. Open |
| R-REPO-01 | The private review folder inside the working tree | Move it out of the repository | **Resolved** (UD-11, D165) |

### 6.4 Common changes

| Group | Resolves | Note |
|---|---|---|
| G-Signals (one release) | R-RUN-01, R-RUN-02, R-TST-01, part of R-DOC-01 | Offline only. **Done as the 0.11.4 candidate, except R-DOC-01**; released and installed on the Main PC (D166). *2026-12-22:* installed and regression-tested on Razer; R-DOC-01 partly (D167) |
| G-Deploy (guide, examples, launcher source) | R-DEP-01 to R-DEP-05, R-INS-01, R-OPS-02 | Mostly documentation and tools |
| G-Doctor (driver health) | R-DEP-03 (verification), R-VER-02 | One change to the Codex health check, with agy parity for identity |
| G-Observe | R-GOV-01, R-RUN-03, R-RUN-04, R-GOV-04 | Result-schema additions; shared replay fixtures |
| G-Versions | R-VER-01 | Live checks; a separate registry commit |
| G-Validate | R-VAL-01, R-GOV-06 | The Razer regression. *2026-12-22:* the 0.11.4 regression covered part of R-VAL-01; R-GOV-06's ACL snapshots were not taken (D167) |
| Monitor prerequisites | R-ACC-02, R-RUN-05, R-RUN-06, R-ACC-03 | Decisions and documentation only now |

## 7. Architectural recommendations [REC]

### 7.1 Where each change belongs

| Layer | Belongs here | Not here |
|---|---|---|
| Documentation (a Windows first-install guide, README §12) | Prerequisites, order, approvals, recovery | Machine values |
| Examples (`examples/codex-cli/config.toml`) | Version-labelled settings with comments | Credentials, trust entries |
| Operator tools (`tools/codex-lab/`) | Launcher source, build script, its README | Built executables, deployment records |
| Installer (`tools/install.py`) | Skill files, a safe replace | Prerequisite set-up, edits to user configuration |
| Runtime (`xagent doctor`, drivers) | Read-only verification of settings and binary identity; out-of-scope write reports; tag parsing | Set-up actions |
| Skill (SKILL.md, patterns, charter) | The peer-analyst pattern, the Environment notes | Machine-specific facts, in the long term |
| Tests | Offline fixtures for each change; live checks that fail safely | Untracked evidence as a precondition |
| Monitor (future) | Display and reconciliation rules | Policy decisions |

### 7.2 The established objectives

All remain sound; the refinements are to their implementation:
- *xagent invokes the trusted Codex executable directly:* keep it, and let "trusted" mean *verified*
  (resolved path, owning store, optionally a hash; R-VER-02), not "exists at a fixed path".
- *The launcher and xagent share one configuration and sign-in:* keep it; they validate the shared file
  differently (`--strict-config`). Either the launcher adds it, or the guide says why not [DEC; low stakes].
- *Equivalent governance for providers:* extend it explicitly to Claude's own analyst role (R-GOV-02), or
  record the exception.
- *Razer remains an independent validation environment:* keep it. Its layout will legitimately differ;
  `doctor` should report the layout rather than require one.

### 7.3 Machine-specific governance (R-GOV-03)

| Option | Description | Pros | Cons |
|---|---|---|---|
| 1. Union charter (status quo) | One charter with every machine's protections | Simple; stricter is safe | Grows with machines; each edit forces a re-review everywhere |
| 2. Common charter plus a local addendum | A machine-local addendum in the xagent home, included in the policy hash | Portable skill; local rules stay local | A new mechanism; the addendum outside Git |
| 3. Derived from the global `CLAUDE.md` | Agents receive the relevant parts of the user's policy | No duplication | Exposes personal policy text to providers; hard to scope |

Recommended: option 1 for this cycle; revisit option 2 if a third machine brings different protected
installations.

*2026-12-25 (D206):* the owner decided on a portable product, which none of the three options gives by itself. The
charter is the same for every user and contains no personal rule. What protects one user's computer belongs to that
user's own rules. *The same day (D208):* rules for every agent have a file of their own, the user's shared rules. It is
close to option 2: local, outside Git and part of the reviewed baseline. It lies in the Claude configuration folder
instead, where Claude Code reads it too.

## 8. Proposed development programme [REC; awaiting the user]

*2026-12-23 (D180):* for 0.12.0 the owner's nine stages replace the order proposed here; the status
column shows how the two correspond. Part 1 of 0.12.0, the compatibility check at each launch, was
developed first, on the owner's design decisions (D168). It took up most of the general version
management (D103) that the scope below leaves out.

Conventions: one topic per branch; the offline suite on every commit; a deployment record committed
apart from the source change; decisions from D162 on; annotated release tags; push only on approval.
The cycle is called **M1**, to avoid confusion with the historical "Phase 5" wording in `install.py`.

**In scope:** G-Signals, G-Deploy, G-Doctor, G-Observe, G-Versions, the documentation fixes, the
fresh-profile rehearsal and the Razer regression. **Out of scope:** the Monitor, the charter split,
mid-run usage readings, general version management (D103), G2 and O-1 (D160).

| Phase | Content | Version | Testing | Closure | Status |
|---|---|---|---|---|---|
| M1-0 Decisions | Section 10; relocate the review folder (R-REPO-01) | — | — | Decisions recorded | UD-11 settled (D165); others open *2026-12-23: also settled: UD-1 to UD-4, UD-6 and UD-9, the last except for Razer's layout (D172, D176–D180)* |
| M1-A Signal and test correctness | R-RUN-01, R-RUN-02, R-TST-01, R-DOC-01 | 0.11.4 | Offline suite and new tests; the live render check once on the Main PC | New tests and the full suite pass; installed on the Main PC and verified by fingerprint; `policy status` `consistent` with the charter unchanged | **Candidate committed** without R-DOC-01 (D162–D164); live render check done. **Released and installed on the Main PC** (D166): fingerprint verified, `policy status` consistent, charter unchanged. R-DOC-01 deferred by the user. *2026-12-22:* regression-tested on Razer; R-DOC-01 partly resolved (D167) |
| M1-B Deployment contract | Guide; `examples/codex-cli/`; `tools/codex-lab/`; driver health checks; remediation text; R-INS-01; R-OPS-02; README §12/§13; `architecture.md` §12 | 0.12.0 | Offline fixtures; launcher argument matrix; live `doctor` on the Main PC (no model call) | All four P0s pass the fresh-profile rehearsal; Main PC upgraded with a working backup | Not started *2026-12-23: stages 3 to 6 of D180. The rehearsal named under closure depends on UD-10* *2026-12-24: begun with `tools/codex-lab/` (stage 4 first, D193, D194); then the installer with the unified set-up (stage 3, D196–D198)* |
| M1-C Observability | R-GOV-01, R-RUN-03, R-RUN-04, R-GOV-04 | 0.13.0 or 0.12.x | Replay fixtures; one authorised live disposable test per provider | Out-of-scope writes reported; reasons grouped | *2026-12-23 (D172):* R-GOV-01 and R-RUN-03 corrected offline in the uncommitted 0.12.0 candidate, from B4's live runs (one per provider) replayed; R-RUN-04 and R-GOV-04 not started *Committed in `5a06856` (2026-12-23). R-RUN-04 and R-GOV-04 are outside D180 and stay deferred* |
| M1-D Compatibility baselines | R-VER-01: agy 1.6.1 (Main PC), Codex 0.179.0 if adopted | Registry commit only | The registry's checks, live with authorisation | A test report per version; registry diff limited to the version lists | Not started *2026-12-23: lapsed, superseded by D168 (D176)* |
| M1-E Release validation | The Razer regression, with R-VAL-01 and R-GOV-06 | — | Live, on Razer | Each path observed once and recorded | **Partly done** (2026-12-22, D167): 0.11.4 synchronised, backed up, installed and verified on Razer; offline suite; the corrected render check; the backticked current blocker with a continuation, per provider. Not run: the rest of section 8.5 ([report](../test-reports/2026-12-22-xagent-0.11.4-razer-regression.md), section 10) *2026-12-23: for 0.12.0, stage 8 of D180* |

**Sequencing.** M1-A first: its defects affect every run on both machines, it needs no decisions, and it
makes later tests trustworthy (the deployment contract keeps its P0 priority; only the sequence changed
from Phase A). M1-B can be drafted while decisions are pending. M1-C depends on M1-A (shared result
fields). M1-D is independent. M1-E comes last, against a tagged release. **Together:** R-RUN-01 and
R-RUN-02; the `doctor` additions. **Apart:** registry promotions (D57 practice); any charter change (it
triggers a re-review everywhere); the launcher source import.

**8.4 Main PC deployment and recovery.** Before each update: confirm no xagent run is active; copy the
installed skill to a dated backup **outside** `~/.claude/skills/` (manual, until R-INS-01 is fixed;
*2026-12-24: it is in the candidate, whose installer needs no such copy, D197*); run
`verify_install.py` against the current tag. Then a dry run, the installation, verification against the
new tag's fingerprint, `policy status` and both `doctor` checks. Rollback: the README §12 worktree
procedure or the backup. Record the update in the machine notes.

**8.5 The Razer regression (after release).** Pull the tag; install and verify the fingerprint; `policy
status`; `doctor` for both providers, reporting Razer's layout without failing unless the user decides
otherwise; per provider, one run and continuation, a forced backticked `[blocking, current]` (must give
11), a forced retrieval requirement resolved and continued, and a low `--usage-alert` to trigger the
gate; a concurrent shared-workspace write with the Claude analyst (H5); resumption after a background
notification in Manual mode; ACL snapshots before and after; the corrected live render check (its
Monitor case must show as skipped).

**8.6 Before the Monitor:** M1-A; the `doctor` part of M1-B; the R-ACC-02 conventions; the Monitor
requirements from R-RUN-05, R-RUN-06 and R-ACC-01 (show the result's exit code; derive active time from
events; label lower bounds and exclusions). **Can wait:** M1-C's live parts, M1-D, the charter options,
mid-run readings, and the shared-workspace test if the Monitor does not depend on it.

**Versioning:** 0.11.4 for the corrections (the exit code of a backticked blocker changes from 10 to 11,
stated in the changelog as a correction); 0.12.0 for the `doctor` additions, examples and tools; tags
`xagent-v0.11.4` and `xagent-v0.12.0`; pushed only after approval, with remote verification as in D160.

## 9. Testing and acceptance strategy [REC]

- **Offline, every commit:** the full unit suite; new tests per finding; replay fixtures from recorded,
  sanitised transcripts for parsing and attribution changes; no test touches the real home, policy
  baseline or `CODEX_HOME`.
- **Live, authorised per phase:** `doctor codex` and `doctor neon` need no model call; other live checks
  do and need explicit authorisation. The live render checks need Edge and, after R-TST-01, fail rather
  than pass when their fixtures are missing. One minimal run, continuation and refusal per provider and
  profile for any CLI promotion.
- **Fresh machine:** a new local Windows account or Windows Sandbox on the Main PC [DEC: a system-level
  change]. The only proof of first installation (Razer proves upgrades). The guide from a clean clone in
  order (Python, policy, Codex CLI and dedicated home, launcher, skill, verification), recording side
  effects (`PATH` value and type, files, ACLs), operator errors and time. All four P0s close only on this
  evidence.
- **Cycle acceptance:** M1-A to M1-D closed; the rehearsal complete; the Razer regression recorded;
  README, the guide, `architecture.md` §12, decisions and changelog updated; no private material in Git
  (the README §12 account-name check plus a check for absolute paths in new files).

## 10. Decisions for the user

| No. | Decision | Options | Recommendation | Status |
|---|---|---|---|---|
| UD-1 | Sequence | Correctness release before the deployment contract / the reverse / together | A then B, drafting B in parallel | The 0.11.4 items came first (D162–D164). **Settled** for 0.12.0 by D180 |
| UD-2 | Canonical `codex-lab` | Main PC Python template / Razer C# / new | Main PC template; review the C# source if transferred | **Settled** (D177): the Main PC launcher, name unchanged |
| UD-3 | Python pin | Keep `py -3.13` exactly / plan 3.14 | Keep for this cycle | **Settled** (D178): 3.13 for 0.12.0; 3.14 untested |
| UD-4 | Example global policy | None / a neutral skeleton | None; a checklist in the guide | **Settled** (D179): a general template beside the guide |
| UD-5 | `doctor codex` strictness; per-run MXC flag | Fail or warn per key; add or omit the flag | Fail on MXC and keyring, warn on update checks; flag optional | **Settled** (D200), differently: MXC required and asked for by every run, a different file only reported; `keyring` a warning; the update check left alone |
| UD-6 | Out-of-scope writes | Warning (10) / stop (11) | Warning, with TEMP informational | **Settled** (D172): the warning, TEMP informational |
| UD-7 | Claude analyst in peer assignments | Equal-provisioning pattern / declared asymmetry / exclude | Equal-provisioning pattern | Open |
| UD-8 | Accounting conventions | How Claude's cache creation counts; overhead as its own line; re-open D149 or not | Report cache creation separately; overhead as its own line; keep D149 | Open |
| UD-9 | CLI versions | Authorise live checks; Main PC pinning; Razer layout | Authorise agy 1.6.1 promotion; decide pinning after the identity checks | **Settled** (D168, D176): no pinning, no promotion; Razer's layout stays open with R-DEP-05. *2026-12-24 (D201): accepted, like the Main PC's* |
| UD-10 | Fresh-machine environment | New local account / Windows Sandbox / VM | Windows Sandbox if available, else a local account (both need approval) | Open. *2026-12-23 (D180):* decided after the deployment development, together with the release criteria *2026-12-26 (D220): still open. Razer was a prepared computer. What depends on it: the unrehearsed rests of R-DEP-01, R-DEP-03 and R-DEP-04* *2026-12-26 (D223): **decided.** No new account, sandbox or virtual machine. The fresh-machine cases not shown (Python 3.13 where it is absent, a missing `.codex-cli`, a first sign-in) are documented limitations of 0.12.0 and do not block it* |
| UD-11 | Review folder location | Move out of the repository / local exclude | Move out | **Settled** (D165): consolidated, preserved locally, removed |
| UD-12 | Machine-specific charter content | Options 1–3 (section 7.3) | Option 1 for now | **Settled** (2026-12-25, D206), differently: the charter contains none |

*2026-12-23:* UD-13 to UD-18 and their outcome are in the [maintainer review](2026-12-23-infrastructure-maintainer-review.md),
section 12.

**Deferred:** the DCGG LP Monitor (after M1-A, the `doctor` part of M1-B and UD-8); mid-run usage
readings (D152(6), with the Monitor); general CLI version management (D103); the charter split (with a
third machine); request-level accounting for Codex (D149's future consideration; only if exclusions
approach thresholds); G2 and O-1 (D160); a matched Neon TLS/DNS test (on recurrence); enforced isolation
between analysts (only if an assignment needs non-procedural separation); launcher `--strict-config`
alignment (with UD-5; *2026-12-24: not part of D200, the launcher stays as it is*).

## 11. Corrections and differences from the original review

- **Correction, idle time (R7, R-RUN-06).** The original said agy's elapsed time including idle time was
  "documented (D34)". D34 records only that a continuation's usage subtracts the conversation's previous
  totals; no decision or architecture text mentions idle time. The behaviour itself stands: the scope is
  source-confirmed and the V3 and V4 figures show it.
- **Phase A to final.** The Phase A notes ordered the deployment contract first; after confirming in the
  source that a backticked blocker loses its pause, the runtime corrections were put first (the P0s kept
  their priority, only the sequence changed). Phase A also proposed resolving machine paths into a local
  overlay at installation; the final review prefers `doctor` reporting the layout, because each
  machine-specific item has a cheaper local fix. Phase A's preferred design and competing design (a
  written checklist only, rejected because the two launchers already diverged after one deployment) are
  otherwise unchanged.
- **Status added on 2026-12-21:** R-RUN-01, R-RUN-02 and R-TST-01 corrected in the 0.11.4 candidate;
  R-REPO-01 and UD-11 resolved by D165.
- **Corrections of 2026-12-22 (D167), from Razer's primary records** as Razer's historical evidence
  report gives them ([Razer V0–V4 record](../test-reports/2026-12-20-razer-v0-v4.md), section 12.6). Each
  is marked where it applies; the findings, priorities and recommendations are otherwise unchanged:
  - N5's items were two blocking and two optional future items, and N5 would have ended with exit 10
    anyway (section 4.4, R1);
  - CI-6's TLS failure was PowerShell's `Invoke-WebRequest` (.NET), not pip, so the `truststore`
    hypothesis concerns a component that did not fail (sections 4.3, 4.5, 4.8, 5.3; R-GOV-05);
  - the stage labels: the offline suite preceded the installation, the render check was V0, V1 was live
    CLI compatibility and V2 its sandbox questions (section 4.8);
  - agy check 4 was exercised on Razer (N4), not yet on the Main PC (section 4.3; R-VER-01);
  - X2's stderr exists on Razer (sections 4.4, R3; 5.3; R-RUN-03);
  - the refusal for a missing policy source was not observed on Razer (section 4.1; R-DEP-02);
  - whether the V3 later-turn `show` was approved by hand is unknown (section 4.8);
  - R-TST-02's bytecode came from the agents' test runs (section 6.3).
- **Status added on 2026-12-22 (D167):** the register's last column, sections 6.3, 6.4 and 8.
- **Status added on 2026-12-23 (D170, D172):** R-RUN-02's closure (D170) and its B4 evidence; R-RUN-03,
  R-GOV-01, M1-C and UD-6 after B4 (D172).
- **Status added on 2026-12-23 (D173–D183),** after the maintainer review: UD-1 to UD-4 and UD-9;
  R-VER-01, R-VER-02 and the deployment findings; how section 8 corresponds to D180.
- **Status added on 2026-12-23 (D184–D188),** after the corrective batch: R-GOV-01, R-GOV-05, R-TST-02 and
  R-DOC-01, in the register (6.2).

## Appendix A: V4 accounting re-computation [OBS-M]

| Check | Computation | Result |
|---|---|---|
| Claude total | 355,467 + 371,401 | 726,868 ✓ |
| Claude composition | 726,868 − 633,602 uncached input = 93,266 output; cache creation 633,392 / 633,602 | 99.97% ✓ |
| Claude Round 2 cache rebuild | 343,658 / 371,401 | 92.5% of Round 2 |
| Astra (xagent) | 197,319 + 139,329 | 336,648 ✓ |
| Compaction request | uncached 242,965 − 242,707 = 258; output 16,804 − 12,641 = 4,163; 258 + 4,163 | 4,421 ✓ |
| Astra Round 2 with compaction | 139,329 + 4,421 | 143,750 ✓ |
| Astra total with compaction | 197,319 + 143,750 | 341,069 ✓ |
| Compaction share | 4,421 / 143,750; 4,421 / 341,069 | 3.1% of Round 2; 1.3% of the total |
| Neon | 417,000 + 284,368 | 701,368 ✓ |
| Coordinator | 428,634 + 12,179 + 17,104 | 457,917 ✓ |
| Overhead ratio | 457,917 / (726,868 + 341,069 + 701,368 = 1,769,305) | 25.9% (lower bound) |
| Remaining of 2M | Claude 1,273,132; Astra 1,658,931; Neon 1,298,632 | Matches the record ✓ |
| Cache hit rates | Astra 98.08% / 97.58%; Neon 94.6% / 89.35% | Reproduce ✓ |

## Appendix B: Source index (at `3ef2e96`)

| Topic | Location |
|---|---|
| Permission rule and invocation | `skill/SKILL.md:4`, `:87`, `:155`; `skill/reference/adapter.md:3` |
| Exit handling for the coordinator | `skill/SKILL.md:110-129`, `:191-192` |
| Governance review | `skill/SKILL.md:284-302`; `skill/config/policy.json:4-8`; `xagent_lib/policy.py:210-213`, `:247-257` |
| Charter | `skill/config/charter.md:22`, `:61`, `:89` |
| Registry | `skill/config/agents.json:39-40`, `:61`, `:67-69`, `:203-204` |
| Tag parsing | `xagent_lib/diagnostics.py:194-200`, `:227-271`, `:274-323` |
| Outcome decision | `xagent_lib/runner.py:323-354` |
| Version comparison | `xagent_lib/runner.py:357-366` |
| Usage alert and delta | `xagent_lib/runner.py:459-490`, `:571-587` |
| D144 warning | `xagent_lib/runner.py:558-565`; `xagent_lib/cache.py:241-278` |
| Denial warning | `xagent_lib/runner.py:843-846` |
| Elapsed-time scope | `xagent_lib/runner.py:889` |
| Codex driver | `xagent_lib/drivers/codex.py:128`, `:146-175`, `:350`, `:361-386` |
| Codex events | `xagent_lib/drivers/codex_events.py:211-231`, `:298-302` |
| agy notes | `xagent_lib/drivers/agy.py:336-378`; `skill/reference/agents/neon.md:71-80` |
| Executable resolution | `xagent_lib/process.py:43-48` |
| Doctor | `xagent_lib/cli.py:555-575` |
| Installer | `tools/install.py:5`, `:146-181` |
| Render check | `tests/live/render_sandbox_check.py:38-42`, `:95-99`, `:123-129` |
| Decisions | D09, D40, D57, D69, D73, D74, D89, D103, D120, D141, D144, D149, D152, D160, D161; later D162–D165 |
| Architecture and governance | `docs/architecture.md` §4, §10, §12; `docs/governance.md` §2.3–2.4 |

**Local evidence** (ignored by Git): `.runtime/evidence/2026-12-21-main-pc-engineering-review/` holds the
original review, the Phase A notes, the pre-review baselines of the transferred folder and the repository,
and the normalised page-hash list. The Razer materials it assessed are in
`.runtime/evidence/2026-12-20-razer-v0-v4/`.
