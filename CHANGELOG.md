# Changelog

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
