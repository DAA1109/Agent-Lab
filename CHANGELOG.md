# Changelog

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
