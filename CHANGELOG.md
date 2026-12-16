# Changelog

## 0.4.0: governance revision (2026-12-16, branch `governance`)

Applies the user's governance principles of 2026-12-16 (`docs/governance.md`, decisions D41–D48).

- **Charter v4:** roles (Claude's duties are organisational and give no technical superiority; the
  agent's role is set in the brief; it uses its own judgement, tools and subagents); common rules that
  bind every agent, Claude included ("where Claude would need the user's approval, report a
  requirement"); the reservation limited to the development environment's infrastructure, with a
  project's own deliverables (backend, databases, infrastructure code, CI pipelines, containers) named
  as open to every agent; the user may assign a reserved task in the brief; the research-data rule in
  the user's wording; deliberately deferred actions go under Requirements, not Limitations.
- **Detection:** reserved infrastructure is reported by category (agent configuration, Git
  configuration, dependencies, development environment, shared tooling). `.github/` is no longer
  flagged. Project manifests (`pyproject.toml`, `package.json`, `setup.py`, `setup.cfg`) changed by the
  agent give a warning to check their dependency sections instead of a governance limitation.
- **Environment section:** lists the project's instruction files (`CLAUDE.md`, `.claude/CLAUDE.md`,
  `AGENTS.md`, `GEMINI.md`). agy's notes are labelled as limits of the CLI, not rules of the user, and
  say that Claude can do a blocked step; the rule against circumventing them moved to the charter.
- No change to access profiles, flags, the result schema (`xagent.result/3`) or the command line.
- 159 offline tests (150 before).

## 0.3.0: Phase 2 live tests (2026-12-16, branch `phase-2`)

Changes driven by 13 live calls to Neon (agy 1.5.32); details in
`docs/test-reports/2026-12-16-phase-2.md`.

- **Plan mode fixed:** `--disable-slash-commands` removed; it made `--mode plan` ineffective. A brief
  starting with `/` gets a guard line instead.
- **Soft denials:** a turn that agy ends without a reply after an auto-denial now gives `needs_input`
  (exit 11) with a blocking requirement (section `agent CLI`) naming the denied action. agy's
  `denied_actions` field and its stderr notice are recognised; overlapping heuristic matches count once.
- **Proactive parity:** the Environment section names the base interpreter by path and states the
  agent's own limits (driver hook `environment_notes`; for agy's sandbox: no network, no other profile
  files, no Git writes, no `py` launcher; a refusal ends the turn). Charter v3: do not attempt an action
  you expect to be refused; report a requirement and pause instead.
- **Attribution:** evidence is the path and command arguments of state-changing tool calls; file text,
  tool output, tool summaries and read-only tools are not evidence.
- **Tool errors** without a sign of denial are counted in `transcript.tool_errors`, not reported as
  limitations.
- **Usage:** `usage` is the run's own (continuations subtract the conversation's previous totals);
  `conversation_usage` and `timing.agent_s_scope` added. Result schema `xagent.result/3`.
- **Errors:** "not recognized as a known model" → suspected cause `model`; `DEADLINE_EXCEEDED` →
  `timeout`. A failed run no longer repeats stderr in its warnings or warns about a missing transcript
  when no conversation was started.
- **Processes:** agy's self-updater (`--bg-updater`) is left running at cleanup; leftover processes
  record their command line.
- The fake agy writes the observed transcript format and cumulative usage. 150 offline tests (126 before).
- Live-test tooling: `tests/live/` (setup scripts, summariser, the 13 briefs).

## 0.2.0: Phase 1.5 (2026-12-16, branch `phase-1.5-refactor`)

- **Structure:** `xagent.py` is now a thin entry script; the code is in the `xagent_lib` package
  (common, drivers, config, process, diagnostics, governance, workspace, storage, runner, cli). The CLI
  and its behaviour were preserved; the split was mechanical. No bytecode is written into the skill folder.
- **Requirements (charter v2):** Status and Requirements sections; `[blocking]`, `[quality]`,
  `[optional]`; pause before an inferior workaround. New outcome `needs_input` (exit 11) and
  `outcome_reasons`. Result schema `xagent.result/2`: `task_status`, `requirements` and
  `outcome_reasons` replace `infrastructure_requests`.
- **Workspace parity:** Claude's `additionalDirectories` passed to the agent (`--no-inherit-dirs` to
  switch off); an Environment section in the first prompt; `continue --add-dir`.
- **Attribution:** governance findings only for changes with evidence of the agent's action (or when
  the transcript is unavailable); concurrent changes reported as unattributed. Files committed during
  a run are now included.
- **Processes:** `leftover_processes` records what the job ended when the agent CLI finished.
- **Review fixes:** kill failures, `doctor` with an unknown agent, unreadable index lines,
  non-environment `env/` folders, a non-UTF-8 charter and a compacted transcript are now reported.
- 126 offline tests (82 before).

## 0.1.0: Phase 1 (2026-12-16, branch `phase-1`)

- Invocation Adapter `xagent.py` with the commands run, continue, show, list, agents and doctor:
  - direct process start with no shell;
  - explicit UTF-8;
  - argv or file transport for the prompt;
  - layered timeouts, with a Windows Job Object so the whole process tree is ended;
  - run records and an index;
  - limitation detection from `agy`'s transcript, its JSON, stderr, the agent's own report, phrase
    heuristics and Git snapshots of the workspace.
- Agent registry with Neon (`gemini-4-neon-high` by default; `develop` and `read-only` access profiles).
- Operating charter v1: governance rules and a fixed reply format.
- 82 offline tests with a fake `agy`.
- Documentation: architecture, decision log, interface, test plan, Phase 1 test report.
