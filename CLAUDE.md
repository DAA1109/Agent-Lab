# Maintaining PaperCopter

**First, which of two roles do you have here?**

- **The user wants to install, configure, use, update or remove PaperCopter.** You are their assistant. Follow the
  [deployment guide](docs/deployment.md) and, for everyday use, the [README](README.md). The rest of this file is not
  for you.
- **PaperCopter itself is to be developed or maintained.** You are its maintainer, and this file is for you.

If you cannot tell, ask.

For whoever works on this repository. Claude Code reads this file at the start of every session here, and `xagent`
names it to the external agents it starts here. It points to where things are settled, so that no session depends on an
earlier conversation or on an assistant's own notes.

**Before you design, change or prioritise something, read [docs/architecture.md](docs/architecture.md), section 1.** It
holds the owner's principles in full:

- **What belongs here:** a capability that remains useful independently of the application that first asked for it. The
  product boundary says what PaperCopter is responsible for. No abstraction is built for applications that do not
  exist.
- **What is corrected, and when:** P0 and P1 findings are corrected. P2 and P3 findings normally enter the backlog,
  except where already scheduled under D180 or separately prioritised by an owner decision. Further defensive
  behaviour is weighed before it is built.
- **Minimal sufficient engineering, and agent discretion as an architectural capability:** "Prefer semantic instructions
  where sufficient, and programmatic safeguards where necessary." Section 1 has the four questions to consider before
  programmatic logic is added. The principle weakens no functional contract, governance boundary, reporting,
  monitoring, permission control or integrity requirement, and it is no reason to replace a tested safeguard with an
  instruction.

| Question | Where |
|---|---|
| What was decided, by whom and why? | [docs/decisions.md](docs/decisions.md). New entries are short (D183) |
| How do the parts work? | [docs/architecture.md](docs/architecture.md); the commands: [reference/adapter.md](src/external-agents/reference/adapter.md) |
| Who may do what? | [docs/governance.md](docs/governance.md) |
| What is open, and what comes next? | The two findings registers named in section 1. The first formal release, 0.12.0, is tagged, and the engineering programme behind it (D180) is complete (D226) |
| What is tested, and what still needs a live check? | [docs/test-plan.md](docs/test-plan.md) |
| How is it installed, updated and repaired? | [docs/deployment.md](docs/deployment.md) |
| What changed in each version? | [CHANGELOG.md](CHANGELOG.md) |

## Working with the repository

Established practice, until 2026-12-25 in the README:

- **Tests:** `py -3.13 -I -m unittest discover -s tests -t .` runs the offline suite, which starts no provider CLI. Add
  `-p test_NAME.py` for one module.
- **`xagent`** is called from Git Bash, because Windows PowerShell 5.1 strips quotes from arguments. A real `run`,
  `continue` or `retry` sends the brief to the provider and uses the account's allowance. Started from its source here,
  `xagent` keeps its records in `.runtime/`; the installed copy keeps them in `%LOCALAPPDATA%\xagent`.
- **An installed copy changes only through the installer,** with the user's approval. A deployment gets a report of its
  own, committed separately from the source change.
- **Git:** `main` is the public default branch. History is never rewritten, and tags are never moved. GitHub receives
  only what the owner has authorised, by explicit refs, and a push publishes. All work starts from
  `main`, which has 0.12.0 as one combined commit (`9f9203b`, D219), followed by changes to the documents up to the tag
  `xagent-v0.12.0` (D226). The development history before it stays local: the branch `xagent-0.12.0` is closed, and no
  branch that contains that history is pushed or merged into `main` (D216).
- **Personal paths** are checked before anything is committed or shared. In Git Bash:
  `n="$(basename "$HOME")"; git grep --untracked -n -I -i -F -e "$n" -e "${n// /-}"`, and in PowerShell:
  `$n = Split-Path $env:USERPROFILE -Leaf; git grep --untracked -n -I -i -F -e $n -e ($n -replace ' ','-')`. For what is
  staged, search the output of `git diff --cached` in the same way. The occurrences that are known and stay are in the
  [Phase 4D report](docs/test-reports/2026-12-20-phase-4d.md), section 8.
- **Never in Git:** run records and evidence (`.runtime/`), installed copies, credentials and temporary files
  ([.gitignore](.gitignore)).
