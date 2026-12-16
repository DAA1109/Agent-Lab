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
  infrastructure needs to Claude as "Infrastructure requests". Claude handles them under the user's
  existing rules.
- The user's existing restrictions (protected installations, system changes, credentials, research
  data, approvals) apply to both agents.

These principles apply to every external agent and every project, not only to Agent-Lab.

## 3. Components

```
User ── natural language ──▶ Claude Code  (interface, orchestrator, integrator)
                               │ skill "external-agents" (Phase 3): interprets the request,
                               │ writes the brief, chooses the pattern, integrates the result
                               │ 1. brief → a file          (file tool: no shell involved)
                               │ 2. adapter → Git Bash      (only flags and paths on the command line)
                               ▼
                  xagent.py   (Invocation Adapter: Python 3.10+, standard library only)
                    registry → driver → direct process start (no shell)
                    charter + brief → prompt → argv or file
                    timeouts · JSON parsing · limitation detection · run record
                               ▼
                  agy.exe     (separate harness: own sign-in and own configuration, never modified)
                               ▼
                  Gemini 4 Neon
```

| Component | Location (deployable unit) | Responsibility |
|---|---|---|
| Delegation skill | `src/external-agents/SKILL.md` + `reference/` (Phase 3) | Recognise explicit requests, choose a collaboration pattern, write self-contained briefs, coordinate exchanges, integrate and verify results |
| Invocation Adapter | `src/external-agents/scripts/xagent.py` | Reliable invocation, prompt handling, model and access selection, timeouts, JSON parsing, error and limitation reporting, run records |
| Agent registry | `src/external-agents/config/agents.json` | Agent names, drivers, executables, allowed models, access profiles, defaults |
| Operating charter | `src/external-agents/config/charter.md` | Governance rules and the reply format, added to every task |

The folder `src/external-agents/` is self-contained: no path in it refers to Agent-Lab.

## 4. Invocation path

1. Claude writes the brief with its file tool (into the session's scratch folder). The prompt text never
   appears on a command line, so neither PowerShell's quoting bug nor shell expansion can alter it.
2. Claude runs `py -3.13 -I <skill>/scripts/xagent.py run neon --brief-file <path>` through the Bash
   tool. Only flags and paths appear on that command line.
3. The adapter builds the prompt: **charter + brief** (or a short follow-up note + brief for
   `continue`).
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

**Instruction.** The charter (`config/charter.md`, version 1) is placed before every brief. It sets out:
- Neon's development scope;
- the tasks reserved for Claude;
- the user's standing restrictions;
- a fixed reply format ending in Summary, Files changed, Commands run, Limitations, Infrastructure
  requests and Open questions.

**Detection.** After each run the adapter compares two Git snapshots of the workspace, taken before and
after the run. These governance events give the outcome `success_with_limitations` (exit code 10):
- HEAD moved;
- the current branch or references changed;
- the repository's Git configuration or hooks changed;
- an environment directory (`.venv`, `venv`, `env`, `node_modules`) changed;
- infrastructure files changed (for example `.claude/`, `requirements*.txt`, `pyproject.toml`,
  `.gitignore`, `CLAUDE.md`);
- any file changed during a `read-only` run.

Every changed path is also listed for Claude to check against Neon's "Files changed" section.

**Limits of technical enforcement** (the rules are enforced by instruction; these limits are deliberate,
to avoid unnecessary complexity):

1. Nothing *prevents* Neon from running `git commit` or `pip install`. The adapter detects such actions
   afterwards, and Claude handles the consequences.
2. Changes are observed, not attributed. Claude's or the user's simultaneous edits are reported too.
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
| `agent_report` | The "Limitations" section required by the charter | Neon's own report |
| `heuristic` | Denial or inability phrases in Neon's prose. Code blocks and the reported sections are excluded | Text pattern; false positives are possible and are labelled as heuristic |
| `workspace_evidence` | The Git snapshots in section 5 | Structured |

If the transcript can't be found, the result carries a warning saying that denied steps and the model
could not be verified.

## 7. Errors

| Exit code | Meaning |
|---|---|
| 0 | Success with no findings |
| 10 | `success_with_limitations`: findings to review |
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
- When a run ends, processes the agent left running are also ended.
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
- **New CLI:** a driver class implementing:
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

- **Install:** copy `src/external-agents/` (without `__pycache__/`, which the tests create there) to
  `~/.claude/skills/external-agents/`. Add the allow rule
  to `~/.claude/settings.json` (backed up first, approved by you).
- **Run records:** go to `%LOCALAPPDATA%\xagent`.
- **Record of the change:** written in `C:\Research\Main PC\machine-notes.md`.
- **Agent-Lab afterwards:** it stays the development source. A user-level skill overrides a project skill
  with the same name, so the pilot copy is removed from `Agent-Lab/.claude/skills/` at deployment.
- **Not included in v1:** MCP, ACP, plugins, hooks and external orchestration frameworks.
