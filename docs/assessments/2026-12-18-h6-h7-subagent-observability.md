# H6, H7 and native subagent observability: technical feasibility assessment

2026-12-18. Investigation and design only. Agent-Lab is on `permission-parity` at `f37bd3e`, with
xagent 0.9.0 installed at project level. The harness, the Monitor prototype and the installed skill
are unchanged. No Codex or Neon model call, no separate paid Claude session, no installation, and no
configuration or sandbox change.

> **Status.** Reviewed and approved by the user (consolidated authorisation, D115), with the two-tier
> usage thresholds added (D123). Implemented in xagent 0.10.0 on branch `h7-h3-h6-maintenance`
> (unmerged): H7 in D116–D120, native subagent usage in D121–D125, the render broker in D126–D132.
> Results: [test report](../test-reports/2026-12-18-h7-h3-h6.md). The assessment below is kept as
> written.

## Evidence labels

| Label | Meaning |
|---|---|
| **[D]** | Documented by the provider (pages in section 9) |
| **[S]** | Provider code. For Codex, the public source at `rust-v0.178.0`. For agy, function and string names found in the installed `agy.exe` 1.6.0 binary, and its built-in `agy changelog` |
| **[L]** | Observed locally: pilot and test records, the authorised agy transcripts, and non-model diagnostics on Main PC (section 2) |
| **[R]** | User reports in public forums and issue trackers |
| **[U]** | Unverified: an inference or assumption that still needs a test |

## 1. Summary

| Issue | Cause | Recommendation | Needed before production deployment? |
|---|---|---|---|
| **H7.** Neon's file tool could write to a folder granted during a continuation; its terminal could not | Probably agy's terminal sandbox. It mounts writable folders from the workspace the conversation was *created* with, while the file tools check the *current* grants [L][R][S]. Not caused by our adapter, and the 1.6.0 release notes document no change | Confirm with 2 Neon calls. Candidate fix: also pass each authorised folder as a session-only `write_file` allow rule, which agy documents as mounting the folder read-write. Add detection of terminal writes that were refused without a failing exit code | **Yes**, in small form: confirm the cause, then fix it or document it in the skill |
| **H6.** Neither agent could launch headless Edge | Both CLIs run terminal commands in a Windows AppContainer inside a "process security environment". Edge's browser process cannot start there and aborts after about 60 s with an unhandled C++ exception. Reproduced today without a model [L]. Flags do not help | A **run-scoped render broker**: a small piece of infrastructure administered by Claude, which xagent starts and stops with each run. The agent and the broker exchange requests and results through a folder inside the agent's own workspace. Claude-mediated rendering (option D) stays as the fallback | No. Recommended **before the Monitor's aesthetic refinement**, which is exactly this kind of render-and-revise work |
| **Observability** | All three harnesses write machine-readable records of their native subagents. Claude Code's are the richest | Monitor v1 should read existing records without changing anything; hooks can come later. **New finding:** xagent's usage figures exclude native subagents for *both* external providers. The excluded share was 59% (Codex) and 48% (Neon) of the true threshold usage in two pilot runs | Partly: the H3 undercount should be fixed or documented |

## 2. What was examined, and side effects

**Records (read-only):**
- xagent run records for the pilot and earlier tests.
- The 15 agy conversations referenced by xagent records, for structure, commands and status only.
- The Codex session files of one pilot run (`6860`), for structure and token fields only.
- This session's own Claude Code subagent records, for structure and token fields only.

**Non-model diagnostics:**
- `agy --help`, `agy server status` and `agy changelog`, each with `AGY_CLI_DISABLE_AUTO_UPDATE=1` for that process only. `agy.exe` is unchanged, still 1.6.0 from 2026-12-17 16:43 UTC.
- Searches of function and string names in `agy.exe`.
- `icacls` listings of the pilot folders (read-only).
- `codex --help` and `codex sandbox --help`.
- Four `codex sandbox` runs. These run a command in Codex's own sandbox without any model call. Each used a probe from the session scratchpad and reported:
  - identity and folder paths
  - token type
  - localhost reachability
  - headless Edge start-up

**Research:** three native Claude research helpers covered the Claude Code documentation, the Codex 0.178.0 source, and the Antigravity documentation, forums and issues.

**Side effects:**
- Codex wrote its usual sandbox log. The new file is `%USERPROFILE%\.codex-cli\.sandbox\sandbox.2026-12-18.log`, with entries for the probe runs.
  - It also logged one launch failure: a mistyped help command tried to run a program called `windows`, and nothing ran.
- MXC removed its temporary container folder.
- Three Edge temporary profiles and the probe files are in the session scratchpad.
- A temporary listener on `127.0.0.1:47811` exited by itself after 5 minutes.
- One of my structure dumps printed two account-identifier fields from a Codex session header to my own session output. They are not reproduced anywhere.

## 3. H7: additional directory access

### 3.1 Confirmed behaviour

1. **xagent passes every authorised folder to agy with `--add-dir` on every call, continuations included** [L].
   - Initial run `c047` passed `tools` and `planning`.
   - Continuation `ac49` passed `tools`, `planning` and `review` with `--conversation`.
   - Source: each run's `invocation.json` command line.
2. **The H7 event itself** [L, transcript steps 142–147]. Conversation `4f04d76e…`, agy 1.5.32, workspace `pilot/prototype/app`; `review/` was first granted on continuation `ac49`.
   - Neon's `write_file` created `review/neon/NOTES.md`.
   - In the terminal, PowerShell `Copy-Item` to `..\review\neon` failed with `PermissionDenied … CopyFileInfoItemUnauthorizedAccessError`, but the command **exited 0**.
   - Python `shutil.copy2` failed with `PermissionError: [Errno 13]`.
3. **Neon reported the limitation itself, and the run ended with exit 11** [L]. xagent did not detect the denial on its own. Because PowerShell exited 0, exit codes alone would not have shown it.
4. **Codex behaves differently** [L][S].
   - On continuation `cdc7`, after the same grant, Codex's terminal copied PNGs into `review/astra` with exit 0.
   - Codex's MXC sandbox builds a fresh policy for every command from the current invocation. The sandbox log has one `filesystem grants read=… write=…` line per command.
5. **No record shows Neon's terminal writing into a folder passed with `--add-dir` when a conversation was created, outside `%TEMP%`** [L].
   - The Phase 2 result ("terminal write in `--add-dir` succeeded") used a folder under `%TEMP%`.
   - agy's sandbox allows writes to temporary directories regardless of `--add-dir` [D].
   - So it has never been shown that the terminal honours `--add-dir` at all.
6. **agy's documented Windows sandbox** [D sandbox.md]:
   - "Commands run in an AppContainer inside a process security environment."
   - "Workspace folders and paths allowed under `write_file` are mounted read-write."
   - "On Windows, folders outside your user profile are readable but not writable." Other files in your own profile are hidden.
   - Agent-Lab is inside the user profile, so an unmounted folder there is hidden from the terminal. That matches the observed refusal.
7. **agy governs its file tools and its terminal with different mechanisms** [S, function names in agy.exe].
   - File tools: a permission store (`PermissionGrantStore`, `matchesAllowedPath`).
   - Terminal: the `exebox` sandbox, built from `effectiveSandboxWorkspaceRoots`. It is AppContainer-based and has capability SIDs, ACL grants, a private temp root and denied home paths.
   - So the two can diverge.
8. **agy 1.6.0** [L `agy changelog`; D].
   - The release notes contain no change to how `--add-dir` folders are mounted or how a resumed conversation rebuilds its workspace.
   - 1.5.32 fixed `--add-dir` folders displacing the primary workspace, and `--add-dir` being ignored in `remote-control serve`. Neither applies here.
   - The shared CLI server introduced in 1.6.0 is off by default, and `agy server status` reports it inactive. Each xagent call therefore still runs agy as a standalone process.
9. **A leftover access-control entry.** A traverse-only entry `(S,X)` for an AppContainer capability SID (`S-1-15-3-1024-132000074-…`) is present on `Agent-Lab`, `pilot`, `pilot/prototype` and `pilot/prototype/review` [L icacls].
   - It is on no other folder checked: `app`, `tools`, `planning`, `review/neon`, `review/astra`, `.runtime`.
   - Its owner is unverified. agy's sandbox grants access through capability SIDs and ACLs [S], whereas Codex's MXC "never edits host ACLs" [S]. agy is therefore the likely origin, probably from the continuation that added `review`. Users have reported orphaned AppContainer entries left by agy [R].
   - Traverse-only, so practically harmless. Left untouched.

### 3.2 Likely causes

| Candidate (from the request) | Assessment |
|---|---|
| Antigravity CLI behaviour, continuation semantics, mounting | **Likely cause.** agy's terminal sandbox takes its read-write mounts from the workspace recorded when the conversation was created. Folders added with `--add-dir` on a `--conversation` call reach the file tools' permission layer but are not mounted for the terminal. Supported by points 2, 4, 7 and 8, and by a public report showing the same split on resume ("Only the shell tool is affected, write_file … works normally"; read-write mounts followed the original project) [R]. |
| The same, but more general | **Not excluded.** `--add-dir` folders may never be mounted for the terminal, even at creation (point 5). |
| Windows sandbox implementation | It is the mechanism (an AppContainer sees only what is mounted or granted), not the cause |
| Our adapter's invocation | **Excluded** (point 1) |
| Version-specific behaviour | No documented change from 1.5.32 to 1.6.0. Behaviour on 1.6.0 has not been observed yet |

### 3.3 Unverified

- Which of the two causes holds, and whether 1.6.0 behaves the same way.
- Whether a session-only `write_file(<folder>)` allow rule, passed with `--settings`, mounts the folder read-write on a **resumed** conversation. The documentation says such paths are mounted read-write but does not say when the mounts are built.
- Whether files the host writes while a command is running become visible inside agy's sandbox. This also matters for H6.

### 3.4 Available solutions

| Solution | Keeps the sandbox | Parity | Remarks |
|---|---|---|---|
| a. Give Neon every task folder when the conversation is created | Yes | Partial | Helps only if the first cause holds. Cannot anticipate folders granted later |
| **b. Pass every authorised folder as a session-only `write_file(<folder>)` allow rule in `--settings`, alongside `--add-dir`, on every Neon call** | Yes | Full, if it works | Documented mechanism. The rule is never saved, and its scope equals the `--add-dir` grant. A small adapter change; needs the test in 3.6 |
| c. Start a new conversation when a folder is granted later | Yes | Full | Loses the agent's native context and costs a full re-read |
| d. Neon uses its file tools for writes in later-granted folders | Yes | Partial | Already works, but not for scripts or binary copies |
| e. Claude performs the terminal step | Yes | Low | Today's fallback |
| f. Make the common parent folder the workspace | Yes | Full | Widens writing beyond what was authorised. **Not recommended** |
| g. Run Neon without `--sandbox`, or use `BypassSandbox` | **No** | — | **Rejected** |

Independently of the fix, xagent should **detect terminal writes that were refused without a failing exit code**. It could scan command output in the transcript (agy) and the event stream (Codex) for access-denied patterns, and record them as `permission` limitations with basis `transcript`.

### 3.5 Recommendation

1. Confirm the cause with the plan in 3.6.
2. If (b) works on resume, xagent passes the session-only rules for all authorised folders on every Neon call, and `neon.md` records this.
3. Add the detection of refused writes described above.
4. If (b) does not work, document a provider limitation. The skill would then tell Claude to give Neon every task folder at the start; for later grants, to use file tools or a new conversation; and to say so in the brief.

### 3.6 Implementation and validation plan

Fixture: `.runtime/h7-fixture/{ws,a,b,c}`, which is git-ignored, disposable and holds synthetic files only.

| Call | Purpose |
|---|---|
| N1, `run` (new conversation, workspace `ws`, `--add-dir a`) | Terminal writes (PowerShell and Python) to `ws` and `a`; file-tool write to `a`; list `b`, which is not granted. Distinguishes the two causes |
| N2, `continue` (`--add-dir a b`) | Terminal and file-tool writes to `b`. Reproduces H7 on 1.6.0 |
| N3, `continue` after the adapter change (`--add-dir a b c` plus `write_file` rules) | Terminal write to `c`. Tests fix (b) on resume |

Estimate: 3 Neon calls of about 2 minutes each, with small context (about 20k–60k threshold tokens each). No Codex call is needed. N1 and N2 also give the first live check of xagent on agy 1.6.0.

## 4. H6: independent browser rendering

### 4.1 Confirmed behaviour

**Neon** (run `c047`, agy 1.5.32) [L].
- `tools/capture.py` failed when it launched Edge.
- Edge exited with code `0xE06D7363`.
- Error: `edge_hijacking_prevention_utils_win.cc:277 Failed to get user path: 8` (and `: 117`).

**Codex** (run `0bb9`, Codex 0.178.0, MXC sandbox, network on) [L].
- Edge started and logged `OnSecondaryTileManagerDisconnected` and `Failed to retrieve pinned sites`.
- About 55–64 s later it logged `crash server failed to launch` and exited `0xE06D7363`. The sandbox log shows `wait_ms=64748`.

**The profile folder is not the cause.** The pilot's Edge helper already gave Edge a fresh `--user-data-dir` in a temporary folder.

**Reproduced today without a model, using `codex sandbox` (MXC)** [L]:

| Property | Unsandboxed (Claude) | Inside Codex's MXC sandbox |
|---|---|---|
| Token | Normal | **AppContainer**, running as the same Windows user |
| `LOCALAPPDATA`, `TEMP` | The user's own | Redirected to `…\AppData\Local\Packages\sandbox.{…}\AC` and its `Temp` subfolder |
| Localhost connection | Connected | Blocked with network off; **connected** with a network-enabled profile |
| Headless Edge (pilot flags, trivial page) | **Rendered in 0.5 s** | **Failed after 63 s, exit `0xE06D7363`**: crashpad pipe ended, pinned sites, USB access denied |
| Same with network on, `--headless=old`, crash reporter off | — | **Failed in the same way** (63.4 s) |

**Both agents can already inspect images themselves; only producing the image is missing.**
- Neon's `read_file` on a PNG returned the image to the model: pilot steps 76–91, where the result step carries `media` [L].
- Codex used `view_image` 136 times in four pilot runs [L]. It reads any path the sandbox can read and resizes images to at most 2048 px [S].
- Claude renders without a sandbox.

### 4.2 Likely cause

Both CLIs run terminal commands in an AppContainer inside a Windows process security environment: agy as documented [D], Codex through MXC [S][L].

Edge's browser process relies on Windows integration tied to the user, which an AppContainer denies:
- shell tiles and pinned sites
- Edge's hijacking-prevention profile checks
- the crash-reporter (crashpad) pipe
- device access

One of these ends in an unhandled C++ exception after a roughly 60 s wait. The first error message differs between the two CLIs because their containers differ; agy also hides the user profile [D]. The exact failing call is not identified [U]. Chromium's own sandbox, nested inside an AppContainer, may be a further obstacle [U].

**Correction to one research input.** The Codex source review attributed the failure to Codex's "elevated" sandbox, which uses separate Windows accounts. That does not apply here: the isolated Codex is set to `[windows] sandbox = "mxc"`, and the log shows `selection: mxc` for every run [L].

### 4.3 Unverified

- Whether a different Chromium build, such as the headless shell, would start inside these containers. Testing it requires an installation.
- `--no-sandbox` was deliberately not tested, because it switches off Chromium's own protection.
- For agy:
  - whether its terminal can reach a localhost port on the host
  - whether host-written files appear inside the sandbox during a command
  - whether its MCP servers run outside the sandbox

### 4.4 Options A–D

| | A. Browser inside each sandbox | B. Native harness browser features | C. Shared render broker (4.5) | D. Claude-mediated (today) |
|---|---|---|---|---|
| Feasible now | **No**: Edge fails in both containers, and flags do not help | Codex CLI: no built-in browser; those features are desktop-app gates [S]. agy `/browser`: drives the user's **real Chrome profile** through a Chrome DevTools MCP server; needs Node, Chrome 144+ and a manual "Allow" within 60 s; not headless or print-mode [D] | Yes | Yes |
| Autonomy | — | Low (manual approval) | **Full edit, render, inspect and revise loop within the agent's turn** | None: each render ends the agent's turn |
| Security | Would need Chromium's sandbox off or another browser build | Real sign-ins and cookies (agy). A third-party browser MCP such as Playwright would run outside the sandbox as the user [S Codex; R agy], with arbitrary navigation, `file://` reads and network: far broader than rendering | Narrow fixed interface; Chromium's sandbox stays on; no network | Same exposure as C (Claude already renders agents' pages under the user's account) |
| Reliability and maintenance | Fragile across browser updates | Provider-specific and changing | One small component, owned by Claude | Reliable |
| Cost per render cycle | — | — | No model tokens; one browser start (0.5 s measured) | **A full conversation resume.** The pilot's requirement-resolution continuations re-read 1.70M cached tokens (Codex `cdc7`) and 1.96M (Neon `9c2b`), plus minutes of latency |
| Portability | — | — | Windows and Edge (present on every Windows 11 machine); the browser path is configurable | — |
| Verdict | Not now | Not recommended | **Recommended** | Fallback |

### 4.5 Option C assessed on its own merits

**What the evidence settles**

- **A script run from inside the sandbox inherits the sandbox.** `capture.py` is exactly such a script, and it failed in both. Rendering must happen in a process started *outside* the agents' sandboxes.
- **How requests can cross the boundary:**

  | Channel | Codex (MXC) | Neon (agy) | Assessment |
  |---|---|---|---|
  | Localhost TCP or HTTP | Only with a network-enabled profile (verified) | Undocumented. AppContainers block localhost by default [D Microsoft], and agy's docs list "commands that connect to servers running outside the sandbox" among those that may need to leave it [D] | Do not rely on it |
  | Named pipes | Need an access entry for the container's identity | Same | Provider-specific and fragile |
  | **A request folder ("spool") inside the workspace** | Writable already | Writable already | **Works identically for both, with no new network or IPC permission** |
  | MCP tool server | Local MCP servers start without a sandbox [S]; per-server approval mode | Undocumented whether sandboxed [U]. MCP tools default to Ask; auto mode approves only read-only tools [D] | Workable later. Couples us to each provider's MCP configuration and approval rules, and revisits the Phase 1 decision to defer MCP |
  | Codex exec-policy `allow` rule; agy `unsandboxed` rule or `BypassSandbox` | Runs the command **entirely outside the sandbox** with unconstrained arguments; the agent could edit the script before it runs [S] | `unsandboxed` rules work only for business accounts. `BypassSandbox` has open reports of running without a prompt in print mode [R] | **Rejected**: weakens the sandbox and differs per agent |

- **An always-running service is not justified.** It adds autostart, an idle footprint and a standing local attack surface, and it still has to be started outside every sandbox.
- **A service that stops when idle has the same problem:** something outside the sandbox must start it, and the agent cannot. xagent already brackets every external-agent run, so the broker can **start and stop with the run**. That needs no daemon, no idle timer and no autostart configuration.
- **Reusing one browser across renders is not justified now.** A cold start took 0.5 s. Monitor renders take most of their time in the page's own animation budget. A fresh browser and profile per request gives isolation and determinism, and makes crash recovery trivial.
- **Tokens.**
  - Rendering itself consumes no model tokens.
  - Inspection costs the agent's own image tokens. Images are capped at 2048 px for Codex [S] and 2000 px for agy [D changelog].
  - Autonomy may increase the number of iterations. Each iteration is still far cheaper than a conversation resume. Briefs should ask for contact sheets and modest resolutions.

**Verdict on the proposed design**
- The objective is sound and achievable:
  - agents complete the loop themselves, with no Claude intervention and no AI intermediary
  - Claude owns the infrastructure
  - all agents use it equally
- A standalone script on its own **cannot** work; the pilot and today's reproduction show this.
- An always-running service, or a localhost HTTP service, would be **inferior** here. Both depend on network permissions that differ between sandboxes, add a standing service, and widen the local attack surface, with no benefit for this workload.
- The recommended variant is small: about 300–400 lines plus tests, reusing the pilot's Edge helper. It would become over-engineering only if extended into a persistent multi-project service or a general browser-automation API.

**Recommended architecture**

1. **Render core** (Python, standard library only). It renders a local HTML page with headless Edge, given a viewport, query parameters and a time budget. It returns a PNG and a JSON result containing console errors, timing and Edge's exit code. It uses:
   - a fresh temporary profile, deleted afterwards
   - Chromium's sandbox, left on
   - no extensions
   - blocked network
   - a hard timeout that kills the whole process tree
2. **`dcgg-render` client.** xagent copies it into the run's spool folder, so every sandbox can read it. The client:
   - validates its arguments
   - writes the request atomically
   - waits for the result and prints a JSON summary
   - when run without a sandbox (Claude), calls the render core directly
   - inside a sandbox with no broker, fails within seconds instead of after a 60 s browser hang. It recognises the sandbox from the AppContainer token, which the probe showed is detectable.
3. **Broker.** xagent starts it before the agent CLI when a run asks for rendering (a flag or a registry setting), and stops it when the run ends. The broker:
   - checks the run's spool folder about every 250 ms
   - processes one request at a time
   - writes results atomically
   - maintains a heartbeat file that lets the client detect a missing broker

Illustrative call, from any agent:

```
py -3.13 -I .dcgg-render/<run>/dcgg_render.py --page DCGG-LP.html --query "t=3.5&theme=night" \
   --size 720x884 --wait-ms 4000 --out .preview/neon/night-3.5.png
```

Project meaning such as time or theme travels only as query parameters; the broker knows nothing about the Monitor.

- **Scope:**
  - the page must resolve inside the run's workspace or authorised folders, using real paths and rejecting junction or symlink escapes
  - outputs go only into the workspace
  - viewport, frame count, time and size are limited
  - no URLs, commands or free-form browser flags are accepted
- **Exposure compared with today:** unchanged in kind. Claude already renders agents' pages in Edge under the user's account. The broker automates this and hardens it uniformly.
- **Governance:**
  - the broker, client and lifecycle are DCGG infrastructure, maintained by Claude
  - use is equal for all agents
  - each request records the run and agent
  - the spool is git-ignored and excluded from H5 change attribution
- **Concurrency, cleanup and recovery:**
  - one broker and one spool per run, so concurrent agents do not interfere
  - an Edge crash produces an error result and the broker continues
  - if the broker dies, the client fails fast
  - xagent clears the spool's requests when the run ends
- **Reuse:**
  - static web pages
  - UI states selected by query parameters
  - visual regression, together with the pilot's `pixel_regression.py`
  - browser games with deterministic time
  - Scripted interaction (clicks, input sequences) is out of scope for v1. If it is needed later, it should come as a controlled extension of the same broker, not as a general browser given to agents.
- **Kept in view:** the same render core could later be exposed as an MCP tool that returns the image directly. Defer this unless the spool approach proves awkward for the agents.

### 4.6 Implementation and validation

- **Offline tests:**
  - request validation: path escapes, junctions, limits
  - the spool protocol and atomicity
  - the render core without a sandbox
- **Offline test of the Codex path:** the client inside MXC, run through `codex sandbox` as today, with no model call.
- **Live:** one Neon smoke call. It checks that the spool is visible inside agy's sandbox, that the client runs, and that the image is inspected. A Codex call is optional. Alternatively, both checks can be folded into the first Monitor refinement task, as you have preferred before.

## 5. Native subagent observability (preliminary)

### 5.1 Claude Code (2.1.348)

- **Hooks** [D]:
  - `SubagentStart` sends `agent_id` and `agent_type`.
  - `SubagentStop` sends `agent_id`, `agent_type`, `agent_transcript_path` and `last_assistant_message`; it can also block.
  - Inside a subagent, `PreToolUse` and `PostToolUse` carry `agent_id` and `agent_type`.
  - No hook input carries a parent ID.
  - Async hooks observe without blocking.
- **`SubagentHandback` is a tool, not a hook event** [D]. Available in auto mode, it delivers a subagent's final report. It appears in transcripts as a tool call [L].
- **Transcripts.** Each subagent has `~/.claude/projects/<project>/<session>/subagents/agent-<id>.jsonl` and `.meta.json` [D][L].
  - The meta file holds `agentType`, `description` (the task), `toolUseId` (the parent's Agent call, i.e. the parent link), `spawnDepth`, `model` and `finished` [L].
  - Records carry `agentId`, `isSidechain`, per-request `usage` (input, cache creation, cache read, output), `model`, `effort` and `querySource` such as `agent:builtin:Explore` [L].
  - The format is internal and may change [D].
- **The main transcript's Agent results** carry `agentId`, `status`, `resolvedModel`, `totalDurationMs`, `totalTokens` and `usage`. Background launches carry `agentId`, `isAsync`, `outputFile` and `description` [L, undocumented].
- **Resume** goes through SendMessage, and the agent ID stays the same. No resume event is documented [D].
- **States:** `async_launched` and `completed`, completion notifications, and `/tasks`. There is no state field [D].
- **Internal helpers versus subagents** [L].
  - The `WebFetch` tool is an internal helper. One subagent made 30 WebFetch calls, and none produced a transcript of its own; the helper's summarisation usage is not in the local records.
  - The `web-fetch` agent *type* is an ordinary subagent with its own transcript (Haiku).
  - OpenTelemetry separates sources with `query_source` [D]. It would need environment configuration, which has not been done.

### 5.2 Codex CLI (0.178.0)

- **`exec --json`:** `collab_tool_call` items (`spawn_agent`, `wait`, …) carry `sender_thread_id`, `receiver_thread_ids`, `status` and `agents_states` [S][L].
  - `prompt` is null.
  - Model and effort are dropped.
  - The subagents' own commands and tokens never reach the stream.
- **Session files:** one per thread under `CODEX_HOME/sessions`, compressed to `.zst` later [S][L].
  - The child's header has `parent_thread_id`, `thread_source: subagent`, a nickname (e.g. "Dirac"), `depth` and `agent_path`.
  - `turn_context` gives model and effort. In the pilot, the child ran at effort **medium** under an xhigh parent [L].
  - Token totals are cumulative per thread.
  - `state_5.sqlite` also records spawn edges [S, not read].
  - Task text is encrypted at rest only in multi-agent v2, which is off by default [S].
- **Hooks:** `SubagentStart` and `SubagentStop` (with `agent_id` = thread ID, model and transcript paths), plus Pre/PostToolUse with `agent_id` [S]. Hooks must be trusted and run without a sandbox.
- **OpenTelemetry:** export exists; batched, close to real time [S].

### 5.3 Antigravity CLI (1.6.0)

- **`invoke_subagent`** takes `Model`, `Prompt`, `Role` and `TypeName`.
  - The parent transcript records "Created the following subagent: conversationId …".
  - The child has its own transcript with per-step model and tokens.
  - Results return as messages that carry the sender ID [L].
- **Hooks** [D]:
  - Events: `SessionStart`, `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation` and `Stop`. There are **no subagent events and no token counts**.
  - Fields include `conversationId` and `rootConversationId`, which subagents also carry.
- **`--output-format stream-json`** (real time): `step_update` carries `subagent_info` (type, role, conversation ID, log URI) and usage. Statuses include `WAITING` [D]. xagent currently uses `json`, which is final only.
- **No OpenTelemetry export for the CLI** [D].

### 5.4 Comparison

| Attribute | Claude Code | Codex | Antigravity |
|---|---|---|---|
| Unique subagent ID | `agentId` | thread ID | conversation ID |
| Parent–child link | meta `toolUseId`; OTel `parent_agent_id` | `parent_thread_id`; spawn edges | "Created subagent" step; `rootConversationId` in hooks |
| Start and completion | Hooks; Agent result; notification | Hooks; `collab_tool_call` | Transcript steps; stream-json |
| Resume | SendMessage (same ID); no event | `wait`/resume items (resume reported as `wait`) | Messages to an existing subagent |
| Running, waiting, blocked | Launch and completion only | `agents_states` (pending, running, interrupted, completed, errored, shutdown) | Headless `WAITING`; `/agents` in the terminal UI only |
| Task description | meta `description` | Plaintext in v1; encrypted in v2 | `Prompt` and `Role` arguments |
| Model and effort | meta and records | Child `turn_context` | Per step (model) |
| Token usage | Per request in subagent records | Per thread, cumulative | Per step in the child transcript |
| Tool activity | Hooks; records | Child session file (not in the exec stream) | Child transcript; hooks |
| Timing | Real time (hooks, OTel) and retrospective | Real time (hooks, OTel) and retrospective | Real time (stream-json, hooks without subagent events) and retrospective |

### 5.5 Double counting, and a gap in xagent

**Measured undercount** [L], using our threshold measure (uncached input plus output):

| | Recorded by xagent | Native subagents, not recorded | Missing share of the true total |
|---|---|---|---|
| Codex run `6860` | 13,593 | 19,767 | **59%** |
| Neon conversation `cc299da5` | 56,889 | 53,083 | **48%** |

- agy's own JSON usage excludes `invoke_subagent` children; it matched the parent's transcript exactly.
- The documentation says headless totals include `run_workflow` workers [D], which are a different mechanism.

**Rules for a correct total:**
- **Claude Code:**
  - Count each API request once. One response is written as several records (thinking, text, tool call), each repeating the same usage: one subagent had 27 records for 8 requests [L].
  - The completion notice's `subagent_tokens` is the size of the subagent's **final request** (131,104 matched exactly), not its consumption [L]. Never add it to totals.
- **Codex:** add the per-thread totals of the child session files to the parent's total. Do not treat the exec stream's usage as including children.
- **Antigravity:** add the child transcripts to the parent, deduplicated by conversation ID.
- **Across harnesses:** keep providers separate. Their tokenisers and allowances differ.

### 5.6 Implications for the Monitor

- Reading existing records covers all three providers, retrospectively and close to real time, without any configuration change. Hooks would add push events for Claude and Codex, but they are configuration changes and run code outside the sandbox; agy has no subagent hook events.
- The record formats are internal. Each provider needs its own parser, checked against the CLI version; this ties into the planned CLI version-compatibility work.
- The Monitor should read structure and metrics by default, not content.
- xagent can close the H3 gap by reading child records after each run, read-only, with no hooks or collectors.

## 6. Where each restriction comes from

| Restriction | Your governance | Provider or CLI | Our configuration | Testing only |
|---|---|---|---|---|
| H7: Neon's terminal cannot write to folders granted on continuation | — | Likely (agy's mounts) | Correct grants. **Avoidable if fix (b) works: flagged** | — |
| H6: no browser inside the agents' sandboxes | — | Yes (AppContainer) | We keep both sandboxes, correctly. Claude runs unsandboxed and can render, so it holds a capability the others lack. **Avoidable with the broker: flagged** | — |
| Codex localhost access | — | MXC allows it only with network enabled | The pilot ran with network on | `codex sandbox` probes used a separate profile |
| agy `BypassSandbox` | — | A provider feature with open security reports | Not used in any of our 91 Neon terminal commands. A PreToolUse hook denying it would be a configuration change | — |

## 7. Before production deployment

**Needs resolution**
- H7: confirm the cause, then fix it with (b) or document it in the skill and `neon.md`.
- The H3 subagent undercount: correct the accounting or document the gap.
- agy `BypassSandbox`: decide whether to document it or block it with a hook (a configuration change).

**Can remain documented limitations**
- H6, because option D works. The broker is still recommended before the Monitor's aesthetic refinement.
- Monitor observability: the Monitor is not built yet.
- The traverse-only leftover access entry.

## 8. Decisions requested

1. **H7.** Implement fix (b) and detection of refused writes on a branch, then run N1–N3 (3 Neon calls)? Or N1–N2 first, then decide?
2. **H6.** Implement the run-scoped render broker before the Monitor's aesthetic refinement? Validate it in the first refinement task, with an optional single Neon smoke call?
3. **H3 follow-up.** Add read-only aggregation of native subagent usage to xagent's accounting?
4. **agy `BypassSandbox`.** Document it only, or block it with a PreToolUse hook (a configuration change)?
5. **Leftover access entry.** Leave it (recommended)? Removing it would mean changing access lists on your folders.

## 9. Sources

- Claude Code: `code.claude.com/docs/en/` pages `hooks`, `sub-agents`, `agent-sdk/subagents`, `monitoring-usage`, `sessions`, `costs`, `headless`, `tools-reference` and `statusline`.
- Codex: the public source at `rust-v0.178.0`. Main files:
  - `mxc-sandbox/README.md`
  - `exec/src/exec_events.rs`
  - `exec/src/event_processor_with_jsonl_output.rs`
  - `core/src/exec_policy.rs`
  - `core/src/tools/handlers/view_image*.rs`
  - `protocol/src/protocol.rs`
  - `hooks/`
  - `otel/`
- Antigravity:
  - `antigravity.google/docs/` pages `sandbox`, `permissions`, `settings`, `cli/reference`, `cli/headless`, `hooks`, `subagents`, `browser`, `cli/mcp`
  - the CHANGELOG in `github.com/google-antigravity/antigravity-cli` and `agy changelog` (1.6.0)
  - issues #36 and #2072
  - forum threads "Sandbox mount failures" (190095), the isolated desktop (197776) and orphaned AppContainer IDs (172028)
- Microsoft: AppContainer implementation and loopback isolation (`learn.microsoft.com`).
