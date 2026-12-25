# codex-lab

codex-lab is the interactive launcher for the dedicated Codex CLI environment used by PaperCopter. It selects
.codex-cli for terminal sessions and sign-in, keeping them separate from Codex Desktop. xagent invokes the Codex CLI
directly using the same environment.

It comes from Agent-Lab, the development environment in which PaperCopter began. Its established name is kept for
continuity.

## 1. Which is which

An *environment* here is a folder with Codex's settings, sign-in and session records. Codex finds it through the
variable `CODEX_HOME`.

| | Who uses it | What it runs | Environment |
|---|---|---|---|
| **Codex Desktop** | You, in the app | Its own copy of Codex | `%USERPROFILE%\.codex`, the default |
| **The ordinary Codex CLI** (`codex`) | Not used in this setup | `codex.exe` | The default `.codex`, so Codex Desktop's, unless `CODEX_HOME` is set |
| **codex-lab** | You, in a terminal: sign-in and interactive work | The same `codex.exe` | Always `%USERPROFILE%\.codex-cli` |
| **xagent** | Claude, when you ask for Codex | The same `codex.exe`, started directly | Always `%USERPROFILE%\.codex-cli` |

codex-lab and xagent never start each other. They share the environment, so signing in through codex-lab also signs
in the Codex that xagent starts.

## 2. What the launcher does

`codex-lab.exe` is a short Python script in the small Windows wrapper that pip uses for its own commands. At each
start it:

1. checks that `codex.exe` and the environment folder exist;
2. sets `CODEX_HOME` for Codex alone. A `CODEX_HOME` in your terminal is ignored, and nothing in the terminal changes;
3. starts `codex.exe` by its full path, with your arguments and without a shell in between, in the current folder and
   on the same terminal;
4. waits, leaves Ctrl+C to Codex, and returns Codex's exit code.

Everything else is as in a direct start, the other environment variables included. (xagent also removes API-key
variables; codex-lab does not.) The settings come from the environment's `config.toml`, the Windows sandbox included:
codex-lab passes none of its own, whereas every run of xagent asks for the MXC sandbox itself. The launcher neither
checks nor fixes a Codex version. The path it uses follows the junction (a folder that points to another) of the Codex
installation, so an update of the CLI needs no new launcher.

It has two exit codes of its own: 127 if `codex.exe` or the environment folder is missing, 126 if Codex cannot be
started. Both come with a message.

## 3. Installing it

You need the installed Codex CLI and the base Python 3.13 with pip. Python 3.13.17 is the tested version. Nothing is
downloaded, and no program is installed.

**The normal way** is the setup of the whole infrastructure, from the repository's folder:

```text
py -3.13 -I tools/install.py --user --setup --dry-run     # shows what would happen
py -3.13 -I tools/install.py --user --setup
```

It looks after the xagent skill, the dedicated environment and this launcher, and names what is still missing. If
`.codex-cli` or its `config.toml` is missing, it makes them with the [standard
configuration](../../examples/codex-cli/config.toml); an existing `config.toml` is never changed. The launcher goes to
`%LOCALAPPDATA%\Programs\codex-lab`. One that is current is left alone. An older one is replaced: its two files are
exchanged together, everything else in the folder stays, and the old files come back if a step fails. A launcher
that the setup cannot identify is never touched. If the computer fails in the middle of an exchange, the next
setup puts it right, except in a folder shared with other programs. The rules, and what to do in that case:
[architecture.md](../../docs/architecture.md#the-installer-from-0120-on), section 12.

**By itself,** for maintenance or a trial in another folder, the launcher is built with its own script. The environment
folder must exist by then. In PowerShell, from the repository's folder:

```powershell
$codexExe  = "$env:LOCALAPPDATA\Programs\OpenAI\Codex\bin\codex.exe"   # the program that xagent starts
$codexHome = "$env:USERPROFILE\.codex-cli"                             # its dedicated environment
$target    = "$env:LOCALAPPDATA\Programs\codex-lab"                    # best a folder of its own
py -3.13 -I tools\codex-lab\deploy_codex_lab.py --codex-exe $codexExe --codex-home $codexHome --target $target
```

This writes `codex-lab.exe` and its record, `codex-lab.deployment.json` (paths, versions, checksums). Both belong to
this computer and are never committed.

- **An existing launcher is not overwritten:** the builder stops. Other files in the target folder are left alone.
- **Rebuild** only if the sources here change, one of the paths changes, or Python 3.13 is moved or removed; the
  setup looks for exactly this. Without its Python the launcher ends at once with `Fatal error in launcher` and
  exit code 1.
- **Compare builds** by `exe_sha256`: the same sources, paths, Python and pip give the same file.
- **`PATH`:** to start it by name, its folder must be on your `PATH`. That is a lasting change to the computer, and
  neither the setup nor the builder makes it. The full path always works.

**Replacing it by hand, or removing it.** Close all sessions first. Removing the xagent skill does not remove the
launcher. What to do depends on the folder:

- **A folder of its own,** which holds only the launcher and files that belong to it. To replace the launcher, rename
  the folder, build, and check the new launcher; the renamed folder is the way back. To remove it, delete the folder,
  and its `PATH` entry if there is one.
- **A folder shared with other programs,** for example with `claude.exe`. To replace the launcher, rename only its own
  two files, `codex-lab.exe` and `codex-lab.deployment.json`; to remove it, delete only these two. Keep the folder,
  everything else in it and its `PATH` entry, because the other programs need them.

In both cases leave `.codex-cli` alone: it holds the sign-in and settings that xagent uses too.

## 4. First sign-in

This is the standard way on every computer. You do it yourself, in a terminal:

```text
codex-lab login status     # already signed in with ChatGPT? Then keep it: nothing is left to do
codex-lab login            # otherwise: opens the browser, to sign in with your ChatGPT account
```

If its folder is not on your `PATH`, use the full path in place of `codex-lab`, in PowerShell
`& "$env:LOCALAPPDATA\Programs\codex-lab\codex-lab.exe" login status`.

xagent never signs in. If the sign-in is missing, it stops before sending anything and names this command. Codex
Desktop keeps its own sign-in.

## 5. Everyday use

`codex-lab` takes the same arguments as `codex`: `codex-lab`, `codex-lab exec ...`, `codex-lab resume --last`.

- **Quotes and special characters** are treated by the shell before any program sees them, with or without the
  launcher:
  - Windows PowerShell 5.1 drops double quotes inside an argument and empty arguments, and its pipes turn `ë` into
    `?`. Use Git Bash for such prompts.
  - Git Bash turns an argument like `/c/Users` into a Windows path. It shows exit codes modulo 256, and 130 after
    Ctrl+C.
  - cmd replaces `%NAME%` even inside quotes.
- **Codex's background server:** interactive sessions share a server that Codex starts itself (CLI 0.178.0). It keeps
  the variables of the terminal that started it first. `codex-lab --no-daemon` gives a session of its own.
- **Ending `codex-lab.exe` from outside,** for example in Task Manager, does not end Codex. End `codex.exe` as well, or
  close the terminal.

## 6. Not covered here

Installing and updating the Codex CLI, and the `PATH` entry, are your decisions; the setup only names what is missing.
The [deployment guide](../../docs/deployment.md) covers the whole deployment. Before you run `codex-lab update`, read
there [how the CLI is updated](../../docs/deployment.md#update-the-codex-cli): it depends on where its program files
are, and OpenAI's installer adds the ordinary `codex` to your user `PATH`.

## 7. Files and tests

| File | What |
|---|---|
| `codex_lab_template.py` | The launcher's script, with placeholders for the two paths |
| `deploy_codex_lab.py` | The builder |

The [offline tests](../../tests/unit/test_codex_lab.py) compare the launcher with a direct start of a stand-in for
Codex; others cover the [setup](../../tests/unit/test_infrastructure_setup.py). What still has to be checked with the
real Codex CLI is in the [test plan](../../docs/test-plan.md). Decisions: D73, D177, D194 to D196 and D198 to D201 in
the [decision log](../../docs/decisions.md).
