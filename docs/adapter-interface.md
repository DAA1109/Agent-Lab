# xagent command-line interface

The interface reference is part of the deployable skill, so that it travels with the adapter:
[src/external-agents/reference/adapter.md](../src/external-agents/reference/adapter.md) (version 0.7.0).

Earlier versions of this page (0.4.0 and before) are in the Git history. 0.6.0 (Codex Stage 2) adds
`--effort`, the `codex` driver and result fields, and result schema `xagent.result/5`. 0.7.0 adds
`retry --add-dir`, directory synchronisation on `continue` and `retry`, change tracking in additional
directories, and result schema `xagent.result/6` (`inherit_dirs`, `workspace_changes.additional_dirs`).
