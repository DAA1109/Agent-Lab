"""xagent: the Invocation Adapter of the Claude Code "external-agents" skill.

Modules, in dependency order:

  common       constants, exit codes, XagentError, UTF-8 input/output helpers
  drivers/     provider-specific drivers (base.Driver; agy.AgyDriver)
  config       agent registry and operating charter
  process      executable lookup and process execution with whole-tree cleanup
  diagnostics  reply, stderr and transcript analysis
  governance   Git workspace snapshots and infrastructure-change findings
  storage      run records under XAGENT_HOME
  runner       one run from specification to result
  cli          the command line

The entry point is ../xagent.py. Standard library only; Python 3.10 or later.
"""
