# xagent command-line interface (version 0.3.0)

Run it as `py -3.13 -I <skill folder>/scripts/xagent.py <command> …`. Every command prints JSON on
stdout in UTF-8 with `\n` line endings, except `show`, which prints the stored text exactly.

## Commands

```
run <agent> --brief-file PATH   Run a task.
    [--model ID]                Default from the registry; must be in its models list.
    [--access develop|read-only]  Default from the registry (develop).
    [--workspace DIR]           Default: Git top level of the current directory, else the current directory.
    [--add-dir DIR]...          Extra directories the agent may use.
    [--no-inherit-dirs]         Do not add the directories from Claude's settings
                                (permissions.additionalDirectories); they are added by default.
    [--timeout SECONDS]         1–14400; default from the registry (1200 for neon).
    [--label TEXT]              Stored with the run.
    [--no-charter]              Send the brief without the operating charter (diagnostics only).
    [--dry-run]                 Print the planned command; start nothing and write nothing.

continue <run-id> --brief-file PATH [--add-dir DIR]... [--timeout S] [--label TEXT] [--dry-run]
    Follow-up in the same agent conversation. Model, access, workspace and extra directories
    are inherited from the earlier run. --add-dir grants further directories from now on
    (for example to resolve a requirement); the follow-up announces them to the agent.

show <run-id> [--part result|response|brief|prompt|invocation|stdout|stderr]   (default: result)
list [--last N]          Recent runs from runs.jsonl (default 20; 0 = all).
agents                   The registry and whether each executable is found.
doctor [agent]           Python, record folder, charter, registry, agent CLI version and sign-in.
                         The sign-in check runs `agy models`: a network call that uses no model tokens.
```

## Environment variables

| Variable | Meaning | Default |
|---|---|---|
| `XAGENT_HOME` | Run records | `%LOCALAPPDATA%\xagent` (Windows); `$XDG_STATE_HOME/xagent` or `~/.local/state/xagent` (others) |
| `XAGENT_REGISTRY` | Registry file | `<skill>/config/agents.json` |
| `CLAUDE_CONFIG_DIR` | Where Claude's user settings are read for `additionalDirectories` (read only) | `~/.claude` |

## Result (`xagent.result/3`)

Changed in schema 3: `usage` is this run's own usage (see below); new `conversation_usage`,
`timing.agent_s_scope`, `transcript.tool_errors`; requirements can come from the agent CLI.

`run` and `continue` print this object; `result.json` in the run folder holds the same data, but with the
full response.

| Field | Meaning |
|---|---|
| `run_id`, `parent_run_id`, `label` | Run identity; `parent_run_id` is set for `continue` |
| `outcome` | `success`, `success_with_limitations`, `needs_input` or `failed` (precedence: failed > needs_input > success_with_limitations > success) |
| `outcome_reasons[]` | Why the outcome is not `success`, e.g. `"the agent paused for Claude"`, `"1 quality requirement(s)"`, `"limitations: permission x2"` |
| `exit_code` | Same as the process exit code |
| `agent`, `driver`, `model`, `access`, `workspace`, `add_dirs`, `transport` | What was run, and how (`transport`: `argv` or `file`) |
| `inherited_dirs[]` | The `add_dirs` that came from Claude's settings: `{path, source}` |
| `conversation_id`, `agent_status` | From the agent CLI |
| `response` | The agent's answer. On stdout it is cut at 20,000 characters and `response_truncated` is set; `show --part response` gives the full text |
| `task_status` | From the reply's Status section: `completed`, `paused`, `partial`, `not_completed`, `unrecognised`, or `null` if there is none |
| `requirements[]` | `{severity, text, section}`; severity `blocking`, `quality`, `optional` or `unspecified` (untagged, or from a v1 "Infrastructure requests" section). Section `agent CLI`: added by the adapter when the agent CLI ended the turn without a reply after denying an action (agy headless soft denial); it names the denied action and step |
| `limitations[]` | Findings, each `{kind, basis, detail[, evidence][, attribution]}`. Kinds: `permission`, `possibly_incomplete`, `step_incomplete`, `model_mismatch`, `mode_fallback`, `self_reported`, `empty_response`, `agent_error_field`, `governance`. Bases: `transcript`, `agent_json`, `stderr`, `agent_report`, `heuristic`, `workspace_evidence`. Governance findings carry `attribution`: `agent` or `unknown` |
| `error` | `null`, or `{kind, message, basis, suspected_cause, retryable, stderr_tail}` |
| `workspace_changes` | `{tracked, repository, changed_count, changed_paths[], head_before, head_after, branch_before, branch_after, attribution: {method, transcript_checked, agent_paths[], other_paths[], unattributed_events[]}}`, or `{tracked: false, reason}`. `changed_paths` includes files changed by commits made during the run |
| `transcript` | `{available, steps, by_type, by_status, models[, tool_errors, tool_error_samples[]]}`, or `{available: false, reason}`. `tool_errors` counts tool steps that failed without a sign of denial (for example reading a file that does not exist); they are not limitations |
| `usage` | This run's own token usage. For `continue`, agy reports totals for the whole conversation, so the adapter subtracts the totals recorded after the conversation's previous run; `null` with a warning if that is impossible |
| `conversation_usage` | Token usage exactly as the agent CLI reported it (for agy: totals for the conversation) |
| `timing` | `started`, `wall_s` (this run), `agent_s` and `num_turns` as the agent CLI reports them, `agent_s_scope`: `run`, or `conversation` for a continuation (agy's `duration_seconds` then counts from the conversation's start, idle time included) |
| `leftover_processes[]` | `{pid, image, command_line, action}` of processes the agent CLI left running; `action`: `ended`, `left running` (agy's self-updater) or `could not be ended` |
| `versions` | `xagent`, `agent_cli`, `charter {version, sha256}` |
| `run_dir`, `warnings[]` | Record folder; non-blocking observations |

Errors found before a run starts (usage, policy, registry) print `{schema, outcome: "failed", exit_code, error}`
without a run record.

## Exit codes

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 0 | success | 5 | timeout |
| 10 | success with limitations | 6 | agent CLI error (non-zero exit) |
| 11 | needs input (paused, or a blocking requirement) | | |
| 1 | internal error | 7 | output not valid JSON |
| 2 | usage error | 8 | agent reported failure |
| 3 | refused by policy or invalid registry | 4 | agent CLI not found |

## Registry (`xagent.registry/1`)

```json
{
  "schema": "xagent.registry/1",
  "agents": {
    "<name>": {
      "display_name": "…",
      "driver": "agy",
      "executable": "agy",                      // name on PATH (.exe only on Windows), absolute path, or a list
      "default_model": "…", "models": ["…"],
      "default_access": "develop",
      "access_profiles": {"develop": ["--mode", "auto", "--sandbox"], "read-only": ["--mode", "plan", "--sandbox"]},
      "default_timeout_s": 1200, "kill_grace_s": 30,
      "driver_options": {"transcript_path": "~/…/{conversation_id}/…/transcript.jsonl"},
      "notes": "…"
    }
  }
}
```

The file itself is strict JSON; the comment above is only an explanation.

## Run folder

```
<XAGENT_HOME>/runs.jsonl                      one line per run (index and anomaly log)
<XAGENT_HOME>/runs/<YYYY-MM-DD>/<run-id>/
    brief.md          the brief exactly as given
    prompt.md         charter + Environment section + brief, exactly as sent (or as pointed to, for file transport)
    invocation.json   command line (prompt left out), working folder, time limits, versions
    stdout.raw        the agent CLI's stdout bytes
    stderr.txt        the agent CLI's stderr bytes
    response.md       the agent's response
    result.json       the result object
```
