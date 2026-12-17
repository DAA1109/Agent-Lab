# Codex: OpenAI Codex through the Codex CLI (codex exec)

Provider: OpenAI. Driver: `codex`. CLI version 0.178.0. **Status: validated offline only (Stage 2,
2026-12-17); live validation (Stage 3) is pending.** Evidence labels: **source** (read in the source
code of Codex CLI 0.178.0), **local** (seen on this machine without a model call: help text, `doctor`),
**assumed** (not verified). Nothing below has been observed in a live run yet.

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
  effort `xhigh`; `gpt-6.2-sol` and others on request (`--model`, `--effort`).
- Efforts per model as the catalog lists them: most allow `low` to `ultra`, `gpt-6-luna` and
  `gpt-5.6-luna` up to `max`, `gpt-5.5` up to `xhigh` (local). `ultra` is described as "maximum reasoning
  with automatic task delegation". `persistent` (gpt-6.3-astra, a 24-hour budget) is not offered: it
  exceeds the adapter's 4-hour limit.
- Codex silently replaces an effort the model does not support (source), so the adapter refuses such a
  pair before the run. The stream does not report the effective model or effort. A server-side
  model change is reported as a "model rerouted" item; the adapter records it as `model_mismatch`
  (source).
- `xagent doctor codex` compares the registry with the CLI's bundled catalog (no model call). Which
  models the account can use is known only from a live run.

## Access and provider limits

| Profile | Codex flags | Effect |
|---|---|---|
| `develop` (default) | `--sandbox workspace-write -c sandbox_workspace_write.network_access=false` | Commands write in the workspace, the `--add-dir` folders and the temporary folder; no network for terminal commands (pilot decision); `.git` read-only (source) |
| `read-only` | `--sandbox read-only` | No file changes (source) |

| Limit (Codex's, not the user's) | Compensate by |
|---|---|
| Headless, an action that needs approval is **declined**, and the turn goes on (source: exec rejects approval requests; assumed: the agent continues). The adapter keeps every declined action as a `permission` limitation and in `denied_actions`, even when the run succeeds | Check whether the result relies on a workaround; do the step or grant what it needed, then `continue` |
| A file change Codex refused looks the same as a patch that did not apply: `change_failed` (source) | Read the reply; ask in a follow-up if unclear |
| No network for terminal commands | Fetch what is needed yourself. Codex's own web search tool is left at its default (source: cached results under a sandbox) |
| Git writes fail in the sandbox | Git is yours anyway: Codex hands commits over |
| On Windows the `py` launcher may find no Python in the sandbox (assumed, by analogy with Neon) | The Environment section names interpreters by full path |
| `danger-full-access`, approval bypasses, `--ignore-user-config`, `--ignore-rules`, profiles | Never used (the adapter's allow-list refuses them) |

## What the adapter records (`result.codex`)

From the `codex exec --json` event stream (source; to confirm live):

- `thread_id`; `turns` (status and xagent's arrival times); `sign_in`.
- `model_check`: `no_reroute_reported` or `rerouted` (with the target). The stream does not name
  the model that answered.
- `effort`: the requested effort; `effective` is always `null` (not in the stream).
- `usage`: the sum of this run's turns, main agent only. `total_tokens = input + output` is computed by
  the adapter.
- `subagents[]`: each subagent the main agent spawned or waited for, with thread id, parent, spawn
  prompt, states (`pending_init`, `running`, `completed`, `errored`, `interrupted`, `shutdown`,
  `not_found`) and last message. Its model, effort, usage and own actions are **not in the stream** and
  are listed as `unavailable`. `subagent_activity` counts activity that the stream reports without ids.
- `todo_list`, web searches (`transcript.web_searches`), tool errors, unknown event types (warned).
- The final message is cross-checked against the `-o` last-message file.

Change attribution uses Codex's file changes and state-changing commands. When subagents worked, a
change the main agent's actions do not name is "unknown", not "unattributed": it may be theirs.

## Subagents

Codex has native subagents (source: `spawn_agent`, `wait`, `close_agent` and further collaboration
tools). Within an authorised task it may use them, and choose their models and efforts natively; their
work counts as Codex's. Whether they run headless as the source suggests is to be confirmed live.

## Timing guidance (assumed until Stage 3)

- Consultation or review: foreground with `--timeout 480` only for small tasks at a low effort; `xhigh`
  may take longer, so prefer the background.
- Implementation: background, default timeout 1800 s.
