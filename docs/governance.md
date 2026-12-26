# PaperCopter: governance

Status: adopted 2026-12-16 from the user's instructions, revised the same day for Phase 3, revised on
2026-12-17 for operational permission parity (xagent 0.7.0), extended by Restricted Mode in the 0.12.0
candidate (§2.5), and made independent of any one user's rules there on 2026-12-25 (D206), with a place for
the user's own rules for every agent (§2.6, D208). It applies to Claude, to Neon, to Codex and to every
future external agent, in every project. It is implemented in:

- the operating charter (`src/external-agents/config/charter.md`): v8 in the release 0.11.4, v10
  in the 0.12.0 candidate, which both of the owner's computers use;
- xagent, in the same two versions;
- the `external-agents` skill (`src/external-agents/SKILL.md`).

Decisions are recorded as D41–D48 and D49 onwards in [decisions.md](decisions.md).

The user holds final decision-making authority throughout. Since charter v10 (D206) the charter is the
common framework of every agent, Claude included. The user adopts it in a first review, and every later
change of it is reviewed (§7). The user's global CLAUDE.md is optional: it holds the user's own
instructions for Claude and is never sent to another agent. Up to v9 it was the authoritative source of
the common rules, which the charter only passed on. Rules of the user's own that every agent should follow
go into a second optional file, the shared rules (§2.6).

## 1. The three dimensions

### 1.1 Unified operational permissions

All agents work under one permission framework:

- the charter's common rules;
- the user's shared rules, if there are any (§2.6);
- the applicable project instructions;
- the user's explicit instructions for the task.

All agents have equivalent operational permissions for ordinary authorised production and development
work. They share the workspace, and each keeps its independent technical judgement, its native tools and
its native subagents.

**Standing principle (the user, 2026-12-17; D89).** Any ordinary development operation that Claude is
authorised to perform should, in principle, also be available to Codex and Neon under equivalent
circumstances, and to their native subagents. The only deliberately asymmetric operational
responsibility is the administration and maintenance of the environment's infrastructure, reserved for Claude
(§1.2). Project deliverables, including application backends, databases, CI pipelines and
infrastructure code, are open to all agents. The common rules and the user's approval requirements
apply to everyone equally. Claude's coordination and delivery accountability confer no superior
development permissions. Each harness decides for itself whether to use its native subagents, and
chooses their models and reasoning efforts from those available to it (charter v7, D93).

**The test for any restriction on an external agent.** A restriction is imposed on an external agent
only if one of these holds:

| | Reason | Example |
|---|---|---|
| a | It would also apply to Claude in equivalent circumstances | Credentials need the user's approval; read-only analysis when the user wants no changes |
| b | It is one of the user's organisational allocations (§1.2, §1.3) | Git commits are Claude's |
| c | It is a technical limit of the agent's own provider, which cannot be removed without lowering a safety layer that Claude itself keeps | Both sandboxes keep `.git` read-only, so Git writes fail |

Any other restriction is an unnecessary agent-specific restriction and is removed. A provider limit is
removed too as soon as the provider offers a supported way to remove it without lowering that safety
layer: terminal network was removed this way in 0.7.0 (§2.4).

Provider limits (c) are labelled as such wherever they appear (§2.3). They are never turned into
organisational policy. When two harnesses need different mechanisms for the same principle, each uses
its own mechanism:

- Claude Code's permission prompts and settings for Claude;
- the charter, the Environment section and each agent's own sandbox for Neon and Codex.

**How each agent receives the framework.**

| | Claude | External agent |
|---|---|---|
| Common rules | The charter's section of that name, which the skill has Claude read and follow in all work under it | The same section, in the first prompt of every conversation |
| The user's shared rules | `rules/papercopter-shared.md`, if there is one, loaded by Claude Code | The reviewed text: after the charter in the first prompt, and again when it has changed (§2.6) |
| The user's own instructions | The global CLAUDE.md, if there is one, loaded by Claude Code | Not sent. Claude puts what matters to a task into its brief |
| Project instructions | Project CLAUDE.md files, loaded by Claude Code | Listed in the Environment section of the first prompt. The charter says to follow them, including instructions addressed to Claude, except those about reserved infrastructure |
| Task instructions | The user's message | The brief Claude writes |
| An action that needs the user's approval | Claude asks the user | The agent reports a requirement; Claude asks the user for that specific operation |
| An action outside its authorised directories | Claude Code's permission system asks | The agent reports a requirement. Claude grants the directory (`continue --add-dir`) if Claude itself may use it, otherwise asks the user |

Claude cannot grant an external agent anything that Claude itself would need the user's approval for.
Claude also never uses a provider's restriction as a reason to get around an organisational one: for
example, by doing a step for the agent that the user's rules require approval for.

### 1.2 Exclusive responsibility for the environment's infrastructure

For the time being, Claude alone maintains and administers the infrastructure of the user's AI
development environment. This is a mandatory allocation of responsibilities, not a hierarchy of
operational permissions. Other agents may inspect, analyse and review all of it during authorised
tasks, and they refer their needs to Claude as requirements or handovers. Claude handles them under the
user's existing rules and approval requirements.

**Only the user can reassign a reserved responsibility.** Claude cannot do so through a brief. A brief
that assigns one must quote the user's explicit instruction, and the charter tells the agent to expect
that quotation.

The reservation covers the environment's own infrastructure, not what a project delivers:

| Reserved for Claude: the environment's infrastructure | Open to every agent: a project's deliverables |
|---|---|
| Git administration and version control: commits, branches, merges, rebases, tags, remotes, hooks, Git configuration, `.gitignore`, `.gitattributes`, `.gitmodules` | Application code, tests and documentation |
| Development environments: virtual environments, interpreters, toolchains, `.python-version`, `.devcontainer/` | The project's backend services, databases, schemas and migrations |
| Dependencies and packages: installing, upgrading and removing packages; dependency declarations and lock files | The project's infrastructure code (for example Terraform or Kubernetes files) and containers (Dockerfile, compose files) |
| Shared development tooling: tooling shared across the environment, hooks, `.pre-commit-config.yaml` | The project's CI/CD pipelines (for example `.github/workflows/`) and deployment configuration |
| Agent configuration and integration: `.claude/`, `.gemini/`, `.agents/`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, agent settings | The non-dependency parts of `pyproject.toml`, `package.json`, `setup.cfg` and `setup.py` |
| The orchestration system and agent deployment: the `external-agents` skill, the xagent adapter and its source code, the agent registry, the charter, the policy configuration, the installer and every deployed copy | |

### 1.3 Centralised alignment and coordination

Claude remains the user's primary human-agent interface and orchestrator. Its reserved organisational
duties are:

- maintaining alignment with the user;
- understanding the user's objectives and preferences;
- preserving the relevant context and constraints;
- delegating tasks and coordinating the agents taking part;
- facilitating access to authorised resources;
- resolving infrastructure requirements;
- integrating deliverables;
- communicating outcomes to the user.

Everything else is production work. Any suitable agent may:

- lead a project;
- develop an architecture;
- implement;
- analyse;
- review;
- validate deliverables.

Roles are assigned per task, according to the task and the user's instructions.

- Claude's orchestration role establishes no intellectual or technical superiority. Technical
  disagreements are resolved through evidence, testing and reasoning. When a significant disagreement
  remains unresolved, Claude presents the competing positions and their implications to the user.
- Each agent keeps its own technical judgement, its native capabilities and its ability to organise its
  own subagents within its assigned work. It answers for its subagents' work.

### 1.4 When external agents take part

This is organisational policy for the initial deployment.

- **Explicit request only.** An external agent takes part only when the user explicitly asks for it. A
  general discussion about an agent or its capabilities is not such a request.
- **The whole task is authorised.** The request authorises the agent's participation throughout that
  task: exchanges, clarification, feedback, revision, requirements, validation and resumption of the
  conversation. Nothing needs approval per invocation.
- **No carry-over.** The authorisation does not carry over to unrelated tasks.
- **"Do not involve Neon"** is followed for that task, including the parts that would otherwise
  suit it.

## 2. Where each limit comes from

### 2.1 The common rules: apply to all agents equally

The source of these rules is the charter's section "Common rules". Until v9 it was the user's global
CLAUDE.md, which the charter passed on (§7.3).

| Rule | Source | For an external agent |
|---|---|---|
| Installations and environments that a user protects | The user's shared rules (§2.6); not in the charter since v10 (§7.7) | As the shared rule says |
| System software, system settings, persistent environment variables, registry, user-level configuration files: changes need approval | Common rules | Report a requirement |
| Credentials and other secrets: names and locations may be seen; contents need approval | Common rules | Same |
| Raw research data is read-only; outputs are kept separate; research data leaves the machine only with approval | Common rules | Same, applied provider-neutrally (§5) |
| Analytical integrity; errors and anomalies reported, never hidden; anomaly log in batch work | Common rules | Same |
| Modular, documented code; dependencies documented | Common rules | Same. Dependency declarations themselves are reserved, so new dependencies are handed over |
| A plan before substantial changes in complex work | Common rules | Same. The agent replies with its plan and pauses, unless the brief says the plan is agreed. Claude presents it to the user where the user would expect a plan |
| Authorised directories: the project workspace, Claude's configured additional directories, directories granted for the task | Claude Code's permission model, applied to every agent | Report a requirement for anything else |
| Shared workspace: keep changes to the task; do not revert others' changes | Shared workspace decision (D06) | Same |
| Do not circumvent one's own tools' permission controls or sandbox | Follows from the above; Claude is bound the same way | Same |

### 2.2 The user's organisational allocations

- The environment's infrastructure is reserved for Claude (§1.2).
- Alignment, coordination and delivery accountability are Claude's (§1.3, §6).
- External agents take part only on the user's explicit request (§1.4).

### 2.3 Provider limits: the Antigravity CLI (agy 1.5.32, observed or documented)

| Limit | Evidence |
|---|---|
| In headless mode, an action that needs approval is refused automatically and ends the turn without a reply | Live P2 |
| agy's auto mode is the only mode that runs terminal commands headless without approval, and it depends on agy's terminal sandbox. In the sandbox: no reading other files in the user profile, no Git writes, and the `py` launcher finds no Python. Network only for domains the session allows for URL reading: none in Phase 2; every domain since 0.7.0 (§2.4) | agy release notes ("Auto mode can't run because the terminal sandbox is unavailable"); live P1, P2b, H9; agy documentation (terminal sandbox) |
| File tools read any file the user can read, without asking. Overwriting a file outside the workspace is refused; new files on ordinary paths are allowed. Since 0.12.0 xagent reports each such creation the transcript records (`out_of_scope_write`, a warning, not a stop: UD-6, D172) | Live P1, P2 (D40); again with agy 1.6.3 (B4 N1) |
| One turn per run; a conversation can be resumed; usage is reported cumulatively; agy updates itself | Live C3, P2b; D31, D34; machine notes §4 |

How provider limits are handled:

- **Stated and labelled.** The Environment section tells the agent which limits come from its own CLI,
  and says that they are not rules of the user.
- **Compensated, not inherited.** When the agent's CLI cannot do a step that Claude may do (a command
  its sandbox blocks), the agent reports a requirement. Claude does the step and
  returns the result.
- **Not removed by lowering safety.** `--dangerously-skip-permissions` stays refused (D17), because
  Claude also keeps its own permission checks.

### 2.4 Operational permission parity: what remains different (0.7.0)

The user's parity decision (D89) removed the avoidable network difference: both agents' `develop`
terminals get network through their CLIs' own per-invocation settings, without disabling a sandbox or
bypassing approvals (Codex: verified locally; Neon: documented by the provider, observed live in part).
What still differs, by origin:

| Origin | Restriction | Agents | Equivalent for Claude, or compensation |
|---|---|---|---|
| The user's governance | Approval needed for system software, protected installations, credentials, research data outside an authorisation, user-level configuration; a plan before substantial changes in complex work | All, Claude included | Claude asks the user; an external agent reports a requirement and Claude asks the user |
| The user's organisational allocation | The environment's infrastructure (Git administration, development environments and dependencies, shared tooling, agent configuration, the orchestration system) | Codex, Neon | Reserved for Claude; reported as a requirement or handover |
| The user's organisational allocation | Participation only on the user's explicit request; cross-harness involvement likewise | Codex, Neon | — |
| Provider (CLI) | Headless sessions cannot ask for approval: Codex declines the action and goes on; Neon's turn ends | Codex, Neon | Interactive Claude can ask. Compensated: requirement, Claude resolves and resumes (no automatic approval reviewer, D90) |
| Provider (CLI) | Writes only in the workspace, the additional directories and the temporary folder; `.git` read-only. Exception: Neon's file tools may create new files elsewhere (D40), which xagent reports since 0.12.0 (D172) | Codex, Neon | Claude's permission settings ask elsewhere. Compensated: `continue --add-dir`, or Claude does the step |
| Provider (CLI) | Neon's plan mode (read-only profile) refuses every terminal command | Neon | Neon uses its file tools; Claude runs commands on request |
| Provider (CLI) | Codex's read-only sandbox has no network setting (its beta permission profiles could give one, but cannot be combined with `--sandbox` and `codex exec` cannot select one) | Codex | Codex's own web search still works; `develop` has network. **Flagged for review** |
| Provider (CLI) | Neon's sandbox hides other files of the user profile and blocks `AppData\Roaming`; the `py` launcher finds no Python | Neon (Codex: `py` assumed) | Interpreters are named by path; files needed elsewhere are granted or passed on |
| Provider default (left unchanged) | Codex's web search uses OpenAI's cached index by default; live search is one per-invocation setting away (`web_search="live"`) | Codex | **Flagged for review**: the provider's default is a prompt-injection safeguard; not changed without the user's decision |
| Our configuration | Profiles: `develop` (default) or `read-only` when the deliverable is analysis only | All (Claude is bound by the user's wish for no changes too) | Category (a) of §1.1 |
| Our configuration | agy `--settings` may carry only permission rules, and as allow rules only `read_url(...)`; Codex profiles only the sandbox mode and its network switch | Codex, Neon | Keeps the sandboxes and approvals intact, as the user instructed |
| Our configuration | Timeouts (defaults 1200 s Neon, 1800 s Codex; at most 4 h) | Codex, Neon | Claude's own tool calls have limits too; long work runs in the background |
| Testing only | Fake CLIs, test registries (for example `kill_grace_s` 1), synthetic repositories | Tests only | Never in the shipped registry |

Network details: Codex `develop` passes `-c sandbox_workspace_write.network_access=true` (local probe
without a model under MXC: HTTPS works; writes outside the workspace and to `.git` still refused).
Neon's profiles pass `--settings {"permissions":{"allow":["read_url(*)"]}}`: agy documents that
`read_url` allow rules open the sandbox's outbound network, and the rule also lets Neon read web pages
without an approval it could not get headless. agy accepts the setting (checked without a model call). On
Razer with agy 1.6.1, Python then reached an HTTPS address from Neon's terminal, while PowerShell's
`Invoke-WebRequest` failed on TLS trust for a reason not known (R-GOV-05).

### 2.5 Restricted Mode (0.12.0 candidate, D169)

Restricted Mode is a temporary operating state, not a rule about an agent, so the test of §1.1 does not
apply to it. It arises when a provider's read-only control has failed or cannot be verified and file changes
cannot be observed in the folder concerned. Ordinary delegation through that provider is then suspended
there, whichever provider it is. The other provider is not affected, and the state ends with its
conditions.

What remains is a consultation on text alone. It needs the user's informed acceptance: the CLI's tools are
not isolated, and only the charter asks the agent not to use them. The acceptance holds for that
conversation and authorises nothing else. The full definition is in the
[adapter reference](../src/external-agents/reference/adapter.md), "Control and monitoring".

### 2.6 The user's shared rules (0.12.0 candidate, D208)

A user may have rules of their own that every agent should follow, such as the protection of an
installation or a convention for documents. They go into one optional file, `rules/papercopter-shared.md` in
the Claude configuration folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`). Claude Code loads the rules in that
folder for Claude. xagent sends the text of this one file to every external agent.

**What they can do.** They may narrow what the charter permits and add obligations compatible with it. They
may not widen a permission, reduce an obligation or override the charter. In a conflict the charter
prevails, with everything it settles about responsibilities, approvals, requirements and escalation, the
reply sections the monitoring relies on, and Restricted Mode. A wish for short answers, a language or a
format is met in the deliverable and in what Claude tells the user. The agents' reply sections stay
complete, because they are evidence.

**How they are delivered.**

- A new conversation gets them after the charter. An open one is told when they are new, changed or
  withdrawn. Each message says so until one that did is known to have arrived.
- What is sent is the text that was reviewed (§7). After a change nothing is sent before the next review.
- A diagnostic run without the charter gets no shared rules either.

**What they are not.** They are instructions. xagent neither interprets nor enforces them. It notices a
breach only where it already observes the same thing for the charter, such as a write outside the authorised
folders. Monitoring, attribution, outcomes and escalation work in the same way with and without them.

**How to write them.**

- For any agent: "needs my approval", not "Claude must ask me". An external agent then reports a
  requirement, and Claude asks the user.
- Without anything private: the text goes to the provider of every external agent the user involves.
- Without imports: an external agent gets an `@path` line, not the file behind it. Also without a `paths:`
  header: Claude Code would then apply the rules to some files only, and the external agents to everything.

**What withdrawing them does.** It approves nothing, and does not recall what was already sent. xagent decides
what it puts into a message; a provider's own tools can still read other files that the user can read (§2.3).

## 3. Review of earlier restrictions against the test (§1.1)

The Phase 2 governance review (charter v3 to v4) removed or relabelled these restrictions:

- the CI reservation;
- manifest findings;
- the charter's description of Claude as reviewer;
- the broad "project data" rule;
- the provider facts in the charter;
- the "Lead and supervise" design.

It kept those that pass:

- the sandboxed `develop` profile;
- the `read-only` profile;
- the flag allow-list;
- the timeouts;
- process cleanup;
- the required reply sections.

The full table is in the governance commit (`72507f2`) and in [architecture.md](architecture.md) §11.

The Phase 3 consistency review (§7.3) checked charter v5 against the same test. Every rule in the
charter's "Common rules" maps to the global CLAUDE.md or to an organisational decision of the user, and
it gives the agent no restriction that Claude does not have.

## 4. Enforcement and its limits

- **Instruction:** the charter for external agents, and the delegation skill for Claude.
- **Detection:** Git snapshots before and after each run. Changes to reserved infrastructure are
  attributed with their evidence (tool call, self-report, or unattributed) and reported. In a read-only
  run, a change that only the agent's own record of its file tools shows is reported too, for example to a
  file that Git ignores (D190). What is not detected is listed in architecture.md §5.
- **Provider sandboxes:** both keep `.git` read-only, so Git writes from the agents' terminals fail.
  This backs up the Git allocation but is not relied on. Since 0.7.0 both terminals have network, so
  package installation is no longer blocked technically: the reservation of dependency management
  rests on the charter and on detection (environment-directory and dependency-file events, attributed
  by evidence), for both agents alike (D94).
- **Consistency check:** a run or continuation is refused while the policy has changed since the last
  review (§7).

Known limits:

1. Neon's file tools can read any file the user can read (D40). The rules about credentials and
   research data therefore rest on instruction.
2. If an agent's subagents keep separate transcripts, their changes are attributed only through the
   agent's own report, which the charter requires to list them.
3. A dependency added in a project manifest is reported only as a warning.
4. The orchestration system's own folders (the running skill and the source folder its install
   manifest names, such as `src/external-agents/`) are recognised as reserved by location since 0.7.0,
   in the workspace and in additional directories alike (D92). The `tools/` and the documents of
   PaperCopter's repository are still reserved by instruction only. A project-level installation lies under
   `.claude/`, which is recognised. The user-level copy under
   `~/.claude/skills/` is outside every workspace, where agy refuses overwrites (a provider limit,
   observed in P2).
5. The consistency check notices changes to the files it watches (the global CLAUDE.md and the shared
   rules, with their imports, and the charter). It cannot notice a change in the user's intentions that is
   not written down, or project instruction files. Project instruction files reach the agent directly, as
   files to read.

## 5. Data governance: provider-neutral

**Principle.** Anthropic, Google, OpenAI and other authorised cloud AI providers are subject to the
same data access principles. Whether an agent may process a piece of data depends on three things:

- the nature of the data;
- the user's authorisation;
- the applicable data management rules.

It does not depend on which provider's agent does the processing. This is a common internal rule. It
does not assume that the providers' privacy policies or contracts are the same. Provider account
privacy settings are not changed.

**Claude is not exempt.** Whatever needs the user's approval before an external agent processes it
also needs it before Claude does.

| Data | Rule (every agent, every provider) |
|---|---|
| Ordinary software development material, authorised project files, synthetic test data | No further approval |
| Research data, confidential material, personal information | Only within the user's authorisation: an explicit instruction for the task that covers the agent and the use, or a standing authorisation (below). Raw data stays read-only. Nothing goes to other services, remote repositories or third-party APIs without approval |
| Credentials and other secrets | Contents only with the user's explicit approval |
| Protected environments | As in §2.1 |

**No extra approval for delegation.** Delegating an authorised task to another authorised provider
needs no extra approval when the existing authorisation covers that provider and use. If the user says
"analyse the survey data with Neon", the instruction itself covers Google for that analysis.

**When approval is needed.** If an authorisation covers only some agents, uses or data, Claude asks
before another agent or use is added. Claude asks once, for that specific operation, and states what
data would be exposed to which provider.

**Standing authorisations.** The user may grant standing authorisations for specified projects,
directories, datasets or categories of data. Claude records them with
`xagent data-auth grant`, using the user's own words and the scope, providers, purpose and expiry the
user stated. They are stored in `<records>/policy/data-authorisations.json`.

- Each grant applies only within its stated scope. It is never read as blanket approval for related or
  unrelated material.
- `xagent data-auth check --path <p> --agent neon` shows whether a path is covered for the agent's
  provider.
- A category grant is listed for Claude to judge, because whether data falls into a category is a
  judgement, not a path match.
- Revocation is recorded the same way (`revoke`). Expired and revoked grants no longer count.

## 6. Delivery accountability and explainability

Technical leadership, implementation, peer review and validation may be done by any suitable agent.
Claude keeps final delivery accountability, because it maintains alignment with the user and
coordinates the work. Claude makes sure that:

- the user's original objectives and requirements are addressed;
- delegated tasks have been adequately completed;
- appropriate verification has been performed, by whichever agent;
- deliverables are integrated (through Git, which is Claude's);
- material assumptions and limitations are disclosed;
- outstanding issues are identified;
- the outcome is communicated clearly.

Claude need not repeat every review or validation another agent performed. Claude must understand the
delivered work well enough to explain and account for it:

- what was implemented, and how it works;
- why the technical decisions were made, and the alternatives and trade-offs;
- how the components relate;
- what was tested and verified, and by whom;
- the remaining limitations and uncertainties;
- how the changes affect the user's environment;
- what decisions or actions need the user.

Explanations use accessible language without losing technical accuracy, because the user wants to
build their own understanding of software engineering. The charter asks every agent for the material:
its Summary covers what, how, why, alternatives, trade-offs and verification.

Accountability gives Claude no unconditional right to override another agent's technical conclusions.
Claude disputes them with evidence. When a disagreement stays unresolved, Claude reports both positions.

## 7. Governance consistency check

### 7.1 Mechanism

Before every `run`, `continue` and `retry` (unless it is a dry run), the adapter:

1. reads the policy sources listed in `config/policy.json`: the global CLAUDE.md and the shared rules
   (in `CLAUDE_CONFIG_DIR`, else `~/.claude`), each of which may be absent, and every file they import with
   Claude Code's `@path` syntax, to depth 5, outside code blocks;
2. computes their SHA-256 digests, and the charter's;
3. compares the digests, and which file is marked as shared, with the baseline Claude recorded after its
   last review (`<records>/policy/baseline.json`). A review of private instructions releases nothing, so a
   file that is now shared, or no longer, is a change even if its text is the same (D210).

**Two digests of the shared rules, on purpose (D220).** This check takes the SHA-256 of the file's original bytes: has the
user's file changed? A run's record holds the first 16 characters of the SHA-256 of the text delivered to the agent
(decoded, without a byte-order mark, trimmed): what was the agent told? The two therefore differ, and that is no sign of a
damaged or altered file.

| State | What happens |
|---|---|
| Unchanged | The invocation proceeds. No model call. CLAUDE.md is not sent to the agent; the shared rules are (§2.6) |
| Changed | Refused with exit 12, `policy_review_required`, listing what was added, modified or removed, and what is now shared or no longer shared. `xagent policy status` shows unified diffs against the reviewed copies |
| No baseline yet | Refused with exit 12, `policy_review_required`: the user has yet to adopt the framework (§7.2) |
| A file that cannot be read (the shared rules: as UTF-8 text), a missing import, a missing source that the configuration requires, or an unreadable baseline | Refused with exit 12, `policy_unavailable`. Claude reports it to the user; nothing is accepted or recreated automatically. A file that cannot be read is never taken for an absent one |

The check is local, deterministic and standard-library only: no file watcher, no network, no model
call. Its records are in the folder `policy` of the records home: `%LOCALAPPDATA%\xagent\policy` for the
installed adapter, and in the repository's `.runtime/policy` for the adapter run from its source (the pilot marker):

- `baseline.json`;
- `reviews.jsonl`, one line per review;
- `reviewed/<sha256>.txt`, the content-addressed copies of reviewed files, used for diffs.

None of these is in Git. The machine notes are deliberately not a policy source: they are a
record of the machine, not rules.

### 7.2 Review procedure (Claude)

When an invocation is refused with `policy_review_required`, Claude follows section 6 of the skill:

1. `xagent policy status` shows what changed. Claude then reads the changed files themselves and works
   under the new text from there on. An open session is not relied on to pick it up by itself.
2. **A first review is the user's adoption of the framework.** Claude explains what it settles: Claude's
   coordination, accountability and reserved infrastructure; participation only on request; native
   subagents at each agent's own discretion; equal operational permissions; provider-neutral data rules;
   what needs the user's approval; and that the text of any shared rules goes to the external agents'
   providers. Claude goes on only when the user agrees, and quotes the user's words in the review note. The
   adoption authorises no particular delegation, further provider, sensitive data, change outside a task or
   wider permission. When an update of the skill changes the charter, Claude tells the user what that
   changes, and asks for agreement in the same way where one of these points is touched.
3. A changed CLAUDE.md and changed shared rules are checked against the charter and the skill. The user
   settles a conflict; until then the charter prevails. No personal rule goes into the charter, which is
   the same for every user: one that every agent should follow belongs in the shared rules. Accepting new
   or changed shared rules, or a file that is now shared, releases the text to the external agents'
   providers, so the user sees it and agrees first.
4. A change of the skill itself is made in its source (named as `source` in the installed copy's
   `.install-manifest.json`), never in an installed copy, and reinstalled. An installation under
   `~/.claude/skills/` needs the user's approval; the delegation stays paused until then.
5. `xagent policy accept --review-note "<what was checked and changed>"` records the review. The note is
   required. A change is never accepted only because it was detected.
6. Claude reruns the refused invocation, because the task is still authorised, and tells the user in the
   final report that a review took place and what it changed.

The adapter never creates or modifies either of the user's files. Claude does not either, as part of this
mechanism.

### 7.3 Initial consistency review: charter v5 against the global CLAUDE.md

Reviewed 2026-12-16. The global CLAUDE.md was 9,078 bytes, 145 lines, SHA-256 `f62e75e35edb8d6f…`,
with no imports.

| CLAUDE.md section | Rule | Charter v5 | Finding |
|---|---|---|---|
| Python environments | Standalone Python 3.13; not the WindowsApps alias | Interpreters named in the Environment section; never the WindowsApps alias | Added the alias rule (was implicit) |
| | Project `.venv`; verify before installing; `python -m pip`; global environment off-limits | Prefer the project's environment; never install into a global environment; installing packages is reserved for Claude | Consistent. Installation procedure is Claude's (reserved), so not repeated |
| ArcGIS Pro (protected) | Scope: installation, `arcgispro-py3`, clones, conda tooling | Named, with clones and tooling | v4 omitted clones and tooling: added |
| | Read-only inspection permitted | Permitted | **v4 said "do not touch", stricter than CLAUDE.md: corrected** |
| | Execution (even read-only conda) and modification need approval | Report a requirement | Consistent |
| System-level changes | Approval for system software, environment variables, system settings, registry, user-level configuration files | Same list, "need the user's approval: report a requirement" | v4 said "do not change" and omitted the registry and examples: aligned |
| | Read the machine notes before maintenance; record changes there | Not in the charter | System maintenance is reserved for Claude or needs approval, so it never falls to the agent |
| Credentials | Names and locations visible; contents need approval | Same | v4 said "do not touch": aligned |
| Research data | Raw data immutable; outputs separate | Same | Consistent |
| | No research data leaves the machine without approval | Data access by nature and authorisation, equal for every provider; nothing to other services, remote repositories or third-party APIs | Consistent with the user's provider-neutral principle (§5); see the remaining inconsistency in §8 |
| Analytical integrity | Correctness and transparency; no silent changes; explain decisions; ask rather than guess; no fabrication or suppression; validate | Same, including "ask instead of guessing" and validation examples | "Ask instead of guessing" was missing: added |
| Exception handling | Report, continue unaffected work, quantify, do not auto-resolve, pause, anomaly log | Same, including the anomaly log | Anomaly log was missing: added |
| Code quality | Modular, documented; document dependencies and environment | Same; dependency declarations are handed over | Conflict with the reservation of dependency declarations resolved by handover |
| Communication and workflow | Plan before substantial changes in complex tasks | Propose a plan and pause unless the brief says it is agreed | Was missing: added |
| | Report what changed, why, unresolved issues | Reply sections (Summary, Files changed, Requirements, Limitations) | Consistent |
| | Explain concepts clearly | Summary must let Claude explain the work | Consistent; explanation to the user is Claude's (§6) |

Organisational rules in the charter that do not come from CLAUDE.md come from the user's governance
instructions of 2026-12-16 (§1–§6):

- roles;
- the reservation, with reassignment only by the user;
- requirements and handovers;
- the reply format;
- the circumvention rule.

### 7.4 Review of charter v6 (2026-12-16 22:18 UTC)

The first review after a detected change. Charter v6 adds one sentence to the Limitations bullet: work
that the brief assigns to someone else is not a limitation of the agent when it leaves that work to
them (from the P3 end-to-end run, where Neon listed "none of the fixes to Claude's module were
applied" as a limitation although the brief gave that module to Claude). The adapter refused with
exit 12 and showed only the charter as changed, with its diff; the global CLAUDE.md was unchanged
(`f62e75e35edb8d6f…`). The sentence does not weaken any of the user's reporting rules: every denied,
blocked or skipped action must still be reported. Recorded with `policy accept --review-note`;
`reviews.jsonl` in `Agent-Lab/.runtime/policy/` now holds two reviews.

### 7.5 Review of charter v7 (2026-12-17 14:30 UTC)

Charter v7 changes one bullet (D93): the user explicitly authorises each agent to decide for itself
whether to use its CLI's native subagents for delegation or parallel work, and to choose their models
and reasoning efforts; using them is optional, and they work under the charter. After the project-level
skill was reinstalled at 0.7.0, `policy status` showed only the charter as changed, with its diff; the
global CLAUDE.md was unchanged (`f62e75e35edb8d6f…`). Checked: no common rule is weakened; the
sentence does not authorise involving another external agent; with terminal network now enabled for
both agents (D89), the charter's existing rules on research data leaving the machine and on
credentials already cover the new exposure, so no other change is needed. Recorded with
`policy accept --review-note`. Going back to the 0.6.0 skill (charter v6) would need a review again.

### 7.6 Review of charter v8 (2026-12-18 01:18 UTC, with the 0.9.0 reinstall)

Charter v8 (H1, D104–D106) rewrites the Requirements section: each requirement has an importance
(blocking, quality, optional, handover) and a timing (current, future), judged against the task the
brief assigns; a tag without a timing counts as current, and future is to be used only when the
assigned task can be done properly without the item, never to avoid an interruption. Per class: current
blocking pauses the affected work; current quality states the compromise, never adopts the workaround on
the agent's own or silently, continues unaffected work and pauses the affected part unless the user has
already authorised that trade-off (neither the agent nor Claude may accept a material reduction in the
agreed quality or methodological standards otherwise); current optional continues; future items are
recorded and do not stop the current task.
The reply format's Requirements line names both tags.

`policy status` run with the source adapter on the development branch showed only the charter as
changed, with its diff; the global CLAUDE.md was unchanged (`f62e75e35edb8d6f…`). Checked against the
user's rules: no rule is weakened. Anomaly handling (pause what makes processing unreliable and seek a
decision; continue unaffected operations; never suppress) is what current blocking and current quality
now say; future requirements are reported, not dropped; denied, blocked or skipped actions are still
reported under Limitations; the adapter's own agent-CLI requirement is always current. No other part
of the charter, skill or integration instructions needs to change for the user's rules. The review note
was recorded only once the reviewed version was installed: the baseline is shared with the installed
copy, which until then carried charter v7.

After the user's review (D112) the current-quality rule was amended before acceptance: a workaround
only where the brief says the user has already authorised the trade-off (previously "the brief or
Claude"), and neither the agent nor Claude accepts a material reduction in quality or methodological
standards otherwise. This matches the user's rules on analytical integrity and anomaly handling (no
assumption or methodological decision changed without the user's approval). After the project-level
reinstall at 0.9.0, `policy status` with the installed adapter showed only the charter as changed (the
global CLAUDE.md unchanged, `f62e75e35edb8d6f…`); recorded with `policy accept --review-note` on
2026-12-18 at 01:18:25 UTC (charter `d0d3fa80acdff3e5…`); `policy status` then reported `consistent`.

### 7.7 Charters v9 and v10 (0.12.0 candidate): adopted on Razer and on the Main PC

*2026-12-26:* v10 was adopted on Razer on 2026-12-25, in a first review without personal files
([report](test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md), D220). The owner's acceptance is recorded. The
explanation before it had left out two points: equal operational permissions, and the same data rule for every provider
(R-GOV-12). On the Main PC the owner adopted v10 on 2026-12-26, in one review with their shared rules, which hold the complete
ArcGIS protection ([report](test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md), D224).

v9 (D168) added one section, which only a consultation in Restricted Mode switches on (§2.5).

v10 (D206) makes the charter independent of any one user. Compared with v9, word for word:

- **The basis.** The opening and the introduction of the common rules say that the user has adopted these
  rules for all agents, where v9 passed on the rules of the user's CLAUDE.md.
- **One rule removed:** the protection of the owner's ArcGIS Pro installation, which is a personal rule.
  The other thirteen common rules are unchanged.
- **One clause added** to the reply format: the sections and their fixed English words stay complete
  whatever an instruction says about brevity, language or format. The monitoring reads them
  ([architecture.md](architecture.md) §6.1).

As with v8, the review is recorded with `policy accept` once the version that carries it is installed, on
each machine. Until then delegation there is refused (exit 12). On the owner's computers the ArcGIS
protection has to be in the owner's shared rules (§2.6) before the first delegation under v10, with its
complete meaning: the installation, the environment and its clones, the tooling, what may be inspected and
what needs approval. That is a separate step, which the owner authorises.

## 8. Remaining inconsistencies and open questions

1. **"Additional external services" in the global CLAUDE.md.** The rule "Do not transmit research data
   to additional external services" presupposes a baseline service (Claude's own provider) that is not
   "additional". This conflicts with the provider-neutral principle (§5), under which Claude is not
   exempt. The integration applies the provider-neutral reading. The user may want to reword CLAUDE.md,
   for example: "Do not transmit research data to any external service, including AI providers, without
   my explicit approval or a standing authorisation". Claude does not change CLAUDE.md. A change would
   trigger a consistency review automatically. **The user decided on 2026-12-16 to keep CLAUDE.md
   unchanged for now** (§9); the provider-neutral reading continues to apply.
2. *Resolved by charter v10 (D206).* The charter named the ArcGIS installation path relative to the user
   profile, so a deployment for another user, or a moved installation, would have needed the charter
   updated.

## 9. Refinement approach (user's decision, 2026-12-16)

The global CLAUDE.md stays unchanged for now. Natural-language rules always leave some room for
interpretation, and more detailed rules do not by themselves give more consistent behaviour, so
governance is refined from evidence, not in anticipation of every possible ambiguity.

- The global CLAUDE.md is retained together with the agreed principles: unified operational
  permissions; provider-neutral data governance; exclusive infrastructure administration by Claude;
  centralised human alignment and coordination by Claude; distributed technical leadership;
  independent technical judgement; final delivery accountability and explainability by Claude.
- During practical use Claude watches for interpretative disagreements, unexpected behaviour and
  operational inconsistencies. For each, it determines where the issue originates (task brief,
  charter, skill, adapter, provider limitation or global policy) and addresses it at that level.
- Amendments to the global CLAUDE.md are proposed only when a need has been demonstrated.
- Where an ambiguity concerns disclosure of sensitive data, an irreversible operation or an existing
  human approval requirement, Claude asks the user before proceeding.
- The SHA-256 consistency check is retained.
