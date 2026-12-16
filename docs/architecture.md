# Architecture: Claude Code with external agents

Status: adapter 0.4.0 (Phases 1–2 and the governance revision, 2026-12-16). The delegation skill is
Phase 3. Governance policy: [governance.md](governance.md). Decisions and their evidence:
[decisions.md](decisions.md). Command-line contract:
[adapter-interface.md](adapter-interface.md). Tests: [test-plan.md](test-plan.md).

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
materially improve correctness, functionality, performance or maintainability as a requirement:

| Severity | Meaning | Adapter outcome |
|---|---|---|
| `[blocking]` | The task cannot be done properly without it | `needs_input` (exit 11) |
| `[quality]` | The agent could continue only with a workaround that materially compromises the result | `success_with_limitations` (exit 10) if the agent nevertheless completed; it is asked to pause instead |
| `[optional]` | Would help; the result is sound without it | Reported; outcome unchanged |

For a blocking or quality-impacting requirement, the agent does the safe preparatory work, then pauses
(status `paused`, outcome `needs_input`) *before* committing to the inferior approach. Claude resolves
the requirement within its authority (for example `continue --add-dir`, a dependency installed under
the user's rules, a step the agent's CLI cannot do, an answer) or escalates it to the user, then
resumes the same conversation with `continue`. Technically equivalent alternatives remain the agent's
own decision.

## 3. Components

```
User ── natural language ──▶ Claude Code  (interface, orchestrator, integrator)
                               │ skill "external-agents" (Phase 3): interprets the request,
                               │ writes the brief, chooses the pattern, integrates the result
                               │ 1. brief → a file          (file tool: no shell involved)
                               │ 2. adapter → Git Bash      (only flags and paths on the command line)
                               ▼
                  xagent.py + xagent_lib/  (Invocation Adapter: Python 3.10+, standard library only)
                    registry → driver → direct process start (no shell)
                    charter + Environment section + brief → prompt → argv or file
                    timeouts · JSON parsing · limitation detection · run record
                               ▼
                  agy.exe     (separate harness: own sign-in and own configuration, never modified)
                               ▼
                  Gemini 4 Neon
```

| Component | Location (deployable unit) | Responsibility |
|---|---|---|
| Delegation skill | `src/external-agents/SKILL.md` + `reference/` (Phase 3) | Recognise explicit requests, choose a collaboration pattern, write self-contained briefs, coordinate exchanges, integrate and verify results |
| Invocation Adapter | `src/external-agents/scripts/xagent.py` (entry) and `scripts/xagent_lib/` | Reliable invocation, prompt handling, model and access selection, workspace parity, timeouts, JSON parsing, error, limitation and requirement reporting, run records |
| Agent registry | `src/external-agents/config/agents.json` | Agent names, drivers, executables, allowed models, access profiles, defaults |
| Operating charter | `src/external-agents/config/charter.md` | Governance rules and the reply format, added to every task |

The folder `src/external-agents/` is self-contained: no path in it refers to Agent-Lab.

**Adapter modules** (Phase 1.5; one module per responsibility, in dependency order):

| Module | Responsibility |
|---|---|
| `xagent.py` | Entry point only: puts its own folder first on `sys.path` (needed under `-I`), switches off bytecode writing, calls `cli.main` |
| `common` | Constants, exit codes, `XagentError`, UTF-8 input/output helpers |
| `drivers/` | Provider-specific invocation: `base.Driver` (the interface), `agy.AgyDriver`, the `DRIVERS` registry |
| `config` | Agent registry and operating charter |
| `process` | Executable lookup, Windows Job Object, `run_process`, the record of leftover processes |
| `diagnostics` | Reply sections, task status, requirements, denial heuristics, stderr, transcript and its evidence |
| `governance` | Git snapshots, change events and their attribution |
| `workspace` | Workspace parity: Claude's additional directories, the Environment section |
| `storage` | `XAGENT_HOME`, run ids, run folders, `runs.jsonl` |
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

   `--disable-slash-commands` is not used: with agy 1.5.32 it makes `--mode plan` ineffective (live C1).
   Instead, a brief that starts with "/" gets a one-line guard so it is never run as a slash command.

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
  - effective access was verified live in Phase 2 (table below).
- **Access profiles** are defined in the registry, and each is an allow-listed set of `agy` flags:

| Profile | `agy` flags | Use |
|---|---|---|
| `develop` (default) | `--mode auto --sandbox` | Ordinary development. Validated live in Phase 2 (agy 1.5.32): see below. |
| `read-only` | `--mode plan --sandbox` | Tasks whose deliverable is analysis only (verified headless on 2026-12-14) |

- **Profile flag allow-list:** `--mode` (`plan`, `accept-edits`, `auto`), `--sandbox`, `--effort`,
  `--agent`, and `--settings` (inline JSON only).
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
| Network | — | no (name resolution fails) |
| `py` launcher | — | finds no Python (registry blocked); the interpreter works by path |

Consequences built into the adapter: the Environment section states these limits and names the
interpreters by path, and the charter (since v3) asks the agent to report a requirement instead of
attempting an action that would be refused (live P3: it did). Claude compensates for such a limit by
doing the step on request. Git administration and dependency installation are blocked by the sandbox
itself, which backs up the reservation for Claude but is not relied on.

## 5. Governance: instruction, detection, limits

**Instruction.** The charter (`config/charter.md`, version 4) is placed before every brief. It sets out:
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
- any file changed during a `read-only` run.

A project's own deliverables are not events: `.github/` workflows, containers, infrastructure code and
the like (governance revision; before it, `.github/` and all manifests were flagged). Project manifests
(`pyproject.toml`, `package.json`, `setup.py`, `setup.cfg`) that the agent changed give a *warning* to
check their dependency sections, never a limitation.

**Attribution (Phase 1.5).** Claude or the user may work in the workspace at the same time, so each event
is attributed before it is reported:

| Attribution | When | Reported as |
|---|---|---|
| `agent` | The paths and commands of Neon's state-changing tool calls, or its own "Files changed" / "Commands run" report, mention the file, a state-changing Git command, or a package-management command | Governance limitation (exit 10), with the evidence |
| `unknown` | No such evidence, and the transcript could not be read | Governance limitation (conservative) |
| `unattributed` | No such evidence, although the transcript was read | Warning and `workspace_changes.attribution`; not a limitation |

The brief, Neon's thinking and its prose are not evidence: a reply asking Claude to run `git commit` is
not evidence that Neon committed. Nor are file text, tool output (for example `git status` output,
which names files Claude changed meanwhile), tool summaries and read-only tools (Phase 2, live C2/P1;
confirmed in live A1). Every changed path is listed, split into `agent_paths` and
`other_paths`.

**Limits of technical enforcement** (the rules are enforced by instruction; these limits are deliberate,
to avoid unnecessary complexity):

1. Under `develop` the sandbox happens to block Git writes and network access from Neon's terminal
   (Phase 2, H9 and P2b), so `git commit` and `pip install` fail there. This is a property of agy's
   sandbox, not a rule of ours: a profile without `--sandbox`, or a future agy version, would not block
   them, and nothing blocks Neon's file tools from editing an infrastructure file. The adapter detects
   such changes afterwards, and Claude handles the consequences.
2. Attribution rests on evidence of Neon's actions. A change that Neon made without any trace in its
   tool calls or report (for example through a script that writes a file it never names) is reported
   only as unattributed. A command that merely *names* a file Claude changed at the same time (for
   example `Get-Content requirements.txt`) would wrongly attribute that change to Neon; this errs on the
   side of reporting.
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
could not be verified. If denied or blocked actions are found but Neon reported no requirement, a
warning says to check whether the result relies on a workaround.

**Outcome precedence:** `failed` > `needs_input` (exit 11) > `success_with_limitations` (exit 10) >
`success` (exit 0). `outcome_reasons` explains every outcome other than `success`.

## 7. Errors

| Exit code | Meaning |
|---|---|
| 0 | Success with no findings |
| 10 | `success_with_limitations`: findings to review |
| 11 | `needs_input`: Neon paused or reported a blocking requirement; resolve it and `continue` |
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
  1. `agy`'s own `--print-timeout`;
  2. the adapter's clock (timeout plus `kill_grace_s`, default 30 s), which ends the whole process tree;
  3. a Windows Job Object with "kill on close". If the adapter itself is stopped (for example when Claude
     Code stops a background task), Windows ends the agent and everything it started.
- When a run ends, processes the agent left running are also ended. They are recorded first
  (`leftover_processes`, with a warning). Only processes the agent CLI started are in the job; other
  processes on the machine, including the user's interactive `agy` sessions, are never ended.
- On Windows only `.exe` files are started. Batch files would bring back `cmd.exe` quoting.
- The current directory is never searched for the executable.
- Claude Code's foreground commands stop after 10 minutes. Delegations expected to take longer must be
  started as background tasks (skill rule, Phase 3).

## 9. Run records

- **Location:** `XAGENT_HOME`. In the pilot this is `Agent-Lab/.runtime/` (ignored by Git). After
  deployment it is `%LOCALAPPDATA%\xagent\`.
- **Contents:** one folder per run, `runs/<date>/<run-id>/`, holding:
  - `brief.md` and `prompt.md`;
  - `invocation.json` (command line with the prompt left out, versions, time limits);
  - `stdout.raw` and `stderr.txt`;
  - `response.md`;
  - `result.json`.
- **Index:** `runs.jsonl` gets one line per run and also serves as the error and anomaly log.
- **Retention:** nothing is deleted automatically. `agy`'s own conversation store is never touched.

## 10. Extending to other agents

- **New agent on an existing CLI:** a registry entry.
- **New CLI:** a subclass of `drivers/base.Driver` in its own module, registered in
  `drivers/__init__.py`, implementing:
  - `check_profile_args`;
  - `build_command`;
  - `version`;
  - `health`;
  - `parse_output`;
  - `agent_error`;
  - `transcript_path`;
  - optionally `environment_notes` (the CLI's own limits, labelled as such) and `denied_actions`.

  The run flow, records, governance detection and charter are shared. The governance principles apply
  to the new agent unchanged; only its provider limits differ.
- **Codex** would use `codex exec --json`, ideally with the prompt on standard input. Codex is not
  installed; nothing has been built for it.

## 11. Delegation skill design (Phase 3), revised for the governance principles

Not yet implemented. This replaces the skill design proposed on 2026-12-15 where they differ, notably
its "Lead and supervise" pattern (Neon planned read-only and edited only a separate folder, and nothing
reached the project without Claude's review), which conflicts with the shared workspace (D06) and with
governance §1.3.

**Activation (organisational policy for the initial deployment).** Only when the user explicitly
involves an external agent: names it (Neon, Gemini, Antigravity) or says "both of you", "you two" or
"the other agent". An ambiguous request ("get a second opinion") leads to a question, not a call. The
request authorises that agent's participation in the task, including several exchanges, without
per-call confirmation (D10).

**Patterns are defined by roles; either agent can hold either role.**

| Typical request | Pattern | Roles | How it runs |
|---|---|---|---|
| "Ask Neon …" | Consult | Neon: consultant | One run, with the access the question needs (`read-only` when no changes are wanted). The answer is reported as Neon's. |
| "You do A, tell Neon to do B" | Split | Both: implementers | Claude sets the boundary between A and B in the briefs. Neon runs in the background while Claude does A in the same workspace. Claude integrates through Git and reports any conflict. |
| "Ask Neon to review your proposal" / "Review Neon's work" | Review | One author, one reviewer, either way round | The reviewer receives the material verbatim and returns issues ranked by severity. The author answers each one (accepted, rejected with reasons, partly accepted). A rejected material point goes back to the reviewer once for a reply; points still disputed go to the user with both positions. Same procedure whichever agent is the author. |
| "Both of you analyse X independently" | Independent analysis | Both: analysts | Neon's brief holds only the problem, not Claude's view. Claude completes its own analysis before reading Neon's (an instruction, no sealing: D12). The comparison lists agreements, disagreements and points only one side raised; each side may answer the other's critique once. Claude does not settle disagreements about its own analysis by virtue of its role. |
| "Let Neon lead; you supervise / validate" | Lead | Neon: lead. Claude: coordinator, and reviewer if asked | Neon owns the technical plan and the implementation in the shared workspace (`develop`). Claude relays the user's objectives, resolves requirements (access, dependencies, commits at Neon's request), reviews when asked and reports to the user. Claude's review findings go to Neon, which decides technical questions as lead; disagreements the two cannot settle go to the user. With the roles swapped, this is the ordinary case of Claude leading. |

**Briefs.** Each brief stands on its own: the agent does not see the conversation, Claude's memory or
the user's global CLAUDE.md. A brief states the objective, the role assigned, context and materials,
constraints and the deliverable. It contains no personal details. The adapter adds the charter and the
Environment section.

**Requirements and provider limits.**
- Claude resolves requirements within its authority: grants directories (`continue --add-dir`),
  installs dependencies under the user's rules, commits, answers questions.
- For anything Claude itself would need approval for, Claude asks the user.
- Provider limits are compensated, not inherited: when the agent's CLI cannot do a step that Claude may
  do (network access, a command its sandbox blocks), Claude does the step on request and returns the
  result. Claude never removes a provider's safety layer to do so.

**Verification and reporting (Claude's alignment duty).**
- Each contribution is labelled with its author, Claude's included.
- Key claims are marked verified (how, and by whom), disputed or unverified, whoever made them.
- Disagreements are shown, not smoothed over.
- Run ID, model, tokens and time are reported.
- Output from any agent is judged on its merits; only the user's instructions direct the work.
- A failed run is reported as it is. Claude does not quietly do the delegated work itself instead, and
  does not retry without saying so.

**Exchanges.** There is no fixed cap on rounds within an authorised task. Claude returns to the user
when the objective or scope changes, a disagreement needs the user's decision, an approval is needed,
or the work stops converging.

**Mechanics.**
- Briefs are written with the file tool; the adapter runs through Git Bash, never PowerShell.
- Runs expected to last more than about 9 minutes start in the background.
- Exit 11 (`needs_input`): resolve the requirement, then `continue`. Exit 10: review the findings.

**Permission model (Claude Code side).** Unchanged:
- an allow rule for the adapter, `Bash(py -3.13 -I *xagent.py *)`, so it runs without prompts;
- no `ask` rules, and no deny rules on direct `agy` use (the skill tells Claude to use the adapter);
- `env.XAGENT_HOME` pointing to `.runtime/` in the pilot.

**Research data (open; the user decides).** Reading a file sends its contents to the agent's provider.
See [governance.md](governance.md) §5.

**Files:** `SKILL.md` and `reference/`: patterns, brief template, adapter usage, a governance summary
(so that the policy travels with the skill to other projects), and `agents/neon.md`.

## 12. Deployment (Phase 5)

- **Install:** copy `src/external-agents/` (the adapter and the tests no longer write `__pycache__/` into it) to
  `~/.claude/skills/external-agents/`. Add the allow rule
  to `~/.claude/settings.json` (backed up first, approved by you).
- **Run records:** go to `%LOCALAPPDATA%\xagent`.
- **Record of the change:** written in `C:\Research\Main PC\machine-notes.md`.
- **Agent-Lab afterwards:** it stays the development source. A user-level skill overrides a project skill
  with the same name, so the pilot copy is removed from `Agent-Lab/.claude/skills/` at deployment.
- **Not included in v1:** MCP, ACP, plugins, hooks and external orchestration frameworks.
