# H5: change attribution during concurrent agent execution (2026-12-17)

Harness maintenance, authorised separately from the DCGG LP Monitor pilot. Branch `h5-attribution`
from `permission-parity` (0.7.0, `842fa47`); unmerged. xagent 0.8.0. Offline only: no live Codex or
Neon call, no extra Claude Code session. Neither the pilot's skill copy nor a user-level copy was
reinstalled. The pilot's run records and agy transcripts were read, never modified.

Evidence labels: **[records]** the pilot's xagent run records (`.runtime/runs/2026-12-17/`);
**[stream]** a Codex run's recorded event stream (`stdout.raw`); **[transcript]** agy's transcript of a
Neon conversation; **[offline]** the offline tests.

## Summary

- **Root cause (confirmed).** xagent 0.7.0 (`governance._mentions`) counted a changed file as the
  agent's when any of three forms of its path appeared anywhere in the agent's evidence text: the
  relative path, the same with backslashes, or **the bare file name**. In the pilot every study folder
  holds a `layout.json`, `study.js` and `README.md`, and every reviewer a `NOTES.md`, so an agent that
  wrote its own `study.js` was credited with every changed `study.js`. Three further defects: tool-call
  paths and command text were one undifferentiated text; tool outcomes were ignored (a declined or
  failed write counted); and the agent's own report was full attribution.
- **Fix: attribution 2.** Drivers turn each CLI's record into actions with outcomes. A shared,
  provider-neutral module compares canonical absolute paths and classifies every observed change as
  `agent`, `possible`, `unattributed` or `unknown`, keeping the evidence for each decision. Concurrent
  runs are related from their records (`concurrent_runs`, `xagent changes`), without locks, ownership
  rules, worktrees or filesystem monitoring.
- **Pilot replay** (9 runs, read-only, `tests/live/replay_attribution.py`):
  - 74 paths credited by 0.7.0: **27 were wrong and are now `unattributed`**, 6 are now `possible`,
    41 are confirmed by structured edits;
  - 16 snapshot PNGs written by an Astra script, not credited by 0.7.0, are now `possible`.
- **Offline regression:** 360 tests pass (325 before, 35 new), 255 s. One pre-existing intermittent
  test (also on `permission-parity`) was made deterministic in a separate, test-only commit.

## Root cause in the pilot records

All three concurrent development rounds of the pilot show it; the concurrent read-only pair (C5, N6)
was correct **[records]**. Examples (paths below `pilot/prototype/`):

| Run | Agent | Credited by 0.7.0, but the other party's | Basis recorded |
|---|---|---|---|
| C3 `20261217-160104-codex-0bb9` | Codex (Astra) | Neon's `app/variants/n1-garden-conservatory/{README.md, layout.json, study.js}` and the same in `n2-storybook-workshop` | `tool_call` |
| N3 `20261217-160104-neon-c047` | Neon | Astra's `a1-sunlit-atelier/{layout.json, study.js}`, `a2-city-observatory/{layout.json, study.js}` | `tool_call` |
| C4 `20261217-161946-codex-cdc7` | Codex | Neon's n1 `README.md`, n2 `README.md`/`study.js` (`tool_call`) and n2 `layout.json` (`self_report`); Claude's `review/claude/NOTES.md`; Neon's `review/neon/NOTES.md` | `tool_call`, `self_report` |
| N5 `20261217-161946-neon-ac49` | Neon | Astra's a1 and a2 `study.js`; Claude's `review/claude/NOTES.md` | `tool_call` |
| C6 `20261217-164303-codex-71ed` | Codex | Neon's six n1/n2 files; Claude's `review/claude/NOTES.md` | `tool_call` |

Meanwhile Astra's copy script in C4, which wrote 16 PNG files under `review/astra/snapshot-1/`, left
them all in `other_paths`. It names only the folder `Path('../review/astra/snapshot-1')` and builds
the file names in a loop **[stream]**.

## Evidence used for attribution, by provider

| | Codex (`codex exec --json`, 0.178.0) | Neon (agy 1.5.32 transcript) |
|---|---|---|
| `agent` | `file_change` item, `status: completed`, one entry per changed file with its absolute Windows path and kind | `write_file` / `edit_file` tool call (absolute `Path` argument) whose paired result step is `DONE` without error |
| Attempt (not evidence) | `file_change` `failed` or `declined` | result step `ERROR`, including the soft denial "permission check failed … user denied permission" |
| `possible` | `command_execution` (`completed`, or `failed` since a failed command may have written), run in the workspace (`-C`; the item has no cwd), the PowerShell wrapper removed, read-only parts dropped; completed MCP tool calls | `run_command` (`CommandLine`, run in the workspace; no cwd in the record), result `DONE` (exit code 0 or not), `RUNNING`, or an error other than a denial (a failed command may
have written); file tools without a result; tools or step types the driver does not know |
| Report | "Files changed" and "Commands run" of the reply: `possible`, by path (never a bare name), only the part of a line that names the change | the same |
| Record incomplete | subagents worked (their actions are not in the main stream) | subagents worked (`invoke_subagent` creates a separate conversation, named in its result) |
| Pairing | items by id | each PLANNER_RESPONSE's tool calls (no ids) with the GENERIC steps that follow, in order; verified on all 43 call-bearing steps of conversation `4f04d76e` and on all 15 agy conversations in the records: no mismatch **[transcript]** |

Git and package events (HEAD moved, references, `.venv` changed) are the agent's only when one of its
commands that actually ran (not a declined one), or its report, is such a command.

The replay reconstructs where each Neon run began in its conversation's transcript from the step
counts recorded by the earlier runs (0.7.0 does not record the offset), and checks that the run's
first step is the user's input: true for all five Neon runs replayed (offsets 0, 74, 119 and 157 in
`4f04d76e`; 0 in `8d7bc016`) **[transcript]**.

## Before and after on the pilot records

Read-only replay with the current rules on the changed paths recorded at the time **[records]**.
"Wrong" = credited by 0.7.0, now `unattributed`; "weaker" = credited, now `possible`; "found" = not
credited, now `possible`.

| Run | Agent | Access | Changed | Credited (0.7.0) | agent | possible | unattributed | Wrong | Weaker | Found | Commands naming no changed file |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C3 `…160104-codex-0bb9` | codex | develop | 21 | 12 | 6 | 0 | 15 | 6 | 0 | 0 | 9 |
| N3 `…160104-neon-c047` | neon | develop | 16 | 10 | 6 | 0 | 10 | 4 | 0 | 0 | 21 |
| N4 `…161311-neon-9c2b` | neon | develop | 10 | 9 | 5 | 0 | 5 | 4 | 0 | 0 | 10 |
| C4 `…161946-codex-cdc7` | codex | develop | 78 | 11 | 5 | 16 | 57 | 6 | 0 | 16 | 2 |
| N5 `…161946-neon-ac49` | neon | develop | 59 | 8 | 5 | 0 | 54 | 3 | 0 | 0 | 6 |
| C5 `…162950-codex-db91` | codex | read-only | 2 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 13 |
| N6 `…162950-neon-417b` | neon | read-only | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| C6 `…164303-codex-71ed` | codex | develop | 68 | 14 | 7 | 6 | 55 | 1 | 6 | 0 | 14 |
| N7 `…164303-neon-e883` | neon | develop | 14 | 10 | 7 | 0 | 7 | 3 | 0 | 0 | 3 |
| **Total** | | | 269 | 74 | 41 | 22 | 206 | 27 | 6 | 16 | |

Combined per file (`concurrency.combine`, as `xagent changes` does) for each group of overlapping runs:

| Overlapping runs | 0.7.0 | 0.8.0 |
|---|---|---|
| C3, N3, N4 | 6 Neon files claimed by Codex; 6 Astra files by Neon (4 in N3, 4 in N4, overlapping) | 12 `agent` (6 Astra's, 6 Neon's, each by its author only), 9 `unattributed` |
| C4, N5 | Neon's and Claude's files claimed by Codex; Astra's and Claude's by Neon; 16 PNGs by nobody | 10 `agent`, 16 `possible` (the PNGs, Codex), 52 `unattributed`, Claude's `NOTES.md` among them |
| C5, N6 (read-only) | none | 2 `unattributed` |
| C6, N7 | Neon's six files and Claude's `NOTES.md` claimed by Codex; Astra's three by Neon | 8 `agent`, 6 `ambiguous` (Neon's six files: Neon's structured edits, and a Codex script that copied the whole `variants` folder), 54 `unattributed` |

Two refinements came from the replay itself:

- **Paths built from parts.** C3's scripts name the folder `variants` and the names of Astra's own
  studies (`Path('variants') / sid` for `sid` in `['a1-sunlit-atelier', 'a2-city-observatory']`). A
  folder named together with some of its subfolders now stands for those subfolders only, so Neon's
  n1/n2 files are no longer `possible` for Codex in C3 and C4.
- **Report notes and outcomes.** N3's "Commands run" line `` `python.exe -m unittest -v` -> exit 1
  (… due to missing `variants/a2-city-observatory/study.js` …) `` names a file only in its outcome. Only
  the command (the first code span, or the text before `->`) counts now, and of a "Files changed" line,
  only the part before its note.

C6's remaining `ambiguous` files are a genuine limit of text evidence: two Codex scripts copy the
folders `src` and `variants` into a temporary preview with `shutil.copytree(root / name, …)`. From the
text alone a copy *from* a folder cannot be told from a write *into* it, so the files stay `possible`
for Codex, and the combined view says so instead of crediting either agent alone.

## Offline regression tests

New modules **[offline]**:

- `test_change_attribution.py` (21 tests, in process): the pilot situations with the pilot's file
  layout (each agent credited only with its own files; the copy script's PNGs `possible` by folder;
  paths built from parts; the 0.7.0 rule for comparison); identical names in different folders;
  relative paths, working directory and `cd`; reads, mentions and prose; failed and declined attempts,
  including a declined `git commit`; unconfirmed edits and unknown tools; folders strictly inside the
  authorised directories; wildcards; report entries (paths, not bare names; notes and outcomes are
  mentions; ambiguous suffixes recorded); incomplete evidence (`unknown`); infrastructure events
  (`possible` limitation, `unattributed` warning); spaces and Unicode (NFD against NFC); Windows path
  forms (case, separators, doubled backslashes, `file:///` with `%20`); environment variables.
- `test_concurrent_attribution.py` (14 tests): end to end through both fake CLIs, which gained a
  step-plan scenario (edits, commands that write files, reads, declined and failed actions, subagents,
  synchronisation files), in one Git workspace while the test acts as Claude:
  - Claude, Codex and Neon at the same time with the pilot's file names (each credited only with its
    own files; Claude's `unattributed`; Neon's record names Codex's claims; `xagent changes`);
  - two agents editing the same file (`shared`, `concurrent_claims`; `--only`);
  - a change by Claude during a read-only run (warning, no limitation), and a command of the agent
    naming the file (a `possible` limitation);
  - identical names in an additional directory outside Git;
  - pre-existing uncommitted changes (not listed unless changed during the run);
  - spaces and Unicode in folder and file names (both agents);
  - files written by scripts: named (`possible`), by folder (`possible`), unnamed (`unattributed`,
    counted in `commands_naming_no_changed_file`), for both agents;
  - failed and declined attempts while Claude writes and commits the same file (both agents);
  - a Neon subagent (`unknown`, with the evidence gap);
  - synthetic records: overlap windows, runs without a result, records from before 0.8.0,
    `shared` against `ambiguous`, runs of another project not related (the records folder may serve
    several projects), `xagent changes` refusing a run without a result.

Updated: path-basis expectations (`file_edit` instead of `tool_call`), a report alone now `possible`,
result schema `xagent.result/7`, version 0.8.0, and the driver contract's result fields.

Complete offline suite (`py -3.13 -I -m unittest discover -s tests -t .`): **360 tests, OK, 255 s**
(325 on `permission-parity`). The two intermediate commits were checked on their own as well.

One pre-existing intermittent failure was found and fixed (test-only, separate commit):
`MetadataTests.test_changes_environment_and_infrastructure` failed in 2 of 12 runs on
`permission-parity` too. On this Windows machine a folder's modification time often does not change
when an entry is added within milliseconds of the folder's creation (measured: 181 of 200 times;
never with 0.2 s between them, nor after back-dating the folder). The test now back-dates its
synthetic `.venv`, as a real environment exists long before a run; the detection itself is unchanged.

## Remaining limitations and ambiguous scenarios

1. **Scripts and commands.** A change made by a command that does not name the file (a path computed at
   run time) is `unattributed`. The record counts such commands (`commands_naming_no_changed_file`), and
   the warning says that a command of the agent may have made the change. A script that names a file or
   folder only to read or copy *from* it still gives `possible` (C6).
2. **Subagents.** Neither CLI records subagents' actions in the main record (Codex: separate threads;
   Neon: separate conversations). Runs with subagents are incomplete: unexplained changes are `unknown`.
   Their edits reach xagent only through the agent's report (`possible`). Reading the subagents'
   records (Codex session files, agy subagent transcripts) was not added (D77, D88).
3. **Claude and the user** leave no record xagent can read: their changes appear as `unattributed`,
   never as theirs by name.
4. **Who finishes first.** A run that finishes first cannot see what a later run will claim: its record
   lists the later run as `no_result_yet`; `xagent changes` combines them afterwards. Records are not
   updated after the fact.
5. **Authorship.** `agent` and `shared` mean that the agent's action changed the file during the run,
   not that it wrote all of the final contents. Two agents writing the same file in turn are both
   credited; the order of their writes is not established.
6. **Records from before 0.8.0** keep their wrong claims (records are not rewritten). The concurrency
   views list them without using their claims, and the replay tool compares them read-only.
7. **Time windows** come from the records' start times and wall times (2 s margin). They choose which
   records are compared, never who changed a file.
8. **Path forms.** Short (8.3) names, symbolic links, junctions and drive substitutions are not
   resolved (no filesystem calls are made); paths with spaces are found only when quoted, as a shell
   needs them.

## Compatibility and performance

- **Result schema** `xagent.result/7`; attribution schema `xagent.attribution/2` (`workspace_changes.
  attribution.schema`). New fields: `possible_paths`, `other_paths_attribution`, `evidence_source`,
  `files`, `authorship`, `concurrent_runs`, and when present `ambiguous_report_entries` and
  `commands_naming_no_changed_file`. `path_basis` values changed from `tool_call`/`self_report` to
  `file_edit`/`command`/`tool`/`record`/`self_report`, and a report alone is now `possible`, never
  `agent`. Consumers reading `agent_paths` see fewer, correct claims. Governance findings keep their
  form; `possible` ones carry a note to check.
- **New command** `xagent changes`. Run, continue, retry and the other commands are unchanged.
- **Old records** stay readable (`show`, `list`); the concurrency views recognise them.
- **Skill and charter:** SKILL.md §7 and the agent references describe the classes; the charter and
  the policy baseline are unchanged. The installed copies (pilot and user level) were not touched.
- **Performance:** attribution is linear in the number of evidence candidates (capped at 2,000 per text
  and 20,000 characters per command) times the authorised directories, with dictionary lookups per
  candidate. Replaying all nine pilot runs (269 changed paths, 184 actions) takes 0.4 s in all,
  dominated by reading the records. The end-of-run concurrency check reads `runs.jsonl` and the result
  files of overlapping runs only. No filesystem monitoring was added.
