# Neon: Gemini 4 Neon through the Antigravity CLI (agy)

Provider: Google. Driver: `agy`. Validated CLI version: 1.5.32 (agy updates itself; the adapter warns
when the version differs and lists the targeted checks to repeat). Evidence labels: **observed** in
live tests, **documented** by agy, **assumed** (not verified).

## Models and access

- Models: `gemini-4-neon-low`, `-medium`, `-high` (default), `-xhigh`. Use `high` unless the user asks
  otherwise; `low` for quick, simple consultations.
- `develop` (default): agy's auto mode with its terminal sandbox. File tools and terminal commands work
  in the workspace and the `--add-dir` directories (observed).
- `read-only`: agy's plan mode. No file changes (observed).
- Each run is one turn; conversations continue with `continue` (observed). Usage is reported for the
  whole conversation; the adapter computes each run's own share (observed).
- Cost: every first prompt carries about 11,000 tokens of agy's own instructions, plus the charter
  (about 2,500 tokens). Even trivial runs take 7–30 s (observed).

## Provider limits, and how to compensate

These are limits of agy, not rules of the user. The Environment section of every first prompt tells
Neon about them.

| Limit | Compensate by |
|---|---|
| Headless, an action that needs approval is refused automatically and **ends the turn** with exit 0, status SUCCESS and an empty reply (observed). The adapter reports a blocking requirement (`section: "agent CLI"`, `denied_actions`) | Fix the cause (usually: grant the directory with `continue --add-dir`, or do the step yourself), then `continue --purpose permission-resolved` |
| The terminal sandbox has no network (observed) | Fetch what is needed yourself (downloads, package installs into the project environment, API calls you are authorised to make) and say where it is |
| The sandbox blocks Git writes (observed) | Git is yours anyway: Neon hands commits over |
| The sandbox cannot read other files in the user profile; the `py` launcher finds no Python there (observed) | The Environment section names interpreters by full path; project `.venv` interpreters work |
| File tools can read any file the user can read, without asking (observed) | Data governance rests on the charter and on what you expose: apply the data rule before delegating |
| Overwriting a file outside the workspace and added directories is refused; creating new files elsewhere is allowed (observed) | Grant the directory if Neon should work there |
| `--dangerously-skip-permissions` would remove these checks | Never used (the adapter refuses it): Claude keeps its own permission checks too |

## Subagents

Neon may organise its own subagents within its work; the charter asks it to report their changes as
its own. Headless subagent behaviour: see the Phase 3 live test report (to be confirmed there).

## Timing guidance

- Consultation or review on a few files: usually under 3 minutes. Foreground, `--timeout 480`.
- Implementation, test writing, multi-step work: background, default timeout 1200 s or more.
