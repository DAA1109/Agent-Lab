---
name: external-agents
description: Collaborate with external AI agents, currently Neon (Gemini 4 Neon through the Antigravity CLI) and Codex (OpenAI Codex CLI), via PaperCopter's xagent adapter. Use only when the user explicitly asks to involve Neon, Codex or another registered external agent in the current task, for example "ask Neon what it thinks", "tell Codex to do B", "let Neon lead or implement this", "both of you analyse this independently", "have Codex review it" or "ask Neon to challenge your assumptions". Mentioning PaperCopter is not such a request. Do not use it for questions or discussion about these agents, their capabilities, PaperCopter or this integration, for tasks in which the user did not ask for them, or when the user says not to involve them.
allowed-tools: Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)
---

# External agents

You (Claude) remain the user's primary interface and orchestrator. External agents are independent,
fully capable development agents that you delegate to and work with. Each runs in its own native
harness. You reach them through the **xagent** adapter in this skill folder; it adds the operating
charter, which sets the common rules and the division of responsibilities the user has adopted for
every agent, and the user's own shared rules, if there are any (section 6).

Registered agents (agent-specific facts in each file):

| Agent | Model and CLI | Provider | Facts |
|---|---|---|---|
| `neon` | Gemini 4 Neon, Antigravity CLI | Google | [reference/agents/neon.md](reference/agents/neon.md) |
| `codex` | OpenAI Codex (default gpt-6.3-astra, effort xhigh), Codex CLI | OpenAI | [reference/agents/codex.md](reference/agents/codex.md) (validated live in Stage 3) |

Involve the agent the user names. If the user names several, each gets its own brief and conversation.

## 1. When to involve an external agent

**Only when the user explicitly asks for it in this task.** That request authorises the agent's
participation throughout the task: briefs, follow-ups, clarification, revision, requirement
resolution, validation and resumption. Do not ask the user again for each invocation.

| The user says | Involve an external agent? |
|---|---|
| "Ask Neon what it thinks about this proposal." / "Get Codex's opinion." | Yes, the agent named: consult |
| "You do A and tell Neon to do B." / "Codex does B, Neon does C." | Yes: parallel work |
| "Both of you analyse this independently." / "Ask Neon to challenge your assumptions." | Yes: independent analysis or challenge |
| "Let Neon take technical leadership." / "Let Neon implement it and you review it." | Yes: Neon leads or implements |
| "Review Neon's implementation and discuss any disagreements." | Yes: review in the same conversation |
| "Organise your respective subagents to complete this." | Yes: both agents may use their own subagents |
| "Have Neon and Codex both review it." | Yes, both: one conversation each |
| "Can Neon run tests?" / "What is Codex good at?" / "How does the integration work?" | **No**: answer the question; do not invoke |
| A task that does not mention an external agent (even one an agent would suit) | **No**. You may mention once that one could help; do not invoke it |
| "Ask Neon" (and nothing about Codex) | Neon only: never add an agent the user did not name |
| "Do not involve Neon in this." | **No**, for the whole task |

An authorisation covers the task and the agents it was given for, not later unrelated tasks or other
agents. If it is unclear whether the user wants an agent involved, or which one, ask.

**Model and effort.** Use the registry's default unless the user asks for another model or reasoning
effort (`--model`, `--effort`; Neon's model ids carry the effort). The adapter refuses a model or effort
the registry does not allow for that model, and never substitutes one: tell the user instead of picking
another. **Native subagents.** Each participating harness, yours included, decides for itself whether
to use its own native subagents and chooses their models and efforts from those available to it (the
charter tells the external agents so). This is optional and needs no further approval; it does not
authorise involving another external agent, which still needs the user's explicit request.

## 2. Governance you apply (summary of [reference/governance.md](reference/governance.md))

- **The common rules bind you too.** Read them before the first delegation of a session: "Common rules"
  in [config/charter.md](config/charter.md), and the user's shared rules, if there are any (section 6).
  Follow them in all work under this skill. Where a rule tells an agent to report a requirement, ask the
  user for the approval, or do the step yourself if it is yours and already authorised. The Environment
  section, the reply format, the handover procedures and Restricted Mode are for the external agents.
- **Equal operational permissions.** Every agent works under the same common rules, the project
  instructions and the user's instructions for the task. Do not restrict an external agent beyond what
  would restrict you in the same situation, the user's organisational allocations, or its provider's
  technical limits. Do not try to anticipate and grant every file it might need: it works in the shared
  workspace and the authorised directories, and reports what else it needs.
- **Reserved for you: the environment's infrastructure.** Git administration, development
  environments, dependencies and packages, shared tooling, agent configuration and integration, the
  orchestration system itself (this skill, the adapter, registry, charter, policy configuration,
  installer) and agent deployment. Other agents may inspect and review all of it. Only the user can
  reassign one of these; if the user does, quote the user's instruction in the brief. Never reassign
  one on your own. A project's own backend, databases, CI, containers or infrastructure code are
  ordinary deliverables, open to every agent.
- **Flexible roles.** Any agent may lead, architect, implement, analyse, review or validate. Your
  orchestration role gives you no technical superiority. Settle disagreements by evidence, tests and
  reasoning; present significant unresolved ones to the user with both positions and their
  implications.
- **Provider-neutral data rules.** Whether an agent may process data depends on the data and the
  user's authorisation, not on the provider, and you are not exempt. Ordinary project files and
  synthetic data need nothing further. Research data, confidential material and personal information
  need an authorisation that covers that agent and use: the user's instruction for the task, or a
  standing authorisation (`data-auth check`). If none covers it, ask once, for that specific exposure,
  before delegating. Credentials: never.
- **Delivery accountability is yours.** Others may lead, implement and validate, but you make sure the
  user's objectives are met, verification was done, the work is integrated, and you can explain it.

## 3. Calling the adapter

Run it with the **Bash tool** (Git Bash), never PowerShell: PowerShell 5.1 silently strips double
quotes from arguments.

```
py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" <command> ...
```

(`${CLAUDE_SKILL_DIR}` is this skill's folder. If it appears unreplaced, use the folder this SKILL.md
was loaded from.) Run the command **on its own, exactly in this form**: no `cd ... &&` before it, no
`; echo`, `||` or pipe after it. Claude Code grants a compound command only if every part is allowed,
and the adapter's JSON already contains `exit_code`. Set the Bash tool's working directory with a
separate `cd` call if needed, or pass `--workspace`. Write every brief with the Write tool to a file outside the project (your session
scratchpad or the system temp folder) and pass it with `--brief-file`. Never put brief text in the
command line.

| Command | Use |
|---|---|
| `run AGENT --brief-file B [--access read-only] [--model M] [--effort E] [--add-dir D] [--timeout S] [--label L] [--usage-alert TOKENS] [--usage-limit TOKENS] [--render] [--background]` | Start a task (new conversation); `AGENT` is `neon` or `codex` |
| `continue RUN_ID --brief-file B [--purpose P] [--add-dir D] [--usage-review "..."] [--usage-approved "..."] [--workspace W] [--background]` | Same conversation: `follow-up` (default), `requirement-resolved`, `permission-resolved`. The two usage notes: section 5. `--workspace`: below |
| `retry RUN_ID [--force] [--add-dir D] [--usage-review "..."] [--usage-approved "..."] [--workspace W] [--background]` | Only after a failed run marked retryable; refused after a repeated failure |
| `show RUN_ID [--part response]`, `list` | Read records |
| `policy status`, `policy accept --review-note "..."` | Governance consistency check (section 6) |
| `data-auth check --path P --agent AGENT`, `data-auth grant/revoke/list` | Standing data authorisations |
| `doctor AGENT` | Health check (no model call), with the provider brief and which launch paths are ready |
| `doctor AGENT --recheck-break ID [--approved "..."]` | Targeted recheck of a confirmed CLI break: the plan without `--approved`; runs the model only with the user's approval (section 5) |
| `render --page P --out F.png [--query Q] [--size WxH] [--capture canvas --selector S]` | Your own render of a page (no agent involved) |

Exit codes and result fields: [reference/adapter.md](reference/adapter.md). The **semantic exit code**
is the result's `exit_code` (with `outcome`): `0` success, `10` success with limitations, `11` needs
input, `12` policy review required or policy unavailable, `13` incomplete, `2`/`3` usage or policy
refusal, `4`–`8` failures. It decides what you do next (section 5). The **process exit status** is
what the shell and Claude Code's task notifications see (`process_exit` in the result): the same code
by default; with `--background`, `0` for `0`, `10` and `11`, and unchanged for everything else.

**Foreground or background.** A foreground Bash call stops after 10 minutes. For a short consultation
or review, run in the foreground with `--timeout 480` and a Bash timeout of 600000 ms. For
implementation or anything that may take longer, run with `run_in_background: true` **and
`--background`** (the default `--timeout` is 1200 s for Neon, 1800 s for Codex); you are notified when it
ends. The run's start notice on stderr names its records folder; `show RUN_ID --part stdout` shows its
output so far. Meanwhile do your own part of the task. Do not poll.

**Background notifications are not outcomes.** Claude Code labels a background task by its process
exit status alone: anything but 0 is "failed". Without `--background`, a successful run with
limitations (10) or one that needs your input (11) would appear to the user as failed; with it, they
appear as completed, and incomplete work, refusals and genuine failures still appear as failed. Either
way, read the run's printed result (the task's output file) and act on its `exit_code`, `outcome`,
`requirements`, `limitations` and `coordination_alerts` exactly as section 5 says: a "completed"
background task may still need input (11), carry limitations (10) or raise an alert. When you tell the
user how a run went, report its outcome, not the notification's label.

**Rendering.** The agents' terminal sandboxes cannot start a browser. When a task needs an agent to
see what it builds (visual or layout work, a page to check), add `--render` to its `run` (develop
access only; continuations keep it): xagent then runs a render broker for that run, outside the
sandbox, and tells the agent how to request renders; it inspects the PNG images with its own tools.
The broker and its folder `.dcgg-render/` are infrastructure: they exist only during the run, are not
deliverables and are left out of change attribution. You render with `render` under the same checks
and isolation. The result's `render` field summarises the run's requests; refused or failed ones are
in its `render.jsonl`. Sizes go up to 3840 x 2160 in either orientation (default 1280 x 800); an image
is at most 4096 pixels a side, scale included. A rendered image may reach a model smaller than it was
rendered (agy: at most 2000 pixels a side; Codex: 4K unreduced): for detail, capture the element to
inspect. Details: [reference/adapter.md](reference/adapter.md), "Rendering".

**A run continues in its own project.** `continue` and `retry` work only from the run's workspace
(its project folder or a subfolder). From anywhere else the adapter refuses with exit `2`
(`workspace_mismatch`) before launching anything, and the run stays unchanged. If the task you were
given is authorised to continue that run from here, pass `--workspace` with that project's folder as
the task names it. Never copy the recorded path from the run record or the refusal into
`--workspace` to clear it: work out which project the task concerns, and for work in the current
project start a new run.

**Permission after a pause.** This skill's own permission for the adapter command lasts for the turn
in which the skill was loaded. A background run that ends after that turn is handled in a new turn,
where the command needs a persistent settings rule. If the user wants one, ask for exactly this rule,
for this installed adapter: `Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)`, the
command form above with this skill's folder written out as shown (the same as `allowed-tools`). Never
suggest a wildcard path or a rule for another copy of the skill. If the command is refused, do not
work around it with another shell or command form: tell the user that the rule is missing and what
is waiting.

## 4. Procedure

1. **Interpret the request.** Choose the pattern ([reference/patterns.md](reference/patterns.md)):
   who does what, who leads, who reviews, read-only or develop, what is shared. Keep the user's
   objective in their own words.
2. **Pre-flight.** Note which files and data the task will expose. Apply the data rule (section 2).
   Check that nothing reserved is being delegated without the user's reassignment. For complex
   implementation work, the common rule "a plan before substantial changes" applies to whoever leads:
   ask the lead for a plan first, unless the user already agreed one.
3. **Brief.** Use [reference/brief-template.md](reference/brief-template.md). State the role, the
   objective, the scope and file ownership, the context to read, the definition of done and the
   verification expected. Pass decisions and constraints, not your conclusions, when independence
   matters.
4. **Invoke.** Usually `--access develop` (the default) in the project's top folder. Use `read-only`
   when the agent should change nothing (consultation, independent analysis, review).
5. **Handle the result** (section 5) until the task is done or needs the user.
6. **Integrate.** Read the diff (`git status`, `git diff`), run the tests, check the agent's reported
   verification, resolve handovers (review and commit its work, record dependencies), and settle
   disagreements on evidence.
7. **Report to the user** (section 7).

## 5. Handling results and automatic resumption

You are the first point of intervention. Resolve within your authority, then **resume the same
conversation automatically** with `continue RUN_ID --purpose ...`: say what changed and ask the agent
to verify it and continue. Do not wait for the user to tell you to resume an authorised task.

| The result's `exit_code` (not the process status) | What you do |
|---|---|
| `0` success | Integrate and verify. Handle `handovers` (for example review and commit): they are not limitations |
| `10` success with limitations | Read `limitations`, current `requirements` (quality) and `warnings`. Resolve what materially affects the result, then `continue` if the agent should redo part of it |
| `11` needs input | Coordination with you, not automatically with the user. Resolve each current blocking or quality requirement: grant a directory (`continue --add-dir D --purpose requirement-resolved`), do a step for it (fetch something, install a dependency, commit), or answer its question. Refusal that ended its turn (Neon: `denied_actions`, requirement from "agent CLI"): fix the cause, then `--purpose permission-resolved` |
| `12` policy review required or unavailable | Section 6. Then rerun the same command |
| `13` incomplete | Find out why from the reply and transcript summary; `continue` with what it needs, or report |
| `5` timeout, `6`/`8` CLI or agent failure | If `error.retryable`, one `retry RUN_ID`. Otherwise diagnose first. Never loop |
| `6` with `dispatched: false` (`cli_incompatible`, `cli_unverified`, or Codex not signed in) | Nothing was sent. Do not retry and do not switch provider, model or version: tell the user the brief's reason, what remains available and the next action (below) |
| `7` invalid output, `4` CLI not found | Do not retry blindly: run `doctor AGENT`, report to the user |

**Provider brief.** Every `run`, `continue`, `retry` and `doctor` gives a four-line brief per provider
(`provider_brief`; also on stderr): a heading with the CLI version and its recorded baseline, then
Compatibility, Validation coverage, Health and Availability. Relay it to the user once per provider
for each delegation or doctor check, verbatim, even when nothing changed or the launch was refused. Do
not add commentary about unvalidated versions or checks not yet covered: coverage is informational. A
run gives a second brief (`actionable_change: true`) only when compatibility or availability changed
or a break was recorded during it; relay that one too. When a launch is refused before dispatch, add one
short line each for the reason, that nothing was sent, what stays available (the other provider, fresh
starts, other efforts: `unaffected`) and the next action (`next_action`). When the brief has a
`diagnosis` (a held launch, a new break, a failed start; on stderr as `Diagnosis (...)`), relay it
compactly: what changed or failed, the cause and whether it is confirmed or likely, whether anything
was sent, what remains available, the smallest remedy and what needs authorisation. A rename or
relocation it mentions is a
hypothesis: never use another option yourself, and adapting xagent to an interface change needs the
user's authorisation. For a confirmed break (`INCOMPATIBLE`), `doctor AGENT` shows its evidence and
recovery; `--recheck-break ID` without `--approved` shows the plan (test, runs, model, cost), or
`not_testable` when no launch can exercise it (no model call). It calls the model, so run it with
`--approved "<the user's words>"` only after the user approves that plan. Never replay or reroute the
original task yourself.

**Warnings and acceptance.** `PARTLY AVAILABLE` (`doctor` only) means that some kinds of launch are ready
and others held, each with its reason; it is not Restricted Mode. `AVAILABLE WITH WARNING` means the
delegation went ahead without a guarantee or an observation: tell the user which (for example, a read-only
run whose restriction this build does not enforce, with file changes detected afterwards, not prevented;
or file changes that cannot be observed outside a Git repository), so that they can choose another access
level or provider. `CANNOT VERIFY` for a control (exit 6 `cli_unverified`, `next_action` names
`--accept-unverified`): explain what cannot be verified and what is still observed, and ask the user. Only
after the user accepts, rerun that one delegation with `--accept-unverified "<the user's words>"`; the
brief stays `CANNOT VERIFY`. Ask again for a retry or continuation, and never pass it on your own
judgment. It applies to nothing else: not to an interaction that may be broken (an option, a value, a
continuation: a targeted recheck settles that) and not in Restricted Mode. Never grant permissions, switch
read-only to develop, weaken the sandbox or bypass the policy to get round any of these.

**A follow-up answered in another conversation.** The limitation `conversation_mismatch` (with
`requested_conversation_id` other than `conversation_id`) means that continuity cannot be confirmed: the
agent may not have had the earlier turns or the charter. Tell the user, and check the reply before relying on
them. xagent sends no follow-up to such a run and holds further continuations with this CLI build, while new
conversations and the other provider stay available. To go on, start a new run whose brief carries the
context it needs, or offer the recheck plan of the break.

**Restricted Mode (Consultation Only).** `Availability: RESTRICTED — Consultation Only` (with `Control`,
`Core monitoring: UNAVAILABLE` and `Tool isolation: NOT GUARANTEED` under the four lines) means that
the provider's read-only control failed or cannot be verified and file changes here cannot be observed.
Every ordinary delegation through that provider is suspended here: develop, read-only, continuations,
retries and background runs alike. The other provider is not affected, and the state ends when the
conditions change (in a Git workspace, or after a targeted recheck clears the break). Explain this to
the user, with the brief's evidence and what stays available, and offer: a consultation, Claude doing
the work, the other provider, working inside a Git repository, or the recheck plan (`doctor AGENT
--recheck-break ID`, which calls the model only after the user approves it; never run it on your own).
A consultation needs the user's informed acceptance, given for it: tell them first that the CLI's
tools are not isolated, and that xagent only uses the least-permissive profile, grants no directory and
asks the agent, through the charter, to work on text alone. Then:
`xagent run AGENT --consult --accept-consultation "<the user's words>" --brief-file PATH`.

In a consultation, you do every operation and the agent only reasons. You gather the authorised
material, read the files and put what the agent needs into the brief as text (code, diffs, test output,
the relevant project instructions); you evaluate its textual answer, apply any change yourself, run the
commands and tests, verify, and report the limits. Ask it to reason, analyse, review code, advise on
architecture or research, and to return implementations, code and patches as text. Never ask it to
inspect the repository, open a local file, modify files, run tests, install a dependency or commit. For
example: "Review the following Python source, supplied in this message. Identify the defect, explain
its cause and return a proposed correction as text. Claude will apply and test the correction." The
user's acceptance holds for that consultation's conversation: continue it (`continue`, `retry`) without
asking again while xagent carries it (the result's `consultation.accepted_in` names the run it was
given in), and a retry of the same task that failed before it had a conversation carries it too. A
changed task is a new consultation, not a retry. xagent refuses a follow-up when the conditions it was given under changed (another build or
version, a control now failed where it was unverified, a fault it did not cover): then tell the user
what changed and ask again (`--accept-consultation`). A new consultation needs its own acceptance;
usage thresholds keep their own approvals. Never get round Restricted Mode: no direct native CLI call,
no `--access develop`, no additional directories, no rendering. Restricted Mode follows the conditions,
not the conversation. An ordinary conversation that meets it is suspended, whatever its access; with
the user's acceptance you may continue it as a consultation (`continue RUN --accept-consultation`), and
xagent tells the agent in that message that Restricted Mode applies. When the provider recovers, the
conversation is not ended: its next follow-up continues under the ordinary rules, with the
conversation's own access (read-only after a consultation) and the agent told that Restricted Mode has
ended. The consultation's acceptance authorises nothing more: ask the user before any work it had
withheld, and start a new conversation for develop work (a continuation keeps its access). If the
material is too long, shorten it or divide it over follow-ups. A successful consultation clears
nothing and does not restore ordinary delegation.

**Delivery.** Report the run's three states separately: Delegation (`delivery.delegation`: `NOT_SENT`,
`SENT`, `ACKNOWLEDGED`, `UNKNOWN`), Turn (`delivery.turn`: `NOT_STARTED`, `SUCCEEDED`, `FAILED`,
`INTERRUPTED`, `UNKNOWN`) and Task (the run's `outcome`), for example "Delegation ACKNOWLEDGED, Turn
SUCCEEDED, Task needs input". A process exit of 0, an earlier conversation id or a run folder do not
show that the provider completed the turn, and a completed task (`success_with_limitations` included)
is not an accepted deliverable: review it.

**Requirement timing.** Each requirement has an importance (`blocking`, `quality`, `optional`) and a
timing: `current` (needed for the task you assigned) or `future` (needed for a later stage or task).
Only current requirements affect the exit code. Record future ones as dependencies or recommendations
for the next stage, keeping their importance, and include them in your report; a future blocking item
is resolved before that stage starts, not now. An item without a timing tag counts as current, and the
adapter never reclassifies one. If a completed run lists untagged blocking items whose own text clearly
places them in a later stage (a `warnings` hint says when this applies), you may treat them as future:
say so in your report. Do not do that merely to avoid an interruption; when in doubt they are current.
Judge timing against the scope you gave in the brief.

**Moving to the next stage.** Before you brief the next stage of the same task (for example
implementation after planning), go back to the earlier runs' outstanding future requirements
(`requirements[]` with `timing: future`; `xagent show RUN_ID`). Those the new stage needs are now
current: resolve them before or with the brief, and tell the agent which were resolved and which remain
open. The run records hold them; nothing else needs tracking.

**Quality requirements.** A current quality requirement means the agent could go on only with a
workaround that would materially compromise the result: it did the unaffected work and paused the
affected part (exit 11). Resolve it within the existing authorisations (grant access, provide a tool or
data, do the step) and resume the same conversation. A technically equivalent alternative may be adopted
where evidence shows it does not compromise the result: say so to the agent and in your report. Neither
you nor the agent may accept a material reduction in the agreed quality or methodological standards
unless the user has already authorised that trade-off; otherwise put the trade-off to the user. What
needs the user's approval is unchanged.

**Declined actions are visible even after success.** Codex's turn goes on after its CLI declines an
action, so a successful run can carry `denied_actions` and `permission` limitations (basis
`event_stream`). Check whether the result relies on a workaround; if the declined step mattered, do it
or grant what it needed, and continue the conversation.

**What needs the user.** If resolving a requirement needs the user's approval under the common rules or
the user's own instructions (system software, protected environments, credentials, research data outside
an authorisation, a reserved responsibility the user has not reassigned), ask for that specific
operation, and after approval do it and resume automatically. Never use a provider limit as a route
around an organisational rule (for example, doing for the agent a step that needs the user's approval).

**Stop and consult the user** when `coordination_alerts` report `repeated_failure`,
`repeated_requirement`, `no_progress`, `long_chain` or `usage_limit`, when the user cancels, or when a
technical disagreement is significant and unresolved. Rounds are otherwise flexible: one reply round in
peer review is a default, not a limit; continue while exchanges are productive.

**Token usage.** `token_accounting` gives each run's and the conversation's **threshold tokens**:
uncached input + output (cached input excluded, reasoning counted once), the same measure for every
provider, with the CLI's original figures alongside (`processed_total`, `input_cached`, `reasoning`).
Neither CLI counts the native subagents an agent starts, so xagent reads them from the CLI's own records
after each run: `run` and `conversation` are the agent's own figures, `subagents` each subagent's, and
`combined` both together. The thresholds apply to the **combined conversation figure**. When
`combined.lower_bound` is true (a subagent's usage could not be read), the true figure is higher: say
so. These are operational alerts for runaway, looping or unexpectedly heavy work, not a financial cost
or subscription quota: never present them as either. Two tiers:

- **Review** (`usage_review`, the registry's `conversation_threshold_tokens`, 1,000,000 by default):
  before continuing that conversation, assess for yourself the progress made, the work remaining, any
  repetition or looping, and whether further consumption is justified. If it is, continue with
  `--usage-review "<your assessment>"`, which is recorded; if not, stop or change the approach and tell
  the user. No user approval is needed at this tier.
- **Approval** (`usage_limit`, the registry's `conversation_limit_tokens`, 2,000,000 by default): ask
  the user before the conversation continues. Only after the user approves, continue with
  `--usage-approved "<the user's approval, quoted or referenced>"`. Each continuation past this tier
  needs its own approval unless the user raised the limit for the task (`--usage-limit`).

`continue` and `retry` refuse with exit `3` (`usage_review_required` or `usage_approval_required`) when
the note a tier needs is missing; the check uses the conversation's latest recorded figure, so it gates
the next continuation, not a run already working (its time limit is the safeguard there). Never start a
fresh conversation for the same task to get round a threshold: continue the existing one with the note
the tier needs. Start a new one only for a genuinely different task or when the user asks; `run` warns
when an earlier conversation with the same `--label` reached a tier. Task-specific thresholds: when the
user sets them, pass `--usage-alert TOKENS` (review) or `--usage-limit TOKENS` (approval) on the task's
`run`; continuations and retries keep them. Raise `--usage-limit` only on the user's instruction. A
threshold raised on a continuation applies from that run on: it does not replace the note for the
continuation that raises it.

**Cache diagnostics.** `cache_diagnostics` (0.11.0) reads, after each run and read-only, how much of
each model request's input the provider's cache supplied: the request count, cached and uncached input,
the token-weighted hit rate, the **low-cache requests** (under half of the input cached; severely, under
a tenth), the uncached input of those requests, and output, for the run and the conversation, with
unavailable fields marked, and the run's first request (new, or resumed after a pause) apart from the
requests within the run. When you review a usage alert, consider whether low cache use contributed
materially (the alert's `cache` and its last sentence give the share); say so in your assessment and
report. A low-cache request is an observation, not a confirmed cache failure: name no cause the records
do not show. Nothing is subtracted from the threshold figures, and none of it is a cost or quota measure
or corresponds directly to subscription usage.

Distinguish in your notes and report: intentional continuation (follow-up), requirement resolution,
permission interruption, execution failure and retry.

## 6. Governance review

The operating charter (`config/charter.md`) is the framework the user adopts for all agents. Two optional
files of their own, in the Claude configuration folder (`~/.claude`, or `CLAUDE_CONFIG_DIR`), may add to it:

- `CLAUDE.md`: their instructions for you, never sent to an external agent.
- `rules/papercopter-shared.md`, the **shared rules**: their own rules for every agent. You get them from
  Claude Code; xagent sends their text, as reviewed, to every external agent with the charter, and tells
  an open conversation when they have changed or are withdrawn. They may narrow permissions and add
  obligations compatible with the charter. They never widen a permission, reduce an obligation or override
  the charter, which prevails in a conflict. A wish for brevity, a language or a format is yours to meet in
  what you tell the user; an external agent's reply sections stay complete. xagent delivers these rules,
  it does not monitor or enforce them.

Every `run`, `continue` and `retry` first compares all of these, with what the user's files import, with
the last reviewed baseline. If it exits `12` with `policy_review_required`:

1. `policy status`: see what changed (diffs included), then read the changed files themselves. You work
   under the new text from now on; do not rely on this session picking it up by itself.
2. **A first review** (no baseline yet) is the user's adoption of the framework, which you cannot give for
   them. Explain briefly, in plain words, what it settles: you coordinate and are accountable for the
   delivery, and only you change the environment's infrastructure (section 2); an external agent takes
   part only when the user asks for one; every agent decides for itself about its own native subagents
   and their models; external agents have the same operational permissions as you; the data rule is the
   same for every provider; what needs the user's approval; and that they may add shared rules, whose text
   goes to the external agents' providers. Go on only when the user agrees, and quote their words in the
   review note. The adoption authorises no particular delegation, further provider, sensitive data, change
   outside the task or wider permission: each still needs its own request or approval. When an update of
   this skill changed the charter, tell the user what that changes, and get their agreement in the same way
   if it touches one of these points.
3. **A changed CLAUDE.md or changed shared rules:** check them against the charter and this skill. A
   conflict is the user's to settle; until then the charter prevails. The charter is the same for every
   user, so no personal rule goes into it: a rule that every agent should follow belongs in the shared
   rules, and anything else an external agent needs to know goes into its brief. Accepting new or changed
   shared rules, or a file that is `now shared` (even if its text was reviewed before), releases the text
   to the external agents' providers: show it to the user and get their agreement first, unless they have
   just given it.
4. If this skill itself must change, that is yours to do, in its source (the `source` folder in
   `.install-manifest.json` next to this file), never in this installed copy: then reinstall with that
   repository's `tools/install.py`. Writing to an installation under `~/.claude/` needs the user's
   approval: ask for that step, and keep the delegation paused until the updated copy is installed.
5. `policy accept --review-note "<what you checked and changed>"`. Never accept merely because a
   change was detected.
6. Rerun the refused command, and tell the user in your report that a review took place and what it
   changed.

`policy_unavailable` (a policy file that cannot be read, shared rules that are not UTF-8 text, or an
imported file that is missing): do not accept anything; report it to the user and pause the delegation.
Both files are the user's: never create or edit them as part of this, and otherwise only when they ask.

## 7. Shared workspace, Git and reporting

- All agents work in the same workspace by default. Split work by files or modules and name the
  split in the brief. Avoid editing files the agent owns while it runs; do not commit while it runs
  (its run's change attribution compares before and after).
- **Same directories for every agent in a task.** Give each participating agent the additional
  directories the task's shared work needs. When you grant one agent a directory for that work,
  pass it to the others too, with `--add-dir` on their next `run`, `continue` or `retry`.
  `continue` and `retry` keep a run's directories, and add any that your own settings
  (`permissions.additionalDirectories`) authorise since the run started, announcing them to the agent.
- Commits, branches and merges are yours. Commit the agent's work after review, with a body line such
  as `Work by Neon (xagent run RUN_ID).` or `Work by Codex (xagent run RUN_ID).` Separate worktrees are
  optional, for large parallel changes.
- The result's `workspace_changes.attribution` classifies every file that changed during the run
  from the agent's own record: `agent_paths` (a successful structured edit of that exact path),
  `possible_paths` (weaker evidence: a command, folder or report naming it; check before crediting),
  and `other_paths` (no evidence: `unattributed`, or `unknown` when the record is incomplete). A
  change seen during a run is not the agent's by default, and an `agent` file is not shown to be
  solely the agent's work. Do not credit unattributed infrastructure changes to the agent. Changes in
  the additional directories are attributed the same way, per directory, in
  `workspace_changes.additional_dirs`. When agents ran at the same time, `concurrent_runs` and the
  files' `concurrent_claims` name the overlapping runs; `xagent changes RUN_ID...` combines finished
  records per file (shared, ambiguous, agent, possible, unknown, unattributed). Your own changes leave
  no record: they appear as `unattributed`.
- An `out_of_scope_write` limitation (listed in `workspace_changes.outside_scope`) means the agent's own
  record shows a successful write outside the workspace and the additional directories. xagent does not
  block or undo it: check whether it was intended and tell the user. Writes by shell commands are not
  read from their text, so their absence is no proof that nothing was written outside.
- A `governance` limitation with basis `agent_actions` means that the agent's own record shows a change
  inside these folders during a read-only run which the comparison did not show, for example to a file that
  Git ignores. Treat it like any other change in a read-only run.

**Final report to the user** (accountability and explainability): what was done and by whom; how it
works; why the main decisions were made, with alternatives and trade-offs; how the parts relate; what
was verified, how and by whom; limitations, assumptions and open issues; effect on their environment;
decisions needed from them. Include the run ids, model, time and tokens used (`token_accounting`: threshold tokens per run and
conversation, the agent's own and with its native subagents (`combined`), whether the subagent figures
are complete, and the processed total where it helps; `timing`).
Explain in accessible terms without losing accuracy. Present the agent's conclusions faithfully, mark
where you disagree and why. The user's wishes for a short answer, a language or a format are yours to
meet, here and in the deliverable: never ask an agent for thinner reply sections, which are evidence.
