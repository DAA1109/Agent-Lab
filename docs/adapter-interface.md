# xagent command-line interface

The interface reference is part of the deployable skill, so that it travels with the adapter:
[src/external-agents/reference/adapter.md](../src/external-agents/reference/adapter.md). Its title names the
version it describes: here, the release candidate 0.12.0. An installed skill carries its own copy, for its own version.

Earlier versions of this page (0.4.0 and before) are in the Git history. 0.6.0 (Codex Stage 2) adds
`--effort`, the `codex` driver and result fields, and result schema `xagent.result/5`. 0.7.0 adds
`retry --add-dir`, directory synchronisation on `continue` and `retry`, change tracking in additional
directories, and result schema `xagent.result/6` (`inherit_dirs`, `workspace_changes.additional_dirs`).
Later versions are described in [CHANGELOG.md](../CHANGELOG.md); 0.11.0 adds `--background` (the
process exit status apart from the semantic outcome) and read-only cache diagnostics (`xagent.result/10`);
0.12.0 (candidate) adds the compatibility checks before each launch, the provider brief and Restricted Mode
(`xagent.result/11`).
