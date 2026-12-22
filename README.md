# Agent-Lab

**DCGG** (Daniel Claude GPT Gemini Limited Partnership) is a multi-agent software development
environment on one Windows PC. **Claude Code** is the user's interface, orchestrator and integrator. At
the user's explicit request it delegates work to two external agents, each running in its own native
harness:
- **Codex** (OpenAI GPT-6.3 Astra, through the Codex CLI);
- **Neon** (Google Gemini 4 Neon, through the Antigravity CLI, `agy`).

**Agent-Lab is where DCGG's own infrastructure is developed, tested and maintained.** That
infrastructure is the delegation skill, the `xagent` adapter, the operating charter and the
governance rules. Software built *through* DCGG lives in separate projects with their own
repositories, under `%USERPROFILE%\DCGG-Projects\`. The first is the DCGG LP Monitor, built during
the joint pilot ([§11](#11-pilot-history)).

Status on 2026-12-22 (**the joint pilot is closed locally**, Phase 3B; [docs/pilot-closure.md](docs/pilot-closure.md).
The Phase 4D maintenance review and cleanup are done, the private GitHub checkpoint is pushed and G6 is
verified. With that, the user closed the infrastructure development phase on 2026-12-20 (D160;
[docs/test-reports/2026-12-20-phase-4d.md](docs/test-reports/2026-12-20-phase-4d.md)). **xagent 0.11.4
is installed at user level** since 2026-12-21, after the first maintenance cycle that followed the
Razer V0–V4 validation (D166)):
- **Adapter and charter:** adapter 0.11.4 with charter v8, on branch `main` (tag
  `xagent-v0.11.4`, `e9d3705`; D162–D166).
  - **User level:** 0.11.2 installed on 2026-12-20 (Phase 4B). Independently verified in Phase 4C,
    partially: every functional check passed, and one infrastructure defect, D-1 in the reply parser,
    needed correcting ([docs/test-reports/2026-12-20-phase-4c.md](docs/test-reports/2026-12-20-phase-4c.md)).
  - **0.11.3:** corrects D-1 and D-2 (code examples inside the Requirements section). Verified
    offline and in an isolated update rehearsal, then installed at user level on 2026-12-20 and
    verified (D158, [docs/test-reports/2026-12-20-xagent-0.11.3.md](docs/test-reports/2026-12-20-xagent-0.11.3.md)
    section 9). The user accepted it as operationally ready.
  - **0.11.4:** corrects R-RUN-01 (requirement tags in inline code) and R-RUN-02 (the text of the
    denial warning), and makes the live render check pass only on positive evidence (R-TST-01, a test
    only). The findings came from the Razer V0–V4 validation of 0.11.3
    ([record](docs/test-reports/2026-12-20-razer-v0-v4.md)) and the Main PC engineering review
    ([assessment](docs/assessments/2026-12-21-main-pc-engineering-review.md)), whose other findings
    remain open. Released locally and installed at user level on 2026-12-21, after a verified backup of
    0.11.3, and verified offline (D166,
    [docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md](docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md)).
    Published with its tag on 2026-12-21. Not yet used in a live delegation on the Main PC.
  - **Razer**, the independent validation machine: 0.11.4 installed at user level on 2026-12-22, after a
    verified backup, and regression-tested there. The offline suite, the live render check and four live
    runs passed; R-RUN-01 is verified live on both providers, R-RUN-02 offline only (D167,
    [docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md](docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md)).
  - **This folder:** no installed copy since Phase 4D. The 0.11.1 project copy and the pilot's project
    settings were retired (D159), so Agent-Lab uses the user-level copy like any other project. The
    pilot's run records stay in `.runtime/` ([§12](#12-installation-maintenance-and-recovery)).
- **Pilot baseline:** annotated tag `agent-lab-pilot-baseline` (`cea28e5`). The Monitor's own
  baseline is `v0.2.0-pilot` in its repository. The pilot's intermediate products were then removed
  from this folder; its evidence and run records are kept locally ([§11](#11-pilot-history)).
- **`main`:** the working branch. It was at 0.6.0 (`74c3ece`) until Phase 4D, when it was
  fast-forwarded to `permission-parity`. `permission-parity` was then retired (D161).
- **GitHub repository** `DAA1109/Agent-Lab`: **public**, by the owner's decision, so that other machines
  can read it without signing in (D167). It was private when first pushed on 2026-12-20 (D160, D161;
  Phase 4D report §12). It holds `main`, its default and only branch, and five annotated tags. `main`
  and `xagent-v0.11.4` were pushed on 2026-12-21, on the user's approval, after a public-repository
  privacy review (D167). Later commits stay local until the user approves a push.

**Status words used below:**
- **implemented**: in the code;
- **tested offline**: covered by the offline suite with fake CLIs;
- **validated live**: exercised against the real CLI and model;
- **provisionally validated**: works in tests or partial live use, with real-task validation still
  due ([§10](#10-known-limitations-and-open-validation));
- **planned**: not built.

## 1. How the parts fit together

```
User ── natural language ──▶ Claude Code  (interface, orchestrator, integrator, infrastructure owner)
                                │ loads the external-agents skill (when and how to delegate)
                                ▼
                          xagent adapter  (Python, standard library only)
                    brief + charter │                │ brief + charter
                                    ▼                ▼
                   codex.exe exec (CODEX_HOME)     agy -p (sandbox, auto/plan mode)
                         GPT-6.3 Astra             Gemini 4 Neon
                                    │                │
                                    ▼                ▼
                  ┌──────────── shared project workspace (Git) ────────────┐
                  │ every agent edits here; Claude reviews, tests, commits │
                  └────────────────────────────────────────────────────────┘
xagent also keeps: run records and usage (.runtime/), the governance baseline,
change attribution, provider readers for native subagents, and a per-run render broker.
```

| Component | Where | What it does |
|---|---|---|
| Delegation skill `external-agents` | [src/external-agents/SKILL.md](src/external-agents/SKILL.md) | Tells Claude when to involve an agent (only when the user asks), how to brief, invoke, resume, integrate and report |
| `xagent` adapter | [src/external-agents/scripts/](src/external-agents/scripts/) (`xagent.py`, `xagent_lib/`) | Starts each agent's CLI directly (no shell), with a timeout and process cleanup. Parses its output into one result format, detects refusals and incomplete work, and records everything |
| Agent registry | [config/agents.json](src/external-agents/config/agents.json) | Per agent: CLI, models and efforts, access profiles, timeouts, validated CLI versions |
| Operating charter | [config/charter.md](src/external-agents/config/charter.md) | Added to every brief: the user's rules, the agent's role, how to report requirements and limitations |
| Governance check | [config/policy.json](src/external-agents/config/policy.json), `xagent policy` | Refuses to delegate after the user's global `CLAUDE.md` or the charter changes, until Claude has reviewed the change |
| Installer | [tools/install.py](tools/install.py) | Copies the skill to project or user level with a manifest (update, verify, uninstall) |

Details: [docs/architecture.md](docs/architecture.md). Interface contract:
[docs/adapter-interface.md](docs/adapter-interface.md). Every design decision with its evidence:
[docs/decisions.md](docs/decisions.md) (D01–D167).

## 2. Roles and governance

The user's governance has three dimensions ([docs/governance.md](docs/governance.md)):

1. **Equal operational permissions.** Every agent, its native subagents included, works under the
   user's global `CLAUDE.md`, the project's instructions and the user's task instructions. No agent is
   restricted merely for being external. A restriction must come from the user's rules (which bind
   Claude equally), from the user's organisational allocation, or from a provider's technical limit.
   Each restriction's origin is recorded in governance.md §2.4.
2. **Infrastructure reserved for Claude.** Git administration, development environments and
   dependencies, shared tooling, agent configuration and the orchestration system itself. Other agents
   may inspect and review it, and only the user can reassign it. A project's *own* backend, CI or
   infrastructure code is an ordinary deliverable, open to every agent.
3. **Centralised coordination, flexible roles.** Claude interprets requests, briefs, resolves
   requirements, integrates, commits and is accountable for delivery. Orchestration gives it no
   technical superiority: any agent may lead, design, implement or review, and disagreements are
   settled on evidence.

**Claude's alignment duty.** It keeps the charter and skill faithful to the user's rules. Every
`run`, `continue` and `retry` first compares `CLAUDE.md` and the charter with the last reviewed
baseline; after a change it refuses with exit 12 until Claude has reviewed it and run `policy accept`
(implemented, tested offline, used in every live phase). Other duties:
- **Participation:** an external agent takes part only when the user asks for it in that task.
- **Data:** data rules are provider-neutral. Research data needs the user's authorisation, for Claude
  as for the others. Credentials are never shared.

## 3. The external agents

| | Codex | Neon |
|---|---|---|
| CLI and call | Codex CLI, `codex.exe exec --json`, started directly with its own `CODEX_HOME` (`%USERPROFILE%\.codex-cli`) | Antigravity CLI, `agy -p … --output-format json` |
| Default model | `gpt-6.3-astra`, effort `xhigh` (others allowed by the registry with `--model`/`--effort`) | `gemini-4-neon-high` |
| Sandbox | MXC sandbox; `develop` adds terminal network | agy terminal sandbox; `develop` = auto mode, `read-only` = plan mode |
| Continuation | `exec … resume <thread id>`; the thread id is kept | `--conversation <id>`; the conversation id is kept |
| CLI version | **0.178.0, validated live** (Stage 3, the pilot) | **1.6.1 in use, not yet validated** (agy updated itself to 1.6.0 and then 1.6.1; validated: 1.5.32). 1.6.0 exercised in the H7 live calls; both in the Monitor rounds |

Both agents have two access profiles: **`develop`** (default) and **`read-only`**. Provider limits
that Claude compensates for are documented in [reference/agents/codex.md](src/external-agents/reference/agents/codex.md),
[reference/agents/neon.md](src/external-agents/reference/agents/neon.md) and governance.md §2.3–2.4.
Examples: headless sessions cannot ask for approval, `.git` is read-only, and Neon's plan mode runs
no commands. The agent reports a *requirement*, Claude does the step, and the conversation resumes.

## 4. Shared workspace and permissions

- **One shared workspace.** The project's Git top level is the workspace for every agent. Work is
  split by files or modules in the brief.
- **Same directories for every agent.** Directories Claude is configured to use are passed to each
  agent (`--add-dir`). A directory granted mid-task is passed to the others too, and continuations keep
  their directories (implemented, tested offline).
- **Directories granted on a continuation (H7, agy).** The driver adds session-only write rules for
  exactly the workspace and the run's directories (0.10.0, validated live).
- **Never passed:** any flag that disables a sandbox or skips approvals, whatever the registry says.
- **Permission rules (user level).** `~/.claude/settings.json` allows the skill and the exact adapter
  command (architecture.md §12), so a background run can be resumed in a later turn. Agent-Lab has had
  no project settings since Phase 4D (D159).

## 5. Requirements, results and continuation

- **Reporting requirements.** The charter asks every agent to report what it needs, never to work
  around missing access, tools or packages. Each requirement has an **importance**
  (`blocking` / `quality` / `optional`) and a **timing** (`current` / `future`): H1, 0.9.0.
- **Exit codes.** The adapter turns the agent's report, its CLI's refusals and its tool events into
  one result with an exit code:
  - `0` success;
  - `10` success with limitations;
  - `11` needs input (a current blocking or quality requirement);
  - `12` governance review;
  - `13` incomplete;
  - `4`–`8` failures.
- **Same-conversation resumption.** Claude resolves what it can, then resumes the *same* conversation:
  `continue RUN_ID --purpose requirement-resolved | permission-resolved | follow-up`, and `retry`
  only for retryable failures.
- **Coordination alerts** stop the chain for the user: repeated failures, repeated requirements, no
  progress, a long chain, and the usage tiers of [§7](#7-token-accounting-and-thresholds).

Implemented and tested offline; continuation and requirement resolution were validated live (Phase 2,
Codex Stage 3, the Monitor pilot). Timing tags are provisionally validated.

## 6. Native subagents and observability

- **Every harness decides for itself.** Claude's included, each may use its own native subagents and
  choose their models. No extra approval is needed, but this never brings in another *external* agent.
- **What xagent records.** After each run, its read-only provider readers (`xagent_lib/readers/`,
  0.10.0, H3) follow every descendant in the CLI's own records:
  - Codex: its state database, opened read-only;
  - Neon: `invoke_subagent` child transcripts.

  For each descendant they record the model, effort and usage, but never prompts, replies or account
  data. Subagents' *actions* are not attributed.
- **Live status.** Validated live for both providers in Monitor Phase 1: discovery was complete, an
  independent recount agreed exactly, and continuations did not count anything twice. Every subagent
  there was explicitly requested; spontaneous delegation has not been observed.
- **Claude Code's own subagents** (D114) are observed by DCGG-Monitor from Claude Code's own records
  (Monitor Phases 1 and 2B). xagent does not read them.

## 7. Token accounting and thresholds

- **What is counted.** Usage is counted per conversation as **threshold tokens = uncached input +
  output**:
  - cached input is excluded, and reasoning tokens are not counted twice;
  - native subagents' usage is added (the combined figure).

  Providers count differently, so xagent normalises both: `xagent.tokens/2`, H3 in 0.9.0 and 0.10.0.
- **Two tiers per conversation:**
  - **1,000,000:** a review; Claude assesses progress and whether continuing is justified;
  - **2,000,000:** the user's approval is needed before the conversation continues.
- **Overrides and safeguards.** `--usage-alert` / `--usage-limit` set task-specific thresholds.
  Continuing past a tier needs `--usage-review` or `--usage-approved`. `run` warns when a new
  conversation starts under the label of one that reached a tier, so a task cannot be restarted to
  dodge the thresholds.

- **Cache diagnostics** (0.11.0). Each result's `cache_diagnostics`
  reports, read-only from the CLI's own records, how much of each request's input the cache supplied,
  and which requests had less than half of it cached. The run's first request is reported apart (a new
  conversation, or a resumed one after a pause), as are images recorded before a request. These are
  observations, not causes. Nothing is
  subtracted from the threshold figures, and usage alerts say how much low-cache requests contributed.

Implemented and tested offline; the combined accounting is provisionally validated
([§10](#10-known-limitations-and-open-validation)).

## 8. Change attribution during concurrent work

xagent snapshots the workspace and the run's additional directories before and after each run. It
classifies every change by its evidence (H5, 0.8.0):
- **`agent`:** a recorded, successful file tool call names the file;
- **`possible`:** weaker evidence, such as a command naming the file or folder, or the agent's report;
- **`unknown`:** an incomplete record, for example when subagents worked;
- **`unattributed`:** no evidence in a complete record.

Same-named files of other authors are no longer credited (the pilot's defect). Neon's tool results
count as evidence only when their pairing with the call is checked.

**Limits** (architecture.md §5):
- Claude's own edits are invisible to xagent.
- Subagents' edits and script-written files are at best `possible`.

Implemented and tested offline; concurrent attribution is provisionally validated.

## 9. The render broker (H6, 0.10.0)

**What it does.** With `--render`, xagent runs a broker for that run only. It renders local pages with
headless Microsoft Edge *outside* the agent's sandbox. The agent writes requests with the client
`dcgg_render.py` into `.dcgg-render/<run-id>/` and inspects the PNG results itself. `xagent render`
gives Claude the same service.

**Sizes** (0.11.0, D147). The default stays 1280 x 800. A request may ask for any viewport up to
3840 x 2160 in either orientation, provided the image (viewport x scale) stays within 4096 pixels a side
and 4096 x 4096 in all, the maximum 0.10.0 already allowed. Oversized requests are refused before
anything is resolved or started. The model may see a reduced image: agy presents at most 2000 pixels a
side, Codex up to 6000. Element captures give detail at full size.

**Security boundaries:**
- Requests are validated as untrusted and **signed** (HMAC-SHA-256) with a per-run ticket, so the
  ticket never enters the shared folder.
- Paths are resolved component by component, and xagent never opens network or device paths.
- A page reads only files under its root, never a spool.
- Edge runs with Chromium's sandbox, a throwaway profile, no network (three layers) and a job object.

**Status and limits.** Implemented and tested offline. That includes a real page trying 14 ways to
read synthetic files outside its root. It was **used live through `codex exec` and agy** from Monitor
round 1 on: 33 runs and 2,368 requests, including 176 renders with a side above 2048 pixels.
0.11.1 retries the heartbeat's file replace when Windows refuses it for a moment (D152). Accepted
limitations for the current pilot (D136, D139):
- the ticket sits in the agent CLI's environment while the run lasts;
- a narrow time-of-check window for links;
- mapped network drives written directly into a request path are not refused;
- symbolic links are tested by simulation only.

The render client's own once-a-second read of `broker.json` can still be refused by the same Windows
race. It was measured under stress only and never seen in use, and is kept as a documented limitation
(D152 (7), D153).

## 10. Known limitations and open validation

- **Validated in real collaborative work by the pilot's close:**
  - H1 timing tags, H3 combined accounting, H5 attribution under concurrent work and the render broker
    through both providers;
  - native subagent accounting (explicitly requested subagents);
  - 0.11.0's background notifications and desktop-size rendering.

  Status and evidence for each: [docs/pilot-closure.md](docs/pilot-closure.md), section 3. Cache
  diagnostics are observations only.
- **Still open:**
  - **agy 1.6.1:** in use, but the registry still lists only 1.5.32. Five of its six checks pass; agy's
    own refusal of an action (check 4) is unexercised, an explicit limitation for Phase 4A (D153).
    *2026-12-22:* check 4 was exercised once on Razer, on 2026-12-20 (a soft denial, exit 11), but not
    on the Main PC. The registry is unchanged; promotion is the user's decision (D167, R-VER-01).
  - **Spontaneous native subagent delegation** has not been observed.
  - **Portability:** the harness as a global skill in a fresh session was verified in Phase 4C,
    partially: two independent projects, both agents and G1 worked; D-1 is corrected in 0.11.3,
    installed at user level.
    - **G6 is verified:** in a later turn outside auto mode, the exact user-level rule allowed the
      adapter without a prompt. The user ran this test on 2026-12-20 in a fresh VS Code session in
      Manual mode (Phase 4D report §5).
    - **Not exercised:** a resumption after a background-run notification, which uses the same
      later-turn mechanism.
- **Provider limits, documented and compensated** (governance.md §2.3–2.4):
  - Codex's read-only sandbox has no network;
  - Neon's plan mode cannot list folders, so briefs name the files (H2);
  - `codex exec` does not report the reasoning effort actually used (H4; the requested effort is
    recorded).
- **Codex's app-server daemon** (D138, D139) is used only by interactive Codex sessions, never by
  `codex exec`. Its default is kept.

## 11. Pilot history

DCGG's first real project was the **DCGG LP Monitor**, a read-only desktop view of the three agents'
activity. Building it served as the joint pilot (2026-12-17 to 2026-12-20), in place of a synthetic
three-agent test. The product's own history and documentation are in its repository,
`%USERPROFILE%\DCGG-Projects\DCGG-Monitor`; this section covers what the pilot meant for the
infrastructure.

- **2026-12-17, T5 collaboration tests** (xagent 0.7.0). Claude, Astra and Neon built a prototype here
  with five visual studies. Parallel development, resumption, cross-review and portability passed;
  change attribution failed (H5).
  [T5 report](docs/test-reports/2026-12-17-t5-monitor-pilot.md).
- **2026-12-18, migration.** The Monitor became an independent project with its own repository. Its
  README is authoritative from then on.
- **2026-12-18 to 2026-12-20, real work in that project:**
  - Monitor rounds 1 to 5 (visual design);
  - Monitor Phases 1 and 2B (live observation of all three agents from their own records);
  - harness maintenance alongside it: H1 to H7, 0.11.0 and Phase 3A, ending in xagent 0.11.1.
- **2026-12-20, closure** (Phase 3B, D153). It was followed by the cleanup of the pilot's
  intermediate products in this folder ([pilot-closure.md §10](docs/pilot-closure.md)).

**Baselines** (annotated tags). Agent-Lab's are also in its GitHub repository since Phase 4D (D160;
public by the owner's decision, D167). The Monitor's is local only.

| Repository | Tag | Commit |
|---|---|---|
| Agent-Lab | `agent-lab-pilot-baseline` | `cea28e5` |
| Agent-Lab | `xagent-v0.11.1` | `b7eb6e7` |
| DCGG-Monitor | `v0.2.0-pilot` | `cd0f9a8` |

**Harness problems the pilot found:**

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

**Maintenance evidence:**
- **The closure:** [docs/pilot-closure.md](docs/pilot-closure.md). It holds the validation status,
  limitations, deployment prerequisites, how to return to the known-good state, the cleanup (§10) and
  where the run history is (§10.6).
- **Test reports:** one per stage in [docs/test-reports/](docs/test-reports/), from the T5 tests to
  Phase 3A, and after the pilot up to the Razer regression of 0.11.4 (Phases 4A–4D, the 0.11.2 to 0.11.4
  releases and deployments, the Razer V0–V4 validation).
- **Decisions and assessments:** [docs/decisions.md](docs/decisions.md) (D01–D167) and
  [docs/assessments/](docs/assessments/).
- **Local only, never in Git:**
  - the run records in `.runtime/`;
  - the pilot's remaining evidence in `pilot/prototype/`: planning, records, reviews, measurement
    tools, and the page the live render probes use;
  - the complete pilot as it was, with the supplied package, in
    `%USERPROFILE%\DCGG-Projects\_backups\2026-12-18_monitor-pilot\`.

## 12. Installation, maintenance and recovery

The current procedures are kept here. The phase reports record how each was first carried out.
Commands are for Git Bash, run from Agent-Lab, and make no model call. The installer and the
verifier also run in PowerShell, with `$env:USERPROFILE` in place of `$HOME`. Call the adapter from
Git Bash only ([§14](#14-working-with-the-repository)).

**Installed state (2026-12-21).**
- **User level** (Phase 4B; Phase 4C: partially verified; updated to 0.11.3 the same day, and to
  0.11.4 on 2026-12-21).
  - `tools/install.py --user` installed 0.11.2 (tag `xagent-v0.11.2`) in
    `~/.claude/skills/external-agents/`, with a hash manifest. It then updated that copy in place to
    0.11.3: tag `xagent-v0.11.3`, 43 files, package fingerprint `e09ef57d…` (D158). On 2026-12-21 it
    updated it to 0.11.4: tag `xagent-v0.11.4`, 43 files, package fingerprint `c1d3580f…` (D166).
  - The user settings allow `Skill(external-agents)` and the exact adapter rule (architecture.md §12).
  - Records and the governance baseline are in `%LOCALAPPDATA%\xagent`.
  - The copy is available in every project.
- **Agent-Lab** has had no installed copy and no project settings since Phase 4D (D159). It is the
  development source: `src/external-agents`, `tools/`, `tests/`. Its `.runtime/` (ignored by Git) keeps
  the pilot's runs, governance baseline and data authorisations. The tracked pilot marker
  `xagent.pilot.json` makes the source adapter use that folder.

Details: architecture.md §12, and the reports for
[Phase 4B](docs/test-reports/2026-12-20-phase-4b.md), the
[0.11.3 update](docs/test-reports/2026-12-20-xagent-0.11.3.md) (section 9),
[Phase 4D](docs/test-reports/2026-12-20-phase-4d.md) and the
[0.11.4 deployment](docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md).

**Update the user-level copy** (with the user's approval):
1. **Back up the installed copy first**, until R-INS-01 is corrected: an update removes the installed
   copy before it moves the new one into place, and a failure between the two leaves no skill
   installed. Copy `~/.claude/skills/external-agents/` to a new dated folder outside
   `~/.claude/skills/` (where Claude Code could load the copy as a second skill) and outside the
   repository. Then verify it with `tools/verify_install.py --target <backup> --ref <installed tag>`.
   Done for 0.11.4 (D166).
2. Check that no xagent run, and no agy or Codex CLI process, is active. The tree must be clean, with
   the commit to be installed checked out.
3. `py -3.13 -I tools/install.py --user --dry-run`, then the same without `--dry-run`.
4. `py -3.13 -I -B tools/verify_install.py --target "$HOME/.claude/skills/external-agents" --ref <tag>`.
   Expect `"ok": true` and the release's fingerprint.
5. With the installed adapter, run `policy status` (expect `consistent`), `doctor codex` and
   `doctor neon`.
6. Record the update in the machine notes, then commit the deployment record separately from the
   source change, as `991021d` did for 0.11.3.

The manifest's `source` names the folder the installer ran from, so install from Agent-Lab's own
checkout. Keep the installed version checked out there: SKILL.md §6 sends governance changes to that
folder.

**Verify an installed copy** against any commit or tag, without `.runtime`:

```
py -3.13 -I -B tools/verify_install.py --target <installed skill folder> --ref <commit or tag>
```

The verifier compares every managed file with the commit, reports changed, missing and unmanaged
files, and prints the package fingerprint. It exits 0 only when everything matches. `--repo` names
another checkout.

**Roll back.** The previous version is 0.11.3 (fingerprint `e09ef57d…`); 0.11.2 before it was
`947c335f…`. Either restore the verified 0.11.3 backup made before the 0.11.4 update, following its
`README.txt` (D166; the 0.11.4 deployment record, section 5), or reinstall from the tag:
1. `git worktree add <folder> xagent-v0.11.3`.
2. Back up the installed copy (update step 1), then run that worktree's `tools/install.py --user`, dry
   run first.
3. Verify with `--ref xagent-v0.11.3`. Expect fingerprint `e09ef57d…`.
4. Keep the worktree folder while that version is installed, since the manifest's `source` names it.

Return with the update above; the settings and records need no change. To remove the user-level copy
entirely, run `tools/install.py --user --uninstall`, then restore the settings (Phase 4B report,
section 4).

**Restore the retired project copy** (rarely needed). While the user-level copy exists it takes
precedence ("personal over project"), so a project copy would be inactive.
1. `git worktree add <folder> xagent-v0.11.1`.
2. `py -3.13 -I <folder>/tools/install.py --project "$HOME/Agent-Lab"`, dry run first.
3. Verify with `--target "$HOME/Agent-Lab/.claude/skills/external-agents" --ref xagent-v0.11.1`.
   Expect fingerprint `da662be9…`.

The retired project settings are in Git at `991021d:.claude/settings.json`.

**Read the run history.**
- **Runs since Phase 4B** are in `%LOCALAPPDATA%\xagent`. Use
  `py -3.13 -I "$HOME/.claude/skills/external-agents/scripts/xagent.py" list --last 20`, then `show RUN_ID`
  or `show RUN_ID --part response`.
- **Pilot runs** (2026-12-16 to 2026-12-20) are in Agent-Lab's `.runtime/`. There are two routes:
  - **the source adapter,** which finds the pilot marker:
    `py -3.13 -I src/external-agents/scripts/xagent.py list --last 20`;
  - **the installed adapter,** with the records home set for that one command:
    `XAGENT_HOME="$PWD/.runtime" py -3.13 -I "$HOME/.claude/skills/external-agents/scripts/xagent.py" show RUN_ID`.

  Neither route changes where new runs are recorded. Paths named in older records:
  [docs/pilot-closure.md](docs/pilot-closure.md) §10.6.

**Reproduce defect D-1 from Git alone.** This needs no `.runtime`. The fixture
`tests/fixtures/d1-phase4c-neon-reply.md` is Neon's recorded Phase 4C reply, with the user name
removed:

```
py -3.13 -I -B -m unittest discover -s tests -t . -p test_reply_fences.py -k Phase4CReplyTests -k test_recorded_phase_4c_reply_through_the_adapter
```

From 0.11.3 on, 4 tests pass. To see the defect, run the same command in a worktree of
`xagent-v0.11.2` into which this test file and the fixture have been copied: 3 tests fail and 1 has
an error. The Phase 4D report traces the run behind the fixture and lists what needs local evidence.

**Check for personal paths** before committing or sharing. This is a local check, with no hook or
service:
- Git Bash: `n="$(basename "$HOME")"; git grep -n -I -i -F -e "$n" -e "${n// /-}"`
- PowerShell: `$n = Split-Path $env:USERPROFILE -Leaf; git grep -n -I -i -F -e $n -e ($n -replace ' ','-')`

For a staged change, replace `git grep` with `git diff --cached | grep` (Git Bash). The check finds
the account name as it appears in paths. The Phase 4D report lists the known remaining occurrences,
including one that a quoted line break splits.

## 13. Versions (2026-12-20)

| Component | Version |
|---|---|
| xagent adapter / charter | 0.11.4 / v8 at user level (updated 2026-12-21, D166; 0.11.3 from 2026-12-20 before it, D158; 0.11.2 from Phase 4B); no copy installed in Agent-Lab since Phase 4D (D159) |
| Codex CLI | 0.178.0 (validated) |
| Antigravity CLI | 1.6.1 (in use since 2026-12-18; registry: validated 1.5.32 only; native refusal unexercised here, exercised once on Razer, D167) |
| Claude Code | 2.1.353 (VS Code extension); 2.1.332 (standalone) |
| Python | 3.13.17, standard library only, run as `py -3.13 -I` |
| Git / GitHub CLI | 2.56.1 / 2.106.0 |
| Microsoft Edge (render broker) | 159.0.4402.72 |

Machine-level installation records are kept outside the repository in
`C:\Research\Main PC\machine-notes.md`.

## 14. Working with the repository

```
X="$HOME/.claude/skills/external-agents/scripts/xagent.py"             # the installed adapter
py -3.13 -I -m unittest discover -s tests -t .                        # offline suite (662 tests, about 9 min)
py -3.13 -I -B tools/verify_install.py --target "$HOME/.claude/skills/external-agents" --ref xagent-v0.11.4
py -3.13 -I "$X" policy status                                         # governance consistency check
py -3.13 -I "$X" doctor codex                                          # health check, no model call
```

A change to `src/external-agents` reaches the installed copy only through the update procedure of
[§12](#12-installation-maintenance-and-recovery). There is no project-level reinstall any more. The
source adapter in Agent-Lab reads the pilot's records home, not the deployment's.

- **Calling the adapter.** Run it from Git Bash: Windows PowerShell 5.1 strips quotes from native
  arguments. A real `run` sends the brief to the provider and uses quota.
- **Branches and tags.**
  - `main` is the working branch. It is the only branch in the GitHub repository (public, D167) and its
    default, and it tracks `origin/main` (D161).
  - **History:** `permission-parity` was the working branch for 0.7.0–0.11.3. In Phase 4D, `main`,
    which was then at 0.6.0 (`74c3ece`), was fast-forwarded to it (D159).
  - **Retirement:** `permission-parity` was deleted locally and on GitHub on 2026-12-20, with no
    commit outside `main` (D161). Its whole history is in `main`. Earlier records keep its name as
    written.
  - Feature branches are merged with `--no-ff`; `xagent-0.11.2`, `xagent-0.11.3` and `xagent-0.11.4`
    were fast-forwarded on the user's instruction (D155, D158, D166). `xagent-0.11.4` is kept locally.
  - Annotated tags: `agent-lab-pilot-baseline` and `xagent-v0.11.1` (D153), `xagent-v0.11.2` (D155),
    `xagent-v0.11.3` (D158) and `xagent-v0.11.4` (D166; pushed on 2026-12-21, D167). History is never
    rewritten and tags are never moved.
  - The GitHub remote receives only what the user authorises, by explicit refs. It is public, so a
    push publishes: check for personal paths first (§12).
- **Kept out of Git:** runtime records, installed skill copies, the pilot's remaining evidence in
  `pilot/`, credentials and temporary files ([.gitignore](.gitignore)).
- **Run history.** Each run's records are in `runs/<date>/<run id>/` under its records home, indexed
  in `runs.jsonl`: `%LOCALAPPDATA%\xagent` for runs since Phase 4B, and Agent-Lab's `.runtime/` for the
  pilot. [§12](#12-installation-maintenance-and-recovery) explains how to read both. Other locations,
  and paths that older records name: [docs/pilot-closure.md](docs/pilot-closure.md) §10.6.

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Components, invocation path, detection, records, render broker, deployment |
| [docs/governance.md](docs/governance.md) | The three dimensions, origins of each limit, consistency reviews |
| [docs/pilot-closure.md](docs/pilot-closure.md) | The pilot's closure: baselines, validated versions, evidence, limitations, deployment prerequisites, how to return to the known-good state |
| [docs/decisions.md](docs/decisions.md) | Decision log with evidence |
| [docs/test-plan.md](docs/test-plan.md) | Test levels and the Phase 4 observation list |
| [docs/test-reports/](docs/test-reports/) | One report per phase and maintenance task |
| [docs/assessments/](docs/assessments/) | Codex feasibility; H6/H7/observability assessment; round 4 task status and cache; the Main PC engineering review after Razer V0–V4 |
| [CHANGELOG.md](CHANGELOG.md) | Version history 0.1.0–0.11.4 |
