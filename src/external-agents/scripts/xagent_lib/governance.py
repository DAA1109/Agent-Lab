"""Workspace evidence: Git snapshots before and after a run, and findings about
infrastructure changes that are reserved for Claude."""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

from .common import XagentError, is_within, sha256_bytes
from .process import resolve_executable


GIT_TIMEOUT_S = 60
HASH_SIZE_LIMIT = 50 * 1024 * 1024
CHEAP_FINGERPRINT_ABOVE = 2_000  # above this many changed entries, use size+mtime instead of hashes
MAX_LISTED_PATHS = 200

ENV_DIR_CANDIDATES = (".venv", "venv", "env", "node_modules")
INFRA_DIRS = {".claude", ".gemini", ".agents", ".github", ".devcontainer"}
INFRA_FILES = (
    "requirements*.txt", "requirements*.in", "constraints*.txt", "pyproject.toml", "setup.py",
    "setup.cfg", "pipfile", "pipfile.lock", "poetry.lock", "uv.lock", "environment*.yml",
    "environment*.yaml", ".python-version", ".pre-commit-config.yaml", "package.json",
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", ".gitignore", ".gitattributes",
    ".gitmodules", "claude.md", "agents.md", "gemini.md",
)


def is_env_dir(path: Path) -> bool:
    """A Python virtual or conda environment, or a node_modules folder."""
    if not path.is_dir():
        return False
    return path.name == "node_modules" or (path / "pyvenv.cfg").is_file() or (path / "conda-meta").is_dir()


def is_infra_path(rel: str) -> bool:
    parts = rel.replace("\\", "/").split("/")
    if any(p.lower() in INFRA_DIRS for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in INFRA_FILES)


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


def diff_snapshots(before: dict | None, after: dict | None, access: str,
                   home: Path) -> tuple[dict, list[dict]]:
    if before is None or after is None:
        return ({"tracked": False,
                 "reason": "the workspace is not inside a Git repository (or Git is unavailable), "
                           "so file changes were not tracked"}, [])
    top = Path(after["top"])
    paths = set(before["entries"]) | set(after["entries"])
    changed = sorted(
        p for p in paths
        if (before["entries"].get(p), before["files"].get(p)) != (after["entries"].get(p), after["files"].get(p))
        and not is_within(top / p, home)
    )
    findings: list[dict] = []

    def governance(detail: str) -> None:
        findings.append({"kind": "governance", "basis": "workspace_evidence", "detail": detail})

    if before["head"] != after["head"]:
        governance(f"HEAD moved {_short(before['head'])} -> {_short(after['head'])} "
                   "(a commit, reset, merge or checkout happened during the run)")
    if before["branch"] != after["branch"]:
        governance(f"current branch changed: {before['branch']} -> {after['branch']}")
    ref_changes = []
    for name in sorted(set(before["refs"]) | set(after["refs"])):
        old, new = before["refs"].get(name), after["refs"].get(name)
        if old == new:
            continue
        if after["branch"] and name == f"refs/heads/{after['branch']}" and new == after["head"]:
            continue  # already reported as "HEAD moved"
        ref_changes.append(f"{name} ({'added' if old is None else 'removed' if new is None else 'updated'})")
    if ref_changes:
        governance("Git references changed: " + ", ".join(ref_changes[:10]))
    if before["config"] != after["config"]:
        governance("the repository's Git configuration changed")
    if before["hooks"] != after["hooks"]:
        governance("Git hooks changed")
    for d in sorted(set(before["env"]) | set(after["env"])):
        if before["env"].get(d) != after["env"].get(d):
            governance(f"environment directory {d}/ changed (possible package installation)")
    infra = [p for p in changed if is_infra_path(p)]
    if infra:
        governance("infrastructure files changed: " + ", ".join(infra[:10]))
    if access == "read-only" and changed:
        governance(f"{len(changed)} file(s) changed during a read-only run")
    changes = {
        "tracked": True,
        "repository": str(top),
        "attribution": "changes observed during the run; changes made at the same time by "
                       "Claude or the user cannot be told apart",
        "changed_count": len(changed),
        "changed_paths": changed[:MAX_LISTED_PATHS],
        "head_before": before["head"], "head_after": after["head"],
        "branch_before": before["branch"], "branch_after": after["branch"],
    }
    return changes, findings
