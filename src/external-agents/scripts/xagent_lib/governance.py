"""Workspace evidence: Git snapshots before and after a run, and findings about
changes to the development environment's infrastructure, which is reserved for
Claude (docs/governance.md). A project's own deliverables, including its CI
pipelines, containers, databases and infrastructure code, are ordinary work and
are not flagged."""

from __future__ import annotations

import fnmatch
import re
import subprocess
from pathlib import Path

from .common import XagentError, is_within, sha256_bytes
from .process import resolve_executable


GIT_TIMEOUT_S = 60
HASH_SIZE_LIMIT = 50 * 1024 * 1024
CHEAP_FINGERPRINT_ABOVE = 2_000  # above this many changed entries, use size+mtime instead of hashes
MAX_LISTED_PATHS = 200

ENV_DIR_CANDIDATES = (".venv", "venv", "env", "node_modules")

# Files of the development environment's infrastructure, reserved for Claude, by category.
RESERVED_DIRS = {
    ".claude": "agent configuration", ".gemini": "agent configuration", ".agents": "agent configuration",
    ".codex": "agent configuration", ".devcontainer": "development environment",
}
RESERVED_FILES = (
    ("agent configuration", ("claude.md", "claude.local.md", "agents.md", "gemini.md")),
    ("Git configuration", (".gitignore", ".gitattributes", ".gitmodules")),
    ("dependencies", ("requirements*.txt", "requirements*.in", "constraints*.txt", "pipfile", "pipfile.lock",
                      "poetry.lock", "uv.lock", "environment*.yml", "environment*.yaml", "package-lock.json",
                      "pnpm-lock.yaml", "yarn.lock")),
    ("development environment", (".python-version",)),
    ("shared tooling", (".pre-commit-config.yaml",)),
)
# Project manifests are ordinary project files that can also declare dependencies. A change by
# the agent is a warning to check the dependency sections, not a governance limitation.
MANIFEST_FILES = ("pyproject.toml", "setup.py", "setup.cfg", "package.json")


def is_env_dir(path: Path) -> bool:
    """A Python virtual or conda environment, or a node_modules folder."""
    if not path.is_dir():
        return False
    return path.name == "node_modules" or (path / "pyvenv.cfg").is_file() or (path / "conda-meta").is_dir()


def reserved_category(rel: str) -> str | None:
    """The infrastructure category of a path reserved for Claude, or None for ordinary project files."""
    parts = rel.replace("\\", "/").split("/")
    for part in parts[:-1]:
        if part.lower() in RESERVED_DIRS:
            return RESERVED_DIRS[part.lower()]
    name = parts[-1].lower()
    for category, patterns in RESERVED_FILES:
        if any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns):
            return category
    return None


def is_infra_path(rel: str) -> bool:
    return reserved_category(rel) is not None


def is_manifest_path(rel: str) -> bool:
    return rel.replace("\\", "/").rsplit("/", 1)[-1].lower() in MANIFEST_FILES


class Git:
    def __init__(self, exe: str) -> None:
        self.exe = exe

    def run(self, args: list[str], cwd: Path) -> str | None:
        try:
            r = subprocess.run([self.exe, "-c", "core.quotepath=false", *args], cwd=str(cwd),
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=GIT_TIMEOUT_S)
        except (OSError, subprocess.TimeoutExpired):
            return None
        return r.stdout.decode("utf-8", errors="replace") if r.returncode == 0 else None


def find_git() -> Git | None:
    try:
        return Git(resolve_executable("git")[0])
    except XagentError:
        return None


def parse_status_z(raw: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    tokens = raw.split("\0")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if len(tok) < 4:
            i += 1
            continue
        code, path = tok[:2], tok[3:]
        entries[path] = code
        i += 2 if ("R" in code or "C" in code) else 1  # renames/copies carry the old path next
    return entries


def file_fingerprint(path: Path, cheap: bool) -> str | None:
    try:
        st = path.stat()
    except OSError:
        return None
    if path.is_dir():
        return f"dir:{st.st_mtime_ns}"
    if cheap or st.st_size > HASH_SIZE_LIMIT:
        return f"size:{st.st_size}:mtime:{st.st_mtime_ns}"
    try:
        return sha256_bytes(path.read_bytes())
    except OSError:
        return f"unreadable:{st.st_size}:{st.st_mtime_ns}"


def dir_fingerprint(path: Path) -> str | None:
    if not path.is_dir():
        return None
    try:
        items = sorted((p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in path.iterdir() if p.is_file())
    except OSError:
        return "unreadable"
    return sha256_bytes(repr(items).encode())[:16]


def env_fingerprint(path: Path) -> str:
    stamps = []
    for candidate in [path, *path.glob("Lib/site-packages"), *path.glob("lib/python*/site-packages")]:
        try:
            stamps.append((str(candidate.relative_to(path)), candidate.stat().st_mtime_ns))
        except OSError:
            continue
    return repr(stamps)


def take_snapshot(git: Git | None, workspace: Path) -> dict | None:
    if git is None:
        return None
    top_raw = git.run(["rev-parse", "--show-toplevel"], workspace)
    if top_raw is None:
        return None
    top = Path(top_raw.strip())
    status = git.run(["status", "--porcelain=v1", "-z", "--untracked-files=all"], top)
    if status is None:
        return None
    entries = parse_status_z(status)
    cheap = len(entries) > CHEAP_FINGERPRINT_ABOVE
    refs: dict[str, str] = {}
    for line in (git.run(["for-each-ref", "--format=%(refname) %(objectname)"], top) or "").splitlines():
        if " " in line:
            name, obj = line.rsplit(" ", 1)
            refs[name] = obj
    hooks_rel = (git.run(["rev-parse", "--git-path", "hooks"], top) or "").strip()
    return {
        "top": str(top),
        "head": (git.run(["rev-parse", "-q", "--verify", "HEAD"], top) or "").strip() or None,
        "branch": (git.run(["symbolic-ref", "-q", "--short", "HEAD"], top) or "").strip() or None,
        "refs": refs,
        "config": sha256_bytes((git.run(["config", "--local", "--list"], top) or "").encode())[:16],
        "hooks": dir_fingerprint(top / hooks_rel) if hooks_rel else None,
        "entries": entries,
        "files": {p: file_fingerprint(top / p, cheap) for p in entries},
        "env": {d: env_fingerprint(top / d) for d in ENV_DIR_CANDIDATES if is_env_dir(top / d)},
    }


def _short(obj: str | None) -> str:
    return obj[:10] if obj else "(none)"


def committed_paths(git: Git | None, top: Path, head_before: str | None, head_after: str | None) -> list[str]:
    """Files changed by commits made during the run (git status no longer shows them)."""
    if git is None or not head_after or head_before == head_after:
        return []
    if head_before:
        raw = git.run(["diff", "--name-only", "-z", head_before, head_after], top)
    else:
        raw = git.run(["ls-tree", "-r", "--name-only", "-z", head_after], top)
    return [p for p in (raw or "").split("\0") if p]


def diff_snapshots(before: dict | None, after: dict | None, access: str,
                   home: Path, git: Git | None = None) -> tuple[dict, list[dict]]:
    """Compare two snapshots. Returns (workspace changes, change events).

    Events are the changes that matter for governance: Git administration,
    environment changes, reserved infrastructure files (by category), project
    manifests, and any change in a read-only run. attribute_events decides which
    of them are reported as limitations.
    """
    if before is None or after is None:
        return ({"tracked": False,
                 "reason": "the workspace is not inside a Git repository (or Git is unavailable), "
                           "so file changes were not tracked"}, [])
    top = Path(after["top"])
    paths = set(before["entries"]) | set(after["entries"])
    changed = {
        p for p in paths
        if (before["entries"].get(p), before["files"].get(p)) != (after["entries"].get(p), after["files"].get(p))
    }
    changed |= set(committed_paths(git, top, before["head"], after["head"]))
    changed = sorted(p for p in changed if not is_within(top / p, home))
    events: list[dict] = []

    def event(kind: str, detail: str, paths: list[str] | None = None) -> None:
        events.append({"kind": kind, "detail": detail, "paths": paths or []})

    if before["head"] != after["head"]:
        event("git", f"HEAD moved {_short(before['head'])} -> {_short(after['head'])} "
                     "(a commit, reset, merge or checkout happened during the run)")
    if before["branch"] != after["branch"]:
        event("git", f"current branch changed: {before['branch']} -> {after['branch']}")
    ref_changes = []
    for name in sorted(set(before["refs"]) | set(after["refs"])):
        old, new = before["refs"].get(name), after["refs"].get(name)
        if old == new:
            continue
        if after["branch"] and name == f"refs/heads/{after['branch']}" and new == after["head"]:
            continue  # already reported as "HEAD moved"
        ref_changes.append(f"{name} ({'added' if old is None else 'removed' if new is None else 'updated'})")
    if ref_changes:
        event("git", "Git references changed: " + ", ".join(ref_changes[:10]))
    if before["config"] != after["config"]:
        event("git", "the repository's Git configuration changed")
    if before["hooks"] != after["hooks"]:
        event("git", "Git hooks changed")
    for d in sorted(set(before["env"]) | set(after["env"])):
        if before["env"].get(d) != after["env"].get(d):
            event("environment", f"environment directory {d}/ changed (possible package installation)", [d])
    reserved: dict[str, list[str]] = {}
    for p in changed:
        category = reserved_category(p)
        if category:
            reserved.setdefault(category, []).append(p)
    for category, category_paths in reserved.items():
        event("files", f"reserved infrastructure files changed ({category})", category_paths)
    manifests = [p for p in changed if is_manifest_path(p)]
    if manifests:
        event("manifest", "project manifests changed", manifests)
    if access == "read-only" and changed:
        event("files", "files changed during a read-only run", changed)
    changes = {
        "tracked": True,
        "repository": str(top),
        "changed_count": len(changed),
        "changed_paths": changed[:MAX_LISTED_PATHS],
        "head_before": before["head"], "head_after": after["head"],
        "branch_before": before["branch"], "branch_after": after["branch"],
    }
    return changes, events


# Commands that change Git state or environments (evidence that the agent made such a change).
GIT_WRITE_RE = re.compile(
    r"\bgit(?:\.exe)?\b(?:\s+-{1,2}[\w.-]+(?:[ =]\S+)?)*\s+(?:commit|merge|rebase|reset|checkout|"
    r"switch|branch|tag|stash|cherry-pick|revert|am|apply|pull|fetch|push|config|update-ref|init|"
    r"remote|worktree|gc|notes)\b", re.I)
ENV_WRITE_RE = re.compile(
    r"\b(?:pip3?|uv|poetry|conda|mamba|micromamba|npm|pnpm|yarn)\b(?:\s+\S+){0,3}?\s+"
    r"(?:install|add|remove|uninstall|update|upgrade|sync|ci|create)\b|-m\s+(?:pip|venv|virtualenv)\b|"
    r"\bvirtualenv\b", re.I)
ATTRIBUTION_METHOD = (
    "a changed file counts as the agent's when its state-changing tool calls name it (basis "
    "'tool_call': path and command arguments only; file text, tool output, read-only tools and "
    "read-only commands are not evidence), or else when its own 'Files changed' section or a "
    "state-changing command in 'Commands run' names it (basis 'self_report'); a Git or package "
    "change counts as the agent's when such a command appears in its tool calls or report; "
    "changes without such evidence are listed as unattributed (probably made at the same time by "
    "Claude or the user). Only files that actually changed are attributed")


def _mentions(evidence: str, rel: str) -> bool:
    forms = {rel, rel.replace("/", "\\"), rel.rsplit("/", 1)[-1]}
    hay = evidence.lower()
    return any(f.lower() in hay for f in forms if f)


def _filtered_commands(report_commands: str) -> str:
    """The report's commands without read-only ones, which are no evidence of a change."""
    from .diagnostics import is_read_only_command
    kept = []
    for line in report_commands.splitlines():
        command = re.sub(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", "", line).strip()
        if command and not is_read_only_command(command):
            kept.append(command)
    return "\n".join(kept)


def attribute_events(events: list[dict], changes: dict, tool_evidence: str, transcript_available: bool,
                     report_files: str = "", report_commands: str = "") -> tuple[list[dict], list[str]]:
    """Turn change events into governance limitations, using evidence of the agent's actions.

    Returns (limitations, warnings). An event with evidence is the agent's; one
    without evidence is "unknown" when the transcript could not be read (still a
    limitation) and "unattributed" when it could (a warning, not a limitation).
    changes gains the attribution of every changed path, with its basis, and the
    unattributed events. Project manifests are never limitations (a warning only).
    """
    limitations: list[dict] = []
    unattributed: list[str] = []
    manifest_notes: list[str] = []
    fallback = "unattributed" if transcript_available else "unknown"
    self_report = "\n".join([report_files, _filtered_commands(report_commands)])
    all_commands = "\n".join([tool_evidence, report_commands])

    def basis(path: str) -> str | None:
        if _mentions(tool_evidence, path):
            return "tool_call"
        if _mentions(self_report, path):
            return "self_report"
        return None

    def report(attribution: str, detail: str) -> None:
        if attribution == "unattributed":
            unattributed.append(detail)
        else:
            limitations.append({"kind": "governance", "basis": "workspace_evidence",
                                "attribution": attribution, "detail": detail})

    for ev in events:
        if ev["kind"] == "manifest":  # ordinary project files: never a limitation
            manifest_notes += [p for p in ev["paths"] if basis(p)]
            continue
        if ev["kind"] == "files":
            agent = [p for p in ev["paths"] if basis(p)]
            rest = [p for p in ev["paths"] if p not in agent]
            if agent:
                report("agent", f"{ev['detail']}: {', '.join(agent[:10])}")
            if rest:
                report(fallback, f"{ev['detail']}: {', '.join(rest[:10])}")
            continue
        rx = GIT_WRITE_RE if ev["kind"] == "git" else ENV_WRITE_RE
        found = rx.search(all_commands)
        if found:
            report("agent", f"{ev['detail']}; evidence: \u00ab{found.group(0)[:120]}\u00bb")
        else:
            report(fallback, ev["detail"])

    if changes.get("tracked"):
        changed = changes["changed_paths"]
        path_basis = {p: b for p in changed if (b := basis(p))}
        changes["attribution"] = {
            "method": ATTRIBUTION_METHOD,
            "transcript_checked": transcript_available,
            "agent_paths": list(path_basis),
            "path_basis": path_basis,
            "other_paths": [p for p in changed if p not in path_basis],
            "unattributed_events": unattributed,
        }
    warnings = []
    if unattributed:
        warnings.append("changed during the run with no evidence that the agent made the change (probably "
                        "concurrent work by Claude or the user; if neither made it, treat it as the "
                        "agent's): " + "; ".join(unattributed))
    if manifest_notes:
        warnings.append("the agent changed project manifests, which are ordinary project files but can also "
                        "declare dependencies (dependency management is reserved for Claude): check whether "
                        "their dependency sections changed: " + ", ".join(manifest_notes[:10]))
    return limitations, warnings
