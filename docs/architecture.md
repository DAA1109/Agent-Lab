# Architecture: Claude Code with external agents

Status: Phase 1 implemented (adapter and offline tests), 2026-12-16. The delegation skill is Phase 3.
Decisions and their evidence: [decisions.md](decisions.md). Command-line contract:
[adapter-interface.md](adapter-interface.md). Tests: [test-plan.md](test-plan.md).

## 1. Purpose

Claude Code stays the user's only interface. When the user explicitly asks, it delegates work to an
external agent (currently Gemini 4 Neon through the Antigravity CLI, `agy`) and integrates the result.
The design keeps both harnesses independent, works across projects after one deployment, and can
take other agents later (for example Codex).

## 2. Roles and authority

Two hierarchies are kept apart.

**Orchestration hierarchy (who decides and integrates)**

1. The user holds final authority.
2. Claude is the user's interface, the orchestrator, the integrator and the final reviewer.
3. Neon is an independent agent that does delegated work and exercises its own technical judgement.

**Operational permissions (who may do what in a project)**

- Claude and Neon have *equivalent* permissions for ordinary development in the shared workspace:
  read project context, change files, run builds, tests and other normal development commands.
- *Infrastructure management* stays with Claude:
  - Git administration (commits, branches, merges, repository management);
  - dependency and environment management;
  - agent configuration, integration and orchestration;
  - shared tooling configuration;
  - final integration and validation of deliverables.
- Neon may *inspect* infrastructure (Git status, diffs, history, environment information). It sends
  infrastructure needs to Claude as *requirements* (below). Claude handles them under the user's
  existing rules.
- The user's existing restrictions (protected installations, system changes, credentials, research
  data, approvals) apply to both agents.

These principles apply to every external agent and every project, not only to Agent-Lab.

**Genuine operational requirements.** Neon should not settle for a workaround just because it lacks a
permission, dependency, tool, resource, access or piece of information. It reports what would
materially improve correctness, functionality, performance or maintainability as a requirement:

| Severity | Meaning | Adapter outcome |
|---|---|---|
| `[blocking]` | The task cannot be done properly without it | `needs_input` (exit 11) |
| `[quality]` | Neon could continue only with a workaround that materially compromises the result | `success_with_limitations` (exit 10) if Neon nevertheless completed; Neon is asked to pause instead |
| `[optional]` | Would help; the result is sound without it | Reported; outcome unchanged |

For a blocking or quality-impacting requirement, Neon does the safe preparatory work, then pauses
(status `paused`, outcome `needs_input`) *before* committing to the inferior approach. Claude resolves
the requirement within its authority (for example `continue --add-dir`, a dependency installed under
the user's rules, an answer) or escalates it to the user, then resumes the same Neon conversation with
`continue`. Technically equivalent alternatives remain Neon's own decision.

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
   - `--disable-slash-commands` (a brief starting with "/" is never run as a command);
   - `--print-timeout <timeout>s`;
   - `--model`;
   - the access profile's flags;
   - `--conversation <id>` for follow-ups.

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
    directories, the project's virtual-environment interpreter, and the instruction to report a
    requirement rather than work around missing access, tools or packages;
  - `continue --add-dir` grants further directories in the middle of a task, for example to resolve a
    requirement;
  - whether these give Neon *effective* access equal to Claude's is verified live in Phase 2, not
    assumed.
- **Access profiles** are defined in the registry, and each is an allow-listed set of `agy` flags:

| Profile | `agy` flags | Use |
|---|---|---|
| `develop` (default) | `--mode auto --sandbox` | Ordinary development. `agy`'s auto mode approves routine actions and escalates risky ones. Headless, an escalation is denied, and the adapter detects the denial. **Provisional** until the Phase 2 tests. |
| `read-only` | `--mode plan --sandbox` | Tasks whose deliverable is analysis only (verified headless on 2026-12-14) |

- **Profile flag allow-list:** `--mode` (`plan`, `accept-edits`, `auto`), `--sandbox`, `--effort`,
  `--agent`, and `--settings` (inline JSON only).
- **Never allowed, whatever the registry says:** `--dangerously-skip-permissions`, `--continue`,
  `--remote-agent` and any other flag outside the allow-list.

## 5. Governance: instruction, detection, limits

**Instruction.** The charter (`config/charter.md`, version 2) is placed before every brief. It sets out:
- Neon's development scope;
- the tasks reserved for Claude;
- how to report requirements, and when to pause (section 2);
- the user's standing restrictions;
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
- infrastructure files changed (for example `.claude/`, `requirements*.txt`, `pyproject.toml`,
  `.gitignore`, `CLAUDE.md`);
- any file changed during a `read-only` run.

**Attribution (Phase 1.5).** Claude or the user may work in the workspace at the same time, so each event
is attributed before it is reported:

| Attribution | When | Reported as |
|---|---|---|
| `agent` | Neon's transcript steps or its own "Files changed" / "Commands run" report mention the file, a state-changing Git command, or a package-management command | Governance limitation (exit 10), with the evidence |
| `unknown` | No such evidence, and the transcript could not be read | Governance limitation (conservative) |
| `unattributed` | No such evidence, although the transcript was read | Warning and `workspace_changes.attribution`; not a limitation |

The brief, Neon's thinking and its prose are not evidence: a reply asking Claude to run `git commit` is
not evidence that Neon committed. Every changed path is listed, split into `agent_paths` and
`other_paths`.

**Limits of technical enforcement** (the rules are enforced by instruction; these limits are deliberate,
to avoid unnecessary complexity):

1. Nothing *prevents* Neon from running `git commit` or `pip install`. The adapter detects such actions
   afterwards, and Claude handles the consequences.
2. Attribution rests on evidence of Neon's actions. A change that Neon made without any trace in its
   transcript or report (for example through a script that writes a file it never names) is reported
   only as unattributed. How `agy` logs tool calls is verified in Phase 2.
3. Package installation is detected only coarsely: through the timestamps of environment folders inside
   the workspace. Installations elsewhere (user or global sites) are not seen.
4. Ignored files (for example `.runtime/`, `.venv/` contents) are outside `git status` and are not
   listed.
5. Optional hardening, to evaluate in Phase 2: `agy`'s session-only `--settings` could deny specific
   commands (for example `git commit`). The rules would then be enforced and the denials would show in
   the transcript, without changing `agy`'s own configuration. The access profiles already accept
   `--settings`.

## 6. Detecting soft denials and incomplete work

`agy` documents that headless runs *auto-deny* actions that need approval and still finish
successfully. The adapter therefore never trusts `status: SUCCESS` alone. It combines several sources
of evidence; any finding gives the outcome `success_with_limitations` and exit code 10.

| Basis | Source | Strength |
|---|---|---|
| `transcript` | `agy`'s per-conversation `transcript.jsonl`: any step whose status is not `DONE`; also the model that actually answered | Structured. Its location is documented by `agy`; its schema is not, so the status names for denied steps are confirmed in Phase 2 |
| `agent_json` | Denial-like fields in `agy`'s JSON, an `error` field next to `SUCCESS`, an empty response | Structured |
| `stderr` | A mode or sandbox fallback warning (`agy` documents one for `--mode auto`) | Text pattern |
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
  - `transcript_path`.

  The run flow, records, governance detection and charter are shared.
- **Codex** would use `codex exec --json`, ideally with the prompt on standard input. Codex is not
  installed; nothing has been built for it.

## 11. Permission model (Claude Code side), planned for Phase 3

- The user's explicit request to involve Neon authorises Neon's participation in that task. Claude may
  hold several exchanges with Neon within it without asking again.
- **No per-call confirmation:** no `ask` rules.
- **Planned project setting:**
  - an allow rule for the adapter, `Bash(py -3.13 -I *xagent.py *)`, so the adapter runs without
    prompts in every permission mode;
  - `env.XAGENT_HOME`, pointing to `.runtime/`.
- **No deny rules on direct `agy` use.** The skill tells Claude always to use the adapter. This avoids
  adding a barrier.
- **Open point for Phase 3 (data):** your CLAUDE.md requires approval before research data goes to a
  third-party service. In the shared workspace, Neon can read and transmit whatever the project
  contains. The skill must say how an instruction to involve Neon relates to that rule in projects that
  hold research data.

## 12. Deployment (Phase 5)

- **Install:** copy `src/external-agents/` (the adapter and the tests no longer write `__pycache__/` into it) to
  `~/.claude/skills/external-agents/`. Add the allow rule
  to `~/.claude/settings.json` (backed up first, approved by you).
- **Run records:** go to `%LOCALAPPDATA%\xagent`.
- **Record of the change:** written in `C:\Research\Main PC\machine-notes.md`.
- **Agent-Lab afterwards:** it stays the development source. A user-level skill overrides a project skill
  with the same name, so the pilot copy is removed from `Agent-Lab/.claude/skills/` at deployment.
- **Not included in v1:** MCP, ACP, plugins, hooks and external orchestration frameworks.
