"""Replace something installed, with a way back at every point. Used by install.py for the external-agents skill and by
infrastructure_setup.py for the codex-lab launcher; see the class Replacement."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from typing import Callable

OPERATION_SCHEMA = "xagent.install-operation/1"
MOVE_RETRIES_S = (0.1, 0.4, 1.0, 1.5)
DONE = {"install": "installed", "update": "updated", "none": "up to date"}


class InstallError(Exception):
    """A refusal or a failure. The facts are added to the JSON result."""

    def __init__(self, message: str, **facts) -> None:
        super().__init__(message)
        self.facts = facts


def describe(exc: BaseException) -> str:
    return str(exc) if isinstance(exc, InstallError) else f"{type(exc).__name__}: {exc}"


def failure(exc: BaseException) -> dict:
    return {"error": describe(exc), **getattr(exc, "facts", {})}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(folder: Path, items: tuple[str, ...]) -> dict[str, dict[str, str]]:
    """Those of the items (files or folders) that exist here, with the SHA-256 of every file in them."""
    found = {}
    for item in items:
        path = folder / item
        if path.is_dir():
            found[item] = {p.relative_to(path).as_posix(): sha256(p) for p in sorted(path.rglob("*")) if p.is_file()}
        elif path.exists():
            found[item] = {"": sha256(path)}
    return found


def move(source: Path, destination: Path) -> None:
    """Rename. Windows refuses while a program has something inside open. With new files that is often a virus scanner
    or the search index, for a moment only, so a few more attempts follow."""
    for pause in (*MOVE_RETRIES_S, None):
        try:
            os.rename(source, destination)
            return
        except PermissionError:
            if pause is None:
                raise
            time.sleep(pause)


def try_lock(handle) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


class Replacement:
    """Exchanges installed items for new ones.

    The items are entries of one folder: the skill's folder in `skills`, or the launcher's two files. The working folder
    is given relative to that folder. It is on the same volume, so that every move is a rename, and it inherits the same
    permissions, which a renamed file keeps. For the launcher it is inside that folder; for the skill beside `skills`,
    because Claude Code would load a copy inside as a second skill. Each operation has a folder of its own there:

      new/             the new items, complete and checked before anything installed is touched
      previous/        the previous items, until the new ones have been checked in their place
      operation.json   the checksums of both, by which a later run recognises what an interrupted one left

    This is not one atomic step: between two renames the items are in neither place for a moment. If the computer fails
    exactly then, the next run puts the previous items back.
    """

    def __init__(self, folder: Path, work: str, items: tuple[str, ...], check: Callable[[Path], object]) -> None:
        self.folder = Path(os.path.realpath(folder))  # behind a link, the real folder may be on another volume
        self.work = Path(os.path.normpath(self.folder / work))
        self.items = items
        self.check = check  # raises InstallError unless the items in a folder are complete and in order

    def carry_out(self, report: dict, plan: Callable[[], None], prepare: Callable[[Path], None], dry_run: bool) -> dict:
        """The course of every installation. plan() looks, and fills in the report without changing anything. Only if
        something has to change: take the lock, clear up after an interrupted run, look again, and replace."""
        try:
            self.refuse_if_busy()
            plan()
            found = [verdict for _, verdict in self.pending()]
            report["interrupted_operation"] = (
                "none" if not found else "found: the previous state will be put back first" if "restore" in found
                else "found: it left only temporary files, which will be deleted")
            if not dry_run and (found or report["action"] != "none"):
                with self.lock():
                    report["interrupted_operation"] = self.recover()
                    plan()
                    if report["action"] != "none":
                        report["warnings"] += self.replace(prepare)
        except (InstallError, OSError) as exc:
            facts = getattr(exc, "facts", {})
            raise InstallError(describe(exc), **{**report, **facts, "status": "failed",
                                                 "warnings": report["warnings"] + facts.get("warnings", [])}) from exc
        report["status"] = "planned" if dry_run and report["action"] != "none" else DONE[report["action"]]
        return report

    # -- the exchange

    def replace(self, prepare: Callable[[Path], None]) -> list[str]:
        """Put what prepare() creates in the place of the installed items (the lock is held). Returns warnings."""
        operation = self.work / f"operation-{time.time_ns()}"
        operation.mkdir()  # not tempfile.mkdtemp: that folder is private, and so would be what is moved out of it
        new, kept, record = operation / "new", operation / "previous", {"schema": OPERATION_SCHEMA, "finished": False}

        def save() -> None:
            draft = operation / "operation.json.new"
            draft.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
            os.replace(draft, operation / "operation.json")

        try:
            new.mkdir()
            kept.mkdir()
            prepare(new)
            self.check(new)
            record.update(previous=snapshot(self.folder, self.items), new=snapshot(new, self.items))
            save()
        except BaseException as exc:
            raise InstallError(f"the new version could not be prepared: {describe(exc)}. Nothing installed was touched",
                               **{**getattr(exc, "facts", {}), "rollback": {"status": "not needed"},
                                  "warnings": self.discard(operation)}) from exc
        try:
            for item in record["previous"]:
                move(self.folder / item, kept / item)
            self.folder.mkdir(parents=True, exist_ok=True)
            for item in record["new"]:
                move(new / item, self.folder / item)
            self.check(self.folder)
            if snapshot(self.folder, self.items) != record["new"]:
                raise InstallError("what is now installed differs from what was prepared")
        except BaseException as exc:
            raise self.undo(operation, exc) from exc
        record["finished"] = True
        try:
            save()
        except OSError as exc:
            return [f"{operation} could not be marked as finished; the next run checks it again ({describe(exc)})"]
        return self.discard(operation)

    def undo(self, operation: Path, cause: BaseException) -> InstallError:
        """Go back after a failure. The result names the first error and what became of the previous state."""
        touched = any((operation / "previous").iterdir())
        try:
            previous = self.restore(operation)
        except InstallError as exc:
            return InstallError(f"{describe(cause)}. Then {exc}", **exc.facts)
        if not previous:
            status, result = "nothing to restore", "Nothing is installed: the new copy was removed again"
        elif touched:
            status, result = "restored", "The previous version is back in its place, compared byte for byte"
        else:
            status, result = "not needed", "The installed version was not touched"
        return InstallError(f"{describe(cause)}. {result}", rollback={"status": status},
                            warnings=self.discard(operation),
                            next_steps=[f"If access was denied, {self.advice()}. Then run the command again."])

    def restore(self, operation: Path) -> dict:
        """Put the previous items back, this operation's own out of the way, and compare byte for byte."""
        kept = operation / "previous"
        try:
            previous = self.record(operation)["previous"]
            for item in self.items:
                place = self.folder / item
                if place.exists() and ((kept / item).exists() or item not in previous):
                    move(place, operation / "new" / item)
                if (kept / item).exists():
                    move(kept / item, place)
            if snapshot(self.folder, self.items) != previous:
                raise InstallError("what was put back differs from it")
        except BaseException as exc:
            result, steps = {"status": "failed"}, ["Run the command again: it names what differs and what you can do."]
            if any(kept.iterdir()):
                result["recovery_copy"] = str(kept)
                steps = [f"Keep {operation}: it holds the previous version.",
                         f"First {self.advice()}. Then run the command again: before anything else it puts the "
                         "previous version back, or says what you have to decide."]
            raise InstallError(f"the previous version could not be put back: {describe(exc)}", rollback=result,
                               next_steps=steps) from exc
        return previous

    def advice(self) -> str:
        return f"close the programs that use files in {self.folder} (terminals, editors, running delegations)"

    def discard(self, operation: Path) -> list[str]:
        """Delete an operation's folder, its record last: as long as something is left, the record explains it."""
        try:
            for part in (operation / "new", operation / "previous", operation):
                if part.exists():
                    shutil.rmtree(part)
        except OSError as exc:
            return [f"{operation} is no longer needed but could not be deleted; the next run tries again "
                    f"({describe(exc)})"]
        return []

    # -- what an interrupted operation left

    def record(self, operation: Path) -> dict | None:
        try:
            data = json.loads((operation / "operation.json").read_text(encoding="utf-8"))
            return data if data["schema"] == OPERATION_SCHEMA else None
        except (OSError, ValueError, KeyError, TypeError):
            return None  # and without its record, nothing of value is deleted or moved: see assess

    def assess(self, operation: Path) -> str:
        """What an operation that did not end needs: "discard" its folder, "restore" the previous items first, or
        "unclear": a person has to look, and nothing is touched."""
        now, kept = snapshot(self.folder, self.items), snapshot(operation / "previous", self.items)
        record = self.record(operation)
        if record is None:
            return "unclear" if kept else "discard"
        previous, new = record["previous"], record["new"]
        if record["finished"] or now == previous:
            return "discard"
        if now == new:
            try:
                self.check(self.folder)
                return "discard"
            except InstallError:
                pass  # complete but not in order: go back, as the interrupted run would have done
        own = {i for i in now if now[i] == new.get(i) and now[i] != previous.get(i)}
        if not own and not kept:
            return "discard"  # it left nothing in place and holds nothing back: the usual checks judge what is there
        rest = {i: files for i, files in now.items() if i not in own}
        return "restore" if not rest.keys() & kept.keys() and {**rest, **kept} == previous else "unclear"

    def pending(self) -> list[tuple[Path, str]]:
        """Operations that did not end, with what each needs. Raises if a person has to decide."""
        found = [(p, self.assess(p)) for p in sorted(self.work.glob("operation-*"))]
        for operation, verdict in found:
            if verdict == "unclear":
                kept = operation / "previous"
                raise InstallError(
                    f"an earlier operation was interrupted, and what is in {self.folder} is neither the version before "
                    "it nor the one after it. Nothing was changed", recovery_copy=str(kept),
                    next_steps=[f"Compare {' and '.join(self.items)} in {self.folder} with the previous version in "
                                f"{kept}.",
                                f"To go back to the previous version, put it in the place of what is in {self.folder}. "
                                f"To keep what is there, delete {operation}. Then run the command again."])
        return found

    def locate(self, item: str) -> Path:
        """Where an installed item is: in its place, or set aside by an interrupted operation that will be undone."""
        for operation, verdict in self.pending():
            if verdict == "restore" and (operation / "previous" / item).exists():
                return operation / "previous" / item
        return self.folder / item

    def recover(self) -> str:
        """Undo or clear up what interrupted operations left (the lock is held)."""
        done = "none"
        for operation, verdict in self.pending():
            if verdict == "restore":
                self.restore(operation)
                done = "found and undone: the previous state was put back first"
            else:
                done = "found: it had left only temporary files, which are deleted"
            done = ". ".join([done, *self.discard(operation)])
        return done

    # -- one installer at a time

    def refuse_if_busy(self) -> None:
        lock = self.work / "lock"
        if lock.is_file():
            with open(lock, "r+b") as handle:
                if not try_lock(handle):
                    raise self.occupied()

    @contextlib.contextmanager
    def lock(self):
        """The system releases the lock with the process, so a crash leaves none behind."""
        self.work.mkdir(parents=True, exist_ok=True)
        path = self.work / "lock"
        handle, held = open(path, "ab"), False
        try:
            held = try_lock(handle)
            if not held:
                raise self.occupied()
            yield
        finally:
            handle.close()
            if held:  # they stay if another installer has just come, or if material is left (which is reported)
                with contextlib.suppress(OSError):
                    path.unlink()
                    self.work.rmdir()

    def occupied(self) -> InstallError:
        return InstallError(f"another installer is at work in {self.folder}; nothing was changed. Run the command "
                            "again when it has finished")
