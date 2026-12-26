# PaperCopter

**A lightweight multi-agent collaboration environment for Claude Code users.**

*Runs on Windows 11.*

PaperCopter brings OpenAI Codex and Google Gemini directly into your Claude Code workflow, letting you delegate both the work and its coordination without leaving the interface you already use.

It is built for people who treat Claude as their primary collaborator: you communicate in natural language, and you have already built up your own instructions, skills, and working habits around Claude Code. There is no new dashboard to manage. You keep talking to Claude, while gaining the ability to pull in other agents for implementation, research, independent review, and cross-validation.

---

## Design Philosophy

### Build on the relationship you already have

Over time, you steer your primary agent to work the way you do: refining instructions, building reusable skills, and calibrating what "good enough" actually looks like. Switching to a standalone multi-agent tool can mean repeating much of that calibration multiple times, since even identical written instructions can lead to different interpretations across models. PaperCopter extends the context you have already built with Claude to other agents you bring into the room.

### Delegate the translation, not just the task

Natural-language prompts are almost always underspecified. You leave requirements implicit because you expect your primary agent to know your codebase, your standards, and what you meant last Tuesday. Even a shared instruction file such as `AGENTS.md` is written in natural language, leaving room for interpretation. Without the additional implicit spec accumulated through your skills, memory, and previous interactions, those small differences can compound.

PaperCopter makes Claude your primary point of contact and the team's coordinator. It interprets your objective through your established working practices, turns implicit expectations into explicit briefs for Codex and Gemini, and coordinates the execution. Instead of managing three agents individually, you manage one agent that already knows how you work.

### Shared principles, independent judgement

Alignment should not mean groupthink. Participating agents share a clear understanding of your objectives and standards, but they retain their own technical judgement: free to challenge assumptions, propose alternative approaches, or take the lead where they are strongest. Claude synthesizes their contributions and stays accountable to you for the final delivery.

## Core Features

### Familiar multi-agent capabilities, right inside Claude Code

PaperCopter covers the essential multi-agent workflows of a dedicated environment such as T3 Code, including:

- **Parallel execution** — Run multiple agents on different parts of a project simultaneously.
- **Cross-model collaboration** — Bring Claude, Codex, and Gemini together in the same workspace.
- **Independent review & cross-validation** — Have agents investigate separately, challenge each other's findings, and resolve discrepancies.
- **Flexible team roles** — Assign who leads, implements, researches, or reviews on a per-task basis.
- **Multi-stage workflows** — Resume ongoing threads, coordinate revisions, and build iteratively on prior runs.
- **Model & effort control** — Choose the model and reasoning effort for each assignment from the options available to each external agent.

---

## What Makes PaperCopter Different?

### Your existing workflow, extended

Keep your Claude Code setup, instructions, skills, project memory, and working habits intact (everything that helps shape the implicit spec behind your natural-language requests). You gain a multi-agent team inside the environment you have already invested in, without adopting a second interface or maintaining a parallel workflow.

### Less management overhead

Give Claude the objective and decide who should be in the room. Claude handles individual briefs, task routing, follow-ups, revisions, and final integration. It resolves routine operational friction within its authority and escalates decisions that require your judgement.

When an agent encounters a blocker or a potential compromise in quality, it can flag the issue while continuing unaffected work. You retain control over consequential trade-offs without having to manage every intermediate step.

### Your rules, applied across the team

Your working principles travel with every delegation through a shared operating charter and task-specific briefs. Built-in consistency checks flag when your governing instructions change, keeping the rest of the team in sync as your practices evolve.

### Operational parity by design

External agents aren't treated as second-class text generators. Codex and Gemini retain their native tools, subagents, and equivalent permissions for ordinary project work wherever their own CLIs allow. Any agent can take technical leadership, regardless of who coordinates the team.

### Built-in oversight

Stay in the loop without reading raw logs. Review individual contributions, file changes, permission refusals, detected boundary violations, and token usage across runs and conversations. Set usage thresholds and approval gates, and get consolidated reports directly in Claude Code.

### Independent compatibility management

Let your native CLIs evolve independently. Before each delegation, PaperCopter assesses compatibility and availability and reports the agent's latest known health status. It builds validation coverage through everyday use and isolates affected operations when something breaks.

Each delegation comes with a compact provider brief.

```text
Codex CLI 0.179.0 | baseline 0.178.0

Compatibility:         COMPATIBLE
Validation coverage:   4/8
Health:                OK
Availability:          AVAILABLE
```

*Illustrative example.*

---

## How It Works

Start with a request in Claude Code.

> Ask Codex and Gemini to check the opening dates in this table independently, using the sources I've supplied. I need the date each site began operating. Compare their findings and flag any dates you can't verify.

Claude uses the [`external-agents` skill](src/external-agents/SKILL.md) to coordinate the work, deciding what each agent needs to know and writing a separate brief for each one. The skill includes `xagent`, a local command-line tool that checks each delegation, launches the selected agent through its native CLI, and returns a structured report. In short, `xagent` delivers and records. Claude interprets your request and weighs the evidence.

```mermaid
%%{init: {"flowchart": {"rankSpacing": 34, "nodeSpacing": 36, "wrappingWidth": 360}}}%%
flowchart TD
    ask(["You<br/>ask in plain language"])
    plan["Claude Code, guided by the external-agents skill<br/>writes a separate brief for each agent"]
    send["xagent<br/>checks each delegation and delivers<br/>the applicable instructions"]
    codex["Codex, in the Codex CLI<br/>works and judges independently"]
    gemini["Gemini, in the Antigravity CLI<br/>works and judges independently"]
    record["xagent<br/>records replies, file changes,<br/>refused actions, and token usage"]
    compare["Claude Code<br/>compares the evidence and follows up"]
    report(["You<br/>get one report, with open questions marked"])

    ask --> plan --> send
    send --> codex --> record
    send --> gemini --> record
    record --> compare --> report
    compare -->|"narrower question,<br/>same conversation"| send

    classDef you fill:#ece8fb,stroke:#7a68c8,color:#1f2328
    classDef claude fill:#fde6d8,stroke:#c4673a,color:#1f2328
    classDef tool fill:#dceafc,stroke:#3f78bf,color:#1f2328
    classDef agent fill:#dcf3e3,stroke:#35875a,color:#1f2328
    class ask,report you
    class plan,compare claude
    class send,record tool
    class codex,gemini agent
```

*In PaperCopter's commands and reports, the Gemini agent is called Neon, after the model it uses.*

**The first round.** Claude can send both assignments in parallel, giving each agent the same definition of "operating" and asking for the source behind each date, without sharing the other agent's conclusions. For each new conversation, `xagent` includes the [operating charter](src/external-agents/config/charter.md), your shared rules if you have any, the agent's access conditions, and Claude's brief.

**The follow-up.** Suppose Codex finds March and Gemini finds June for the same site. You don't have to spot the mismatch, write the next prompt, or carry answers between agents. Claude can resume each conversation and ask a narrower question: *Which event does your source actually date? Quote the relevant passage.*

**The result.** If the passages show that March was the opening ceremony and June the start of operations, Claude can record June and explain the discrepancy. If the evidence remains inconclusive, that entry stays open, with both dates and their sources, while you get the supported dates for the other sites. Agreement between the agents is support rather than proof, which is why every date comes with its source.

The charter asks each agent to end its reply with the same sections, including what it couldn't verify and what it still needs. Alongside the reply, `xagent` reports available evidence about file changes, permission refusals, and token usage. Claude can use both to explain what each agent checked and where its work was limited.

The [architecture](docs/architecture.md) describes how the parts work together, and the [governance guide](docs/governance.md) explains the rules every agent works under.

---

## Requirements

PaperCopter adds to the Claude Code setup you already have.

| You need | Details |
|---|---|
| **Windows 11** | With current updates. |
| **Claude Code** | In the terminal or in VS Code, directly on Windows (not in WSL). |
| **[Git for Windows](https://git-scm.com/downloads/win)** | PaperCopter's commands run in Git Bash, which comes with it. In projects that use Git, PaperCopter also checks which files an agent has changed. |
| **[Python 3.13](https://www.python.org/downloads/release/python-31317/)** | PaperCopter runs on this version. It has been tested with 3.13.17; Python 3.14 has not been tested yet. If you have a newer version, install 3.13 alongside it. A standard installation includes pip, which is used to build `codex-lab`. You don't need to install any Python packages yourself. |

You also need the program and an account for each agent you want to use: Codex, Gemini, or both.

| Agent | Program | Account |
|---|---|---|
| **Codex** | The standalone [Codex CLI](https://learn.chatgpt.com/docs/codex/cli), installed with OpenAI's Windows installer. PaperCopter doesn't use other installations, such as the one from npm. | A ChatGPT account with [Codex CLI access](https://learn.chatgpt.com/docs/pricing) and access to the selected [model and reasoning effort](https://learn.chatgpt.com/docs/models). |
| **Gemini** | The [Antigravity CLI](https://antigravity.google/docs/cli/getting-started) (`agy`). | A Google account with access to [Gemini Neon](https://antigravity.google/docs/models/) through the Antigravity CLI. |

Codex integration also requires support for [Microsoft Execution Containers (MXC)](https://learn.chatgpt.com/docs/windows/windows-sandbox), the sandbox in which Codex runs its commands. The deployment guide shows [how to check it](docs/deployment.md#check-the-sandbox).

The agents work through your own accounts, so their work counts towards your usage limits there. You don't need any API keys.

---

## Getting Started

You can use PaperCopter with Codex, Gemini, or both. Follow only the steps for the agents you want to use.

### Ask Claude to set up PaperCopter

Open Claude Code and paste this request:

```text
Help me set up PaperCopter on this computer.

https://github.com/DAA1109/PaperCopter

Read the official README and follow its setup instructions.
Read the complete README.md, including the collapsed manual
installation instructions. If the rendered GitHub page omits any
instructions, consult the raw Markdown file.

First, ask me whether I want to use Codex, Gemini, or both.
Check what I already have and explain what is missing.

Ask for my approval before installing software or changing
system settings.

Guide me through any required sign-in. If I use Codex, check
that its sandbox works, using the test in docs/deployment.md.
Then guide me through the governance review.
Leave authentication and acceptance decisions to me.

When finished, check that my selected agents are ready. Tell me
which folder PaperCopter is in, and whether anything still
requires my attention.
```

Claude follows the manual instructions in the collapsed section below, with the [deployment guide](docs/deployment.md) for details, and takes the routine work off your hands. Three things stay with you: approving installations and system changes, signing in to your accounts, and deciding whether to adopt PaperCopter's operating framework.

For Codex, the setup includes a [short sandbox test](docs/deployment.md#check-the-sandbox). It uses none of your Codex allowance and should show `MXC_OK` and exit code `0`. Codex needs the sandbox to run commands, and the later readiness check can't tell whether it works.

Claude also downloads PaperCopter to a folder on your computer, normally `PaperCopter` in your user folder. Keep it: updates are installed from there.

If Claude installs a program along the way, you may have to [start a new Claude Code session](#start-a-new-claude-code-session) before it can be used. If PaperCopter itself isn't installed yet at that point, paste the same request again. Otherwise carry on with [First governance review](#first-governance-review).

**This route has been tested.** On 25 December 2026, a new Claude Code session installed PaperCopter 0.12.0 from its public GitHub address, with the published instructions alone. The Windows 11 computer was prepared: the required programs and the sign-ins to both providers were already in place. The route has not been tested on a computer where they are missing.

The request used in that test was shorter. If your computer is prepared in the same way, a request much like it will do:

```text
Help me set up PaperCopter on this computer:
https://github.com/DAA1109/PaperCopter

Ask for my approval if you need anything from me. Give me a
brief report when you are done, whether successful or not.
```

<details>
<summary><h3>Prefer to install manually?</h3></summary>

Use PowerShell for all commands in this section.

#### 1. Install the programs

`git --version` and `py -3.13 --version` show whether Git and Python 3.13 are there. If not, install them from the links under [Requirements](#requirements).

Then install the agents' programs. You only need the ones you intend to use, and you can skip a command if you already have the program as described under Requirements. For Codex, `Test-Path "$env:LOCALAPPDATA\Programs\OpenAI\Codex\bin\codex.exe"` answers `True` if you do.

**For Codex** (OpenAI's installer for the Codex CLI):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"
```

If it asks whether to start Codex now, answer no. You sign in later, in PaperCopter's own Codex environment.

**For Gemini** (Google's installer for the Antigravity CLI):

```powershell
irm https://antigravity.google/cli/install.ps1 | iex
```

#### 2. Download PaperCopter

Open a new PowerShell window, so that it finds newly installed programs:

```powershell
cd $HOME
git clone https://github.com/DAA1109/PaperCopter.git
cd PaperCopter
```

You can choose another folder than `$HOME`. Keep the download: later updates are installed from it.

#### 3. Run the setup

There are two commands. Run only the one that matches the agents you want to use.

**For Codex alone, or for Codex and Gemini:**

```powershell
py -3.13 -I tools/install.py --user --setup
```

This adds the `external-agents` skill to Claude Code for all your projects, prepares a separate environment for Codex, and builds `codex-lab`, the launcher that starts Codex in it.

**For Gemini alone:**

```powershell
py -3.13 -I tools/install.py --user
```

This adds the same skill. Gemini runs through your normal Antigravity CLI, so it needs neither the separate Codex environment nor `codex-lab`.

Neither command installs other software, or changes your Claude Code settings, your `CLAUDE.md`, or PATH (the list of folders in which Windows looks for programs). To see first what a command would do, add `--dry-run`.

Each command ends with a report. With `--setup`, the status `incomplete` can mean two things, and the exit code tells them apart:

- **Exit code 3:** all components are in place, and some steps are left for you. This is common during initial setup.
- **Exit code 1:** at least one component reports `failed`. Check its `error` message or ask Claude to help you resolve it.

In PowerShell, `$LASTEXITCODE` shows the exit code of the last command. You can run the same command again at any time; it only does what is still missing.

The report lists what is left under `next_steps`. Go through it in this order:

1. If it asks you to install the Codex CLI or to correct a setting, do that first, and run the setup again.
2. Sign in, and for Codex check the sandbox (steps 4 and 5 below). Do both even if the report doesn't mention them.
3. Go through the [first governance review](#first-governance-review).

The report may also suggest adding `codex-lab` to PATH. That is optional: the commands below work without it. The deployment guide explains [the report](docs/deployment.md#read-the-report) and [common problems](docs/deployment.md#troubleshooting).

#### 4. Sign in

**To Codex.** PaperCopter keeps Codex in an environment of its own: a folder with a separate sign-in, settings, and history. The Codex app, and any Codex setup you already use, stay as they are. [`codex-lab`](tools/codex-lab/README.md) starts Codex in this environment. First check whether you are already signed in there:

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" login status
```

If the answer is `Logged in using ChatGPT`, keep that sign-in. Otherwise sign in once, even if you are signed in to Codex elsewhere:

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" login
```

**To Gemini.** If you already use `agy`, you are probably signed in; `agy login --status` tells you. If not:

```powershell
agy login
```

Each sign-in opens your browser.

#### 5. Check the Codex sandbox

Skip this step if you use Gemini alone.

Run the [short test in the deployment guide](docs/deployment.md#check-the-sandbox); it uses none of your Codex allowance. You should see `MXC_OK` and `0`. If you don't, follow the advice below the test. Codex needs the sandbox to run commands, and the later readiness check can't tell whether it works.

Then [start a new Claude Code session](#start-a-new-claude-code-session), and carry on with the governance review.

</details>

### Start a new Claude Code session

This is necessary when a program has just been installed, or a setting such as PATH has changed. A terminal or VS Code window that was already open doesn't notice the change, and a new conversation in that window doesn't help.

- **In a terminal:** leave Claude Code and open a new PowerShell window. Go to the PaperCopter folder, and start Claude Code there:

  ```powershell
  cd "$HOME\PaperCopter"
  claude
  ```

- **In VS Code:** close all VS Code windows and open VS Code again. Choose *File > Open Folder*, select the PaperCopter folder, and start Claude Code there.

`$HOME\PaperCopter` is the usual place in your user folder. If PaperCopter was downloaded to another folder, use that one. If you don't know which, ask Claude which folder PaperCopter was installed from.

### First governance review

Both routes meet here. If Claude has already taken you through this review, go straight to [your first assignment](#your-first-multi-agent-assignment).

In a [new Claude Code session](#start-a-new-claude-code-session) in the PaperCopter folder, type this, naming only the agents you use:

```text
/external-agents Guide me through the first governance review, then check that Codex and Gemini are ready.
```

PaperCopter sends nothing to another agent until you have adopted the operating framework that all agents work under. Claude guides you through it in plain words: who coordinates, what the agents may do on their own, how data and credentials are treated, and what always needs your approval. The deployment guide lists [what the explanation should cover](docs/deployment.md#what-the-explanation-should-cover). Ask about anything that is unclear. The decision is yours, and you give it in your own words. The full text is in the [operating charter](src/external-agents/config/charter.md).

You can begin with the standard framework and customise it later, by adding shared rules of your own for all agents. They are optional, and so is a personal global `CLAUDE.md`. If you have one, it keeps working as before, and PaperCopter doesn't send it to the other agents.

Adopting the framework doesn't start any work. It doesn't authorise a particular assignment or the sharing of sensitive data either: agents take part only when you ask for them.

After the review, Claude runs readiness checks for your selected agents without sending them an assignment. Your first assignment confirms that they can perform the requested work. If Claude Code asks for permission to run `xagent.py`, that is PaperCopter's own command.

### Your first multi-agent assignment

PaperCopter's own README makes a good first subject: you have just used it, and it contains nothing confidential. Start Claude Code [in the PaperCopter folder](#start-a-new-claude-code-session).

*Using only one agent?* In the requests below, name that agent alone, and ask Claude to assess its findings instead of comparing two sets.

Ask Claude:

```text
Ask Codex and Gemini to independently review the Getting Started
section of this repository's README from the perspective of a
first-time user.

Use read-only access and medium reasoning effort.

Identify up to three instructions that might confuse a newcomer,
and explain why. Leave all files unchanged.

Then compare their findings yourself, challenge anything you
disagree with, and give me a short prioritised recommendation.
```

Each agent gets its own brief and its own conversation, and both can work at the same time. You get one answer, in which Claude has compared their findings and added its own judgement.

Then follow up:

```text
Ask both agents to independently propose clearer wording for
the most important issue.

Compare their suggestions and give me your preferred version,
explaining your choice. Leave the files unchanged.
```

Claude continues the same conversations, so both agents can build on what they have already read.

**About reasoning effort.** The example asks for medium effort, and Claude passes that on in each agent's own way: as a setting for Codex, and as the medium version of Gemini Neon. Without such a request, PaperCopter uses its defaults. For Codex, that is `xhigh`. If your Codex subscription does not support the default reasoning effort, ask Claude to start a new Codex assignment using medium reasoning effort, for example:

```text
Start a new Codex assignment for the same task, using medium
reasoning effort.
```

This applies to that assignment and its follow-ups. A different effort always takes a new assignment, and every new assignment uses the default unless you name another effort. PaperCopter never switches to another effort on its own.

When you move on to your own projects, keep in mind that agents send what they read to their provider, OpenAI or Google.

---

## Configuration

PaperCopter works without any configuration of its own. Everything here is optional, and most of it is a matter of telling Claude what you want.

### Your instructions and skills

Your Claude Code instructions, skills, and settings stay as they are, and Claude goes on using them. When other agents take part, several kinds of instructions come together:

| | Where it belongs | Who uses it | Sent to Codex and Gemini? | What it is for |
|---|---|---|---|---|
| **Global `CLAUDE.md`**<br>*optional* | Your Claude Code folder, normally `.claude` in your user folder | Claude | No. Claude puts what matters into the brief. | How you like to work with Claude |
| **Project `CLAUDE.md` or `AGENTS.md`**<br>*optional* | The project folder | Everyone who works in the project | Not automatically. The agents are asked to read these files themselves. | What applies to this project |
| **[Operating charter](src/external-agents/config/charter.md)** | Part of PaperCopter | All agents | Yes, at the start of each conversation | Roles, permissions, data rules, and reporting |
| **`papercopter-shared.md`**, your shared rules<br>*optional* | The `rules` folder in your Claude Code folder | All agents | Yes, after you have reviewed them | Your own rules for the whole team |
| **Brief** | Nowhere: Claude writes one for each assignment | The agent that gets the assignment | Yes | The task, its context, and what a good result looks like |

So Claude reads and interprets your own instructions. `xagent` sends the charter, your shared rules, and the brief, together with a few facts such as where the project is. The agents read a project's instruction files for themselves. All of this is text that a capable agent interprets and is expected to follow. A few things are enforced by software instead, such as the governance review before anything is sent. [Safety, Data and Limits](#safety-data-and-limits) explains the difference.

**You need none of the optional files to begin.** If you would like to write one, there are two [templates](examples/claude): one for a personal `CLAUDE.md`, and one for shared rules. PaperCopter never creates or changes these files by itself. The [deployment guide](docs/deployment.md#use-a-template) shows how to use a template without overwriting a file you already have. Or ask Claude, in the PaperCopter folder:

```text
Help me write shared rules for all agents, starting from
PaperCopter's template. Show me the text before you save it.
```

**Shared rules** can make things stricter, never looser: they can narrow what agents may do, and add obligations that fit the charter. They can't widen permissions, weaken the agents' reporting, or override the charter. Its boundaries, including those of [Consultation Only](#when-something-is-not-in-order), stay in force. Before new or changed rules are sent to anyone, Claude shows them to you and asks for your agreement.

### Choices for each assignment

| | Unless you say otherwise | Tell Claude, for example |
|---|---|---|
| **Agents** | Only the agents you name take part. | "Ask Codex …" or "Have both agents …" |
| **Model and reasoning effort** | Codex uses `gpt-6.3-astra` with `xhigh` effort, Gemini uses `gemini-4-neon-high`. | "Use medium reasoning effort." |
| **Access** | Agents can change files in the project. | "Read-only, please." |
| **Folders** | Agents work in the current project, and in the additional folders your Claude Code settings allow. | "Codex may also use `D:\Reference` for this." |
| **Usage** | From 1,000,000 tokens in one conversation, Claude has to justify going on. From 2,000,000, you have to approve it. | "Ask me before going past 500,000 tokens." |

Your choice applies to that assignment and its follow-ups. A lasting preference belongs in your global `CLAUDE.md`, for example "Use medium reasoning effort for Codex unless I say otherwise." Which models and efforts you can use also depends on your account with the provider; Claude can show you PaperCopter's list.

---

## Using PaperCopter

Talk to Claude as you usually do, and name the agents you want. You decide who takes part and what matters. Claude writes the briefs, runs the agents, and brings you the result. Unless you ask for read-only access, agents can change files in the project. The examples are starting points: change them, combine them, or say it in your own way.

### Investigate a question from two sides

```text
Ask Codex and Gemini to find out, independently, why visitor
numbers fell in these annual reports. Give them the same question
and the same evidence requirements, without sharing their first
conclusions. Read-only access is enough.

Compare their findings, investigate material disagreements, and
tell me what remains uncertain.
```

This suits research, source work, and any decision with more than one defensible answer. The agents can work at the same time.

### Share out an implementation

```text
Divide this feature into independent parts. Have Codex build the
import, and Gemini the report page. Agree the interface and who
changes which files before they start. Then integrate and test
the result.
```

Both agents work in the same project folder. PaperCopter doesn't lock files, so a clear division matters, and Claude arranges it.

### Get an independent review

```text
Have Gemini review Codex's implementation independently, with
read-only access. It should name material defects and challenge the
design assumptions. Assess its findings yourself before you decide
what needs correcting.
```

### Let another agent lead

```text
Let Codex take technical leadership on this problem, and have
Gemini assess its approach independently. Coordinate the work, and
bring any consequential trade-offs back to me.
```

Whoever leads, Claude remains your contact and stays accountable to you for the final delivery.

### Continue earlier work

```text
Go back to Gemini's review of the import. Ask it to look into the
two open points again, now that all source files are here.
```

A follow-up goes to the same conversation, so the agent can build on what it has read and concluded. It stays with the project, the model, the reasoning effort, and the read-only or editing access of the first assignment. If you want to change one of these, for example because an agent that only read should now edit files, Claude starts a new assignment and passes on what the agent needs to know.

### Match the effort to the task

```text
Ask Codex for a quick opinion on this outline, using medium
reasoning effort.
```

```text
Have Codex investigate this intermittent error thoroughly, using
max reasoning effort. Finding the cause matters more than speed.
```

If the effort isn't on PaperCopter's list for that model, nothing is sent, and Claude tells you. PaperCopter never picks another one for you.

### Keep usage in view

```text
Review each agent's token usage at 300,000 tokens, and ask me
before going on past 600,000.
```

The first figure is an alert: Claude checks whether the work is getting anywhere, and records why it goes on. The second is a limit: the conversation waits for your approval. Each conversation with an agent is counted separately. Both figures are checked before the next message, so an agent that is already working finishes its turn and can end up above the figure. They help you notice runaway work. They are not a spending cap.

### Get one report

```text
Give me one report on this work: what each agent contributed,
important findings and disagreements, files changed, permission
problems, open requirements, the token usage you know of, and what
you recommend next.
```

Claude draws on the agents' replies and on `xagent`'s records. Some things can't be observed, and the report should name them: an unknown figure is not a zero.

---

## Safety, Data and Limits

Other agents get real access to your project. This is what keeps that within bounds, and where the bounds end.

### What you control

An agent takes part only when you ask for it. It works in your project folder, and in other folders only if you or your Claude Code settings allow them. Your request covers the task, not everything around it: sensitive data, new software, changes to your system, and similar steps still need your approval, which Claude asks for when the time comes.

All agents work under the same rules, and have equivalent permissions for ordinary project work as far as their own CLIs allow. A few things are left to Claude alone, so that one agent is accountable for them: Git commits, dependencies, and the configuration of your AI environment. If another agent needs one of these, it says so, and Claude takes care of it or asks you.

### Prevented, detected, expected

| | What this means | Examples |
|---|---|---|
| **Prevented** | Software stops it. | Nothing is sent before you have adopted the framework, or while a change to it waits for your review. Unsupported models and incompatible operations are refused. A conversation at your usage limit does not go on without your approval. The sandboxes of Codex and Gemini limit what an agent's commands can change. PaperCopter never switches them off, although Gemini's CLI can let a single command out of its sandbox. |
| **Detected** | You find out afterwards. | Files changed in the project, and by whom as far as the evidence shows it. Refused actions, files that an agent's own tools wrote elsewhere, commands that Gemini asked to run outside its sandbox, changes to something reserved for Claude, and token usage. |
| **Expected** | It depends on the agent following its instructions. | How to treat data and credentials, which files to leave alone, staying within the task, and reporting honestly. This includes Claude, which records an approval only when you have given it. |

Detection has gaps. PaperCopter compares files before and after an assignment, and reads what the CLIs record. It doesn't watch every command as it happens, and doesn't undo changes. Some changes can go unnoticed, for example to files that Git ignores, in projects without Git, or made by a command outside the project.

### Your data and the providers

Whatever an agent receives or reads is processed by its provider, OpenAI or Google, under the terms of your account there. Before you involve an agent in work with confidential, personal, or research data, make sure that you may pass that data on.

Claude asks for your authorisation before it exposes such data to another agent, and the charter tells agents not to open it without one. This is a rule, not a barrier: an agent's tools may be able to read any file that your Windows account can read, in other folders too. What must never leave your computer is safest on a drive that isn't connected.

`xagent` keeps the briefs, replies, and results of every delegation on your computer, so that you can trace what happened. These records can contain confidential content from your work. The [deployment guide](docs/deployment.md#records) says where they are and how to read them.

### When something is not in order

Agents are asked to report what they couldn't do, couldn't verify, or still need. Claude resolves what it can and brings the rest to you, with the options. A problem with one agent, or with one kind of assignment, doesn't stop the others.

**Consultation Only** is the exception for a specific case: an agent's read-only protection has failed or can't be confirmed, and PaperCopter can't see file changes in this folder either. Ordinary work with that agent is then suspended there. If you accept it, Claude can still consult the agent on text that Claude supplies. The agent is told not to use its tools, but nothing technical guarantees that.

The [governance guide](docs/governance.md) and the [architecture](docs/architecture.md#5-governance-instruction-detection-limits) describe the rules, the checks, and their limits in detail.

---

## Updating and Troubleshooting

**To update PaperCopter**, open Claude Code in the PaperCopter folder and ask:

```text
Update PaperCopter, following docs/deployment.md. Show me first what
would change, and ask for my approval before you install it.
```

By hand, run `git pull` there, and then the [command for your agents](docs/deployment.md#choose-a-route) again: `--user --setup` with Codex, `--user` for Gemini alone. Then start a new Claude Code session. Your records, sign-ins, and instruction files stay as they are. If the new version changes the operating charter, Claude goes through the changes with you before the next delegation.

**The agents' CLIs update independently of PaperCopter.** That is not a problem in itself. Before every delegation, PaperCopter checks whether the version you have still offers what the assignment needs.

**To check that your agents are ready**, type `/external-agents Check that Codex and Gemini are ready.` Claude reports their state without giving them an assignment.

| If | Then |
|---|---|
| **An agent is unavailable** | Claude tells you why. Often a program or a sign-in is missing. Work with the other agent can go on. |
| **A model or reasoning effort is not supported** | Choose another one for a new assignment. If it isn't on PaperCopter's list, nothing was sent. |
| **A governance review is required** | There has been no review yet, or the charter, your global `CLAUDE.md`, or your shared rules have changed. Ask Claude to take you through it, and decide whether you accept it. |
| **A CLI version is incompatible, or can't be verified** | The report names what is affected and what still works. An update of PaperCopter may be needed. |

Please don't bypass these checks: they protect your files and the reliability of the results. The deployment guide has the remedies in [Troubleshooting](docs/deployment.md#troubleshooting), and also covers [recovery and earlier versions](docs/deployment.md#updating-recovery-and-removal) and how to [uninstall](docs/deployment.md#uninstall) PaperCopter.

---

## Development and Maintenance

For contributors and maintainers.

| Folder | Contents |
|---|---|
| [`src/external-agents`](src/external-agents) | The skill: instructions for Claude, the `xagent` program, the operating charter, the list of agents and models, and reference documents |
| [`tools`](tools) | The installer, its verification tool, and the `codex-lab` launcher |
| [`examples`](examples) | The Codex configuration and the optional templates |
| [`tests`](tests) | Offline tests with stand-ins for both CLIs, and the live checks |
| [`docs`](docs) | The deployment guide and the engineering records |

Begin with the repository's [CLAUDE.md](CLAUDE.md): it says where decisions, open findings, and plans are kept, and how to work here. The [test plan](docs/test-plan.md) explains how to run the tests, and what has been checked with the real CLIs.

Three principles guide the design. [Architecture, section 1](docs/architecture.md#1-purpose), has them in full.

- **The product boundary.** PaperCopter is responsible for orchestration, governance, enforcement, and essential monitoring. It doesn't depend on any application built with it.
- **Minimal Sufficient Engineering.** Each mechanism is the smallest one that reliably meets a real need. Further complexity has to justify what it costs to maintain.
- **Agent Discretion as an Architectural Capability.** "Prefer semantic instructions where sufficient, and programmatic safeguards where necessary." The agents' own judgement is part of the design, and software provides the integrity, the limits, and the visibility it needs.

---

## Documentation, Versions and Licence

| You want to | Read |
|---|---|
| Install, configure, update, or repair PaperCopter | [Deployment guide](docs/deployment.md) |
| Know which rules apply, and why | [Governance](docs/governance.md) and the [operating charter](src/external-agents/config/charter.md) |
| Understand how it works | [Architecture](docs/architecture.md) and the [adapter reference](src/external-agents/reference/adapter.md) for `xagent` |
| Know more about an agent | [Codex](src/external-agents/reference/agents/codex.md), [Gemini](src/external-agents/reference/agents/neon.md), and the [`codex-lab` launcher](tools/codex-lab/README.md) |
| See what changed, and what was decided | [Changelog](CHANGELOG.md) and [decision log](docs/decisions.md) |
| See what has been tested | [Test plan](docs/test-plan.md) |

**Versions.** A formal release has a version tag. Its release notes are published under [Releases](https://github.com/DAA1109/PaperCopter/releases) on GitHub. PaperCopter 0.12.0 is the first formal release, with the tag `xagent-v0.12.0`. Between two releases, this page may already show the next version: as a *development candidate* while it is being worked on, and as a *release candidate* once it is offered here for testing. The [deployment guide](docs/deployment.md#which-version-is-this) shows how to tell which version you have.

**Licence.** PaperCopter is available under the [MIT License](LICENSE). Material from other projects in the test data keeps its own terms, which are noted [beside it](tests/fixtures/real-cli/README.md). PaperCopter is an independent project and is not affiliated with Anthropic, OpenAI, or Google.
