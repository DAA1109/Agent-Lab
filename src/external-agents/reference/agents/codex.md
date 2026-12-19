# Codex: OpenAI Codex through the Codex CLI (codex exec)

Provider: OpenAI. Driver: `codex`. CLI version 0.178.0. **Status: validated offline (Stage 2) and
live (Stage 3, 2026-12-17, 9 calls; report `docs/test-reports/2026-12-17-codex-stage-3.md` in the
Agent-Lab repository).** Evidence labels: **live** (observed in Stage 3), **source** (read in the
source code of Codex CLI 0.178.0), **local** (seen on this machine without a model call), **assumed**
(not verified).

## Invocation

- xagent starts the trusted native executable `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe`
  directly, not the `codex-lab` launcher, with `CODEX_HOME=%USERPROFILE%\.codex-cli` (the isolated CLI
  home: sign-in in Windows Credential Manager, explicit MXC sandbox, no self-updates).
- `OPENAI_API_KEY`, `CODEX_API_KEY`, `CODEX_ACCESS_TOKEN` and `OPENAI_BASE_URL` are removed from its
  environment. Before each run the adapter checks `codex login status`. It refuses the run unless Codex
  is signed in with ChatGPT (the user's subscription) (local, source). An API-key sign-in is refused.
  Sign the user in again only on their instruction (`codex-lab login`).
- The prompt goes through stdin. Each run is one turn of `codex exec --json`; `continue` resumes the
  thread (`resume <thread id>`, every option before it, source).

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
refused. `-c` is marked deprecated in 0.178.0 but has no replacement flag for this setting; recheck
on upgrades. Codex's beta permission profiles could give the read-only sandbox network, but they
cannot be combined with `--sandbox` and `codex exec` has no flag to select one: not adopted.

On `continue`, xagent passes the model, effort and access profile again; an `--add-dir` given there
takes effect in the resumed turn (live).

| Limit (Codex's, not the user's) | Compensate by |
|---|---|
| Headless, an action that needs approval is **declined**, and the turn goes on (source: exec rejects approval requests; assumed: the agent continues; not seen live, because Codex reports known refusals as requirements instead of attempting them). The adapter keeps every declined action as a `permission` limitation and in `denied_actions`, even when the run succeeds | Check whether the result relies on a workaround; do the step or grant what it needed, then `continue` |
| A write outside the sandbox fails: `Access to the path … is denied` (PermissionDenied), exit 1; the agent goes on with the rest (live, in a subagent) | Grant the folder with `continue --add-dir` |
| A file change Codex refused looks the same as a patch that did not apply: `change_failed` (source) | Read the reply; ask in a follow-up if unclear |
| No network for terminal commands in `read-only` | Fetch what is needed yourself, or use `develop`. Codex's own web search works without it (live: `open_page`), but gives extracted text, not raw files |
| Git writes fail in the sandbox | Git is yours anyway: Codex hands commits over (live) |
| On Windows the `py` launcher may find no Python in the sandbox (assumed, by analogy with Neon; Codex used full paths and never tried it) | The Environment section names interpreters by full path |
| No timeout of its own | xagent stops the process tree at `--timeout`, with no grace period (live). The partial stream and the last message so far are kept, and `retry` resumes the same thread |
| A shell command can exit 0 although a step was refused (PowerShell runs on after a failed step; seen with Neon, the same shells run Codex's commands) | The adapter reads a completed command's output for the structural form of a refused write and reports a `permission` limitation with basis `command_output` (0.10.0). None of the 128 completed commands in the recorded Codex runs showed one |
| The sandbox's process facts (`codex sandbox`, H6/H7 probe, no model): commands run in an AppContainer at low integrity with `TEMP` and `LOCALAPPDATA` redirected into the container's folder; the workspace is writable without any permission entry on it; a sibling directory outside the authorised ones is readable but not writable; environment variables set for `codex sandbox` reached the command (for `codex exec`, which applies its `shell_environment_policy`, not checked); a sandboxed process can wait for a file a host process writes into the workspace (observed) | — |
| The sandbox cannot start a browser (Edge aborts, as for Neon; reproduced with `codex sandbox`, H6 assessment) | Run with `--render` (0.10.0). Checked with `codex sandbox` under MXC, no model: the client in the sandbox rendered a test canvas and the Monitor's studies (identical to the reference captures); without the ticket and with a forged one it was refused. Under `codex exec` the ticket reaches commands through `shell_environment_policy` (source: inherit all; its name, `DCGG_RENDER_TICKET`, also avoids the KEY, SECRET and TOKEN patterns of the default excludes); not yet observed in a model run |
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
