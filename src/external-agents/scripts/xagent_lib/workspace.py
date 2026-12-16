"""Workspace parity: the directories and environment context an agent gets.

Claude and an external agent should have the same operational access to a
project. Two things serve that before a run starts, instead of relying on
detecting denials afterwards:

* Directories Claude Code is configured to use besides the project
  (permissions.additionalDirectories in Claude's user and project settings) are
  given to the agent too. The settings files are only read, never changed.
* The prompt gets a short, factual Environment section: workspace, Git branch,
  additional directories, the project's instruction files (the user's
  instructions for every agent on the project, which Claude reads by itself), the
  project's own Python environment, the base interpreter by path, and the
  driver's notes on what the agent's own CLI cannot do under the access profile.
  Those notes are provider limits, labelled as such, not the user's policy (so the
  agent asks before an action that would be refused; with agy a refusal ends the
  turn).
"""

from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

from .common import IS_WINDOWS
from .governance import Git

PROJECT_ENV_DIRS = (".venv", "venv", "env")
# Project instruction files that Claude Code or other agents read. CLAUDE.local.md is left out:
# it holds the user's personal notes for Claude, not instructions for every agent.
INSTRUCTION_FILES = ("CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md", "GEMINI.md")


def claude_settings_files(workspace: Path, git_top: Path | None) -> list[tuple[Path, Path | None]]:
    """Claude Code settings files that can grant additional directories.

    Returns (settings file, base for relative paths); user settings have no base.
    """
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    user = Path(config_dir).expanduser() if config_dir else Path.home() / ".claude"
    files: list[tuple[Path, Path | None]] = [(user / "settings.json", None)]
    roots = [workspace] + ([git_top] if git_top and git_top != workspace else [])
    for root in roots:
        files += [(root / ".claude" / "settings.json", root),
                  (root / ".claude" / "settings.local.json", root)]
    return files


def claude_additional_dirs(workspace: Path, git_top: Path | None) -> tuple[list[dict], list[str]]:
    """Directories from permissions.additionalDirectories, with their source file.

    Directories that are missing, or that lie inside the workspace (the agent
    has them already), are left out; missing ones are reported as warnings.
    """
    found: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for settings, base in claude_settings_files(workspace, git_top):
        if not settings.is_file():
            continue
        try:
            data = json.loads(settings.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            warnings.append(f"could not read Claude settings {settings}: {exc}")
            continue
        perms = data.get("permissions") if isinstance(data, dict) else None
        dirs = perms.get("additionalDirectories") if isinstance(perms, dict) else None
        if dirs is None:
            continue
        if not isinstance(dirs, list):
            warnings.append(f"{settings}: permissions.additionalDirectories is not a list; ignored")
            continue
        for entry in dirs:
            if not isinstance(entry, str) or not entry.strip():
                warnings.append(f"{settings}: ignored additional directory entry {entry!r}")
                continue
            path = Path(os.path.expanduser(entry))
            if not path.is_absolute():
                if base is None:
                    warnings.append(f"{settings}: relative additional directory {entry!r} ignored")
                    continue
                path = base / path
            if not path.is_dir():
                warnings.append(f"Claude's additional directory {entry!r} (from {settings}) does not "
                                "exist; not given to the agent")
                continue
            resolved = path.resolve()
            key = os.path.normcase(str(resolved))
            if key in seen or _within(resolved, workspace):
                continue
            seen.add(key)
            found.append({"path": str(resolved), "source": str(settings)})
    return found, warnings


def _within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root.resolve())
        return True
    except ValueError:
        return False


def project_environments(workspace: Path, git_top: Path | None) -> list[str]:
    """Interpreters of the project's Python virtual environments."""
    out = []
    roots = [workspace] + ([git_top] if git_top and git_top != workspace else [])
    for root in roots:
        for name in PROJECT_ENV_DIRS:
            env = root / name
            if not (env / "pyvenv.cfg").is_file():
                continue
            exe = env / "Scripts" / "python.exe" if IS_WINDOWS else env / "bin" / "python"
            if exe.is_file() and str(exe) not in out:
                out.append(str(exe))
    return out


def instruction_files(workspace: Path, git_top: Path | None) -> list[str]:
    """The project's instruction files at the top of the workspace and of its repository."""
    out = []
    roots = [workspace] + ([git_top] if git_top and git_top != workspace else [])
    for root in roots:
        for name in INSTRUCTION_FILES:
            path = root / name
            if path.is_file() and str(path) not in out:
                out.append(str(path))
    return out


def git_context(git: Git | None, workspace: Path) -> tuple[Path | None, str | None]:
    """The Git top level and current branch of the workspace, if it is a repository."""
    if git is None:
        return None, None
    top = git.run(["rev-parse", "--show-toplevel"], workspace)
    if not top:
        return None, None
    branch = (git.run(["symbolic-ref", "-q", "--short", "HEAD"], workspace) or "").strip()
    return Path(top.strip()).resolve(), branch or "(detached HEAD)"


def base_python() -> str:
    """The base interpreter of the Python running xagent (outside any virtual environment)."""
    exe = getattr(sys, "_base_executable", None) or sys.executable
    return f"{exe} (Python {platform.python_version()})"


def environment_context(workspace: Path, add_dirs: list[str], git_top: Path | None,
                        branch: str | None, envs: list[str], base: str | None = None,
                        agent_notes: list[str] | None = None,
                        instructions: list[str] | None = None) -> str:
    """The Environment section of the first prompt."""
    lines = ["# Environment", "",
             f"- Operating system: {platform.system()} {platform.release()} ({platform.platform()})",
             f"- Workspace (your working directory): {workspace}"]
    if git_top is not None:
        lines.append(f"- Git: repository at {git_top}, current branch {branch}")
    else:
        lines.append("- Git: the workspace is not in a Git repository")
    if add_dirs:
        lines.append("- Additional directories you may use:")
        lines += [f"  - {d}" for d in add_dirs]
    else:
        lines.append("- Additional directories you may use: none")
    if instructions:
        lines.append("- Project instruction files (the user's instructions for every agent on this project; "
                     "read and follow them):")
        lines += [f"  - {f}" for f in instructions]
    else:
        lines.append("- Project instruction files: none found")
    if envs:
        lines.append("- Project Python environment (use it to run and test the project's code):")
        lines += [f"  - {e}" for e in envs]
    else:
        lines.append("- Project Python environment: none found in the workspace")
    if base:
        lines.append(f"- Base Python, outside any project environment (call it by this path): {base}")
    lines += [f"- {note}" for note in agent_notes or []]
    lines.append("- If the task needs access, tools or packages you do not have, report a requirement "
                 "rather than working around it.")
    return "\n".join(lines)


def added_dirs_note(new_dirs: list[str]) -> str:
    """Context for a follow-up that gives the agent more directories."""
    return "\n".join(["# Environment update", "",
                      "Claude has given you access to these additional directories:",
                      *[f"- {d}" for d in new_dirs]])
