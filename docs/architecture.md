# Architecture: Claude Code with external agents

Status: adapter 0.11.4 with charter v8 (tag `xagent-v0.11.4`), installed at user level (section 12,
D166), and on Razer, the validation machine, since 2026-12-22 (D167); no copy installed in Agent-Lab
since Phase 4D (D159). The sections below describe the design as
introduced; the render broker and H7 arrived in 0.10.0 (`ddcb449`).
History: Phase 3, 2026-12-16; Codex added in 0.6.0; operational permission parity in 0.7.0,
2026-12-17; change attribution 2 in 0.8.0; requirement timing and token accounting in 0.9.0. Governance policy: [governance.md](governance.md). Decisions and their evidence:
[decisions.md](decisions.md). Command-line contract: the skill's
[reference/adapter.md](../src/external-agents/reference/adapter.md). Tests: [test-plan.md](test-plan.md).

## 1. Purpose

Claude Code stays the user's only interface. When the user explicitly asks, it delegates work to an
external agent (currently Gemini 4 Neon through the Antigravity CLI, `agy`) and integrates the result.
The design keeps both harnesses independent, works across projects after one deployment, and can
take other agents later (for example Codex).

## 2. Roles and governance

The full policy is in [governance.md](governance.md). Three dimensions are kept apart:

1. **Unified operational permissions.** All agents work under one framework: the user's global
   CLAUDE.md and the user's other applicable instructions. A restriction applies to an external agent
   only if it would apply to Claude in equivalent circumstances, is one of the user's organisational
   allocations, or is a technical limit of the agent's own provider.
2. **Exclusive responsibility for the environment's infrastructure.** Claude alone administers Git,
   development environments, dependencies, shared tooling, agent configuration and integration, and
   the orchestration system itself. Other agents inspect it and refer their needs to Claude as
   requirements. A project's own deliverables (backend, databases, infrastructure code, CI pipelines,
   containers) are ordinary work for any agent.
3. **Centralised alignment and coordination.** Claude is the user's primary interface: it keeps the
   work aligned with the user, delegates, coordinates, resolves requirements and reports outcomes.
   Production roles (lead, implementer, reviewer, consultant, independent analyst) are assigned per
   task to any agent. Claude's coordinating role gives it no technical superiority.

The user holds final authority throughout. These principles apply to every external agent and every
project, not only to Agent-Lab.

**Genuine operational requirements.** An agent should not settle for a workaround just because it lacks
a permission, dependency, tool, resource, access or piece of information. It reports what would
materially improve correctness, functionality, performance or maintainability as a requirement.
Each requirement has two independent dimensions (charter v8, xagent 0.9.0, H1): an **importance** and a
**timing**, judged against the scope of the task the brief assigns.

| Importance | Meaning | Current (needed for the assigned task) | Future (needed for a later stage or task) |
|---|---|---|---|
| `blocking` | The work cannot be done properly without it | The agent pauses the affected work; `needs_input` (exit 11) | Recorded as a dependency of the later stage; outcome unchanged |
| `quality` | The agent could continue only with a workaround that materially compromises the result | The agent states the compromise, does not adopt the workaround on its own, continues unaffected work and pauses the affected part (exit 11), unless the user has already authorised that trade-off; `success_with_limitations` (exit 10) if it nevertheless completed | Recorded as a recommendation; outcome unchanged |
| `optional` | Would help; the result is sound without it | Reported; outcome unchanged | Reported; outcome unchanged |

The agent writes `[blocking, current]`, `[quality, future]` and so on. **A tag without a timing counts as
current**, and xagent never infers a timing from the item's wording, so an ambiguous requirement is never
moved to a later stage merely to avoid an interruption. When a completed run lists untagged blocking
items, a warning says so; Claude may treat them as future only when the agent's own text clearly places
them in a later stage, and says so in its report. Only current requirements affect the outcome and the
`repeated_requirement` alert; future ones are kept in the record (`requirements[].timing`,
`requirement_summary`, the index's `future_requirement_severities`). A pause, incomplete work, genuine
limitations, permission refusals and the adapter's own agent-CLI requirement (always current) keep their
effect whatever the timing of the requirements.

Claude resolves a current requirement within its authority (for example `continue --add-dir`, a
dependency installed under the user's rules, a step the agent's CLI cannot do, an answer) or escalates
it to the user, then resumes the same conversation with `continue`. Exit 11 starts coordination with
Claude, not automatically with the user: Claude resolves within the existing authorisations, adopts a
technically equivalent alternative only on evidence, and accepts no material reduction in the agreed
quality or methodological standards unless the user has already authorised that trade-off. At the
start of the next stage of the same task, Claude revisits the earlier stage's future requirements;
those the new stage needs are now current. Technically equivalent alternatives remain the agent's own
decision.

## 3. Components

```
User ── natural language ──▶ Claude Code  (interface, orchestrator, integrator)
                               │ skill "external-agents": interprets the request,
                               │ writes the brief, chooses the pattern, integrates the result
                               │ 1. brief → a file          (file tool: no shell involved)
                               │ 2. adapter → Git Bash      (only flags and paths on the command line)
                               ▼
                  xagent.py + xagent_lib/  (Invocation Adapter: Python 3.10+, standard library only)
                    registry → driver → direct process start (no shell)
                    charter + Environment section + brief → prompt → argv, file or stdin
                    timeouts · output reading · limitation detection · run record (written as it arrives)
                               ▼                                        ▼
                  agy.exe (driver agy)                     codex.exe (driver codex, CODEX_HOME isolated)
                  separate harnesses: own sign-in and own configuration, never modified by xagent
                               ▼                                        ▼
                  Gemini 4 Neon                            OpenAI Codex (gpt-6.3-astra by default)
```

Codex was added in Stage 2 of its integration (2026-12-17) and validated live in Stage 3 the same
day: see §10, [assessments/2026-12-17-codex-feasibility.md](assessments/2026-12-17-codex-feasibility.md)
and [test-reports/2026-12-17-codex-stage-3.md](test-reports/2026-12-17-codex-stage-3.md).

| Component | Location (deployable unit) | Responsibility |
|---|---|---|
| Delegation skill | `src/external-agents/SKILL.md` + `reference/` | Recognise explicit requests, choose a collaboration pattern, write self-contained briefs, coordinate exchanges, resolve requirements and resume conversations, integrate, verify and report |
| Invocation Adapter | `src/external-agents/scripts/xagent.py` (entry) and `scripts/xagent_lib/` | Reliable invocation, prompt handling, model and access selection, workspace parity, timeouts, JSON parsing, error, limitation, requirement and handover reporting, chain diagnostics, governance consistency check, data authorisations, run records |
| Agent registry | `src/external-agents/config/agents.json` | Agent names, providers, drivers, executables, allowed models, access profiles, defaults, validated CLI versions, coordination thresholds |
| Operating charter | `src/external-agents/config/charter.md` | The user's rules, roles, reserved responsibilities and the reply format, added to every task |
| Policy configuration | `src/external-agents/config/policy.json` | Which files the consistency check watches (the global CLAUDE.md and its imports) |
| Installer | `tools/install.py` (Agent-Lab only, not part of the skill) | Copies the skill to a project or to user level, with a SHA-256 manifest; update and removal touch only what it installed |
| Pilot marker | `Agent-Lab/xagent.pilot.json` (not part of the skill) | Makes every command run from the pilot use `Agent-Lab/.runtime` |

The folder `src/external-agents/` is self-contained: no path in it refers to Agent-Lab.

**Adapter modules** (Phase 1.5; one module per responsibility, in dependency order):

| Module | Responsibility |
|---|---|
| `xagent.py` | Entry point only: puts its own folder first on `sys.path` (needed under `-I`), switches off bytecode writing, calls `cli.main` |
| `common` | Constants, exit codes and the process exit status of each mode (0.11.0), `XagentError`, UTF-8 input/output helpers |
| `drivers/` | Provider-specific invocation and output reading: `base` (the `Driver` interface and the normalised `AgentReport`), `agy` and `agy_transcript` (Neon), `codex` and `codex_events` (Codex), the `DRIVERS` registry |
| `config` | Agent registry and operating charter |
| `process` | Executable lookup, the agent's environment, Windows Job Object, `run_process` (stdin, output recorded as it arrives, interruption), the record of leftover processes |
| `diagnostics` | Reply sections, task status, requirements, denial heuristics, stderr, read-only command detection (agent-neutral) |
| `governance` | Git snapshots, change events, and the governance findings drawn from their attribution |
| `attribution`, `pathmatch` | Change attribution 2 (0.8.0, the fix of H5): per changed file, the class its evidence supports; canonical path comparison (agent-neutral) |
| `concurrency` | Runs that overlapped in time, files more than one run claims, `xagent changes` |
| `workspace` | Workspace parity: Claude's additional directories, the Environment section |
| `storage` | The records folder (`XAGENT_HOME`, pilot marker, default), run ids, run folders, `runs.jsonl` |
| `policy` | Governance consistency check (digests, baseline, review, diffs) and standing data authorisations |
| `readers/` | Native subagents from each CLI's own records, read-only (0.10.0, H3): `codex_threads` (Codex's state database; from 0.11.0 also the main thread's own requests), `agy_children` (agy's child transcripts); reusable by the future Monitor (§9.1) |
| `cache` | Read-only cache diagnostics (0.11.0, D142): the provider-neutral request shape, per-request figures by the driver's usage semantics, low-cache requests with the facts beside them, the check against the run's accounting, the usage alert's cache context; reusable by the future Monitor |
| `render/` | The run-scoped render broker and Claude's direct renders (0.10.0, H6, §8.1): `request` (validation of untrusted requests), `browser` (headless Edge), `core` (one render), `broker` (the spool), `client` (the agent's side, copied into the spool), `integration` (its place in a run) |
| `runner` | One run from specification to result, including the outcome decision |
| `cli` | The commands |

## 4. Invocation path

1. Claude writes the brief with its file tool (into the session's scratch folder). The prompt text never
   appears on a command line, so neither PowerShell's quoting bug nor shell expansion can alter it.
2. Claude runs `py -3.13 -I <skill>/scripts/xagent.py run neon --brief-file <path>` through the Bash
   tool. Only flags and paths appear on that command line.
3. The adapter builds the prompt: **charter + Environment section + brief** (or, for `continue`, a short
   follow-up note, an "Environment update" if `--add-dir` granted new directories, and the brief).
4. The adapter starts `agy.exe` directly with an argument list. Python quotes the arguments for
   Windows' standard rules; no shell is involved.
   - If the command line would exceed the Windows limit (32,767 UTF-16 code units; the adapter uses a
     30,000 margin, measured after quoting), the prompt goes to `prompt.md` in the run folder. Neon then
     receives a short pointer to it, and the folder is added with `--add-dir` (*file transport*).
5. Fixed `agy` flags:
   - `--output-format json`;
   - `--print-timeout <timeout>s`;
   - `--model`;
   - the access profile's flags;
   - `--conversation <id>` for follow-ups.

   `--disable-slash-commands` is set per access profile. agy 1.5.32 applies `--mode plan` through
   slash-command expansion, so the `read-only` profile must leave expansion on (live C1). But agy
   also expands a slash command written at the start of any line of the prompt: a `/plan` line in a
   brief injected plan-mode instructions (live P3-L1). So the `develop` profile turns expansion off,
   and for `read-only` runs the adapter warns about prompt lines that start with "/". A prompt that
   starts with "/" or "!" also gets a one-line guard.

### Workspace and access

- **Workspace (default):** the Git top level of Claude's current directory, otherwise the current
  directory. This is the shared project workspace; `--workspace` overrides it. Already-authorised extra
  directories are passed with `--add-dir`.
- **Parity before the run (Phase 1.5).** Equal access is set up in advance rather than only detected
  afterwards:
  - the directories Claude Code is configured to use besides the project
    (`permissions.additionalDirectories` in Claude's user settings and in the project's
    `.claude/settings.json` and `settings.local.json`) are passed to Neon as `--add-dir`. The settings
    are only read. `--no-inherit-dirs` switches this off;
  - the first prompt carries an **Environment section**: operating system, workspace, Git branch, extra
    directories, the project's instruction files (`CLAUDE.md`, `.claude/CLAUDE.md`, `AGENTS.md`,
    `GEMINI.md`; governance revision), the project's virtual-environment interpreter, the base
    interpreter by path, the driver's notes on what the agent's own CLI cannot do under the access
    profile, labelled as limits of the CLI rather than rules of the user (Phase 2, relabelled in the
    governance revision), and the instruction to report a requirement rather than work around missing
    access, tools or packages;
  - `continue --add-dir` grants further directories in the middle of a task, for example to resolve a
    requirement;
  - `continue` and `retry` keep a run's directories and add those that Claude's settings authorise
    since the task began, announcing them; `retry --add-dir` passes a directory granted meanwhile to
    another agent of the task (0.7.0, D91);
  - changes in the additional directories are tracked and attributed like the workspace's (§5);
  - effective access was verified live in Phase 2 (table below).
- **Access profiles** are defined in the registry, and each is an allow-listed set of `agy` flags:

| Profile | `agy` flags | Use |
|---|---|---|
| `develop` (default) | `--mode auto --sandbox --disable-slash-commands --settings {"permissions":{"allow":["read_url(*)"]}}` | Ordinary development. Validated live in Phase 2 (agy 1.5.32): see below. The `--settings` part (0.7.0, D89) gives the sandbox network; to be confirmed live |
| `read-only` | `--mode plan --sandbox --settings {"permissions":{"allow":["read_url(*)"]}}` | Tasks whose deliverable is analysis only (verified headless on 2026-12-14) |

- **Profile flag allow-list:** `--mode` (`plan`, `accept-edits`, `auto`), `--sandbox`, `--effort`,
  `--agent`, and `--settings` (inline JSON; since 0.7.0 only permission rules, and as allow rules only
  `read_url(...)`, so a profile can open network access but never weaken the sandbox or approvals).
- **Never allowed, whatever the registry says:** `--dangerously-skip-permissions`, `--continue`,
  `--remote-agent` and any other flag outside the allow-list.

**Effective access under `develop`** (live, agy 1.5.32, Windows 11, 2026-12-16; P1, P2, P2b, H9). These are
provider limits, not policy ([governance.md](governance.md) §2.3): agy's auto mode, the only mode that
runs commands headless without approval, depends on its terminal sandbox.

| Operation | File tools | Sandboxed terminal |
|---|---|---|
| Read and write in the workspace and `--add-dir` folders | yes | yes |
| Run the project's tests with its `.venv` interpreter | — | yes |
| Read files elsewhere (user profile, `%TEMP%`) | **yes, without asking** | profile: no ("Access is denied") |
| Overwrite a file elsewhere in the user profile | **auto-denied; the turn ends** | no |
| Create a new file elsewhere in the user profile | yes (agy's "non-replacing addition on a safe path") | no |
| Write under `%TEMP%` | yes | yes |
| Git commands that write to the repository (`git add`, `git commit`) | — | no (`.git/index.lock`: permission denied) |
| Network | — | no (name resolution fails); since 0.7.0 the profiles allow every domain for URL reading, which agy documents as opening the sandbox's outbound network (to be confirmed live). Since then, on Razer with agy 1.6.1 (D167): HTTPS through the host's Python 3.13 (`urllib`) succeeded in V4; in V1, PowerShell's `Invoke-WebRequest` failed on TLS trust while the same command succeeded under Codex. Not confirmed in general (R-GOV-05) |
| `py` launcher | — | finds no Python (registry blocked); the interpreter works by path |

Consequences built into the adapter: the Environment section states these limits and names the
interpreters by path, and the charter (since v3) asks the agent to report a requirement instead of
attempting an action that would be refused (live P3: it did). Claude compensates for such a limit by
doing the step on request. Git writes are blocked by the sandbox itself, which backs up the reservation
for Claude but is not relied on. Dependency installation was blocked too while the sandbox had no
network; since 0.7.0 it is reserved by instruction and detection only, for Neon and Codex alike (D94).

## 5. Governance: instruction, detection, limits

**Instruction.** The charter (`config/charter.md`, version 7) is placed before every brief. It sets out:
- the roles: Claude's organisational duties, the agent's role as set in the brief, its own judgement,
  tools and subagents, and how disagreements are settled;
- the common rules, which bind every agent, Claude included, and the project instruction files;
- the infrastructure reserved for Claude, and what a project delivers, which is not reserved;
- how to report requirements, and when to pause (section 2);
- a fixed reply format: Status, Summary, Files changed, Commands run, Requirements, Limitations and
  Open questions. (Version 1's "Infrastructure requests" is still read, as requirements of unspecified
  severity.)

**Detection.** After each run the adapter compares two Git snapshots of the workspace, taken before and
after the run, plus the files changed by any commits made during the run. These are governance events:
- HEAD moved;
- the current branch or references changed;
- the repository's Git configuration or hooks changed;
- an environment directory (`.venv`, `venv`, `env` with `pyvenv.cfg` or `conda-meta`, or
  `node_modules`) changed;
- reserved infrastructure files changed, reported by category: agent configuration (`.claude/`,
  `.gemini/`, `.agents/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`), Git configuration (`.gitignore`,
  `.gitattributes`, `.gitmodules`), dependencies (`requirements*.txt`, lock files, `environment*.yml`),
  development environment (`.python-version`, `.devcontainer/`) and shared tooling
  (`.pre-commit-config.yaml`);
- any file changed during a `read-only` run;
- files of the orchestration system itself, by location (the running skill folder and the source
  folder its install manifest names), wherever they are (0.7.0).

**Additional directories (0.7.0, D92).** Each additional directory is compared as well, with the same
events and attribution: inside a Git repository by a Git snapshot limited to that directory (plus the
repository's Git state), otherwise by file metadata only (path, size, modification time; no file
contents; at most 20,000 files, else reported as not tracked). Directories inside the workspace's
repository or inside another listed directory, and the adapter's own records, are not scanned again.
Results are in `workspace_changes.additional_dirs`, and findings name their directory.

A project's own deliverables are not events: `.github/` workflows, containers, infrastructure code and
the like (governance revision; before it, `.github/` and all manifests were flagged). Project manifests
(`pyproject.toml`, `package.json`, `setup.py`, `setup.cfg`) that the agent changed give a *warning* to
check their dependency sections, never a limitation.

**Attribution (attribution 2, xagent 0.8.0).** Claude, the user and other agents may work in the
workspace at the same time, so a file that changed during a run (observed) is not the agent's by
default. Each driver turns its CLI's record of the run into *actions* (`attribution.Action`: kind
`file_edit`, `command`, `tool` or `record`; outcome `succeeded`, `failed`, `not_run` or `unknown`; the
paths or command; the working directory). The shared, provider-neutral `attribution` module then gives
every changed file one class:

| Class | Evidence | Reported as (for a governance event) |
|---|---|---|
| `agent` | A successful structured file modification names the file's exact canonical path (Codex: completed `file_change`; Neon: `write_file`/`edit_file` whose result step succeeded) | Governance limitation (exit 10), with the evidence |
| `possible` | Weaker evidence only: a state-changing command naming the file, a folder strictly inside the workspace or an additional directory that holds it (narrowed to the subfolders the same text names), or a matching wildcard; a file tool without a recorded result; an unknown tool or record; the agent's report (only the part of a line naming the change) | Governance limitation, marked as weaker evidence to check |
| `unknown` | No evidence, and the record is missing or incomplete (for example, subagents worked) | Governance limitation (conservative) |
| `unattributed` | No evidence in a complete record | Warning ("check before crediting it"); not a limitation |

Git and package events are the agent's when one of its commands that ran (not a declined one), or its
report, is such a command. Paths are compared as canonical absolute paths: Unicode NFC, `.` and `..`
resolved, separators and doubled backslashes from shell or code quoting normalised, case-insensitive
on Windows, relative paths resolved against the action's working directory and any directory it
switches to (`cd`, `Set-Location`, `-C`). The read-only parts of a command (split at `;`, `&&`, `||`,
`|` and new lines) are dropped. Never evidence: a bare file name (the cause of H5), an assigned folder,
a timestamp, a read, tool output, prose or thinking, the brief, or the fact that a file changed during
the run. Failed or declined modifications are kept as `attempts`. Each piece of evidence is kept in the
record (`files`), with the word that matched (`named`) and how (`exact`, `directory`, `pattern`,
`suffix`), so a later reader (Claude, the user, a future monitor) can check every decision.

**How outcomes are tied to actions.** An outcome counts only if it is reliably the action's own;
each piece of evidence records how it was tied (`pairing`). Codex's event stream carries item ids, and
a `file_change` or command item holds its own status (`id`). agy's transcript carries no tool-call
identifiers (none in the 373 calls of the 15 conversations xagent's records reference): a step lists
its calls, and one result step per call follows, in the calls' order. `agy_transcript.pair_results`
uses that order only after checking it: one result per call, numbered directly after the call step,
and no result contradicting its call (only a command's result has an `exit_code`; an `edit_file` result
or a denial names its own file). A step that fails a check is `unpaired`. Within a step, results
without an `exit_code` could in principle be exchanged, so their outcomes are used only where no
exchange could change which call succeeded: all the same (`order`), or a file tool's result that names
its own path where nothing else in the step could (`path`); otherwise `ambiguous`. A single call is
`single`. An `unpaired` or `ambiguous` outcome is `unknown`: the file can be `possible`, never `agent`.
In the 15 conversations no step was unpaired; of 53 file edits, 30 were tied by path, 14 by order and
9 as single calls; 14 calls were ambiguous, none of them a file edit (reads of missing files beside
successful ones, a background command, a refused read-only listing). The transcript summary reports `pairing` and any `unpaired_steps`.

`agent` means that the agent's own action changed the file during the run, not that it wrote the
file's final contents alone. At the end of a run, `concurrency.annotate` finds the xagent runs that
overlapped it in the same project (from `runs.jsonl` and the run folders; their tracked folders
overlap) and records which files they also claim:
`shared` (both records hold a structured modification) or `ambiguous` (one of them only weaker
evidence). A run that finishes first lists those still running as `no_result_yet`; `xagent changes`
combines the finished records afterwards. Claude's and the user's own changes leave no record and
appear as `unattributed`. Records written before 0.8.0 are listed but their claims are not used.

H5 (DCGG LP pilot): 0.7.0 counted a changed path as the agent's when any of its forms, including the
bare file name, appeared in the agent's evidence, so concurrent agents were credited with each other's
`layout.json`, `study.js`, `README.md` and `NOTES.md`. Replayed on the pilot records with the new rules:
27 of the 74 paths credited then are unattributed now, 6 are `possible` (a script that copied the
whole `variants` folder), 41 are confirmed by structured edits; 16 PNG files written by a script that
named their folder, not credited then, are `possible`
([test report](test-reports/2026-12-17-h5-attribution.md)).

**Considerations for the DCGG LP Monitor** (recorded 2026-12-17, D101). These limits of attribution
matter for the Monitor's activity display and development history. They are not addressed now: no
filesystem monitoring, additional permission restrictions or new infrastructure.

1. *Claude's own activity and file modifications are outside xagent's direct observation.* xagent
   records only the runs it starts. Claude's (and the user's) edits appear in an agent run's record
   only as `unattributed` changes, and not at all between runs. The Monitor must not read
   `unattributed` as Claude's work; showing Claude's activity needs a source of its own.
2. *Native subagent activity remains partially observable.* Codex: the stream shows `spawn` items, but
   the subagents' actions, models and tokens are only in Codex's session files (D88). Neon: the
   `invoke_subagent` result names the subagent's conversation, which has its own transcript. Since
   0.10.0 (D121) xagent's readers follow both to every descendant after each run and record their
   models, efforts and usage (§9.1), but not their actions: runs with subagents still have incomplete
   attribution records, unexplained changes are `unknown`, and the agent's report is the only trace of
   its subagents' edits (`possible`).
3. *Script-generated files may lack direct attribution evidence.* A file written by a script, build
   or test tool that the agent ran is at most `possible` (when the command names the file, its folder
   or a matching wildcard), and `unattributed` when the command line names neither (paths built
   inside the script). In the pilot, 16 PNG files written by a script that named their folder were
   `possible`. The Monitor should show these classes as recorded, not promote them.
4. *Claude Code's native subagents as a possible source* (recorded 2026-12-18, D114). The user
   observed that Claude Code's native subagents expose an agent ID and a `SubagentHandback` event.
   This may give the Monitor a view of Claude's own delegated work (items 1 and 2), which xagent
   cannot observe. Not investigated. The future observability assessment should establish whether
   machine-readable session records hold subagent creation, parent-child relationships, completion,
   model selection, activity and token usage, and how reliably.
5. *Architectural preference: an independent, read-only Monitor* (recorded 2026-12-18 at the user's
   instruction, D125). The Monitor should read each provider's own records through provider-specific
   readers, as xagent's `readers/` do (D121), and eventually show parent-child relationships, agent
   lifecycle and activity, native model and effort, usage, the task and tool activity the records hold,
   and states that are unknown or unavailable as such. Where the evidence permits, it should
   distinguish native delegated subagents from internal provider helpers (for example agy's
   `invoke_subagent` children from its `run_workflow` workers, D122), and it must not create duplicate
   agent identities when a conversation or subagent is resumed. Monitoring stays operationally
   independent of task execution: a Monitor failure must not interrupt agents or their coordination.
   Not implemented: no Monitor, collectors or visual interface were built in the H7/H3/H6 maintenance
   task.
6. *Render activity* (0.10.0, H6). Each run with a render broker records every request, refused ones
   included, in its `render.jsonl` (time, agent, request, outcome, images, timing, blocked requests);
   Claude's own renders go to `<records>/render/direct.jsonl`. Previews an agent writes are ordinary
   files of that run (`possible`, basis `command`); the spool is never a deliverable.

**Limits of technical enforcement** (the rules are enforced by instruction; these limits are deliberate,
to avoid unnecessary complexity):

1. Under `develop` the sandbox happens to block Git writes from Neon's terminal (Phase 2, H9), so
   `git commit` fails there; until 0.7.0 it also had no network (P2b), so `pip install` failed too. This is a property of agy's
   sandbox, not a rule of ours: a profile without `--sandbox`, or a future agy version, would not block
   them, and nothing blocks Neon's file tools from editing an infrastructure file. The adapter detects
   such changes afterwards, and Claude handles the consequences.
2. Attribution rests on evidence of the agent's own actions. A change made without any trace in its
   record or report (a script that builds a path the command line does not show) is reported only as
   unattributed, and the record notes how many of its commands named no changed file. A command that
   names a file only to read or test it, inside a script, still gives `possible`; this errs on the side
   of reporting, but never as `agent`. Subagents' actions are not in the main record (Codex's stream,
   Neon's transcript), so runs with subagents are incomplete: unexplained changes are `unknown`.
3. Package installation is detected only coarsely: through the timestamps of environment folders inside
   the workspace. Installations elsewhere (user or global sites) are not seen.
4. Ignored files (for example `.runtime/`, `.venv/` contents) are outside `git status` and are not
   listed.
5. Optional hardening, evaluated in Phase 2 (H9) and not enabled: a session-only `--settings` deny rule
   (`command(regex:…git…commit…)`) refused `git commit` with "Matches user-configured deny rule". Unlike
   an auto-denial it did not end the turn, and the transcript showed it. It would enforce the
   reservation even without the sandbox, at the cost of maintaining command patterns. Not enabled
   (D38); withdrawn as a recommendation in the governance revision, still available if the user wants
   technical enforcement.
6. The subagents of an agent, and the orchestration system's own source code, are covered only by
   instruction ([governance.md](governance.md) §4).

## 6. Detecting soft denials and incomplete work

`agy` documents that headless runs *auto-deny* actions that need approval and still finish
successfully. Observed in Phase 2 (P2), it is worse: the turn **ends** at the denial, with status
`SUCCESS`, exit code 0, an empty response, a `denied_actions` field in the JSON and a notice on stderr;
the rest of the task is not done. The adapter therefore never trusts `status: SUCCESS` alone. It
combines several sources of evidence; any finding gives the outcome `success_with_limitations` and exit
code 10, and a turn ended by a denial gives `needs_input` (exit 11) with a blocking requirement in the
section `agent CLI` that names the denied action and step. Claude resolves it (for example with
`continue --add-dir`) or tells Neon to go on without it; the conversation resumes normally (P2b).
A denial by an explicit deny rule does not end the turn (H9).

| Basis | Source | Strength |
|---|---|---|
| `transcript` | `agy`'s per-conversation `transcript.jsonl`. A tool step (`GENERIC`) with status `ERROR` is a permission finding if its error says so (observed: "permission check failed … user denied permission for write_file(…)", "Permission denied for command(…). Matches user-configured deny rule."); other tool errors are counted in `transcript.tool_errors`. Other non-`DONE` steps (e.g. a `CANCELED` planner step at a timeout) are `step_incomplete`. Also the model that answered | Structured; step names observed in Phase 2 |
| `agent_json` | Denial-like fields in `agy`'s JSON (observed: `denied_actions`), an `error` field next to `SUCCESS`, an empty response | Structured |
| `stderr` | agy's auto-deny notice (observed: "… headless mode cannot prompt for, so it was auto-denied"), a mode or sandbox fallback warning | Text pattern |
| `agent_report` | The "Limitations" section required by the charter; also the Status and Requirements sections, which decide `needs_input` | Neon's own report |
| `heuristic` | Denial or inability phrases in Neon's prose. Code blocks and the reported sections are excluded | Text pattern; false positives are possible and are labelled as heuristic |
| `workspace_evidence` | The Git snapshots in section 5 | Structured |

If the transcript can't be found, the result carries a warning saying that denied steps and the model
could not be verified. If denied or blocked actions are found but there is no requirement for the
current task, a warning says to check whether the result relies on a workaround. It says what xagent
found: no reply, no Requirements section, only requirements for a later stage (with their number), or
none reported (0.11.4).

**Outcome precedence:** `failed` > `needs_input` (exit 11) > `success_with_limitations` (exit 10) >
`success` (exit 0). `outcome_reasons` explains every outcome other than `success`.

## 7. Errors

| Exit code | Meaning |
|---|---|
| 0 | Success with no findings |
| 10 | `success_with_limitations`: findings to review |
| 11 | `needs_input`: Neon paused or reported a current blocking requirement; resolve it and `continue` |
| 2 | Usage error |
| 3 | Refused by policy, or invalid registry |
| 4 | Agent CLI not found |
| 5 | Timeout |
| 6 | Agent CLI error (non-zero exit) |
| 7 | Output not valid JSON |
| 8 | Agent reported failure |
| 1 | Internal error |

- Each error states its basis (`confirmed` or `heuristic`), a suspected cause where one can be
  recognised (sign-in, quota, network, unknown model, unknown conversation, timeout), and whether a
  retry may help.
- The adapter never retries by itself.

## 8. Processes and time limits

- Timeouts have three layers:
  1. the CLI's own limit where it has one (`agy --print-timeout`; Codex has none);
  2. the adapter's clock (timeout plus `kill_grace_s`, default 30 s), which ends the whole process tree;
  3. a Windows Job Object with "kill on close". If the adapter itself is stopped (for example when Claude
     Code stops a background task), Windows ends the agent and everything it started.
- Ctrl+C or Ctrl+Break in the adapter's console ends the agent's process tree, writes a result with
  error `interrupted` (exit 130) and keeps the output received until then.
- When a run ends, processes the agent left running are also ended. They are recorded first
  (`leftover_processes`, with a warning). Only processes the agent CLI started are in the job; other
  processes on the machine, including the user's interactive `agy` sessions, are never ended.
- On Windows only `.exe` files are started. Batch files would bring back `cmd.exe` quoting.
- The current directory is never searched for the executable.
- Claude Code's foreground commands stop after 10 minutes. The skill runs short consultations in the
  foreground with `--timeout 480`, and implementation in the background (default timeout 1200 s for
  Neon, 1800 s for Codex); Claude is notified when a background run ends.

### 8.1 Rendering: the run-scoped render broker (0.10.0, H6)

The agents' terminal sandboxes (agy's and Codex's AppContainers) cannot start a browser: Edge's browser
process aborts there whatever the flags (H6 assessment). Visual work needs to see its result, so a run
started with `--render` gets a **render broker**, infrastructure administered by Claude and used equally
by every agent (and by Claude, directly).

```
agent CLI (sandbox)                       xagent process (outside the sandbox)
  terminal: python -I dcgg_render.py ──▶  <workspace>/.dcgg-render/<run-id>/requests/<id>.json
            (client, untrusted)              │  broker thread: validates (request.py), ticket check
                                             ▼
                                          render core (core.py) ── headless Edge (browser.py)
                                             │  temp profile, no network, CDP over pipes, job object
  client copies <id>-<n>.png to --out  ◀──   results/<id>.json (written last), <id>-<n>.png
  agent inspects the PNG with its own tools
```

- **Lifecycle.** The broker is two threads of the xagent process (work and heartbeat), started before
  the first workspace snapshot and stopped as soon as the agent CLI has ended, before the final
  snapshot, so a render can never outlive its run;
  there is no service, port, autostart or listener. Each render gets a new browser and a new temporary
  profile (`%TEMP%\dcgg-render\profile-*`), deleted after it. Profiles and spools that an abruptly
  ended xagent could not clean up are removed by a later broker's start once they are an hour old,
  counted from their creation.
- **Trust boundary.** Everything on the workspace side is untrusted: the client copy, request files and
  the agent's HTML and JavaScript. The broker validates each request itself (known fields, id, bounds,
  page type, canonical paths after links and junctions inside the workspace or an authorised directory,
  no device or UNC paths) and executes only xagent's own code: no shell, browser flags or URLs come
  from the request. The run's random ticket, passed only in the agent CLI's environment, identifies
  the requester: the client signs each request with it (HMAC-SHA-256), and the ticket itself never
  enters the shared spool (D134). The folder name proves nothing.
- **Host-side file access.** Paths from requests and from the page's own requests are resolved by
  trusted code that walks them one component at a time: network and device paths are refused before
  anything is opened, each link's target is checked before it is followed, and a page's file path is
  checked as text inside the root first. Render spools are never served (D133, D135).
- **Sizes and the device-pixel ceiling** (0.11.0, D147). The viewport is 64-3840 CSS pixels a side and
  at most 3840 x 2160 in area (4K UHD in either orientation; 0.10.0: 2048 a side); the default 1280 x 800
  is unchanged. Every image is bounded in device pixels (CSS size x scale): 4096 a side and 4096 x 4096
  in all, 0.10.0's maximum, so the wider viewport added no larger image and no scale or combination of
  sides passes it. The order of the checks puts the cheap ones first: signature, then numbers (the
  viewport's device pixels included), then paths; an element or canvas is checked before it is
  captured, every PNG after. What the model sees can be smaller than what was rendered: agy presents
  images at most 2000 pixels a side, Codex 0.178.0 passes 3840 x 2160 unreduced (adapter reference,
  "Rendering"); element captures are the means for detail.
- **Isolation of the browser** (measured, test report §3). Chromium's sandbox stays on (renderers run
  at untrusted integrity). DevTools runs over anonymous pipes. Three network layers: the page origin
  `https://dcgg-render.invalid/` is served by the core from the root only, and its Content Security
  Policy refuses other origins inside the page (reported among the console messages); any request that
  still leaves the page, workers' and frames' included, is failed by the interception and listed
  (`network.blocked`); the browser's proxy is a local port that xagent
  holds without listening, for every scheme and loopback too, and host names never resolve; WebRTC may
  not use UDP outside the proxy. Downloads are denied, pop-ups closed, dialogs dismissed. A job
  object bounds memory (4 GiB) and processes (40) and ends every browser process with the render or
  with xagent.
- **No stale success.** Results are named after a fresh request id, written last and atomically, and
  carry the request's SHA-256 and the broker's instance id; the client checks them and each image's
  hash, and deletes earlier images at its `--out` before submitting. A missing, stopped or silent
  broker (heartbeat older than 6 s) is reported at once (`no_broker`).
- **Heartbeat on Windows (0.11.1).** The broker rewrites `broker.json` every second by replacing it.
  Windows refuses that replace ("Access is denied") while another process has the file open, as the
  agent's client does once a second while it waits for a result. Only that replace is tried again,
  after pauses of 0.02, 0.05, 0.1 and 0.2 s; a render is never repeated. If every attempt fails, the
  temporary file is removed and the run's `render.warnings` says so (at most 20 warnings a run).
- **Records and attribution.** `render.jsonl` in the run folder; the result's `render` summary. The
  spool is ignored by Git (its own `.gitignore`) and by change attribution; previews the agent asks for
  are its files (`possible`).
- **Direct mode.** `xagent render` gives Claude the same checks, core and isolation, without an agent
  or a spool; output only into authorised folders or the temporary folder; logged in
  `<records>/render/direct.jsonl`.
- **Limits.** Windows and Microsoft Edge only. A `read-only` run cannot use it (its sandbox cannot
  write the request). One render at a time per run. Static pages and scripted page states through the
  query string only: no clicks, typing or general browser automation (outside the authorised scope).

## 9. Run records

- **Location:** `XAGENT_HOME` if set; otherwise the pilot marker's folder (`Agent-Lab/.runtime/`,
  ignored by Git) for every command run from the pilot, `doctor` included; otherwise
  `%LOCALAPPDATA%\xagent\` (a deployed copy finds no marker).
- **Policy records:** `policy/baseline.json`, `policy/reviews.jsonl`, `policy/reviewed/<sha256>.txt`
  and `policy/data-authorisations.json` in the same folder.
- **Contents:** one folder per run, `runs/<date>/<run-id>/`, holding:
  - `brief.md` and `prompt.md`;
  - `invocation.json` (command line with the prompt left out, model, effort, the agent's environment
    changes by name, versions, time limits);
  - `stdout.raw`, `stderr.txt` and `stdout.times.jsonl` (when each stdout line arrived), written as
    the output arrives, so they can be followed during a run and survive a timeout, an interruption or
    a stopped adapter;
  - `last_message.md` (Codex's own copy of its final message);
  - `response.md`;
  - `result.json`.
- **Index:** `runs.jsonl` gets one line per run and also serves as the error and anomaly log.
- **Retention:** nothing is deleted automatically. The agent CLIs' own conversation stores are never
  touched.

### 9.1 Token accounting (0.9.0, H3)

Each agent CLI reports usage in its own terms, and the result keeps that object unchanged (`usage`,
`conversation_usage`). For coordination, xagent derives one provider-neutral figure:

**threshold tokens = uncached input + output** (cached input excluded; reasoning counted once).

Cached input is the conversation's history read again from the provider's cache. It grows with every
turn of a long conversation, so counting it (as the old `total_tokens` did for Codex, whose input
includes it, but not for agy, whose input excludes it) made the figure neither comparable between
providers nor a measure of new work: the pilot's Codex conversations were 93–98% cached input, and
their old totals 11–33 times their threshold tokens. Each driver declares how its CLI's usage is to be
read (`UsageSemantics` in `tokens.py`):

| CLI | Input | Cached input | Reasoning | Threshold tokens | Basis |
|---|---|---|---|---|---|
| codex exec | `input_tokens` includes `cached_input_tokens` | subtracted | `reasoning_output_tokens` is inside `output_tokens` | (input − cached) + output = Codex's displayed total | Codex 0.178.0 source (`TokenUsage::blended_total`) |
| agy | `input_tokens` excludes `cache_read_tokens` | not subtracted again | `thinking_tokens` taken to be inside `output_tokens` | input + output = agy's `total_tokens` | Observed in 47 records (1.5.30–1.5.32); reasoning inference unconfirmed by documentation |

Where a reading contradicts the declared semantics (reasoning above output, cached above input), or a
provider's reasoning semantics are unknown, the figure errs on the high side and a note says so. A usage
object without input and output counts gives no figure (`available: false`), never an invented one.

Both CLIs report cumulative totals per conversation. A run's own figure is the difference to the totals
recorded after the conversation's previous run (`run_basis: difference`), and the conversation's figure
is the CLI's latest totals, which also cover earlier runs that reported nothing (a timeout). A run
without usage keeps the last known conversation figure, marked incomplete and naming the runs it leaves
out; totals that go down are taken to restart from zero and are added (which may overcount).

**Native subagents (0.10.0, D121–D122).** Neither CLI's figures include the native subagents its
agent starts (Codex: spawned threads, outside the exec stream; agy: `invoke_subagent` children, outside
its headless totals, re-checked for each conversation). After each run the driver's reader
(`xagent_lib/readers/`) follows the CLI's own records from the conversation to every descendant,
read-only, and returns each one's model, effort and cumulative usage. `token_accounting` keeps three
views: the agent's own (`run`, `conversation`), the subagents' (`subagents`: per child its cumulative
figure and its growth since the previous run's reading) and both together (`combined`). A reading is
`none`, `complete`, `partial` or `unknown`; anything but `none` and `complete` makes the combined
figure a lower bound, and the result says so. The readers are reusable by the future Monitor: they
take a conversation id and a record location and return a provider-neutral shape.

**Two-tier thresholds (D123).** On the conversation's combined figure: at the review threshold
(`conversation_threshold_tokens`, default 1,000,000, or `--usage-alert`) the `usage_review` alert asks
Claude to assess progress, remaining work, repetition and whether further consumption is justified,
and `continue`/`retry` need that assessment as `--usage-review` (recorded); at the approval threshold
(`conversation_limit_tokens`, default 2,000,000, or `--usage-limit`) the `usage_limit` alert asks for
the user's approval, and `continue`/`retry` need it as `--usage-approved` (recorded). The gate reads the
conversation's latest recorded figure, so it applies to the next continuation; a run already working
is bounded by its time limit. A threshold raised on a continuation applies from that run on. These are
operational alerts for runaway, looping or unexpectedly heavy work, not a financial cost and not
subscription quota consumption: providers meter those in ways xagent cannot see.

## 10. Extending to other agents

- **New agent on an existing CLI:** a registry entry.
- **New CLI:** a subclass of `drivers/base.Driver` in its own module, registered in
  `drivers/__init__.py` (the driver contract, Codex Stage 2). It declares:
  - `prompt_transport` (`argv`, with `prompt.md` for long prompts, or `stdin`), `ends_turn_on_denial`,
    `supports_effort`, `output_description`;
  - `check_profile_args` (allow-list of the flags an access profile may set) and `build_command`;
  - `read_output`, which turns the CLI's output and its own records into a normalised `AgentReport`
    (status, conversation id, response, error, usage and its scope, denied actions, limitations,
    evidence for change attribution, extra result fields);
  - `version` and `health` (no model tokens), optionally `preflight` (checks before a run that may
    refuse it), `before_run`, `error_line`, `stderr_findings`, `environment_notes` (the CLI's own
    limits, labelled as such) and `prompt_warnings` (text the CLI may interpret).

  The run flow, process control, records, governance detection, outcome decision and charter are
  shared. The governance principles apply to every agent unchanged; only its provider limits differ.
  The registry's `environment` and `environment_remove` set and remove variables for the agent CLI
  (`%VAR%` expanded where xagent runs).
- **Codex** (driver `codex`, Stage 2): the trusted `codex.exe`, started directly with
  `CODEX_HOME=%USERPROFILE%\.codex-cli` and without API-key variables; `codex exec --json` with the
  prompt on stdin; `resume <thread id>` after every option for follow-ups; a ChatGPT sign-in check
  before every run; model and effort checked against the registry, never substituted; the JSONL event
  stream read for status, usage, declined actions, file changes, model reroutes and subagents (main
  agent's view only; a subagent's model, effort, usage and actions are recorded as unavailable). Facts
  and limits: `src/external-agents/reference/agents/codex.md`.
- **CLI versions across providers** (a future harness maintenance consideration, D103; nothing is
  implemented now).
  - **Today:** each run records its agent CLI's version and compares it with the registry's
    `validated_cli_versions`. A version not in that list gives a warning with the registry's targeted
    `compatibility_checks` (D57); `xagent doctor AGENT` shows the same status without a model call.
    Automatic version changes are documented in the machine notes (D103).
  - **Observed:** the CLIs change differently.
    - agy updates itself, with no documented switch: 1.5.30 → 1.5.32 (2026-12-16), then
      1.5.32 → 1.6.0 (2026-12-17, 13 s after the start of a pilot run, which recorded 1.5.32).
    - The Codex CLI is installed at a fixed version with its update check off, and upgraded only by
      the documented procedure, with the user's approval.
    - The drivers rely on formats the providers do not document: agy's JSON envelope and transcript
      files; Codex's JSONL events and `resume`. A new version can change prompt transport, denial
      detection, usage, or the evidence behind change attribution.
  - **Already fail-safe:** an inconsistent agy tool-result pairing leaves outcomes unknown (D100); an
    unreadable or incomplete record makes unexplained changes `unknown`; unknown agy step types are
    kept as weak evidence (`possible`); unknown Codex event or item types are counted with a warning
    that the output format may have changed.
  - **Open questions, for later:**
    - when and how to validate a new version: during real tasks or by targeted checks, and at what
      cost;
    - whether and how a version can be held (an agy setting, if one is found, is the user's decision);
    - a per-version compatibility record for each CLI (validated or not, when, on what evidence);
    - how to treat a version that changes during a run;
    - how the DCGG LP Monitor should show each agent's compatibility status.

## 11. Delegation skill (implemented in Phase 3)

The skill is [SKILL.md](../src/external-agents/SKILL.md) with its `reference/` files:

- `patterns.md`: the collaboration patterns, defined by roles, which either agent can hold;
- `brief-template.md`;
- `adapter.md`: the command-line contract;
- `governance.md`: the rules travel with the skill to every project;
- `agents/neon.md`: Neon's models, access profiles and provider limits, with how to compensate.

**Activation.** The skill's description tells Claude Code to load it only when the user explicitly asks
to involve an external agent in the current task. It names examples and the cases that do not count:

- a question about Neon or the integration;
- a task that does not mention Neon;
- "do not involve Neon".

Tested live in six fresh sessions: 6 of 6 correct (P3 report). Inside the skill, a table repeats the
positive and negative cases.

**Patterns** (`reference/patterns.md`). Each is defined by roles, and the roles are interchangeable
between agents:

- consult;
- parallel work;
- independent analysis (by procedure: Claude writes its own analysis first and keeps its conclusions
  out of the brief; no sealing);
- challenge;
- Neon leads (with a plan first for complex work);
- Neon implements and Claude reviews;
- reciprocal review;
- subagents;
- negative.

**Procedure.** Interpret the request, then pre-flight:

- the data rule;
- reserved items;
- a plan where the user's rule needs one.

Then write the brief and invoke (foreground or background). Handle the result by exit code, resolving
requirements and resuming the same conversation automatically (`continue --purpose ...`). Integrate:
diff, tests, handovers and commit. Finally report with the accountability and explainability items of
governance §6.

**Stopping rules.** Claude consults the user when there is:

- a coordination alert;
- a cancellation by the user;
- a significant unresolved disagreement;
- an operation that needs the user's approval.

One peer-review round is the default, not a limit.

**Permission model (Claude Code side).**

- **Invoking a skill is itself a permission.** In `dontAsk` mode the Skill tool was refused until
  `Skill(external-agents)` was allowed (live P3).
- **The skill grants its adapter command.** Its frontmatter
  `allowed-tools: Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)` lets that command run
  without a prompt during the turn that invokes the skill. This was verified in `dontAsk` mode, where
  `${CLAUDE_SKILL_DIR}` was replaced with a forward-slash path. In the headless mechanics session M1
  the grant still applied to notifications that arrived while Claude was working in the same turn.
  In M1b Claude ended its turn while the run went on in the background; in the turn opened by the
  notification both `continue` and `run` were refused. **The grant lasts for the turn that loaded
  the skill**, so later turns need the settings rule below.
- **The command must stand alone.** A compound command (`... ; echo $?`) was refused, because every
  part needs permission. The skill therefore says to run the command on its own.
- **Pilot settings (retired in Phase 4D, D159).** During the pilot, `Agent-Lab/.claude/settings.json`
  allowed `Skill(external-agents)` and, for later turns (for example resuming after a background
  run's notification, or the user's next message), the adapter command
  `Bash(py -3.13 -I *external-agents/scripts/xagent.py*)`. There was no space before the last `*`:
  Claude writes the adapter path in quotes because the profile path contains spaces, so the command
  continues `xagent.py" run ...`, which a rule ending in `xagent.py *` does not match (T-perm4 and
  T-perm5, D67). The user-level installation uses the exact rule instead (section 12), in every
  project including Agent-Lab.
- **No other rules.** There are no `ask` rules and no deny rules on direct `agy` use.

**Research data.** This follows the provider-neutral rule in governance §5. Standing authorisations
are checked with `xagent data-auth check`.

## 12. Deployment (user level, Phase 4B)

Installed on 2026-12-20 (Phase 4B, D155): xagent 0.11.2 from tag `xagent-v0.11.2` (`302e95c`).
Record: [test-reports/2026-12-20-phase-4b.md](test-reports/2026-12-20-phase-4b.md). **Phase 4C:
partially verified** ([test-reports/2026-12-20-phase-4c.md](test-reports/2026-12-20-phase-4c.md)):
every functional check passed, and the reply-parser defect D-1 is corrected in 0.11.3, with D-2
([test-reports/2026-12-20-xagent-0.11.3.md](test-reports/2026-12-20-xagent-0.11.3.md)). **0.11.3 replaced
0.11.2 at user level on 2026-12-20** (tag `xagent-v0.11.3`, `332a63e`, fingerprint `e09ef57d…`; D158,
that report's section 9), by the installer's update path; the settings, governance baseline and
records were unchanged. **0.11.4 replaced 0.11.3 on 2026-12-21** (tag `xagent-v0.11.4`, `e9d3705`,
fingerprint `c1d3580f…`; D166, [test-reports/2026-12-21-xagent-0.11.4-deployment.md](test-reports/2026-12-21-xagent-0.11.4-deployment.md))
by the same path, after a verified backup of the installed copy (R-INS-01); the settings, governance
baseline and records were again unchanged. **On Razer**, the independent validation machine, the same
path replaced 0.11.3 with 0.11.4 on 2026-12-22, again after a verified backup; the installed copy
verifies against the tag (D167,
[test-reports/2026-12-22-xagent-0.11.4-razer-regression.md](test-reports/2026-12-22-xagent-0.11.4-razer-regression.md)).

- **Install:** `py -3.13 -I tools/install.py --user` copies the skill to
  `~/.claude/skills/external-agents/` with a manifest. `--uninstall` removes exactly those files. A dry
  run on an installed copy is an integrity check: it refuses and lists any file changed, deleted or
  added in place.
- **The manifest** records, per installation, the version, the time, the source folder and each
  file's SHA-256. The files and their package fingerprint are fixed for a version. The time and the
  source make the manifest's own digest differ in every installation.
- **The manifest's `source`** (the Agent-Lab folder `src/external-agents`) serves three purposes:
  - **provenance:** it records where the copy came from;
  - **governance maintenance:** SKILL.md §6 sends changes to the charter or the skill there, followed
    by a reinstall;
  - **change attribution:** the adapter treats that folder as part of the orchestration system, so an
    agent's change to it counts as reserved infrastructure (`governance.orchestration_roots`).

  This is a path comparison only. Runs read nothing from the folder and work whatever it holds. It
  should still hold the installed version, so that maintenance edits apply to the right source.
- **Permissions** (a user-level configuration change: the user's approval is required, and the file
  is backed up first), in `~/.claude/settings.json` `permissions.allow`:
  - `Skill(external-agents)`, so invoking the skill needs no prompt;
  - the exact adapter rule
    `Bash(py -3.13 -I "C:/Users/<you>/.claude/skills/external-agents/scripts/xagent.py" *)`.
    `<you>` stands for the Windows account folder. The rule is compared with the command text, so
    the path is written out in full, with an upper-case `C:` and forward slashes.

  The rule names the installed adapter only (D69; G3 of Phase 4A). It is required because the
  skill's own grant lasts only for the turn that loaded it (M1b). Without the rule, a resumption after
  a background run, or in a later turn, prompts or is refused. The pilot's wildcard rule was removed
  with Agent-Lab's project settings in Phase 4D (D159). Later turns match the rule outside auto mode
  (G6). The user verified this on 2026-12-20 in a fresh VS Code session in Manual mode (D160).
- **Run and policy records:** `%LOCALAPPDATA%\xagent`. A deployed copy finds no pilot marker, so
  `doctor` reports `no_baseline` until Claude has done the initial consistency review there
  (`policy accept`; done in Phase 4B).
- **Continuation across projects (0.11.2):** `continue` and `retry` are refused (`workspace_mismatch`)
  when called from outside the run's project. The exception is a call with `--workspace` naming that
  project, derived from the authorised task (G1).
- **Record of the change:** in `C:\Research\Main PC\machine-notes.md`.
- **Agent-Lab afterwards:** it stays the development source.
  - **Precedence:** a user-level skill overrides a project skill with the same name ("personal over
    project"), so the user-level copy is active in Agent-Lab sessions too.
  - **The 0.11.1 project copy** was kept through Phase 4C as the fallback (D154), then uninstalled in
    Phase 4D with the project settings (D159). The pilot history stays in `.runtime/` and is read
    through the source adapter, or through the installed adapter with `XAGENT_HOME` set for that one
    command.
- **Version changes:** while no xagent run is active, run the target version's own installer with
  `--user`. A forward update is installed from Agent-Lab's main checkout of the maintained branch, so
  that the manifest's `source` stays `Agent-Lab\src\external-agents`. A rollback to an earlier
  version runs from a worktree of its tag, which must then be kept while that version is installed.
  The installed files are checked against the tag with `tools/verify_install.py`. Until R-INS-01 is
  corrected, the installed copy is first backed up outside `~/.claude/skills/` and the backup verified,
  because the update path removes the installed copy before it moves the new one into place (0.11.4,
  D166). The step-by-step procedures (update, verification, rollback, restoring the retired project
  copy, reading history) are in README §12.
- **Not included in v1:** MCP, ACP, plugins, hooks and external orchestration frameworks.

**Production deployment requirements (user's decision, 2026-12-16; implemented by the Phase 4B
installation above, partially verified in Phase 4C, updated to 0.11.3 and then 0.11.4).**

- Agent-Lab stays the permanent development, testing and maintenance environment of the
  orchestration infrastructure. Development, experiments and upgrades happen there, independently
  of the production installation.
- After practical validation the production version is installed once at user level and is
  available in every project without project-specific configuration.
- The production adapter has a stable, trusted installation path. Where technically feasible, the
  Claude Code permission rule names that installed adapter exactly, instead of allowing any script
  whose path happens to end in the same folder and file names (the pilot rule
  `Bash(py -3.13 -I *external-agents/scripts/xagent.py*)` matches any such path).
- The location of the trusted adapter is distinct from the working directory of the delegated task.
- Machine-specific installation paths are resolved at deployment time, not written into the source.
- A validated new version may replace the production version, keeping the stable entry point and
  allowing rollback.
