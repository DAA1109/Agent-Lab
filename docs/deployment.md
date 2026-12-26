# PaperCopter deployment guide

How to install, configure, update, repair, and remove PaperCopter on Windows 11. This guide is for users, and for Claude Code sessions that help them; a few [rules for such a session](#if-you-are-claude-code-helping-a-user) are in the overview. For a first installation, [Getting Started](../README.md#getting-started) in the README is the shorter route. The details are here.

| Section | What it answers |
|---|---|
| [Overview](#overview) | What are the parts, where are they, and who looks after them? |
| [Prerequisites](#prerequisites) | What do I need, and do I have it already? |
| [Installation](#installation) | Which command do I run, what does it change, and what does its report mean? |
| [Codex environment and launcher](#codex-environment-and-launcher) | Why does Codex get an environment of its own? How do I sign in, check the sandbox, and update the CLI? |
| [Governance review](#governance-review) | What do I adopt, what is sent to whom, and when is another review needed? |
| [Models, reasoning effort and usage](#models-reasoning-effort-and-usage) | What can I choose, and what can PaperCopter confirm afterwards? |
| [Records](#records) | What is kept on my computer, and how do I read it? |
| [Updating, recovery and removal](#updating-recovery-and-removal) | How do I change versions, recover from a failure, or uninstall? |
| [Troubleshooting](#troubleshooting) | What does this message mean, and what do I do about it? |

**Conventions**

- Commands are for PowerShell, in the downloaded PaperCopter folder, unless the text says otherwise.
- `%USERPROFILE%` is your user folder, and `%LOCALAPPDATA%` is `AppData\Local` inside it. In PowerShell they are written `$env:USERPROFILE` and `$env:LOCALAPPDATA`.
- `<Claude folder>` is Claude Code's configuration folder: `%USERPROFILE%\.claude`, or the folder that `CLAUDE_CONFIG_DIR` names if you have set that variable.
- In PaperCopter's commands and reports, the Gemini agent is called `neon`.
- *PATH* is the list of folders in which Windows looks for programs.
- Where a command starts with `codex-lab`, use its [full path](#what-codex-lab-is-for) unless its folder is on your PATH.

## Overview

PaperCopter adds other agents to the Claude Code you already use. At its centre is a *skill*: instructions that Claude Code loads when you ask for another agent. The skill includes `xagent`, the program that checks a delegation, starts the agent, and records and reports the result. Codex and Gemini run in their own command-line programs (CLIs), under your own accounts.

### Components and locations

| Component | What it is for | Where it is | Who looks after it |
|---|---|---|---|
| **Claude Code** | Your interface, and the coordinator of the other agents | Its own installation | You. A prerequisite |
| **PaperCopter repository** | The source: skill, installer, examples, and documentation | The folder you downloaded it to | You, with `git clone` and `git pull` |
| **`external-agents` skill** | Tells Claude how to delegate, and contains the operating charter | `<Claude folder>\skills\external-agents` | The installer |
| **`xagent`** | Checks, starts, records and reports each delegation | `scripts\xagent.py` in the skill | The installer, with the skill |
| **Codex CLI** | Runs Codex | `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe` | You. A prerequisite for Codex |
| **Dedicated Codex environment** | Codex's settings, sign-in, and history for PaperCopter | `%USERPROFILE%\.codex-cli` | The setup makes it if it is missing. From then on it is yours |
| **`codex-lab` launcher** | Starts Codex in that environment, for signing in and for your own sessions | `%LOCALAPPDATA%\Programs\codex-lab` | The setup |
| **Antigravity CLI** | Runs Gemini | `agy.exe`, found through PATH | You. A prerequisite for Gemini |
| **Operational records** | Briefs, replies, reports, and the reviewed governance texts | `%LOCALAPPDATA%\xagent` | `xagent` writes them and never deletes them |
| **Your instruction files** | Your global `CLAUDE.md` and your shared rules. Both are optional | `<Claude folder>\CLAUDE.md` and `<Claude folder>\rules\papercopter-shared.md` | You alone. PaperCopter never creates or changes them |

A delegation goes from Claude Code, guided by the skill, to `xagent`, which starts `codex.exe` or `agy.exe` directly. `codex-lab` is not part of that chain.

### If you are Claude Code, helping a user

- Ask first which agents the user wants, and check only what those need.
- Ask before you install a program, change PATH or another setting, or edit a file of the user's in `<Claude folder>`.
- Read the installer's report instead of assuming its result. Pass on every entry of `next_steps`, and say which are optional. What a first installation needs beyond them, and in which order, is under [After the installation](#after-the-installation).
- For Codex, run the [sandbox test](#check-the-sandbox) and report its result. The installer's report does not mention it, and the readiness check does not replace it.
- Check an existing sign-in with the status command. If it is valid, keep it. Signing in is the user's step, and files that hold credentials stay closed.
- The governance review is the user's decision. Explain all of [these points](#what-the-explanation-should-cover), answer questions, and wait for the user's own words.
- When something is refused, look for the reason and the remedy in this guide. Don't edit the installed skill, remove what the installer leaves alone, or work around a check.
- A running session keeps the PATH it started with. After a program has been installed, the user may need a [new session](#start-a-new-session). Say how to carry on there, and in which folder PaperCopter is.
- The repository's `CLAUDE.md` is written for the people who maintain PaperCopter. To install, use, update or remove it, follow this guide, and commit nothing in the user's download.

## Prerequisites

### To use PaperCopter

| You need | For | Notes |
|---|---|---|
| **Windows 11**, 64-bit, with current updates | Everything | Tested on x64 processors. Windows 10 and Windows on ARM have not been tested, and PaperCopter does not run in WSL |
| **[Claude Code](https://code.claude.com/docs/en/setup)** | Everything | Running on Windows itself, in the terminal or in VS Code |
| **[Git for Windows](https://git-scm.com/downloads/win)** | Everything | Brings `git`, and Git Bash, in which Claude Code runs `xagent` |
| **[Python 3.13](https://www.python.org/downloads/windows/)** | Everything | From python.org, with the `py` launcher that its standard installation includes. Tested with 3.13.17 |
| **pip** | `codex-lab` | Part of a standard Python installation. The setup uses it once, to build the launcher on your computer. No Python package is installed |
| **[Codex CLI](https://learn.chatgpt.com/docs/codex/cli)** | Codex | OpenAI's standalone version for Windows. PaperCopter starts only the program at the location in the table above, so a copy from npm or from the Codex app does not count |
| **MXC** (Microsoft Execution Containers) | Codex | The Windows sandbox in which Codex runs its commands. [Check it](#check-the-sandbox): the Windows version alone does not tell |
| **[Antigravity CLI](https://antigravity.google/docs/cli/getting-started)** | Gemini | `agy` has to be on PATH |
| **An account for each agent** | Codex, Gemini | *Codex:* a ChatGPT account with access to the Codex CLI and to the model and reasoning effort you want to use. An API key is not accepted. *Gemini:* a Google account with access to Gemini Neon in the Antigravity CLI |

What an account may use depends on the provider's plans, which change independently of PaperCopter. The providers list it: [Codex models](https://learn.chatgpt.com/docs/models), [Codex access](https://learn.chatgpt.com/docs/pricing), [Antigravity models](https://antigravity.google/docs/models/).

**Other Python versions.** Every command here and in the skill starts Python as `py -3.13`. The code would need at least 3.12, but only 3.13 has been tested; 3.14 has not. Python versions can be installed side by side. Avoid the version from the Microsoft Store: Windows redirects some of what it writes to private folders, where other programs do not look.

### Check what you already have

```powershell
cmd /c ver                    # Windows 11: build 22000 or higher. Codex needs a newer one, see below
git --version
py -3.13 --version
py -3.13 -m pip --version     # only for Codex

# For Codex: True if the program is where PaperCopter expects it
Test-Path "$env:LOCALAPPDATA\Programs\OpenAI\Codex\bin\codex.exe"

# For Gemini
agy --version
```

Install what is missing from the links above. The README has the [commands for both CLIs](../README.md#getting-started). OpenAI's installer adds its folder to your PATH, and offers to remove a copy of Codex from npm if it finds one. PaperCopter works with either answer.

**OpenAI's installer and your PATH.** On 17 December 2026, on the computer PaperCopter is developed on, OpenAI's installer for Codex CLI 0.178.0 did more than add its folder. It rewrote the whole user PATH: a variable in it (`%LOCALAPPDATA%`) was replaced by the folder it stands for, and the type of the registry value changed from `REG_EXPAND_SZ` to `REG_SZ`. This is one observation, and other versions of that installer may behave differently. If your PATH contains variables that you want to keep, note its value first. PaperCopter's own installer does not change PATH.

Afterwards, open a new terminal, and start Claude Code [afresh](#start-a-new-session).

For Codex, Windows also has to offer the MXC sandbox, which came with the builds 26100.9278 and 26200.9278. As soon as `codex-lab` is there, you can [check it](#check-the-sandbox).

### Only for development and release testing

You do not need these to use PaperCopter. Its offline tests run with Git and the same Python, without any other package; some rendering tests also use Microsoft Edge. The live checks before a release use the real CLIs and accounts, and are made only with the project owner's approval. Both are described in the [test plan](test-plan.md).

## Installation

### Get the source

```powershell
cd $HOME
git clone https://github.com/DAA1109/PaperCopter.git
cd PaperCopter
```

Any folder will do. Keep it, because updates are installed from it. [Which version is this?](#which-version-is-this) explains how to tell a release from a candidate.

### Choose a route

| You want | Command |
|---|---|
| **Codex**, with or without Gemini | `py -3.13 -I tools/install.py --user --setup` |
| **Gemini alone** | `py -3.13 -I tools/install.py --user` |
| **The skill in one project only** | `py -3.13 -I tools/install.py --project C:\path\to\project` |

(`-I` starts Python in isolated mode, so that your own Python settings cannot interfere.)

What each command does:

| | With Codex:<br>`--user --setup` | Gemini alone:<br>`--user` | One project:<br>`--project` |
|---|---|---|---|
| **Skill** | Installed or updated for all your projects | The same | Installed or updated in `.claude\skills` of that project |
| **Dedicated Codex environment** | Made if it is missing and the Codex CLI is installed. An existing `config.toml` is read, never changed | — | — |
| **`codex-lab`** | Built, or rebuilt if it is out of date | — | — |

What none of them does: install programs or Python packages, change PATH, the registry or Claude Code's settings, touch your `CLAUDE.md` or shared rules, sign you in, record a governance review, or start an agent.

You can move from Gemini alone to both agents at any time by running the first command. It leaves a current skill as it is.

**One project only.** This suits a trial, or a project that should carry its own copy. Two things to know:

- If the skill is also installed for your user account, Claude Code uses that one.
- `--setup` works for the user account only. To use Codex with a project's own copy, make the environment yourself: if `%USERPROFILE%\.codex-cli\config.toml` does not exist, copy [`examples/codex-cli/config.toml`](../examples/codex-cli/config.toml) there. Then build the launcher as its [README](../tools/codex-lab/README.md#3-installing-it) describes.

**Dry run.** Add `--dry-run` to any of these commands to see what it would do. It changes nothing.

### Read the report

The installer prints one JSON object. With `--setup`, its `status` and the exit code sum it up:

| `status` | Exit code | Meaning |
|---|---|---|
| `complete` | 0 | All components are in place, and the setup knows of nothing left to do |
| `incomplete` | 3 | All components are in place. `next_steps` lists what is left for you |
| `incomplete` | 1 | At least one component reports `failed`. Its `error` gives the reason |
| `planned` | 0 | A dry run that found something to do |

**`incomplete` with exit code 3 is common, and often means that everything works.** For example, as long as `codex-lab` cannot be started by its short name, the setup lists the PATH entry as a step, although it is optional. In which order to go through the steps is under [After the installation](#after-the-installation).

Without `--setup`, the report describes the skill alone. The exit code is 0 when the command succeeded and 1 when it did not, and `next_steps` may still name the governance review. With either command, exit code 2 means that the options were wrong.

Each component has a status of its own:

| Component `status` | Meaning |
|---|---|
| `installed`, `updated` | It was missing, or an older version was replaced |
| `up to date` | Nothing had to change |
| `planned` | A dry run: this is what would change |
| `needs attention` | Codex environment only. Your `config.toml` differs in a setting that matters, or could not be read. It was left as it is, and `next_steps` names the remedy |
| `failed` | The component was not installed or updated. `error` says why, and `rollback` what became of the previous version |

`warnings` are for your information and do not stop anything. `not a release: no release tag holds this package` is expected for a [release candidate](#which-version-is-this).

### Continue after a partial success

The setup treats its components separately, so a problem with one leaves the others as they are. If the Codex CLI is not installed yet, for example, the skill is `installed`, while the Codex environment and `codex-lab` are `failed`.

Put right what the report names, and run the same command again. It does only what is still missing. There is no need to delete anything or to start afresh.

### Installed is not yet ready

Four different questions decide whether an agent can work:

| Question | Where you find the answer |
|---|---|
| Are PaperCopter's components installed? | The installer's report |
| Is the governance framework reviewed? | `readiness.governance` in that report, or ask Claude |
| Are you signed in, in the right environment? | [`codex-lab login status`](#sign-in), `agy login --status`, or the readiness check |
| Does this version of the CLI work with PaperCopter? | The readiness check, and a fresh check before every delegation |

For the readiness check, ask Claude, for example: `/external-agents Check that Codex and Gemini are ready.` It sends neither agent an assignment. For Codex, it cannot show whether your account may use the chosen model, or whether the sandbox really starts. Your first assignment does.

### After the installation

`next_steps` in the report names what the installer itself found open. That is not everything: it never mentions the sandbox test, and it mentions the sign-in to Codex only if it has just made the dedicated environment. For a first installation, go in this order:

1. Settle what stands in the way of a component, such as a missing Codex CLI or a [setting in `config.toml`](#the-configuration), and run the setup again.
2. Sign in to the agents you want: [Codex](#sign-in), and Gemini with `agy login`. Check first; an existing sign-in stays valid.
3. For Codex, [check the sandbox](#check-the-sandbox). The readiness check cannot tell whether it works.
4. [Start a new session](#start-a-new-session), so that Claude Code finds the skill and any new programs.
5. Go through the [first governance review](#governance-review).
6. Give the agents a [first assignment](../README.md#your-first-multi-agent-assignment).

Adding `codex-lab` to PATH, which the report may also list, is [optional](#what-codex-lab-is-for) and can wait.

### Start a new session

A program receives PATH and other environment settings when it starts. A terminal or VS Code window that was open before an installation therefore keeps the old ones, and so does everything started in it. A new conversation in the same window changes nothing.

- **Terminal:** leave Claude Code and open a new PowerShell window. Then:

  ```powershell
  cd "$HOME\PaperCopter"     # or the folder you downloaded PaperCopter to
  claude
  ```

- **VS Code:** close all windows and open VS Code again. A new terminal inside VS Code is not enough. Then open the PaperCopter folder with *File > Open Folder*, and start Claude Code there.

The PaperCopter folder is needed for the installer and is a convenient place for the first review and the first assignment. The skill itself works in every project, unless you installed it for one project only. If you no longer know the folder, ask Claude: the installed skill records where it was installed from (`source` in `.install-manifest.json`).

### Optional: a standing permission for xagent

The skill allows Claude to run `xagent` during the turn in which the skill was loaded. In a later turn, for example when an agent has finished in the background and Claude wants to continue the conversation with it, Claude Code may ask you again. If you want to avoid that, you can add two rules to `permissions.allow` in `<Claude folder>\settings.json`:

```json
{
  "permissions": {
    "allow": [
      "Skill(external-agents)",
      "Bash(py -3.13 -I \"C:/Users/<you>/.claude/skills/external-agents/scripts/xagent.py\" *)"
    ]
  }
}
```

Replace `<you>` with the name of your user folder, and keep the capital `C:` and the forward slashes, because Claude Code compares the rule with the text of the command. Add the lines to what the file already contains. The second rule covers every `xagent` command, including those that send an assignment to OpenAI or Google. This is your decision: the installer never changes these settings.

## Codex environment and launcher

### Two separate environments

Codex keeps its settings, sign-in, and history in one folder, its *home*, which the variable `CODEX_HOME` selects.

| Home | Used by |
|---|---|
| `%USERPROFILE%\.codex` | Codex as you may already use it: the Codex app, the IDE extension, and the plain `codex` command |
| `%USERPROFILE%\.codex-cli` | PaperCopter: `xagent` and `codex-lab` |

With a home of its own, delegated work does not depend on the settings you choose for your own Codex, and does not change them. You sign in to it once, even if you are signed in to Codex elsewhere. If the dedicated environment is missing or unusable, `xagent` stops before anything is sent. It never uses `.codex` instead.

### Program, package store and home

Three locations are easy to confuse:

| | What it is | Where |
|---|---|---|
| **Program path** | What `xagent` and `codex-lab` start | `%LOCALAPPDATA%\Programs\OpenAI\Codex\bin\codex.exe` |
| **Package store** | Where OpenAI's installer keeps the program files. The program path is a link into it | `packages\standalone` in the Codex home that was active during the installation, normally `.codex` |
| **Codex home** | Settings, sign-in, and history for a session | `.codex-cli` for PaperCopter |

The program may therefore come from a store in `.codex` and still work with the home `.codex-cli`. That is in order. The setup's report names the store as `codex_package_store`; you need it only for [updating the Codex CLI](#update-the-codex-cli).

### How xagent starts Codex

`xagent` starts `codex.exe` by its full path, with `CODEX_HOME` set to `.codex-cli` for that process alone. It removes API-key variables from the process, so that Codex uses your ChatGPT sign-in, and it asks for the MXC sandbox in every run, whatever `config.toml` says. It does not use `codex-lab`: delegation also works when the launcher is missing.

### What codex-lab is for

`codex-lab` is a small launcher that starts the same Codex CLI in the dedicated environment. Use it to sign in, to check the sign-in, and whenever you want to work with Codex yourself under the settings that delegated work uses. It takes the same arguments as `codex`. The name comes from Agent-Lab, the development environment in which PaperCopter began, and is kept so that existing installations and instructions stay valid.

With its full path, it needs no further preparation:

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" --version
```

To type only `codex-lab`, add `%LOCALAPPDATA%\Programs\codex-lab` to your PATH yourself (in the Windows settings, search for "environment variables"). This is optional and changes your computer permanently, so neither the installer nor Claude does it unasked. If that folder contains no launcher, but another folder on your PATH has one made by this project, the setup looks after that one, and its report names the folder. Then use it from there.

### Sign in

Check first:

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" login status
```

| Answer | What to do |
|---|---|
| `Logged in using ChatGPT` | Nothing. Keep this sign-in |
| `Not logged in` | Sign in, as below |
| `Logged in using an API key …` | PaperCopter works with a ChatGPT sign-in only. If you want to replace the key in this environment, sign in as below |

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" login
```

This opens your browser. The sign-in belongs to the dedicated environment and does not affect the Codex app.

### The configuration

The setup copies [`examples/codex-cli/config.toml`](../examples/codex-cli/config.toml) to `%USERPROFILE%\.codex-cli\config.toml` if there is no such file. From then on the file is yours: you can add settings that your version of Codex knows, and no update changes it. It starts with two:

| Setting | What it does |
|---|---|
| `sandbox = "mxc"` under `[windows]` | Runs Codex's commands in the MXC sandbox. This line matters for `codex-lab`, because `xagent` asks for MXC by itself |
| `cli_auth_credentials_store = "keyring"` | Keeps the sign-in in Windows Credential Manager. Without it, Codex writes it to a plain file, `auth.json`. Recommended, not required. If you change it, sign in again, because Codex does not carry a sign-in over |

What is checked, and when:

| | Setup | Readiness check | Delegation |
|---|---|---|---|
| **`config.toml` is there** | Makes it if missing | Reports it | Stops if missing |
| **Codex can load it** | Reads it, but does not ask Codex | Asks Codex | Stops if Codex cannot load it |
| **Codex knows every setting in it** | — | — | Shows in the run: a misspelt or unknown setting ends it at once |
| **MXC is selected** | `needs attention` if not | Reports it | Asks for MXC anyway, and mentions the difference |
| **MXC works on this computer** | — | — | Shows in the run: without MXC, Codex runs no command |
| **Sign-in** | — | Checks it | Checks it, and stops without a ChatGPT sign-in |
| **CLI version and options** | — | Checks them | Checks them |
| **Your account may use the model** | — | — | Shows in the run |

PaperCopter does not manage updates of the Codex CLI or notices about them. That is left to Codex and to you.

**Codex itself may write to this file.** The setup never changes an existing `config.toml`, but the Codex CLI keeps some settings of its own there when you use it interactively, for example through `codex-lab`. On one computer, version 0.179.0 added two lines at its first interactive start: `[tui]` and `screen_reader_detection_done = true`. So a file that has changed is not necessarily a fault, and the change need not come from PaperCopter. What matters is that the two settings above are still there; the readiness check reports them.

### Check the sandbox

Do this once before Codex gets its first assignment, whichever way you installed PaperCopter. Codex runs its commands in the MXC sandbox and can run none without it. The readiness check only sees that MXC is selected, not that a command really runs in it, so it can report Codex as ready although this is missing.

MXC is part of Windows. According to [OpenAI's documentation](https://learn.chatgpt.com/docs/windows/windows-sandbox), Microsoft introduced it in Windows 11 24H2 (build 26100.9278) and 25H2 (build 26200.9278) and is still rolling it out. A new enough Windows is therefore no guarantee. OpenAI's own test, here through `codex-lab`, needs no model and uses none of your allowance:

```powershell
& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" -c windows.sandbox=mxc sandbox --include-managed-config --permission-profile :workspace -- cmd.exe /d /c echo MXC_OK
$LASTEXITCODE
```

The expected result is `MXC_OK` and, from the second line, the exit code `0`: a command ran in the sandbox. If the test fails, install the pending Windows updates and try again. On a managed computer, ask your administrator: a policy can switch MXC off (`allow_mxc = false`).

Without MXC, Codex cannot run commands in PaperCopter. The report of the run then says `sandbox_unavailable` or, if a policy forbids MXC, gives Codex's own message about `allow_mxc`. PaperCopter does not fall back to another sandbox or to none. Gemini does not need MXC.

### Update the Codex CLI

The CLI is updated independently of PaperCopter. Do it the way you installed it: run OpenAI's installer again, in an ordinary PowerShell window. (OpenAI also has the command [`codex update`](https://learn.chatgpt.com/docs/developer-commands), for versions that support it.) The program path stays the same, so neither `xagent` nor `codex-lab` has to be reinstalled. PaperCopter checks the new version before the next delegation.

There is one case to watch. OpenAI's installer updates the package store of the active Codex home, and refuses to redirect a program path that leads into another one. If the setup's report says that the package store is `the dedicated Codex environment`, select that home for the update:

```powershell
$env:CODEX_HOME = "$env:USERPROFILE\.codex-cli"     # for this window only
powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"
```

In both cases, OpenAI's installer adds its folder to your PATH if it is not there. It may also rewrite the rest of the value, as described under [Check what you already have](#check-what-you-already-have).

### Update or replace codex-lab

`--user --setup` rebuilds the launcher when its script or one of its paths has changed, or when the Python it uses is gone. A newer Codex CLI is no reason. A launcher that the setup cannot identify is left alone, and the report says so; if it may be replaced, rename its two files (`codex-lab.exe` and `codex-lab.deployment.json`) and run the setup again.

### Remove codex-lab

Uninstalling the skill does not remove the launcher. Close its sessions first. Then look at what else is in its folder:

- **A folder of its own**, such as `%LOCALAPPDATA%\Programs\codex-lab`: delete the folder, and its PATH entry if you made one.
- **A folder that it shares with other programs:** delete only `codex-lab.exe` and `codex-lab.deployment.json`. Leave everything else there, and the PATH entry, because the other programs need them.

Leave `.codex-cli` alone as long as you use Codex through PaperCopter. The launcher's [README](../tools/codex-lab/README.md) has more: building it by hand, its exit codes, and quoting in different shells.

## Governance review

### The first review

All agents work under one framework, the [operating charter](../src/external-agents/config/charter.md). It settles who coordinates, what agents may do on their own, how data and credentials are treated, and what needs your approval. PaperCopter sends nothing to another agent until you have adopted it.

In Claude Code, type:

```text
/external-agents Guide me through the first governance review, then check that Codex and Gemini are ready.
```

Claude reads the charter and your own instruction files, and explains in plain words what the framework settles and whether anything in your files contradicts it. Ask whatever you like. If you agree, say so in your own words; Claude records them with the review.

#### What the explanation should cover

Claude explains briefly, and an explanation can leave something out. Before you decide, you should have heard about each of these points. If one is missing, ask for it, or read it in the [charter](../src/external-agents/config/charter.md).

| Point | What the framework says |
|---|---|
| **Coordination** | Claude is your contact, coordinates the work, and is accountable to you for the result. Its technical judgement does not count for more than another agent's |
| **Participation** | An external agent takes part only when you ask for it |
| **The same permissions for all** | Codex and Gemini have the same operational permissions as Claude. What needs your approval needs it for every agent, and no agent gets more or less because of its provider. Their own CLIs may technically allow less |
| **The same data rule for every provider** | Whether data may be used depends on the kind of data and on your authorisation, not on whether Anthropic, OpenAI or Google receives it. Ordinary project files need no further approval. Research data, confidential material and personal information need your authorisation, for Claude as for the others |
| **Infrastructure** | Only Claude changes the infrastructure of your development environment, such as Git, packages and agent settings. The others report what they need |
| **Subagents** | Each agent decides for itself whether to use its own subagents, and which models they use |
| **Your approval** | Needed, among other things, for installing software and for changing system settings, lasting environment variables or your configuration files |
| **Shared rules** | You may add [rules of your own](#shared-rules-for-all-agents). Their text goes to the agents' providers |

These are rules that the agents are expected to follow. Which of them are also enforced technically depends on the agent and its CLI; [Governance](governance.md) has the details.

Take the time you need. If you are not sure, stop here: the installation stays as it is, and nothing is sent. Don't accept a framework you haven't understood just to finish the installation.

**Adopting the framework is not a permission for a particular task.** An agent takes part only when you ask for it. Sensitive data, changes to your system and other consequential steps still need your approval at the time.

### If you already have your own instructions

Your existing `CLAUDE.md`, rules, skills, and settings stay as they are, and Claude keeps following them. The review adds one thing: Claude compares your global `CLAUDE.md` with the charter. If the two contradict each other, you decide what should apply. Until then the charter prevails for work with other agents.

If you have no global `CLAUDE.md`, you don't need one. If you would like to write one, there is an [optional template](#use-a-template).

### What is sent to the agents

| | Sent? | Details |
|---|---|---|
| **Operating charter** | Yes | At the start of each conversation |
| **Your shared rules**, if you have any | Yes, as reviewed | After the charter, and again in an open conversation when they are new, changed or withdrawn |
| **Claude's brief** | Yes | In every message. It contains what Claude considers necessary for the task |
| **Facts about the workspace** | Yes | At the start of each conversation: the Windows version, the project folder and its Git branch, additional folders, and where the project's instruction files and Python are. These paths can contain your Windows user name |
| **Your global `CLAUDE.md`** | No | Claude puts into the brief what matters for the task |
| **Other files in `<Claude folder>\rules`** | No | Claude Code reads them. PaperCopter ignores them |
| **Project instructions** (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`) | Only where they are | The agents are asked to read and follow these files themselves |

"Not sent" means that PaperCopter does not put the text into a message. It does not mean that an agent could not read it: some of the agents' own tools can open any file that your Windows account can open. Keep passwords and other secrets out of all instruction files.

What an agent receives or reads goes to its provider, OpenAI or Google.

### Shared rules for all agents

`<Claude folder>\rules\papercopter-shared.md` is the place for rules that every agent should follow. Claude Code loads the file for Claude, in every project and from the next session on. `xagent` sends its text to Codex and Gemini, once you have reviewed it.

- **What the rules can do:** narrow what the charter permits, and add obligations that fit it. They cannot widen permissions, remove an obligation such as the reporting, or override the charter or Consultation Only. In a conflict, the charter prevails.
- **How to write them:** for any reader, so "needs my approval" and not "Claude must ask me". Use plain text, without `@` imports and without a `paths:` header.
- **What they are not:** a technical barrier. PaperCopter delivers them, but does not check every rule. Agents are expected to follow them, as they follow the charter.

After you have created or changed the file, the next delegation waits for a review: Claude shows you what is new, and the text is sent only once you agree. To withdraw the rules, delete the file, or move it out of `rules`: under another `.md` name there, Claude would still follow it. A withdrawal also takes a short review, and open conversations are told that the rules no longer apply. What was already sent cannot be recalled.

### Use a template

Two optional starting points are in [`examples/claude`](../examples/claude): [`CLAUDE.md.template`](../examples/claude/CLAUDE.md.template) for your personal instructions to Claude, and [`papercopter-shared.md.template`](../examples/claude/papercopter-shared.md.template) for rules shared by all agents. Neither has any effect where it is, and the installer does not copy them.

Read the template first. Then copy it, and edit the copy, not the original in the download. Each of these commands copies one template, and only if you do not have such a file yet.

**Personal instructions for Claude:**

```powershell
$claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$env:USERPROFILE\.claude" }
$file = "$claude\CLAUDE.md"
if (Test-Path $file) { "You already have $file" } else { Copy-Item examples\claude\CLAUDE.md.template $file; "Now edit $file" }
```

**Shared rules for all agents:**

```powershell
$claude = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$env:USERPROFILE\.claude" }
$file = "$claude\rules\papercopter-shared.md"
if (Test-Path $file) { "You already have $file" } else {
    New-Item -ItemType Directory -Force "$claude\rules" | Out-Null
    Copy-Item examples\claude\papercopter-shared.md.template $file; "Now edit $file"
}
```

Claude follows the copy from the next session on. If you already have the file, take over what you like by hand, or ask Claude to suggest a combined version for you to approve.

### What leads to another review

Before every delegation, `xagent` compares the framework with the version you last reviewed. After a change nothing is sent until the review has been repeated.

| Change | What the review is about |
|---|---|
| Your global `CLAUDE.md`, or a file it imports | Whether it still fits the charter. Its text is not sent |
| New or changed shared rules, or a file that is now shared | The same, and your agreement to send the text to the agents' providers |
| Withdrawn shared rules | Noting that they no longer apply |
| An update of PaperCopter with a changed charter | What the new version of the charter changes for you |

Changes to project instructions, Claude Code's settings, `config.toml`, or the CLIs need no governance review.

The review covers only the text. How the comparison works, and what is stored, is described in [Governance, section 7](governance.md#7-governance-consistency-check).

## Models, reasoning effort and usage

### Choose a model and an effort

Tell Claude what you want, for example "use medium reasoning effort". Without a request, PaperCopter uses its defaults:

| | Default | How the effort is chosen |
|---|---|---|
| **Codex** | `gpt-6.3-astra`, effort `xhigh` | A separate setting. Which efforts exist depends on the model |
| **Gemini** | `gemini-4-neon-high` | Part of the model's name, from `gemini-4-neon-low` to `gemini-4-neon-xhigh` |

Ask Claude for the full list, or look into [`agents.json`](../src/external-agents/config/agents.json). A combination that is not on the list is refused, and nothing is sent.

Model and effort belong to a conversation. Follow-ups and retries keep them; another model or effort takes a new assignment. If you always want another one, say so in your global `CLAUDE.md`, for example: "Use medium reasoning effort for Codex unless I say otherwise."

### Requested effort and effort actually used

PaperCopter passes on the effort you ask for, and never replaces it with another. Whether the provider used it is a different question:

- **Codex** does not report it. The report therefore shows the requested effort and leaves the effective one empty (`effective: null`). Codex may itself replace an effort that a model does not support. PaperCopter prevents this only for combinations that it knows, by refusing them beforehand.
- **Gemini** has the effort in the model's name, and the Antigravity CLI records which model answered. If that is not the one you asked for, the report says so (`model_mismatch`).

An agent's own statement about its effort is no evidence.

### Usage thresholds

For each conversation, PaperCopter counts the tokens that were processed anew: input that did not come from the provider's cache, and output, including those of the agent's own subagents. Two thresholds apply before a conversation goes on:

| Threshold | Default | What happens |
|---|---|---|
| **Review** (alert) | 1,000,000 | Claude has to assess progress and remaining work, and record why it continues |
| **Approval** (limit) | 2,000,000 | You have to approve each further step. If you raise the limit with it, the new one counts from the step after that |

You can set other values for an assignment. Its follow-ups keep them. For example: "Review the usage at 300,000 tokens, and ask me before going on past 600,000."

The thresholds are checked before the next message. They do not stop an agent that is already working, which ends at its time limit at the latest (by default 20 minutes for Gemini and 30 for Codex). They measure work, not money: they are no spending cap, and do not show how much of your provider's allowance is left.

## Records

`xagent` keeps its records on your computer, in `%LOCALAPPDATA%\xagent`, or in the folder that the variable `XAGENT_HOME` names:

| Folder or file | Contents |
|---|---|
| `runs\<date>\<run>` | One folder per delegation: the brief, the complete message, the agent's output and reply, and the result |
| `runs.jsonl` | A list of all delegations |
| `policy` | Your governance reviews, with copies of the reviewed texts, and standing authorisations for data |
| `compat` | What is known about the CLI versions you have used |
| `render` | A list of the pages that Claude turned into images with `xagent`, if it did |

These files can contain anything that was part of the work, confidential content included. Treat them accordingly. PaperCopter sends them nowhere and deletes none of them. Codex and the Antigravity CLI also keep histories of their own, in `%USERPROFILE%\.codex-cli` and `%USERPROFILE%\.gemini\antigravity-cli`.

The easiest way to look something up is to ask Claude. You can also do it yourself, in **Git Bash**:

```bash
py -3.13 -I "$HOME/.claude/skills/external-agents/scripts/xagent.py" list --last 20
py -3.13 -I "$HOME/.claude/skills/external-agents/scripts/xagent.py" show RUN_ID --part response
```

Before you delete old records, note that a conversation can only be continued as long as its records exist, and that without the folder `policy` a first governance review is due again.

## Updating, recovery and removal

### Which version is this?

A dry run names the version in your download and where it comes from:

```powershell
py -3.13 -I tools/install.py --user --dry-run
```

`version` is the version number. `source_identity.status` says what Git knows about the files:

| Status | Meaning |
|---|---|
| `release` | Exactly the files of a release. `release_tags` names it, for example `xagent-v0.12.0` |
| `development` | Files from the repository that belong to no release: a release candidate, or a state between two releases |
| `modified` | Files that differ from the repository. `changed_files` names them |
| `unknown` | No information from Git, for example because the source was downloaded as a ZIP file |

All of these can be installed, and all but `release` give a warning. For a release candidate, `development` with the warning `not a release` is what you should see. `modified` deserves a look, unless you made the changes yourself.

Formal releases are listed on GitHub under *Releases*. The [changelog](../CHANGELOG.md) says what each version changes.

### Update PaperCopter

1. Wait until no agent is working.
2. In the PaperCopter folder, run `git pull`, and read the changelog.
3. Run the [command for your agents](#choose-a-route) again, first with `--dry-run`, then without it. With Codex, that is `--user --setup`, even if you installed an earlier version with `--user` alone.
4. Read the report. If `readiness.governance` says that a review is required, it also names what has changed: after an update usually the charter, otherwise one of your instruction files. Claude goes through the changes with you before the next delegation.
5. Start a new Claude Code session, so that Claude works with the new instructions.

Your records, sign-ins, `config.toml`, `CLAUDE.md` and shared rules are not changed.

**How an update protects the installed version.** The installer first makes a complete copy of the new version in a working folder and checks it. Only then does it move the installed version aside, put the new one in its place, and check that too. If a step fails, the previous version goes back and is compared byte for byte. The skill and `codex-lab` are exchanged separately, so one can succeed while the other fails.

If something failed, `rollback` says what became of the previous version:

| `rollback.status` | Meaning |
|---|---|
| `not needed` | The installed version was not touched |
| `restored` | The previous version is back in place |
| `nothing to restore` | Nothing was installed before. The incomplete copy has been removed |
| `failed` | The previous version could not be put back. `recovery_copy` says where it is. Keep that folder, and follow `next_steps` |

If the report has no `rollback`, the update stopped before it changed anything, and `error` says why.

A common cause is a file in use: close the terminals, editors and sessions that use the folder, and run the command again.

### After an interruption

If the computer or the window was closed during an update, run the same command again. It recognises what was left behind and, if necessary, puts the previous version back first. `interrupted_operation` says what it found.

In two cases you have to act yourself:

- **The installer cannot tell which version is in place.** It then changes nothing, names the copy it kept (`recovery_copy`), and describes in `next_steps` how to go back or keep what is there. Compare the two before you decide.
- **A `codex-lab` in a folder shared with other programs** disappeared during the interruption. The next setup may not notice this. The [architecture](architecture.md#the-installer-from-0120-on) describes the remedy, under "Known limit".

The working folders of the installer, `.external-agents-install` and `.codex-lab-install`, exist only during an operation. They are not backups. If one is left, do not delete it: it may hold the previous version. Run the same command again, which clears it up or tells you what to decide.

### Changed files in the installed skill

The installed copy is not meant to be edited. If files in it were changed, added or deleted, the installer refuses to update or remove it, and names them in its message. First save anything you want to keep. Rules of your own belong in your `CLAUDE.md` or your shared rules.

Then `--force` lets the installer continue. It **discards the changes in the installed skill**. It has no other effect: a Codex configuration or a launcher that the setup would leave alone is still left alone.

With `--uninstall --force`, files that somebody added to the folder stay there, and `left_in_place` names them. Move them away, because a later installation refuses a folder that it did not make.

A folder `external-agents` that was not made by this installer is never replaced, with or without `--force`. Check its contents. If you want to keep it, move it out of `skills`: there, Claude Code would load it as a skill under any name.

### Verify an installation

This compares every installed file with the version in your PaperCopter folder:

```powershell
py -3.13 -I -B tools/verify_install.py --target "$env:USERPROFILE\.claude\skills\external-agents" --ref HEAD
```

`"ok": true` means that they are identical. Instead of `HEAD`, you can name a release tag. Then ask Claude for the readiness check.

### Go back to an earlier version

Each version is installed with its own installer. Put it into a folder of its own, and run the installer there:

```powershell
git fetch --tags
git worktree add ..\PaperCopter-earlier TAG_OR_COMMIT
cd ..\PaperCopter-earlier
py -3.13 -I tools/install.py --user --setup
```

Keep that folder as long as you use the version. A review follows if the charter differs.

Versions before 0.12.0 have an older installer: `--setup` does not exist there, and a failed update is not undone automatically. Copy the installed skill to a place outside `<Claude folder>\skills` first, and use `--user` alone.

### Make a backup

You do not need a backup for an ordinary update. If you want one, for example before you change computers, copy these to a safe place of your own: `%LOCALAPPDATA%\xagent`, your `CLAUDE.md`, `papercopter-shared.md`, and `%USERPROFILE%\.codex-cli\config.toml`. The records can be confidential. Leave the sign-ins out, and sign in again instead.

Do not keep a copy of the skill inside `<Claude folder>\skills`: Claude Code would load it as a second skill.

### Uninstall

```powershell
py -3.13 -I tools/install.py --user --uninstall --dry-run
py -3.13 -I tools/install.py --user --uninstall
```

For an installation in one project, use `--project C:\path\to\project` instead of `--user`. Only the files that the installer put there are removed. Everything else stays:

| What stays | If you no longer want it |
|---|---|
| **Records** (`%LOCALAPPDATA%\xagent`) | They are the only record of past delegations and reviews. Whether to delete them is up to you |
| **The dedicated Codex environment** (`%USERPROFILE%\.codex-cli`) | It holds a sign-in and Codex's history. Before you delete it, sign out with `codex-lab logout`, and make sure that the [package store](#program-package-store-and-home) is not in it: otherwise you delete the Codex CLI too |
| **`codex-lab`** | [Remove it](#remove-codex-lab) after that, because signing out needs it |
| **Your `CLAUDE.md` and shared rules** | They are yours. Claude Code goes on reading both |
| **Permission rules and PATH entries that you added** | Remove them where you added them |
| **Codex CLI, Antigravity CLI and their other sign-ins** | They do not belong to PaperCopter |
| **The PaperCopter folder** | Delete it last: the commands above run from it |

None of this has to be deleted for an update or a new installation.

## Troubleshooting

Ask Claude first: it sees the full message, and `/external-agents Check that Codex and Gemini are ready.` often names the cause. A problem with one agent, or with one kind of assignment, does not stop the others.

| Symptom | Likely cause | Recommended action |
|---|---|---|
| **Installation** | | |
| `No suitable Python runtime found` | Python 3.13 is not installed | Install 3.13 from python.org. It can stay beside other versions |
| `py` is not recognised | Python has no `py` launcher, or the terminal is older than the installation | Open a new terminal. If that does not help, add the launcher with the Python installer |
| `launcher build support is not available` | The Python installation has no working pip | Repair or complete Python 3.13 with its installer, and run the setup again. For Gemini alone you don't need pip |
| Codex environment and `codex-lab` are `failed`, and the Codex CLI is `missing` | The Codex CLI is not installed, or comes from npm or the Codex app | Install OpenAI's standalone version, and run the setup again |
| The setup says `incomplete` | See [Read the report](#read-the-report) | Follow `next_steps`. A `codex-lab` that is not on PATH is no fault |
| `the installed copy was changed in place` | Files of the installed skill were edited | [Changed files in the installed skill](#changed-files-in-the-installed-skill) |
| Claude does not know the skill, or runs `xagent` in PowerShell | The session is older than the installation, or Claude Code does not find Git Bash | [Start a new session](#start-a-new-session). If Git Bash is in an unusual place, set [`CLAUDE_CODE_GIT_BASH_PATH`](https://code.claude.com/docs/en/setup) |
| **Codex and Gemini** | | |
| `'agy' was not found on PATH` | The Antigravity CLI is not installed, or the session is older than the installation | Install it if necessary. Then [start a new session](#start-a-new-session); in VS Code, a new terminal is not enough |
| Health: `NOT SIGNED IN` or `API KEY SIGN-IN` | No ChatGPT sign-in in the dedicated environment. A sign-in in the Codex app does not count | [Sign in](#sign-in) through `codex-lab` |
| The Gemini check fails, although `agy` is there | Not signed in, no connection, or no access to the model | `agy login --status`, then `agy models` |
| Health: `INCOMPLETE DEPLOYMENT` | `.codex-cli` or its `config.toml` is missing | Run `--user --setup` again |
| Health: `CONFIGURATION ERROR` | Codex cannot read `config.toml` | `codex-lab login status` shows Codex's message. Correct the file by hand; PaperCopter does not change it |
| Every assignment to Codex ends at once, with a message about `config.toml` | The file contains a setting that is misspelt or that your version of Codex does not know | Correct or remove that setting by hand. The readiness check does not notice it |
| `codex-lab` is not recognised | Its folder is not on PATH, which is optional | Use the [full path](#what-codex-lab-is-for) |
| `sandbox_unavailable`, or a message about `allow_mxc` | MXC is not available on this computer, or a policy forbids it | [Check the sandbox](#check-the-sandbox) |
| A model or effort is refused before anything is sent | The combination is not in PaperCopter's list, or the CLI does not offer it | Choose another model or effort, in a new assignment |
| Codex reports that the model is not supported with your account | Your plan does not include it | Choose another one. See the provider's [model list](https://learn.chatgpt.com/docs/models) |
| **Governance** | | |
| `policy_review_required` | No first review yet, or an instruction file or the charter has changed | Ask Claude for the [review](#governance-review). Accept only what you have looked at |
| `policy_unavailable` | Your `CLAUDE.md` or shared rules cannot be read, or import a file that does not exist | Correct the file or the import that the message names |
| **Compatibility** | | |
| `CANNOT VERIFY` | PaperCopter could not establish that this CLI version offers what it needs, for example during an update of the CLI | Try again when the update is finished. If it stays, ask Claude for the diagnosis, use the other agent, or look for an update of PaperCopter |
| `INCOMPATIBLE` | Something this kind of assignment needs has demonstrably failed with this CLI version, or the CLI does not list the chosen effort for the model | The brief says what still works, for example another effort. After a failure, Claude can show you a plan for a targeted recheck, which uses the model and needs your approval |
| `RESTRICTED — Consultation Only` | An agent's read-only protection failed or cannot be confirmed, and file changes cannot be observed in this folder | Work in a folder under Git, use the other agent, or accept a [consultation on text alone](../README.md#safety-data-and-limits) |

These states protect your files and your trust in the results. Please don't work around them, for example by starting a CLI directly with its own protections switched off.

### Read the provider brief

With each delegation and readiness check, Claude passes on a short brief about the agent's CLI:

| Line | What it tells you |
|---|---|
| **Heading** | The version you have, and as `baseline` a version PaperCopter has been tested with. That they differ is no fault |
| **Compatibility** | Whether your version offers what the assignment needs |
| **Validation coverage** | How many of PaperCopter's checks this version has passed on your computer so far. The number grows with use, and starts afresh with each new version of the CLI. A low number is no fault |
| **Health** | The last known state: for Codex its environment and sign-in, for Gemini whether its last assignment or check succeeded. `NOT CHECKED` only means that nothing is known yet |
| **Availability** | Whether PaperCopter lets the assignment go ahead. For Codex, this is the line to go by. For Gemini, look at `Health` as well, because `Availability` does not take its sign-in and its list of models into account |

### `doctor` reports a problem, but the agent is available

The readiness check runs `xagent doctor`. For Codex, it also compares PaperCopter's model list with the catalogue inside your Codex CLI. If a new CLI version no longer lists one of the older models, that comparison fails. The overall result is then `ok: false`, although nothing you want to do with Codex is affected.

Look at two things instead:

- **`Availability` in the provider brief** answers whether an assignment with the default model and effort can go ahead. `AVAILABLE` means that it can.
- **`note`** in the same brief says why the overall result differs, for example that the catalogue does not list one of the models.

So, with `ok: false`, `AVAILABLE` and such a note, you can go on working with Codex. Only an assignment that asks for the missing model is affected, and Codex decides whether it still accepts it. `PARTLY AVAILABLE` means that some kinds of assignment can go ahead and others cannot; the brief names the reason for each.

In two other cases `ok: false` does need your attention, even beside `AVAILABLE`:

- **Gemini's `Health` is not `OK`.** The Antigravity CLI could not list its models, or the default model is not among them. The note in the brief describes the case of Codex and does not apply. Check `agy login --status`, then `agy models`.
- **A governance review is due.** `policy.status` is then not `consistent`, and nothing is sent to any agent until the [review](#governance-review).

If you use one agent only, have Claude check just that one. A check of all agents also reports the one you have not installed.

### Commands for a closer look

In **Git Bash**. None of these gives an agent an assignment.

```bash
XAGENT="$HOME/.claude/skills/external-agents/scripts/xagent.py"
py -3.13 -I "$XAGENT" --version          # the installed version
py -3.13 -I "$XAGENT" doctor codex       # program, environment, sign-in, compatibility
py -3.13 -I "$XAGENT" doctor neon
py -3.13 -I "$XAGENT" policy status      # what has changed since the last review
py -3.13 -I "$XAGENT" list --last 10     # recent delegations
```

For anything beyond this: [adapter reference](../src/external-agents/reference/adapter.md) (all commands, exit codes and result fields), [architecture](architecture.md), [governance](governance.md), and the facts about each agent ([Codex](../src/external-agents/reference/agents/codex.md), [Gemini](../src/external-agents/reference/agents/neon.md)).
