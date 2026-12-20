# Neon: Gemini 4 Neon through the Antigravity CLI (agy)

Provider: Google. Driver: `agy`. Validated CLI version: 1.5.32 (agy updates itself; the adapter warns
when the version differs and lists the targeted checks to repeat). Evidence labels: **observed** in
live tests, **documented** by agy, **assumed** (not verified).

## Models and access

- Models: `gemini-4-neon-low`, `-medium`, `-high` (default), `-xhigh`. Use `high` unless the user asks
  otherwise; `low` for quick, simple consultations.
- `develop` (default): agy's auto mode with its terminal sandbox and `--disable-slash-commands`. File
  tools and terminal commands work in the workspace and the `--add-dir` directories (observed).
- **Directories granted on a continuation (H7, 0.10.0).** When a conversation is resumed, agy's sandboxed
  terminal can write only to the directories the conversation started with: a directory added with
  `continue --add-dir` is readable but not writable for it, while the file tools write to it (observed
  on agy 1.5.32 in the pilot and on 1.6.0 in the H7 tests N1/N2). On every continuation of a `develop`
  run the adapter therefore adds session-only `write_file(<directory>)` allow rules for exactly the
  workspace and the run's additional directories, which agy mounts read-write (agy documentation);
  with them the resumed terminal wrote to the previously failing and to a newly granted directory, and
  a never-granted directory stayed refused (observed, N3, agy 1.6.0). The rules are in the run's
  `invocation.json`; never for a parent directory, never in the `read-only` profile, never saved.
- Both profiles add the session-only setting `--settings {"permissions":{"allow":["read_url(*)"]}}`
  (network parity, 0.7.0). It lets Neon read web pages without an approval it cannot get headless,
  and agy also applies it to the terminal sandbox's outbound network (agy documentation). agy
  accepts the setting (checked without a model call); its effect is still to be confirmed live.
  The setting is never saved; `~/.gemini` is not changed. An access profile may pass only
  permission rules there, and as allow rules only `read_url(...)`: the adapter refuses anything
  that could weaken the sandbox or the approvals (`toolPermission`, `enableTerminalSandbox`,
  `command(...)` or `unsandboxed(...)` allow rules).
- `read-only`: agy's plan mode. No file changes (observed). **Every terminal command is refused**, even a
  read-only listing, and the refusal ends the turn (observed, P3-L2). Neon is told to use its file
  tools; if a command really is needed, run it yourself and pass on the result.
- Each run is one turn; conversations continue with `continue` (observed). Usage is reported for the
  whole conversation; the adapter computes each run's own share (observed).
- **Which conversation a run belongs to** comes from that agy process's own JSON envelope on its
  stdout, which agy also writes at its own print timeout (observed: both timed-out runs of DCGG-Monitor
  Phase 2B). Transcripts are then read by conversation id. The adapter never reads agy's
  per-invocation logs (`log/*.log`, `cli.log`). Two agy processes started in the same second share one
  such log and overwrite parts of each other's lines (observed twice in DCGG-Monitor Phase 2B); the
  four runs concerned each recorded their own conversation (Phase 3A).
- Threshold tokens (`token_accounting`, 0.9.0): `input_tokens` already excludes `cache_read_tokens`, so
  nothing is subtracted; `thinking_tokens` is taken to be part of `output_tokens` (agy documents
  neither; observed in 47 usage objects of 1.5.30–1.5.32: `total_tokens = input + output`, cache reads
  up to 45 times the input, thinking never above output). The result equals agy's `total_tokens`.
  Unvalidated for agy 1.6.0.
- Cache diagnostics (`cache_diagnostics`, 0.11.0): read-only from the conversation's transcript. Each
  request step carries `input_tokens` (uncached), `cache_read_tokens` and `output_tokens`, zero written
  as 0 (all 501 requests of the 20 conversations then recorded, 1.5.30–1.6.1); the reader also takes
  each step's time and model, the names of the previous request's tool calls, and the number of
  image `media` items (`mime_type` `image/*`; keys `mime_type` and `uri`) and user messages since then;
  never content, thinking or tool arguments. agy records no compaction. Within a run, 9 of 463 requests
  were low-cache; at run starts after a pause of a minute or more, 9 of 18 (all severely), so the
  diagnostics report a run's first request apart (`run_start`, D146).
- Images reach the model at most 2000 pixels a side (agy changelog; confirmed on the recorded
  transcripts: no media item over 2000, 29 at exactly 2000, from renders up to 3132 wide); large PNGs
  may be sent as JPEG. A 3840 x 2160 render reaches Neon at about 2000 x 1125: for detail, an element
  capture (D147). In Round 4 (1.6.1), three requests late in a long conversation had 0–14% of
  their input cached and made 1,192,368 of the turn's 1,300,392 uncached tokens; the cause is
  unverified (docs/assessments/2026-12-19-round4-task-status-and-cache.md).
- Cost: every first prompt carries about 11,000 tokens of agy's own instructions, plus the charter
  (about 2,500 tokens). Even trivial runs take 7–30 s (observed).

## Provider limits, and how to compensate

These are limits of agy, not rules of the user. The Environment section of every first prompt tells
Neon about them.

| Limit | Compensate by |
|---|---|
| Headless, an action that needs approval is refused automatically and **ends the turn** with exit 0, status SUCCESS and an empty reply (observed). The adapter reports a blocking requirement (`section: "agent CLI"`, `denied_actions`) | Fix the cause (usually: grant the directory with `continue --add-dir`, or do the step yourself), then `continue --purpose permission-resolved` |
| Without a `read_url` allow rule the terminal sandbox has no network (observed in Phase 2). The shipped profiles allow every domain (0.7.0), which agy documents as opening the sandbox's outbound network; to be confirmed live | If a network command still fails, Neon reports a requirement: fetch what is needed yourself and say where it is. Package installs remain yours (infrastructure) |
| The sandbox blocks Git writes (observed) | Git is yours anyway: Neon hands commits over |
| The sandbox cannot read other files in the user profile; the `py` launcher finds no Python there (observed) | The Environment section names interpreters by full path; project `.venv` interpreters work |
| File tools can read any file the user can read, without asking (observed) | Data governance rests on the charter and on what you expose: apply the data rule before delegating |
| Overwriting a file outside the workspace and added directories is refused; creating new files elsewhere is allowed (observed) | Grant the directory if Neon should work there |
| Slash commands written at the start of a line are expanded where expansion is on (observed: a `/plan` line mid-brief injected plan-mode instructions, P3-L1); agy's own skills are expanded too (documented in `agy --help`, not observed). `develop` turns expansion off; `read-only` cannot (plan mode needs it) | In read-only briefs, avoid lines that start with `/` (the adapter warns) |
| `--dangerously-skip-permissions` would remove these checks | Never used (the adapter refuses it): Claude keeps its own permission checks too |
| A shell command exits 0 although a step was refused: PowerShell runs on after a failed `Set-Content` or `Copy-Item` (observed: pilot run ac49; H7 N1, N2) | The adapter reads each command's output for the structural form of a refused write (an error record, a traceback, a shell's own error line) and reports it as a `permission` limitation with basis `command_output`; read-only commands are not read. Neon is told to check that files it writes from the terminal exist |
| agy's `run_command` can ask to run **outside the terminal sandbox** (`BypassSandbox`); in auto mode agy decides such requests itself, safe ones without asking (documented), and public reports describe such commands running unprompted in print mode (agy issues #36, #2072, #1964; unresolved; not observed here). No session-only setting blocks it for a consumer account: `unsandboxed(...)` rules are business and enterprise only, `command(...)` rules cannot tell sandboxed from unsandboxed runs, `--settings` cannot carry hooks, and user and workspace hooks fail open (documented). agy does not record where a command actually ran | The charter forbids circumventing the sandbox (all agents); the Environment section says so for `BypassSandbox`. The adapter reports every request with its outcome from the transcript (`transcript.sandbox`: executed, denied, started, unknown), a warning and a `sandbox_bypass` limitation unless it was denied. A command without the request is reported as meant for the sandbox, not as confirmed sandboxed. None of the 99 recorded `run_command` calls asked for it (the 15 conversations of earlier xagent runs and the H7 test conversation) |
| The terminal sandbox cannot start a browser: Edge's browser process aborts after about 60 s with an unhandled exception, whatever the flags (reproduced without a model, H6 assessment) | Run with `--render` (0.10.0): a render broker outside the sandbox renders on Neon's request. What it relies on was observed in the H7 runs: variables set in xagent's environment reach sandboxed commands, and a sandboxed Python process reads a file the host writes into the workspace while it waits (0.21 s). A complete render requested by Neon in a model run has not been observed yet |
| agy adds a traverse-only permission entry for its sandbox capability (`S-1-15-3-1024-132000074-…`) to folders on the way to the directories it mounts, and to a directory granted on a continuation; the entries stay after the run (observed, H7) | Leave them: they grant traverse (`S,X`) only, no read or write. They explain the entries on Agent-Lab, `pilot`, `prototype` and `review` |

## Subagents

Neon has native subagents and uses them headless (observed, P3-L2b: tool `invoke_subagent`, type
`research`, two run in parallel in plan mode; their results come back as system messages in its
transcript). Tell Neon in the brief when it may organise subagents. The charter asks it to report their
work and changes as its own. Each subagent works in a conversation of its own (the `invoke_subagent`
result names its `conversationId`; the result comes back at once and the subagent works asynchronously,
reporting back by message), whose steps are not in Neon's transcript. For change attribution xagent does
not read them: a run with subagents has an incomplete record, a change without evidence is "unknown",
not "unattributed", and Neon's report (class `possible`) is the only trace of a subagent's edits.

Subagent usage (`token_accounting.subagents`, 0.10.0) is read after each run from the children's own
transcripts, read-only: the `conversationId` of each `invoke_subagent` result tied to its call, checked
against the child's first message (`sender=` the parent's conversation id), then followed to nested
children. A child's usage is the sum of its requests' `input_tokens`, `cache_read_tokens` and
`output_tokens`, once per step. agy's own totals leave the children out: in the pilot's conversation
`cc299da5`, the parent's transcript equalled agy's reported totals exactly, and its two children added
53,083 threshold tokens (48.3% of the combined 109,972; 93.3% more than the parent's own 56,889). xagent checks this for every conversation
(`children_in_provider_totals`) and does not add children that agy's totals already hold. Results do not
name the subagent's role, so with several children in one step the roles are tied by order
(`name_basis`); the accounting does not depend on it. `run_workflow` workers, which agy documents as
included in its headless totals, are neither read nor added, and make the reading `partial` (no xagent
conversation has used them). Format validated on agy 1.5.32 records; unvalidated for 1.6.0.

Change attribution (attribution 2, 0.8.0): agy records no tool-call identifiers, so each tool call is
paired with its result step by order: one result step per call, in the calls' order, numbered directly
after the call step (so in all 148 call steps of the 15 conversations checked). The pairing is checked
first (count, numbering, a result's kind, the path an `edit_file` result or a denial names); where it
is inconsistent, or where results of different outcomes could have been exchanged, the outcome stays
`unknown` (`pairing`: `unpaired` or `ambiguous`), so the file is at most `possible`. A `write_file` or
`edit_file` (absolute `Path`) whose result reliably succeeded makes the file `agent`; an `ERROR` result,
including a soft denial, is an attempt, not evidence. `run_command` (`CommandLine`, run in the workspace
unless it changes directory) gives only `possible`. The transcript summary counts the bases
(`pairing`) and any `unpaired_steps`.

## Timing guidance

- Consultation or review on a few files: usually under 3 minutes. Foreground, `--timeout 480`.
- Implementation, test writing, multi-step work: background, default timeout 1200 s or more.
