# Decision log

Each entry gives the decision, who made it, and the evidence or reason. "User" means the user's own
decision; "Claude" means a design choice proposed by Claude and accepted within the approved
architecture.

| ID | Date | Decision | By | Evidence or reason |
|---|---|---|---|---|
| D01 | 2026-12-14 | Delegate to Neon through the Antigravity CLI (`agy -p … --output-format json`) | User | Feasibility test: exit 0, clean single-line JSON with 6 fields, 7–29 s per trivial call, about 11,000 input tokens of overhead per call |
| D02 | 2026-12-14 | Never pass the prompt through a shell; call the adapter from Git Bash | Claude | Windows PowerShell 5.1 silently removed the `"` around `"hi"` when passing a prompt to `agy`; Git Bash passed the same prompt exactly, including Chinese text |
| D03 | 2026-12-16 | A Claude Code skill, not a plugin; develop and validate in Agent-Lab, then deploy once at user level | User | — |
| D04 | 2026-12-16 | Agent-Lab is a local Git repository without a remote; runtime records, temporary files and secrets are ignored | User | — |
| D05 | 2026-12-16 | Names: skill `external-agents`, adapter `xagent` | User | — |
| D06 | 2026-12-16 | Shared project workspace by default. Claude and Neon have equivalent operational permissions; worktrees are optional | User | — |
| D07 | 2026-12-16 | Infrastructure management (Git administration, dependencies and environments, agent and tooling configuration, final integration) stays with Claude. Neon may inspect it and sends needs as "Infrastructure requests" | User | Enforced by instruction (operating charter) and by detection after each run. Limits are listed in architecture.md §5 |
| D08 | 2026-12-16 | Run records in `Agent-Lab/.runtime/` during the pilot and `%LOCALAPPDATA%\xagent` after deployment, separate from deliverables | User | — |
| D09 | 2026-12-16 | Python adapter, standard library only: direct process start, explicit UTF-8, agent registry, one driver per CLI | User | The machine's code page is 936 (GBK), so encodings must be explicit; in Git Bash `python3` is the Store alias, so the adapter is always run as `py -3.13 -I` |
| D10 | 2026-12-16 | The user's explicit natural-language request to involve Neon authorises its participation in that task. No per-call approval. Several exchanges within a task are allowed. Neon is never involved without an explicit request | User | — |
| D11 | 2026-12-16 | Detect and report permission-related limitations; never accept "SUCCESS" at face value | User | `agy`'s own documentation states that headless runs auto-deny actions that need approval and still finish successfully (automation guide; release notes, entry on `PreToolUse` hooks in headless `-p` runs) |
| D12 | 2026-12-16 | No blind-analysis mechanism; independent reasoning is a skill-level instruction | User | — |
| D13 | 2026-12-16 | CLI-to-CLI only. MCP, ACP, plugins and orchestration frameworks are deferred | User | — |
| D14 | 2026-12-16 | `develop` profile = `--mode auto --sandbox` (provisional) | Claude | `agy`'s release notes: auto is its default agent mode, approves routine actions and escalates risky ones; with `accept-edits`, terminal commands would need approval and so be denied headless, leaving Neon unable to run tests. Confirm in Phase 2 |
| D15 | 2026-12-16 | Read `agy`'s per-conversation `transcript.jsonl` after each run to find non-`DONE` steps and the model that answered | Claude | `agy`'s automation guide names the transcript as the place to find auto-denied tools. A test transcript showed the fields `type`, `status` and `model` (`gemini-4-neon-high`). Status names for denied steps are not yet observed |
| D16 | 2026-12-16 | Add the operating charter (`config/charter.md`) to every brief in the adapter, not in the skill | Claude | The governance rules and reply format must reach the agent every time, whatever Claude writes in the brief. The reply format gives a reliable self-reported "Limitations" section |
| D17 | 2026-12-16 | Profile flags are allow-listed. `--dangerously-skip-permissions`, `--continue` and other flags are refused even if the registry contains them | Claude | Keeps `agy`'s own safety layer intact; equivalent permissions do not mean bypassing permissions |
| D18 | 2026-12-16 | A Windows Job Object ends the agent's whole process tree when the adapter stops | Claude | Without it, an interrupted background run could leave Neon editing the shared workspace unobserved. Verified by test |
| D19 | 2026-12-16 | No `deny` rules on direct `agy` use in Claude Code settings; the skill instructs adapter use | Claude | Follows D10's direction to avoid unnecessary permission barriers. To confirm in Phase 3 |
| D20 | 2026-12-16 | Bootstrap commit on `main`; each phase on its own branch, merged after the user's review | Claude | Gives one reviewable diff per phase |
