# Neon: Gemini 4 Neon through the Antigravity CLI (agy)

Provider: Google. Driver: `agy`. Validated CLI version: 1.5.32 (agy updates itself; the adapter warns
when the version differs and lists the targeted checks to repeat). Evidence labels: **observed** in
live tests, **documented** by agy, **assumed** (not verified).

## Models and access

- Models: `gemini-4-neon-low`, `-medium`, `-high` (default), `-xhigh`. Use `high` unless the user asks
  otherwise; `low` for quick, simple consultations.
- `develop` (default): agy's auto mode with its terminal sandbox and `--disable-slash-commands`. File
  tools and terminal commands work in the workspace and the `--add-dir` directories (observed).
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
- Threshold tokens (`token_accounting`, 0.9.0): `input_tokens` already excludes `cache_read_tokens`, so
  nothing is subtracted; `thinking_tokens` is taken to be part of `output_tokens` (agy documents
  neither; observed in 47 usage objects of 1.5.30–1.5.32: `total_tokens = input + output`, cache reads
  up to 45 times the input, thinking never above output). The result equals agy's `total_tokens`.
  Unvalidated for agy 1.6.0.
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

## Subagents

Neon has native subagents and uses them headless (observed, P3-L2b: tool `invoke_subagent`, type
`research`, two run in parallel in plan mode; their results come back as system messages in its
transcript). Tell Neon in the brief when it may organise subagents. The charter asks it to report their
work and changes as its own. Each subagent works in a conversation of its own (the `invoke_subagent`
result names its `conversationId`), whose steps are not in Neon's transcript and which xagent does not
read. A run with subagents therefore has an incomplete record: a change without evidence is "unknown",
not "unattributed", and Neon's report (class `possible`) is the only trace of a subagent's edits.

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
