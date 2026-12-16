# Governance of the AI development environment

Status: adopted 2026-12-16 from the user's instructions. It applies to Claude, to Neon and to every
future external agent, in every project, not only in Agent-Lab. Implemented in the operating charter
v4 and xagent 0.4.0; the delegation skill (Phase 3) will apply it on Claude's side. Decisions:
D41–D48 in [decisions.md](decisions.md).

The user holds final decision-making authority throughout.

## 1. The three dimensions

### 1.1 Unified operational permissions

All agents work under one permission framework: the user's global CLAUDE.md and the user's other
applicable instructions (project instruction files, the instructions for the task).

**The test for any restriction on an external agent.** A restriction is imposed on an external agent
only if one of these holds:

| | Reason | Example |
|---|---|---|
| a | It would also apply to Claude in equivalent circumstances | Credentials need the user's approval; read-only analysis when the user wants no changes |
| b | It is one of the user's organisational allocations (§1.2, §1.3) | Git commits are Claude's |
| c | It is a technical limit of the agent's own provider, which cannot be removed without lowering a safety layer that Claude itself keeps | agy's sandboxed terminal has no network |

Any other restriction is an unnecessary agent-specific restriction and is removed. The review against
this test is in §3.

**How each agent receives the framework.**

| | Claude | External agent |
|---|---|---|
| Global rules | The global CLAUDE.md, loaded by Claude Code | The "Common rules" section of the charter: a summary that Claude keeps in step with the global CLAUDE.md |
| Project instructions | Project CLAUDE.md files, loaded by Claude Code | Listed in the Environment section of the first prompt; the charter says to follow them, including instructions addressed to Claude, except for reserved infrastructure. `CLAUDE.local.md` is not listed: it holds the user's personal notes |
| Task instructions | The user's message | The brief Claude writes |
| An action that needs the user's approval | Claude asks the user, or Claude Code's permission prompt asks | The agent reports a requirement; Claude obtains the user's approval |
| An action outside its authorised directories | Claude Code's permission system asks | The agent reports a requirement; Claude grants the directory (`continue --add-dir`) if Claude itself may use it, otherwise asks the user |

Claude cannot grant an external agent anything that Claude itself would need the user's approval for.

### 1.2 Exclusive responsibility for the environment's infrastructure

For the time being, Claude alone maintains and administers the infrastructure of the user's AI
development environment. This is a mandatory allocation of responsibilities, not a hierarchy of
operational permissions. Other agents may inspect all of it and refer their needs to Claude as
requirements; Claude handles them under the user's existing rules and approval requirements. The user
may assign a reserved task to another agent explicitly; the brief then says so.

The reservation covers the environment's own infrastructure, not what a project delivers:

| Reserved for Claude: the environment's infrastructure | Open to every agent: a project's deliverables |
|---|---|
| Git administration: commits, branches, merges, rebases, tags, remotes, hooks, Git configuration, `.gitignore`, `.gitattributes`, `.gitmodules` | Application code, tests and documentation |
| Development environments: virtual environments, interpreters, toolchains, `.python-version`, `.devcontainer/` | The project's backend services, databases, schemas and migrations |
| Dependencies: installing, upgrading and removing packages; dependency declarations and lock files | The project's infrastructure code (for example Terraform or Kubernetes files) and containers (Dockerfile, compose files) |
| Agent configuration and integration: `.claude/`, `.gemini/`, `.agents/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, agent settings | The project's CI/CD pipelines (for example `.github/workflows/`) and deployment configuration |
| Shared tooling: tooling shared across the environment, skills, hooks, `.pre-commit-config.yaml` | The non-dependency parts of `pyproject.toml`, `package.json`, `setup.cfg` and `setup.py` |
| The orchestration system itself: the `external-agents` skill, the xagent adapter, its registry and charter | |

### 1.3 Centralised alignment and coordination

Claude's reserved organisational duties are:

- being the user's primary human-agent interface;
- keeping the work aligned with the user's objectives and preferences;
- delegating tasks and coordinating agents;
- resolving resource requirements;
- communicating outcomes to the user.

Everything else is production work, and production roles are assigned per task to any agent:
**lead, implementer, reviewer, consultant, independent analyst**. Any agent may lead a project, propose
technical decisions, implement, or review.

- Claude's coordinating role does not make its technical judgement superior to any other agent's.
  Technical disagreements are settled on evidence. When they are not settled, Claude reports both
  positions to the user instead of presenting its own as the conclusion.
- Each agent keeps its own technical judgement, its native capabilities and its ability to organise
  its own subagents within its assigned work. It answers for its subagents' work.
- Proposals from any agent are judged on their merits. Only the user's instructions, relayed by Claude
  in briefs, direct the work.

**Change from the earlier wording, as interpreted here (to be confirmed by the user).** The Phase 1
approval listed "final integration and validation of deliverables" among Claude's duties and called
Claude the "final reviewer". The current principles do not reserve either. Applied as follows:

- integration through Git (commits, merges) stays with Claude, as Git administration;
- validation and review are production roles that any agent may hold;
- Claude's reporting duty remains: it tells the user what was verified, how and by whom, and never
  presents an unverified claim as verified, whoever made the claim.

### 1.4 When external agents take part (organisational policy for the initial deployment)

An external agent takes part only when the user explicitly asks for it. That request authorises the
agent's participation in that task, including several exchanges, without per-call approval (D10).
Claude does not involve an external agent in other tasks on its own initiative.

## 2. Where each limit comes from

### 2.1 The user's policy: applies to all agents equally

| Rule | Source | For an external agent |
|---|---|---|
| Protected installations (ArcGIS Pro and its Python environment), system software, system settings, environment variables | Global CLAUDE.md | Report a requirement; Claude asks the user |
| Credentials and other secrets: contents need the user's approval | Global CLAUDE.md | Same |
| Raw research data is read-only; outputs are kept separate; research data goes to no additional external service without the user's approval | Global CLAUDE.md | Same. What this means for an agent whose provider is itself an additional service is open: §4 |
| Analytical integrity; errors and anomalies reported, never hidden | Global CLAUDE.md | Same |
| Authorised directories: the project workspace, Claude's configured additional directories, directories granted for the task | Claude Code's permission model, applied to every agent | Report a requirement for anything else |
| Shared workspace: keep changes to the task; do not revert others' changes | Shared workspace decision (D06) | Same |
| Do not circumvent one's own tools' permission controls or sandbox | Follows from the above; Claude is bound the same way | Same |

### 2.2 The user's organisational allocations

- The environment's infrastructure is reserved for Claude (§1.2).
- Alignment and coordination are Claude's (§1.3).
- External agents take part only on the user's explicit request (§1.4).

### 2.3 Provider limits: the Antigravity CLI (agy 1.5.32, observed or documented)

| Limit | Evidence |
|---|---|
| Headless, an action that needs approval is refused automatically and ends the turn without a reply | Live P2 |
| agy's auto mode, the only mode that runs terminal commands headless without approval, depends on agy's terminal sandbox. In it: no network, no reading other files in the user profile, no Git writes, and the `py` launcher finds no Python | agy release notes ("Auto mode can't run because the terminal sandbox is unavailable"); live P1, P2b, H9. Whether `--sandbox` is redundant under auto mode is untested |
| File tools read any file the user can read, without asking; overwriting a file outside the workspace is refused; new files on ordinary paths are allowed | Live P1, P2 (D40) |
| One turn per run; a conversation can be resumed; usage is reported cumulatively; agy updates itself | Live C3, P2b; D31, D34 |

How provider limits are handled:

- **Stated, labelled:** the Environment section tells the agent which limits come from its own CLI and
  says that they are not rules of the user.
- **Compensated, not inherited:** when the agent's CLI cannot do a step that Claude may do (network
  access, a command its sandbox blocks), the agent reports a requirement and Claude does the step and
  returns the result.
- **Not removed by lowering safety:** `--dangerously-skip-permissions` stays refused (D17), because
  Claude also keeps its own permission checks.

## 3. Review of existing restrictions against the test (§1.1)

| Item | What it restricts | Test | Outcome |
|---|---|---|---|
| Charter v3 "Reserved for Claude" listed CI and all shared tooling configuration | The project's CI pipelines | Fails: CI is a project deliverable | Charter v4 limits the reservation to the environment's infrastructure and names project deliverables as open |
| Adapter detection flagged `.github/` and every change to `pyproject.toml`, `package.json`, `setup.py`, `setup.cfg` (exit 10) | Ordinary project work reported as a governance finding | Fails for deliverables | `.github/` no longer flagged; manifests give a warning to check dependency sections, never a limitation; reserved changes are reported by category |
| Charter v3 described Claude as the reviewer of the agent's work and gave the agent no role | Technical standing | Fails §1.3 | Charter v4: roles per brief; Claude's duties are organisational; disagreements settled on evidence |
| Charter v3 did not mention project instruction files | Agent misses instructions Claude follows | Gap in §1.1 | The Environment section lists them; the charter says to follow them |
| Charter v3 rule "do not upload project data to other external services" | Broader than the user's rule, which concerns research data | Fails (a) | Charter v4 uses the user's wording |
| Charter v3 stated agy's turn-ending refusal | A provider fact in an agent-neutral document | Misplaced | Moved to the agy driver's notes, labelled as a CLI limit |
| agy note "do not try to bypass the sandbox" | Circumvention | Passes (a), but phrased as agent-specific | Now a common rule in the charter |
| `develop` profile `--mode auto --sandbox` | No network, Git writes, profile reads or `py` launcher in the terminal | Passes (c) | Kept; limits labelled and compensated |
| `read-only` profile | No changes in that run | Passes (a): chosen per task | Kept |
| Flag allow-list; `--dangerously-skip-permissions` refused | Bypassing the provider's safety layer | Passes (a) | Kept |
| Charter prepended to every brief | — | Vehicle for the common rules; Claude receives CLAUDE.md | Kept |
| Required reply sections | Reporting duty | Passes (a): Claude must report changes, reasons and unresolved issues (CLAUDE.md) | Kept; deliberately deferred actions now go under Requirements |
| Processes the agent started end with its run | Long-lived processes | Passes (a): the run is the agent's session; Claude Code's background processes also end with its session | Kept. A process that must outlive the run is started by Claude on request |
| Timeouts | Run length | Passes (a): resource control; Claude's commands are time-limited too | Kept |
| `continue` keeps the parent run's access level | A conversation cannot move from `read-only` to `develop` | Not a permission limit (a new run can use `develop`), but it costs context | Candidate change; needs one live check that agy honours a new `--mode` on resume |
| Recommended optional deny rules (Phase 2 report §10: Git and package commands; credential and research-data folders) | — | Git and package rules duplicate what the sandbox blocks; the user chose instruction-based governance first | Withdrawn as recommendations; remain available (D38) |
| Original skill design: "Lead and supervise" (Neon plans read-only, edits only a separate folder, nothing reaches the files without Claude's review); Consult always read-only; Claude decides disagreements | Neon's role and standing | Fails §1.1 and §1.3; already partly superseded by the shared workspace (D06) | Revised in [architecture.md](architecture.md) §11 |

## 4. Enforcement and its limits

- **Instruction:** the charter for external agents; the delegation skill for Claude (Phase 3).
- **Detection:** Git snapshots before and after each run; changes to reserved infrastructure are
  attributed and reported (architecture.md §5).
- **Provider sandbox:** blocks Git writes and network access from agy's terminal. This backs up the
  allocation but is not relied on.

Known limits:

1. The charter's common rules summarise the global CLAUDE.md, which the agent does not see. When the
   global CLAUDE.md changes, Claude updates the charter (agent configuration is Claude's duty).
2. Neon's file tools can read any file the user can read (D40). Rules about credentials and research
   data therefore rest on instruction.
3. If an agent's subagents keep separate transcripts, their changes are attributed only through the
   agent's own report (the charter requires it to list them). Not yet observed with agy.
4. A dependency added in a project manifest is reported only as a warning.
5. The orchestration system's own source code, as developed in Agent-Lab, is not recognised as
   reserved by file name; the skill handles that by instruction.

## 5. Open questions for the user

1. **Research data and the agent's provider.** Reading a file sends its contents to the agent's
   provider (Google, for Neon). The global CLAUDE.md requires the user's approval before research data
   goes to an additional external service. Either Claude asks once per task before involving Neon in
   work that would expose research data (the current rule applied as written), or the user designates
   Neon's provider as approved for projects in which the user involves Neon.
2. **Confirm the interpretation in §1.3** of "final integration and validation".
