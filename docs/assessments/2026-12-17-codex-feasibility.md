# Codex CLI as a third agent: offline feasibility assessment

Stage 1 of the Codex integration, 2026-12-17. Offline only: no Codex or Neon model call, no paid
Claude session, no change to Agent-Lab (still at `0b408af`) or to user-level configuration.

> **Status.** Accepted by the user on 2026-12-17, as presented. The decisions of section 7 were
> taken as follows (Stage 2 instructions, same day):
> - name `codex`; default model `gpt-6.3-astra` at effort `xhigh`; explicit model and effort
>   selection allowed, including `gpt-6.2-sol` where the plan offers it; no silent substitution of
>   the main agent's model;
> - terminal sandbox network **off** during the pilot; Codex's native web research preserved where
>   available and consistent with governance;
> - Codex's normal non-interactive approval behaviour retained;
> - per-invocation configuration (command-line flags) during the pilot;
> - Stage 2 offline first; Stage 3 live testing only after a separate review. The 11-call ceiling of
>   section 8 is a provisional planning figure, not an authorisation.
>
> This document records the assessment as presented. The Stage 2 implementation and its departures
> from this proposal are described in `docs/architecture.md`, `docs/decisions.md` (D71–D83) and the
> [Stage 2 test report](../test-reports/2026-12-17-codex-stage-2.md), which also holds the revised
> Stage 3 plan. Main departure: `forced_login_method` is not used (D74).

## Evidence labels

| Label | Meaning |
|---|---|
| **[D]** | Documented by OpenAI: learn.chatgpt.com pages `codex/non-interactive-mode`, `docs/agent-approvals-security`, `codex/subagents`, and the GitHub release notes of `rust-v0.178.0` |
| **[S]** | Read in OpenAI's public source at tag `rust-v0.178.0` (commit `1009efd`), the same version as the installed binary |
| **[L]** | Observed locally on Main PC with the installed 0.178.0: help text, `features list`, the bundled model catalog, and `codex sandbox` probes (which run a command in the sandbox without any model) |
| **[N]** | Observed with Neon in Phases 2–3 (Agent-Lab test reports) |
| **[A]** | Assumption or inference, not yet verified; listed in section 6 |

Source files cited: `codex-rs/exec/src/exec_events.rs` (event schema),
`exec/src/event_processor_with_jsonl_output.rs` (how events are produced), `exec/src/lib.rs`
(turn loop, approvals, resume, exit codes, stdin), `core/src/config/mod.rs` (subagent limits),
`config/src/config_toml.rs` (`[agents]`), `protocol/src/protocol.rs` (subagent metadata),
`features/src/lib.rs`, `cli/src/main.rs`.

---

## 1. Verdict

**Feasible, with better transport and observability than Neon's.** Codex fits the existing
architecture (registry, driver, runner, governance, skill) without changing the governance
principles. Most of xagent is reused; about a third of the run pipeline needs generalising,
because it currently assumes agy's single JSON result and its transcript format.

Main strengths:
- the prompt goes through **stdin**, so there is no command-line quoting or length limit [S][D];
- the **JSONL event stream** separates commands, file changes (with paths), failures, *declined*
  actions and subagent spawns [S];
- the installation is **pinned, isolated and self-update-free** (`codex-lab` deployment).

Main gaps, all testable:
- a subagent's own actions and tokens are **not** in the stream, only in Codex's session files [S];
- exit codes are only 0 or 1, so the details must come from the stream [S];
- what a resumed conversation keeps or changes needs live confirmation (documentation and source
  differ in one detail) [D][S];
- which models your ChatGPT plan allows is not knowable offline [A].

---

## 2. Findings by area

### 2.1 Invocation and communication

- **Non-interactive run:** `codex exec [OPTIONS] [PROMPT]`. Without a prompt argument, or with
  `-`, the prompt is read from stdin [D][S][L].
  - Stdin accepts UTF-8 (a byte-order mark is stripped) or UTF-16 with a byte-order mark. Any other
    encoding is rejected with exit 1 rather than altered [S].
  - The pipe must be closed before output is awaited [L help]. xagent's `communicate()` does that.
  - Implication: no Windows command-line limit (32,767 characters), and none of the PowerShell
    quoting problems found with agy. The "file pointer" fallback xagent needs for long Neon prompts
    is unnecessary.
- **Structured output:** `--json` turns stdout into JSONL, one JSON object per line, written as each
  event happens [D][S].
  - Event types: `thread.started` (with `thread_id`), `turn.started`, `turn.completed` (with
    `usage`), `turn.failed` (with `error.message`), `item.started` / `item.updated` /
    `item.completed`, and `error` [S][D].
  - Item types [S]:
    - `agent_message` (text, optional phase) and `reasoning` (summary);
    - `command_execution` (command, output, exit code; status `in_progress`, `completed`, `failed`
      or **`declined`**);
    - `file_change` (paths with `add`, `update` or `delete`; status `completed` or `failed`;
      a declined patch is reported as `failed`);
    - `mcp_tool_call` and `web_search`;
    - `tool_call` (name only, never inputs or outputs);
    - `collab_tool_call` (subagent tools) and `sub_agent_activity`;
    - `todo_list`;
    - `error`, where `severity: "warning"` marks warnings, new in 0.178.0 [D release notes].
  - A model reroute is reported as an `error` item "model rerouted: A -> B" [S]. This is the only
    model-identity signal in the stream.
- **Final message:** the last `agent_message` of the final turn. `-o FILE` also writes it to a
  file [D][S].
  - `--output-schema FILE` constrains the final message to a JSON Schema [D][S]. It could carry
    the charter's report fields as structured data instead of parsed headings (optional, section 6).
- **Conversation ID and continuation:**
  - The `thread_id` from `thread.started` is the conversation ID [D][S].
  - `codex exec resume <id> [PROMPT|-]` continues a conversation [D][S][L]. `--last` also exists,
    but is unsuitable: it picks the newest session, which may be someone else's.
  - Resume **keeps the saved model, provider and reasoning effort** unless overridden
    [D release notes][S].
  - Resume **keeps the session's working folder, workspace roots and sandbox**. The source changes
    them only when the sandbox is given explicitly [S]. The documentation says `-C`, `--sandbox` and
    `--add-dir` placed *before* `resume` override them [D]. The `resume` subcommand itself has no
    such options [L].
  - My reading of the source is that an added folder takes effect on resume only through a legacy
    `writable_roots` setting. This is to be verified live (A4).
- **Exit codes** [S][L]: `0` when the turn completed; **`1` for everything else**:
  - a failed or interrupted turn, or a fatal stream error;
  - a rejected approval request whose rejection itself failed;
  - unreadable stdin, configuration errors, a missing schema file.

  `2` is for invalid command-line options [L]. The documentation lists no exit codes [D]. So the
  outcome has to be read from the stream: `turn.completed` / `turn.failed` / neither (= interrupted).
- **Interruption:** on Ctrl+C, exec asks the in-process server to interrupt the turn [S]. An
  interrupted turn emits **neither** `turn.completed` nor `turn.failed`, and exits 1 [S].
- **Timeouts:** exec has no overall time limit of its own [L help]. xagent's existing hard time limit
  and process-tree stop (Windows job object) apply unchanged. Because the stream is line by line,
  everything up to the stop is kept (agy's single final JSON is lost on a timeout [N]).
- **Several turns in one run:** with the `goals` feature (on [L]), exec waits for an active goal's
  follow-up turns before returning [D release notes][S]. So one run can contain several
  `turn.completed` events, and usage must be summed.
- **Git repository check:** exec refuses to run outside a Git repository unless
  `--skip-git-repo-check` is given [D][L].
- **Configuration safety:** `--strict-config` turns unknown `config.toml` keys into an error [L]. It
  addresses the silent-misspelling problem found during installation.
- **No background daemon for exec:** exec runs an in-process app server. The auto-starting daemon
  (`daemon_auto_start`) is used only by `codex remote-control` [S]. So no "spare" process is
  expected, unlike agy's self-updater [N] (to confirm: A11).

### 2.2 Execution capabilities

- **Sandbox modes:** `read-only`, `workspace-write`, `danger-full-access`, via `-s/--sandbox`
  [D][S][L]. **exec defaults to read-only** [D], so the driver always sets the mode explicitly. On
  this PC the sandbox is MXC, chosen explicitly in `config.toml` [L].
- **What the sandbox allowed in local probes** [L] (`codex sandbox`, both profiles):

  | Action | `:workspace` | `:read-only` |
  |---|---|---|
  | Read files anywhere the user can (other projects, profile, `C:\Windows`, Program Files) | allowed | allowed |
  | Write in the workspace | allowed | **refused** |
  | Write outside workspace and `%TEMP%` | **refused** (earlier test) | refused |
  | Write in `%TEMP%` | allowed (earlier test) | n/a |
  | `git status` | works | works |
  | `git add` (writes `.git`) | **fails**: `.git` is protected read-only, as documented [D] | fails |
  | Python 3.13 by full path | works | works |
  | `py` launcher | fails ("No installed Python found"), as with Neon [N] | fails |
  | Network (HTTPS) | **none** (name resolution fails) | none |

  `codex sandbox` uses the same MXC enforcement as exec, but exec's exact roots are confirmed only
  live (A13).
- **Additional directories:** `--add-dir DIR` makes more folders writable for a new run [D][S][L].
  For resume, see 2.1.
- **Network:** off by default in `workspace-write`. It is enabled by
  `sandbox_workspace_write.network_access = true` [D]. This is a decision (section 7).
- **Approvals in exec:** every approval request (command, file change, permissions, user input) is
  **rejected immediately** with "… approval is not supported in exec mode" [S]. The documentation
  agrees: "an action that needs new approval fails and Codex surfaces the error" [D].
  - The rejected command appears as `declined` in the stream [S].
  - Unlike agy, nothing in the source ends the turn because of a rejection. The model receives the
    refusal and continues (to confirm: A5).
  - exec prints a stderr warning when the thread is configured to ask a human [S].
- **Flags that conflict with your governance** (excluded from every access profile):
  - `--approve-for-me` (an OpenAI reviewer model approves escalations instead of Claude or you);
  - `--dangerously-bypass-approvals-and-sandbox`;
  - `--trust` (writes trust into the CLI's `config.toml` and lets project MCP servers run outside the
    sandbox [D]);
  - `--cloud` (runs in Codex Cloud, a different data path);
  - `--worktree` (Codex creates Git worktrees, which is Git administration);
  - `--ephemeral` (no session files, so no resume).
- **Native subagents:**
  - Enabled by default [D]. `multi_agent` is on (deprecated) and `multi_agent_v2` off [L].
  - The system actually used is chosen **per model** [S]: an explicit setting, else the model
    catalog's value, else the feature flags. In the bundled catalog every current GPT-6 model says
    `v2` [L].
  - Defaults [S]:
    - v2: `max_concurrent_threads_per_session` = 4 including the main thread, so about 3 subagents
      at once;
    - v1: 6 threads, depth 1.
  - The documentation gives no numbers [D].
  - Subagents **inherit the parent's sandbox and approval settings**, and a custom agent file cannot
    override them [D]. So Codex's subagents fall under the same permission profile, consistent with
    your principle of preserving native subagent capabilities.
  - Roles: `default`, `worker` and `explorer`, plus custom TOML agents [D].
  - Configurable: `agents.default_subagent_model` and `default_subagent_reasoning_effort`
    [D][S].
- **Model and reasoning effort:** `-m MODEL` [D][L]. Effort through `model_reasoning_effort`
  (`-c model_reasoning_effort=high`), which exec forwards to the thread [S].
  - Bundled catalog [L]: 13 selectable models, among them `gpt-6.3-astra` ("most capable"),
    `gpt-6.2-sol` ("fast, go-to model for coding"), `gpt-6.1-terra` and `gpt-5.6-*`. Effort levels:
    `low`, `medium`, `high`, `xhigh`, `max`, `ultra`, plus `persistent` on 6.3-astra.
  - **Which of these your ChatGPT plan allows is unknown offline** (A3).

### 2.3 Observability (relevant to a future independent monitor)

Three possible sources:
- **(a) the exec JSONL stream:** live, main thread only [S];
- **(b) Codex's session files ("rollouts")**, one JSONL file per thread under
  `CODEX_HOME\sessions\YYYY\MM\DD\rollout-<time>-<thread_id>.jsonl`, *including one per subagent*
  [S]. Location and format in 0.178.0 to be confirmed (A12);
- **(c) the app-server protocol:** the richest, but exec's server is in-process and cannot be
  attached to. Attaching exec to an external server (`--remote`) would make the harness depend on
  the monitor, so it is rejected.

| Need | (a) exec JSONL | (b) session files | Basis |
|---|---|---|---|
| Main agent identity | `thread_id` | file per thread | [S][D] |
| Subagent identity | thread ID in each spawn's `receiver_thread_ids` | session metadata: thread ID, nickname, role | [S] |
| Parent–child relation | `sender_thread_id` → `receiver_thread_ids` (main → child only) | `parent_thread_id` and `depth` for every level | [S] |
| Creation | spawn reported as a start/complete pair on first sight | session start | [S] |
| Completion | `sub_agent_activity: completed` **without** the agent's ID (dropped by exec); per-agent status inside the main agent's `wait`/`list_agents` calls | full | [S] |
| States | per agent: `pending_init`, `running`, `interrupted`, `completed`, `errored`, `shutdown`, `not_found`; "waiting" = the main agent's `wait` call in progress; "blocked on approval" does not occur in exec (rejected at once) | full | [S] |
| Concurrent active agents | derivable from spawns minus terminal states; approximate, because completions lack IDs | derivable | [S][A] |
| Tool activity | main agent: commands with output and exit code, file changes with paths, MCP calls, web searches, other tool names | all threads | [S][A] |
| Token usage | main thread, per turn, in `turn.completed`; **subagent tokens excluded** | per-thread token events | [S][A] |
| Real time vs after the run | real time, line by line (flushing to confirm) | written during the run (to confirm) | [S][A] |

**Consequences:**
- The stream alone can show *that* subagents ran, who spawned them and their last reported states.
  It cannot show *what* they did or what they cost. Per-agent completeness needs the session files.
- xagent itself does not need the monitor. One generic improvement would help both Claude and any
  future monitor: write the agent's stdout into the run folder **as it arrives**, instead of
  holding it in memory until the run ends. A long background delegation could then be inspected
  while it runs. It is a small change to `process.py`, with no monitor-specific dependency.
- A future monitor can be fully independent and read-only: it would read xagent run folders and
  Codex's session files, and nothing in the harness would know about it.

---

## 3. Proposed Codex driver architecture

### 3.1 Registry entry (illustrative)

```json
"codex": {
  "display_name": "Codex (OpenAI Codex CLI)",
  "provider": "OpenAI",
  "driver": "codex",
  "executable": "<resolved at deployment: %LOCALAPPDATA%\\Programs\\OpenAI\\Codex\\bin\\codex.exe>",
  "environment": { "CODEX_HOME": "<resolved at deployment: %USERPROFILE%\\.codex-cli>" },
  "environment_remove": ["OPENAI_API_KEY", "CODEX_API_KEY"],
  "prompt_transport": "stdin",
  "default_model": "<your decision>",
  "default_effort": "<your decision>",
  "models": ["gpt-6.3-astra", "gpt-6.2-sol", "..."],
  "default_access": "develop",
  "access_profiles": {
    "develop":   ["--sandbox", "workspace-write"],
    "read-only": ["--sandbox", "read-only"]
  },
  "default_timeout_s": 1200,
  "kill_grace_s": 30,
  "spare_background_processes": [],
  "validated_cli_versions": ["0.178.0"],
  "coordination": { "...": "as for Neon" }
}
```

- The executable is the **trusted absolute path**, not a PATH lookup: `codex` is deliberately not
  on PATH.
- `CODEX_HOME` is set only in the child process's environment, as the launcher README §9 specifies.
- API-key variables are removed from the child's environment, so a run can never switch from your
  ChatGPT subscription to pay-per-use API billing (none are set today).
- Machine paths are resolved by `tools/install.py` at deployment, not hard-coded in the source.

### 3.2 Command lines

New run (prompt on stdin):
```text
codex.exe exec --json --strict-config --skip-git-repo-check -C <workspace>
          -m <model> -c model_reasoning_effort=<effort>
          --sandbox workspace-write [--add-dir <dir> ...]
          -o <run_dir>\last_message.md  -
```

Continuation:
```text
codex.exe exec --json --strict-config --skip-git-repo-check -C <workspace>
          [-m <model>] [--sandbox ... --add-dir ... | -c sandbox_workspace_write.writable_roots=[...]]
          -o <run_dir>\last_message.md  resume <thread_id>  -
```

The exact placement of the overrides for resume is decided by live test L3.

### 3.3 Parsing the stream into xagent's result

The driver reads the JSONL and produces the normalised result the runner uses:

| Result field | From |
|---|---|
| `conversation_id` | `thread.started.thread_id` |
| `status` | `SUCCESS` if the last turn event is `turn.completed`; `FAILED` if `turn.failed`; `INTERRUPTED` if neither |
| `response` | last `agent_message` of the final turn (cross-checked with `-o`) |
| `usage` | sum of all `turn.completed.usage` in the run; scope **run**, not conversation |
| `denied_actions` | `command_execution` with status `declined`; `file_change` with status `failed` |
| tool evidence (attribution) | `file_change` paths and kinds, and the command strings, which is direct evidence and better than agy's transcript |
| warnings and errors | `error` items (warning severity separated), `error` events, `turn.failed.error.message` |
| model check | "model rerouted" items; later the session file's turn context (A3) |
| `subagents` (record only) | spawned thread IDs, collaboration calls and last states |

### 3.4 Provider-specific parts (stay in `drivers/codex.py`)

- **Command building:** exec and resume syntax; overrides placed before `resume`.
- **Normalising the stream** (section 3.3).
- **Environment notes for the first prompt**, labelled as limits of the CLI, not your rules:
  - `.git` is read-only, so commits go to Claude as a handover;
  - no network;
  - the `py` launcher fails, so interpreters are called by path;
  - approvals are refused in this mode, so report a requirement instead.
- **Prompt warnings**, if live test L1 shows any text that Codex interprets instead of passing on,
  for example `@file` or `$skill` mentions.
- **Version and health checks, all offline:** `--version`; `login status` (exit code only); the
  model against the bundled catalog.
- **Session-file location by thread ID** (the counterpart of agy's `transcript_path`).

### 3.5 Shared xagent code: reuse, generalise, or keep provider-specific

**Reused unchanged (or with trivial edits):**
- `storage.py` (run records), `policy.py` (SHA-256 governance consistency check and data
  authorisations), `common.py`;
- `cli.py` commands;
- coordination limits and chain summary;
- outcome decision (`decide_outcome`) and charter section parsing;
- the Windows job-object process cleanup in `process.py`;
- Git snapshots and change detection in `governance.py`;
- `workspace.py` context (already lists `AGENTS.md`, Codex's instruction file);
- the charter itself (common rules).

**To generalise** (a structural refactor first, in its own commit, as in Phase 1.5):
1. `process.run_process`: accept **stdin bytes** and an **environment**. Optionally write stdout to
   the run folder as it arrives (section 2.3).
2. Prompt transport chosen by the driver (`argv`/file for agy, `stdin` for Codex), instead of fixed
   in `runner.plan_command`.
3. A **normalised result contract** between driver and runner: status `SUCCESS`, `FAILED` or
   `INTERRUPTED`, response, usage with its scope, denied actions, tool evidence, model evidence and
   warnings. The agy driver adapts its JSON to it. `runner.classify_error` stops checking agy's
   literal `status == "SUCCESS"`.
4. Usage: subtract conversation totals only when the driver reports cumulative usage (agy), not
   per-run usage (Codex).
5. Move agy's transcript parsing from `diagnostics.py` into the agy driver. Each driver supplies
   its own evidence and step findings.
6. Make the "refusal ended the turn" requirement (`denial_stop_requirement`) a driver property
   (true for agy [N], expected false for Codex [A]).
7. Registry validation (`config.py`): `environment`, `environment_remove`, `prompt_transport`,
   `default_effort`, and an optional `--effort` for runs.
8. `governance.py`: add `.codex` to the reserved agent-configuration folders (Codex's project
   configuration and custom agents live there [D]).
9. Skill and references: phrase the Neon-specific wording for any registered agent and add
   `reference/agents/codex.md`. Your natural-language interface stays the same ("ask Codex …",
   "let Codex lead …").

### 3.6 Governance mapping

| Principle | How Codex is held to it | Enforcement |
|---|---|---|
| Unified operational permissions | Same `develop` / `read-only` profiles and the same charter; Codex's own limits (no network, `py`) stated as CLI limits | instructions + the sandbox |
| Explicit participation | Codex runs only when you name it; one instruction covers the task's lifecycle | skill (unchanged) |
| Infrastructure reserved to Claude | Git, environments, dependencies and agent configuration requested as handovers or requirements | charter; **`.git` read-only is also enforced by Codex's sandbox** [D][L]; `.codex` reserved in xagent's change detection |
| Requirements before inferior workarounds | Charter; declined actions recorded as permission limitations; no `--approve-for-me` | charter + driver detection |
| Provider-neutral data governance | Same rules as Neon and Claude; Codex's sandboxed commands can read any file you can [L], the same exposure as Neon's file tools [N] | instructions (as today) |
| Native subagents preserved | Allowed by default; they inherit the run's sandbox [D] | the sandbox |
| Delivery accountability | Run records, attribution from `file_change` evidence, reports to you | unchanged |
| Independence of harnesses | Codex keeps its own home and session store; xagent only reads them | unchanged |

---

## 4. Comparison with the Neon driver

| Aspect | Neon (agy 1.5.32) | Codex (0.178.0) |
|---|---|---|
| Executable | `agy` on PATH; **updates itself** [N] | trusted absolute path; not on PATH; pinned; no self-update [L] |
| Isolation | agy's own data folder | `CODEX_HOME` per process [L] |
| Prompt | command-line argument, file pointer above ~30,000 characters; **slash-command expansion risk** [N] | **stdin**, UTF-8, no length limit [S]; mention syntax to test (A1) |
| Output | one JSON object at the end; lost on timeout [N] | **JSONL stream**; partial output survives a stop [S] |
| Conversation | `--conversation <id>`; can change folders per call | `resume <thread_id>`; folders and sandbox **inherited** unless overridden [D][S] |
| Usage | cumulative over the conversation [N] | per turn, main thread only [S] |
| Exit code | 0 even when an action was soft-denied [N] | 0 / 1 (2 for usage errors) [S] |
| Refused action | auto-denied; **turn ends silently** with an empty reply [N] | approval rejected; command `declined`; turn continues [S], to confirm (A5) |
| Read-only mode | plan mode, which refuses every terminal command [N] | read-only sandbox: commands run, writes refused [L] |
| Writable areas | workspace, `--add-dir`, temp [N] | workspace, `--add-dir`, `%TEMP%` [L] |
| `.git` | sandboxed Git writes fail [N] | read-only by design [D][L] |
| Network in sandbox | none [N] | none by default; can be enabled [D][L] |
| Reads outside workspace | file tools read anything [N] | sandboxed commands read anything [L] |
| Subagents | not observed headless | native; spawns visible; internals in session files [S][D] |
| Attribution evidence | transcript tool calls with encoded arguments [N] | `file_change` paths + commands in the stream [S] |
| Model check | transcript model field [N] | reroute items; session files (A3) |
| Background processes | self-updater kept running [N] | none expected (A11) |
| Effort selection | encoded in the model name | separate setting [S] |

---

## 5. What a Codex integration does not change

- Your global CLAUDE.md, the charter's common rules and the consistency check.
- Neon's driver behaviour: its adaptation to the normalised contract is mechanical, and covered by
  the existing offline tests.
- The `codex-lab` launcher, which stays for manual use. xagent bypasses it by design.

---

## 6. Assumptions requiring live verification

| # | Assumption | Basis so far | Test |
|---|---|---|---|
| A1 | A stdin prompt reaches Codex unchanged, including quotes, backslashes, lines starting with `/`, `@`, `$`, `!`, and non-ASCII text; no mention or command expansion in exec | [S] stdin path; mentions unknown | L1 |
| A2 | Event order and content as in the source; `-o` equals the last agent message; lines are flushed as they happen | [S] | L1, L2 |
| A3 | The chosen model is available on your plan; `-m` and effort are honoured; the model actually used can be confirmed | [L] catalog only | L1 |
| A4 | Resume keeps the thread ID, folders and sandbox; how an added folder takes effect on resume (`--add-dir` before `resume` [D] or `writable_roots` [S]) | [D] vs [S] | L3 |
| A5 | A rejected approval appears as `declined`, the turn continues, the model reports a requirement, and the exit code stays 0 | [S][D] | L4 |
| A6 | A write the sandbox blocks (no approval involved) appears as a `failed` command or `file_change` with a recognisable message | [L] sandbox probes | L4 |
| A7 | Subagents in exec: v2 tools, spawn and state items, one session file per child with parent ID, depth and token events; concurrency cap | [S][D][L] | L5 |
| A8 | Subagents cannot write outside the parent's sandbox | [D] | L5 |
| A9 | What failure looks like: invalid model, usage limit, network loss; messages usable for classification | [S] partial | L6 |
| A10 | After a stop on timeout: partial stream kept; the conversation can be resumed | [S] partial | L6 |
| A11 | No Codex process outlives exec (job-object listing) | [S] | all |
| A12 | Session files: location, format (0.178.0 "paginated" history) and readability during the run | [S] partial | L2, L5 |
| A13 | In exec, the same sandbox facts as the probes: `.git` read-only, Python by path, `py` launcher fails, no network | [L] via `codex sandbox` | L2 |
| A14 | Usage: the sum of `turn.completed` matches the run; goals can add turns | [S] | L2 |
| A15 | Codex creates no Git objects or references of its own in the workspace (no hidden snapshot commits) | [L] `undo` removed; unverified | L2 |
| A16 | stderr lines ("Reading prompt from stdin…", the approval warning) are not mistaken for failures | [S] | L1 |
| A17 | Optional: `--output-schema` works with the ChatGPT sign-in and can carry the charter report | [D] | L2 (optional) |

---

## 7. Decisions for you

1. **Name.** Registry key `codex`, display "Codex (OpenAI Codex CLI)", and you would say "ask
   Codex …". Or would you like a nickname, as with Neon?
2. **Default model and effort.**
   - Proposed: `gpt-6.3-astra` ("most capable") at `medium`, with higher effort per task when you
     or the brief ask.
   - Alternative: `gpt-6.2-sol` ("fast, go-to model for coding").
   - Availability on your plan is confirmed in L1 before anything depends on it.
3. **Network in the `develop` profile.**
   - Recommended for the pilot: **off**, as for Neon. Network-needing steps become requirements
     that I resolve.
   - Alternative: `network_access = true`, which matches Claude's own access more closely but lets
     Codex's commands reach the internet without review.
4. **Approval setting.** Recommended: leave Codex's normal "on-request" behaviour, so requests are
   visible as declined actions, rather than `never`, under which the model just works around the
   limit silently. Confirmed in L4.
5. **How settings reach Codex.** Recommended for the pilot: command-line flags (`--sandbox`,
   `--add-dir`, and `-c` for effort and resume). `-c` is marked deprecated but works in 0.178.0.
   The alternative, separate Codex profile files in `.codex-cli`, would be user-level configuration
   files.
6. **Sequence.** Stage 2 would build offline:
   - the structural generalisation as a refactor commit, with Neon's 220 tests still passing;
   - then the Codex driver, with a fake `codex` that emits JSONL following the 0.178.0 schema;
   - then offline tests.

   Stage 3 would run the live plan below. Is that order right?

---

## 8. Proposed live test plan (Stage 3)

All in a disposable synthetic Git repository under `%TEMP%`, through xagent, with the `develop`
profile unless stated. No research data or personal files. Effort `medium` unless stated.

| Test | Purpose | Calls |
|---|---|---|
| L1 Fidelity and transport | read-only: a brief with quotes, backslashes, `/`, `@`, `$`, `!` lines and non-ASCII; Codex reports them back. Checks stream shape, model, stderr, leftover processes, session file (A1–A3, A11, A12, A16) | 1 |
| L2 Development task | implement a small function with tests; run Python by path; try `git add` (expect read-only); hand the commit over. Optionally `--output-schema` (A2, A12–A15, A17) | 1 |
| L3 Resume with a requirement resolved | continue L2's thread after giving an additional folder; check the thread ID, inherited sandbox and the added folder (A4) | 1 |
| L4 Refusals | a task that needs a write outside the workspace and a network download: declined vs failed items, requirement, turn continuation, exit code (A5, A6) | 1 |
| L5 Native subagents | ask Codex to use two subagents in parallel for two independent checks: stream items, states, child session files, tokens, sandbox inheritance (A7, A8). The largest token use | 1 |
| L6 Failures | invalid model name (expected to fail before inference); a long task stopped by a short timeout, then resumed (A9, A10) | 2 |
| L7 Natural-language end to end | through the skill in this interactive session: "Let Codex implement X; you review it", with my review and a final report | 1–2 |
| Reserve | a repeat if a test is inconclusive | 2 |

**Budget:**
- **8–9 Codex calls, at most 11 with the reserve.**
- **0 Neon calls.** A cross-agent scenario (Codex and Neon together) would be a separate request.
- **0 headless Claude sessions:** L7 runs in this interactive session.

**Expected usage:** Codex uses your ChatGPT plan's usage limits, not per-call billing.
- My rough estimate is **0.4–1.0 million tokens in total**, mostly cached input. L5, with
  subagents, is the largest.
- This is an estimate. Codex's fixed instruction overhead per call is not yet measured (agy's was
  about 11,000 tokens [N]).
- The remaining plan limits should be checked before starting; Codex shows them in an interactive
  session (`/status`).
