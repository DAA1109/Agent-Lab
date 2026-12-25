"""xagent: the Invocation Adapter of the Claude Code "external-agents" skill.

Modules, in dependency order:

  common       constants, exit codes, XagentError, UTF-8 input/output helpers
  tokens       provider-neutral token accounting
  pathmatch    canonical file paths, and the files a command or a report names
  diagnostics  reply and stderr analysis, read-only commands
  attribution  which observed changes an agent's own records show it made
  process      executable lookup and process execution with whole-tree cleanup
  storage      run records under XAGENT_HOME
  render/      rendering for agents whose sandbox cannot start a browser
  governance   snapshots of the workspace and the additional directories, infrastructure-change findings
  drivers/     provider-specific drivers (base.Driver; agy.AgyDriver, codex.CodexDriver)
  readers/     native subagents and their usage, from the CLIs' own records
  config       agent registry and operating charter
  policy       governance consistency check and standing data authorisations
  workspace    the directories and environment context an agent gets
  concurrency  runs that overlapped, and files that more than one claims
  cache        read-only cache diagnostics
  compat       CLI compatibility at each launch and the provider brief
  runner       one run from specification to result
  cli          the command line

The entry point is ../xagent.py. Standard library only; Python 3.12 or later (common.MINIMUM_PYTHON).
"""
