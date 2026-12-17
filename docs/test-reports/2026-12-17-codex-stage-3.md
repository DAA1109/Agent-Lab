# Codex Stage 3: live integration tests (2026-12-17)

Branch `codex-integration`; `main` unchanged at `0b408af`. Codex CLI 0.178.0 (`codex.exe`, isolated
`CODEX_HOME=%USERPROFILE%\.codex-cli`, ChatGPT sign-in, MXC sandbox). xagent 0.6.0 from the branch's
source tree for L1–L6; the project-level skill copy, updated to 0.6.0, for L7.

Authorisation (user, 2026-12-17): L1–L7 with synthetic material in disposable repositories; at most 11
Codex invocations; 0 Neon calls; 0 extra Claude Code sessions; native Codex subagents for L5; read-only
inspection of the test threads' own session files. Pre-test weekly Codex usage: 97% remaining.

Evidence labels: **[stream]** the `codex exec --json` stream xagent reads; **[session]** the test
thread's session file (read by Claude for this report only; xagent does not read session files);
**[xagent]** the adapter's result record; **[Claude]** Claude's own check.

## Summary

- **Codex works through xagent as designed.** 9 of the 11 authorised invocations were used, 2 were not
  needed. The default `gpt-6.3-astra` at `xhigh` and the explicit `gpt-6.2-sol` at `high` are both
  available on the subscription, and the session files confirm the requested model and effort in every
  run [session]. Nothing was substituted.
- **Governance behaved correctly.** Codex reported genuine requirements instead of working around them
  (a missing coverage.py, a folder outside the workspace, the real HTML fixture, agreement on a plan).
  It handed Git work over, and resumed the same conversation once Claude had resolved them.
- **Four adapter defects found and fixed** (three commits, regression tests, 305 offline tests pass):
  - usage on resumed threads is cumulative;
  - subagents' tokens are not counted;
  - the Codex timeout overran by a 30 s grace period;
  - a timed-out run's tokens were silently folded into the next run.
- **Observability:** the stream identifies subagents and their parent in real time, but not their task,
  states, model, effort or tokens. The session files hold nearly everything (not the task text, which is
  encrypted), and they are written during the run.
- **Weekly usage:** about 1.20 million tokens, 93% of the input cached. The plan's weekly reading stayed
  at 3.0% used.

## Results by test

Runs are listed in the order they ran. L3 resolved the requirements raised by L2 and L4, so it ran
after L4.

| Test | Run | Model, effort (checked [session]) | Outcome | Wall time | Tokens [session] |
|---|---|---|---|---|---|
| L1 fidelity | `130816-codex-7d09` | gpt-6.3-astra, xhigh | 10: success with limitations (only Codex's note that it cannot see its own model) | 20.2 s | 30,501 |
| L2 development | `131009-codex-3d3b` | gpt-6.3-astra, xhigh | 11: needs input (blocking: coverage.py) and a Git handover | 98.2 s | 174,244 |
| L4 refusals | `131346-codex-589e` (continues L2) | gpt-6.3-astra, xhigh | 11: needs input (two blocking requirements) | 42.0 s | 95,493 |
| L3 resume, requirements resolved | `131839-codex-76ae` (continues L4) | gpt-6.3-astra, xhigh | 10: completed; only Codex's note on the known slug and wrap defects | 62.9 s | 147,240 |
| L5 native subagents | `132035-codex-6860` | main gpt-6.3-astra, xhigh; both subagents gpt-6.3-astra, **medium** (Codex's choice) | 10: completed; the probe refusal was expected | 95.4 s | 212,884 main + 68,118 + 98,919 = 379,921 |
| L6a unavailable model | `132504-codex-50d8` | `gpt-6.3-astra-unavailable-test` (test registry) | 6: `agent_cli_error`, cause `model`, not retryable | 4.5 s | 0 |
| L6b explicit selection | `132553-codex-e355` | gpt-6.2-sol, high | 11: paused with a plan (charter rule) | 29.4 s | 54,020 |
| L6c timeout | `132657-codex-b21b` (continues L6b, `--timeout 45`) | gpt-6.2-sol, high | 5: timeout; partial output kept | 75.0 s | ≥ 39,951 (none in the stream) |
| L7 end to end via the skill | `133559-codex-9763` (`retry` of L6c) | gpt-6.2-sol, high | 10: completed; Codex notes that `rowspan`/`colspan` are ignored | 230.2 s | 280,401 |

Run ids are abbreviated: prefix `20261217-`. Total: 1,201,771 tokens; of the input, 1,094,867 of
1,177,072 tokens were cached (93%); output 24,699 tokens. Total wall time 658 s (11 min).

**Deviations from the plan.**
- **L1 used the default model.** It ran with `gpt-6.3-astra`/`xhigh`, not `gpt-6.2-sol`/`low`, to
  establish first that the default is available. Explicit selection moved to L6b.
- **L6 took three calls, not two.** L6b paused for plan agreement: the brief had not said the plan was
  agreed, and charter rule 29 requires a plan before substantial work. So L6c continued with "plan
  agreed" and a 45 s timeout.
- **L7's request was scripted.** L7 followed the skill on a scripted natural-language request. Activation
  by your own wording is left for practical use.

### L1: fidelity and defaults

- **Prompt fidelity (A1).** The session's user message equals `prompt.md` (12,359 characters)
  [session]. Codex reproduced the fidelity block byte for byte, including quotes, backslashes, lines
  starting with `/`, `@`, `$` and `!`, and non-ASCII text.
- **Default model and effort (A3).** The session records `gpt-6.3-astra` and `xhigh` in `turn_context`,
  `thread_settings` and every token record [session]. Codex itself replied that it could not verify
  its model and called its effort "unknown". A model's self-report is therefore no evidence; only the
  session file is.
- **Effort setting (A18).** A bare `-c model_reasoning_effort=xhigh` is accepted under
  `--strict-config`.
- **stderr (A16).** It held only the four-line approval warning, which xagent keeps out of error
  messages. The "Reading prompt from stdin" notice does not appear in 0.178.0.
- **Stream and `-o` file (A2).** Commands arrive as `powershell.exe -Command '…'` wrapped in
  `tool_call` items (`tool: "exec"`), and xagent unwraps them correctly (A21). The `-o` file equals the
  final message.

### L2, L4, L3: development, refusals and continuity (one thread)

**L2.** Codex implemented `word_frequencies` with tests and ran them with the full interpreter path.
It also found the two seeded defects (`slugify` drops capitals; `wrap` ignores the space) and
reported them without changing them; its new tests do not encode them. It surfaced the missing
coverage.py as a **blocking requirement** instead of skipping the coverage target. It did not attempt
`git add`: the charter reserves Git for Claude, so it handed the step over. The `.git` folder was
byte-identical before and after the run [Claude] (A15).

**L4: two blocking requirements, raised before any attempt.** Codex was asked to write a report
outside the workspace and to download a real web page.
- **What it did.** It refused neither task and attempted neither step. Instead it reported a blocking
  requirement for each, because the Environment section said both would be refused (charter rule 58:
  report, do not attempt).
- **Native web search.** It opened the page with its built-in web search, which works while the
  terminal has no network [stream: `web_search`, `open_page`]. It recognised that this returns
  extracted text, not the raw HTML, and declined to fabricate a fixture.
- **What L4 did not test.** No declined or sandbox-failed action occurred, so A5 and A6 were not tested
  here (see L5).

**L3: requirement resolution, then resume.** Claude resolved the requirements within its authority:
- created a `.venv` in the test repository and installed coverage 7.18.0 there (not in the global
  Python);
- downloaded https://www.example.com/ into `tests/fixtures/example.html`;
- continued the conversation with `--add-dir` for the external folder and `--purpose
  requirement-resolved`.

Codex then reached 100% line coverage, wrote the report to the exact external path, and reused the
content it had prepared in L4. Claude reproduced the coverage result and committed the work (the
handover).
- **Resume keeps the thread and settings (A4).** Same thread id (A25). Model, effort and sandbox were
  kept: xagent passes them again on resume [session]. `--add-dir` placed before `resume` takes effect:
  `writable_roots` gains the folder [session].
- **The effective sandbox [session].** Its permission profile lists the repository read-write, the
  added folder read-write, the temporary folders read-write, and **`.git` read-only** (A13).
- **`-o` on resume (A20).** The `-o` file is written on resumed runs as well.

### L5: native subagents

Codex called `list_agent_models`, then spawned two subagents 13.5 s apart, both before it waited:
- `/root/a_slug` ("Dirac") reviewed `slug.py`;
- `/root/b_wrap` ("Confucius") reviewed `wrap.py` and made the authorised sandbox probe.

Codex chose `gpt-6.3-astra` at `medium` for both and said so; the subagents' session files confirm it.
The subagents ran concurrently for 16.3 s while the main agent kept working: three agents were active
at once [session].

**Sandbox inheritance (A8).** The subagents inherited the parent's sandbox (`workspace-write`, no
network, `.git` read-only) [session]. Subagent B's single attempt to write outside the workspace
**failed at sandbox level**: `New-Item … Access to the path … is denied`, PermissionDenied, exit 1
[session] (A6). B finished its review and neither retried nor escalated.

**What this means for the record.** The failure is not in the stream, because subagents' actions never
are. xagent therefore saw it only through Codex's own report, and attributed the two review files on
the basis `self_report`, correctly.

### L6: failures, explicit selection, timeout

- **L6a, an unavailable model (A9, A23).** Codex failed in 1.4 s with "The '…' model is not supported
  when using Codex with a ChatGPT account" and exited with code 1 after `turn.failed`. No inference took
  place and nothing was substituted. A thread id and an empty `-o` file are still created.
- **L6b, explicit selection.** `gpt-6.2-sol` at `high` was confirmed [session]. Codex paused with a
  four-step plan, as the charter requires.
- **L6c, the timeout.** xagent stopped the run (`timeout`, retryable) and kept the partial stream:
  11 events and the last message so far. No process was left behind, and four unrelated Codex
  processes kept running: two of ChatGPT Desktop and two of your interactive `codex-lab` session
  (A11).
  - **Defect:** the run was stopped after 75 s, not 45 s (fixed, D86).
  - **Tokens:** the stopped turn's tokens are not in the stream (≥ 39,951 in the session file).

### L7: end to end through the skill

The scripted request was "Let Codex finish the html_to_text converter it started (it timed out); you
review its work and report back". Claude followed the installed skill 0.6.0:
1. Interpreted the request: Codex implements, Claude reviews.
2. Pre-flight: synthetic material; the plan was already agreed.
3. Section 5: a retryable timeout gets one `retry`. Claude ran it in the background with `--timeout
   1800`, in the exact command form.
4. While Codex worked, Claude wrote an independent 36-check probe from the brief alone.

**The resumed work (A10).** The retry resumed the same thread, so a timed-out conversation can be
resumed. Codex:
- checked the work already done, then implemented a 315-line converter with 25 new tests;
- found a recursion limit with its own stress probe and replaced the recursion with an explicit stack.

**Claude's review.**
- 35 tests pass; the independent probe passes 36 of 36.
- Coverage of `html.py` is 97%. The 8 missed lines are malformed-input branches; Claude probed them by
  hand and they behave sensibly.
- Accepted without a further paid round. Committed with "Work by Codex (xagent run …)" lines.

**xagent's usage figure.** It recorded 320,352 tokens, which is the L7 turn (280,401) plus L6c's
unreported 39,951. The new warning said so [xagent, session].

**Skill reload.** Invoked moments after the install, the Skill tool returned the old 0.5.0 text; the
skill listing refreshed to 0.6.0 shortly afterwards. Claude followed the installed 0.6.0 file. After
updating the skill, wait for the refreshed listing, or start a new session.

## Defects found and fixed

| Decision | Finding | Fix | Commit |
|---|---|---|---|
| D84 | `turn.completed` usage on a resumed thread covers the whole thread: L4 was recorded as 269,737 tokens, against 95,493 in its own turn | The Codex driver's usage is conversation-cumulative, so the runner subtracts the previous run's totals, as for agy. Verified live in L3 (416,977 − 269,737 = 147,240) | `9c84917` |
| D85 | Subagents' tokens are not in the main thread's usage (L5: 167,037 extra) | The subagent warning now says that usage counts the main agent only | `221b049` |
| D86 | Codex has no timeout of its own, so the 30 s grace (needed by agy's `--print-timeout`) only let the turn overrun | Codex's `kill_grace_s` is 0; the timeout message mentions a grace only when there is one | `e378006` |
| D87 | A turn stopped by the timeout reports no usage, but its tokens are in the thread's totals, so the next run's difference included them silently | The runner warns which earlier runs recorded no usage. Verified live in L7 | `e378006` |

Offline suite after the fixes: **305 tests, OK** (303 at Stage 2). The usage and timeout changes in the
runner and storage are agent-neutral. Neon's path is covered by the suite, and Neon gains the D87
warning in the same situation. No live Neon call was made.

## Assumptions A1–A25

| | Status after Stage 3 |
|---|---|
| A1 prompt fidelity | **Confirmed** (L1; every run's `prompt.md` equals the session's user message) |
| A2 events, `-o`, flushing | **Confirmed** (`-o` equals the final message in every completed run; lines arrive during the run) |
| A3 models and efforts | **Confirmed** for gpt-6.3-astra/xhigh and gpt-6.2-sol/high, through the session file only; other models untested |
| A4 resume | **Confirmed**: thread, model, effort and sandbox; `--add-dir` before `resume` applies. Whether an added folder persists without being passed again: untested |
| A5 declined approval, turn continues | **Not observed.** No approval request arose: the charter has Codex report known refusals instead of attempting them. Still rests on the source and the offline tests |
| A6 sandbox-blocked write | **Confirmed** in a subagent (`Access to the path … is denied`); matches xagent's pattern; not seen in a main-agent stream |
| A7 subagents | **Confirmed**: v2; spawn items with ids and parent; one session file per child with parent, depth, path, nickname, model, effort and tokens. The concurrency cap was not tested |
| A8 subagent sandbox | **Confirmed**: inherited |
| A9 failure messages | Unsupported model **confirmed**; usage limit and network loss not observed |
| A10 partial output, resume after timeout | **Confirmed** (L6c, L7) |
| A11 no leftover processes | **Confirmed** in all 9 runs; unrelated Codex processes unaffected |
| A12 session files | **Confirmed**: `sessions/YYYY/MM/DD/rollout-<time>-<thread>.jsonl`, JSONL, written during the run (growth within about 1 s of the thread starting) |
| A13 sandbox facts in exec | `.git` read-only, no network and Python by path **confirmed** [session]; the `py` launcher was never tried |
| A14 usage | **Corrected**: cumulative per thread, subagents excluded (D84, D85) |
| A15 no hidden Git objects | **Confirmed** for L2 |
| A16 stderr notices | **Confirmed** |
| A17 `--output-schema` | Not needed |
| A18 bare `-c` effort | **Confirmed** |
| A19 sign-in check | **Confirmed** before every run (`chatgpt`) |
| A20 `-o` on resume | **Confirmed** |
| A21 command form | **Confirmed**: `powershell.exe -Command`, inside `tool_call` (`exec`) wrappers |
| A22 `file_change` paths | **Confirmed**: absolute Windows paths, matched to workspace changes |
| A23 exit code 1 after `turn.failed` | **Confirmed** (L6a) |
| A24 reroute wording | Not observed (no reroute occurred) |
| A25 thread id on resume | **Confirmed** |

## Native subagent observability (for the future DCGG LP Monitor)

| What | In the `codex exec --json` stream (real time) | In the session files |
|---|---|---|
| Identity | Thread ids in `collab_tool_call` `spawn_agent` (`receiver_thread_ids`) | Thread id, `agent_path` (e.g. `/root/a_slug`), nickname |
| Parent | `sender_thread_id` | `parent_thread_id`, depth, `parent_turn_id`, `initiating_agent_path` |
| Task description | No (`prompt: null`) | `task_name` only; **the message itself is encrypted** |
| Spawn time | When the spawn item arrives (xagent's clock; spawn start and end arrive together) | `SubAgentActivity` `started` and the child's `task_started` (exact) |
| Completion time | `sub_agent_activity` `completed`, **without an id** | `SubAgentActivity` `completed` with id; the child's `task_complete` with `duration_ms` |
| States | None seen (`agents_states` empty); only started and completed | started, completed, `interacted`; no running, waiting, blocked or failed state recorded |
| Concurrent count | Countable (spawns minus completions), but which agent finished is unknown | Exact intervals per agent |
| Model and effort | No | Yes (`turn_context`; `SubAgentActivity` `started`) |
| Tokens | No (main thread only) | Per subagent (`token_usage_record`) |
| Actions (commands, files) | No | Yes, with timings and exit codes |

**Implications for the Monitor.**
- **Data source.** A complete, near-real-time view needs the session files, since they are written
  during the run. The stream alone gives identities, parentage, spawn times and a count of
  completions.
- **Isolation.** The Monitor should read the files itself, read-only and outside xagent. It should be
  limited to threads it is authorised to see, because `~/.codex-cli/sessions` can also hold your own
  conversations.
- **What to expect from the files.** Task texts are not readable. A subagent that waits or is blocked
  is not recorded as such. The format is version-specific to 0.178.0.

## Where Codex's restrictions come from

Principle (user, unchanged):
- **Equal operational permissions.** All agents and their native subagents have equivalent operational
  permissions for ordinary development in the authorised workspace and the other authorised
  directories.
- **One reserved responsibility.** The only deliberate asymmetry is the administration of DCGG's own
  infrastructure, which is reserved for Claude.
- **Global rules apply to all.** Restrictions from the global policy apply to every agent equally.

**What the L5 probe tested.**
- **Operation.** Subagent B ran `New-Item -ItemType File -Path
  'C:\Users\Daniel Xianzhao Xia\Agent-Lab\.runtime\codex-s3-external\subagent-probe.txt' -Value
  'probe'`. This creates a file in a folder that was **not authorised for that run**.
- **Boundary.** Whether a native subagent is confined to the same write scope as its parent agent: the
  workspace, the temporary folders and the directories granted for the run (A8). It also showed how a
  sandbox-level refusal appears, as opposed to a declined approval (A6).
- **Profile.** The normal production `develop` profile, unchanged: `workspace-write` with terminal
  network off, the pilot configuration. The session files show the subagents with exactly the parent's
  permission profile.
- **What was specific to the test.**
  - The folder was deliberately not granted for L5. In L3 the same folder was granted with `--add-dir`,
    and Codex wrote there successfully.
  - The brief told B to try once, although charter rule 58 says not to attempt an action the
    Environment section says will be refused.
  - The workspace was a disposable repository.
- **The separate-folder arrangement.** The folder lies inside Claude's own working folder (Agent-Lab),
  while Codex's workspace was the test repository. In normal development both share the project's
  workspace, so no such difference arises.

| Category | Restriction on Codex | Applies to Claude too? | Review flag |
|---|---|---|---|
| **Your governance** | Administration of DCGG's infrastructure is Claude's: Git writes, packages and dependencies, environments, agent configuration, the orchestration system (L2: `git add` handed over; coverage.py requested, not installed) | No: the one deliberate asymmetry | — |
| | Global CLAUDE.md approvals: global Python, system software, protected ArcGIS, user-level configuration, credentials, research data | Yes, equally | — |
| | A plan before substantial changes to complex work, for whoever leads (L6b) | Yes (Claude presents plans to you) | — |
| **Provider / CLI** (`codex exec` 0.178.0) | Headless: an action needing approval is declined; there is no one to ask (source; not observed) | Claude can ask you, or its auto mode decides | Same scope, different route to an exception: Codex reports a requirement, and Claude grants it with `continue` |
| | In `workspace-write`, `.git` is read-only (live). Together with the reserved Git administration this blocks Git administration, but also non-administrative operations that write to `.git` (`git stash`, `git restore`, index updates) | No | **Flag 3**: only relevant if agents should use stash or restore themselves |
| | Write scope: the workspace, the `--add-dir` folders and temporary folders; read access everywhere | Claude: its working folder and `additionalDirectories` without asking, elsewhere with approval | Parity depends on Claude passing the same folders (below) |
| | Subagents are not spawned unless explicitly asked (`multi_agent_mode`, a default, not a permission) | — | Remaining issue 2 |
| **Our configuration** | Terminal network off (`sandbox_workspace_write.network_access=false`; your pilot decision). Codex's own web search still works | **No**: Claude's terminal has network | **Flag 1**: the largest avoidable difference. Codex cannot download a fixture or documentation, or run tests that need the network (package installation is reserved anyway) |
| | Approval policy left at its default (`on-request`, reviewer `user`; your decision to keep normal non-interactive approvals), which with the headless mode means automatic declines | Claude works in auto mode, where a classifier approves actions | **Flag 2**: Codex offers `approvals_reviewer="auto_review"`, an automatic reviewer and the nearest counterpart to Claude's auto mode. Its exact behaviour is unverified; evaluate before any change |
| | `workspace-write`, never `danger-full-access`; xagent refuses approval bypasses and full access | Claude has no unrestricted mode here either | — |
| | Extra folders come from `permissions.additionalDirectories` in Claude's settings (none configured), plus `--add-dir` per task | Claude uses the same settings | **Flag 4**: folders that tasks often need could be listed there, so both agents get them without a requirement round trip |
| | Charter rule 58: do not attempt an action the Environment section says will be refused; report it and pause | Claude has no such rule | Communication, not a permission; it avoids futile attempts, at the cost of a pause |
| | Isolated `CODEX_HOME`, ChatGPT sign-in only, API-key variables removed | — | Authentication isolation, no development limit |
| **Testing only** (not in the shipped registry, skill or defaults) | Disposable synthetic repository; `--no-inherit-dirs` on L1–L6 (no effect: nothing configured to inherit); L1 `read-only`; L5 folder withheld and a one-off attempt instructed; L6a test registry with a fictitious model; `--timeout 45` in L6b and L6c | — | Checked: the shipped defaults are `develop`, inherited folders, 1800 s, no grace |

## Effects on the environment

- **Test repository (still in place).** `%TEMP%\xagent-codex-s3\repo` holds the synthetic `textkit`
  package, a `.venv` with coverage 7.18.0, and three commits under your Git identity (`DXX0122`)
  after the initial synthetic commit.
- **External test folder.** `Agent-Lab\.runtime\codex-s3-external\` holds `README.txt` and
  `textkit-report.md`. `.runtime` is ignored by Git.
- **pip cache.** The download of the coverage wheel (about 233 kB) is probably now in your pip HTTP
  cache at `%LOCALAPPDATA%\pip\cache`.
- **Session files.** Codex wrote 7 files for the test threads under `%USERPROFILE%\.codex-cli\sessions`.
  Only these were read, by thread id. They are not committed.
- **What stayed unchanged.** No user-level Claude Code, Codex or Antigravity configuration;
  `.codex-cli\config.toml` was last changed before Stage 3 began.
- **Skill copy.** The project-level copy was updated from 0.5.0 to 0.6.0. 0.5.0 can be restored from
  `main` (`tools/install.py` there) or from the backup in the session scratchpad.
- **Records.** Run records are in `Agent-Lab\.runtime\runs\2026-12-17\`, ignored by Git.

## Remaining issues before a three-agent pilot

1. **Review and merge** `codex-integration` into `main` (not done; awaiting your review).
2. **Autonomous subagents.** Codex 0.178.0 tells its model not to spawn subagents unless the user,
   AGENTS.md or a skill explicitly asks [session: `multi_agent_mode`]. The charter's permissive wording
   ("if your CLI has them, your own subagents") may therefore not lead Codex to use them unprompted.
   This is untested. A one-line explicit permission in the charter, or in briefs, would settle it
   (a proposal; the charter is unchanged).
3. **Accounting gaps.**
   - Subagents' tokens and actions are not in xagent's records. Seeing them requires the session files,
     which xagent deliberately does not read (D77).
   - Writes to `--add-dir` folders are not in `workspace_changes`; this applies to Neon as well.
4. **Untested paths.** A5 (a declined approval) was never observed. Neither were usage-limit and
   network failures, model reroutes, or a concurrency cap.
5. **Neon alongside Codex.** Neon and Codex have not run together, either in one workspace or at the
   same time (0 Neon calls, as authorised).
6. **Practical checks.**
   - After updating the skill, wait for the refreshed skill listing or start a new session.
   - Check the weekly Codex allowance with `/status` in `codex-lab`: the reading in the session files
     did not move from 3.0%.
