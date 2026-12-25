#!/usr/bin/env python3
"""Install, update or remove PaperCopter's external-agents skill, or set up PaperCopter at user level.

  py -3.13 -I tools/install.py --user --setup [--dry-run] [--force]    skill, Codex environment and codex-lab
  py -3.13 -I tools/install.py --user [--dry-run] [--force]            the skill alone, user level
  py -3.13 -I tools/install.py --project DIR [--dry-run] [--force]     the skill alone, one project
  py -3.13 -I tools/install.py (--project DIR | --user) --uninstall [--dry-run] [--force]      the skill

The skill folder (src/external-agents: SKILL.md, reference/, scripts/, config/) is copied to
<DIR>/.claude/skills/external-agents, or to <Claude configuration folder>/skills/external-agents for
--user (CLAUDE_CONFIG_DIR, else ~/.claude). A manifest (.install-manifest.json) records every installed
file with its SHA-256, the package's fingerprint and what Git knows about the source. An update or
removal touches only files this installer put there, and refuses (without --force) when an installed
file was changed in place or the target holds a folder this installer did not create.

An update first prepares and checks the complete new copy, then moves the installed one aside, moves the
new one in and checks it there. Only then is the old copy deleted; if a step fails, it goes back
(replacement.py). A package that is already installed and in order is left as it is.

Nothing else is changed: no settings, no permissions, no records, no policy review. What is still missing
before xagent can delegate is reported under "readiness" and does not count as a failed installation.
--setup is in infrastructure_setup.py, which is loaded for that option only.

Prints one JSON object. Exit codes: 0 done, or nothing to do; 1 failed; 2 wrong options. With --setup also
3: its components are in place, but steps are left that it does not take ("next_steps").
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves this folder off the import path

from replacement import InstallError, Replacement, describe, failure, sha256  # noqa: E402  (needs the lines above)

SKILL_NAME = "external-agents"
SOURCE = Path(__file__).resolve().parents[1] / "src" / SKILL_NAME
PARTS = ("SKILL.md", "reference", "scripts", "config")
CHARTER = "config/charter.md"
MANIFEST = ".install-manifest.json"
MANIFEST_SCHEMA = "xagent.install/1"
RELEASE_TAGS = "xagent-v*"
TIMEOUT_S = 60


# ---------------------------------------------------------------- the package

def package_fingerprint(digests: dict[str, str]) -> str:
    """One checksum for a package, by the rule of verify_install.py."""
    return hashlib.sha256("".join(f"{h}  {f}\n" for f, h in sorted(digests.items())).encode("utf-8")).hexdigest()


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


def skill_version(source: Path) -> str | None:
    common = source / "scripts" / "xagent_lib" / "common.py"
    for line in common.read_text(encoding="utf-8").splitlines():
        if line.startswith("XAGENT_VERSION"):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def source_identity(source: Path, digests: dict[str, str]) -> dict:
    """What Git knows about this package. It compares contents; a version number proves nothing.

    release      the files are the commit's, and a release tag holds the same package (commits after the
                 tag may have changed other files, such as documentation)
    development  the files are the commit's, and no release tag holds this package
    modified     files of the package differ from the commit
    unknown      no usable Git information
    """
    def git(*args: str, required: bool = True) -> bytes:
        r = subprocess.run(["git", "-C", str(source), *args], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=TIMEOUT_S)
        if r.returncode and required:
            raise InstallError((r.stderr.decode("utf-8", "replace").strip().splitlines() or ["git failed"])[0])
        return r.stdout

    try:
        tree = git("rev-parse", "--verify", "HEAD:./")  # fails if this folder is not part of the commit
        commit = git("rev-parse", "HEAD").decode().strip()
        with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", "HEAD"))) as tar:
            committed = {m.name: hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in tar if m.isfile()}
        changed = sorted(f for f in {*digests, *committed}
                         if digests.get(f) != committed.get(f) and f.split("/")[0] in PARTS)
        tags = [] if changed else [tag for tag in git("tag", "--list", RELEASE_TAGS).decode().split()
                                   if git("rev-parse", "--verify", f"{tag}:./", required=False) == tree]
    except (OSError, subprocess.TimeoutExpired, tarfile.TarError, InstallError) as exc:
        return {"status": "unknown", "reason": describe(exc)}
    return {"status": "modified" if changed else "release" if tags else "development", "commit": commit,
            "release_tags": tags, "changed_files": changed}


def source_warnings(identity: dict) -> list[str]:
    commit = identity.get("commit", "")[:7]
    return {"release": [],
            "development": [f"not a release: no release tag holds this package (commit {commit})"],
            "modified": [f"not a release: {len(identity.get('changed_files', []))} files of the package differ from "
                         f"commit {commit} (changed_files)"],
            "unknown": [f"the commit and release of this package are not known: {identity.get('reason')}"],
            }[identity["status"]]


# ---------------------------------------------------------------- the installed copy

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


def read_manifest(target: Path) -> dict:
    """The manifest of an installed copy. Refuses a folder that this installer did not create."""
    path = target / MANIFEST
    if not path.is_file():
        raise InstallError(f"{target} exists but was not installed by this installer (no {MANIFEST}); "
                           "remove or rename it yourself after checking its contents")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallError(f"the install manifest is unreadable: {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA or not isinstance(data.get("files"), dict):
        raise InstallError(f"{path} is not an install manifest ({MANIFEST_SCHEMA})")
    return data


def changes_in_place(target: Path, manifest: dict) -> list[str]:
    """What differs from the manifest: installed files changed or deleted, and files added (bytecode excepted)."""
    changes = []
    for rel, digest in manifest["files"].items():
        path = target / rel
        if not path.is_file():
            changes.append(f"{rel} (deleted)")
        elif sha256(path) != digest:
            changes.append(f"{rel} (modified)")
    for path in sorted(target.rglob("*")):
        rel = path.relative_to(target).as_posix()
        if path.is_file() and "__pycache__" not in path.parts and rel not in manifest["files"] and rel != MANIFEST:
            changes.append(f"{rel} (added)")
    return changes


def refuse_changes(changes: list[str], force: bool) -> None:
    if changes and not force:
        raise InstallError("the installed copy was changed in place: " + ", ".join(changes)
                           + ". Move those changes into the source, or pass --force to discard them")


def run_xagent(skill: Path, *args: str) -> subprocess.CompletedProcess:
    """The adapter in this folder. Used for --version and policy status, which start no provider and write nothing."""
    try:
        return subprocess.run([sys.executable, "-I", "-B", str(skill / "scripts" / "xagent.py"), *args],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise InstallError(f"xagent {' '.join(args)} did not answer within {TIMEOUT_S} seconds") from None


def verify_installed(skill: Path) -> None:
    """Raises unless the folder holds exactly what its manifest says and its xagent starts with that version."""
    manifest = read_manifest(skill)
    computed = package_fingerprint(manifest["files"])
    if manifest.get("package_fingerprint", computed) != computed:  # not recorded before 0.12.0
        raise InstallError(f"the install manifest in {skill} contradicts itself (package fingerprint)")
    changes = changes_in_place(skill, manifest)
    if changes:
        raise InstallError(f"{skill} does not match its manifest: " + ", ".join(changes))
    r = run_xagent(skill, "--version")
    said, wanted = r.stdout.decode("utf-8", "replace").strip(), f"xagent {manifest.get('version')}"
    if r.returncode or said != wanted:
        said = " ".join([said, r.stderr.decode("utf-8", "replace").strip()[-300:]]).strip() or "no output"
        raise InstallError(f"xagent --version in {skill} did not answer '{wanted}': exit code {r.returncode}, {said}")


# ---------------------------------------------------------------- the skill

def skill_place(target: Path) -> Replacement:
    return Replacement(target.parent, f"../.{SKILL_NAME}-install", (SKILL_NAME,),
                       lambda folder: verify_installed(folder / SKILL_NAME))


def install(source: Path, target: Path, *, scope: str, dry_run: bool, force: bool) -> dict:
    files = source_files(source)
    digests = {rel: sha256(path) for rel, path in files.items()}
    identity, fingerprint = source_identity(source, digests), package_fingerprint(digests)
    place = skill_place(target)
    report = {"action": None, "status": None, "scope": scope, "source": str(source), "target": str(target),
              "files": len(files), "dry_run": dry_run, "version": skill_version(source),
              "package_fingerprint": fingerprint, "source_identity": identity, "local_changes": [], "warnings": [],
              "automatic_rollback": "enabled"}

    def plan() -> None:
        report["action"], report["warnings"] = "install", source_warnings(identity)
        copy = place.locate(SKILL_NAME)
        if not copy.exists():
            return
        manifest = read_manifest(copy)
        report["action"] = "update"
        report["previous"] = {"installed_at": manifest.get("installed_at"), "version": manifest.get("version"),
                              "package_fingerprint": package_fingerprint(manifest["files"]),
                              "commit": (manifest.get("source_identity") or {}).get("commit")}
        report["local_changes"] = changes_in_place(copy, manifest)
        refuse_changes(report["local_changes"], force)
        if report["local_changes"]:
            report["warnings"].append("--force discards the changes made in the installed copy (local_changes)")
        elif manifest["files"] == digests:
            try:
                verify_installed(copy)
            except InstallError as exc:
                report["warnings"].append(f"this package is installed but not in order and is installed again: {exc}")
                return
            report["action"] = "none"
            if manifest.get("source") != str(source):
                report["warnings"].append(f"the installed copy keeps the source it names: {manifest.get('source')}")

    def prepare(folder: Path) -> None:
        for rel, path in files.items():
            dest = folder / SKILL_NAME / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dest)
        manifest = {"schema": MANIFEST_SCHEMA, "skill": SKILL_NAME, "version": report["version"],
                    "installed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                    "source": str(source), "source_identity": identity, "package_fingerprint": fingerprint,
                    "files": digests}  # the source's: the check that follows compares the copies with them
        (folder / SKILL_NAME / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8",
                                                    newline="\n")

    place.carry_out(report, plan, prepare, dry_run)
    if dry_run:
        report["file_list"] = sorted(files)
    return report


def uninstall(target: Path, *, dry_run: bool, force: bool) -> dict:
    place = skill_place(target)
    result = {"action": "uninstall", "target": str(target)}
    absent = {**result, "status": "not installed", "dry_run": dry_run}

    def installed(copy: Path) -> dict:
        manifest = read_manifest(copy)
        refuse_changes(changes_in_place(copy, manifest), force)
        return manifest

    place.refuse_if_busy()
    copy = place.locate(SKILL_NAME)
    if not copy.exists() and (dry_run or not place.pending()):
        return absent
    if dry_run:
        return {**result, "files": len(installed(copy)["files"]), "dry_run": True}
    with place.lock():
        place.recover()
        if not target.exists():
            return absent
        manifest = installed(target)
        result.update(files=len(manifest["files"]), dry_run=False, removed=len(remove_installed(target, manifest)))
    if target.exists():
        result["left_in_place"] = [p.relative_to(target).as_posix() for p in target.rglob("*")]
    return result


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


def readiness(result: dict, skill: Path, source: Path) -> tuple[dict, list[str]]:
    """What delegating needs beyond a correct installation, and the steps left. Reported only: nothing is changed,
    and it is no reason to undo an installation. `result` is what install() reported: the installed xagent is started
    only if this run has verified it, so not after a refusal or a failure, nor before an update."""
    review = ("Before the next delegation, have Claude review the governance policy (SKILL.md, section 6). Until then "
              "xagent refuses to delegate.")
    steps, charter, status = [], skill / CHARTER, result["status"]
    if status == "failed":
        governance = "not checked: the skill was not installed or updated, see its error"
    elif not charter.is_file():
        governance = "not checked: xagent is not installed"
    elif status == "planned" and (result["local_changes"] or sha256(charter) == sha256(source / CHARTER)):
        governance = "not checked before the update"
    elif status == "planned":
        governance, steps = "review required after the update, which changes the operating charter", [review]
    else:
        try:
            r = run_xagent(skill, "policy", "status")
            answer = json.loads(r.stdout)
            status = answer.get("status")
            problem = (answer.get("error") or {}).get("message") or f"exit code {r.returncode}"
        except (InstallError, OSError, ValueError) as exc:
            answer, status, problem = {}, None, describe(exc)
        if status == "consistent":
            governance = "consistent"
        elif status in ("no_baseline", "changed"):
            changed = ", ".join(Path(c["path"]).name for c in answer["changes"])
            governance = f"review required: {changed} changed since the last one" if changed else \
                "review required: none on record"
            steps = [review]
        elif status == "unavailable":
            governance = "policy file not available: " + "; ".join(answer["problems"])
            steps = ["Make the policy file named under readiness available and readable. Until then xagent refuses to "
                     "delegate."]
        else:
            governance = f"could not be checked: {problem}"
            steps = ["Run xagent's 'policy status' and look at its message."]
    return {"governance": governance, "provider_authentication": "not checked",
            "provider_compatibility": "not checked"}, steps


# ---------------------------------------------------------------- command line

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install PaperCopter's external-agents skill, or set up PaperCopter at user level.")
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--project", help="project folder: installs to <project>/.claude/skills/external-agents")
    where.add_argument("--user", action="store_true", help="user level: <Claude configuration folder>/skills")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--setup", action="store_true",
                      help="with --user: the skill, the dedicated Codex environment, the codex-lab launcher, and a "
                           "list of what is still missing")
    what.add_argument("--uninstall", action="store_true",
                      help="remove the skill (never the launcher or the Codex environment)")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen; change nothing")
    parser.add_argument("--force", action="store_true", help="discard changes made in place in the installed skill")
    parser.add_argument("--source", default=str(SOURCE), help=argparse.SUPPRESS)  # tests only
    args = parser.parse_args(argv)
    if args.setup and not args.user:
        parser.error("--setup is for the user level: use it with --user")
    source, how, code = Path(args.source).resolve(), {"dry_run": args.dry_run, "force": args.force}, 0
    try:
        target = target_for(args)
        if args.uninstall:
            result = uninstall(target, **how)
        elif args.setup:
            import infrastructure_setup  # for this option only: the skill needs neither pip nor codex-lab
            result, code = infrastructure_setup.run(install, readiness, source, target, **how)
        else:
            result = install(source, target, scope="user" if args.user else "project", **how)
            result["readiness"], result["next_steps"] = readiness(result, target, source)
    except (InstallError, OSError) as exc:
        result, code = failure(exc), 1
    print(json.dumps(result, indent=2))
    return code


if __name__ == "__main__":
    sys.exit(main())
