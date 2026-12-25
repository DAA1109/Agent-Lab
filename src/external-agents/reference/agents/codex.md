# Codex: OpenAI Codex through the Codex CLI (codex exec)

Provider: OpenAI. Driver: `codex`. CLI version 0.178.0. **Status: validated offline (Stage 2) and
live (Stage 3, 2026-12-17, 9 calls; report `docs/test-reports/2026-12-17-codex-stage-3.md` in the
PaperCopter repository).** Evidence labels: **live** (observed in Stage 3), **source** (read in the
source code of Codex CLI 0.178.0), **local** (seen on this machine without a model call), **assumed**
(not verified).

## Invocation

- xagent starts the trusted native executable `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe`
  directly, not the `codex-lab` launcher, with `CODEX_HOME=%USERPROFILE%\.codex-cli`: the dedicated
  environment, which `codex-lab` uses too (below). It never uses the user's own `.codex` instead.
- Every run asks for the MXC sandbox itself, with `-c windows.sandbox="mxc"` (0.12.0, D200; below).
- `OPENAI_API_KEY`, `CODEX_API_KEY`, `CODEX_ACCESS_TOKEN` and `OPENAI_BASE_URL` are removed from its
  environment. Before each run the adapter checks `codex login status`. It refuses the run unless Codex
  is signed in with ChatGPT (the user's subscription) (local, source). An API-key sign-in is refused.
  Sign the user in again only on their instruction (`codex-lab login`). From 0.12.0 the refusal comes
  before dispatch: nothing is sent and no run is recorded (exit 6, or 3 for an API key), and the
  provider brief shows the state as Health (`NOT SIGNED IN`, `API KEY SIGN-IN`).
- 0.12.0: before each launch the adapter also identifies the executable (content hash), reads
  `codex --version` and, once per build, the plain help of `codex exec` and `codex exec resume`
  (every option it passes must be listed) and the bundled catalog. No model is called. A catalog entry
  whose efforts are missing or malformed proves nothing and holds nothing. The registry's `approvals`
  check is credited only from a command declined by its status, followed by further items and a
  completed turn; a refused file change or any other denied action never credits it. A refusal of a
  value (`error: invalid value ... for '--sandbox'`) is told apart from a refusal of the option
  (clap's format, from the source; not yet observed live). The read-only sandbox is no text-only mode
  (commands still run and files are read). In Restricted Mode (Consultation Only, D169) it is only the
  least permissive profile a consultation runs with, with `-C` an empty temporary folder and no
  `--add-dir`: that the agent runs no command is asked by the charter's restricted section, not
  enforced (tool isolation: NOT GUARANTEED). An `error` before any `turn.started` is reported as no
  turn having run, never as a turn that ended (D169). See
  [../adapter.md](../adapter.md), "CLI compatibility and the provider brief".
- The prompt goes through stdin. Each run is one turn of `codex exec --json`; `continue` resumes the
  thread (`resume <thread id>`, every option before it, source). A continuation that comes back in another
  thread is reported, and holds further continuations with this build, as for Neon (0.12.0, D185; not
  observed).

## The dedicated environment (0.12.0, D200, D201, D203)

`%USERPROFILE%\.codex-cli` holds the settings, the sign-in and the history of `codex-lab` and of xagent's
runs. PaperCopter's set-up (`tools/install.py --user --setup` in its repository) makes the folder and its
`config.toml` if they are missing, from `examples/codex-cli/config.toml`. An existing file is the user's:
neither the set-up nor xagent changes it, and settings that are not in this table are not mentioned.

| State | A run | `doctor codex` (`deployment.findings`) |
|---|---|---|
| The registry's `CODEX_HOME` is missing or blank, or is the user's default `.codex`, itself or through a link | Refused, Codex not started at all: exit 6 | configuration error |
| The folder or `config.toml` is missing | Refused, nothing sent: exit 6, Health `INCOMPLETE DEPLOYMENT` | incomplete deployment |
| Codex cannot load `config.toml` | Refused, nothing sent: exit 6, Health `CONFIGURATION ERROR` | configuration error |
| `windows.sandbox` is missing or not `mxc` | Goes ahead with a warning: the run asks for MXC itself. `codex-lab` follows the file | configuration needs attention |
| `cli_auth_credentials_store` is missing or not `keyring` | Goes ahead with a warning. Without it Codex keeps the sign-in in a plain file (source) | warning |

- **Whether the file can be loaded is for Codex to say.** xagent reads it with Python, which knows TOML 1.0;
  Codex reads TOML 1.1 (source). A file that only Codex can read is a warning. A setting whose name this CLI
  does not know stops a run with Codex's own error (`--strict-config`, exit 6); `login status`, and so
  `doctor`, does not notice it (source).
- **MXC** (Codex's Windows sandbox): `mxc`, `elevated` and `unelevated` are the documented values. A `-c`
  value outranks `config.toml`, and one given before `resume` also holds for the continuation (source). It
  says how commands are confined; what they may reach is still the access profile's. No profile can set it.
- **If MXC is not available**, Codex starts no command and uses no other sandbox (documented, source; not
  seen live). The result then has a `sandbox_unavailable` limitation (exit 10). If it is forbidden
  (`windows.allow_mxc = false`), Codex ends before the turn (source): exit 6. xagent makes no second attempt
  without MXC. That a run asked for it is no proof that it was enforced.
- **Where the program comes from is another matter.** On the two known computers the path above leads
  through a junction into the package store of `.codex-cli` on one and of `.codex` on the other. Both are in
  order: `doctor` names the store, and the runs use the dedicated environment on both.

## Models and effort

- Models: the 12 that the CLI's bundled catalog lists (local). Default `gpt-6.3-astra` with
  effort `xhigh`; `gpt-6.2-sol` and others on request (`--model`, `--effort`). Available on the user's
  ChatGPT plan and honoured: `gpt-6.3-astra`/`xhigh` and `gpt-6.2-sol`/`high` (live). Others untested.
- A model the account cannot use fails at once ("… not supported when using Codex with a ChatGPT
  account", exit 6 `agent_cli_error`, cause `model`, live); nothing is substituted.
- Efforts per model as the catalog lists them: most allow `low` to `ultra`, `gpt-6-luna` and
  `gpt-5.6-luna` up to `max`, `gpt-5.5` up to `xhigh` (local). `ultra` is described as "maximum reasoning
  with automatic task delegation". `persistent` (gpt-6.3-astra, a 24-hour budget) is not offered: it
  exceeds the adapter's 4-hour limit.
- Codex silently replaces an effort the model does not support (source), so the adapter refuses such a
  pair before the run. The stream does not report the effective model or effort; only Codex's session
  file does (live). Codex's own statement about its model or effort is no evidence: asked, it called
  its effort "unknown" (live). A server-side model change is reported as a "model rerouted" item; the
  adapter records it as `model_mismatch` (source; not seen live).
- `xagent doctor codex` compares the registry with the CLI's bundled catalog (no model call). Which
  models the account can use is known only from a live run.

## Access and provider limits

| Profile | Codex flags | Effect |
|---|---|---|
| `develop` (default) | `--sandbox workspace-write -c sandbox_workspace_write.network_access=true` | Commands write in the workspace, the `--add-dir` folders and the temporary folder; terminal commands have network (network parity, 0.7.0; Stage 2–3 ran with `false`); `.git` read-only (live: the effective permission profile) |
| `read-only` | `--sandbox read-only` | No file changes (live: L1's profile); no network for terminal commands (local probe): the read-only sandbox has no network setting |

Network with `network_access=true` was checked locally with `codex sandbox` (no model) under the MXC
sandbox: HTTPS to a public site worked, while writes outside the workspace and to `.git` were still
refused. `-c` is marked deprecated in 0.178.0 but has no replacement flag for this setting or for the
Windows sandbox; recheck on upgrades. `codex sandbox` takes other options than `codex exec`, so the
repository's live sandbox check (`tests/live/render_sandbox_check.py`, no model) selects the same sandbox
through a permission profile that it defines on the command line: `codex sandbox -P dcggnet`, which extends
`:workspace` and turns the network on (local, 0.178.0; also run with 0.179.0 on Razer). From 0.12.0 it takes
the program, the environment and the MXC request from the same code as a run (not yet run live like this).
Codex's beta permission profiles could give the read-only sandbox network, but they cannot be combined with
`--sandbox` and `codex exec` has no flag to select one: not adopted.

On `continue`, xagent passes the model, effort and access profile again; an `--add-dir` given there
takes effect in the resumed turn (live).

| Limit (Codex's, not the user's) | Compensate by |
|---|---|
| Headless, an action that needs approval is **declined**, and the turn goes on (source: exec rejects approval requests; assumed: the agent continues; not seen live, because Codex reports known refusals as requirements instead of attempting them). The adapter keeps every declined action as a `permission` limitation and in `denied_actions`, even when the run succeeds | Check whether the result relies on a workaround; do the step or grant what it needed, then `continue` |
| A write outside the sandbox fails: `Access to the path … is denied` (PermissionDenied), exit 1; the agent goes on with the rest (live, in a subagent) | Grant the folder with `continue --add-dir` |
| A file change that needs a file-change approval (outside the writable folders) is refused by Codex itself: `codex exec` cannot request the approval. In the event stream it looks like a patch that did not apply (`file_change`, status `failed`); only Codex's log on stderr says why ("file change approval is not supported in exec mode", then "approval request failed"), without naming the file (live, 0.178.0, B4 C1; Razer X2). A patch that fails verification (for example a missing file) leaves no `file_change` at all, only "apply_patch verification failed" on stderr (live, B4 C1). 0.12.0 (D172): the refusal is one `permission` limitation for the run (basis `stderr`), each failed change stays `change_failed`, and a failed patch is a warning, not a refusal | Read the reply; grant the folder with `continue --add-dir`, or do the step yourself |
| No network for terminal commands in `read-only` | Fetch what is needed yourself, or use `develop`. Codex's own web search works without it (live: `open_page`), but gives extracted text, not raw files |
| Git writes fail in the sandbox | Git is yours anyway: Codex hands commits over (live) |
| On Windows the `py` launcher may find no Python in the sandbox (assumed, by analogy with Neon; Codex used full paths and never tried it) | The Environment section names interpreters by full path |
| No command runs without the MXC sandbox, which needs a current Windows 11 (documented) and can be switched off by a policy | Read the limitation `sandbox_unavailable`; update Windows or have the policy changed. Never fall back to another sandbox on your own |
| No timeout of its own | xagent stops the process tree at `--timeout`, with no grace period (live). The partial stream and the last message so far are kept, and `retry` resumes the same thread |
| A shell command can exit 0 although a step was refused (PowerShell runs on after a failed step; seen with Neon, the same shells run Codex's commands) | The adapter reads a completed command's output for the structural form of a refused write and reports a `permission` limitation with basis `command_output` (0.10.0). None of the 128 completed commands in the recorded Codex runs showed one |
| The sandbox's process facts (`codex sandbox`, H6/H7 probe, no model): commands run in an AppContainer at low integrity with `TEMP` and `LOCALAPPDATA` redirected into the container's folder; the workspace is writable without any permission entry on it; a sibling directory outside the authorised ones is readable but not writable; environment variables set for `codex sandbox` reached the command (for `codex exec`, which applies its `shell_environment_policy`, not checked); a sandboxed process can wait for a file a host process writes into the workspace (observed) | — |
| The sandbox cannot start a browser (Edge aborts, as for Neon; reproduced with `codex sandbox`, H6 assessment) | Run with `--render` (0.10.0). Checked with `codex sandbox` under MXC, no model: the client in the sandbox rendered a test canvas and the Monitor's studies (identical to the reference captures); without the ticket and with a forged one it was refused. Under `codex exec` the ticket reaches commands through `shell_environment_policy` (source: inherit all; its name, `DCGG_RENDER_TICKET`, also avoids the KEY, SECRET and TOKEN patterns of the default excludes). Used in model runs since DCGG-Monitor's round 1 (2026-12-18: 78 of Codex's 78 requests rendered) |
| `danger-full-access`, approval bypasses, `--ignore-user-config`, `--ignore-rules`, profiles | Never used (the adapter's allow-list refuses them) |

## What the adapter records (`result.codex`)

From the `codex exec --json` event stream (live):

- `thread_id`; `turns` (status and xagent's arrival times); `sign_in`.
- `model_check`: `no_reroute_reported` or `rerouted` (with the target). The stream does not name
  the model that answered.
- `effort`: the requested effort; `effective` is always `null` (not in the stream).
- `usage`: this run's own tokens, main agent only. `codex exec` reports the thread's cumulative totals
  (`conversation_usage`); xagent subtracts the totals after the conversation's previous run (live).
  Subagents' tokens are not in it: xagent reads them separately (below). A run stopped by its timeout has no usage, and
  the next run's difference may include its tokens (warned). `total_tokens = input + output` is
  computed by the adapter and includes cached input.
- Threshold tokens (`token_accounting`, 0.9.0): `input_tokens` includes `cached_input_tokens`, which is
  subtracted; `cache_write_input_tokens` stays in the uncached input; `reasoning_output_tokens` is part
  of `output_tokens` and not added again (source: 0.178.0 `TokenUsage`). The result equals Codex's own
  displayed total ("non-cached input + output"). In the DCGG LP pilot, cached input was 93–98% of Codex's input.
- `subagents[]`: each subagent the main agent spawned or waited for, with thread id and parent (live).
  Spawn prompt, states and last message are read if the stream carries them; in 0.178.0 it carried
  none (`prompt: null`, empty `agents_states`, live). Its model, effort, usage and own actions are
  **not in the stream** and are listed as `unavailable`. `subagent_activity` counts activity that the
  stream reports without ids (in 0.178.0: one `completed` per subagent, live).
- Subagent usage (`token_accounting.subagents`, 0.10.0): read after each run from CODEX_HOME, read-only.
  `state_5.sqlite` (opened with SQLite's read-only mode; Codex keeps it in write-ahead-log mode, so
  SQLite keeps its usual `-wal` and `-shm` companion files beside it) gives the spawn edges from the
  conversation's thread, followed to every descendant, and each thread's rollout path, model, effort
  and nickname; never the account columns. Each rollout's last cumulative `thread_token_usage` (else its
  last `token_count` total) is the thread's usage, each request record counted once by `response_id`.
  Checked on the pilot's run `6860`: Dirac 15,250 and Confucius 4,517 threshold tokens, 59.3% of the
  combined 33,360 (145.4% more than the agent's own 13,593). A compressed rollout (`.jsonl.zst`), a missing rollout or a missing thread makes the
  reading `partial` or `unknown`, never a guess. Format validated on 0.178.0 only (source and records).
- Cache diagnostics (`cache_diagnostics`, 0.11.0): read-only from the main thread's rollout, found
  through `threads.rollout_path` and opened only at its resolved path within `CODEX_HOME/sessions`
  (an extended-length `\\?\C:\...` path, as Codex records a resumed thread's, is the same location;
  another drive or share is refused before it is resolved; D143, D148). Only `token_usage_record` lines
  are decoded (usage, time, model, `turn_id`, `response_id`, each response once); `compacted` records,
  `task_started` events and tool-call names are recognised from the first 400 characters of their line,
  so messages, tool arguments and tool output are never decoded (layout checked on the 13 rollouts of
  xagent's Codex conversations: every line starts with `timestamp` and `type`, and every tool call's
  `name` lies in that span). The run's requests are those recorded from the moment the CLI started.
- Record order and images (D146): a response's tool calls are recorded before its `token_usage_record`
  and their outputs after it (all 659 request gaps), so a request's `preceding_tools` are the previous
  request's calls. In code mode Astra calls `view_image` inside `exec`: the rollout names only `exec`
  (or `wait`, which continues a long exec), and each image is an `input_image` item in that output,
  counted by pattern as `preceding_images` (575 items, equal to the exec stream's `view_image` calls in
  12 of 13 runs). The exec stream (`stdout.raw`) names each `view_image` call (an invocation).
- Compaction (D144, D149): `codex exec` leaves the request recorded just before a `compacted` record out
  of the usage it reports, and it stays out of the later totals; `accounting_check.explained_by` names
  it. The H3 figures are unchanged (the user's decision).
- Images reach the model in original detail (Codex 0.178.0's `unified_image_budget`, on by default, with
  gpt-6.3-astra's `use_responses_lite`; source, not observed live): at most 6000 pixels a side and
  10,000 patches of 32 x 32 pixels, so a 3840 x 2160 render arrives unresized (D147).
- `todo_list`, web searches (`transcript.web_searches`), tool errors, unknown event types (warned).
- The final message is cross-checked against the `-o` last-message file.

Change attribution (attribution 2, 0.8.0): a completed `file_change` names its files by absolute path
and makes them `agent`; a failed or declined one is an attempt, not evidence. State-changing commands
(`command_execution`, run in the workspace unless they change directory; read-only parts dropped) and
Codex's report give only `possible`. When subagents worked, a change the main agent's actions do not
name is "unknown", not "unattributed": it may be theirs.

## Subagents

Codex has native subagents, and they run headless (live). Within an authorised task it may use
them, and choose their models and efforts natively (live: two in parallel, `gpt-6.3-astra` at
`medium`, chosen and stated by Codex); their work counts as Codex's. They inherit Codex's sandbox
(live). Codex 0.178.0 tells its model not to spawn subagents unless the user, AGENTS.md or a skill
explicitly asks (`multi_agent_mode`), so say so in the brief when parallel subagent work is wanted.
Their actions reach xagent only through Codex's report (evidence `self_report`, class `possible`).

## Timing guidance

Stage 3 (live): small tasks at `xhigh` took 20–100 s; a 315-line module with 25 tests at
`gpt-6.2-sol`/`high` took 230 s. A new thread's first request carries about 13,000–15,000 input tokens of
instructions; later requests are mostly cached.

- Consultation or review: foreground with `--timeout 480` for small tasks; prefer the background at
  `xhigh` or for anything larger.
- Implementation: background, default timeout 1800 s.
- For complex work, the charter has Codex propose a plan and pause unless the brief says the plan is
  agreed (live): say so in the brief when it is.
