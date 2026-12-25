"""Workspace evidence: snapshots before and after a run, of the workspace's Git
repository and of each additional authorised directory, and findings about changes
to the development environment's infrastructure, which is reserved for Claude
(docs/governance.md). A project's own deliverables, including its CI pipelines,
containers, databases and infrastructure code, are ordinary work and are not
flagged. The same rules apply wherever a file is: in the workspace or in an
additional directory."""

from __future__ import annotations

import fnmatch
import functools
import json
import os
import re
import subprocess
from pathlib import Path

from .attribution import AGENT, POSSIBLE, UNATTRIBUTED, UNKNOWN_ORIGIN, RunEvidence, attribute, real_key
from .common import XagentError, is_within, sha256_bytes
from .render import SPOOL_DIRNAME
from .process import resolve_executable


GIT_TIMEOUT_S = 60
HASH_SIZE_LIMIT = 50 * 1024 * 1024
CHEAP_FINGERPRINT_ABOVE = 2_000  # above this many changed entries, use size+mtime instead of hashes
MAX_LISTED_PATHS = 200
# An additional directory outside Git is compared by file metadata (path, size, modification
# time), never by content. Above this many files it is not tracked (reported, not silent).
MAX_WALK_FILES = 20_000

ENV_DIR_CANDIDATES = (".venv", "venv", "env", "node_modules")

# Files of the development environment's infrastructure, reserved for Claude, by category.
RESERVED_DIRS = {
    ".claude": "agent configuration", ".gemini": "agent configuration", ".agents": "agent configuration",
    ".codex": "agent configuration", ".codex-cli": "agent configuration",
    ".devcontainer": "development environment",
}
ORCHESTRATION = "orchestration system"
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


@functools.lru_cache(maxsize=1)
def orchestration_roots() -> tuple[Path, ...]:
    """The orchestration system's own folders, wherever they are: the skill folder this adapter
    runs from and, for an installed copy, the source folder its install manifest names."""
    skill = Path(__file__).resolve().parents[2]
    roots = [skill]
    try:
        source = json.loads((skill / ".install-manifest.json").read_text(encoding="utf-8")).get("source")
    except (OSError, ValueError, AttributeError):
        source = None
    if isinstance(source, str) and source:
        roots.append(Path(source).resolve())
    return tuple(roots)


def infra_category(base: Path, rel: str) -> str | None:
    """reserved_category, plus files of the orchestration system itself (by location)."""
    target = base / rel
    if any(is_within(target, root) for root in orchestration_roots()):
        return ORCHESTRATION
    return reserved_category(rel)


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


NOT_TRACKED_REASON = "the workspace is not inside a Git repository (or Git is unavailable)"


def change_detection(git: Git | None, workspace: Path) -> dict:
    """Whether file changes in workspace can be detected for a run (0.12.0 B2.1): the first step of
    take_snapshot, made before the provider brief so that the brief can say so. The snapshot before
    dispatch confirms it (runner._execute_run)."""
    if git is None or git.run(["rev-parse", "--show-toplevel"], workspace) is None:
        return {"tracked": False, "reason": NOT_TRACKED_REASON}
    return {"tracked": True, "reason": None}


# What the core monitoring sees, in one sentence, for results and the provider brief (R-GOV-08): what is compared,
# what is known only from the agent's own record (out_of_scope_write, recorded_changes), and what stays unseen.
MONITORED_SCOPE = ("file changes are detected after the run by comparing snapshots of the workspace's Git repository and "
                   "of the approved additional directories, except files that Git ignores. Nothing else is compared: a "
                   "write elsewhere, or to an ignored file in a read-only run, is reported only if the agent's own "
                   "record of its file tools shows it, and what a command wrote there is not seen")


def snapshot_gaps(before: dict | None, extra_before: dict[str, dict]) -> list[str]:
    """What the snapshots taken before (or after) a run cannot compare (0.12.0, final pass): the workspace outside
    Git, an additional directory with too many files outside Git, or one that is missing. Known before dispatch."""
    gaps = [] if before is not None else [NOT_TRACKED_REASON]
    for directory, snap in extra_before.items():
        if snap.get("kind") == "missing":
            gaps.append(f"additional directory {directory}: missing")
        elif snap.get("too_many"):
            gaps.append(f"additional directory {directory}: more than {MAX_WALK_FILES} files outside Git")
    return gaps


def monitoring_state(changes: dict, events: list[dict], dir_events: list[list[dict]]) -> dict:
    """What the comparison of the monitored scope found (0.12.0, final pass), after attribution:

    agent_changes: a changed path that the agent's own recorded action changed (attribution "agent");
    incomplete: some part of the scope could not be compared (outside Git, too many files, unreadable items),
    so no claim that nothing changed can be made;
    unattributed_changes: something changed, but it cannot be tied to the agent (no evidence, or only weaker
    evidence): not blamed on the agent, and no proof that nothing changed either;
    no_changes: the whole scope was compared and nothing changed in it."""
    parts = [("the workspace", changes)] + [(f"additional directory {d.get('directory')}", d)
                                           for d in changes.get("additional_dirs") or [] if "covered_by" not in d]
    gaps: list[str] = []
    counts = {"agent": 0, "possible": 0, "other": 0}
    changed = bool(events) or any(dir_events)
    for name, part in parts:
        if not part.get("tracked"):
            gaps.append(f"{name}: {part.get('reason') or 'not compared'}")
            continue
        if part.get("unreadable_count"):
            gaps.append(f"{name}: {part['unreadable_count']} item(s) could not be read")
        record = part.get("attribution") or {}
        counts["agent"] += len(record.get("agent_paths") or [])
        counts["possible"] += len(record.get("possible_paths") or [])
        counts["other"] += len(record.get("other_paths") or [])
        changed = changed or bool(part.get("changed_count"))
    state = ("agent_changes" if counts["agent"] else "incomplete" if gaps else
             "unattributed_changes" if changed else "no_changes")
    return {"state": state, "scope": MONITORED_SCOPE, "gaps": gaps, "changed_paths": counts}


def take_snapshot(git: Git | None, workspace: Path, limit_to_folder: bool = False) -> dict | None:
    """Git state and the changed files of the repository that holds workspace. With
    limit_to_folder, file changes and environments only within workspace (an additional directory
    inside another repository); the repository's Git state (HEAD, branches, configuration, hooks)
    is still recorded, without file contents."""
    if git is None:
        return None
    top_raw = git.run(["rev-parse", "--show-toplevel"], workspace)
    if top_raw is None:
        return None
    top = Path(top_raw.strip())
    limit = None
    if limit_to_folder:
        rel = Path(os.path.relpath(Path(workspace).resolve(), top.resolve())).as_posix()
        limit = None if rel == "." else rel
    status = git.run(["status", "--porcelain=v1", "-z", "--untracked-files=all",
                      *(["--", limit] if limit else [])], top)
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
    env_base = top / limit if limit else top
    env_key = (lambda d: f"{limit}/{d}") if limit else (lambda d: d)
    return {
        "top": str(top),
        "limit": limit,
        "head": (git.run(["rev-parse", "-q", "--verify", "HEAD"], top) or "").strip() or None,
        "branch": (git.run(["symbolic-ref", "-q", "--short", "HEAD"], top) or "").strip() or None,
        "refs": refs,
        "config": sha256_bytes((git.run(["config", "--local", "--list"], top) or "").encode())[:16],
        "hooks": dir_fingerprint(top / hooks_rel) if hooks_rel else None,
        "entries": entries,
        "files": {p: file_fingerprint(top / p, cheap) for p in entries},
        "env": {env_key(d): env_fingerprint(env_base / d) for d in ENV_DIR_CANDIDATES if is_env_dir(env_base / d)},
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
    limit = after.get("limit")
    committed = committed_paths(git, top, before["head"], after["head"])
    changed |= {p for p in committed if not limit or p == limit or p.startswith(limit + "/")}
    # The adapter's records and the render broker's spool are infrastructure, never the agent's work.
    changed = sorted(p for p in changed if not is_within(top / p, home) and SPOOL_DIRNAME not in p.split("/"))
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
    file_events(top, changed, before["env"], after["env"], access, event)
    changes = {
        "tracked": True,
        "repository": str(top),
        "changed_count": len(changed),
        "changed_paths": changed[:MAX_LISTED_PATHS],
        "head_before": before["head"], "head_after": after["head"],
        "branch_before": before["branch"], "branch_after": after["branch"],
    }
    return changes, events


# The finding of a change in a read-only run: the compatibility checks recognise it by this text (R-RUN-08).
READ_ONLY_CHANGE = "files changed during a read-only run"


def file_events(base: Path, changed: list[str], env_before: dict, env_after: dict, access: str,
                event) -> None:
    """The governance events of changed files and environments, the same wherever they are."""
    for d in sorted(set(env_before) | set(env_after)):
        if env_before.get(d) != env_after.get(d):
            event("environment", f"environment directory {d}/ changed (possible package installation)", [d])
    reserved: dict[str, list[str]] = {}
    for p in changed:
        category = infra_category(base, p)
        if category:
            reserved.setdefault(category, []).append(p)
    for category, category_paths in reserved.items():
        event("files", f"reserved infrastructure files changed ({category})", category_paths)
    manifests = [p for p in changed if is_manifest_path(p)]
    if manifests:
        event("manifest", "project manifests changed", manifests)
    if access == "read-only" and changed:
        event("files", READ_ONLY_CHANGE, changed)


# -- additional authorised directories -----------------------------------------------------

def dirs_to_track(dirs: list[str], workspace_top: str | None, exclude: list[Path]) -> tuple[list[str], list[dict]]:
    """Which additional directories need their own snapshot. One inside the workspace's repository
    is covered by its snapshot, one inside another listed directory by that one's, and the
    adapter's own folders are left out. Returns (directories, notes on the others)."""
    chosen: list[str] = []
    notes: list[dict] = []
    for d in sorted(dict.fromkeys(dirs), key=lambda x: len(str(Path(x).resolve()))):
        p = Path(d)
        if workspace_top and is_within(p, Path(workspace_top)):
            notes.append({"directory": d, "covered_by": "the workspace's repository snapshot"})
        elif any(is_within(p, Path(c)) for c in chosen):
            notes.append({"directory": d, "covered_by": "the snapshot of a listed directory that contains it"})
        elif any(is_within(p, x) for x in exclude):
            notes.append({"directory": d, "covered_by": "not tracked: the adapter's own records"})
        else:
            chosen.append(d)
    return chosen, notes


def walk_metadata(root: Path, exclude: list[Path]) -> dict:
    """Path, size and modification time of every file under root (no content is read), skipping
    .git, links and junctions, and recording environments by fingerprint only."""
    files: dict[str, str] = {}
    env: dict[str, str] = {}
    unreadable: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: unreadable.append(str(e.filename))):
        here = Path(dirpath)
        keep = []
        for name in dirnames:
            sub = here / name
            if name == ".git" or os.path.islink(sub) or os.path.isjunction(sub) or any(is_within(sub, x) for x in exclude):
                continue
            if is_env_dir(sub):
                env[sub.relative_to(root).as_posix()] = env_fingerprint(sub)
                continue
            keep.append(name)
        dirnames[:] = keep
        for name in filenames:
            path = here / name
            try:
                st = path.lstat()
            except OSError:
                unreadable.append(str(path))
                continue
            files[path.relative_to(root).as_posix()] = f"size:{st.st_size}:mtime:{st.st_mtime_ns}"
            if len(files) > MAX_WALK_FILES:
                return {"too_many": True}
    return {"files": files, "env": env, "unreadable": unreadable}


def snapshot_dirs(git: Git | None, dirs: list[str], exclude: list[Path]) -> dict[str, dict]:
    """A snapshot of each directory (from dirs_to_track): a Git snapshot limited to the directory
    when it is inside a Git repository, otherwise its file metadata."""
    out: dict[str, dict] = {}
    for d in dirs:
        p = Path(d)
        if not p.is_dir():
            out[d] = {"kind": "missing"}
            continue
        snap = take_snapshot(git, p, limit_to_folder=True)
        out[d] = {"kind": "git", "snapshot": snap} if snap is not None else {"kind": "metadata", **walk_metadata(p, exclude)}
    return out


def diff_dirs(before: dict[str, dict], after: dict[str, dict], access: str, home: Path,
              git: Git | None) -> list[tuple[dict, list[dict]]]:
    """(changes, events) for each additional directory, as diff_snapshots gives for the workspace;
    changes["directory"] names it and changes["base"] is the folder its paths are relative to."""
    results = []
    for d in before:
        b, a = before[d], after.get(d) or {"kind": "missing"}
        if b["kind"] == "git" and a["kind"] == "git":
            changes, events = diff_snapshots(b["snapshot"], a["snapshot"], access, home, git)
            changes.update(directory=d, method="git", base=a["snapshot"]["top"])
        elif b["kind"] == "metadata" and a["kind"] == "metadata":
            if b.get("too_many") or a.get("too_many"):
                changes, events = {"directory": d, "tracked": False,
                                   "reason": f"more than {MAX_WALK_FILES} files outside Git, so changes in it "
                                             "were not tracked"}, []
            else:
                changes, events = diff_metadata(Path(d), b, a, access, home)
        else:
            changes, events = {"directory": d, "tracked": False,
                               "reason": f"the directory was {b['kind']} before the run and {a['kind']} after it, "
                                         "so its changes were not compared"}, []
        results.append((changes, events))
    return results


def diff_metadata(root: Path, before: dict, after: dict, access: str, home: Path) -> tuple[dict, list[dict]]:
    events: list[dict] = []

    def event(kind: str, detail: str, paths: list[str] | None = None) -> None:
        events.append({"kind": kind, "detail": detail, "paths": paths or []})

    bf, af = before["files"], after["files"]
    changed = sorted(p for p in set(bf) | set(af) if bf.get(p) != af.get(p) and not is_within(root / p, home))
    file_events(root, changed, before["env"], after["env"], access, event)
    changes = {
        "directory": str(root), "tracked": True, "method": "metadata", "base": str(root),
        "changed_count": len(changed), "changed_paths": changed[:MAX_LISTED_PATHS],
        "basis": "file path, size and modification time (no file contents read)",
    }
    unreadable = sorted(set(before.get("unreadable", [])) | set(after.get("unreadable", [])))
    if unreadable:
        changes["unreadable"] = unreadable[:20]
        changes["unreadable_count"] = len(unreadable)
    return changes, events


# Commands that change Git state or environments: when one of the agent's commands that ran is such a
# command, a Git or environment change is the agent's.
GIT_WRITE_RE = re.compile(
    r"\bgit(?:\.exe)?\b(?:\s+-{1,2}[\w.-]+(?:[ =]\S+)?)*\s+(?:commit|merge|rebase|reset|checkout|"
    r"switch|branch|tag|stash|cherry-pick|revert|am|apply|pull|fetch|push|config|update-ref|init|"
    r"remote|worktree|gc|notes)\b", re.I)
ENV_WRITE_RE = re.compile(
    r"\b(?:pip3?|uv|poetry|conda|mamba|micromamba|npm|pnpm|yarn)\b(?:\s+\S+){0,3}?\s+"
    r"(?:install|add|remove|uninstall|update|upgrade|sync|ci|create)\b|-m\s+(?:pip|venv|virtualenv)\b|"
    r"\bvirtualenv\b", re.I)


def attribute_events(events: list[dict], changes: dict, ev: RunEvidence) -> tuple[list[dict], list[str]]:
    """Turn change events into governance limitations, using evidence of the agent's actions
    (attribution module), and record the attribution of every changed path in changes, and the agent's
    own paths in the event (agent_paths, absolute; recorded_changes).

    Returns (limitations, warnings). Per file: "agent" (a structured file modification) and
    "possible" (weaker evidence) are limitations when the event is one (reserved infrastructure, a
    change during a read-only run), "unknown" (no evidence, incomplete record) is one too, and
    "unattributed" (no evidence, complete record) is a warning only: it is not blamed on the agent.
    A Git or package event is the agent's when a command of the agent that ran, or its report, is
    such a command. Project manifests are never limitations (a warning only).
    """
    limitations: list[dict] = []
    unattributed: list[str] = []
    manifest_notes: list[str] = []
    fallback = UNATTRIBUTED if ev.complete else UNKNOWN_ORIGIN
    commands = ev.command_text()
    classes: dict[str, str] = {}
    base = changes.get("base") or changes.get("repository") or ""
    if changes.get("tracked"):
        listed = list(changes.get("changed_paths") or [])
        needed = list(dict.fromkeys([*listed, *(p for e in events if e["kind"] in ("files", "manifest")
                                               for p in e["paths"])]))
        classes, record = attribute(needed, listed, base, ev)
        changes["attribution"] = record

    def report(attribution: str, detail: str) -> None:
        if attribution == UNATTRIBUTED:
            unattributed.append(detail)
        else:
            limitations.append({"kind": "governance", "basis": "workspace_evidence",
                                "attribution": attribution, "detail": detail})

    for event in events:
        if event["kind"] == "manifest":  # ordinary project files: never a limitation
            manifest_notes += [p for p in event["paths"] if classes.get(p) in (AGENT, POSSIBLE)]
            continue
        if event["kind"] == "files":
            groups: dict[str, list[str]] = {}
            for p in event["paths"]:
                groups.setdefault(classes.get(p, fallback), []).append(p)
            event["agent_paths"] = [os.path.join(base, p) for p in groups.get(AGENT, [])]
            for attribution in (AGENT, POSSIBLE, UNKNOWN_ORIGIN, UNATTRIBUTED):
                paths = groups.get(attribution)
                if not paths:
                    continue
                detail = f"{event['detail']}: {', '.join(paths[:10])}"
                if attribution == POSSIBLE:
                    detail += (" (only weaker evidence links them to the agent: a command or its own report names "
                               "them; check who changed them)")
                report(attribution, detail)
            continue
        rx = GIT_WRITE_RE if event["kind"] == "git" else ENV_WRITE_RE
        found = rx.search(commands)
        if found:
            report(AGENT, f"{event['detail']}; evidence: \u00ab{found.group(0)[:120]}\u00bb")
        else:
            report(fallback, event["detail"])

    if changes.get("tracked"):
        changes["attribution"]["unattributed_events"] = unattributed
    warnings = []
    if unattributed:
        warnings.append("changed during the run with no evidence that the agent made the change (Claude, the "
                        "user, another agent's run, or a command of the agent that does not name the file may "
                        "have made it; check before crediting it): " + "; ".join(unattributed))
    if manifest_notes:
        warnings.append("the agent changed project manifests, which are ordinary project files but can also "
                        "declare dependencies (dependency management is reserved for Claude): check whether "
                        "their dependency sections changed: " + ", ".join(manifest_notes[:10]))
    return limitations, warnings


def recorded_changes(inside: list[str], events: list[dict]) -> list[dict]:
    """The read-only finding of the changes that only the agent's own record shows (R-GOV-09, UD-19): its successful
    structured writes in the workspace and the approved additional directories (attribution.scope_writes) which the
    comparison has not already reported as the agent's (events, after attribute_events). Git may ignore the file, or
    nothing was compared there. It is no detection of file changes: monitoring_state does not count it."""
    reported = {real_key(p) for event in events for p in event.get("agent_paths") or []}
    paths = [p for p in inside if real_key(p) not in reported]
    if not paths:
        return []
    shown = ", ".join(paths[:10]) + (f" (and {len(paths) - 10} more)" if len(paths) > 10 else "")
    return [{"kind": "governance", "basis": "agent_actions", "attribution": AGENT, "paths": paths,
             "detail": f"{READ_ONLY_CHANGE}, shown by the agent's own record of its file tools: {shown}"}]
