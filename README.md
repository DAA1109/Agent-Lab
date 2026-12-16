# Agent-Lab

Pilot workspace for a dual-harness setup: **Claude Code** stays the user's interface and orchestrator,
and delegates tasks to external agents when the user explicitly asks. The first external agent is
**Gemini 4 Neon** through the Antigravity CLI (`agy`).

Status: **Phase 2 complete, governance revised** (13 live calls to Neon through agy 1.5.32; adapter
0.4.0, charter v4; 159 offline tests). The delegation skill follows in Phase 3 and user-level
deployment in Phase 5. See [docs/architecture.md](docs/architecture.md) and the governance policy in
[docs/governance.md](docs/governance.md).

## Layout

```
src/external-agents/          the deployable skill folder (self-contained)
  scripts/xagent.py           Invocation Adapter entry point (standard library only)
  scripts/xagent_lib/         the adapter's modules (see xagent_lib/__init__.py)
  config/agents.json          agent registry
  config/charter.md           operating charter added to every task
tests/                        offline tests (fake agy) and helpers
docs/                         governance, architecture, decisions, interface, test plan, test reports
.runtime/                     pilot run records (ignored by Git)
```

## Environment

- **Python:** 3.13.17, the standalone base interpreter, run as `py -3.13 -I`. Python 3.10 or later is
  required.
- **Dependencies:** none beyond the standard library. No virtual environment is needed. Do not use
  `python3` in Git Bash: on this machine it is the Microsoft Store alias.
- **Git:** 2.56.1. The repository has no remote.
- **Agent CLI:** Antigravity CLI 1.5.30 at `%LOCALAPPDATA%\agy\bin\agy.exe`, signed in with Google AI
  Pro.

## Common commands

```
py -3.13 -I -m unittest discover -s tests -t .                       # offline tests
py -3.13 -I src/external-agents/scripts/xagent.py agents             # registry check
py -3.13 -I src/external-agents/scripts/xagent.py run neon --brief-file BRIEF.md --dry-run
```

A real `run` sends the brief to Google's service and uses Gemini quota. In the pilot, set
`XAGENT_HOME` to `Agent-Lab/.runtime` so the records stay here.
