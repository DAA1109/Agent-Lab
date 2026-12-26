# PaperCopter: architecture

Status (2026-12-26): this repository holds PaperCopter 0.12.0 with charter v10, the first formal release (tag
`xagent-v0.12.0`, D226). It is verified offline ([report](test-reports/2026-12-25-papercopter-0.12.0-candidate.md), D218), public
since 2026-12-25 (`9f9203b`, D219), and validated on Razer, the second computer
([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D220), and on the Main PC
([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), D224). It consists of part 1
(D168–D172), the corrections after the maintainer review (D184–D190), the framework that no longer depends on one
user's rules (D206, D207), the user's own shared rules (D208, D210) and, outside the skill, the `codex-lab` launcher
(D194), the new installer (D196–D199) and the standard configuration of the dedicated Codex environment (D200–D203).
Nothing here needs the DCGG LP Monitor or the material of its pilot, which is concluded (D204).
The Main PC has used 0.12.0 with charter v10 since 2026-12-26, installed at user level (section 12, D224); before that it had
0.11.4 with charter v8 (D166). Razer has had 0.12.0 since 2026-12-25; 0.11.4 was there from 2026-12-22 (D167) until its environment was reset on
2026-12-24. The development repository has had no installed copy of its own
since Phase 4D (D159).
The project's name is PaperCopter since 2026-12-24 (D212). Older passages and dated records call it Agent-Lab,
which is still the name of the folder it is developed in, or DCGG. How to install and use it:
[README](../README.md) and [deployment guide](deployment.md).
The sections below describe the design as introduced; the render broker and H7 arrived in 0.10.0 (`ddcb449`).
History: Phase 3, 2026-12-16; Codex added in 0.6.0; operational permission parity in 0.7.0,
2026-12-17; change attribution 2 in 0.8.0; requirement timing and token accounting in 0.9.0. Governance policy: [governance.md](governance.md). Decisions and their evidence:
[decisions.md](decisions.md). Command-line contract: the skill's
[reference/adapter.md](../src/external-agents/reference/adapter.md). Tests: [test-plan.md](test-plan.md).

## 1. Purpose

Claude Code stays the user's only interface. When the user explicitly asks, it delegates work to an
external agent (Gemini 4 Neon through the Antigravity CLI, `agy`, or OpenAI Codex through the Codex
CLI) and integrates the result. The design keeps the harnesses independent, works across projects after
one deployment, and can take further agents later.

**What belongs in this infrastructure** (the owner's principle, D181). A capability belongs here when it
remains useful independently of the application that originally requested it. Behaviour that serves one
application stays in that application. In doubt, a capability is built in the application first and moved
here only when another concrete use appears. Providing a capability is also separate from deciding when to
use it: reading token usage can be general, while polling it for a live display is the application's
matter.

**The product boundary** (the owner's decision, D205). The first formal release, PaperCopter 0.12.0, is a clean,
independently deployable multi-agent infrastructure that is tied to no application. It has four core responsibilities:

| Responsibility | What serves it here | Sections |
|---|---|---|
| Orchestration | Delegation on request, continued conversations, several agents in one project, requirements and handover | 4, 10, 11 |
| Governance | The common rules, the charter, the policy check, reserved responsibilities, the user's approvals | 2, [governance.md](governance.md) |
| Enforcement | Access profiles and the providers' sandboxes, the checks and gates before a launch, Restricted Mode. Section 5 says what rests on instruction only | 4, 5, 10 |
| Essential monitoring and operational visibility | Run records, change attribution, the detection of refusals, usage accounting, provider briefs, `doctor` | 5, 6, 9, 10 |

Deployment, compatibility validation, diagnostics, testing, recovery and maintenance support these four. So do general
services such as the render broker (section 8.1).

- **Complete by itself.** The infrastructure stays complete and useful without any application built through it. An
  application uses the available records and adapts to these interfaces, not the reverse.
- **Verifiable by itself.** A release candidate can be checked without the DCGG-Monitor repository, the pilot's
  application and images, private evidence or run records, and any folder or development material of one application
  or one computer. External prerequisites and deliberately isolated test environments are legitimate
  ([test plan](test-plan.md)).
- **New proposals** are measured against this boundary: which of the four responsibilities does the capability serve,
  and is it useful apart from the application that asks for it? No abstraction is built for applications that do not
  exist.

**Which findings are corrected, and when** (the owner's decision, D191). From 2026-12-24, the priority of a
finding says what happens to it:

| Priority | Meaning | Consequence |
|---|---|---|
| P0 | Core functionality unavailable, serious security exposure, data loss or corruption | Immediate attention |
| P1 | Material failure of core functionality under ordinary supported use | Prioritised correction |
| P2 | Localised defects, non-critical functional limitations or problems with reasonable workarounds | Backlog |
| P3 | Rare edge cases, theoretical risks and maintainability improvements | Backlog |

- **The backlog** is the open P2 and P3 entries of the two findings registers, apart from those that D180
  schedules or that a decision of the owner prioritises separately: the
  [engineering review](assessments/2026-12-21-main-pc-engineering-review.md), section 6.2, and
  the [maintainer review](assessments/2026-12-23-infrastructure-maintainer-review.md), section 9.1. There is
  no separate list. A backlog entry does not become a release requirement by itself. Entries that concern only the
  DCGG LP Monitor are not part of it (D204).
- **Further defensive behaviour** is weighed before it is built: how often the case occurs in practice, what
  it causes, how complex the change is and what it costs to maintain in the long term. Corrective
  maintenance does not keep growing to cover ever less likely combinations of exceptional conditions.
- **Judgement stays.** Claude keeps its independent engineering judgement and brings a genuinely material
  finding to the owner, whatever its entry says.

Findings graded before that date keep the criteria of the engineering review, section 6.1.

**Agent discretion is an architectural capability** (the owner's principle, D209). It stands beside minimal
sufficient engineering (section 10), which the rule on further defensive behaviour above applies.

PaperCopter treats agent reasoning, contextual understanding, semantic interpretation and discretion as first-class
architectural capabilities. The intelligence and agency of the participating agents form part of the underlying
infrastructure on which PaperCopter is built. Agents are entrusted with interpreting instructions, resolving
ambiguity, adapting to unfamiliar circumstances and exercising independent judgement within established boundaries.

Developers and maintainers account for these capabilities when they determine which responsibilities require
deterministic implementation and which can be delegated through natural-language instructions, shared operating
principles and agent coordination:

- They avoid unnecessarily reproducing agent reasoning through hard-coded application logic, exhaustive condition
  matching, speculative abstractions or increasingly complex exception handling.
- Deterministic engineering provides the reliability, integrity, enforcement and operational visibility necessary to
  support agent autonomy.

Before introducing additional programmatic logic, they consider:

1. Can an appropriately instructed agent reasonably resolve this situation through its own judgement?
2. What are the consequences if that judgement is occasionally wrong?
3. Can existing governance, monitoring, approval and escalation mechanisms adequately manage those consequences?
4. Does the benefit of deterministic implementation justify its long-term complexity and maintenance cost?

The guiding principle is:

> Prefer semantic instructions where sufficient, and programmatic safeguards where necessary.

It informs architecture decisions, feature proposals, maintenance reviews and the order of the backlog. It is a way of
judging, not a decision gate or a mandatory procedure, and calls for no refactoring of what exists. It does not weaken
existing functional contracts, governance boundaries, mandatory reporting, monitoring, permission controls or integrity
requirements. It does not justify replacing established, tested engineering safeguards with behavioural instructions.

## 2. Roles and governance

The full policy is in [governance.md](governance.md). Three dimensions are kept apart:

1. **Unified operational permissions.** All agents, Claude included, work under one framework: the
   charter's common rules, which the user has adopted, the user's own shared rules, if there are any (from
   0.12.0), the project's instructions and the user's own for the task. A restriction applies to an external
   agent only if it would apply to Claude in equivalent circumstances, is one of the user's organisational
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

The user holds final authority throughout. These principles apply to every external agent and in every
project.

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

*Known gap, 2026-12-26 (R-RUN-14, provisional).* The outcome describes the run, not the whole task. After an ordinary
follow-up that did not mention it, an approval that was still open was no longer listed, with both providers; the run
ended as `success`. Nothing was done without approval. Before a task is called finished, look at the requirements of the
conversation's earlier runs too. Coordination instructions are the preferred first remedy (D220).

## 3. Components

```
User ── natural language ──▶ Claude Code  (interface, orchestrator, integrator)
                               │ skill "external-agents": interprets the request,
                               │ writes the brief, chooses the pattern, integrates the result
                               │ 1. brief → a file          (file tool: no shell involved)
                               │ 2. adapter → Git Bash      (only flags and paths on the command line)
                               ▼
                  xagent.py + xagent_lib/  (Invocation Adapter: Python 3.13, standard library only)
                    registry → driver → direct process start (no shell)
                    charter + shared rules + Environment section + brief → prompt → argv, file or stdin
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
| Operating charter | `src/external-agents/config/charter.md` | The framework the user adopts for every agent: the common rules, roles, reserved responsibilities and the reply format. It opens every new conversation with an external agent (section 5) |
| Shared rules (0.12.0, optional) | `rules/papercopter-shared.md` in the Claude configuration folder: the user's own file, not part of the skill | The user's own rules for every agent, sent after the charter as they were reviewed ([governance.md](governance.md) §2.6) |
| Policy configuration | `src/external-agents/config/policy.json` | Which files the governance check watches besides the charter: the user's global CLAUDE.md and shared rules, both optional, and their imports. It marks the shared rules as the only one that is sent; a change of this mark needs a review too (D210) |
| Installer | `tools/install.py` (in the repository only, not part of the skill) | Copies the skill to a project or to user level, with a SHA-256 manifest; update and removal touch only what it installed. From 0.12.0 a failed update is undone, and `--user --setup` also makes the dedicated Codex environment and deploys the launcher (§12) |
| Standard Codex configuration | `examples/codex-cli/config.toml` (in the repository only, not part of the skill) | What the set-up puts into a dedicated Codex environment that has no `config.toml` (0.12.0, §10, §12) |
| `codex-lab` launcher | `tools/codex-lab/` (in the repository only, not part of the skill) | The user's entry to the dedicated Codex environment in a terminal: interactive work and sign-in (§10). Built on each computer. It and xagent never start each other |
| Pilot marker | `xagent.pilot.json` in the repository's folder (not part of the skill) | Makes every command of the source adapter use the repository's `.runtime`, apart from the records of the installed skill. Only its name comes from the pilot (D204) |

The folder `src/external-agents/` is self-contained: no path in it refers to a particular checkout.

**Adapter modules** (Phase 1.5; one module per responsibility, in dependency order):

| Module | Responsibility |
|---|---|
| `xagent.py` | Entry point only: puts its own folder first on `sys.path` (needed under `-I`), switches off bytecode writing, calls `cli.main` |
| `common` | Constants, exit codes and the process exit status of each mode (0.11.0), `XagentError`, UTF-8 input/output helpers |
| `tokens` | Token accounting (0.9.0, H3, §9.1): how each CLI's usage is read, threshold tokens, the review and approval thresholds (agent-neutral) |
| `drivers/` | Provider-specific invocation and output reading: `base` (the `Driver` interface and the normalised `AgentReport`), `agy` and `agy_transcript` (Neon), `codex`, `codex_events` and `codex_environment` (Codex; the last one shared with the set-up and the live render check), the `DRIVERS` registry |
| `config` | Agent registry and operating charter |
| `process` | Executable lookup, the agent's environment, Windows Job Object, `run_process` (stdin, output recorded as it arrives, interruption), the record of leftover processes |
| `diagnostics` | Reply sections, task status, requirements, denial heuristics, stderr, read-only command detection (agent-neutral) |
| `governance` | Git snapshots, change events, and the governance findings drawn from their attribution |
| `attribution`, `pathmatch` | Change attribution 2 (0.8.0, the fix of H5): per changed file, the class its evidence supports; canonical path comparison (agent-neutral) |
| `concurrency` | Runs that overlapped in time, files more than one run claims, `xagent changes` |
| `workspace` | Workspace parity: Claude's additional directories, the Environment section |
| `storage` | The records folder (`XAGENT_HOME`, pilot marker, default), run ids, run folders, `runs.jsonl` |
| `policy` | Governance consistency check (digests, baseline, review, diffs), the text of the user's shared rules as that check found them, and standing data authorisations |
| `readers/` | Native subagents from each CLI's own records, read-only (0.10.0, H3): `codex_threads` (Codex's state database; from 0.11.0 also the main thread's own requests), `agy_children` (agy's child transcripts); independent of the runner, so other tools can use them (§9.1) |
| `cache` | Read-only cache diagnostics (0.11.0, D142): the provider-neutral request shape, per-request figures by the driver's usage semantics, low-cache requests with the facts beside them, the check against the run's accounting, the usage alert's cache context; independent of the runner as well |
| `render/` | The run-scoped render broker and Claude's direct renders (0.10.0, H6, §8.1): `request` (validation of untrusted requests), `browser` (headless Edge), `core` (one render), `broker` (the spool), `client` (the agent's side, copied into the spool), `integration` (its place in a run) |
| `compat` | CLI compatibility (0.12.0, D168, §10): the identity of the build in use, the checks before each launch, evidence and confirmed breaks per build, Restricted Mode, targeted rechecks, the provider brief |
| `runner` | One run from specification to result, including the outcome decision |
| `cli` | The commands |

## 4. Invocation path

1. Claude writes the brief with its file tool (into the session's scratch folder). The prompt text never
   appears on a command line, so neither PowerShell's quoting bug nor shell expansion can alter it.
2. Claude runs `py -3.13 -I <skill>/scripts/xagent.py run neon --brief-file <path>` through the Bash
   tool. Only flags and paths appear on that command line.
3. The adapter builds the prompt: **charter + the user's shared rules, if any + Environment section +
   brief** (or, for `continue`, a short follow-up note, an "Environment update" if `--add-dir` granted new
   directories, the shared rules if they are new, changed or withdrawn, and the brief). A `retry` outside a
   conversation sends the complete first message again.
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
| `develop` (default) | `--mode auto --sandbox --disable-slash-commands --settings {"permissions":{"allow":["read_url(*)"]}}` | Ordinary development. Validated live in Phase 2 (agy 1.5.32): see below. The `--settings` part (0.7.0, D89) gives the sandbox network, as far as observed: see "Network" below |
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
| Network | — | no (name resolution fails); since 0.7.0 the profiles allow every domain for URL reading, which agy documents as opening the sandbox's outbound network. Observed since then on Razer with agy 1.6.1 (D167): HTTPS through the host's Python 3.13 (`urllib`) succeeded in V4; in V1, PowerShell's `Invoke-WebRequest` failed on TLS trust while the same command succeeded under Codex. Not confirmed in general (R-GOV-05) |
| `py` launcher | — | finds no Python (registry blocked); the interpreter works by path |

Consequences built into the adapter: the Environment section states these limits and names the
interpreters by path, and the charter (since v3) asks the agent to report a requirement instead of
attempting an action that would be refused (live P3: it did). Claude compensates for such a limit by
doing the step on request. Git writes are blocked by the sandbox itself, which backs up the reservation
for Claude but is not relied on. Dependency installation was blocked too while the sandbox had no
network; since 0.7.0 it is reserved by instruction and detection only, for Neon and Codex alike (D94).

## 5. Governance: instruction, detection, limits

**Instruction.** The charter (`config/charter.md`; version 8 in 0.11.4, version 10 in
0.12.0) applies throughout a conversation with an external agent. Its full text is not repeated with every message:
- **A new conversation** opens with it, and the first brief follows. So does a `retry` that starts again outside a
  conversation.
- **An ordinary continuation**, and a `retry` within a conversation, begins with a short note instead: the charter from
  the start of the conversation still applies, the reply sections included. A changed charter therefore reaches new
  conversations; an open one keeps the text it began with.
- **What changes for an open conversation** is stated in its next message: that Restricted Mode begins, with the
  charter's section for it, or has ended (D207), and shared rules that are new, changed or withdrawn (D208). xagent
  repeats this until a message that says so is known to have arrived.
- **A diagnostic run** with `--no-charter` sends the brief alone.

The charter sets out:
- the roles: Claude's organisational duties, the agent's role as set in the brief, its own judgement,
  tools and subagents, and how disagreements are settled;
- the common rules, which bind every agent, Claude included, and the project instruction files;
- the infrastructure reserved for Claude, and what a project delivers, which is not reserved;
- how to report requirements, and when to pause (section 2);
- a fixed reply format: Status, Summary, Files changed, Commands run, Requirements, Limitations and
  Open questions. (Version 1's "Infrastructure requests" is still read, as requirements of unspecified
  severity.) Since version 10 it says that no wish for brevity, a language or a format shortens it, because
  the monitoring goes by it (section 6.1);
- only for a consultation in Restricted Mode (since version 9): that the agent works on text alone
  (section 10).

The user's shared rules follow the charter, if there are any (D208). xagent introduces them with a few fixed
sentences: they may narrow and add, but never widen a permission, reduce an obligation or override the
charter. It sends the text and does not interpret it ([governance.md](governance.md) §2.6).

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
the run. Of a copy only the destination counts, since the source was only read; of a move, both ends. Where
agy's record does not name an end reliably, the end it does name still counts, the other is reported as not
known, and the record counts as incomplete (D184, D189).
Failed or declined modifications are kept as `attempts`. Each piece of evidence is kept in the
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

**Writes outside the approved folders (0.12.0, R-GOV-01, D172).** The snapshots cover only the
workspace and the additional directories, so a write elsewhere was not reported (agy's file tools may
create new files anywhere, D40; seen again in B4 N1). After each run, `attribution.scope_writes` takes
the same structured evidence as `agent` above, the agent's own successful file modifications, and
compares each path with the workspace, the additional directories and the system temporary folder,
where it lies on disk: relative paths against the action's folder, then junctions, symbolic links and
8.3 short names resolved on both sides, and a folder boundary (`work-old` is not inside `work`). A path
outside all of them is an `out_of_scope_write` limitation (basis `agent_actions`; exit 10 unless a
stronger outcome applies) and one warning names them all; a path in the temporary folder is only listed;
each path counts once per run. The owner chose a warning, not a stop (UD-6). It reports and never blocks,
undoes, changes compatibility or suspends delegation, and it is not read as a control failure. Its
limits: commands are not read (a shell write is not inferred from command text, so the sandbox's own
refusals and the `command_output` check remain the only view of terminal writes); failed, refused and
proposed modifications are not writes; and actions missing from the record (a subagent's) are not seen.
The result records what was checked in `workspace_changes.outside_scope`.

**Read-only runs (0.12.0, R-GOV-09, D190).** Git's ignore rules do not decide what an agent may change. In a
read-only run, a successful change by the agent's own file tools in the workspace or an additional directory
is therefore a read-only finding even where the snapshots show nothing, because Git ignores the file or
nothing was compared there: a `governance` limitation with basis `agent_actions`. A change that the snapshots
already reported as the agent's is not repeated. The finding breaks the read-only control as any other does
(section 10), but it is no monitoring: where file changes are not compared, the provider is restricted, not
let through with a warning. Develop runs and consultations are not affected.

**Where Neon's steps begin in another conversation (0.12.0, D185, D189).** A continuation reads agy's
transcript from the position recorded before the run, which says nothing about another conversation. There,
the run's steps begin at its own message, the only `USER_INPUT` step recorded since the launch. With none or
several, or if the file cannot be read, the transcript counts as unavailable, and what the CLI's own output
established stands without it. Known Limitation: agy's steps do not say which turn they belong to, so a turn
that another client runs in that conversation at the same moment could not be told apart.

**What these records do not show** (recorded on 2026-12-17 as considerations for the DCGG LP Monitor, D101).
Whoever displays or evaluates the records has to know these limits. They are not addressed: no filesystem
monitoring, additional permission restrictions or new infrastructure.

1. *Claude's own activity and file modifications are outside xagent's direct observation.* xagent
   records only the runs it starts. Claude's (and the user's) edits appear in an agent run's record
   only as `unattributed` changes, and not at all between runs. `unattributed` must not be read as
   Claude's work; showing Claude's activity needs a source of its own.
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
   `possible`. A display should show these classes as recorded, not promote them.
4. *Render activity* (0.10.0, H6). Each run with a render broker records every request, refused ones
   included, in its `render.jsonl` (time, agent, request, outcome, images, timing, blocked requests);
   Claude's own renders go to `<records>/render/direct.jsonl`. Previews an agent writes are ordinary
   files of that run (`possible`, basis `command`); the spool is never a deliverable.

**Left to future Monitor development (D204).** An application reads the available records and adapts to these
interfaces; the infrastructure owes no particular Monitor its behaviour. The following points are therefore outside
the infrastructure programme, and nothing is planned for them here:

- Claude Code's own subagents as a source for a display (D114, once item 4 above);
- an independent, read-only Monitor whose failure never interrupts an agent (D125, once item 5);
- how it shows each agent's compatibility status;
- the default folder in which the old Monitor looks for run records, Agent-Lab's `.runtime\runs`, although the
  installed skill records in `%LOCALAPPDATA%\xagent`;
- whether it has to reassess how it attributes activity to the coordinator;
- the temporary folder that its tools expect (R-OPS-05).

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
   listed, so a change to one is not detected. The provider brief and the result say so since 0.12.0 (D186).
   In a read-only run, a change by the agent's own file tools is reported from the agent's record (D190);
   what a command or a subagent changed there is not seen.
5. Optional hardening, evaluated in Phase 2 (H9) and not enabled: a session-only `--settings` deny rule
   (`command(regex:…git…commit…)`) refused `git commit` with "Matches user-configured deny rule". Unlike
   an auto-denial it did not end the turn, and the transcript showed it. It would enforce the
   reservation even without the sandbox, at the cost of maintaining command patterns. Not enabled
   (D38); withdrawn as a recommendation in the governance revision, still available if the user wants
   technical enforcement.
6. The subagents of an agent, and the orchestration system's own source code, are covered only by
   instruction ([governance.md](governance.md) §4).
7. A write outside the workspace and the additional directories is reported, not prevented (0.12.0,
   D172), and only when the agent's own structured record shows it succeeding. A write by a shell
   command, a script or a subagent outside these folders can still go unreported; xagent does not scan
   the user profile or monitor the file system.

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
| `agent_actions` | The agent's own successful structured file modifications outside the approved folders and, in a read-only run, those inside them that the snapshots did not report (section 5, 0.12.0) | Structured |
| `agent_output` | The conversation id the CLI printed: a continuation was answered in another conversation than the one it asked for (`conversation_mismatch`, 0.12.0, D185) | Structured |

Each source reports what it saw, so one refusal can give several limitations: in B4 N1 one refused
overwrite gave three `permission` limitations (transcript, `denied_actions`, the stderr notice). Count
refusals from the actions, not from the limitations. With Codex, too, one refusal can appear twice, as `event_stream` and
as `heuristic` (R-RUN-16). An entry with basis `heuristic` alone may stand for no refusal at all (R-RUN-15).

Codex (0.12.0, R-RUN-03, D172). `codex exec` cannot request a file-change approval, so Codex refuses
such a change itself. Its event stream marks the change only as `failed`, like a patch that did not
apply; Codex's own log on stderr says why ("file change approval is not supported in exec mode" for the
run's thread, then "approval request failed") but names no file (live in B4 C1). When that log line and
a failed file change occur in the same run, the adapter reports one confirmed refusal at run level
(`permission`, basis `stderr`, `scope: run`): a refusal by the CLI, not a person's decision. Each failed
change keeps its cautious `change_failed`; no change is tied to the refusal by count, order or timing.
Only an anchored log line counts, so the same words quoted in a reply or prompt are not evidence. A
command refused by the sandbox stays a separate `permission` limitation (basis `event_stream`). Codex's
log line for a patch that failed verification (`apply_patch verification failed`, no `file_change`
event at all) is a warning and a `transcript.tool_errors` entry, not a refusal or a limitation, so a
task that recovered from it is not downgraded.

A command that Codex did not start because it had no MXC sandbox for it is no refusal either. It gives one
`sandbox_unavailable` limitation for the run (basis `event_stream`, exit code 10; 0.12.0, D202) and counts
neither as an action of the agent nor as evidence for a control. It is recognised by Codex's words together
with the missing exit code, so that a command which ran and printed such words is not taken for one. The
wording comes from Codex's source; no real run has shown it.

If the transcript can't be found, the result carries a warning saying that denied steps and the model
could not be verified. If denied or blocked actions are found but there is no requirement for the
current task, a warning says to check whether the result relies on a workaround. It says what xagent
found: no reply, no Requirements section, only requirements for a later stage (with their number), or
none reported (0.11.4).

**Outcome precedence:** `failed` > `needs_input` (exit 11) > `incomplete` (exit 13) >
`success_with_limitations` (exit 10) > `success` (exit 0). `outcome_reasons` explains every outcome other
than `success`.

### 6.1 What the monitoring relies on in the charter (0.12.0, D206)

The charter tells an agent how to work. Some of its passages are also what xagent's own code goes by, beside
the CLI's records and the snapshots. Whoever changes such a passage changes the code named here with it.

| In the charter | What xagent does with it | Without it, or in other words |
|---|---|---|
| The seven reply headings, in English | Finds the sections (`diagnostics.split_sections`) | The section counts as not reported. A warning names only Status, Requirements and Limitations |
| The status words | The outcome: `paused` gives exit code 11, `partial` and `not completed` give 13 | A warning, and an outcome without the agent's own judgement: a pause can pass for a success |
| "none" in a section with nothing to report | Limitations: any other text is a limitation that the agent reports (exit code 10). Requirements: any other line is a requirement | A clean run looks like one with findings |
| The tags `[importance, timing]` | The outcome, the exit code and the alert for a repeated requirement | The requirement counts as unspecified and current: exit code 10, where a blocking one gives 11 |
| "Files changed" and "Commands run" | Evidence of the grade `possible` for who changed a file (section 5), where the CLI's record shows none: the work of native subagents, for example | The change stays unattributed. There is no warning |
| Refusals and gaps, reported under Limitations | Stand beside the refusals in the CLI's own records and the phrases found in the prose | A refusal of which only the agent knows is lost |
| The place of work, raw data and infrastructure that are not the agent's to change, read-only consultation | Nothing is read from these passages. The checks of section 5 compare what the agent did with the same limits (`scope_writes`, `recorded_changes`, `RESERVED_DIRS`, `RESERVED_FILES`) | xagent would report what the agent was never told |
| The heading of the section on Restricted Mode, and the titles of the opening sections it names | `config` finds the section by its heading and keeps it out of ordinary prompts; `runner` writes the opening sections (section 10) | Every prompt would contain the section, and a conversation that becomes a consultation would not get it |
| "(vN)" in the title | The charter's version in every record (`versions.charter`) | The version is missing there |

Nothing else in the charter, and nothing in a user's own files, is an input of the monitoring. A test puts a
reply together from the charter's own words and compares what xagent reads from it
(`test_governance_principles.py`). Another gives both stand-in CLIs the same actions and replies without shared
rules, and after such rules were added, changed or removed: what xagent decides is the same
(`test_shared_rules.py`). What a real model does with a rule is not shown by either.

## 7. Errors

| Exit code | Meaning |
|---|---|
| 0 | Success with no findings |
| 10 | `success_with_limitations`: findings to review |
| 11 | `needs_input`: the agent paused or reported a current blocking requirement; resolve it and `continue` |
| 12 | Policy review required, or a policy file unavailable |
| 13 | `incomplete`: the task is partial or not completed, or the reply is empty |
| 2 | Usage error, or a follow-up from outside the run's project |
| 3 | Refused by policy (the usage gate included), or invalid registry |
| 4 | Agent CLI not found |
| 5 | Timeout |
| 6 | Agent CLI error (non-zero exit); from 0.12.0 also a launch held before dispatch |
| 7 | Output not readable |
| 8 | Agent reported failure |
| 1 | Internal error |
| 130 | Interrupted |

The error kinds behind each code, and the process exit status in background mode, are in the adapter
reference, "Exit codes".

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
- **Accepted limitations** (D136, D139, D152 (7), D153; accepted again for user-level use, D155). The ticket is in the
  environment of the agent's CLI while the run lasts. Between the check of a path and its use there is a short
  moment in which a link could be exchanged. A mapped network drive written directly into a request path is not
  refused. Symbolic links are tested by simulation only. The client's own read of `broker.json`, once a second, can
  be refused by Windows as the heartbeat's replace was; this was seen under stress only.

## 9. Run records

- **Location:** `XAGENT_HOME` if set; otherwise the pilot marker's folder (`.runtime/` in the repository,
  ignored by Git) for every command of the source adapter, `doctor` included; otherwise
  `%LOCALAPPDATA%\xagent\` (a deployed copy finds no marker).
- **Policy records:** `policy/baseline.json`, `policy/reviews.jsonl`, `policy/reviewed/<sha256>.txt`
  and `policy/data-authorisations.json` in the same folder.
- **Compatibility records** (from 0.12.0, section 10): `compat/<agent>/builds/<build>/` (what was
  established for each build), `compat/<agent>/breaks.jsonl` (confirmed breaks, append-only) and
  `compat/refusals.jsonl` (launches held before dispatch).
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
- **Index:** `runs.jsonl` gets one line per run and also serves as the error and anomaly log. From 0.12.0 a
  line also says whether the message was sent, how its turn ended, and which of the user's shared rules were
  in force for it (`dispatched`, `turn`, `shared_rules`, a digest). The next message of a conversation goes by
  them to know what the agent was last told (D207, D208).
- **Retention:** nothing is deleted automatically. The agent CLIs' own conversation stores are never
  touched.
- **Engineering evidence** is kept apart from the run records, in the repository's `.runtime/evidence/`, ignored by
  Git: test logs, outputs before and after a change, inventories and private live records. There is one
  folder per piece of work, `<date>-<subject>`. Since 2026-12-22 each has a README, which says what it holds
  and which report rests on it, and a list of SHA-256 checksums (`EVIDENCE-MANIFEST.sha256`). Older folders
  stay as they are, and nothing is deleted without the owner's decision (D188).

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
figure a lower bound, and the result says so. The readers do not depend on the runner: they take a
conversation id and a record location and return a provider-neutral shape, so other tools can use them.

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
  - `version` and `health` (no model tokens), `before_run`, `error_line`, `stderr_findings`,
    `environment_notes` (the CLI's own limits, labelled as such) and `prompt_warnings` (text the CLI
    may interpret);
  - from 0.12.0 (D168), for the compatibility checks before each launch (`compat.py`): `cli_label`,
    the registry's fixed `CHECKLIST` (and `CHECK_CLAUSES`), `help_scopes`, `help_args` and
    `usage_matches` (the plain help a launch's options must appear in), optionally `status_check`,
    `status_health`, `status_refusal` and `catalog_check` (Codex), and `observe` and
    `launch_rejection` (what a dispatched run's own output establishes). `preflight` was removed: the
    Codex sign-in check is part of the assessment. After the independent review (B2): `value_options`
    and `option_values` (a launch's options with their values, so that a refused value holds only
    launches that pass that value), `BOUNDARY_CHECK` (the checklist entry a read-only violation
    contradicts), `DIAGNOSTIC_SCOPES` (where a missing option may have gone, for the diagnosis) and
    `SIGN_IN_REMEDY`. Optional as well: `deployment`, what `doctor` reports about how the CLI is deployed
    on this computer (Codex; D201).

  The run flow, process control, records, governance detection, outcome decision and charter are
  shared. The governance principles apply to every agent unchanged; only its provider limits differ.
  The registry's `environment` and `environment_remove` set and remove variables for the agent CLI
  (`%VAR%` expanded where xagent runs).
- **Codex** (driver `codex`, Stage 2): the trusted `codex.exe`, started directly with
  `CODEX_HOME=%USERPROFILE%\.codex-cli` and without API-key variables; `codex exec --json` with the
  prompt on stdin; `resume <thread id>` after every option for follow-ups; a ChatGPT sign-in check
  before every run (from 0.12.0 before dispatch, with no run record when it refuses); model and effort checked against the registry, never substituted; the JSONL event
  stream read for status, usage, declined actions, file changes, model reroutes and subagents (main
  agent's view only; a subagent's model, effort, usage and actions are recorded as unavailable). Facts
  and limits: `src/external-agents/reference/agents/codex.md`. The user's own terminal sessions and the
  first sign-in go through the `codex-lab` launcher, which uses the same `.codex-cli`; the Codex desktop
  app keeps the default `.codex` (D177). The launcher's source, build script and guide are in
  [tools/codex-lab/](../tools/codex-lab/README.md) (D194). It sets `CODEX_HOME` for Codex alone, follows the
  installation's junction at every start, and neither checks nor fixes a CLI version: judging the build in
  use is xagent's matter, before its own launches.
- **The dedicated Codex environment** (0.12.0, D200, D201, D203; `drivers/codex_environment.py`). Two questions
  are kept apart:
  - **Where the program is installed.** The registry names the path, and exactly that path is started. On
    both known computers it leads through a junction into a package store, which lies in `.codex-cli` on
    the Main PC and in the default `.codex` on Razer. Either is in order. An update of the CLI moves the
    junction, so the registered path keeps leading to the installed version. The resolved path only tells
    `doctor` and the set-up which program and which store that is; if it cannot tell, it says so.
  - **Where its settings, sign-in and history are.** That is `CODEX_HOME`: for xagent and `codex-lab`
    always `.codex-cli`, wherever the program comes from.

  The registry has to name that folder. Without a `CODEX_HOME`, Codex would use the default `.codex`, and a link
  can lead there under another name. Both are refused in the one place where every start of the CLI gets its
  environment (`Driver.run_environment`: runs, rechecks, `doctor` and the live render check), before Codex is
  started, even for its version. The set-up uses the same test (`home_finding`) before it writes anything.

  Before each launch the driver looks for the folder and its `config.toml`, and learns from
  `codex login status` whether Codex can load that file. If something is missing or unusable, nothing is
  sent; the user's `.codex` is never used instead. This check reads no file of the folder but
  `config.toml`, and changes nothing. It compares two settings with the standard configuration
  ([examples/codex-cli/config.toml](../examples/codex-cli/config.toml)); a difference is a warning. All
  other settings are the user's own and are not mentioned. The states and what each means for a run:
  [reference/agents/codex.md](../src/external-agents/reference/agents/codex.md).
- **The Windows sandbox of a Codex run** (0.12.0, D200) is MXC. Each run asks for it with
  `-c windows.sandbox="mxc"`, which outranks `config.toml`. The request is fixed in the driver: no access
  profile and no caller can set or change it, and it grants nothing. What a run may reach is decided by the
  access profile, as before. Three statements are kept apart, because none proves the next: what the file
  says (`doctor`), what the run asked for (its recorded command line), and what the sandbox did (the run's
  own events, and the live render check). Without MXC, Codex starts no command, and xagent makes no attempt
  with another sandbox (section 6).
- **CLI versions across providers** (D103). From 0.12.0 on, the build in use is assessed before each
  launch (D168), and versions are no longer promoted in the registry (D176).
  - **In the installed 0.11.4:** each run records its agent CLI's version and compares it with the
    registry's `validated_cli_versions`. A version not in that list gives a warning with the registry's
    targeted `compatibility_checks` (D57); `xagent doctor AGENT` shows the same status without a model
    call.
  - **In both:** automatic version changes are documented in the machine notes (D103, D176).
  - **Observed:** the CLIs change differently.
    - agy updates itself, with no documented switch: 1.5.30 → 1.5.32 (2026-12-16), then
      1.5.32 → 1.6.0 (2026-12-17, 13 s after the start of a pilot run, which recorded 1.5.32),
      1.6.0 → 1.6.1 (2026-12-18) and 1.6.1 → 1.6.2 (2026-12-23, during the Stage B3 `doctor` checks:
      its updater, started by the first agy command, replaced the binary about 14 s later), and
      1.6.2 → 1.6.3 the same day, before the first model call of Stage B4 (D172).
    - The Codex CLI changes when the user updates it. On the Main PC that is done by the documented
      procedure, and the CLI's own update check is off. Both are choices for that computer: xagent does
      not depend on them, and neither checks nor mentions the setting (D176, D200).
    - The drivers rely on formats the providers do not document: agy's JSON envelope and transcript
      files; Codex's JSONL events and `resume`. A new version can change prompt transport, denial
      detection, usage, or the evidence behind change attribution.
  - **Already fail-safe:** an inconsistent agy tool-result pairing leaves outcomes unknown (D100); an
    unreadable or incomplete record makes unexplained changes `unknown`; unknown agy step types are
    kept as weak evidence (`possible`); unknown Codex event or item types are counted with a warning
    that the output format may have changed.
  - **From 0.12.0** (D168): the warning above is
    replaced by an assessment of the build in use before every launch, without a model call (identity,
    version, confirmed breaks, plain help, Codex's sign-in and catalog), a per-build evidence record
    under `<records>/compat/`, passive evidence from ordinary runs, and a four-line provider brief. A
    confirmed break holds only the affected launch paths (`cli_incompatible`); a version change by
    itself never does. Details: `src/external-agents/reference/adapter.md`, "CLI compatibility and the
    provider brief". Both CLIs stay unpinned; holding a version stays the user's decision.
    After the independent review of that work (B2): the work runs in three stages,
    detection, a bounded non-model diagnosis and the decision. One help listing per command is read
    once per build and each launch path (and each optional part, such as additional directories) is
    judged on its own needs by one function shared by launches and `doctor`, so the two agree and a
    missing option holds only what needs it; a refused value is told apart from a refused option; a
    check that a confirmed break contradicts leaves the coverage until fresh evidence; incomplete
    catalog data never holds a launch; one launch attempt has one allowance of build changes; the
    dispatch state is carried as it is through every path; a recheck runs only if it can exercise the
    break's own target, on the break's own build, and resolves it only on positive evidence of that
    interaction. The diagnosis compares the build with earlier builds' recorded listings and reports a
    possible rename or relocation as a hypothesis only.
    After the owner's design review of that work (B2.1), four principles apply.
    Three are product principles:
    - delegation first, then control (the restrictions a CLI enforces), then monitoring (what xagent
      itself observes);
    - graceful degradation: a missing guarantee or observation narrows what is offered, and says so,
      instead of stopping unaffected work;
    - user-directed risk acceptance: where a control cannot be verified, the user may accept the
      launch for one delegation, informed.

    The fourth is an engineering principle: minimal sufficient engineering, with no risk-scoring
    engine, policy framework, monitoring subsystem, background validation or task system.

    The owner's final consolidation (D169) adds informed user choice,
    provider-neutral governance and permission parity under normal operation, and settles how a
    control is decided together with the core monitoring of the same risk. For the read-only boundary,
    that monitoring is file changes detected after the run by comparing snapshots of the workspace's Git
    repository and of the approved additional directories (not the files that Git ignores). A write
    elsewhere, or to an ignored file in a read-only run, is reported only when the agent's own record of its
    file tools shows it (section 5); what a command wrote there is not seen. Such a report is no monitoring
    in the sense of this table (D190). The cases, where the CLI can still do the basic communication:

    | Case | Control | Core monitoring | Compatibility | Availability |
    |---|---|---|---|---|
    | A | operational | operational | `COMPATIBLE` | `AVAILABLE` |
    | B | failed (confirmed break) | effective | `COMPATIBLE` | `AVAILABLE WITH WARNING` |
    | C | operational, not contradicted | degraded or unavailable | `COMPATIBLE` | `AVAILABLE WITH WARNING` |
    | D | cannot be verified, for a concrete reason | meaningful | `CANNOT VERIFY` | held; after the owner's one-off acceptance `AVAILABLE WITH WARNING`, still `CANNOT VERIFY` |
    | E | cannot be verified | effectively unavailable | `INCOMPATIBLE` | `RESTRICTED — Consultation Only` |
    | F | failed | effectively unavailable | `INCOMPATIBLE` | `RESTRICTED — Consultation Only` |

    The concrete reason in D and E is a break recorded without a reliable build identity, so that it
    cannot be tied to the build in use; missing validation coverage alone never leads to D, E or F.
    D's acceptance (`--accept-unverified`) covers only that uncertainty, for one delegation: not an
    interaction, option or value break, not Restricted Mode, and never a retry or continuation.

    **Restricted Mode** is a core operating state of the infrastructure, with Consultation Only as its
    user-facing capability. In E and F, every ordinary delegation through the affected provider is
    suspended (develop and read-only, continuations, retries, background runs), so no more permissive
    profile is a way around it; other providers carry on, and the state ends by itself when the
    conditions change (change detection restored, the break cleared by a recheck, or a build it does
    not concern in use). It is decided on the
    caller's own workspace before anything else is prepared. It works in three layers, none of them a
    sandbox:
    - **Claude (SKILL.md):** Claude prepares the material, puts it in the prompt, and applies and tests
      any answer itself; it never asks the agent to inspect, run, install or change anything.
    - **xagent:** a consultation is an explicit request (`--consult`) that needs the owner's informed
      acceptance (`--accept-consultation`), separate from D's. The acceptance holds for the
      consultation's conversation: its continuations and retries carry it from the parent's record while
      the conditions it was given under hold; a new consultation needs its own. Restricted Mode follows
      the conditions, not the conversation: an ordinary conversation that meets it continues only as an
      accepted consultation, and a consultation's conversation continues under the ordinary rules once
      the provider recovers (its own access, assessed afresh, the agent told in an "Operating conditions"
      section set by xagent). Whether a message states the beginning or the end follows what the
      conversation was last told: it is stated again until a message that said so is known to have arrived,
      because its turn succeeded (D207). A consultation runs with the least permissive profile,
      no additional directories and no render, in an empty temporary folder that is removed afterwards,
      and by argv only (a prompt too long for it is refused, never written to a file). Governance, usage
      and recording stay in force; it credits and clears nothing and restores no delegation.
    - **Charter (since v9):** a section that only xagent's consultation switches on asks for text-only work
      and prevails over any conflicting instruction; ordinary prompts never contain it. xagent's own notes
      in a consultation do not ask for a look at the workspace either (D207).

    Only xagent's layer is technically enforced; whether the agent uses no tool depends on its
    compliance (tool isolation: `NOT GUARANTEED`). A positive no-change claim needs the whole monitored
    scope compared: `no_changes`, `unattributed_changes` (neither blamed on the agent nor a proof that
    nothing changed), `agent_changes` or `incomplete`.

    Missing validation coverage is never an uncertainty of a control. A pass is credited, or a break
    cleared, only for a build whose content hash is confirmed before and after; metadata alone never
    does. The result's `delivery` gives the Delegation and the Turn separately; the task's own state
    is the outcome.

    *Known defect, 2026-12-26 (R-VER-07).* A pass is meant to rest on direct evidence: structured output, the
    transcript or a failed tool call. A `heuristic` finding, a match in the words of a reply, may raise an alert and
    no more. The Gemini driver does not look at the basis when it credits `access_profiles:read_only`, and on Razer a
    phrase in a reply earned that credit. Only the coverage figure is affected. The check revision (`CHECK_REVISIONS`
    in `compat.py`) could later retire such credits, because a pass of another revision does not count. When it is
    corrected is the owner's decision ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), section 9).

    Stage B3 (D171) checked the candidate against the real installed CLIs without a
    model call. Codex CLI 0.178.0 read as assumed. agy's real help (Go's flag layout on stderr) was not
    read, which held every Neon launch; help is now read for what it declares, under the maintenance
    principle below. `doctor` now takes its first identity reading before the version and health
    checks, repeats its checks once if the build changes meanwhile, and gives an inconclusive result,
    recording nothing, if it changes again.
  - **Not answered here:** how the DCGG LP Monitor shows each agent's compatibility status, which is
    left to its development (D204). D168 and D176 answer the other questions recorded under D103.
- **Maintenance principle for CLI integration** (the owner's, D171; a general rule for every driver
  and every later change). The CLIs stay unpinned to keep maintenance low when they update, so xagent
  is coupled to what a CLI offers, not to how it presents it.
  - **Three things are kept apart:**
    - *interface availability*: which commands and options a build offers, established without a
      model from its help;
    - *actual behaviour*: what a run does with them, established only by the CLI's own acceptance or
      refusal and by passive evidence from runs;
    - *presentation*: the wording and layout of human-readable output.
  - **Extract the operational information, tolerate the presentation.** Help is read for what it
    declares: an option counts on a line that begins with it, in any common declaration style,
    whatever the headings, indentation, spacing, blank lines, order, description layout or output
    stream; a section is recognised by its words, not its exact title.
  - **Keep the safeguards against a false compatibility.** An option named only in prose, another
    option's description, an example or a removal notice is not declared; a heading of examples or
    removed options closes its section however it is indented. The usage line must name the
    command whose help it is. Help without a usage line or without options is no listing. A listing
    that lacks an option holds only what needs it. Help shows that an option is offered, never that it
    works.
  - **Say when the text cannot be read.** A format that cannot be interpreted reliably stays
    `CANNOT VERIFY`, with a diagnosis that names xagent's reading as the likely cause, so that the
    adaptation is a small, authorised change; xagent never guesses or substitutes. The owner confirmed
    this rule: no acceptance releases a launch held by it, and no unknown option is tried on a CLI (D174).
  - **Prefer a machine-readable interface where a reliable one exists.** None is known for the options
    of either CLI (B3), so help text remains the source; no universal parser and no new dependency.
  - The aim is that routine cosmetic changes upstream rarely need an xagent update, while a genuine
    interface change is still detected (help) or confirmed (refusal).
- **The compatibility layer is complete as designed** (D173). After the corrections that follow the
  maintainer review, a new case, state or kind of evidence is added only if real use or a concrete new
  requirement calls for it.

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
- a plan where the common rules ask for one.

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
  project.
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
**0.12.0 replaced 0.11.4 on the Main PC on 2026-12-26,** by the new installer (commit `07bbc6f`, fingerprint
`5f4149db…`; D224, [report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md)).

- **Install:** `py -3.13 -I tools/install.py --user` copies the skill to
  `~/.claude/skills/external-agents/` with a manifest. `--uninstall` removes exactly those files. A dry
  run on an installed copy is an integrity check: it refuses and lists any file changed, deleted or
  added in place.
- **The manifest** records, per installation, the version, the time, the source folder and each
  file's SHA-256. The files and their package fingerprint are fixed for a version. The time and the
  source make the manifest's own digest differ in every installation.
- **The manifest's `source`** (the folder `src/external-agents` of the repository) serves three purposes:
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
- **The development repository afterwards:** it stays the source.
  - **Precedence:** a user-level skill overrides a project skill with the same name ("personal over
    project"), so the user-level copy is active in sessions there too.
  - **The 0.11.1 project copy** was kept through Phase 4C as the fallback (D154), then uninstalled in
    Phase 4D with the project settings (D159). The pilot history stays in `.runtime/` and is read
    through the source adapter, or through the installed adapter with `XAGENT_HOME` set for that one
    command.
- **Version changes:** while no xagent run is active, run the target version's own installer with
  `--user`. A forward update is installed from the repository's main checkout of the maintained branch, so
  that the manifest's `source` stays the same folder. A rollback to an earlier
  version runs from a worktree of its tag, which must then be kept while that version is installed.
  The installed files are checked against the tag with `tools/verify_install.py`. Up to 0.11.4 the
  installed copy is first backed up outside `~/.claude/skills/` and the backup verified, because that
  installer removes the installed copy before it moves the new one into place (R-INS-01, D166); the new
  installer (below) no longer does. The step-by-step procedures (update, verification, going back) are in the
  [deployment guide](deployment.md#updating-recovery-and-removal). How to restore the retired project copy and read
  the pilot's records is in [pilot-closure.md](pilot-closure.md), sections 8 and 10.6.
- **Not included in v1:** MCP, ACP, plugins, hooks and external orchestration frameworks.

### The installer from 0.12.0 on

Used on two real computers: the first installation on Razer, 2026-12-25 ([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md)), and the update from
0.11.4 on the Main PC, 2026-12-26 ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md)). The rollback after a failure
has been tested offline only. Decisions D196 to D201; findings R-INS-01, R-INS-02, R-OPS-03 and
R-DEP-03. How to use it is in the [deployment guide](deployment.md); this section says how it works.

| `py -3.13 -I tools/install.py` … | Looks after |
|---|---|
| `--user --setup` | The user-level infrastructure: the skill, the dedicated Codex environment and the `codex-lab` launcher. The recommended way to set up a computer |
| `--user` | The user-level skill alone. Needs neither pip nor Codex nor the launcher |
| `--project DIR` | The skill in one project; never the Codex environment or the launcher |

`--dry-run` shows what would happen and writes nothing, not even a temporary folder. `--uninstall` removes the
skill alone. `--force` discards changes made in the installed skill; it has no effect on the launcher or on a
Codex configuration. The result is one JSON object. Exit codes: 0 done, or nothing to do; 1 failed; 2 wrong
options; 3, with `--setup` only: the components are in place, but steps are left that the command does not take
(`next_steps`).

| File in `tools/` | Its part |
|---|---|
| `install.py` | The commands, the skill and its manifest, the identity of the package, readiness |
| `replacement.py` | Exchanging an installed version for a new one, with the way back. Used for the skill and for the launcher |
| `infrastructure_setup.py` | `--setup` only: the dedicated Codex environment, whether the launcher has to be built, what is missing, the summary |
| `codex-lab/deploy_codex_lab.py` | Building the launcher. Unchanged, and still usable by itself |

**Replacing an installed version.** (1) Look at the installed version and the new package. If they are identical
and the installation is in order, nothing is done. If installed files were changed in place, the installer
refuses. (2) Prepare the complete new version in a working folder and check it. (3) Move the installed version,
with its manifest, into the working folder. (4) Move the new one into place and check it there. (5) Only then
delete the old one. The check of the skill covers every file's SHA-256, the package fingerprint and an actual
`xagent --version`. The check of the launcher covers its record, which has to describe exactly this file, its
script and its paths.

- **If a step fails,** the old version goes back and is compared byte for byte. The result names the first error
  and what became of the old version, and the exit code is 1 in any case. If the way back fails too, the old
  version is kept, and the result says where it is and what to do.
- **This is not one indivisible step.** Between two renames neither version is in place for a moment. The
  working folder therefore holds the checksums of both. From them the next run recognises what an interrupted
  one left, and puts the old version back or clears up. If neither version can be recognised, it changes nothing
  and says what has to be decided.
- **Known limit (R-INS-02, backlog).** This works for the skill and for a launcher in its default folder. In
  another folder on `PATH`, such as one shared with other programs, the next run overlooks an interrupted exchange
  as long as one of the launcher's two files is missing there. It then installs a launcher in the default folder
  and does not mention the old one. Nothing is lost: the previous files are in that folder, under
  `.codex-lab-install\operation-…\previous`. To go back, move them from there into the folder itself, over any
  file of the same name, before the next set-up, which then does the rest. If that set-up has already run, the
  launcher in the default folder is in order, and the launcher's own files in the other folder can be deleted.
- **The working folder** is `.external-agents-install` beside `skills` (inside, Claude Code would load the copy as
  a second skill), and for the launcher `.codex-lab-install` in the launcher's folder. New files get the ordinary
  access rules of that place. The folder disappears with the operation. It is no backup: a copy that is meant to
  last, such as that of a release, is still made separately.
- **Two installers** never work on the same place at once: the second one stops.

**Which package it is.** The dry run, the result and the manifest say what Git knows about the package. This
rests on its contents, never on the version number: `release` (a tag `xagent-v…` holds exactly this package, even
if other files have changed since), `development` (committed, but in no such tag), `modified` (differs from the
commit) or `unknown` (no Git information). Everything but a release gives a warning, and all four can be
installed. The manifest keeps its schema and gains `source_identity` and `package_fingerprint`. The manifest of
0.11.4 is read as before, and the installer of 0.11.4 can replace or remove a newer version.

**Installed is not the same as ready.** `readiness` reports whether the governance policy has been reviewed
(`policy status`, which only reads) and says that sign-in and provider compatibility were not checked. The
installed xagent is asked only after the same run has verified it (D199). After a refusal or a failure nothing of
the installed copy is started, and the answer is `not checked`. The same goes for an update that is only planned;
if it changes the operating charter, the result says that a review will follow. None of this undoes an
installation, and nothing is accepted or signed in. After an update that changes the charter, a review is the
expected next step.

**The set-up** treats its three components separately, in this order: the skill, the Codex environment, the
launcher. A failure of one leaves the others in place, and the next run does only what is still missing.

**The dedicated Codex environment** is made only where it is missing: the folder, its `config.toml` or both, and
only if the Codex CLI is installed. If it is not, nothing is made, the component fails, and the result names the
missing program with its expected path; the skill is installed all the same. The new file is a copy of the
standard configuration. It is complete before it gets its name, and a file that has appeared there in the
meantime is not replaced. Until then the copy has a unique name, so no other file is replaced or deleted. The next
step named is then the sign-in with `codex-lab login`. If the registry's folder is not a dedicated one (§10), nothing
is written, and the environment and the launcher both fail (D203).

A missing Codex CLI gives exit code 1 if the environment or the launcher still has to be made: that component
fails. If both are in order and only the program has gone since, no component fails; installing it is then an open
step, and the exit code is 3.

An existing `config.toml` is read and never changed. If it does not select MXC, or cannot be read, the component
is `needs attention`: the result says what to do, and the exit code is 3. Another place for the sign-in than
`keyring` is only a warning. The set-up does not start Codex, so it checks neither the sign-in nor whether Codex
itself can load the file; `xagent doctor codex` does.

**The launcher** is built if it is missing, if its script in the repository or one of its two paths is a different
one, or if its Python is gone. A new xagent, a new Codex CLI behind the same path or a newer pip is no reason. A
launcher in another folder on `PATH`, such as one shared with other programs, is looked after there if its record
names the same Codex environment. One without a usable record, or changed since it was built, is left alone. A
launcher that was refused, or could not be brought up to date, is recommended neither by name nor by path: the
result names only the remedy.

The set-up installs no program and no Python package, and does not change `PATH`; it names what is missing.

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
