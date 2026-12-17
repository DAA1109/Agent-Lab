# Agent-Lab

Pilot workspace for a dual-harness setup: **Claude Code** stays the user's interface and orchestrator,
and delegates tasks to external agents when the user explicitly asks: **Gemini 4 Neon** through the
Antigravity CLI (`agy`) and **OpenAI Codex** through the Codex CLI.

Status: **Phase 3 and the Codex integration (0.6.0) are merged; 0.7.0 (operational permission
parity) is on branch `permission-parity`, offline-tested, with a three-agent pilot proposed (test plan
T5).** The `external-agents` skill is installed at project level in this folder; adapter 0.7.0,
charter v7. User-level deployment is Phase 5 (requirements in docs/architecture.md §12).

- Architecture: [docs/architecture.md](docs/architecture.md)
- Governance policy: [docs/governance.md](docs/governance.md)
- Phase 3 report: [docs/test-reports/2026-12-16-phase-3.md](docs/test-reports/2026-12-16-phase-3.md)

## Layout

```
src/external-agents/          the deployable skill folder (self-contained)
  SKILL.md                    the delegation skill (when and how to involve external agents)
  reference/                  patterns, brief template, adapter interface, governance, agents/neon.md
  scripts/xagent.py           Invocation Adapter entry point (standard library only)
  scripts/xagent_lib/         the adapter's modules (see xagent_lib/__init__.py)
  config/agents.json          agent registry
  config/charter.md           operating charter added to every task
  config/policy.json          files watched by the governance consistency check
tools/install.py              installs the skill at project or user level (manifest, update, uninstall)
xagent.pilot.json             pilot marker: commands run from here keep their records in .runtime/
.claude/settings.json         project permissions for the pilot (the skill and its adapter)
.claude/skills/               the installed copy of the skill (made by tools/install.py; ignored by Git)
tests/                        offline tests (fake agy) and helpers
docs/                         governance, architecture, decisions, test plan, test reports
.runtime/                     pilot run and policy records (ignored by Git)
```

## Environment

- **Python:** 3.13.17, the standalone base interpreter, run as `py -3.13 -I`. Python 3.10 or later is
  required.
- **Dependencies:** none beyond the standard library. No virtual environment is needed. Do not use
  `python3` in Git Bash: on this machine it is the Microsoft Store alias.
- **Git:** 2.56.1. The repository has no remote.
- **Agent CLI:** Antigravity CLI 1.5.32 (updated itself from 1.5.30 on 2026-12-16) at
  `%LOCALAPPDATA%\agy\bin\agy.exe`, signed in with Google AI Pro.
- **Claude Code:** 2.1.332.

## Common commands

```
py -3.13 -I -m unittest discover -s tests -t .                        # offline tests
py -3.13 -I tools/install.py --project .                               # reinstall the skill after changes
py -3.13 -I src/external-agents/scripts/xagent.py policy status        # governance consistency check
py -3.13 -I src/external-agents/scripts/xagent.py run neon --brief-file BRIEF.md --dry-run
```

After changing anything under `src/external-agents/`, reinstall the skill so the project copy matches.
A real `run` sends the brief to Google's service and uses Gemini quota. Records stay in `.runtime/`
(pilot marker); no `XAGENT_HOME` setting is needed.
