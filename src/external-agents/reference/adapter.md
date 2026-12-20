# xagent command-line interface (version 0.11.2)

Run it as `py -3.13 -I <skill folder>/scripts/xagent.py <command> …`, from the Bash tool (Git Bash).
Every command prints JSON on stdout in UTF-8 with `\n` line endings, except `show`, which prints the
stored text exactly. Standard library only; Python 3.10 or later.

## Commands

```
run <agent> --brief-file PATH   Start a task in a new agent conversation.
    [--model ID]                Default from the registry; must be in its models list.
    [--effort E]                Reasoning effort, for agents that set it apart from the model (codex).
                                Default from the registry; must be allowed for the model. Refused, never
                                replaced, otherwise; refused for neon (its model ids carry the effort).
    [--access develop|read-only]  Default from the registry (develop).
    [--workspace DIR]           Default: Git top level of the current directory, else the current directory.
    [--add-dir DIR]...          Extra directories the agent may use.
    [--no-inherit-dirs]         Do not add the directories from Claude's settings
                                (permissions.additionalDirectories); they are added by default.
    [--timeout SECONDS]         1–14400; default from the registry (1200 for neon, 1800 for codex).
    [--label TEXT]              Stored with the run.
    [--usage-alert TOKENS]      Review threshold in threshold tokens (uncached input + output, native
                                subagents included) for this task's conversation, 1–10,000,000,000,
                                instead of the registry's conversation_threshold_tokens. Kept by its
                                continuations and retries.
    [--usage-limit TOKENS]      Approval threshold, instead of the registry's conversation_limit_tokens;
                                kept likewise. Only on the user's instruction.
    [--render]                  Give the agent a render broker for this run (0.10.0, H6; Windows,
                                Microsoft Edge; needs --access develop): see "Rendering" below.
    [--no-charter]              Send the brief without the operating charter (diagnostics only).
    [--background]              Background mode (0.11.0): the process exits 0 for success, success with
                                limitations and needs input; see "Process exit status" below. Not inherited
                                by continuations and retries: give it on each call that runs in the background.
    [--dry-run]                 Print the planned command; start nothing, write nothing, refuse nothing.

continue <run-id> --brief-file PATH [--purpose P] [--add-dir DIR]... [--timeout S] [--label TEXT]
         [--usage-alert TOKENS] [--usage-limit TOKENS] [--usage-review TEXT] [--usage-approved TEXT]
         [--workspace DIR] [--render] [--background] [--dry-run]
    Follow-up in the same agent conversation. Model, effort, access, workspace and extra directories
    are inherited (and checked again against the registry). --add-dir grants further directories from now on; the follow-up announces them.
    Caller's project (0.11.2): the call must come from the run's workspace (its folder or a subfolder,
    the same Git top level), or name that workspace with --workspace DIR, taken from the authorised
    task, never copied from the run record. Otherwise, and when the current project cannot be
    established, it is refused with workspace_mismatch (exit 2) before anything is launched or
    written; a dry run is refused the same way. --workspace never moves a run to another workspace:
    one that differs from the recorded workspace is refused too.
    Directories that Claude's settings (permissions.additionalDirectories) authorise now but did not
    when the task started are added and announced too, unless the task began with --no-inherit-dirs.
    --purpose tells the agent why the conversation continues:
      follow-up             (default) a further instruction, review findings, a question
      requirement-resolved  what it reported as a requirement was dealt with: verify, continue,
                            list only requirements still open
      permission-resolved   its turn ended when an action was refused; the cause was fixed:
                            check work already done, verify, continue
    Usage gate (0.10.0): from the conversation's latest recorded combined figure (the agent's own
    threshold tokens plus its native subagents'), at or above the review threshold the continuation
    needs --usage-review TEXT (Claude's assessment of progress, remaining work, repetition and whether
    further consumption is justified), refused otherwise with usage_review_required (exit 3); at or
    above the approval threshold it needs --usage-approved TEXT (the user's approval, quoted or
    referenced), refused otherwise with usage_approval_required (exit 3). The notes are recorded in
    token_accounting.gate. A threshold changed on this continuation counts for it at the lower of its
    old and new values. A dry run reports the gate (usage_gate, with would_refuse) instead of refusing.
    --render as for run; a continuation of a run that had a render broker gets one too (a new one).

retry <run-id> [--timeout S] [--force] [--add-dir DIR]... [--usage-alert TOKENS] [--usage-limit TOKENS]
      [--usage-review TEXT] [--usage-approved TEXT] [--workspace DIR] [--render] [--background] [--dry-run]
    Run a failed invocation again with its original brief: in the same conversation if it has one
    (purpose "retry", with the usage gate of continue), else as a fresh run. The caller's project is
    checked as for continue (--workspace likewise). Directories as for continue: the run's own, --add-dir
    (for example one granted to another agent of the task meanwhile) and new ones from Claude's settings. Refused when the run did not fail, when the failure is
    not marked retryable, or after a repeated_failure alert, unless --force (justify it).

show <run-id> [--part result|response|brief|prompt|invocation|stdout|stderr|stdout-times]   (default: result)
                         stdout, stderr and stdout-times are written as the output arrives, so they can
                         be read during a run and are kept after a timeout or interruption.
list [--last N]          Recent runs from runs.jsonl (default 20; 0 = all).
changes <run-id>... [--only]
                         The change attribution of finished runs combined per file, with the finished
                         runs that overlapped them in time (unless --only): which runs observed each
                         file and which agents' records claim it. Status per file: shared, ambiguous,
                         agent, possible, unknown, unattributed (schema xagent.changes/1). Reads
                         records only. Refused for a run that has no result yet.
agents                   The registry and whether each executable is found.
doctor [agent]           Python, records folder (and what chose it), policy status, charter, registry,
                         agent CLI version, compatibility and sign-in, in the agent's environment.
                         neon: `agy models` (a network call that uses no model tokens). codex:
                         `codex login status` and `codex debug models --bundled` (local; the catalog is
                         compared with the registry's models and efforts).

policy status            The governance consistency check, with diffs of changed sources against the
                         reviewed copies. Exit 0 if consistent, else 12.
policy accept --review-note TEXT
                         Record the current state as reviewed (after a consistency review). The note
                         (20+ characters) says what was checked and changed. Refused while a source is
                         unavailable; "already_consistent" if nothing changed.

data-auth list [--all]
data-auth grant --path P... | --category C...  --provider NAME|any ...  --purpose TEXT
                --user-statement "the user's words" [--expires YYYY-MM-DD]
data-auth revoke ID --user-statement "the user's words"
data-auth check --path P... (--agent NAME | --provider NAME)
                         Which active authorisations cover each path for the provider; category
                         grants are listed for Claude to judge.

render --page PATH --out FILE.png [--root DIR] [--query Q] [--size WxH] [--scale 1|2] [--wait-ms MS]
       [--capture viewport|element|canvas] [--selector CSS] [--max-images N] [--timeout S]
       [--workspace DIR] [--add-dir DIR]...
                         Claude's own render (direct mode, 0.10.0): the same request checks and render
                         core as the broker, with no agent involved. --root must be in the workspace,
                         an --add-dir or one of Claude's additionalDirectories; --out in one of these or
                         the system temp folder, never in a render spool. Earlier images at --out are
                         deleted first. Prints xagent.render/1; logged in <records>/render/direct.jsonl.
                         Exit 0 rendered, 8 render failed, 4 Edge not available, 3 path refused, 2 usage.
```

## Rendering (`--render`, 0.10.0, H6)

The agents' terminal sandboxes cannot start a browser, so a run started with `--render` gets a
**render broker**: a thread of the xagent process that renders pages with headless Microsoft Edge
outside the sandbox, on the agent's request, and returns PNG images, which the agent inspects with its
own tools. It exists only for that run: no service, listener or autostart.

- **Exchange:** the spool `<workspace>/.dcgg-render/<run-id>/` holds the client `dcgg_render.py`,
  `broker.json` (heartbeat), `requests/` and `results/`. The agent runs the client with the validated
  Python interpreter the prompt names (its "Rendering (this run)" section). The client writes a
  request atomically, waits for the result and copies the images to its `--out`. The folder carries a
  `.gitignore` that ignores everything in it, change attribution leaves it out, and it is deleted when
  the run ends.
- **Identity:** the run's ticket, a random value given only to the agent CLI's environment
  (`DCGG_RENDER_TICKET`; `DCGG_RENDER_SPOOL` names the spool). The client signs each request with it
  (`mac`: HMAC-SHA-256 over the canonical request); the ticket itself is never written into the
  spool, which other agents in the shared workspace can read. An unsigned, wrongly signed or altered
  request is refused (`ticket_refused`); a request that carries a `ticket` field is invalid. The
  folder name proves nothing.
- **Checks (the broker's own; the client is untrusted), in this order:** the signature; known fields,
  request id and bounds (viewport 64-3840 CSS pixels a side and at most 3840 x 2160 in area, so up to
  4K UHD in either orientation; scale 1 or 2; wait up to 20 s, timeout 5-120 s, at most 16 images, 16
  KiB per request, 16 pending, 1,000 per run); only then the page type (`.html .htm .xhtml .svg`) and
  page and root inside the workspace or an authorised directory after resolving links and junctions,
  no device or UNC paths. An oversized request is refused before any path is resolved or a browser
  started.
- **Image size (0.11.0, D147):** any image is at most 4096 device pixels a side and 4096 x 4096 in all,
  the size x scale of the viewport included: 3840 x 2160 at scale 1 and 1920 x 1080 at scale 2 both give
  3840 x 2160; 3840 x 2160 at scale 2 (7680 x 4320) is refused. The ceiling is 0.10.0's maximum (2048 x
  2048 at scale 2), so raising the viewport limit added no larger image. An element or canvas is checked
  against it before it is captured (an element's size is the page's, and its capture may reach beyond
  the viewport), and every PNG after. Measured on this machine (Edge 159, the Monitor's concept page;
  2026-12-19): 3840 x 2160 in about 1.8 s, peak browser memory about 440 MB, PNG about 0.7 MB (1920 x
  1080: 1.6 s, 365 MB, 0.45 MB); a worst-case noise page 4-6 s, 0.7 GB, 6 MB; the ceiling itself
  (4096 x 4096) 7.5 s, 1.1 GB, 11.7 MB. Three 4K renders at once: about 2 s each.
- **Rendered size and the size the model sees:** the broker renders at the requested size; each
  agent's image tool may present a large image smaller. Codex CLI 0.178.0 (source, with gpt-6.3-astra's
  model flags; not observed live): images go to the model in its original-detail mode, at most 6000
  pixels a side and 10,000 patches of 32 x 32 pixels, so 3840 x 2160 (8,160 patches) arrives
  unresized and 4096 x 4096 is reduced to about 3200 a side. agy (changelog; confirmed on the recorded
  transcripts: 223 media items, none over 2000 pixels a side, 29 at exactly 2000, from renders up to
  3132 pixels wide): at most 2000 pixels a side, large PNGs possibly sent as JPEG; a 3840 x 2160 render
  reaches Neon at about 2000 x 1125. For detail, capture the part to inspect (`--capture element
  --selector ...`) at the same viewport: an element up to 2000 pixels a side reaches both unreduced.
- **Files a page may load:** only files inside the root, checked as text before anything is opened
  and again after resolving links; never a name with `:`, `..`, a device name or a render spool
  (`.dcgg-render`, in any letter case). Resolving any path walks it one component at a time and never
  opens a network or device path, nor follows a link to one (or to a mapped network drive).
- **Isolation of the browser:** a new temporary profile per render, Chromium's sandbox on, DevTools over
  pipes (no port), no network (a proxy address that refuses connections, names that never resolve,
  page requests served only from the root; others refused by the page's Content Security Policy,
  reported among the console messages, or failed and listed in `network.blocked`), downloads denied,
  pop-ups closed, dialogs dismissed; a job object bounds memory (4 GiB) and processes (40) and ends the
  browser with the render or with xagent.
- **Stale results cannot pass as new:** results are named after the request id and carry the request's
  SHA-256 and the broker's instance id, which the client checks; it deletes earlier images at `--out`
  before it submits.
- **Result:** the run's result has `render` (below); every request, refused ones included, is logged in
  the run folder's `render.jsonl`. Previews the client writes are attributed to the agent as
  `possible` (basis `command`), like other files a command writes.
- **Errors:** `--render` with `--access read-only` is a usage error (exit 2: the agent could not write
  its requests); on other systems than Windows, or without Edge, `render_unavailable` (exit 4) before
  the agent starts.

## Records folder

Chosen in this order: `XAGENT_HOME`; a pilot marker `xagent.pilot.json` in a folder above the skill
(its `home`, relative to the marker; the Agent-Lab pilot uses `.runtime`); otherwise
`%LOCALAPPDATA%\xagent` on Windows, `$XDG_STATE_HOME/xagent` or `~/.local/state/xagent` elsewhere.

```
<records>/runs.jsonl                      one line per run (index and anomaly log)
<records>/runs/<YYYY-MM-DD>/<run-id>/
    brief.md  prompt.md  invocation.json  stdout.raw  stdout.times.jsonl  stderr.txt  response.md  result.json
    last_message.md                      (codex: the CLI's own copy of the final message)
    render.jsonl                         (--render: one line per render request, refused ones included)
    cache_requests.jsonl                 (0.11.0: the run's model requests with their cache figures, when readable)
<records>/render/direct.jsonl             Claude's direct renders (xagent render)
<records>/policy/baseline.json            the reviewed policy state
<records>/policy/reviews.jsonl            one line per consistency review
<records>/policy/reviewed/<sha256>.txt    reviewed copies of policy sources and the charter (for diffs)
<records>/policy/data-authorisations.json standing data authorisations
```

## Environment variables

| Variable | Meaning | Default |
|---|---|---|
| `XAGENT_HOME` | Records folder | see above |
| `XAGENT_REGISTRY` | Registry file | `<skill>/config/agents.json` |
| `XAGENT_POLICY_CONFIG` | Policy configuration | `<skill>/config/policy.json` |
| `CLAUDE_CONFIG_DIR` | Claude's user configuration: the global CLAUDE.md (policy source) and `additionalDirectories` (read only) | `~/.claude` |

## Exit codes

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 0 | success | 4 | agent CLI not found; `render_unavailable` (Edge or Windows missing, or the broker could not start) |
| 10 | success with limitations | 5 | timeout |
| 11 | needs input (paused, or a current blocking requirement) | 6 | agent CLI error (non-zero exit) |
| 12 | policy review required, or a policy file unavailable | 7 | output unreadable (not the CLI's JSON or event stream) |
| 13 | incomplete (task partial or not completed, or an empty reply) | 8 | agent reported failure; `render_failed` (`xagent render`) |
| 1 | internal error | 2 | usage error; `workspace_mismatch` (`continue` or `retry` from outside the run's project, 0.11.2) |
| 3 | refused by the adapter's policy (including the usage gate: `usage_review_required`, `usage_approval_required`, and `xagent render` paths outside the authorised folders), or invalid registry or configuration | 130 | interrupted (Ctrl+C or Ctrl+Break) |

Outcome precedence: failed > needs_input > incomplete > success_with_limitations > success.
Handovers never affect the outcome.

### Process exit status and semantic outcome (0.11.0)

The codes above are the **semantic exit code**: the result's `exit_code`, with its `outcome`. It says
what happened and what Claude does next, and it is the same in every mode. The **process exit status**
is what the shell, and Claude Code's background-task notification, sees. Claude Code labels a
background task "completed" only for 0 and "failed" for anything else, so a run that succeeded with
limitations or needs Claude's input would be shown as failed (D140).

| Semantic exit code | Process exit status, default | Process exit status, `--background` |
|---|---|---|
| 0 success, 10 success with limitations, 11 needs input | 0, 10, 11 | **0** |
| 13 incomplete | 13 | 13 |
| 2, 3, 12 refused before the run (usage, policy or usage gate, policy review) | same | same |
| 1, 4–8 genuine failures (internal, CLI not found, timeout, CLI error, unreadable output, agent failure) | same | same |
| 130 interrupted | 130 | 130 |

`--background` changes only the process exit status. The result, `result.json` and `runs.jsonl` keep
the semantic `exit_code`, `outcome`, requirements, limitations, governance information and alerts
exactly as without it, and record the status in `process_exit` (`invocation.json` records
`process_exit_mode`). A "completed" background task may therefore still need input (11), carry
limitations (10) or raise a coordination alert: Claude reads the printed result and acts on it.
Without `--background`, behaviour is unchanged.

## Result (`xagent.result/10`)

`run`, `continue` and `retry` print this object; `result.json` holds the same with the full response.
Errors found before a run starts (usage, policy, registry, consistency check) print
`{schema, outcome: "failed", exit_code, error, process_exit}` without a run record, and nothing is
started. `xagent.result/10` (0.11.0) adds `process_exit` and `cache_diagnostics` and the usage alerts'
`cache`; every other field is unchanged.

| Field | Meaning |
|---|---|
| `run_id`, `parent_run_id`, `root_run_id`, `purpose`, `label` | Identity. `root_run_id`: the first run of the task's chain. `purpose`: `initial`, `follow-up`, `requirement-resolved`, `permission-resolved` or `retry` |
| `outcome`, `exit_code`, `outcome_reasons[]` | See exit codes; reasons explain any outcome other than success. `exit_code` is the semantic code, whatever the mode |
| `process_exit` | 0.11.0: `{mode: standard or background, code[, note]}`: the process exit status this invocation used; `note` when it differs from `exit_code` (background mode with 10 or 11). Also printed for errors before a run |
| `agent`, `driver`, `model`, `effort`, `access`, `workspace`, `add_dirs`, `inherited_dirs[]`, `inherit_dirs`, `transport` | What was run and how (`effort`: `null` for agents without a separate setting; `inherit_dirs`: `false` when the task began with `--no-inherit-dirs`, so continuations add no directories from Claude's settings; `transport`: `argv`, `file` or `stdin`) |
| `conversation_id`, `agent_status`, `response` | From the agent CLI. On stdout the response is cut at 20,000 characters (`response_truncated`); `show --part response` gives it all |
| `task_status` | From the reply's Status section: `completed`, `paused`, `partial`, `not_completed`, `unrecognised`, or `null` |
| `requirements[]` | `{severity, timing, timing_basis, text, section[, tag_note]}`. `severity` (importance): `blocking`, `quality`, `optional` or `unspecified`. `timing`: `current` (needed for the assigned task) or `future` (a later stage or task); only current requirements affect the outcome. `timing_basis`: `tag` (the agent's tag), `default` (no timing in the tag: current) or `xagent` (added by the adapter). `tag_note`: how a conflicting or partly unrecognised tag was read. Section `agent CLI`: added by the adapter when the CLI ended the turn without a reply after denying an action (always current). Records before 0.9.0 have no timing: read them as current |
| `requirement_summary` | Counts per timing and importance, e.g. `{"current": {"blocking": 1}, "future": {"quality": 2}}`; handovers are not counted |
| `handovers[]` | `[handover]` items: ordinary administrative steps left to Claude (for example review and commit). Not limitations |
| `limitations[]` | `{kind, basis, detail[, evidence][, attribution]}`. Kinds: `permission`, `possibly_incomplete`, `step_incomplete`, `change_failed` (codex), `model_mismatch`, `mode_fallback`, `self_reported`, `empty_response`, `agent_error_field`, `governance`, `sandbox_bypass` (neon, 0.10.0: a command the agent asked to run outside its terminal sandbox, unless agy denied it). Basis: `transcript`, `event_stream`, `agent_json`, `stderr`, `response text`, `agent_report`, `workspace_evidence`, `command_output` (0.10.0: a command that exited normally although its output shows a refused write, with `signatures`, `paths`, `path_in_command`) |
| `error` | `null`, or `{kind, message, basis, suspected_cause, retryable, stderr_tail}` |
| `workspace_changes` | Git snapshot comparison: `changed_paths[]`, heads and branches, and `attribution` (below). With additional directories, also `additional_dirs[]`: per directory `{directory, tracked, method: git|metadata, base, changed_count, changed_paths[], attribution}` (paths relative to `base`), or `{directory, covered_by}` when another snapshot covers it, or `{directory, tracked: false, reason}`. `git`: a directory inside a Git repository, limited to that directory. `metadata`: outside Git, compared by path, size and modification time only (no file contents read; at most 20,000 files). Findings and warnings name the directory. Files of the orchestration system itself count as reserved infrastructure wherever they are |
| `transcript` | The agent CLI's record of the run. neon: `{available, steps, by_type, by_status, models[, tool_errors], pairing[, unpaired_steps, pairing_problems], sandbox[, soft_failures]}` (`sandbox`, 0.10.0: `commands`, `bypass_requested`, `bypass_outcomes`, `bypass[]` with `ref`, `command`, `outcome` and `exit_code`, and its `basis`) (`pairing`: tool calls per basis; `unpaired_steps`: call steps whose results could not be tied to their calls, with sample reasons); codex: `{available, source, scope, events, events_by_type, items_by_type, commands, file_changes, web_searches, ...}`; or `{available: false, reason}` |
| `usage`, `conversation_usage` | As the agent CLI reports them: this run's own tokens, and the CLI's totals for the conversation. agy and codex exec both report cumulative totals per conversation, so a continuation's `usage` is the totals minus those after the conversation's previous run (`null` when that is unknown, with a warning). `total_tokens` is input + output in the CLI's own terms (cached input inside Codex's input, outside agy's): kept for compatibility, not comparable between providers |
| `token_accounting` | Provider-neutral reading (`xagent.tokens/2`): `metric`; `semantics` (how this CLI's usage is read, with its `basis`); `run` and `conversation`, **the agent's own figures**, with `input_total`, `input_uncached`, `input_cached`, `cache_write`, `output`, `reasoning`, `reasoning_in_output`, `processed_total`, **`threshold_tokens`** (uncached input + output) and `notes`; `run_basis` (`reported`, `difference`, `unavailable`); the conversation's `basis`, `complete` (false when this run reported no usage: last known figure) and `unreported_runs`; `subagents` and `combined` (below, 0.10.0); `alert` (review threshold) and `limit` (approval threshold), each `{tokens, source: registry, --usage-alert or --usage-limit, set_in_run}`; `gate` (a continuation's usage check before the run: `conversation_threshold_tokens`, `figure`, `review_threshold`, `approval_threshold`, `tier`: below, review or approval, `review`, `approved`); `notes`. An operational alert metric, not a cost or quota. `null` when the run failed before its CLI started |
| `token_accounting.subagents` | The conversation's native subagents, read after the run from the CLI's own records (`null`: not read, for example no conversation): `reader`, `validated_cli_versions`, **`status`** (`none`: none recorded; `complete`; `partial`: some usage unknown, or activity the reader cannot account for, such as agy's `run_workflow`; `unknown`: the records could not be read), `count`, `counted`, `unknown_usage`, `children_in_provider_totals` (neon: whether agy's own totals already include them, checked against the parent's transcript: `false`, `true` or `null`), `previous_run_id`, `run` and `conversation` (sums, same fields as above), `children[]` (`id`, `parent_id`, `depth`, `kind`, `name` with `name_basis`, `type`, `model`, `model_requested`, `effort`, `usage_status`, `usage` (the CLI's own cumulative figures), `cumulative` and `run` (normalised; `run` is its growth since the previous run's reading, `run_basis` says which), `requests`, `duplicate_records`, `included_in_parent`, `notes`) and `notes`. Read-only; never prompts, replies, account identifiers or quota details |
| `token_accounting.combined` | The agent's own figures plus its subagents': `run` and `conversation` (same fields, with `parent_threshold_tokens`, `subagent_threshold_tokens` and `complete`), `subagent_status`, **`lower_bound`** (true when a subagent's usage, or this run's own, is unknown: the true figure is higher) and `notes`. The thresholds and the chain's `threshold_tokens` use these figures |
| `codex` | codex only: `thread_id`, `sign_in`, `model_check`, `effort {requested, effective: null}`, `usage_basis`, `turns[]`, `subagents[]`, `subagent_activity`, `todo_list`, `last_message_file`. See reference/agents/codex.md |
| `cache_diagnostics` | 0.11.0, read-only (`xagent.cache/1`, below). `null` when the run failed before its CLI's records could be read |
| `render` | 0.10.0. `null` without `--render`; `{requested: true, enabled: null, log}` when the run failed before its result could include the broker's summary (a retry keeps rendering). Otherwise the broker's summary: `enabled`, `protocol`, `spool`, `spool_removed`, `started`, `requests`, `rendered`, `failed`, `refused`, `cancelled`, `images`, `browser`, `log` (the run's `render.jsonl`) and `warnings` (also in the run's `warnings`, prefixed "render broker:"). `invocation.json` records the plan (`python`, `browser`, `spool`); the ticket is never recorded |
| `timing` | `started`, `wall_s`, `agent_s`, `num_turns`, `agent_s_scope` |
| `chain` | Totals over the task's chain: `root_run_id`, `runs`, `total_tokens` (the CLIs' own figures summed), `threshold_tokens` and `threshold_unknown_runs` (runs whose own figure is unknown, including earlier runs recorded before 0.9.0), `wall_s`, `same_error_runs`, `requirement_repeats`, `no_progress_runs` |
| `coordination_alerts[]` | `{kind, detail}`: `repeated_failure`, `repeated_requirement`, `no_progress`, `long_chain` (thresholds in the registry's `coordination`), and from 0.10.0 `usage_review` or `usage_limit` (`{kind, tokens, threshold, detail}`, from 0.11.0 also `cache`: the conversation's `low_cache_requests`, `severe_low_cache_requests`, `low_cache_input_uncached`, its `share_of_threshold_tokens`, `hit_rate`, `requests` and `scope`, or `null`; the figure itself is unchanged: the combined conversation figure, else the agent's own, else the chain's, at or above the review threshold, `conversation_threshold_tokens` or `--usage-alert`, or the approval threshold, `conversation_limit_tokens` or `--usage-limit`). Records before 0.10.0 carry `high_usage`, the single tier of 0.9.0 |
| `compatibility` | `{observed, validated[], status: validated|unvalidated|unknown, recommended_checks[]}` against the registry's validated CLI versions |
| `versions` | `xagent`, `agent_cli`, `charter {version, sha256}`, `policy {status, baseline_reviewed_at, sources}` |
| `leftover_processes[]` | Processes the agent CLI left running, and what was done with them |
| `run_dir`, `warnings[]` | Record folder; non-blocking observations |

### Cache diagnostics (`cache_diagnostics`, `xagent.cache/1`, 0.11.0)

After each run, xagent reads the conversation's own model requests from the agent CLI's records,
read-only: Neon's `transcript.jsonl` (usage counts of each request step, its time, model and the names of
the previous request's tool calls, the number of image media items (`mime_type` `image/*`) and user
messages since then; the run's requests are those after the line offset recorded before the run),
Codex's main-thread rollout, found through `state_5.sqlite` and opened only at its resolved path within
`CODEX_HOME/sessions` (`token_usage_record` usage, counted once per `response_id`, with time, model and
turn; `compacted` records, `task_started` events and tool-call names, recognised from the start of the
line; the `input_image` items in tool-output and message records, counted by pattern; messages, tool
arguments and tool output are never decoded; the run's requests are those recorded from the moment the
CLI was started). Native subagents' requests are not read.

For each request, `preceding_tools` are the tools whose results it received (the previous request's
calls; Codex records a response's calls before its usage record and their output after it) and
`preceding_images` the images recorded in the conversation since the previous request (D146). In code
mode Codex calls `view_image` inside `exec`, so the tool named is `exec` and the image shows as an item in
its output. A recorded image shows that it entered the history the request was built from; neither CLI
records the request it sends, so its inclusion in the request is inferred, and a `view_image` or
`read_file` call (an invocation) is a separate fact. A reader that cannot observe images gives `null`
(unavailable), never 0. Each request's usage is normalised with the driver's usage semantics, as for
`token_accounting`. Nothing is subtracted from `token_accounting`, and a reader that fails is reported,
never allowed to fail the run.

| Field | Meaning |
|---|---|
| `available`, `reader`, `source`, `validated_cli_versions`, `status` | Whether per-request records were read, by which reader, from what; `status` `complete`, `partial` or (with `available: false` and a `reason`) `unknown` |
| `granularity`, `scope`, `run_requests` | `request`; the agent's own conversation; how the run's requests were told apart (`basis`: the reader's record position, or `time` with `from`) |
| `low_cache_share`, `severe_share`, `definition` | 0.5 and 0.1; what a low-cache request is: less than half (severe: a tenth) of the input read from the cache. An observation, not a confirmed cache failure |
| `run`, `conversation` | `requests`, `requests_with_usage`, `input_total`, `input_cached`, `input_uncached`, `output`, `threshold_tokens` (as in `token_accounting`), **`hit_rate`** (token-weighted: cached over all input), `low_cache_requests`, `low_cache_input_uncached`, `low_cache_share_of_uncached`, `severe_low_cache_requests`, `no_cache_requests`, `longest_low_cache_streak`, `recovered_next_request` (low-cache requests followed by one at least half cached), `largest_input`, `first_request_of_conversation` (`included`, `low_cache`), `images_recorded` and `requests_after_images` (`null` when the reader cannot observe images) |
| `run_start` | The run's first request, apart (D146): `kind` `new_conversation` (no cache of the conversation can serve it) or `resumed_conversation` (the first after the conversation waited, typically while Claude coordinated), `pause_seconds` (time since the conversation's previous request; `null` for a new one), `ref`, `at`, `input_total`, `input_uncached`, `cached_share`, `low_cache`, `severe` |
| `within_run` | The run's requests after its first: `requests`, `input_total`, `input_uncached`, `hit_rate`, `low_cache_requests`, `severe_low_cache_requests`, `low_cache_input_uncached`, `images_recorded`, `requests_after_images` |
| `low_cache_requests[]` | The run's low-cache requests (at most 20; all in `cache_requests.jsonl`): `seq`, `ref`, `at`, `model`, the figures, `cached_share`, `seconds_since_previous`, `input_change`, `preceding_tools`, `preceding_images`, `after_compaction`, `low_cache_streak`, `next_cached_share`, and `observed[]`: the facts the records show beside it, never a cause |
| `accounting_check` | `match`, `mismatch` (with `differences`; also a warning) or `not_checked`: whether the run's requests add up to `token_accounting.run`. A mismatch is reported, never corrected. When one request recorded immediately before a context compaction accounts for it exactly, `explained_by` names it (`kind` `compaction_request`, its counts) and the warning says so apart (D144, D149: `codex exec` leaves that request out of the totals it reports, also in later continuations) |
| `unavailable` | Fields the CLI's records cannot give, with the reason: always `cause` (the records do not say why an input was or was not cached); Neon `after_compaction` (agy records no compaction); Codex `in_run` (decided by time) |
| `notes`, `requests_file` | What the reader noticed (unparsed lines, duplicate or other threads' records, requests without counts); the run's `cache_requests.jsonl` |

The figures are operational observations: they do not correspond directly to subscription usage or to
a cost.

### Change attribution (`workspace_changes.attribution`, `xagent.attribution/2`)

Every changed path (observed) gets one class from the agent's own record of the run, by the same rules
for every agent and directory:

| Class | Meaning |
|---|---|
| `agent` | A successful, structured file modification of the agent names the exact path (Codex: a completed `file_change`; Neon: a file tool such as `write_file` or `edit_file` whose result succeeded) |
| `possible` | Weaker evidence only: a state-changing command naming the file, a folder strictly inside the workspace or an additional directory that holds it (narrowed to the subfolders the same text names), or a matching wildcard; a file-tool call without a recorded result; an unknown tool or record; or the agent's report (the part of a line naming the change) |
| `unattributed` | No evidence in a complete record. Not the agent's: Claude, the user, another agent's run, or a command of the agent that does not name the file may have made it |
| `unknown` | No evidence, and the record is missing or incomplete (for example, Neon subagents worked) |

Never evidence: a bare file name, an assigned folder, a timestamp, a read, tool output, prose, or the
fact that a file changed during the run. Paths are compared as canonical absolute paths (Unicode NFC,
normalised separators, case-insensitive on Windows), resolved against the working directory they were
written in (after `cd`, `Set-Location`, `-C`).

Fields: `schema`, `method`, `transcript_checked`, `evidence_source {complete, gap, actions}`,
`agent_paths[]`, `possible_paths[]`, `other_paths[]` with `other_paths_attribution`
(`unattributed` or `unknown`), `path_basis {path: file_edit|command|tool|record|self_report}` (the
strongest kind, for agent and possible paths), `files {path: {attribution, evidence[], attempts[],
concurrent_claims[], overlap}}` for paths with evidence, attempts or concurrent claims (evidence:
`{kind, tool or section, ref, outcome, pairing, match: exact|directory|pattern|suffix, named, detail}`, where `pairing` says how the outcome was tied to the action: `id` (Codex item ids), `path`, `single` or `order` (Neon, checked), `unpaired` or `ambiguous` (Neon: no reliable tie, outcome `unknown`);
attempts: failed or declined modifications naming the path), `authorship` (an `agent` file is not
shown to be solely the agent's), `unattributed_events[]`, `concurrent_runs[]`, and when present
`ambiguous_report_entries[]` and `commands_naming_no_changed_file {count, samples, note}`.

`concurrent_runs[]`: other xagent runs whose time overlapped this one, in the same project (their
tracked folders overlap; the records folder may serve several projects). Finished runs:
`{run_id, agent, state: "finished", started, attribution_used, shared_paths[], ambiguous_paths[],
their_paths_among_these_changes[]}`; a file is `shared` when both records hold a structured
modification of it, `ambiguous` when either holds only weaker evidence. Runs without a result yet:
`state: "no_result_yet"` (use `xagent changes` once they have finished). Records written before 0.8.0
are listed with `attribution_used: false`: their bare-name matching (defect H5) is not used.

## Registry (`xagent.registry/1`)

Per agent: `display_name`, `provider`, `driver`, `executable` (`%VAR%` expanded; an unset variable is
refused), `environment` (variables set for the agent CLI), `environment_remove` (variables removed),
`default_model`, `models`, `efforts` and `default_effort` (only for drivers that pass an effort),
`default_access`, `access_profiles {develop, read-only}`, `default_timeout_s`, `kill_grace_s`,
`spare_background_processes`, `validated_cli_versions`, `compatibility_checks`, `coordination`
(`identical_failures`, `repeated_requirement`, `no_progress_runs`, `chain_runs`, `conversation_threshold_tokens`
(review, 1,000,000), `conversation_limit_tokens` (approval, 2,000,000; not below the review threshold);
the former `chain_tokens` is refused with a message, since 0.9.0 measures differently),
`driver_options`, `notes`. A new agent CLI needs a driver in `scripts/xagent_lib/drivers/` and an entry
here.
