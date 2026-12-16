#!/usr/bin/env python3
"""Install, update or remove the external-agents skill (standard library only).

  py -3.13 -I tools/install.py --project DIR [--dry-run] [--force]     project level (the pilot)
  py -3.13 -I tools/install.py --user [--dry-run] [--force]            user level (Phase 5 only)
  py -3.13 -I tools/install.py (--project DIR | --user) --uninstall [--dry-run] [--force]

The skill folder (src/external-agents: SKILL.md, reference/, scripts/, config/) is copied to
<DIR>/.claude/skills/external-agents, or to <Claude configuration folder>/skills/external-agents for
--user (CLAUDE_CONFIG_DIR, else ~/.claude). A manifest (.install-manifest.json) records every
installed file with its SHA-256, so an update or removal touches only files this installer put
there, and refuses (without --force) when an installed file was changed in place or the target holds
a folder this installer did not create. Nothing else is changed: no settings, no permissions, no
records. The records folder is chosen at run time (see reference/adapter.md).
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

SKILL_NAME = "external-agents"
SOURCE = Path(__file__).resolve().parents[1] / "src" / SKILL_NAME
PARTS = ("SKILL.md", "reference", "scripts", "config")
MANIFEST = ".install-manifest.json"
MANIFEST_SCHEMA = "xagent.install/1"


class InstallError(Exception):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_files(source: Path) -> dict[str, Path]:
    """The files to install, keyed by their path relative to the skill folder (POSIX form)."""
    if not (source / "SKILL.md").is_file():
        raise InstallError(f"not a skill folder (no SKILL.md): {source}")
    files: dict[str, Path] = {}
    for part in PARTS:
        root = source / part
        if root.is_file():
            files[part] = root
            continue
        if not root.is_dir():
            raise InstallError(f"missing part of the skill: {root}")
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo"):
                files[path.relative_to(source).as_posix()] = path
    return files


def claude_config_dir() -> Path:
    d = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(d).expanduser() if d else Path.home() / ".claude"


def target_for(args: argparse.Namespace) -> Path:
    if args.user:
        return claude_config_dir() / "skills" / SKILL_NAME
    project = Path(args.project).expanduser()
    if not project.is_dir():
        raise InstallError(f"--project is not a directory: {args.project}")
    return project.resolve() / ".claude" / "skills" / SKILL_NAME


def read_manifest(target: Path) -> dict | None:
    path = target / MANIFEST
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallError(f"the install manifest is unreadable: {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA or not isinstance(data.get("files"), dict):
        raise InstallError(f"{path} is not an install manifest ({MANIFEST_SCHEMA})")
    return data


def local_changes(target: Path, manifest: dict) -> list[str]:
    """Installed files that were changed or deleted in place since installation."""
    changed = []
    for rel, digest in manifest["files"].items():
        path = target / rel
        if not path.is_file():
            changed.append(f"{rel} (deleted)")
        elif sha256(path) != digest:
            changed.append(f"{rel} (modified)")
    return changed


def unexpected_files(target: Path, manifest: dict) -> list[str]:
    """Files in the target that the installer did not put there (bytecode excepted)."""
    known = set(manifest["files"]) | {MANIFEST}
    out = []
    for path in sorted(target.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            rel = path.relative_to(target).as_posix()
            if rel not in known:
                out.append(rel)
    return out


def check_existing(target: Path, force: bool) -> dict | None:
    if not target.exists():
        return None
    manifest = read_manifest(target)
    if manifest is None:
        raise InstallError(f"{target} exists but was not installed by this installer (no {MANIFEST}); "
                           "remove or rename it yourself after checking its contents")
    problems = local_changes(target, manifest)
    extra = unexpected_files(target, manifest)
    if (problems or extra) and not force:
        raise InstallError("the installed copy was changed in place: " + ", ".join(problems + [f"{e} (added)" for e in extra])
                           + ". Move those changes into the source, or pass --force to discard them")
    return manifest


def remove_installed(target: Path, manifest: dict) -> list[str]:
    removed = []
    for rel in manifest["files"]:
        path = target / rel
        if path.is_file():
            path.unlink()
            removed.append(rel)
    for cache in sorted(target.rglob("__pycache__"), reverse=True):
        shutil.rmtree(cache)
    (target / MANIFEST).unlink(missing_ok=True)
    for folder in sorted((p for p in target.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    if target.is_dir() and not any(target.iterdir()):
        target.rmdir()
    return removed


def install(source: Path, target: Path, *, dry_run: bool, force: bool) -> dict:
    files = source_files(source)
    existing = check_existing(target, force)
    plan = {"action": "update" if existing else "install", "source": str(source), "target": str(target),
            "files": len(files), "dry_run": dry_run}
    if existing:
        plan["previous"] = {"installed_at": existing.get("installed_at"), "version": existing.get("version")}
    if dry_run:
        plan["file_list"] = sorted(files)
        return plan
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{SKILL_NAME}-staging-", dir=target.parent))
    try:
        digests = {}
        for rel, path in files.items():
            dest = staging / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
            digests[rel] = sha256(dest)
            if digests[rel] != sha256(path):
                raise InstallError(f"copy verification failed for {rel}")
        manifest = {"schema": MANIFEST_SCHEMA, "skill": SKILL_NAME, "version": skill_version(source),
                    "installed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                    "source": str(source), "files": digests}
        (staging / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
        if existing:
            remove_installed(target, existing)
            if target.exists():  # only bytecode or emptied folders can remain; anything else was refused above
                shutil.rmtree(target)
        staging.rename(target)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=False)
        raise
    plan["version"] = manifest["version"]
    return plan


def uninstall(target: Path, *, dry_run: bool, force: bool) -> dict:
    if not target.exists():
        return {"action": "uninstall", "target": str(target), "status": "not installed", "dry_run": dry_run}
    manifest = check_existing(target, force)
    plan = {"action": "uninstall", "target": str(target), "files": len(manifest["files"]), "dry_run": dry_run}
    if not dry_run:
        plan["removed"] = len(remove_installed(target, manifest))
        if target.exists():
            plan["left_in_place"] = [p.relative_to(target).as_posix() for p in target.rglob("*")]
    return plan


def skill_version(source: Path) -> str | None:
    common = source / "scripts" / "xagent_lib" / "common.py"
    for line in common.read_text(encoding="utf-8").splitlines():
        if line.startswith("XAGENT_VERSION"):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install the external-agents skill.")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--project", help="project folder: installs to <project>/.claude/skills/external-agents")
    where.add_argument("--user", action="store_true", help="user level: <Claude configuration folder>/skills")
    parser.add_argument("--uninstall", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen; change nothing")
    parser.add_argument("--force", action="store_true", help="discard changes made in place in the installed copy")
    parser.add_argument("--source", default=str(SOURCE), help=argparse.SUPPRESS)  # tests only
    args = parser.parse_args(argv)
    try:
        target = target_for(args)
        if args.uninstall:
            result = uninstall(target, dry_run=args.dry_run, force=args.force)
        else:
            result = install(Path(args.source), target, dry_run=args.dry_run, force=args.force)
    except InstallError as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
