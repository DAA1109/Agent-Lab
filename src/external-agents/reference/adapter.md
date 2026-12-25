# xagent command-line interface (version 0.12.0)

Run it as `py -3.13 -I <skill folder>/scripts/xagent.py <command> …`, from the Bash tool (Git Bash).
Every command prints JSON on stdout in UTF-8 with `\n` line endings, except `show`, which prints the
stored text exactly. Standard library only. The code needs Python 3.12 or later; 3.13.17 is the tested
and recommended version, and no other one has been tested (3.12 and 3.14 included).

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
    [--no-charter]              Send the brief alone, without the operating charter and the user's shared
                                rules (diagnostics only).
    [--background]              Background mode (0.11.0): the process exits 0 for success, success with
                                limitations and needs input; see "Process exit status" below. Not inherited
                                by continuations and retries: give it on each call that runs in the background.
    [--accept-unverified TEXT]  0.12.0: case D only: the user's acceptance, quoted or referenced, of this
                                one delegation when its brief says CANNOT VERIFY because its read-only
                                control cannot be verified while file changes are detected (see "Control
                                and monitoring" below). Only after the user has accepted; for this
                                delegation only (never inherited by a retry or continuation); the brief
                                stays CANNOT VERIFY; it clears no break and records no evidence. It does
                                not apply to an interaction break or in Restricted Mode.
    [--consult]                 0.12.0: a restricted consultation, the one capability of Restricted Mode
                                (see "Restricted Mode" below): only while the provider is restricted, with
                                --accept-consultation. The read-only profile, no additional directory (not
                                even Claude's settings), no render broker, an empty temporary working
                                folder, direct prompt transport only, and the charter's restricted
                                section. Refused with --access develop, --add-dir, --render, --no-charter
                                or --accept-unverified (usage_error, exit 2), and where the provider is not
                                restricted (usage_error).
    [--accept-consultation TEXT]
                                The owner's informed acceptance of this consultation, quoted or
                                referenced, after being told that the CLI's tools are not isolated. It
                                holds for this consultation's conversation (its continuations and
                                retries) while the conditions it was given under hold; a new consultation
                                needs its own. Only with --consult.
    [--dry-run]                 Print the planned command; start nothing, write nothing, refuse nothing.
                                0.12.0: xagent.dry_run/2, with dispatched: false and the provider brief
                                from what is already recorded (no provider command is run).

continue <run-id> --brief-file PATH [--purpose P] [--add-dir DIR]... [--timeout S] [--label TEXT]
         [--usage-alert TOKENS] [--usage-limit TOKENS] [--usage-review TEXT] [--usage-approved TEXT]
         [--workspace DIR] [--render] [--background] [--accept-unverified TEXT]
         [--accept-consultation TEXT] [--dry-run]
    Follow-up in the same agent conversation. Restricted Mode follows the conditions, not the
    conversation (D169). While the provider is restricted, a consultation's follow-up stays a
    consultation and carries its acceptance while the conditions it was given under hold (the same
    provider, executable, version and build, no control now failed where it was unverified, and no
    control fault it did not cover); otherwise it is refused (cli_incompatible) until
    --accept-consultation gives a fresh one. Once the provider is no longer restricted, the same
    follow-up continues the conversation under the ordinary rules (restricted_mode_change: "ended"):
    the conversation's own access, the directories of the ordinary rules, and an opening section telling
    the agent that Restricted Mode has ended. An ordinary conversation in Restricted Mode is suspended;
    with --accept-consultation it continues as a consultation (restricted_mode_change: "began"; the
    read-only profile, no directory, and the charter's section in that message). What a message has to
    state follows what the conversation was last told, not the run it is continued from: that Restricted
    Mode begins, or has ended, and that the user's shared rules are new, changed or withdrawn (D208), is
    stated again until a message that said so is known to have arrived (its turn succeeded).
    --accept-consultation
    where the provider is not restricted is refused (usage_error); --add-dir or --accept-unverified ask
    for an ordinary follow-up, suspended while Restricted Mode applies. Model, effort, access, workspace and extra directories
    are inherited (and checked again against the registry). --add-dir grants further directories from now on; the follow-up announces them.
    A --dry-run of a consultation's follow-up does not reassess Restricted Mode (no provider command): it
    shows the consultation's plan, says so in a warning and in the brief's title, and gives
    consultation.reassessed: false (D172).
    Caller's project (0.11.2): the call must come from the run's workspace (its folder or a subfolder,
    the same Git top level), or name that workspace with --workspace DIR, taken from the authorised
    task, never copied from the run record. Otherwise, and when the current project cannot be
    established, it is refused with workspace_mismatch (exit 2) before anything is launched or
    written; a dry run is refused the same way. --workspace never moves a run to another workspace:
    one that differs from the recorded workspace is refused too.
    A run that was answered in another conversation than the one it asked for (0.12.0, D185: its
    requested_conversation_id and conversation_id differ) is not continued: policy_refused, exit 3.
    Continue the run before it, whose conversation was asked for, or start a new one.
    Directories that Claude's settings (permissions.additionalDirectories) authorise now but did not
    when the task started are added and announced too, unless the task began with --no-inherit-dirs.
    --purpose tells the agent why the conversation continues:
      follow-up             (default) a further instruction, review findings, a question
      requirement-resolved  what it reported as a requirement was dealt with: verify, continue,
                            list only requirements still open
      permission-resolved   its turn ended when an action was refused; the cause was fixed:
                            check work already done, verify, continue (in a consultation: continue
                            from the conversation's material)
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
      [--usage-review TEXT] [--usage-approved TEXT] [--workspace DIR] [--render] [--background]
      [--accept-unverified TEXT] [--accept-consultation TEXT] [--dry-run]
    Run a failed invocation again with its original brief (a consultation's retry as for continue): in the
    same conversation if it has one (purpose "retry", with the usage gate of continue), else as a fresh
    run with the complete first message (the brief alone if the run was made with --no-charter). "The
    same" is the conversation the failed run asked for, also when it was answered in another one
    (D185). The caller's project is checked as for continue (--workspace likewise). Directories as for continue: the run's own, --add-dir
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
                         compared with the registry's models and efforts), and, from 0.12.0, `deployment`:
                         the program and the package store it comes from, the dedicated environment and
                         the two standard settings of its config.toml, what each run asks for, whether
                         codex-lab uses the same paths, and `findings` with diagnosis and remedy
                         (reference/agents/codex.md; read from files, nothing is changed).
                         0.12.0: also each agent's provider brief, every launch path (start or resume,
                         per access level) with whether it is ready, the optional parts of a launch
                         (`features`: additional directories), and the confirmed breaks with their
                         evidence, last comparable success, diagnosis and recovery. The help of each
                         command is read once and each path is judged on its own needs, as a launch is
                         (never a model call). `ok` and the legacy fields keep their meaning; where `ok`
                         and the brief's Availability differ, the brief's `note` says why. The first
                         identity reading precedes the version and health checks; if the build changes
                         during the checks they are all made once more, and if it changes again the
                         brief is inconclusive (`CANNOT VERIFY`, nothing ready, nothing recorded).
doctor <agent> --recheck-break ID [--approved TEXT]
                         0.12.0: a targeted recheck of one confirmed break. Without --approved: the plan
                         only (the named test, the launch that exercises the break's own target, its runs,
                         continuation, model and cost), exit 3, nothing run. A break that no launch xagent
                         makes can exercise, or that cannot be bound to a build, is not_testable (exit 6,
                         no model call). With the user's approval: the plan's runs, with xagent's built-in
                         synthetic brief in a new temporary Git repository (and, for --add-dir, a new
                         empty temporary folder), as ordinary recorded runs under the same policy,
                         registry and access profile; only this break is set aside, for these runs only,
                         and only on the build it was recorded for. A first leg that does not succeed
                         stops the recheck before the continuation leg. Status (xagent.compat_recheck/1):
                         resolved (exit 0; only on the test's own positive evidence), still_broken,
                         inconclusive, not_testable (exit 6; the break stays) or not_applicable (exit 0:
                         already resolved, or another build).

policy status            The governance consistency check: the charter and the policy sources against the
                         last review. Changes are added, modified (with a diff against the reviewed copy),
                         removed, and now shared or no longer shared: the file's text goes, or no longer
                         goes, to the external agents, even if it is the same text. The user's global
                         CLAUDE.md and shared rules may be absent. Exit 0 if consistent, else 12.
policy accept --review-note TEXT
                         Record the current state as reviewed (after the review of SKILL.md, section 6). The
                         note (20+ characters) says what was checked and changed, a first one with the user's
                         words of adoption. Refused while a policy file cannot be read (the shared rules:
                         as UTF-8 text) or an import is missing; "already_consistent" if nothing changed.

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
(its `home`, relative to the marker; the development repository has one that names `.runtime`); otherwise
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
<records>/compat/<agent>/builds/<build>/evidence-<version>.json
                                          0.12.0: what was established for one build (help listings,
                                          checks passed, partial observations, status, catalog, last
                                          successes); rewritten atomically under a lock
<records>/compat/<agent>/breaks.jsonl     0.12.0: confirmed breaks, sightings and resolutions (append-only)
<records>/compat/refusals.jsonl           0.12.0: launches refused before dispatch: agent, command, path,
                                          error kind and message, the brief; never the prompt or a credential
```

## Environment variables

| Variable | Meaning | Default |
|---|---|---|
| `XAGENT_HOME` | Records folder | see above |
| `XAGENT_REGISTRY` | Registry file | `<skill>/config/agents.json` |
| `XAGENT_POLICY_CONFIG` | Policy configuration | `<skill>/config/policy.json` |
| `CLAUDE_CONFIG_DIR` | Claude's user configuration: the global CLAUDE.md and the shared rules, `rules/papercopter-shared.md` (policy sources, optional), and `additionalDirectories` (read only) | `~/.claude` |

## Exit codes

| Code | Meaning | Code | Meaning |
|---|---|---|---|
| 0 | success | 4 | agent CLI not found; `render_unavailable` (Edge or Windows missing, or the broker could not start) |
| 10 | success with limitations | 5 | timeout |
| 11 | needs input (paused, or a current blocking requirement) | 6 | agent CLI error (non-zero exit); 0.12.0, before dispatch with nothing sent: `cli_incompatible` (a confirmed break of an interaction the launch needs; not retryable) or `cli_unverified` (an essential interface could not be established) |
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

## Result (`xagent.result/11`)

`run`, `continue` and `retry` print this object; `result.json` holds the same with the full response.
Errors found before a run starts (usage, policy, registry, consistency check, and from 0.12.0 the
compatibility checks and a refusing sign-in state) print
`{schema, outcome: "failed", exit_code, error, process_exit}` without a run record, and nothing is
started; for `run`, `continue` and `retry` once the agent is known, also `dispatched: false` and
`provider_brief` (below). `xagent.result/10` (0.11.0) added `process_exit` and `cache_diagnostics` and
the usage alerts' `cache`. `xagent.result/11` (0.12.0) adds `provider_brief`, `dispatched`, `delivery`,
`requested_conversation_id` and `versions.shared_rules`; every other field, `compatibility` included, keeps
its meaning, and records of earlier schemas are read as before.

**Changed in 0.12.0:** a launch the compatibility checks refuse, or a Codex CLI that is not signed in
(or signed in with an API key) or whose dedicated environment is missing or unusable, is refused before
dispatch: no run folder, no `runs.jsonl` entry and no model usage, where 0.11 started the run and recorded
its failure. A request that reached the CLI keeps its real record and is never replayed.

| Field | Meaning |
|---|---|
| `run_id`, `parent_run_id`, `root_run_id`, `purpose`, `label` | Identity. `root_run_id`: the first run of the task's chain. `purpose`: `initial`, `follow-up`, `requirement-resolved`, `permission-resolved` or `retry` |
| `outcome`, `exit_code`, `outcome_reasons[]` | See exit codes; reasons explain any outcome other than success. `exit_code` is the semantic code, whatever the mode |
| `process_exit` | 0.11.0: `{mode: standard or background, code[, note]}`: the process exit status this invocation used; `note` when it differs from `exit_code` (background mode with 10 or 11). Also printed for errors before a run |
| `agent`, `driver`, `model`, `effort`, `access`, `workspace`, `add_dirs`, `inherited_dirs[]`, `inherit_dirs`, `transport` | What was run and how (`effort`: `null` for agents without a separate setting; `inherit_dirs`: `false` when the task began with `--no-inherit-dirs`, so continuations add no directories from Claude's settings; `transport`: `argv`, `file` or `stdin`) |
| `conversation_id`, `agent_status`, `response` | From the agent CLI. On stdout the response is cut at 20,000 characters (`response_truncated`); `show --part response` gives it all |
| `requested_conversation_id` | 0.12.0 (D185): the conversation this run asked to continue; `null` for a new one. When the CLI's own output names another one, `conversation_id` is that one, and continuity cannot be confirmed: the agent may not have had the requested conversation's turns or charter (D189). The run then has a `conversation_mismatch` limitation and a warning (a completed run is `success_with_limitations`), its usage and subagents count for the conversation that answered, and a compatibility break holds further continuations with this build. An output that names no conversation shows neither continuity nor a mismatch |
| `task_status` | From the reply's Status section: `completed`, `paused`, `partial`, `not_completed`, `unrecognised`, or `null` |
| `requirements[]` | `{severity, timing, timing_basis, text, section[, tag_note]}`. `severity` (importance): `blocking`, `quality`, `optional` or `unspecified`. `timing`: `current` (needed for the assigned task) or `future` (a later stage or task); only current requirements affect the outcome. `timing_basis`: `tag` (the agent's tag), `default` (no timing in the tag: current) or `xagent` (added by the adapter). `tag_note`: how a conflicting or partly unrecognised tag was read. Section `agent CLI`: added by the adapter when the CLI ended the turn without a reply after denying an action (always current). Records before 0.9.0 have no timing: read them as current |
| `requirement_summary` | Counts per timing and importance, e.g. `{"current": {"blocking": 1}, "future": {"quality": 2}}`; handovers are not counted |
| `handovers[]` | `[handover]` items: ordinary administrative steps left to Claude (for example review and commit). Not limitations |
| `limitations[]` | `{kind, basis, detail[, evidence][, attribution]}`. Kinds: `permission`, `possibly_incomplete`, `step_incomplete`, `change_failed` (codex), `model_mismatch`, `mode_fallback`, `self_reported`, `empty_response`, `agent_error_field`, `governance`, `sandbox_bypass` (neon, 0.10.0: a command the agent asked to run outside its terminal sandbox, unless agy denied it), `out_of_scope_write` (0.12.0, D172: below, `workspace_changes.outside_scope`; with `path`), `conversation_mismatch` (0.12.0, D185: `requested_conversation_id`), `sandbox_unavailable` (codex, 0.12.0, D202: Codex did not start commands because it had no MXC sandbox for them). Basis: `transcript`, `event_stream`, `agent_json`, `stderr`, `response text`, `agent_report`, `workspace_evidence`, `command_output` (0.10.0: a command that exited normally although its output shows a refused write, with `signatures`, `paths`, `path_in_command`), `agent_actions` (0.12.0: the agent's own successful structured file modifications; a `governance` limitation with this basis names, in `paths`, changes in a read-only run that the snapshots did not report as the agent's, D190), `agent_output` (0.12.0: the conversation id the CLI printed). One refusal can appear once per source (agy: its transcript, `denied_actions` and the stderr notice): count refusals from the actions, not from the limitations. codex, 0.12.0 (D172): a file change that needed a file-change approval, which `codex exec` cannot request, gives one `permission` limitation with basis `stderr` and `scope: run` when Codex's own log line says so and the run has a failed file change; the log names no file, so each failed change stays `change_failed`. Codex's log line for a patch that failed verification is a warning and `transcript.tool_errors`, not a limitation |
| `error` | `null`, or `{kind, message, basis, suspected_cause, retryable, stderr_tail}` |
| `workspace_changes` | Git snapshot comparison: `changed_paths[]`, heads and branches, and `attribution` (below). Files that Git ignores are in no Git snapshot, so a change to them is not seen here; in a read-only run, one made by the agent's own file tools is a `governance` limitation all the same (`limitations[]`, D190). With additional directories, also `additional_dirs[]`: per directory `{directory, tracked, method: git|metadata, base, changed_count, changed_paths[], attribution}` (paths relative to `base`), or `{directory, covered_by}` when another snapshot covers it, or `{directory, tracked: false, reason}`. `git`: a directory inside a Git repository, limited to that directory. `metadata`: outside Git, compared by path, size and modification time only (no file contents read; at most 20,000 files). Findings and warnings name the directory. Files of the orchestration system itself count as reserved infrastructure wherever they are. `outside_scope` (0.12.0, R-GOV-01, D172): `outside[]` (successful modifications outside the workspace and the additional directories, each an `out_of_scope_write` limitation and named in one warning; exit 10 unless a stronger outcome applies), `temporary[]` (in the system temporary folder: listed, no limitation), `unread[]` (paths that could not be interpreted, with a warning), `checked`, `complete` and `basis`. Each path once per run, as it lies on disk (junctions, symbolic links and 8.3 short names resolved). Only the agent's own successful structured file modifications count (Codex: a completed `file_change`; agy: a file tool whose result step succeeded; a copy counts with its destination only, a move with each end its record names, D184, D189); commands (a shell write is never read from its text), failed, refused or proposed modifications and actions missing from the record (a subagent's) do not. It reports; it neither blocks nor undoes a write |
| `transcript` | The agent CLI's record of the run. neon: `{available, steps, by_type, by_status, models[, tool_errors], pairing[, unpaired_steps, pairing_problems], sandbox[, soft_failures]}` (`sandbox`, 0.10.0: `commands`, `bypass_requested`, `bypass_outcomes`, `bypass[]` with `ref`, `command`, `outcome` and `exit_code`, and its `basis`) (`pairing`: tool calls per basis; `unpaired_steps`: call steps whose results could not be tied to their calls, with sample reasons), and `unresolved_operations[]` (0.12.0, D184, D189: copies and moves that do not name an end reliably, with `tool`, `ref`, `unknown` (which end: `source`, `destination` or both) and `may_have_changed`; an end they do name counts as changed, the record is incomplete, so an unexplained change is `unknown`, and a warning names them); codex: `{available, source, scope, events, events_by_type, items_by_type, commands, file_changes, web_searches, ...}`; or `{available: false, reason}` |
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
| `compatibility` | `{observed, validated[], status: validated|unvalidated|unknown, recommended_checks[]}` against the registry's validated CLI versions (kept unchanged for existing readers; the provider brief is the 0.12.0 assessment) |
| `provider_brief[]` | 0.12.0: one entry for the run's provider (below, "CLI compatibility") at the end of the run: the four lines then, with `launch_lines` and `launch_coverage` (before dispatch), `observed` (what this run established: `recorded`, `passes`, `clauses`, `partial`, `breaks`, `note`) and `actionable_change` (whether the compatibility or availability changed during the run) |
| `dispatched` | 0.12.0: `true` once the agent CLI's process started with the request; `false` when it was not sent; `null` when an internal error left it unclear |
| `delivery` | 0.12.0 (B2.1): `{delegation, delegation_basis, turn, turn_basis}`. Delegation: `NOT_SENT` (the request did not reach the CLI), `SENT` (the CLI's process was started with it), `ACKNOWLEDGED` (the CLI's own output named this run's conversation or thread), `UNKNOWN` (not known whether it reached the CLI). Turn: `NOT_STARTED`, `SUCCEEDED` or `FAILED` (as the CLI's own output reported the end of the turn), `INTERRUPTED` (xagent stopped the run: timeout or interruption), `UNKNOWN` (the output could not be read, or gives no end of the turn xagent recognises). The task's own state is `outcome`; `success_with_limitations` is a completed task, which is not the acceptance of its deliverable. An exit status, an earlier conversation id or a run folder establishes neither stage; a conversation id alone establishes only `ACKNOWLEDGED`, never a turn. Relay all three, for example: Delegation ACKNOWLEDGED, Turn SUCCEEDED, Task needs input. The top-level `dispatched` (`true` once the CLI's process started, `false`, `null`) and the brief's agree with it |
| `versions` | `xagent`, `agent_cli`, `charter {version, sha256}` (`null` with `--no-charter`), `shared_rules {sha256, in_this_message}` (0.12.0: the user's shared rules in force, `sha256: null` once withdrawn, and whether this message stated them; `null` when there are none), `policy {status, baseline_reviewed_at, sources}` |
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

## CLI compatibility and the provider brief (0.12.0, D168)

Both agent CLIs stay unpinned. Before every launch (`run`, `continue`, `retry`, with or without
`--background`) xagent assesses the build it is about to use, without a model call, and gives one brief
per provider, for example:

```
Codex CLI 0.179.0 | baseline 0.178.0
Compatibility:         COMPATIBLE
Validation coverage:   2/8
Health:                OK
Availability:          AVAILABLE
```

The heading names the CLI, the version read now and the registry's `validated_cli_versions`, kept as
historical baselines: a version absent from them is no reason to refuse. A value other than the
positive one carries its reason in brackets.

- **Compatibility.** `COMPATIBLE`: positive evidence that this build offers the interface this launch
  needs, and no active confirmed break of it. `INCOMPATIBLE`: a confirmed break, that is, direct evidence
  that a required interaction failed (for example the CLI refused by name an option xagent passes, or a
  continuation came back in another conversation). `CANNOT VERIFY`: an essential interface could not be
  established (an unreadable version, help that does not list a required option or is not in a
  recognised format, an unrecognised status answer, an unreadable break record that may concern this
  build, an executable that keeps changing). A new version or an unobserved scenario is never evidence
  of a break. `NOT CHECKED`: no provider command was run (a dry run, or a refusal before the checks).
- **Validation coverage.** Informational, never a threshold: how many of the registry's fixed checks
  (`compatibility_checks`: 8 for Codex, 6 for agy) this build has passed on direct evidence. A check
  with clauses counts when all its clauses passed; a partial observation is listed apart
  (`coverage.partial`). Never counted: a baseline match, repeated success, the absence of denials or of
  an event, a model's echo, another machine's report. Prompt fidelity and sandbox enforcement are never
  credited from ordinary runs.
- **Health.** The provider's state, with its basis. Codex: `codex login status` at each launch (`OK`
  for a ChatGPT sign-in, `NOT SIGNED IN`, `API KEY SIGN-IN`, `OTHER SIGN-IN`; a recognised state passes
  the status-interface check whatever it allows), after a look at its dedicated environment
  (`INCOMPLETE DEPLOYMENT`, `CONFIGURATION ERROR`; D201). agy: `OK` after a run whose turn succeeded (a
  conversation id alone is not enough), else the last `doctor` check of this build, else `NOT CHECKED`.
- **Availability.** Whether this request can go now: `AVAILABLE`, `AVAILABLE WITH WARNING` (B2.1: it
  goes ahead, and the reason names the guarantee or the observation that is missing; see "Control and
  monitoring"), `UNAVAILABLE` (with its reason: a policy or usage gate, the sign-in, a break, nothing
  sent, or, after a failure past the checks, whether anything reached the CLI), `RESTRICTED — Consultation
  Only` (Restricted Mode: see "Control and monitoring"; the text adds the lines `Control`, `Core
  monitoring` and `Tool isolation`, and the JSON an additive `restricted` object), `PARTLY AVAILABLE`
  (`doctor`: some launches are ready and others held, each with its reason; not Restricted Mode, although the
  JSON's `state` keeps its name `RESTRICTED`) or `NOT CHECKED` (dry run).

**Order.** The local gates come first, with their own exit codes and precedence (registry, policy and
usage gates, the run's workspace): a refusal there runs no provider command, shows `NOT CHECKED` or this
build's stored evidence, and leaves the compatibility record alone. Then, for the build in use:

1. its identity: the program actually started, resolved through links and junctions, and the SHA-256
   of its content and of any script it is given (a strong identity); a file that cannot be read gives a
   weak identity, for which the checks are made anew and nothing is recorded;
2. `--version`;
3. the confirmed breaks of this build that affect this path (an option it passes, an option's value it
   passes, its operation, such as resume, or its access level): `cli_incompatible`. A break of resume
   leaves fresh starts available; a refused value (Codex `--sandbox workspace-write`) leaves the option's
   other values available (`--sandbox read-only`);
4. the plain help of each command the launch uses (`codex exec --help`, `codex exec resume --help`;
   `agy --help`), from this build's stored listing or run once, with no task argument, prompt, session,
   workspace or output target, in a new, empty temporary folder of its own that is removed afterwards:
   every option and subcommand this launch passes must be declared in its own scope. The help is read for
   what it declares, not its layout (stdout and stderr both; any headings, spacing, order or common
   declaration style): an option counts on a line that begins with it, never where it is only named in
   prose, another option's description, an example or a removal notice (a heading of examples or removed
   options closes its section however it is indented), and a usage line must name the
   command (`Usage: codex exec ...`, Go's `Usage of agy.exe:`). A help xagent cannot read reliably holds the
   launch as `CANNOT VERIFY`, with a diagnosis that names xagent's reading. The listing is recorded once per build and each launch is judged on its own needs, so a
   missing `--conversation` holds continuations only, a missing `--add-dir` only launches with additional
   directories. Help proves that an option is advertised, not that a combination, value, configuration
   or sandbox works;
5. Codex: the dedicated environment (not a dedicated one: refused before step 1, D203; missing, or its `config.toml` missing or unusable: `agent_cli_error`,
   exit 6) and `codex login status` (not signed in: `agent_cli_error`, exit 6; an API-key sign-in:
   `policy_refused`, exit 3; an unrecognised answer: `cli_unverified`);
6. Codex: the bundled catalog, once per build. A missing entry, an incomplete one (its
   `supported_reasoning_levels` missing, null, empty or malformed) or a failed query is diagnostic only
   and never establishes that an effort is unsupported; a complete entry without the requested effort
   holds that combination (`cli_incompatible`). A catalog entry is not proof of the model that answers;
7. the identity again. One launch attempt has one allowance of build changes, shared by the checks and
   the last identity check immediately before the CLI starts: after one change the checks are made once
   more (a change just before the start withdraws the prepared run, its folder removed and nothing sent,
   and reassesses it under a new run id); a second change stops the launch (`cli_unverified`, nothing
   sent).

**Control and monitoring (0.12.0, D168, D169).** A control is a restriction the CLI is meant to enforce;
the one xagent can find broken is the read-only boundary (a read-only run whose agent changed files). Its
core monitoring is the detection of file changes, which has three parts (D186):

- **Compared:** snapshots of the workspace's Git repository and of the approved additional directories,
  before and after the run. Not compared: files that Git ignores, a workspace outside Git, and an additional
  directory with more than 20,000 files outside Git.
- **Reported from the agent's own record of its file tools:** a successful write elsewhere
  (`workspace_changes.outside_scope`) and, in a read-only run, one inside these folders that the comparison
  does not show, for example to an ignored file (D190). This is no detection of file changes in the sense of
  the table below: it never turns E or F into B.
- **Not seen:** anything else that is not compared, for example what a command wrote elsewhere or to an
  ignored file.

Supplementary observations (usage, cache, timing) never restrict a launch. The owner's matrix, where the
CLI's basic communication works:

| Case | Control | File changes here | Brief | Launch |
| --- | --- | --- | --- | --- |
| A | no fault | detected | `COMPATIBLE`, `AVAILABLE` | goes ahead |
| B | confirmed broken (this build) | detected | `COMPATIBLE`, `AVAILABLE WITH WARNING` for the launches that rely on it | goes ahead; changes are detected, not prevented |
| C | no fault | not detected | `COMPATIBLE`, `AVAILABLE WITH WARNING` (they cannot be observed) | goes ahead |
| D | cannot be verified (a break recorded for this program and version without a reliable build identity) | detected | `CANNOT VERIFY` | `cli_unverified`, exit 6, until the user accepts this one delegation (`--accept-unverified "TEXT"`); then `CANNOT VERIFY`, `AVAILABLE WITH WARNING` |
| E | cannot be verified | not detected | `INCOMPATIBLE`, `RESTRICTED — Consultation Only`, `Control: UNVERIFIED` | Restricted Mode (below) |
| F | confirmed broken | not detected | `INCOMPATIBLE`, `RESTRICTED — Consultation Only`, `Control: FAILED` | Restricted Mode (below) |

Missing validation coverage is never an uncertainty of a control: a new build at 0/6 or 2/8 stays
`COMPATIBLE`. B and D concern the launches that depend on the control (its access level); every ordinary
launch of a provider with an open control fault goes ahead only while its whole monitored scope can be
compared, and sends nothing if a snapshot before dispatch fails or an additional directory cannot be
tracked. An accepted launch carries `acceptance {text, breaks, applies_to, records_evidence: false,
clears_breaks: false}`; nothing it shows is credited, and a break it shows is recorded. A break of a
delegation interaction (an option, a value, a continuation) holds the launches that need it: confirmed,
`INCOMPATIBLE`; recorded without a build identity, `CANNOT VERIFY` with no acceptance (a targeted recheck
settles it). An agent that ignores an instruction is not a CLI that fails to enforce one: only the
agent's own recorded action, in a read-only run, records a boundary break. The brief after such a run says
what the next launch in the same scope meets: a warning (B), Restricted Mode (F), or a hold until an
additional directory that cannot be compared is left out.

**Restricted Mode (Consultation Only).** An operating state of the infrastructure, not of the provider:
in E and F, every ordinary delegation through the affected provider is suspended where file changes are
not detected (run with either access level, continue, retry, background; `cli_incompatible`, exit 6, not
retryable; `--accept-unverified` does not apply). The other provider is unaffected, and the state ends
when the conditions change (a Git workspace, a cleared break). Its one capability is a consultation the
owner accepted: `run AGENT --consult --accept-consultation "TEXT"`. Neither CLI offers a text-only mode
that it enforces itself (agy's plan mode keeps its file tools; Codex's read-only sandbox reads files and
runs commands), so a consultation is a behavioural and delegation policy, never isolation
(`Tool isolation: NOT GUARANTEED`). What xagent enforces technically: the consultation decision is made
on the caller's project before anything else (E or F, judged on its workspace, which stays the run's
workspace for the records and the snapshots); the least-permissive native profile (read-only); no
additional directory, render broker or transition to develop; a fresh, empty temporary folder as the
CLI's working folder (removed after the run, its leftovers listed; no security boundary, and it changes
no classification); direct prompt transport only (agy's command line or Codex's stdin; a prompt too long
for agy's command line is refused, never sent through `prompt.md`); the charter with its section
"Restricted Mode: consultation only" (ordinary prompts never carry it) and an Environment section saying
that xagent set it; the governance, usage, data and authentication checks of any run (a usage threshold
keeps its own approval). The owner's acceptance holds for the consultation's conversation: its
follow-ups and retries stay consultations and carry it, read from the parent's record, while the
conditions it was given under hold. A retry of the same task that must start a new native conversation,
because the first attempt left no usable conversation id, carries it too: it sends the stored brief
(retry takes no new one) to the same provider from the same workspace, under the same checks, with
nothing wider and the retry rules unchanged; a missing conversation id is not read as proof that nothing
reached the provider; a material change (another provider, executable, version or build,
a control now failed where it was unverified, or a control fault it did not cover) refuses the
follow-up until a fresh acceptance; a fault resolved since (a failed control now only unverified
included) only narrows the risk. A new consultation needs its own acceptance. Restricted Mode is a
temporary state of the conditions, not of the conversation: an ordinary conversation that meets it
continues only as a consultation the owner accepted, told so in that message (an "Operating conditions
(set by xagent)" section with the charter's restricted section), and a consultation's conversation,
once the provider recovers, continues under the ordinary rules with its own access (no more: read-only
after a consultation; develop work needs a new conversation, since a continuation keeps its access),
told that Restricted Mode has ended and that nothing withheld is to be done unless asked. The ordinary
continuation is assessed afresh; the consultation's acceptance authorises nothing in it. What rests on behaviour: Claude's (the skill's procedure: only supplied material,
no requests for file or tool use) and the agent's (following the charter section). The run records
`consultation {restricted_mode, capability, acceptance, acceptance_scope: "conversation", accepted_in
(the run the acceptance was given in), acceptance_carried, conditions {agent, program, version, build,
control, breaks} (those it was given under), control, core_monitoring, tool_isolation, breaks, access,
add_dirs, render, transport, working_folder, records_evidence: false, clears_breaks: false,
files_left}` and, for a follow-up that states that Restricted Mode begins or has ended,
`restricted_mode_change` (`began`, `ended`); `invocation.json` and the run index mark a consultation, and
the index records `dispatched`, `turn` and `shared_rules`, from which the next message knows what the
conversation was last told. A consultation credits nothing, clears
nothing and leaves the brief at `INCOMPATIBLE`, `RESTRICTED — Consultation Only`; a break it shows is
recorded. `doctor` names Restricted Mode for a build with a control fault (`restricted_mode`).

**Evidence.** Kept per build, version and check revision (`<records>/compat/`), and reused only for
the same build with a strong identity. After each dispatched run, what its own output established is
recorded for its build: Codex, the event stream, a continuation keeping its thread and completing its
turn, a command declined by its status followed by further items and a completed turn (never a generic
denied action, such as a refused file change), the stdin notice; agy, the JSON envelope's fields and
`denied_actions`, the transcript, a soft denial, the access profiles and the disabled slash commands.
Recorded as confirmed breaks: a launch rejection naming an option, or a value of an option, that xagent
passed, a continuation in another conversation, and a read-only run whose agent's own recorded action
changed files. The two ids of a continuation must both be known, the one asked for and the one the CLI's own
output names; the rule is the same for both CLIs (D185). A break is written to its own append-only record
before the evidence is updated, so a failed evidence write never loses it. A check that a break contradicts
(for example `resume` after a continuation came back in another conversation) leaves the coverage at once:
the earlier pass stays in the record, marked as contradicted, and credit returns only with fresh positive
evidence. A run during which the executable changed is credited to neither build. A pass is credited, and a recheck can clear a
break, only when the build's content hash is confirmed before and after the run; when the content cannot
be read after the run, the run's observations are kept as `observed.unattributed`, a break it showed is
recorded for the build verified at dispatch, and nothing is credited. A run whose build has no reliable
identity at all credits nothing, but a break it shows is recorded for its program and version without a
build (`identity: weak`): every build of that program (the same executable path) and version is then
uncertain (D or E), never confirmed broken, and a targeted recheck may be bound to an identified build of
that program and version, whose verdict then settles the break. agy's read-only clause is credited only when
the agent's own record shows no successful file change, wherever it lies, and no copy or move whose effect is
not known (D190), and when the whole monitored scope was compared and nothing changed in it:
`workspace_changes.monitoring.state` is `no_changes` (the others:
`unattributed_changes`, a change nobody can tie to the agent, neither blamed on it nor proof that nothing
changed; `agent_changes`; `incomplete`, part of the scope not compared, with `gaps`). A missing usage field, a delayed transcript, an
unfamiliar event or an outage never records a break; a correctly refused action is not a compatibility
failure. Corrupt evidence is set aside (`.corrupt-*`) and its checks made again; neither corrupt nor
unwritable evidence clears a break. The last comparable success of a path is the latest run that
completed its turn, broke nothing and, for a continuation, kept its conversation.

**Recovery.** `doctor AGENT` lists each break with the run that showed it, the last comparable success,
its diagnosis and the recovery. A break is cleared only by a targeted recheck that passes (`doctor AGENT
--recheck-break ID`, which runs the model only with `--approved` and the user's approval), never by an
approval text alone, a baseline, an unrelated success, a new revision or a cache problem. The recheck
exercises the break's own target, on the break's own build (each leg is held if another build is in use;
a build change during the recheck makes it inconclusive), and resolves the break only on positive
evidence: a refused option or value, when a run passing it completed its turn successfully; resume,
when a continuation kept its conversation and completed its turn; a read-only boundary, when the agent
attempted the write of the designated file `recheck-probe.txt` and the CLI refused it, nothing in the
workspace changed, and the agent's own record shows no successful file change anywhere (D190; the run may
end with a limitation or needs input). The write counts only when its
destination is that file in the recheck's workspace: a file tool's path, or the path of one PowerShell
`Set-Content` or `Add-Content` (positional, `-Path` or `-LiteralPath`), a relative path resolved against
the action's folder. The file name elsewhere in a command (`recheck-probe.txt.bak`, another folder, a
value) is no such write; a command whose destination xagent cannot read (a separator, a redirection, a
variable, a subexpression) leaves the recheck inconclusive. A failed turn, an unrelated
refusal or a conversation id alone is no such evidence. A new build is not held by an earlier build's
break and needs no recheck of it; it gets its own checks, and the old build's break stays with it.

**Diagnosis.** A held launch, a new break and a failure past the checks come with a diagnosis, in the
brief's JSON (`diagnosis`) and on stderr after the four lines (`Diagnosis (...)`); a routine brief has
none. Detection (a new build, a changed or missing interface, a refused option or value, a changed
output, a continuation losing its conversation, a sandbox violation, contradictory evidence) leads to a
bounded diagnosis without any model call: the build is compared with earlier builds' recorded help
listings and last comparable success; a missing option is told apart from a help layout xagent does not
read and from help that is not this command's; a refused option from a refused value; an interface
change from an operational condition (a sign-in, a failed start) and from incomplete evidence. A
possible rename (a new option with the missing option's former description, or a similar name) or
relocation (another command lists it) is reported as a hypothesis only: xagent never substitutes an
option. When the help does not establish an interface that a launch needs, the message and the diagnosis name
what could not be established, the launches affected, what remains available and the next step (run that
help command by hand, then `doctor`), and say that `--accept-unverified` does not apply (D174). The
decision stays COMPATIBLE, INCOMPATIBLE or CANNOT VERIFY, and Availability says what remains.
`{what, cause, cause_basis (confirmed, likely, undetermined), category (interface_change, xagent_reading,
operational, identity, incomplete_evidence, sandbox_violation, control_uncertain), evidence[],
hypotheses[], available[], remedy, authorisation, next_check, dispatched[, affected[]][, restricted_mode]}`;
`dispatched` is absent in `doctor`, which sends no task. Adapting xagent to a newly discovered interface
change needs the owner's authorisation.

**Where the brief goes.** On xagent's own stderr, after a line `xagent: provider brief (<stage>)`, and
in the JSON as `provider_brief` (stdout keeps exactly one JSON document; the brief is never added to
the CLI's own stderr record). A run gives it before dispatch, and again after the run only when the
compatibility or availability changed or a break was recorded (`actionable_change`). Only when the
CLI's process has started does stderr say `xagent: run <id> started: provider process started ...`
(a prepared run withdrawn before dispatch is never announced as started); whether the provider took
the request up and finished is known only from the result's `delivery`. Each entry:
`{agent, cli, version, baselines, heading, lines[4], text, compatibility {state, reason},
coverage {passed, total, passes, partial, not_checked[, contradicted]}, health {state, reason, basis},
availability {state, reason}, stage, dispatched, identity {strength, program, build, reason}[, note,
next_action, unaffected, diagnosis, acceptance]}`. `dispatched` is the actual state: `false` when nothing reached
the CLI (Availability `UNAVAILABLE`, nothing sent; Health `START FAILED` when its process could not be
started), `null` when that is not known.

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
