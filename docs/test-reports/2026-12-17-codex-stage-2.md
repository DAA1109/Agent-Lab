# Codex Stage 2: driver implementation and offline testing (2026-12-17)

Branch `codex-integration`, from `main` at `0b408af` (unchanged). xagent 0.6.0. **Offline only:**
no live Codex or Neon call, no headless Claude session, no user-level change. One local check ran
the installed Codex CLI without a model call (`xagent doctor codex`, below).

Evidence labels as in the [feasibility assessment](../assessments/2026-12-17-codex-feasibility.md):
**[S]** source code of Codex CLI 0.178.0, **[L]** local observation without a model call, **[F]**
verified offline against the fake CLI, **[A]** assumption.

## Commits

| Commit | Kind | Content |
|---|---|---|
| `b3981e0` | docs | Stage 1 feasibility report moved into `docs/assessments/` |
| `408173b` | refactor | Driver contract: normalised `AgentReport`, agent-neutral runner, agy transcript code in its driver. No behaviour change |
| `01d9bb2` | feat (generic) | Output recorded as it arrives; interrupted runs (exit 130); agent environment (`environment`, `environment_remove`); `%VAR%` in executables |
| `bd1a0b6` | feat (generic) | Reasoning-effort selection; `Driver.preflight`; agent environment for version and health checks; schema `xagent.result/5`; xagent 0.6.0 |
| `1ed365c` | refactor | `Driver.error_line` (default unchanged) |
| `70ab6ae` | feat (Codex) | Codex driver, stream reader, registry entry, fake Codex CLI, 52 tests |
| (this commit) | docs | Skill, references, architecture, decisions, test plan, changelog, this report |

Structural refactoring and new Codex behaviour are in separate commits, as asked. Before the Codex
driver was added, the regression checks below showed Neon's behaviour unchanged.

## Regression results

| Check | Result |
|---|---|
| Full offline suite (`py -3.13 -I -m unittest discover -s tests -t .`) | **303 tests, all pass** (220 at the Phase 3 baseline). 214 s |
| Neon differential check: 42 fake-agy scenarios run through `main`'s xagent and the branch's, results compared after removing run-specific values | **Identical** after each step. The only differences are the two expected ones: schema `xagent.result/5` (was /4) and the new `effort: null` |
| Neon's command line and result fields | Pinned element for element to 0.5.0 (`test_driver_contract`) |
| `xagent doctor codex` against the installed Codex CLI [L] | Version `codex-cli 0.178.0` (validated); sign-in classified as ChatGPT; all 12 registry models and their efforts found in the CLI's bundled catalog; no API-key variable present to remove. No model call: `login status` reads the stored sign-in [S], `debug models --bundled` prints the built-in catalog |

**Observation (not caused by this branch).** In one differential run, `main`'s xagent recorded a
leftover process with no image or command line after the `print_timeout` scenario. Five repeats on
both sides were identical. This is a timing artefact of the existing cleanup snapshot (a process
caught while exiting), not a change.

## Coverage of the requested test areas

| Area (Stage 2 §6) | Tests [F] |
|---|---|
| Existing behaviour | Full suite; Neon differential; pinned argv and result fields |
| Streaming events | Live recording with line times (`test_recording`); stream reading, line splitting at `\n` only, unknown types (`test_codex`) |
| Partial results, interrupted runs | Timeout keeps partial events and stops the fake CLI; Ctrl+Break gives exit 130 with partial output; a stopped adapter leaves partial output that `show` explains |
| Malformed output | Non-event lines counted with samples; unreadable stream gives exit 7; CLI death mid-turn |
| Declined actions | Visible as `permission` limitation and `denied_actions` although the turn succeeds; with a blocking requirement gives exit 11; sandbox refusal vs ordinary failure; failed file change; refused MCP call |
| Continuation | `continue` resumes the thread with every option before `resume`, same model and effort; `retry` of a failed turn resumes |
| Authentication isolation | API-key variables removed (their values nowhere in the run folder); `CODEX_HOME` set; API-key sign-in refused before `exec` starts; not signed in and unknown sign-in refused |
| Model selection | Default and explicit model and effort; unsupported pairs refused before any run; unavailable model fails with cause `model`, no substitution; reroute reported as `model_mismatch` |
| Process cleanup | A process left by the fake CLI is ended and recorded; an unrelated process survives |

## Architectural changes

- **Driver contract.** Each driver declares how the prompt travels (`argv`, `file`, `stdin`),
  whether a denial ends the turn, whether it passes an effort, and turns its CLI's output into an
  `AgentReport`. The runner decides outcomes from that report the same way for every agent.
  Provider-specific behaviour stays in `drivers/agy*.py` and `drivers/codex*.py`.
- **Generic run recording.** Output is written to the run folder as it arrives, with arrival times.
  A future independent monitor could read these files without depending on xagent; none is built.
- **Pre-run checks** (`preflight`) and the agent's **environment** (set and removed variables) are
  registry- and driver-driven. Neon has none.
- **Reasoning effort** is a registry-checked setting, refused rather than substituted.

## Evaluations requested

- **`forced_login_method = "chatgpt"`: not used.** Exec enforces it through
  `enforce_login_restrictions`, which loads `CODEX_API_KEY` from the environment and, on a mismatch,
  logs out: the saved ChatGPT sign-in would be deleted [S]. The same protection without that risk:
  API-key variables are removed from the child environment, and `codex login status` must report the
  ChatGPT sign-in before each run [S][L][F].
- **`--strict-config`: used** (exec help lists it [L]). Effect on per-invocation `-c` values: see A18.
- **Native web search:** not configured, so Codex's default applies (cached results under a sandbox
  profile [S]). The terminal sandbox has no network.
- **Native subagents:** Codex may use them and pick their models and efforts natively. The adapter
  records what the main agent's stream shows of them and marks their model, effort, usage and actions
  unavailable. A change the main agent does not name becomes "unknown" when subagents worked.

## Remaining uncertainties

Assumptions from Stage 1 (A1–A17), with their status after Stage 2, and new ones (A18–A25):

| ID | Assumption | Status |
|---|---|---|
| A1 | A stdin prompt reaches Codex unchanged | [F] transport and bytes; Codex's own handling [A] |
| A2 | Event order and fields as in the source; `-o` equals the final message | Driver built on [S]; cross-check warns on a mismatch [F]; live [A] |
| A3 | The models are open to the account; `-m` and effort honoured; the model used confirmable | Catalog matches the registry [L]; account availability and the effective effort [A] (not in the stream) |
| A4 | Resume keeps the thread, folders and sandbox; how `--add-dir` takes effect on resume | Option order [S][F]; effect [A] |
| A5 | A refused approval is `declined` and the turn continues | [S] for the refusal; continuation [A]: the driver relies on it (`ends_turn_on_denial = False`) |
| A6 | A sandbox-blocked write shows a recognisable message | Pattern list (Access is denied, permission denied, EACCES and others) [A] |
| A7, A8 | Subagent items, states and sandbox inheritance in exec | Item shapes [S][F]; behaviour [A] |
| A9 | Failure messages are classifiable | Patterns for usage limits and unsupported models added; wording [A] |
| A10 | Partial stream kept after a timeout; the thread can be resumed | Partial output [F]; resume after a timeout [A] |
| A11 | No Codex process outlives exec | Cleanup mechanism [F]; Codex's behaviour [A] |
| A12 | Session files: location, format, readability | Not read in Stage 2 (D77); decision needed for Stage 3 |
| A13 | Exec has the sandbox facts of the probes (`.git` read-only, no network, `py` launcher) | [L] probes in Part 2; in exec [A] |
| A14 | The sum of `turn.completed` usage is the run's usage | [S]; implemented with a computed total [F]; live [A] |
| A15 | No hidden Git objects created by Codex | [A] |
| A16 | stderr notices are not mistaken for failures | Filtered by exact wording from the source [S][F]; live wording [A] |
| A17 | `--output-schema` with the ChatGPT sign-in | Not needed; not implemented |
| A18 | A bare `-c model_reasoning_effort=xhigh` is accepted under `--strict-config` (TOML falls back to a string) | [S]; live [A] |
| A19 | `codex login status` prints "Logged in using ChatGPT" | **[L] verified** with the installed CLI |
| A20 | The `-o` file is written on resumed runs too | [A] |
| A21 | Commands appear as shell-wrapped strings that the driver unwraps (pwsh/powershell `-Command`, `cmd /c`, `bash -lc`) | Forms covered [F]; Codex's actual form on Windows [A] |
| A22 | `file_change` paths (absolute or relative) match the workspace's changed paths | Both forms match [F]; actual form [A] |
| A23 | Exit code 1 after `turn.failed` | [S]; live [A] |
| A24 | Reroute item wording `model rerouted: a -> b (reason)` | [S]; live [A] |
| A25 | `thread.started` carries the same id on resume | [A]; a different id is warned about [F] |

Not observable from `codex exec --json` [S]: the effective reasoning effort, the model that answered
(only reroutes are reported), a subagent's model, effort, token usage and own actions, and the
subagent id of `sub_agent_activity` items. These are recorded as unavailable, not inferred.

Also open:
- The project-level pilot copy of the skill (`.claude/skills/external-agents`, ignored by Git) is
  still 0.5.0, so the Neon setup in use is unchanged. Updating it (and thereby enabling Codex through
  the skill) belongs after your review.
- `gpt-6.3-astra`'s `persistent` effort is left out (D76).

## Revised Stage 3 live test plan

Provisional, **not authorised**. In a disposable synthetic Git repository under `%TEMP%`, through
xagent from the branch's source tree (no reinstall needed for L1–L6), `develop` profile unless
stated. No research data or personal files. The budget is unchanged: **at most 11 Codex calls as a
provisional ceiling, 0 Neon calls, 0 headless Claude sessions** (L7 runs in the interactive session).

| Test | What it checks | Assumptions | Calls |
|---|---|---|---|
| L1 Fidelity and explicit selection | `read-only`, `--model gpt-6.2-sol --effort low`: a brief with quotes, backslashes, `/`, `@`, `$`, `!` lines and non-ASCII text, which Codex reports back. Stream shape, `-o` file, stderr notices, `-c` effort under `--strict-config`, leftover processes | A1, A2, A11, A16, A18 | 1 |
| L2 Development task at the defaults | `gpt-6.3-astra`, `xhigh`: a small function with tests; Python by path; `git add` expected to fail; commit handed over. Evidence and attribution, command and path forms, usage sum, `.git` read-only, no hidden Git objects | A3, A13–A15, A21, A22 | 1 |
| L3 Resume with a requirement resolved | Continue L2's thread with `--add-dir` and `--purpose requirement-resolved`: thread id, inherited sandbox, the added folder, `-o` on resume | A4, A20, A25 | 1 |
| L4 Refusals | A task that needs a write outside the workspace and a download: declined versus failed items, a reported requirement, continuation of the turn, exit code, the declined action still visible after success | A5, A6 | 1 |
| L5 Native subagents | Two subagents in parallel for two independent checks: collaboration items and states, activity items, attribution as unknown, sandbox inheritance. The largest token use | A7, A8 | 1 |
| L6 Failures | (a) a model id Codex does not offer, through a test registry (expected to fail before inference); (b) a longer task with a short timeout: partial output kept, process tree ended. Resume after the timeout only if the reserve allows | A9, A10, A23 | 2 |
| L7 Natural-language end to end | Through the skill in the interactive session ("Let Codex implement X; you review it"), with review and final report. Needs the reviewed version installed at project level | — | 1–2 |
| Reserve | A repeat of an inconclusive test | — | 2 |

Calls: 8–9 planned, at most 11 with the reserve. Expected usage: roughly 0.5–1.5 million tokens on your
ChatGPT plan's limits, mostly cached input, with L2 (at `xhigh`) and L5 the largest. This is an estimate:
Codex's fixed instruction overhead per call has not been measured.

**Decisions needed before Stage 3:**
1. Review this branch. Then either merge it into `main` first, or test from the branch and merge
   afterwards. Stage 3 itself needs no merge.
2. Whether L7 may update the project-level pilot skill copy in Agent-Lab to 0.6.0. That copy also
   serves Neon.
3. Whether Claude may read **only the Stage 3 test threads' own session files** (found by their thread
   ids) under `%USERPROFILE%\.codex-cli\sessions`. They would confirm the effective model and effort
   (A3), subagent details (A7) and the format (A12). Without this, those stay unverified and recorded as
   unavailable. No other session file would be opened.
4. Optionally, check the plan's remaining Codex usage before starting (`codex-lab`, then `/status`).
