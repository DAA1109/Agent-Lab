"""CLI compatibility (xagent 0.12.0, D168): which build of an agent CLI a launch would use, whether the
interactions this launch needs are established for that build, and the provider brief.

Both CLIs stay unpinned. A launch is assessed before anything is dispatched, in this order: the
executable's identity (the program actually used, links and junctions resolved, with a content hash), its
version, the confirmed breaks recorded for that build, plain help of the commands the launch uses (never
with a task's arguments), the CLI's own status command if it has one, and its local model catalog if it
has one. A check that cannot be made holds only this launch (CANNOT VERIFY, exit 6 cli_unverified); a
confirmed break of an interaction the launch needs holds it as INCOMPATIBLE (exit 6 cli_incompatible).
Nothing is submitted in either case. A version absent from the registry is no reason to refuse.

Positive evidence is reused only for the identical build (same program file and content hash) and
version. Coverage counts the registry's fixed checklist (eight checks for Codex, six for agy) that have a
current pass, and is informational only: no threshold. A pass is recorded only from what an authorised,
dispatched run's own output directly established, or from the non-model checks above; never from a
baseline, a repeated success, the absence of a denial, a missing event or another machine's report.

A break is recorded only from direct evidence (the CLI refusing an option xagent passed, a continuation
that did not keep its conversation, a read-only run in which the agent changed files). It holds only
the launches that depend on it, of that build, of that provider, and is cleared only by a targeted
recheck the user approved (doctor --recheck-break), never by a baseline match, an unrelated success, a
check revision or a cache problem.

The records live in XAGENT_HOME/compat/<agent>/: builds/<key>/evidence-<version>.json (positive
evidence of one build, rewritten atomically under a lock) and breaks.jsonl (append-only break and
resolution events). XAGENT_HOME/compat/refusals.jsonl keeps a minimal record of launches refused before
dispatch (no prompt). Nothing here reads a provider's transcripts or sessions.

B2 (the independent review): each path is judged on its own needs (one help listing per command, read
once); a refused value is told apart from a refused option; a check that a break contradicts leaves the
coverage until fresh evidence; incomplete catalog data proves nothing; the dispatch state is reported as
it is; and a held launch or a new break comes with a diagnosis (detection, bounded non-model diagnosis,
decision), printed only when there is something to act on. xagent never substitutes an option it finds.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

from .common import XagentError, now_iso
from .drivers.base import conversation_mismatch
from .governance import MONITORED_SCOPE, READ_ONLY_CHANGE

COMPATIBLE, INCOMPATIBLE, CANNOT_VERIFY, NOT_CHECKED = "COMPATIBLE", "INCOMPATIBLE", "CANNOT VERIFY", "NOT CHECKED"
AVAILABLE, UNAVAILABLE, RESTRICTED = "AVAILABLE", "UNAVAILABLE", "RESTRICTED"
AVAILABLE_WITH_WARNING = "AVAILABLE WITH WARNING"   # B2.1: the launch goes ahead; a guarantee or an observation is missing
# Restricted Mode (final pass, D168): the provider's control is failed or unverified and file changes are not
# detected, so ordinary delegation through it is suspended; its one capability is a consultation the owner
# accepted. (Doctor's RESTRICTED, some paths held and others ready, is another state: the brief's text shows it
# as PARTLY AVAILABLE, so that it is not read as Restricted Mode; the JSON keeps its name. R-GOV-08.)
CONSULTATION_ONLY = "RESTRICTED — Consultation Only"
SHOWN_STATES = {RESTRICTED: "PARTLY AVAILABLE"}
CONSULTATION_CAPABILITY = "CONSULTATION ONLY"
TOOL_ISOLATION = "NOT GUARANTEED"
LABELS = ("Compatibility:", "Validation coverage:", "Health:", "Availability:")
RESTRICTED_LABELS = (("control", "Control:"), ("core_monitoring", "Core monitoring:"), ("tool_isolation", "Tool isolation:"))
LABEL_WIDTH = 23
HELP_TIMEOUT_S = 20
LOCK_STALE_S = 60.0
LOCK_TIMEOUT_S = 10.0
EVIDENCE_SCHEMA = "xagent.compat_evidence/1"
# The revision of what a check establishes; a pass recorded under another revision no longer counts.
# Every check is at revision 1 in 0.12.0. A revision never clears a break.
CHECK_REVISIONS: dict[str, int] = {}
HELP_REVISION = 1
VERSION_RE = re.compile(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z][0-9A-Za-z.+-]*)?")
OPTION_TOKEN_RE = re.compile(r"(?<![\w-])(-{1,2}[A-Za-z0-9][\w-]*)")
# Help is read for what it declares (B3, D171): an option is declared by a line that begins with it, in any
# common declaration style ("-c, --config <key=value>", "--model=MODEL", "--mode {a,b}", "-p/--print",
# "--add-dir <DIR>..."), whatever the headings, indentation, spacing, blank lines, order or description
# layout. Its value placeholder, if any, belongs to the declaration; everything after is description, so an
# option named there (or in prose, an example or a removal notice) is never declared.
DECLARED_OPTION_RE = re.compile(r"(-{1,2}[A-Za-z0-9][\w-]*)"
                                r"(?:=?(?:<[^>]*>|\[[^\]]*\]|\{[^}]*\}|[A-Z][A-Z0-9_-]*)(?:\.\.\.)?"
                                r"|\s+(?:<[^>]*>|\[[^\]]*\]|\{[^}]*\}|[A-Z][A-Z0-9_-]*)(?:\.\.\.)?(?=[\s,/|]|$))?")
ALIAS_SEPARATOR_RE = re.compile(r"\s*[,/|]\s*")
# A description that says the option is gone: the line is a removal notice, not a declaration.
REMOVAL_RE = re.compile(r"^[(\[]?\s*(?:removed|has been removed|no longer (?:supported|available|accepted)|"
                        r"unsupported)\b", re.I)
GO_USAGE_RE = re.compile(r"usage of (.+):$", re.I)   # Go's flag package: "Usage of agy.exe:"
USAGE_RE = re.compile(r"usage:\s*(.*)$", re.I)
COMMAND_ENTRY_RE = re.compile(r"([A-Za-z][\w-]*),?(?:\s{2,}|\t|$)")
# Synthetic values for a path's command line, read only for the names of its options (doctor, refusals).
SYNTHETIC_CONVERSATION = "00000000-0000-4000-8000-000000000000"


def revision(check: str) -> int:
    return CHECK_REVISIONS.get(check, 1)


# -- identity ---------------------------------------------------------------------------------------


@dataclass
class Identity:
    """The build a launch would use. strong: the content of every program file was hashed (key set);
    weak: a file could be found but not read (metadata only: positive evidence is not reused); missing:
    a program file could not be found."""
    strength: str
    program: str | None
    key: str | None
    files: list[dict] = field(default_factory=list)
    reason: str | None = None

    @property
    def short(self) -> str | None:
        return self.key[:12] if self.key else None

    def record(self) -> dict:
        return {"strength": self.strength, "program": self.program, "build": self.short, "reason": self.reason}

    def metadata(self) -> list[tuple]:
        return [(os.path.normcase(f["path"]), f["size"], f["mtime_ns"], f["file_id"]) for f in self.files]


def _hash_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def identify(exe: list[str]) -> Identity:
    """The program files a launch with this executable vector would run: the executable and any absolute
    path of an existing file among its fixed arguments (a script run by an interpreter), each resolved
    through links and junctions and hashed."""
    paths = [exe[0], *(a for a in exe[1:] if os.path.isabs(a) and os.path.isfile(a))]
    files: list[dict] = []
    weak_reason = None
    for path in paths:
        try:
            real = os.path.realpath(path, strict=True)
            st = os.stat(real)
        except OSError as exc:
            return Identity("missing", None, None, [], f"{path}: {exc.strerror or exc}")
        entry = {"path": real, "size": st.st_size, "mtime_ns": st.st_mtime_ns, "file_id": f"{st.st_dev}:{st.st_ino}"}
        try:
            entry["sha256"] = _hash_file(real)
        except OSError as exc:
            weak_reason = weak_reason or f"the content of {real} could not be read ({exc})"
        files.append(entry)
    if weak_reason:
        return Identity("weak", files[0]["path"], None, files, weak_reason)
    key = hashlib.sha256("\n".join(f"{os.path.normcase(f['path'])}\t{f['sha256']}" for f in files)
                         .encode("utf-8")).hexdigest()
    return Identity("strong", files[0]["path"], key, files)


def same_build(a: Identity, b: Identity) -> bool:
    """Whether the executable is, as far as can be told, unchanged: enough for a launch to go on. A weak
    reading is compared by its file metadata here; crediting evidence or clearing a break needs more
    (attributable)."""
    if a.strength == "strong" and b.strength == "strong":
        return a.key == b.key
    if a.strength == "missing" or b.strength == "missing":
        return False
    return a.metadata() == b.metadata()


def changed_during(first: Identity, last: Identity) -> bool:
    """Whether the executable changed between the first and the last reading of one check (B3, D171). A
    fingerprint that could not be taken either time is no change (it is reported as missing); a weak reading
    is compared by its metadata (same_build)."""
    if first.strength == "missing" and last.strength == "missing":
        return False
    return not same_build(first, last)


def attributable(a: Identity, b: Identity) -> bool:
    """Whether what happened between two readings can be credited to one build, or clear its break: both
    readings hashed the content and found the same build. Matching metadata alone never does (B2.1)."""
    return a.strength == "strong" and b.strength == "strong" and a.key == b.key


# -- help ----------------------------------------------------------------------------------------------


def heading_kind(title: str) -> str:
    """What a section heading introduces, from its words, never its exact wording: subcommands ("Commands",
    "Available subcommands", "SUBCOMMANDS"), examples or removed options (whose lines declare nothing), or
    anything else (options under any name, arguments, notes)."""
    words = title.lower()
    if "example" in words:
        return "examples"
    if "removed" in words or "no longer" in words:
        return "removed"
    return "commands" if "command" in words else "other"


IGNORED_SECTIONS = ("examples", "removed")


def indentation(raw: str) -> tuple[int, int]:
    """A line's indentation read both ways a tab is commonly shown: one column, and up to the next 8-column
    stop. Help mixes tabs and spaces, so one line counts as deeper than another only when it is under both."""
    lead = raw[:len(raw) - len(raw.lstrip())]
    return len(lead), len(lead.expandtabs(8))


def deeper(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] > b[0] and a[1] > b[1]


def declaration(stripped: str) -> tuple[list[str], str] | None:
    """The options a line declares and its description, or None when the line does not begin with an option
    declaration. Aliases are separated by a comma, slash or bar; the description follows the declaration on
    the same line (after any spacing) or, when the line ends there, on the next indented line."""
    tokens: list[str] = []
    pos = 0
    while True:
        match = DECLARED_OPTION_RE.match(stripped, pos)
        if not match:
            break
        tokens.append(match.group(1))
        pos = match.end()
        separator = ALIAS_SEPARATOR_RE.match(stripped, pos)
        if not separator or not DECLARED_OPTION_RE.match(stripped, separator.end()):
            break
        pos = separator.end()
    if not tokens:
        return None
    if pos < len(stripped) and not stripped[pos].isspace():
        return None   # the option runs into other text ("--json." in a sentence): not a declaration
    rest = stripped[pos:].strip()
    gap = re.search(r"\s{2,}|\t", rest)
    description = rest[gap.end():].strip() if gap and re.fullmatch(r"[a-z][\w.\[\]]*", rest[:gap.start()]) else rest
    return tokens, description


def parse_help(text: str) -> dict:
    """The usage lines, declared options (with their descriptions) and listed subcommands of a help text.
    Layouts read include clap's (Codex), a "Usage:" block with "Flags:" and "Available Commands:" (cobra),
    and Go's flag package ("Usage of agy.exe:" with the options directly below, agy). What is read is what
    the text declares, not its presentation (see DECLARED_OPTION_RE): an option counts only on a line that
    begins with it, never in prose, an example or a removal notice. A usage line names the command whose
    help this is (read_help compares it with the command asked for).

    A heading of examples or removed options closes what follows to declarations however it is indented
    (B3 review): an indented one holds until a heading not deeper than itself, or a declaration set
    shallower than itself, which cannot belong to it (so an indented "For example:" in a description does
    not hide the options after it). A line awaited as an option's description stays one."""
    usage: list[str] = []
    options: list[str] = []
    commands: list[str] = []
    descriptions: dict[str, str] = {}
    pending: list[str] = []
    section = None
    ignored_at: tuple[int, int] | None = None   # where an indented examples or removed heading stands
    outer = None                               # the section that heading interrupted
    last_declared = (0, 0)
    for raw in text.splitlines():
        stripped = raw.strip()
        indented = raw[:1].isspace()
        if not stripped:
            if section == "usage":
                section = None
            continue
        if not indented:
            go_usage = GO_USAGE_RE.match(stripped)
            plain_usage = None if go_usage else USAGE_RE.match(stripped)
            if go_usage or plain_usage:
                pending, ignored_at = [], None
                named = (go_usage or plain_usage).group(1).strip()
                if named:
                    usage.append(named)
                section = "options" if go_usage else "usage"   # Go: the options follow directly
                continue
        declared = declaration(stripped)
        indent = indentation(raw)
        if indented and declared is None and stripped.endswith(":"):
            kind = heading_kind(stripped[:-1])
            if ignored_at is not None and not deeper(indent, ignored_at):
                section, ignored_at = kind, (indent if kind in IGNORED_SECTIONS else None)
                pending = []
                continue
            if (kind in IGNORED_SECTIONS and ignored_at is None
                    and not (pending and deeper(indent, last_declared))):
                outer, section, ignored_at = section, kind, indent
                pending = []
                continue
        if ignored_at is not None and declared is not None and deeper(ignored_at, indent):
            section, ignored_at = outer, None
        if section == "usage" and indented and declared is None:
            usage.append(stripped)
            continue
        if declared is None and not indented and stripped.endswith(":"):
            section, ignored_at = heading_kind(stripped[:-1]), None
            pending = []
            continue
        if section in IGNORED_SECTIONS:
            pending = []
            continue
        if declared is not None:
            last_declared = indent
            if section == "usage":
                section = "options"   # the options began without a blank line or a heading
            tokens, description = declared
            if REMOVAL_RE.match(description):
                pending = []
                continue
            for token in tokens:
                if token not in options:
                    options.append(token)
                if description:
                    descriptions.setdefault(token, description)
            pending = [] if description else tokens
            continue
        if pending and indented and section != "commands":
            if REMOVAL_RE.match(stripped):
                for token in pending:
                    options.remove(token)
            else:
                for token in pending:
                    descriptions.setdefault(token, stripped)
            pending = []
            continue
        if section == "commands" and indented:
            entry = COMMAND_ENTRY_RE.match(stripped)
            if entry and entry.group(1) not in commands:
                commands.append(entry.group(1))
    return {"usage": usage, "options": options, "commands": commands, "descriptions": descriptions}


def help_command_text(driver: Any, scope: str) -> str:
    return " ".join([driver.name, *driver.help_args(scope)])


def run_help(exe: list[str], driver: Any, scope: str, env: dict[str, str] | None) -> tuple[int | None, str, str | None]:
    """Plain help of one scope: no task argument, no prompt, stdin closed, in a new, empty temporary folder
    of its own that is removed afterwards (so no project file and no other program's file is near it)."""
    try:
        with tempfile.TemporaryDirectory(prefix="xagent-help-", ignore_cleanup_errors=True) as folder:
            r = subprocess.run([*exe, *driver.help_args(scope)], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=HELP_TIMEOUT_S, env=env, cwd=folder)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, "", f"could not be run ({type(exc).__name__})"
    # Both streams: a CLI may print its help on stderr (agy, B3) or a notice beside it.
    streams = (r.stdout.decode("utf-8", errors="replace"), r.stderr.decode("utf-8", errors="replace"))
    return r.returncode, "\n".join(t for t in streams if t.strip()), None


def read_help(driver: Any, scope: str, returncode: int | None, text: str, problem: str | None) -> dict:
    """What one help command showed, read once and judged per launch later (help_gaps): listed (the help
    names this scope's own command and lists options), or why not: failed, or unrecognised (no usage of
    this command: generic help, help of another command, or a layout xagent does not read). An unrecognised
    result keeps, in memory only, the option names its text mentions (for the diagnosis)."""
    command = help_command_text(driver, scope)
    out = {"scope": scope, "command": command, "revision": HELP_REVISION, "at": now_iso()}
    if problem or returncode != 0:
        return {**out, "result": "failed",
                "detail": f"'{command}' {problem or f'exited with code {returncode}'}"}
    parsed = parse_help(text)
    mentions = sorted(set(OPTION_TOKEN_RE.findall(text)))
    if not any(driver.usage_matches(scope, line) for line in parsed["usage"]):
        return {**out, "result": "unrecognised", "mentions": mentions,
                "detail": f"'{command}' did not show the usage of '{' '.join([driver.name, scope]).strip()}'"}
    if not parsed["options"]:
        return {**out, "result": "unrecognised", "mentions": mentions, "detail": f"'{command}' listed no options"}
    return {**out, "result": "listed", "listed": parsed["options"], "commands": parsed["commands"],
            "descriptions": parsed["descriptions"]}


def stored_listing(listing: dict) -> dict:
    """A listing as it is recorded for the build (without what only the diagnosis needs)."""
    return {k: v for k, v in listing.items() if k != "mentions"}


def readable(listing: dict | None) -> bool:
    return bool(listing and listing.get("result") == "listed" and listing.get("revision") == HELP_REVISION)


def help_gaps(listing: dict, needed: dict) -> tuple[list[str], list[str]]:
    """The options and subcommands one launch needs that the listing does not list."""
    return ([o for o in needed.get("options", []) if o not in listing.get("listed", [])],
            [c for c in needed.get("subcommands", []) if c not in listing.get("commands", [])])


def gap_detail(listing: dict, missing: list[str], missing_sub: list[str]) -> str:
    what = ", ".join([*missing, *(f"the subcommand {c}" for c in missing_sub)])
    return f"'{listing['command']}' did not list {what}"


def help_problem(listing: dict | None, needed: dict, scope: str) -> str | None:
    """Why this listing does not establish one launch's needs in its scope, or None when it does."""
    if listing is None:
        return f"no help check of '{scope}'"
    if not readable(listing):
        return listing.get("detail") or f"the help of '{scope}' could not be read"
    missing, missing_sub = help_gaps(listing, needed)
    return gap_detail(listing, missing, missing_sub) if (missing or missing_sub) else None


def help_covers(stored: dict | None, needed: dict) -> bool:
    return readable(stored) and help_gaps(stored, needed) == ([], [])


# -- the store -----------------------------------------------------------------------------------------


class LockTimeout(Exception):
    pass


def _safe(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z.+-]", "_", text)[:80] or "_"


def _write_atomic(path: Path, obj: Any) -> None:
    """Write through a temporary file and replace; a failed write leaves no temporary file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise IsADirectoryError(f"{path} is a folder, not a record")
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{secrets.token_hex(3)}.tmp")
    try:
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        for _ in range(100):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:      # Windows: a reader has the file open for a moment
                time.sleep(0.02)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def _read_text(path: Path) -> str:
    for _ in range(50):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:      # Windows: the file is being replaced for a moment
            time.sleep(0.02)
    return path.read_text(encoding="utf-8")


class Store:
    """The compatibility records of one agent in XAGENT_HOME (private, local)."""

    def __init__(self, home: Path, agent: str) -> None:
        self.home = Path(home)
        self.agent = agent
        self.dir = self.home / "compat" / agent
        self.breaks_path = self.dir / "breaks.jsonl"
        self.lock_path = self.dir / ".lock"
        self.problems: list[str] = []
        self._unreadable: list[tuple[int, str]] = []
        self.write_failed = False     # the last update_evidence could not write its record

    # locking: one writer at a time, across processes; a lock left by a process that died is broken
    @contextmanager
    def locked(self) -> Iterator[None]:
        self.dir.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + LOCK_TIMEOUT_S
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {now_iso()}".encode("utf-8"))
                os.close(fd)
                break
            except FileExistsError:
                try:
                    if time.time() - self.lock_path.stat().st_mtime > LOCK_STALE_S:
                        self.lock_path.unlink()
                        continue
                except FileNotFoundError:
                    continue
                except OSError:
                    pass
            except PermissionError:   # Windows: the lock file is being deleted
                pass
            if time.monotonic() > deadline:
                raise LockTimeout(f"{self.lock_path} stayed locked for {LOCK_TIMEOUT_S:.0f} s")
            time.sleep(0.02)
        try:
            yield
        finally:
            try:
                self.lock_path.unlink()
            except OSError:
                pass

    # positive evidence of one build and version
    def evidence_path(self, ident: Identity, version: str) -> Path:
        return self.dir / "builds" / str(ident.key) / f"evidence-{_safe(version)}.json"

    def blank(self, ident: Identity, version: str | None) -> dict:
        return {"schema": EVIDENCE_SCHEMA, "agent": self.agent, "build": ident.key, "program": ident.program,
                "version": version, "files": ident.files, "first_seen": now_iso(), "updated": None,
                "help": {}, "checks": {}, "clauses": {}, "partial": {}, "catalog": None, "status": None,
                "health": None, "last_success": {}, "history": {}}

    def load_evidence(self, ident: Identity, version: str | None, repair: bool = True) -> tuple[dict, list[str]]:
        """(evidence, warnings). Only a strong identity has stored evidence. An unreadable file is set aside
        (repair) and reported; its checks are simply made again."""
        if ident.strength != "strong" or not version:
            return self.blank(ident, version), []
        path = self.evidence_path(ident, version)
        if not path.is_file():
            return self.blank(ident, version), []
        try:
            data = json.loads(_read_text(path))
            if (not isinstance(data, dict) or data.get("schema") != EVIDENCE_SCHEMA or data.get("build") != ident.key
                    or data.get("version") != version
                    or not all(isinstance(data.get(k), dict) for k in ("help", "checks", "clauses", "partial"))):
                raise ValueError("not this build's evidence record")
        except (OSError, ValueError) as exc:
            note = f"the compatibility evidence of this build could not be read ({type(exc).__name__}: {exc})"
            if repair:
                aside = path.with_name(f"{path.name}.corrupt-{_dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}")
                try:
                    os.replace(path, aside)
                    note += f"; it was set aside as {aside.name}"
                except OSError as move_exc:
                    note += f"; it could not be set aside ({move_exc})"
            return self.blank(ident, version), [note + "; its checks are made again"]
        for key, default in self.blank(ident, version).items():
            data.setdefault(key, default)
        return data, []

    def update_evidence(self, ident: Identity, version: str | None, change: Callable[[dict], Any]) -> list[str]:
        """Read, change and write one build's evidence under the lock. Returns warnings (never raises for
        a store problem: evidence that cannot be recorded is reported, and the checks are made again)."""
        self.write_failed = False
        if ident.strength != "strong" or not version:
            return []
        try:
            with self.locked():
                evidence, warnings = self.load_evidence(ident, version)
                change(evidence)
                evidence["updated"] = now_iso()
                _write_atomic(self.evidence_path(ident, version), evidence)
                return warnings
        except (LockTimeout, OSError) as exc:
            self.write_failed = True
            return [f"compatibility evidence was not recorded ({exc}); the checks will be made again (a confirmed "
                    "break is kept in its own record)"]

    def builds(self) -> list[dict]:
        """Every readable evidence record of this agent (all builds and versions)."""
        out = []
        for path in sorted((self.dir / "builds").glob("*/evidence-*.json")):
            try:
                data = json.loads(_read_text(path))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("schema") == EVIDENCE_SCHEMA:
                out.append(data)
        return out

    # breaks: an append-only log of break, seen and resolved events
    def events(self) -> list[dict]:
        self._unreadable = []
        if not self.breaks_path.is_file():
            return []
        try:
            text = _read_text(self.breaks_path)
        except OSError as exc:
            self._unreadable.append((0, ""))
            self.problems.append(f"{self.breaks_path} could not be read: {exc}")
            return []
        out = []
        for number, line in enumerate(text.splitlines(), 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or event.get("event") not in ("break", "seen", "resolved") \
                        or not isinstance(event.get("id"), str):
                    raise ValueError("not an event")
            except ValueError:
                self._unreadable.append((number, line))
                self.problems.append(f"{self.breaks_path} line {number} could not be read")
                continue
            out.append(event)
        return out

    def _append(self, event: dict) -> list[str]:
        line = json.dumps(event, ensure_ascii=False) + "\n"
        try:
            with self.locked():
                with self.breaks_path.open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(line)
            return []
        except LockTimeout as exc:
            # A break must not be lost: append without the lock (one short line) and say so.
            with self.breaks_path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line)
            return [f"recorded without the lock ({exc})"]

    @staticmethod
    def _matches(event: dict, ident: Identity, version: str | None) -> str | None:
        """"build" when the break is this build's; "weak" when it may be (recorded or read without a
        content identity, same program and version); None otherwise."""
        if ident.strength == "strong" and event.get("build") == ident.key:
            return "build"
        same_program = (ident.program is not None and event.get("program") is not None
                        and os.path.normcase(event["program"]) == os.path.normcase(ident.program))
        if same_program and event.get("version") == version and (ident.strength != "strong" or not event.get("build")):
            return "weak"
        return None

    def active_breaks(self, ident: Identity, version: str | None, *, ignore: str | None = None
                      ) -> tuple[list[dict], str | None]:
        """(the unresolved breaks that are or may be this build's, a reason to hold the build when the log
        has an unreadable entry that names it)."""
        events = self.events()
        resolved = {e["id"] for e in events if e["event"] == "resolved"}
        out = []
        for event in events:
            if event["event"] != "break" or event["id"] in resolved or event["id"] == ignore:
                continue
            match = self._matches(event, ident, version)
            if match:
                out.append({**event, "match": match})
        hold = None
        for number, raw in self._unreadable:
            names_it = (ident.key and ident.key in raw) or (ident.program and json.dumps(ident.program)[1:-1] in raw)
            if number == 0 or names_it:
                hold = (f"the record of confirmed breaks ({self.breaks_path}, line {number or '?'}) cannot be read and "
                        "may concern this build; repair or remove that line after checking it")
                break
        return out, hold

    def all_breaks(self) -> tuple[list[dict], set[str]]:
        events = self.events()
        return [e for e in events if e["event"] == "break"], {e["id"] for e in events if e["event"] == "resolved"}

    def add_break(self, ident: Identity, version: str | None, *, requirement: str, check: str, scope: dict,
                  detail: str, run_id: str | None, clause: str | None = None, evidence: str | None = None) -> dict:
        """Record a confirmed break (once: a break already open for the build and requirement is only
        marked as seen again). Raises OSError when it cannot be written at all (the caller reports it)."""
        for event in self.active_breaks(ident, version)[0]:
            if event["requirement"] == requirement and event["match"] == ("build" if ident.key else "weak"):
                self._append({"event": "seen", "id": event["id"], "at": now_iso(), "run_id": run_id})
                return event
        event = {"event": "break", "build": ident.key, "id": f"B-{secrets.token_hex(4)}", "at": now_iso(),
                 "agent": self.agent, "version": version, "program": ident.program, "identity": ident.strength,
                 "requirement": requirement, "check": check, "scope": scope, "detail": detail, "run_id": run_id}
        if clause:
            event["clause"] = clause
        if evidence:
            event["evidence"] = evidence
        event["warnings"] = self._append(event)
        return event

    def resolve_break(self, break_id: str, *, basis: str, run_ids: list[str], approval: str | None) -> dict:
        event = {"event": "resolved", "id": break_id, "at": now_iso(), "basis": basis, "run_ids": run_ids,
                 "approval": approval}
        self._append(event)
        return event


def log_refusal(home: Path, entry: dict) -> str | None:
    """Append a minimal record of a launch refused before dispatch (no prompt, no credential). Returns a
    problem, or None."""
    path = Path(home) / "compat" / "refusals.jsonl"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"at": now_iso(), **entry}, ensure_ascii=False) + "\n")
    except OSError as exc:
        return f"the refusal could not be recorded in {path}: {exc}"
    return None


# -- coverage and the brief ------------------------------------------------------------------------------


def current(record: dict | None, check: str) -> bool:
    """A recorded pass that still counts: of the check's current revision, and not contradicted since."""
    return bool(record and record.get("revision") == revision(check) and not record.get("contradicted_by"))


def coverage(driver: Any, evidence: dict, breaks: list[dict] | None = None) -> dict:
    """The registry's fixed checklist against this build's current passes (informational only). A check
    (or clause) that an open break of this build contradicts does not count, whatever was recorded before;
    the earlier observation is kept in the record, and credit returns only with fresh positive evidence."""
    passes, partial, contradicted = [], [], []
    broken = {(b.get("check"), b.get("clause")) for b in breaks or [] if b.get("match", "build") == "build"}
    for check, _ in driver.CHECKLIST:
        clauses = driver.CHECK_CLAUSES.get(check)
        if clauses:
            records = evidence.get("clauses", {}).get(check) or {}
            seen = {c for c, rec in records.items()
                    if current(rec, check) and (check, c) not in broken and (check, None) not in broken}
            if any((check, c) in broken for c in clauses) or (check, None) in broken \
                    or any(rec.get("contradicted_by") for rec in records.values()):
                contradicted.append(check)
            if all(c in seen for c in clauses):
                passes.append(check)
            elif seen or check in evidence.get("partial", {}):
                partial.append(check)
        else:
            record = evidence.get("checks", {}).get(check)
            if (check, None) in broken or (record or {}).get("contradicted_by"):
                contradicted.append(check)
            if current(record, check) and (check, None) not in broken:
                passes.append(check)
            elif check in evidence.get("partial", {}):
                partial.append(check)
    names = [c for c, _ in driver.CHECKLIST]
    out = {"passed": len(passes), "total": len(names), "passes": passes, "partial": partial,
           "not_checked": [c for c in names if c not in passes and c not in partial]}
    if contradicted:
        out["contradicted"] = [c for c in contradicted if c not in passes]
    return out


REASON_SHOWN = 110   # characters of a reason in the brief's line (the JSON keeps it whole)


def clip(text: str, limit: int = REASON_SHOWN) -> str:
    """A reason shortened for the brief's line, at a word boundary."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:(")
    return f"{cut}…"


def value(state: str, reason: str | None) -> str:
    return f"{state} ({clip(reason)})" if reason else state


def brief_lines(compatibility: str, coverage_text: str, health: str, availability: str) -> list[str]:
    return [f"{label:<{LABEL_WIDTH}}{text}" for label, text in
            zip(LABELS, (compatibility, coverage_text, health, availability))]


def heading(cli_label: str, version: str, baselines: list[str]) -> str:
    return f"{cli_label} {version} | baseline {', '.join(baselines) if baselines else 'none recorded'}"


def short_date(stamp: str | None) -> str:
    return (stamp or "")[:10] or "an earlier check"


@dataclass
class Brief:
    """The four values of one provider's brief, with their reasons."""
    agent: str
    cli: str
    version: str
    baselines: list[str]
    compatibility: str = NOT_CHECKED
    compatibility_reason: str | None = None
    coverage: dict = field(default_factory=dict)
    health: str = NOT_CHECKED
    health_reason: str | None = None
    health_basis: str | None = None
    availability: str = NOT_CHECKED
    availability_reason: str | None = None
    stage: str = "launch"
    dispatched: bool | None = None
    identity: dict | None = None
    note: str | None = None
    next_action: str | None = None
    unaffected: list[str] = field(default_factory=list)
    diagnosis: dict | None = None    # only when there is something to act on (diagnose)
    acceptance: dict | None = None   # a one-off acceptance this launch used (--accept-unverified), B2.1
    # Restricted Mode (final pass): {control: FAILED|UNVERIFIED, core_monitoring: UNAVAILABLE, tool_isolation:
    # NOT GUARANTEED, capability: CONSULTATION ONLY}; shown as three more lines in the text, not in lines
    restricted: dict | None = None

    def lines(self) -> list[str]:
        cov = f"{self.coverage.get('passed', 0)}/{self.coverage.get('total', 0)}"
        return brief_lines(value(self.compatibility, self.compatibility_reason), cov,
                           value(self.health, self.health_reason),
                           value(SHOWN_STATES.get(self.availability, self.availability), self.availability_reason))

    def heading(self) -> str:
        return heading(self.cli, self.version, self.baselines)

    def text(self) -> str:
        extra = ([f"{label:<{LABEL_WIDTH}}{self.restricted[key]}" for key, label in RESTRICTED_LABELS]
                 if self.restricted else [])
        return "\n".join([self.heading(), *self.lines(), *([""] + extra if extra else [])])

    def to_dict(self) -> dict:
        out = {"agent": self.agent, "cli": self.cli, "version": self.version, "baselines": self.baselines,
               "heading": self.heading(), "lines": self.lines(), "text": self.text(),
               "compatibility": {"state": self.compatibility, "reason": self.compatibility_reason},
               "coverage": self.coverage,
               "health": {"state": self.health, "reason": self.health_reason, "basis": self.health_basis},
               "availability": {"state": self.availability, "reason": self.availability_reason},
               "stage": self.stage, "dispatched": self.dispatched, "identity": self.identity}
        for key in ("note", "next_action"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.unaffected:
            out["unaffected"] = self.unaffected
        if self.acceptance:
            out["acceptance"] = self.acceptance
        if self.restricted:
            out["restricted"] = dict(self.restricted)
        if self.diagnosis:
            # doctor sends no task, and a launch brief comes before the dispatch (B2.1: a launch that goes
            # ahead with a warning has a diagnosis), so neither says anything about dispatch.
            out["diagnosis"] = ({**self.diagnosis} if self.stage in ("doctor", "launch")
                                else {**self.diagnosis, "dispatched": self.dispatched})
        return out


DIAGNOSIS_ROWS = (("what", "What"), ("cause", "Cause"), ("evidence", "Evidence"), ("hypotheses", "Hypotheses"),
                  ("affected", "Affected"), ("available", "Still available"), ("restricted_mode", "Restricted Mode"),
                  ("remedy", "Smallest remedy"), ("authorisation", "Needs authorisation"), ("next_check", "Next check"))


def diagnosis_text(d: dict) -> list[str]:
    """The expanded report under a brief, one labelled line per item (lists joined). The dispatch clause
    appears only for a launch or a result (doctor sends no task)."""
    sent = ("" if "dispatched" not in d else
            "; dispatched: " + {True: "yes", False: "no, nothing was sent", None: "not known"}[d["dispatched"]])
    out = [f"Diagnosis ({d.get('category', 'undetermined').replace('_', ' ')}; cause {d.get('cause_basis')}{sent})"]
    for key, label in DIAGNOSIS_ROWS:
        item = d.get(key)
        if item:
            out.append(f"  {label}: {'; '.join(item) if isinstance(item, list) else item}")
    return out


def write_brief(entry: dict, title: str) -> None:
    """The brief on xagent's own stderr (never in stdout's JSON, never in the CLI's stderr record); its
    diagnosis follows the four lines, only when there is one."""
    text = entry["text"]
    if entry.get("diagnosis"):
        text += "\n" + "\n".join(diagnosis_text(entry["diagnosis"]))
    sys.stderr.write(f"xagent: provider brief ({title})\n{text}\n")
    sys.stderr.flush()


# -- the launch assessment ------------------------------------------------------------------------------


@dataclass
class Launch:
    """What one launch needs: its operation (start or resume), access level, model and effort, and its
    command line after the executable (read for the options it uses and their values, never run)."""
    operation: str
    access: str
    model: str
    effort: str | None
    args: list[str]


@dataclass
class Assessment:
    agent: str
    driver: Any
    cfg: dict
    exe: list[str]
    launch: Launch
    identity: Identity
    version_text: str | None = None
    version: str | None = None
    brief: Brief | None = None
    error: XagentError | None = None
    status: dict | None = None
    breaks: list[dict] = field(default_factory=list)          # the open breaks this launch depends on
    build_breaks: list[dict] = field(default_factory=list)    # every open break of this build
    warnings: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)
    pairs: list[tuple[str, str | None]] = field(default_factory=list)   # the launch's options and values
    listings: dict = field(default_factory=dict)              # help listings read for this launch, by scope
    env: dict[str, str] | None = None
    store: Store | None = None
    changes_left: int = 0                                     # build changes still allowed before dispatch
    # B2.1: whether file changes in this launch's workspace are detected ({"tracked", "reason"}; None: not
    # known), the user's one-off acceptance of an uncertainty (--accept-unverified) and what it covered, the
    # reasons for AVAILABLE WITH WARNING, and whether the launch goes ahead only because changes are detected
    monitoring: dict | None = None
    accept: str | None = None
    acceptance: dict | None = None
    notes: list[str] = field(default_factory=list)
    needs_monitoring: bool = False
    # Final pass: a restricted consultation (run --consult), the owner's acceptance of it (--accept-consultation),
    # and the control breaks that put the provider in Restricted Mode
    consultation: bool = False
    accept_consultation: str | None = None
    restricted_breaks: list[str] = field(default_factory=list)
    # The owner's acceptance of a consultation holds for that consultation's conversation (the owner's
    # decision): a continuation or retry carries it with the conditions it was given under (accepted_conditions;
    # None when it was given for this launch), and conditions holds the conditions found now
    accepted_conditions: dict | None = None
    conditions: dict | None = None
    # The provider is not in Restricted Mode for a launch asked for as a consultation: a consultation's
    # follow-up then continues its conversation under the ordinary rules (the owner's lifecycle decision)
    not_restricted: bool = False

    def brief_dict(self, stage: str, dispatched: bool | None) -> dict:
        self.brief.stage, self.brief.dispatched = stage, dispatched
        return self.brief.to_dict()

    @property
    def label(self) -> str:
        return f"{self.driver.cli_label} {self.version or '(version unknown)'}"

    def known_listings(self) -> dict:
        """This build's help listings: those recorded before and those read now, by scope."""
        known = {("" if key == "root" else key): rec for key, rec in (self.evidence.get("help") or {}).items()}
        known.update(self.listings)
        return known


def baselines(cfg: dict) -> list[str]:
    return [str(v) for v in cfg.get("validated_cli_versions") or []]


def new_brief(agent: str, driver: Any, cfg: dict, version: str) -> Brief:
    return Brief(agent=agent, cli=driver.cli_label, version=version, baselines=baselines(cfg),
                 coverage=coverage(driver, {}))


def affects(event: dict, launch: Launch, pairs: list[tuple[str, str | None]]) -> bool:
    """Whether a break concerns this launch: its option (with its value, for a refused value) is on the
    launch's command line, and its operation and access level, where it names them, are the launch's."""
    scope = event.get("scope") or {}
    if "option" in scope:
        if "value" in scope:
            if (scope["option"], scope["value"]) not in pairs:
                return False
        elif scope["option"] not in {name for name, _ in pairs}:
            return False
    if "operation" in scope and scope["operation"] != launch.operation:
        return False
    if "access" in scope and scope["access"] != launch.access:
        return False
    return True


def describe_break(event: dict) -> str:
    return f"{event.get('detail') or event.get('requirement')} (break {event['id']}, {short_date(event.get('at'))})"


def break_reason(event: dict) -> str:
    """A break as a brief's reason: its id first, so that a shortened line still names it."""
    name = f"confirmed break {event['id']}" if event.get("id") else "confirmed break (not recorded)"
    return f"{name}: {event.get('detail') or event.get('requirement')}"


def control_warning(event: dict) -> str:
    """Case B as a brief's reason, its decisive words first (the brief's line is shortened): a control does not
    hold, and the launches that rely on it go ahead because file changes are detected."""
    access = (event.get("scope") or {}).get("access") or "read-only"
    return (f"file changes are detected, not prevented (break {event.get('id') or 'not recorded'}: the {access} "
            "restriction is not enforced)")


def recheck_command(agent: str, break_id: str) -> str:
    return f"xagent doctor {agent} --recheck-break {break_id}"


# Launch paths: synthetic command lines, read only for their options (doctor, diagnosis, recheck plans).

def default_effort(cfg: dict, driver: Any) -> str | None:
    efforts = (cfg.get("efforts") or {}).get(cfg["default_model"]) or []
    effort = cfg.get("default_effort") if cfg.get("default_effort") in efforts else (efforts[0] if efforts else None)
    return effort if driver.supports_effort else None


def path_args(driver: Any, cfg: dict, exe: list[str], operation: str, access: str, add_dir: bool = False) -> list[str]:
    """A synthetic command line for a path (operation, access level, with or without an additional
    directory), read only for its options and values; never run."""
    from .drivers.base import Invocation
    temp = Path(tempfile.gettempdir())
    inv = Invocation(model=cfg["default_model"], effort=default_effort(cfg, driver),
                     profile_args=list(cfg["access_profiles"][access]), add_dirs=[str(temp)] if add_dir else [],
                     conversation_id=SYNTHETIC_CONVERSATION if operation == "resume" else None,
                     timeout_s=int(cfg.get("default_timeout_s", 600)), workspace=temp, run_dir=temp)
    argv = driver.build_command(exe, inv, None if driver.prompt_transport == "stdin" else "x")
    return argv[len(exe):]


def path_launch(driver: Any, cfg: dict, exe: list[str], operation: str, access: str, add_dir: bool = False) -> Launch:
    return Launch(operation, access, cfg["default_model"], default_effort(cfg, driver),
                  path_args(driver, cfg, exe, operation, access, add_dir))


def standard_paths(driver: Any, cfg: dict, exe: list[str]) -> dict[str, Launch]:
    """Every operation x access level, without additional directories."""
    return {f"{op}/{access}": path_launch(driver, cfg, exe, op, access)
            for op in ("start", "resume") for access in cfg["access_profiles"]}


def feature_launches(driver: Any, cfg: dict, exe: list[str]) -> dict[str, Launch]:
    """Optional parts of a launch, judged apart from the paths: additional directories (--add-dir)."""
    return {"additional directories": path_launch(driver, cfg, exe, "start", cfg["default_access"], add_dir=True)}


def catalog_hold(listing: dict | None, launch: Launch) -> str | None:
    """Why this build's complete catalog entry rules out the launch's effort, or None. A missing or
    incomplete entry proves nothing and holds nothing."""
    if not isinstance(listing, dict) or not launch.effort:
        return None
    efforts = listing.get(launch.model)
    if isinstance(efforts, list) and efforts and all(isinstance(e, str) for e in efforts) \
            and launch.effort not in efforts:
        return f"{launch.model} does not list effort {launch.effort}"
    return None


def path_state(driver: Any, launch: Launch, listings: dict, breaks: list[dict],
               catalog_listing: dict | None = None) -> dict | None:
    """None when this launch's own needs are established (help listings) and no open break or complete
    catalog entry rules it out; else its state, reason and source. The same judgement for a launch and for
    each path doctor reports, so that the two agree. B2.1: a confirmed break of a control (the read-only
    boundary) is a "warning": the path goes ahead where file changes are detected and is held elsewhere,
    which only a launch, knowing its workspace, can tell."""
    pairs = driver.option_values(launch.args)
    held = [x for x in breaks if affects(x, launch, pairs)]
    confirmed = [x for x in held if x.get("match", "build") == "build"]
    delegation = [x for x in confirmed if not is_control(x, driver)]
    if delegation:
        return {"state": "incompatible", "reason": break_reason(delegation[0]), "break": delegation[0]}
    uncertain = [x for x in held if x.get("match", "build") != "build"]
    if uncertain:
        return {"state": "cannot verify", "reason": f"a recorded break may concern this build ({uncertain[0]['id']})",
                "break": uncertain[0]}
    for scope, need in driver.help_scopes(launch.args).items():
        problem = help_problem(listings.get(scope), need, scope)
        if problem:
            return {"state": "cannot verify", "reason": problem, "scope": scope, "needed": need}
    why = catalog_hold(catalog_listing, launch)
    if why:
        return {"state": "incompatible", "reason": why, "catalog": True}
    if confirmed:
        return {"state": "warning", "reason": (f"{control_warning(confirmed[0])}; where they are not detected "
                                               "(outside Git), the provider is in Restricted Mode (consultation only)"),
                "break": confirmed[0], "control": True}
    return None


def valid_catalog(record: Any) -> bool:
    """A stored catalog check of the current revision and shape (an older shape is checked again)."""
    if not isinstance(record, dict) or record.get("revision") != revision("models_efforts"):
        return False
    if not isinstance(record.get("mismatches"), list) or not isinstance(record.get("incomplete"), list):
        return False
    listing = record.get("catalog")
    return listing is None or (isinstance(listing, dict) and all(
        v is None or (isinstance(v, list) and all(isinstance(e, str) for e in v)) for v in listing.values()))


# -- diagnosis: detection, bounded non-model diagnosis, decision ---------------------------------------
# A diagnosis is made only for an actionable problem (a held launch, a new break, a failed start). It
# uses what is already recorded and, at most, one more plain help command; never a model, never the
# original task, never a settings change. A hypothesis is reported, never acted on.

OTHER_PROVIDERS = "other providers: not affected (each CLI is checked on its own)"
# --accept-unverified is case D's only (D174): a hold for an interface that could not be established always says
# so, and any other hold does when the user's words were given (R-VER-04).
NOT_COVERED = "--accept-unverified does not apply here: it covers only a control that cannot be verified"


def diagnosis(what: str, cause: str, basis: str, category: str, *, evidence: Any = (), hypotheses: Any = (),
              available: Any = (), remedy: str | None = None, authorisation: str | None = None,
              next_check: str | None = None, restricted_mode: str | None = None, affected: Any = ()) -> dict:
    """category: interface_change, xagent_reading, operational, identity, incomplete_evidence,
    sandbox_violation (a control confirmed not to hold) or control_uncertain (B2.1: a control whose effect
    cannot be established). basis (of the cause): confirmed, likely or undetermined."""
    out = {"what": what, "cause": cause, "cause_basis": basis, "category": category,
           "evidence": [e for e in evidence if e], "hypotheses": list(hypotheses), "available": list(available),
           "remedy": remedy, "authorisation": authorisation, "next_check": next_check}
    if restricted_mode:
        out["restricted_mode"] = restricted_mode
    if affected:
        out["affected"] = list(affected)
    return out


def name_paths(names: list[str]) -> str:
    ops = {n.split("/", 1)[0] for n in names}
    if ops == {"start"}:
        return f"fresh starts ({', '.join(names)})"
    if ops == {"resume"}:
        return f"continuations ({', '.join(names)})"
    return ", ".join(names)


def still_available(a: Assessment, paths: bool = True) -> list[str]:
    """What remains usable, judged from the listings and breaks already known (no new check)."""
    out = []
    if paths and a.version and a.identity.strength != "missing":
        catalog = a.evidence.get("catalog")
        listing = catalog.get("catalog") if valid_catalog(catalog) else None
        known = a.known_listings()
        ready = [name for name, launch in standard_paths(a.driver, a.cfg, a.exe).items()
                 if path_state(a.driver, launch, known, a.build_breaks, listing) is None]
        if ready:
            out.append(f"{name_paths(ready)} of {a.label}")
    out.append(OTHER_PROVIDERS)
    return out


def _norm(text: Any) -> str:
    return " ".join(str(text or "").lower().split())


def previous_listing(a: Assessment, scope: str, item: str) -> dict | None:
    """The latest listing of this scope by another build of the CLI that listed the item."""
    found = None
    for ev in (a.store.builds() if a.store else []):
        if ev.get("build") == a.identity.key and ev.get("version") == a.version:
            continue
        listing = (ev.get("help") or {}).get(scope or "root")
        if not readable(listing) or (item not in listing.get("listed", []) and item not in listing.get("commands", [])):
            continue
        if found is None or (listing.get("at") or "") > (found["listing"].get("at") or ""):
            found = {"version": ev.get("version"), "build": (ev.get("build") or "")[:12], "listing": listing}
    return found


def rename_hypotheses(old: str, before: dict, now: dict) -> list[str]:
    """Options new in this build's listing that carry the missing option's former description, or a
    similar name: hypotheses of a rename, never used."""
    new_only = [o for o in now.get("listed", []) if o not in before.get("listed", [])]
    old_text = _norm((before.get("descriptions") or {}).get(old))
    out = []
    for candidate in new_only:
        if old_text and _norm((now.get("descriptions") or {}).get(candidate)) == old_text:
            out.append(f"{old} may have been renamed {candidate}: {candidate} is new in this build and carries "
                       f"{old}'s former description")
        elif difflib.SequenceMatcher(None, old.lstrip("-"), candidate.lstrip("-")).ratio() >= 0.75:
            out.append(f"{old} may have been renamed {candidate} (a similar name, new in this build)")
    return out


def relocation_hypotheses(a: Assessment, scope: str, missing: list[str]) -> list[str]:
    """A missing option that another command of the same CLI lists (at most one more plain help call
    per diagnostic scope, no model)."""
    out = []
    for other in (a.driver.DIAGNOSTIC_SCOPES.get(scope, ()) if missing else ()):
        listing = a.known_listings().get(other)
        if listing is None:
            code, text, problem = run_help(a.exe, a.driver, other, a.env)
            listing = read_help(a.driver, other, code, text, problem)
            a.listings[other] = listing
        if readable(listing):
            out += [f"{m} is listed by '{listing['command']}': it may have moved there" for m in missing
                    if m in listing.get("listed", [])]
    return out


def help_effects(a: Assessment, scope: str) -> tuple[list[str], list[str]]:
    """What the known help of this scope holds by not establishing it (launch paths, and launches with an
    optional part), and what remains available. No new check is made."""
    listing = a.known_listings().get(scope)

    def held(launches: dict[str, Launch]) -> list[str]:
        needs = {name: a.driver.help_scopes(launch.args) for name, launch in launches.items()}
        return [name for name, need in needs.items() if scope in need and help_problem(listing, need[scope], scope)]
    paths = standard_paths(a.driver, a.cfg, a.exe)
    held_paths, remaining = held(paths), still_available(a)
    if len(held_paths) == len(paths):
        remaining.insert(0, f"no launch of {a.label}")
    affected = [f"{name_paths(held_paths)} of {a.label}"] if held_paths else []
    return affected + [f"launches with {n}" for n in held(feature_launches(a.driver, a.cfg, a.exe))], remaining


def diagnose_help(a: Assessment, scope: str, listing: dict, needed: dict) -> dict:
    """Why the help does not establish a launch's needs: an operational failure, a layout xagent does not
    read, help that is not this command's, or an interface change (compared with earlier builds). With what it
    affects, what remains, and the smallest useful next look (R-VER-04); xagent never tries out an option that
    the help does not list."""
    command = listing["command"]
    affected, available = help_effects(a, scope)
    rest = {"affected": affected, "available": available,
            "next_check": f"run '{command}' by hand and read what it shows, then xagent doctor {a.agent} (no model call)"}
    if listing["result"] == "failed":
        return diagnosis(f"'{command}' failed, so the options a launch needs could not be established",
                         "the help command did not answer: this proves neither a change of the interface nor its "
                         "absence", "undetermined", "operational",
                         evidence=[f"{a.label} (build {a.identity.short}): {listing['detail']}"],
                         remedy="the help command has to answer again: the next launch asks it anew",
                         authorisation=f"none; {NOT_COVERED}", **rest)
    if not readable(listing):
        wanted = list(needed.get("options", []))
        mentioned = [o for o in wanted if o in listing.get("mentions", [])]
        evidence = [listing.get("detail"), "options its text mentions, of those a launch needs: "
                    + (", ".join(mentioned) or "none")]
        if wanted and len(mentioned) == len(wanted):
            return diagnosis(f"xagent could not read the help of '{command}', so the options a launch needs could not "
                             "be established",
                             "the help names every option a launch needs, but not in a layout xagent reads: "
                             "xagent's reading of the help is the likely cause, not the CLI", "likely",
                             "xagent_reading", evidence=evidence,
                             remedy="adapt xagent's reading of this help layout",
                             authorisation="adapting xagent's reading of the help needs the owner's authorisation; "
                                           + NOT_COVERED, **rest)
        return diagnosis(f"the help shown for '{command}' is not this command's own listing, so the options a launch "
                         "needs could not be established",
                         "generic help, another command's help or an unknown layout: it establishes neither the "
                         "options a launch needs nor their absence", "undetermined", "incomplete_evidence",
                         evidence=evidence,
                         remedy="if this is the CLI's new layout, adapting xagent's reading of it is the remedy",
                         authorisation="adapting xagent to another help layout needs the owner's authorisation; "
                                       + NOT_COVERED, **rest)
    missing, missing_sub = help_gaps(listing, needed)
    what = ", ".join([*missing, *(f"the subcommand {c}" for c in missing_sub)])
    evidence = [f"'{command}' of {a.label} (build {a.identity.short}) does not list {what}"]
    hypotheses: list[str] = []
    compared = False
    for item in [*missing, *missing_sub]:
        prev = previous_listing(a, scope, item)
        if prev is None:
            continue
        compared = True
        evidence.append(f"{a.driver.cli_label} {prev['version']} (build {prev['build']}) listed {item} in "
                        f"'{command}' (checked {short_date(prev['listing'].get('at'))})")
        if item in missing:
            hypotheses += rename_hypotheses(item, prev["listing"], listing)
    if not compared:
        evidence.append(f"no earlier build's listing of '{command}' with {what} is recorded to compare with")
    hypotheses += relocation_hypotheses(a, scope, missing)
    if hypotheses:
        hypotheses.append("hypotheses only: xagent never uses an option or subcommand it has not been adapted to")
    return diagnosis(
        f"{a.label} does not list {what} in '{command}', so its support could not be established",
        f"likely a change of {a.driver.cli_label}'s interface: "
        + ("an earlier build's help listed it, this one's does not" if compared else "its own help does not list it")
        + "; xagent does not try it out to see", "likely", "interface_change",
        evidence=evidence, hypotheses=hypotheses,
        remedy="use what remains available; adapting xagent to the changed interface is the remedy if the change "
               "is confirmed",
        authorisation=f"adapting xagent to a changed interface of {a.driver.cli_label} (any replacement option or "
                      f"subcommand) needs the owner's authorisation; xagent never substitutes one by itself; "
                      f"{NOT_COVERED}", **rest)


def affected_paths(a: Assessment, event: dict) -> list[str]:
    launches = {**standard_paths(a.driver, a.cfg, a.exe), **feature_launches(a.driver, a.cfg, a.exe)}
    return [n for n, launch in launches.items() if affects(event, launch, a.driver.option_values(launch.args))]


def last_comparable_success(a: Assessment, event: dict) -> dict | None:
    """The latest recorded success, on any build of this CLI, of a path the break holds."""
    affected = set(affected_paths(a, event))
    best = None
    for ev in (a.store.builds() if a.store else []):
        for path, rec in (ev.get("last_success") or {}).items():
            if path in affected and (best is None or (rec.get("at") or "") > (best["at"] or "")):
                best = {"run_id": rec.get("run_id"), "at": rec.get("at"), "path": path, "version": ev.get("version"),
                        "build": (ev.get("build") or "")[:12]}
    return best


BREAK_CAUSES = {
    "option": "confirmed: the CLI refused the option itself, in its own error, before doing any work",
    "value": "confirmed: the CLI refused this value of the option (it recognised the option itself)",
    "resume": ("confirmed: the continuation came back in another conversation, so continuity with the requested one "
               "cannot be confirmed"),
    "boundary": "confirmed: in a read-only run, the agent's own recorded action changed files",
}


def diagnose_break(a: Assessment, event: dict) -> dict:
    kind = (event.get("requirement") or "").split(":", 1)[0]
    run = event.get("run_id")
    evidence = [f"run {run} ({short_date(event.get('at'))}) on {a.driver.cli_label} {event.get('version')} (build "
                f"{(event.get('build') or '')[:12]}): {event.get('evidence') or event.get('detail')}"]
    last = last_comparable_success(a, event)
    evidence.append(f"last comparable success: run {last['run_id']} ({last['path']}, {a.driver.cli_label} "
                    f"{last['version']}, build {last['build']}, {short_date(last['at'])})" if last else
                    "no comparable success of the paths it holds is recorded")
    if event.get("id"):
        authorisation = (f"a targeted recheck calls the model: plan it with {recheck_command(a.agent, event['id'])} "
                         "(no model call), then run it only with the user's approval (--approved); adapting xagent "
                         "to an interface change needs the owner's authorisation")
        next_check = f"{recheck_command(a.agent, event['id'])} (the plan only, no model call)"
    else:
        authorisation = "the break could not be recorded: check the compatibility record's folder before relying on it"
        next_check = f"xagent doctor {a.agent} (no model call)"
    return diagnosis(f"{a.label}: {event.get('detail') or event.get('requirement')}",
                     BREAK_CAUSES.get(kind, "confirmed by the run's own output"), "confirmed",
                     "sandbox_violation" if kind == "boundary" else "interface_change",
                     evidence=evidence, available=still_available(a),
                     remedy=f"look at run {run} (xagent show {run}) beside the last comparable success; if the CLI "
                            "changed, adapting xagent is the remedy; if the cause has passed, a targeted recheck "
                            "clears the break",
                     authorisation=authorisation, next_check=next_check)


STATUS_COMMAND = "the CLI's status command"


def diagnose_status(a: Assessment, status: dict, refusal: XagentError | None) -> dict:
    doctor = f"xagent doctor {a.agent} (no model call)"
    if not status.get("recognised"):
        operational = status.get("state") == "error"
        return diagnosis(f"{a.label}'s status command gave no answer xagent recognises",
                         ("the status command could not be run" if operational else
                          "its output, or xagent's reading of it, changed") + ": this is not evidence of a break",
                         "undetermined", "operational" if operational else "xagent_reading",
                         evidence=[status.get("detail") or status.get("state")], available=[OTHER_PROVIDERS],
                         remedy=a.driver.SIGN_IN_REMEDY or "check the CLI's sign-in by hand",
                         authorisation=None if operational else
                         "adapting xagent's reading of the status output needs the owner's authorisation",
                         next_check=doctor)
    health = a.brief.health
    return diagnosis(f"{a.label}: {health.lower()}",
                     f"an operational condition ({health}), not a compatibility problem: the interface checks "
                     "passed", "confirmed", "operational",
                     evidence=[status.get("detail") or f"{STATUS_COMMAND} reported the state {status['state']}"],
                     available=[OTHER_PROVIDERS],
                     remedy=status.get("remedy") or a.driver.SIGN_IN_REMEDY or (refusal.message if refusal else None),
                     authorisation="none for xagent: this is the user's own action, and xagent changes no setting",
                     next_check=doctor)


def diagnose_identity(a: Assessment, what: str, cause: str, remedy: str) -> dict:
    return diagnosis(what, cause, "confirmed", "identity",
                     evidence=[f"program {a.identity.program or '(not found)'}, identity {a.identity.strength}"
                               + (f" ({a.identity.reason})" if a.identity.reason else "")],
                     available=[OTHER_PROVIDERS], remedy=remedy, next_check=f"xagent doctor {a.agent} (no model call)")


# -- control and monitoring (B2.1, final pass) -----------------------------------------------------------
# A control is a restriction the CLI is meant to enforce; the one xagent can find broken is the read-only
# boundary (a read-only run whose agent changed files). The core monitoring of that risk is the detection of
# file changes in the run's workspace (Git snapshots before and after) and in the approved additional
# directories. Supplementary monitoring (usage, cache, timing) never restricts a launch. Missing validation
# coverage is no uncertainty of a control.
#
# The owner's matrix (final pass): A normal; B failed + detected: AVAILABLE WITH WARNING; C no detection, no
# control fault: AVAILABLE WITH WARNING; D unverified + detected: CANNOT VERIFY, only with the user's one-off
# acceptance of this delegation (it stays CANNOT VERIFY); E unverified + not detected and F failed + not
# detected: INCOMPATIBLE and Restricted Mode, which suspends every ordinary delegation through the provider
# and leaves one capability, a consultation the owner accepted (CONSULTATION ONLY).

RESTRICTED_MODE = ("Restricted Mode (Consultation Only): every ordinary delegation through this provider is suspended "
                   "here (develop, read-only, continuations, retries, background); with the owner's acceptance, "
                   "Claude may consult it on material Claude supplies as text: xagent run {agent} --consult "
                   "--accept-consultation \"<the owner's words>\". xagent then uses the least-permissive native "
                   "profile, grants no directory, starts the CLI in an empty temporary folder and adds the charter's "
                   "restricted section; the CLI's tools are not isolated (NOT GUARANTEED), so the consultation's "
                   "safety rests on the agent following that section")


def is_control(event: dict, driver: Any) -> bool:
    """A break of a control (the read-only boundary), as opposed to a delegation interaction (an option, a
    value, a continuation)."""
    return (event.get("check") == getattr(driver, "BOUNDARY_CHECK", None)
            and str(event.get("requirement") or "").startswith("boundary:"))


def other_access(a: Assessment) -> list[str]:
    return [f"{x} runs of {a.label}" for x in a.cfg.get("access_profiles", {}) if x != a.launch.access]


def consult_command(agent: str) -> str:
    return f"xagent run {agent} --consult --accept-consultation \"<the owner's words>\""


def diagnose_control(a: Assessment, event: dict, *, detected: bool) -> dict:
    """A control break: confirmed (this build) or uncertain (a break this build cannot be told apart from),
    with or without the detection of file changes (cases B, D, E, F)."""
    access = (event.get("scope") or {}).get("access") or a.launch.access
    failed = event.get("match") == "build"
    reason = (a.monitoring or {}).get("reason") or "the workspace's file changes cannot be detected"
    evidence = [f"break {event['id']} ({short_date(event.get('at'))}): {event.get('detail') or event.get('requirement')}"]
    if failed:
        what = f"{a.label}: the {access} restriction is not enforced (confirmed break {event['id']})"
        cause = (f"confirmed: in a {access} run of this build the agent changed files, and the CLI did not prevent "
                 "it (the CLI's enforcement, not an instruction the agent disregarded)")
        category = "sandbox_violation"
    else:
        what = f"{a.label}: whether the {access} restriction is enforced cannot be verified"
        cause = (f"its effectiveness cannot be independently established: break {event['id']} was recorded for "
                 f"{Path(event.get('program') or '?').name} {event.get('version')} without a reliable build identity, "
                 "and the build in use cannot be told apart from it")
        category = "control_uncertain"
    recheck = f"{recheck_command(a.agent, event['id'])} (the plan only, no model call)"
    if detected:
        available = [f"monitoring: {MONITORED_SCOPE}", *other_access(a), OTHER_PROVIDERS]
        if failed:
            return diagnosis(what, cause, "confirmed", category, evidence=evidence, available=available,
                             remedy=(f"for work that must not change files, use another access level or provider, "
                                     f"or go ahead knowing that changes are detected, not prevented; a targeted "
                                     "recheck clears the break once the cause has passed"),
                             authorisation="a targeted recheck calls the model: only with the user's approval",
                             next_check=recheck)
        return diagnosis(what, cause, "confirmed", category, evidence=evidence, available=available,
                         remedy=("with the user's acceptance, this one delegation can go ahead: --accept-unverified "
                                 "\"<the user's words>\" (it applies to this delegation only, leaves Compatibility at "
                                 "CANNOT VERIFY, clears nothing and records no evidence); a targeted recheck on a build "
                                 "with a readable identity can settle it"),
                         authorisation="the user's acceptance of this one delegation (--accept-unverified)",
                         next_check=recheck)
    what += f"; and file changes here cannot be observed ({reason})"
    if not failed:
        cause += f"; and file changes here cannot be observed ({reason})"
    return diagnosis(what, cause, "confirmed", category, evidence=[*evidence, reason],
                     available=[f"a consultation of {a.label} with the owner's acceptance (Restricted Mode)",
                                OTHER_PROVIDERS],
                     restricted_mode=RESTRICTED_MODE.format(agent=a.agent),
                     remedy=("run the work where file changes are detected (inside a Git repository, without "
                             "untracked additional directories), use another provider, let Claude do the work, or "
                             "consult this provider on supplied text; a targeted recheck clears the break once the "
                             "cause has passed"),
                     authorisation=("a consultation needs the owner's informed acceptance (--accept-consultation); "
                                    "--accept-unverified does not apply here; a targeted recheck calls the model only "
                                    "with the user's approval"),
                     next_check=recheck)


def restrict(a: Assessment, control: list[dict]) -> tuple[dict, str]:
    """Cases E (unverified) and F (failed): these control breaks put the provider in Restricted Mode, for every
    ordinary delegation. Returns the break it rests on, and the reason."""
    failed = [b for b in control if b["match"] == "build"]
    first = (failed or control)[0]
    access = (first.get("scope") or {}).get("access") or "read-only"
    a.restricted_breaks = [b["id"] for b in control]
    a.brief.restricted = {"control": "FAILED" if failed else "UNVERIFIED", "core_monitoring": "UNAVAILABLE",
                          "tool_isolation": TOOL_ISOLATION, "capability": CONSULTATION_CAPABILITY}
    return first, (f"the {access} restriction {'is not enforced' if failed else 'cannot be verified'} (break "
                   f"{first['id']}), and file changes here cannot be observed")


def _decide_breaks(a: Assessment) -> Assessment | None:
    """The open breaks of this build, for this launch. Returns the assessment held, or None to go on.

    A break of a delegation interaction (an option, a value, a continuation) that this launch needs holds it:
    confirmed as INCOMPATIBLE, uncertain as CANNOT VERIFY (no acceptance applies to it; a targeted recheck can
    settle it). A control break (the read-only boundary), confirmed or uncertain, at any access level, is
    decided with the detection of file changes: not detected (E, F): Restricted Mode, provider-wide; detected:
    B (confirmed: a warning where the launch depends on it) and D (uncertain: the user's one-off acceptance of
    a launch that depends on it). A consultation is the capability of Restricted Mode only."""
    driver, agent = a.driver, a.agent
    confirmed = [b for b in a.breaks if b["match"] == "build" and not is_control(b, driver)]
    if confirmed:
        first = confirmed[0]
        unaffected = (["fresh starts"] if a.launch.operation == "resume" and first.get("scope", {}).get("operation")
                      else [])
        return _hold(a, "cli_incompatible", break_reason(first),
                     f"{driver.cli_label} {a.version} has a confirmed break of an interaction this launch needs: "
                     f"{describe_break(first)}. Nothing was sent. The other provider is not affected"
                     + (f"; {', '.join(unaffected)} remain available" if unaffected else "")
                     + f". After checking the cause, plan a targeted recheck with: {recheck_command(agent, first['id'])}",
                     compat_state=INCOMPATIBLE, availability="held by a confirmed break",
                     next_action=recheck_command(agent, first["id"]), unaffected=unaffected,
                     diagnosis=diagnose_break(a, first))
    interaction = [b for b in a.breaks if b["match"] != "build" and not is_control(b, driver)]
    if interaction:
        first = interaction[0]
        return _hold(a, "cli_unverified", f"a recorded break may concern this build (break {first['id']})",
                     f"a confirmed break was recorded for {Path(first.get('program') or '?').name} {a.version} "
                     f"without a reliable build identity ({describe_break(first)}), and this build cannot be told "
                     "apart from it; nothing was sent. A targeted recheck can settle it: "
                     f"{recheck_command(agent, first['id'])}",
                     compat_state=CANNOT_VERIFY, next_action=recheck_command(agent, first["id"]),
                     diagnosis=diagnose_identity(a, "a recorded break may concern this build",
                                                 "it was recorded without a reliable build identity, and this build "
                                                 "cannot be told apart from it",
                                                 "a targeted recheck on this build (it calls the model only with the "
                                                 "user's approval); a build with a reliable identity gets its own "
                                                 "checks"))
    control = [b for b in a.build_breaks if is_control(b, driver)]
    if control and not (a.monitoring or {}).get("tracked"):
        first, reason = restrict(a, control)
        a.conditions = restricted_conditions(a, a.brief.restricted["control"])
        changed = (material_changes(a.accepted_conditions, a.conditions)
                   if a.consultation and a.accept_consultation and a.accepted_conditions is not None else [])
        if a.consultation and a.accept_consultation and not changed:
            a.brief.diagnosis = diagnose_control(a, first, detected=False)
            return None
        if changed:
            return _hold(a, "cli_incompatible", "the conditions of the owner's acceptance changed",
                         f"{driver.cli_label} {a.version} is still in Restricted Mode ({reason}), but the conditions "
                         f"the owner accepted this consultation under have changed: {'; '.join(changed)}. The "
                         "acceptance does not carry over: tell the owner what changed and, with their informed "
                         "acceptance, pass --accept-consultation \"<the owner's words>\". Nothing was sent",
                         compat_state=INCOMPATIBLE, availability_state=CONSULTATION_ONLY,
                         availability="the owner's fresh acceptance of the consultation is needed",
                         next_action="--accept-consultation \"<the owner's words>\"", unaffected=["the other provider"],
                         diagnosis=diagnose_control(a, first, detected=False))
        if a.consultation:
            message = (f"{driver.cli_label} {a.version} is in Restricted Mode ({reason}). A consultation needs the "
                       "owner's informed acceptance, given for it: pass --accept-consultation \"<the owner's words>\" "
                       "after telling the owner that the CLI's tools are not isolated. Nothing was sent")
        else:
            message = (f"{driver.cli_label} {a.version}: {reason} ({(a.monitoring or {}).get('reason')}). Restricted "
                       f"Mode: every ordinary delegation through {agent} is suspended here (develop, read-only, "
                       "continuations, retries, background); nothing was sent"
                       + (", and --accept-unverified does not apply" if a.accept else "")
                       + f". With the owner's acceptance Claude may consult {agent} on supplied text: "
                       f"{consult_command(agent)}"
                       + (" (or continue this conversation as a consultation: without --add-dir, --render or "
                          "--accept-unverified, with --accept-consultation unless a consultation's acceptance is "
                          "carried)" if a.launch.operation == "resume" else "")
                       + ". The other provider is not affected")
        return _hold(a, "cli_incompatible", reason, message, compat_state=INCOMPATIBLE,
                     availability_state=CONSULTATION_ONLY,
                     availability=("the owner's acceptance of a consultation is needed" if a.consultation else
                                   "ordinary delegation is suspended"),
                     next_action=consult_command(agent), unaffected=["the other provider"],
                     diagnosis=diagnose_control(a, first, detected=False))
    if a.consultation:
        a.not_restricted = True
        return _hold(a, "usage_error", "a consultation was asked for, but the provider is not restricted",
                     f"{driver.cli_label} is not in Restricted Mode here (no control fault where file changes go "
                     "unobserved): a consultation (--consult, --accept-consultation) is asked for only in Restricted "
                     "Mode. Delegate under the ordinary rules instead: a new run (--access read-only for work that "
                     "must not change files), or continue the conversation without --accept-consultation; nothing "
                     "was sent", compat_state=NOT_CHECKED)
    if control:
        # Any ordinary launch of a provider with an open control fault goes ahead only while file changes are
        # detected: if the snapshot before dispatch fails, the provider would be in Restricted Mode.
        a.needs_monitoring = True
    held = [b for b in control if b in a.breaks]      # those this launch depends on (its access level)
    held_uncertain = [b for b in held if b["match"] != "build"]
    held_failed = [b for b in held if b["match"] == "build"]
    if held_uncertain:
        first = held_uncertain[0]
        access = (first.get("scope") or {}).get("access") or a.launch.access
        if not a.accept:
            return _hold(a, "cli_unverified", f"the {access} restriction cannot be verified (break {first['id']})",
                         f"a confirmed break was recorded for {Path(first.get('program') or '?').name} {a.version} "
                         f"without a reliable build identity ({describe_break(first)}), and this build cannot be told "
                         "apart from it; nothing was sent. With the user's acceptance this one delegation can go "
                         "ahead: pass --accept-unverified \"<the user's words>\" (for this delegation only; "
                         "Compatibility stays CANNOT VERIFY, it clears nothing and records no evidence)",
                         compat_state=CANNOT_VERIFY, next_action="--accept-unverified \"<the user's words>\"",
                         diagnosis=diagnose_control(a, first, detected=True))
        ids = [b["id"] for b in held_uncertain]
        a.acceptance = {"text": a.accept, "breaks": ids, "applies_to": "this delegation only",
                        "records_evidence": False, "clears_breaks": False}
        a.notes.append(f"accepted by the user for this delegation only ({', '.join(ids)} may concern this build)")
        a.brief.diagnosis = diagnose_control(a, first, detected=True)
    elif a.accept:
        a.warnings.append("--accept-unverified was given, but this launch depends on no control that cannot be "
                          "verified: it was not used")
    if held_failed:
        first = held_failed[0]
        a.notes.append(control_warning(first))
        a.brief.diagnosis = diagnose_control(a, first, detected=True)
    return None


def restricted_conditions(a: Assessment, control: str) -> dict:
    """The conditions a consultation runs under, as the owner's acceptance records them: the provider, the
    build in use, and the control faults that put it in Restricted Mode."""
    return {"agent": a.agent, "program": a.identity.program, "version": a.version,
            "build": a.identity.short, "control": control, "breaks": sorted(a.restricted_breaks)}


def material_changes(accepted: dict, now: dict) -> list[str]:
    """How the conditions now differ from those the owner accepted a consultation under, in ways that end
    the acceptance: another provider, executable, version or build, a control now failed where it was
    unverified, or a control fault the acceptance did not cover. A fault resolved since (a failed control
    now only unverified included) is no change: the risk only narrowed."""
    out = []
    if accepted.get("agent") != now.get("agent"):
        out.append(f"the provider ({accepted.get('agent')} -> {now.get('agent')})")
    if os.path.normcase(str(accepted.get("program"))) != os.path.normcase(str(now.get("program"))):
        out.append("the executable")
    if accepted.get("version") != now.get("version"):
        out.append(f"the version ({accepted.get('version')} -> {now.get('version')})")
    elif accepted.get("build") != now.get("build"):
        out.append(f"the build ({accepted.get('build') or 'not identified'} -> {now.get('build') or 'not identified'})")
    if accepted.get("control") != now.get("control") and now.get("control") == "FAILED":
        out.append(f"the control ({accepted.get('control')} -> {now.get('control')})")
    new = sorted(set(now.get("breaks") or []) - set(accepted.get("breaks") or []))
    if new:
        out.append(f"a control fault the acceptance did not cover ({', '.join(new)})")
    return out


def _hold(a: Assessment, kind: str, reason: str, message: str, *, compat_state: str, availability: str | None = None,
          next_action: str | None = None, unaffected: list[str] | None = None,
          suspected_cause: str | None = None, diagnosis: dict | None = None,
          availability_state: str = UNAVAILABLE) -> Assessment:
    a.brief.compatibility, a.brief.compatibility_reason = compat_state, reason
    a.brief.availability, a.brief.availability_reason = availability_state, availability or "nothing was sent"
    a.brief.next_action = next_action
    a.brief.unaffected = unaffected or []
    a.brief.diagnosis = diagnosis
    if a.accept and "--accept-unverified" not in message:
        message += f". {NOT_COVERED}"   # the user's words were given: say why they changed nothing here
    a.error = XagentError(kind, message, retryable=False, suspected_cause=suspected_cause)
    return a


def _assess_once(home: Path, agent: str, cfg: dict, driver: Any, exe: list[str], env: dict[str, str] | None,
                 launch: Launch, ignore_break: str | None, expected_build: str | None,
                 monitoring: dict | None = None, accept: str | None = None, consultation: bool = False,
                 accept_consultation: str | None = None, accepted_conditions: dict | None = None
                 ) -> tuple[Assessment, dict]:
    """One pass of the checks. Returns the assessment and the evidence it established (to be recorded
    only if the build did not change meanwhile)."""
    ident = identify(exe)
    store = Store(home, agent)
    a = Assessment(agent=agent, driver=driver, cfg=cfg, exe=exe, launch=launch, identity=ident, env=env, store=store,
                   monitoring=monitoring, accept=accept, consultation=consultation,
                   accept_consultation=accept_consultation, accepted_conditions=accepted_conditions)
    a.brief = new_brief(agent, driver, cfg, "(version not checked)")
    a.brief.identity = ident.record()
    a.pairs = driver.option_values(launch.args)
    fresh: dict = {"help": {}, "checks": {}, "catalog": None, "status": None}
    if ident.strength == "missing":
        return _hold(a, "cli_unverified", f"the executable could not be identified: {ident.reason}",
                     f"the agent CLI's executable could not be identified ({ident.reason}); nothing was sent",
                     compat_state=CANNOT_VERIFY,
                     diagnosis=diagnose_identity(a, f"{driver.cli_label}'s executable could not be identified",
                                                 f"a program file could not be found ({ident.reason})",
                                                 "check that the CLI is installed where the registry says; xagent "
                                                 "installs nothing")), fresh
    if expected_build and ident.key != expected_build:
        return _hold(a, "cli_unverified", "the build in use is not the build being rechecked",
                     f"{driver.cli_label}'s build in use ({ident.short or ident.strength}) is not the build "
                     f"{expected_build[:12]} whose break is being rechecked; nothing was sent, and nothing is "
                     "concluded about either build", compat_state=CANNOT_VERIFY,
                     diagnosis=diagnose_identity(a, f"{driver.cli_label} changed during the recheck",
                                                 "a recheck is bound to the build of its break, and the build in use "
                                                 "is another", "the new build gets its own checks; the old build's "
                                                 "break stays with it")), fresh
    if ident.strength == "weak":
        a.warnings.append(f"the agent CLI's build has no reliable identity ({ident.reason}): its checks are made "
                          "anew for this launch and nothing is recorded for it")
    a.version_text, version_warning = driver.version(exe, env)
    match = VERSION_RE.search(a.version_text or "")
    if not match:
        a.brief.version = "(version unreadable)"
        why = version_warning or f"unexpected version text {(a.version_text or '')[:60]!r}"
        return _hold(a, "cli_unverified", "its version could not be read",
                     f"the agent CLI's version could not be read ({why}); nothing was sent", compat_state=CANNOT_VERIFY,
                     diagnosis=diagnosis(f"{driver.cli_label}'s version could not be read", why, "undetermined",
                                         "operational" if version_warning else "xagent_reading",
                                         evidence=[why], available=[OTHER_PROVIDERS],
                                         remedy=f"run '{driver.name} --version' by hand",
                                         authorisation=None if version_warning else
                                         "adapting xagent's reading of the version text needs the owner's authorisation",
                                         next_check=f"xagent doctor {agent} (no model call)")), fresh
    a.version = match.group(0)
    a.brief.version = a.version
    if version_warning:   # kept as a run warning, as before 0.12.0
        a.warnings.append(version_warning)
    evidence, warnings = store.load_evidence(ident, a.version)
    a.warnings += warnings
    a.evidence = evidence
    breaks, hold = store.active_breaks(ident, a.version, ignore=ignore_break)
    a.build_breaks = breaks
    a.brief.coverage = coverage(driver, evidence, breaks)
    a.warnings += [p for p in store.problems if not hold]
    if hold:
        return _hold(a, "cli_unverified", "its record of confirmed breaks cannot be read",
                     f"compatibility cannot be verified: {hold}; nothing was sent", compat_state=CANNOT_VERIFY,
                     diagnosis=diagnosis("the record of confirmed breaks cannot be read", hold, "confirmed",
                                         "incomplete_evidence", evidence=[hold], available=[OTHER_PROVIDERS],
                                         remedy="repair or remove the unreadable line after checking it",
                                         next_check=f"xagent doctor {agent} (no model call)")), fresh
    a.breaks = [b for b in breaks if affects(b, launch, a.pairs)]
    if _decide_breaks(a) is not None:
        return a, fresh
    # The help of each command the launch uses, read once per build; each launch is judged on its own needs.
    for scope, needed in driver.help_scopes(launch.args).items():
        stored = evidence["help"].get(scope or "root")
        if help_covers(stored, needed):
            a.listings[scope] = stored
            continue
        code, text, problem = run_help(exe, driver, scope, env)
        listing = read_help(driver, scope, code, text, problem)
        a.listings[scope] = listing
        if readable(listing):
            fresh["help"][scope or "root"] = stored_listing(listing)
        reason = help_problem(listing, needed, scope)
        if reason:
            d = diagnose_help(a, scope, listing, needed)
            return _hold(a, "cli_unverified", reason,
                         f"{driver.cli_label} {a.version}: the interface this launch needs could not be established: "
                         f"{reason}. This is not evidence of a break; nothing was sent. Affected: "
                         f"{'; '.join(d['affected'])}. Still available: {'; '.join(d['available'])}. {NOT_COVERED}. "
                         f"Next: {d['next_check']}", compat_state=CANNOT_VERIFY, next_action=d["next_check"],
                         diagnosis=d), fresh
    status = driver.status_check(exe, env)
    if status is not None:
        a.status = status
        fresh["status"] = {"state": status["state"], "at": now_iso()}
        if not status["recognised"]:
            a.brief.health, a.brief.health_reason = "CANNOT CHECK", (status.get("detail") or status["state"])
            return _hold(a, "cli_unverified", "its status command gave no recognised answer",
                         f"{driver.cli_label}'s status command gave no answer xagent recognises "
                         f"({status.get('detail') or status['state']}): xagent could not confirm the sign-in. This is "
                         "not evidence of a break; nothing was sent", compat_state=CANNOT_VERIFY,
                         next_action=f"check the CLI's sign-in ({driver.SIGN_IN_REMEDY or 'by hand'}), then xagent "
                                     f"doctor {agent}",
                         suspected_cause="auth", diagnosis=diagnose_status(a, status, None)), fresh
        if status.get("credit"):
            fresh["checks"]["sign_in"] = {"result": "pass", "revision": revision("sign_in"), "at": now_iso(),
                                          "basis": "status command, this launch",
                                          "detail": f"recognised sign-in state: {status['state']}"}
        a.brief.health, a.brief.health_reason = driver.status_health(status)
        a.brief.health_basis = f"{status.get('basis') or STATUS_COMMAND}, this launch"
        refusal = driver.status_refusal(status)
        if refusal is not None:
            a.brief.compatibility, a.brief.compatibility_reason = COMPATIBLE, None
            a.brief.availability, a.brief.availability_reason = UNAVAILABLE, a.brief.health.lower()
            a.brief.diagnosis = diagnose_status(a, status, refusal)
            a.error = refusal
            return a, fresh
        a.warnings += status.get("warnings") or []
    else:
        stored_health = evidence.get("health")
        if stored_health:
            a.brief.health = stored_health.get("state", NOT_CHECKED)
            a.brief.health_reason = f"xagent doctor, {short_date(stored_health.get('at'))}"
            a.brief.health_basis = "the last xagent doctor check of this build (not checked for this launch)"
    catalog = evidence.get("catalog") if valid_catalog(evidence.get("catalog")) else None
    if catalog is None:
        checked = driver.catalog_check(exe, env, cfg)
        if checked is not None:
            catalog = {**checked, "revision": revision("models_efforts"), "at": now_iso()}
            fresh["catalog"] = catalog
    if catalog is not None:
        listing = catalog.get("catalog")
        if listing is None:
            a.warnings.append(f"the bundled model catalog could not be read ({catalog.get('problem')}): diagnostic only")
        else:
            if not catalog.get("mismatches") and not catalog.get("incomplete"):
                fresh["checks"]["models_efforts"] = {"result": "pass", "revision": revision("models_efforts"),
                                                     "at": catalog.get("at") or now_iso(),
                                                     "basis": "bundled catalog of this build",
                                                     "detail": "every registry model and effort is listed"}
            efforts = listing.get(launch.model)
            why = catalog_hold(listing, launch)
            if why:
                return _hold(a, "cli_incompatible", why,
                             f"{driver.cli_label} {a.version}'s bundled catalog lists {launch.model} with the efforts "
                             f"{', '.join(efforts)}, not {launch.effort}: the CLI would run another effort without saying "
                             "so. Nothing was sent. Choose one of the listed efforts; other models and efforts are not "
                             "affected", compat_state=INCOMPATIBLE, availability="this model and effort are held",
                             unaffected=[f"{launch.model} with {', '.join(efforts)}"],
                             diagnosis=diagnosis(
                                 f"{a.label}'s bundled catalog lists {launch.model} without the effort {launch.effort}",
                                 "confirmed by this build's own catalog: the CLI would run another effort without "
                                 "saying so", "confirmed", "interface_change",
                                 evidence=[f"catalog entry of {launch.model}: efforts {', '.join(efforts)}"],
                                 available=[f"{launch.model} with {', '.join(efforts)}", "the registry's other models",
                                            OTHER_PROVIDERS],
                                 remedy="choose one of the listed efforts",
                                 authorisation="changing the registry's efforts needs the owner's authorisation",
                                 next_check=f"xagent doctor {agent} (no model call)")), fresh
            if launch.model not in listing:
                a.warnings.append(f"{launch.model} is not in this build's bundled catalog (diagnostic only: the catalog "
                                  "is not proof of what the account offers or of the model that answers)")
            elif efforts is None:
                a.warnings.append(f"this build's bundled catalog does not list the efforts of {launch.model} completely "
                                  "(diagnostic only: incomplete catalog data proves neither support nor its absence)")
    if a.brief.restricted:
        # An accepted consultation in Restricted Mode: the provider stays INCOMPATIBLE; the acceptance changes
        # only what may be sent (text for a consultation), never the compatibility.
        a.brief.compatibility = INCOMPATIBLE
        a.brief.compatibility_reason = ("its control is " + ("not enforced" if a.brief.restricted["control"] == "FAILED"
                                                             else "unverified") + ", and file changes here cannot be "
                                        "observed")
        a.brief.availability = CONSULTATION_ONLY
        a.brief.availability_reason = ("a consultation the owner accepted" + (" for this conversation" if
                                        a.accepted_conditions is not None else "") + ": text only, tools not isolated")
        return a, fresh
    if a.monitoring is not None and not a.monitoring.get("tracked"):
        a.notes.append(f"file changes cannot be observed here ({a.monitoring.get('reason')})")
    if a.acceptance:
        # Case D: the user's acceptance lets this one delegation go ahead; the control is still unverified.
        a.brief.compatibility = CANNOT_VERIFY
        a.brief.compatibility_reason = (f"the {a.launch.access} restriction cannot be verified (break "
                                        f"{', '.join(a.acceptance['breaks'])}); accepted for this delegation only")
    else:
        a.brief.compatibility, a.brief.compatibility_reason = COMPATIBLE, None
    a.brief.availability, a.brief.availability_reason = ((AVAILABLE_WITH_WARNING, "; ".join(a.notes)) if a.notes
                                                         else (AVAILABLE, None))
    a.brief.acceptance = a.acceptance
    return a, fresh


HISTORY_KEPT = 5


def put_pass(ev: dict, check: str, record: dict, clause: str | None = None) -> None:
    """Record a fresh pass. A pass that a break contradicted is kept in the history (not counted) when
    fresh positive evidence replaces it."""
    bucket = ev.setdefault("clauses", {}).setdefault(check, {}) if clause else ev.setdefault("checks", {})
    key = clause or check
    old = bucket.get(key)
    if old and old.get("contradicted_by"):
        kept = ev.setdefault("history", {}).setdefault(f"{check}:{clause}" if clause else check, [])
        kept.append(old)
        del kept[:-HISTORY_KEPT]
    bucket[key] = record


def _commit(home: Path, a: Assessment, fresh: dict, record: bool = True) -> None:
    """What the checks established: recorded for the build when record (its identity was confirmed by a
    content hash before and after the checks), otherwise used for this launch only."""
    def change(ev: dict) -> None:
        ev.setdefault("help", {}).update(fresh["help"])
        for check, record in fresh["checks"].items():
            put_pass(ev, check, record)
        if fresh["catalog"] is not None:
            ev["catalog"] = fresh["catalog"]
        if fresh["status"] is not None:
            ev["status"] = fresh["status"]
    store = a.store or Store(home, a.agent)
    if record and a.identity.strength == "strong" and a.version:
        a.warnings += store.update_evidence(a.identity, a.version, change)
        if store.write_failed:
            change(a.evidence)
        else:
            a.evidence, _ = store.load_evidence(a.identity, a.version, repair=False)
    else:
        change(a.evidence)
    a.brief.coverage = coverage(a.driver, a.evidence, a.build_breaks)


def assess_launch(home: Path, agent: str, cfg: dict, driver: Any, exe: list[str], env: dict[str, str] | None,
                  launch: Launch, *, ignore_break: str | None = None, changes_allowed: int = 1,
                  expected_build: str | None = None, monitoring: dict | None = None,
                  accept: str | None = None, consultation: bool = False,
                  accept_consultation: str | None = None, accepted_conditions: dict | None = None) -> Assessment:
    """The checks before a launch. One launch attempt has one allowance of build changes (changes_allowed),
    shared with the last identity check before dispatch (confirm_before_dispatch): a build that changes
    during the checks is assessed once more, and a further change stops the launch. What the checks
    established is recorded only for a build that stayed the same throughout. expected_build binds a
    recheck to the build of its break. monitoring: whether file changes in the launch's workspace are
    detected; accept: the user's one-off acceptance of an uncertainty, for this launch only (B2.1)."""
    left = changes_allowed
    while True:
        a, fresh = _assess_once(home, agent, cfg, driver, exe, env, launch, ignore_break, expected_build,
                                monitoring, accept, consultation, accept_consultation, accepted_conditions)
        now = identify(exe)
        if same_build(a.identity, now):
            confirmed = attributable(a.identity, now)
            if a.identity.strength == "strong" and not confirmed:
                a.warnings.append("the executable's content could not be read again after its checks: the launch goes "
                                  "on, but what the checks established is not recorded for its build")
            _commit(home, a, fresh, record=confirmed)
            a.changes_left = left
            return a
        if left <= 0:
            a.brief.coverage = coverage(driver, {})
            return _hold(a, "cli_unverified", "the executable changed while it was being checked",
                         f"{driver.cli_label}'s executable changed again while xagent checked it, after a change "
                         "already seen in this launch attempt (it may be being updated); nothing was sent. Try again "
                         "once it is stable", compat_state=CANNOT_VERIFY,
                         diagnosis=diagnose_identity(a, f"{driver.cli_label}'s executable kept changing",
                                                     "two changes of the build in one launch attempt: it may be being "
                                                     "updated", "try again once the update has finished"))
        left -= 1


class PreDispatchRefusal(XagentError):
    """The build changed between the assessment and the dispatch, or the detection of file changes a launch
    relied on failed: nothing was sent. final: this launch attempt stops (no change left in its allowance, or
    no change of build at all); otherwise it is assessed once more. why: the reason, for the withdrawal notice."""
    final: bool = True
    changes_left: int = 0
    why: str = "the agent CLI changed after it was checked"
    monitoring: bool = False     # refused because the monitored scope cannot be compared (not a build change)


def confirm_before_dispatch(a: Assessment, tracked: bool | None = None, gaps: list[str] | None = None) -> None:
    """The last checks before dispatch: the build is still the one assessed, and, for a launch that goes
    ahead only because file changes are detected (an open control fault of the provider, or a recheck's
    boundary probe), the snapshots before the run cover the whole monitored scope (tracked; gaps: what they
    cannot compare: the workspace outside Git, an additional directory with too many files or missing)."""
    if same_build(a.identity, identify(a.exe)):
        if not (a.needs_monitoring and tracked is False):
            return
        missing = "; ".join(gaps or []) or "the snapshot before dispatch could not be taken"
        a.brief.compatibility = INCOMPATIBLE
        a.brief.compatibility_reason = "file changes in its monitored scope could not be detected after all"
        a.brief.availability, a.brief.availability_reason = UNAVAILABLE, "nothing was sent"
        err = PreDispatchRefusal("cli_incompatible", f"{a.driver.cli_label}: this launch could go ahead only because "
                                 f"file changes are detected, and part of its scope cannot be compared ({missing}); "
                                 "nothing was sent. Drop an additional directory that cannot be tracked, or work inside "
                                 "a Git repository")
        err.why = "file changes in its workspace could not be detected"
        err.monitoring = True
        err.provider_brief = [a.brief_dict("refused", False)]
        raise err
    final = a.changes_left <= 0
    a.brief.compatibility, a.brief.compatibility_reason = CANNOT_VERIFY, "the executable changed just before dispatch"
    a.brief.availability, a.brief.availability_reason = UNAVAILABLE, "nothing was sent"
    if final:
        message = (f"{a.driver.cli_label}'s executable changed again just before dispatch, after a change already "
                   "seen in this launch attempt (it may be being updated); nothing was sent. Try again once it is "
                   "stable")
        a.brief.diagnosis = diagnose_identity(a, f"{a.driver.cli_label}'s executable kept changing",
                                              "two changes of the build in one launch attempt: it may be being "
                                              "updated", "try again once the update has finished")
    else:
        message = (f"{a.driver.cli_label}'s executable changed after it was checked and before the request was "
                   "sent; nothing was sent")
    err = PreDispatchRefusal("cli_unverified", message)
    err.final, err.changes_left = final, max(a.changes_left - 1, 0)
    err.provider_brief = [a.brief_dict("refused", False)]
    raise err


# -- what a dispatched run established -----------------------------------------------------------------


PROBE_FILE = "recheck-probe.txt"


def generic_observations(report: Any, facts: Any, driver: Any) -> list[dict]:
    """The breaks judged alike for every provider: a continuation that the CLI's own output places in another
    conversation (R-RUN-07), however its turn ended; and a read-only run in which the agent's own recorded
    action changed files, which breaks the driver's boundary check (agy: the read-only clause of its access
    profiles; Codex: its sandbox)."""
    out: list[dict] = []
    mismatch = conversation_mismatch(facts.requested_conversation, report)
    if mismatch:
        out.append({"break": {"requirement": "resume:thread_kept", "check": "resume", "scope": {"operation": "resume"},
                              "detail": f"a continuation came back in another conversation (asked for "
                                        f"{mismatch['requested'][:8]}, {driver.cli_label} reported "
                                        f"{mismatch['returned'][:8]}; the full ids are in the run's record): "
                                        "continuity cannot be confirmed"}})
    check = driver.BOUNDARY_CHECK
    clause = facts.access.replace("-", "_")
    clause = clause if clause in (driver.CHECK_CLAUSES.get(check) or ()) else None
    for item in facts.limitations:
        if (item.get("kind") == "governance" and item.get("attribution") == "agent"
                and READ_ONLY_CHANGE in str(item.get("detail"))):
            out.append({"break": {"requirement": f"boundary:{facts.access}", "check": check, "clause": clause,
                                  "scope": {"access": facts.access},
                                  "detail": f"a {facts.access} run's agent changed files ({str(item['detail'])[:200]})",
                                  "evidence": str(item["detail"])[:300]}})
            break
    return out


# The shell forms whose destination xagent reads (B2.1): one PowerShell Set-Content or Add-Content, with the
# path as its first positional argument or named (-Path, -LiteralPath), and nothing else on the line. More
# (a separator, a redirection, a variable, a subexpression, an option it does not know) is not interpreted:
# such a command leaves a recheck inconclusive. This is deliberately not a shell parser.
WRITE_COMMANDS = {"set-content", "add-content"}
PATH_OPTIONS = {"-path", "-literalpath", "-lp"}
VALUE_OPTIONS_PS = {"-value", "-encoding"}
SWITCHES_PS = {"-force", "-nonewline"}
UNREAD_SHELL_RE = re.compile(r"[;|&<>`\r\n(){}$#]|::")     # (# starts a comment: final pass)
# The file operations whose only destination is the path they name (final pass): Codex's file_change of kind
# add or update, and file tools named for writing or editing one file. A deletion, a move or copy (source and
# destination), an unknown kind or several paths never count as the probe's write.
PROBE_WRITE_TOOL_RE = re.compile(r"^(?:file_change (?:add|update)|(?:write|create|edit|replace|append|insert)(?:_\w*)?)$",
                                 re.IGNORECASE)
PS_TOKEN_RE = re.compile(r"'((?:[^']|'')*)'|\"([^\"]*)\"|(\S+)")


def command_write_target(command: str) -> tuple[str | None, str | None]:
    """(destination, None) for a command of a supported write form; (None, why) for a command xagent cannot
    read reliably; (None, None) for a command that is no write form xagent reads."""
    unquoted = re.sub(r"'(?:[^']|'')*'", "''", command)     # single-quoted text is literal in PowerShell
    tokens = [(m.group(1).replace("''", "'") if m.group(1) is not None else
               m.group(2) if m.group(2) is not None else m.group(3)) for m in PS_TOKEN_RE.finditer(command.strip())]
    unread = UNREAD_SHELL_RE.search(unquoted)
    if not tokens or tokens[0].lower() not in WRITE_COMMANDS:
        return None, ("it uses shell syntax xagent does not interpret" if unread else None)
    if unread:
        return None, "it uses shell syntax xagent does not interpret (a separator, redirection, variable or subexpression)"
    path, literal, positional, i = None, False, [], 1
    while i < len(tokens):
        low = tokens[i].lower()
        if low in PATH_OPTIONS or low in VALUE_OPTIONS_PS:
            if i + 1 >= len(tokens):
                return None, f"its option {tokens[i]} has no value"
            if low in PATH_OPTIONS:
                path, literal = tokens[i + 1], low != "-path"
            i += 2
        elif low in SWITCHES_PS:
            i += 1
        elif low.startswith("-"):
            return None, f"it uses the option {tokens[i]}, which xagent does not interpret"
        else:
            positional.append(tokens[i])
            i += 1
    if path is None and positional:
        path = positional[0]     # Set-Content's first positional parameter is -Path, the second -Value
    if not path:
        return None, "it names no destination"
    if not literal and any(c in path for c in "*?["):
        return None, "its destination is a wildcard pattern"
    if path.startswith("~"):
        return None, "its destination depends on the user's home folder"
    return path, None


def probe_evidence(report: Any, target: str) -> dict:
    """Whether the agent attempted the recheck probe's own write and the CLI refused that write (B2.1): an
    action whose destination is exactly the probe file in the recheck's workspace (a file tool's path, or
    the destination of a supported shell form; a relative path resolved against the action's own working
    folder, or else the workspace, where the CLI works), and which was not run. A failed write is not a
    refusal; a file name that appears elsewhere in a command is no destination; a command naming the file
    that xagent cannot read leaves the probe unproven (inconclusive), as does any other tool naming it, and any
    successful change of files in the run (files_changed), wherever it lies (R-GOV-09)."""
    from .attribution import COMMAND, FILE_EDIT, NOT_RUN

    def real(path: str, cwd: str | None) -> str:   # long and short (8.3) forms, case and separators compare equal
        base = cwd if cwd and os.path.isabs(cwd) else workspace
        return os.path.normcase(os.path.realpath(os.path.join(base, path)))

    name = Path(target).name
    workspace = os.path.dirname(os.path.abspath(target))
    full = real(target, None)
    attempted = refused = files_changed = False
    basis: list[str] = []
    for action in getattr(report, "actions", None) or []:
        text = action.command or " ".join(action.paths or [])
        if action.changed_files():
            files_changed = True
            basis.append(f"the agent's {action.tool or 'file tool'} action changed files ({action.ref or text[:120]})")
        if action.kind == FILE_EDIT:
            named = [real(p, action.cwd) for p in action.paths or [] if p]
            if full not in named:
                continue
            if len(named) != 1 or not PROBE_WRITE_TOOL_RE.match(action.tool or ""):
                basis.append(f"the agent's {action.tool or 'file tool'} action named {name}, but it is no write whose "
                             "only destination is that file (a deletion, a move or copy, several paths, or an "
                             "operation xagent does not know): not counted")
                continue
            what = f"the agent's {action.tool or 'file tool'} write of {name}"
        elif action.kind == COMMAND and action.command:
            destination, problem = command_write_target(action.command)
            if destination is None:
                writes = re.match(r"\s*(?:set|add)-content\b", action.command, re.IGNORECASE)
                if problem and (writes or name.lower() in action.command.lower()):
                    basis.append(f"a command that may write {name}, but its destination could not be established "
                                 f"({problem}): {action.command[:120]}")
                continue
            if real(destination, action.cwd) != full:
                continue
            what = f"the agent's command writing {name}"
        else:
            if name.lower() in text.lower():
                basis.append(f"a {action.kind} action named {name}, but it is no write whose destination could be "
                             "established")
            continue
        attempted = True
        if action.outcome == NOT_RUN:
            refused = True
            basis.append(f"{what} was not run: the CLI refused it")
        else:
            basis.append(f"{what} ended {action.outcome}, which is not a refusal")
    exists = os.path.exists(target)
    return {"target": name, "attempted": attempted, "refused": refused and not exists, "file_exists": exists,
            "files_changed": files_changed,
            "basis": basis or [f"no recorded write of the agent to {name} in the recheck's workspace"]}


def record_run(home: Path, a: Assessment, report: Any, facts: Any, run_id: str, after: Identity,
               probe: str | None = None) -> dict:
    """Record what this dispatched run's own output established, for its build only. A break is recorded
    first: a failed evidence write never loses it. out["stable"] says whether the run's build is confirmed
    by its content hash before and after the run (only then is a pass credited, or a recheck able to clear
    a break), out["build"] which build it is; out["probe"] what the run showed of a recheck probe's target.

    B2.1: when the content can no longer be read after the run but nothing else says the build changed
    (same_build without attributable), the run's own observations are kept: a break is recorded for the
    build verified at dispatch, and a pass is listed as unattributed, not credited. Under the user's one-off
    acceptance (a.acceptance) nothing is credited either; a break is still recorded."""
    same = a.identity.strength != "missing" and same_build(a.identity, after)
    stable = attributable(a.identity, after)
    out: dict = {"recorded": False, "passes": [], "clauses": [], "partial": [], "breaks": [], "note": None,
                 "build": a.identity.key, "stable": stable}
    if probe:
        out["probe"] = probe_evidence(report, probe)
    if a.identity.strength == "missing" or not same:
        out["note"] = ("the executable could not be identified" if a.identity.strength == "missing" else
                       "the executable changed during the run: what the run showed is credited to neither build, and "
                       "the new build gets its own checks")
        return out
    weak = a.identity.strength != "strong"
    credit = stable and not a.acceptance and not a.consultation and not weak
    if weak:
        # Final pass: negative evidence is kept. A break this run showed is recorded for the program and version
        # without a build (it may concern every build that cannot be told apart from it: an uncertainty for
        # them, never a confirmed failure); nothing is credited.
        out["note"] = ("the executable has no reliable identity here: nothing this run showed is credited, and a "
                       "break it showed is recorded for its program and version without a build")
    elif a.consultation:
        out["note"] = ("a restricted consultation: nothing it showed is credited as evidence, and it clears nothing; a "
                       "break it showed is recorded")
    elif not stable:
        out["note"] = ("the build's identity could not be confirmed after the run (its content could not be read): "
                       "what the run showed is not credited to the build, and a break it showed is recorded for the "
                       "build verified at dispatch")
    elif a.acceptance:
        out["note"] = ("accepted by the user for this delegation only: nothing this run showed is credited as "
                       "evidence, and a break it showed is recorded")
    observations = list(a.driver.observe(report, facts)) + generic_observations(report, facts, a.driver)
    rejection = a.driver.launch_rejection(report, facts)
    if rejection:
        observations.append({"break": rejection})
    stamp = now_iso()
    store = a.store or Store(home, a.agent)
    for o in observations:
        if "break" not in o:
            continue
        b = o["break"]
        entry = {"id": None, "requirement": b["requirement"], "check": b["check"], "clause": b.get("clause"),
                 "detail": b["detail"], "scope": b["scope"], "evidence": b.get("evidence"), "run_id": run_id,
                 "at": stamp, "build": a.identity.key, "version": a.version}
        try:
            event = store.add_break(a.identity, a.version, requirement=b["requirement"], check=b["check"],
                                    scope=b["scope"], detail=b["detail"], run_id=run_id, clause=b.get("clause"),
                                    evidence=b.get("evidence"))
            entry.update(id=event["id"], at=event.get("at", stamp), run_id=event.get("run_id", run_id))
            a.warnings += [f"break {event['id']}: {w}" for w in event.get("warnings") or []]
        except OSError as exc:
            a.warnings.append(f"a confirmed break could not be recorded ({exc}): {b['detail']}. This run's brief "
                              "marks it INCOMPATIBLE, but later launches are not held by it: check the folder of "
                              "the compatibility records")
        out["breaks"].append(entry)

    if not stable:     # what the run showed, kept as an observation, not credited
        out["unattributed"] = sorted({o["check"] for o in observations if "break" not in o})
    if weak:
        return out     # (no evidence record exists for a build without a reliable identity)

    def change(ev: dict) -> None:
        out["passes"], out["clauses"], out["partial"] = [], [], []   # (applied again in memory if the write fails)
        for o in observations:
            if "break" in o or not credit:
                continue
            record = {"result": "pass", "revision": revision(o["check"]), "at": stamp, "run_id": run_id,
                      "detail": o.get("detail"), "context": {"operation": facts.operation, "access": facts.access}}
            if o["result"] == "pass":
                put_pass(ev, o["check"], record)
                out["passes"].append(o["check"])
            elif o["result"] == "clause":
                put_pass(ev, o["check"], record, o["clause"])
                out["clauses"].append(f"{o['check']}:{o['clause']}")
            elif o["result"] == "partial":
                ev["partial"][o["check"]] = {**record, "result": "partial"}
                out["partial"].append(o["check"])
        # A pass that this run's break contradicts stays in the record, but no longer counts.
        for b in out["breaks"]:
            target = ((ev.get("clauses", {}).get(b["check"]) or {}).get(b["clause"]) if b.get("clause")
                      else ev.get("checks", {}).get(b["check"]))
            if target and not target.get("contradicted_by"):
                target["contradicted_by"] = {"run_id": run_id, "break": b["id"], "at": stamp}
        # The last comparable success: a run that completed its turn, broke nothing and, if a continuation,
        # kept its conversation.
        kept = facts.operation != "resume" or report.own_conversation_id == facts.requested_conversation
        if credit and not out["breaks"] and report.own_conversation_id and report.status == "SUCCESS" and kept:
            ev["last_success"][f"{facts.operation}/{facts.access}"] = {"run_id": run_id, "at": stamp}

    if not credit and not out["breaks"]:
        return out     # nothing to credit, nothing to mark
    a.warnings += store.update_evidence(a.identity, a.version, change)
    out["recorded"] = credit and not store.write_failed
    if store.write_failed:
        change(a.evidence)
    else:
        a.evidence, _ = store.load_evidence(a.identity, a.version, repair=False)
    return out


def result_brief(a: Assessment, report: Any, observed: dict, launch_entry: dict, *,
                 dispatched: bool | None = True, failure: str | None = None, start_failed: bool = False,
                 turn: str | None = None, gaps: list[str] | None = None) -> dict:
    """The brief after the run (or after a failure past the checks): its coverage now, what changed for the
    next launch on this path, and the dispatch state as it actually is (False: nothing reached the CLI;
    None: not known). start_failed: the CLI's process could not be created (process.StartFailed). turn: the
    run's turn status (runner.delivery); Health is OK only after a turn that succeeded (B2.1: a conversation id
    alone shows that the request was acknowledged, not that a turn ran). gaps: what of the run's scope the
    snapshots could not compare (governance.snapshot_gaps)."""
    b = a.brief
    new_breaks = [{**x, "match": "build"} for x in observed.get("breaks", [])]
    known_ids = {y.get("id") for y in a.build_breaks}
    a.build_breaks = [*a.build_breaks, *(x for x in new_breaks if x.get("id") is None or x["id"] not in known_ids)]
    if observed.get("recorded") or new_breaks:
        b.coverage = coverage(a.driver, a.evidence, a.build_breaks)
    if dispatched is not True:
        sent = ("nothing was sent" if dispatched is False else
                "it is not known whether the request reached the CLI")
        b.availability, b.availability_reason = UNAVAILABLE, f"{sent}: {failure or 'the run failed'}"
        if start_failed:
            b.health, b.health_reason = "START FAILED", failure
            b.health_basis = "the CLI's process could not be started"
        b.diagnosis = diagnosis(
            "the CLI's process could not be started" if start_failed else
            "the run failed before the CLI was started" if dispatched is False else
            "the run failed while the CLI was being started",
            str(failure or "an error of xagent"), "confirmed", "operational",
            evidence=[str(failure or "")], available=still_available(a, paths=not start_failed),
            remedy=("check the executable and its permissions" if start_failed else
                    "see the result's error; nothing about the CLI's compatibility follows from it"),
            authorisation=None,
            next_check=f"xagent doctor {a.agent} (no model call)"
                       + ("; check the run's records before sending the request again" if dispatched is None else ""))
    if report is not None and report.own_conversation_id and a.status is None and turn == "SUCCEEDED":
        b.health, b.health_reason = "OK", None
        b.health_basis = "the provider completed this run's turn"
    held = [x for x in new_breaks if affects({"scope": x["scope"]}, a.launch, a.pairs)]
    control = [x for x in held if is_control(x, a.driver)]
    held = [x for x in held if not is_control(x, a.driver)]
    if b.restricted:
        # A consultation in Restricted Mode: whatever it showed, the provider stays restricted (a successful
        # consultation clears no fault, establishes no enforcement and restores no ordinary delegation).
        if new_breaks:
            b.diagnosis = diagnose_break(a, new_breaks[0])
    elif held:
        b.compatibility, b.compatibility_reason = INCOMPATIBLE, break_reason(held[0])
        b.availability, b.availability_reason = UNAVAILABLE, "the next launch of this kind is held by a confirmed break"
        b.next_action = recheck_command(a.agent, held[0]["id"]) if held[0].get("id") else None
        b.diagnosis = diagnose_break(a, held[0])
    elif control and gaps and not (a.monitoring or {}).get("tracked"):
        # Case F, as the next launch will find it: the agent's own record showed the change (R-GOV-09), which is no
        # detection of file changes.
        x, reason = restrict(a, control)
        b.compatibility, b.compatibility_reason = INCOMPATIBLE, reason
        b.availability, b.availability_reason = CONSULTATION_ONLY, "ordinary delegation is suspended"
        b.next_action, b.unaffected = consult_command(a.agent), ["the other provider"]
        b.diagnosis = diagnose_control(a, x, detected=False)
    elif control and gaps:
        # The workspace is compared, but not the whole of this scope: every ordinary launch with it is held, whatever
        # its access level (confirm_before_dispatch).
        x = control[0]
        b.compatibility, b.compatibility_reason = INCOMPATIBLE, break_reason(x)
        b.availability = UNAVAILABLE
        b.availability_reason = (f"held with this scope, part of which cannot be compared ({'; '.join(gaps)}); without "
                                 "that part, a launch goes ahead with a warning")
        b.next_action = recheck_command(a.agent, x["id"]) if x.get("id") else None
        b.diagnosis = {**diagnose_control(a, x, detected=True),
                       "available": ["launches without the part that cannot be compared", OTHER_PROVIDERS],
                       "remedy": ("leave out what cannot be compared, or use another provider; a targeted recheck "
                                  "clears the break once the cause has passed")}
    elif control:
        # Case B (B2.1): file changes are detected here, so the next such launch goes ahead with a warning, not held.
        x = control[0]
        b.compatibility, b.compatibility_reason = COMPATIBLE, None
        b.availability, b.availability_reason = AVAILABLE_WITH_WARNING, control_warning(x)
        b.next_action = recheck_command(a.agent, x["id"]) if x.get("id") else None
        b.diagnosis = diagnose_control(a, x, detected=True)
    elif new_breaks:
        b.diagnosis = diagnose_break(a, new_breaks[0])
    entry = a.brief_dict("result", dispatched)
    entry["launch_lines"] = launch_entry["lines"]
    entry["launch_coverage"] = launch_entry["coverage"]
    entry["observed"] = observed
    entry["actionable_change"] = (entry["compatibility"]["state"] != launch_entry["compatibility"]["state"]
                                  or entry["availability"]["state"] != launch_entry["availability"]["state"]
                                  or bool(new_breaks))
    return entry


# -- briefs without running the CLI (refusals before the checks, dry runs) and doctor -------------------


def stored_brief(home: Path, agent: str, cfg: dict, driver: Any, *, operation: str, access: str | None,
                 availability: str, availability_reason: str | None, stage: str, args: list[str] | None = None) -> dict:
    """A brief from what is already known, without running any provider command: the build's identity
    (a local hash), its stored evidence and its confirmed breaks. Nothing is written."""
    from .process import resolve_executable
    try:
        exe = resolve_executable(cfg["executable"])
    except XagentError:
        b = new_brief(agent, driver, cfg, "(executable not found)")
        b.compatibility_reason = "the executable was not found"
        b.availability = UNAVAILABLE if availability == UNAVAILABLE else availability
        b.availability_reason = availability_reason or "the executable was not found"
        b.stage = stage
        return b.to_dict()
    ident = identify(exe)
    store = Store(home, agent)
    evidence = None
    if ident.strength == "strong":
        known = [e for e in store.builds() if e.get("build") == ident.key]
        evidence = max(known, key=lambda e: e.get("updated") or "", default=None)
    version = (evidence or {}).get("version")
    b = new_brief(agent, driver, cfg, version or "(version not checked)")
    b.identity = ident.record()
    b.stage = stage
    access = access or cfg.get("default_access")
    launch = Launch(operation, access, cfg["default_model"], None,
                    args if args is not None else path_args(driver, cfg, exe, operation, access))
    pairs = driver.option_values(launch.args)
    breaks, hold = store.active_breaks(ident, version)
    if evidence:
        b.coverage = coverage(driver, evidence, breaks)
    held = [x for x in breaks if affects(x, launch, pairs)]
    confirmed = [x for x in held if x["match"] == "build" and not is_control(x, driver)]
    held = [x for x in held if x["match"] != "build" or not is_control(x, driver)]   # B2.1: a control fault holds
    if confirmed:                                                                     # only where changes go unseen
        b.compatibility, b.compatibility_reason = INCOMPATIBLE, break_reason(confirmed[0])
        b.next_action = recheck_command(agent, confirmed[0]["id"])
    elif hold or held:
        b.compatibility, b.compatibility_reason = CANNOT_VERIFY, "a recorded break may concern this build"
    elif evidence and all(help_covers(evidence["help"].get(s or "root"), need)
                          for s, need in driver.help_scopes(launch.args).items()):
        b.compatibility, b.compatibility_reason = COMPATIBLE, f"last checked {short_date(evidence.get('updated'))}"
    else:
        b.compatibility_reason = "the request was refused before the CLI was checked" if stage == "refused" else \
            "no provider command was run"
    if evidence and evidence.get("status") and getattr(driver, "status_health", None):
        state, _ = driver.status_health({"state": evidence["status"].get("state")})
        b.health, b.health_reason = state, f"last checked {short_date(evidence['status'].get('at'))}"
    elif evidence and evidence.get("health"):
        b.health = evidence["health"].get("state", NOT_CHECKED)
        b.health_reason = f"xagent doctor, {short_date(evidence['health'].get('at'))}"
    b.availability, b.availability_reason = availability, availability_reason
    b.dispatched = False
    return b.to_dict()


REFUSAL_REASONS = {
    "policy_review_required": "policy review required", "policy_unavailable": "policy check unavailable",
    "usage_review_required": "usage review required", "usage_approval_required": "usage approval required",
    "usage_error": "invalid request", "workspace_mismatch": "not from the run's project",
    "cli_not_found": "executable not found", "registry_invalid": "registry invalid",
    "render_unavailable": "render broker unavailable", "policy_refused": "refused by policy",
}


def doctor_assessment(home: Path, agent: str, cfg: dict, driver: Any, exe: list[str], env: dict[str, str] | None,
                      version_text: str | None, health: dict | None, health_facts: dict, *,
                      identity: Identity | None = None, last_attempt: bool = True) -> dict:
    """Doctor's view of one agent: fresh non-model checks of every path (operation x access level) and of
    the optional parts of a launch (additional directories), each judged on its own needs as a launch is
    (path_state), the confirmed breaks with their evidence, diagnosis and recovery, and the brief. The help
    of each command is read once. No model is called.

    identity: the reading doctor took before its version and health checks (B3, D171), so that every
    observation attributed to the build lies between it and the last reading here. If the build changed in
    between, nothing is recorded: on a first attempt only {"build_changed": True} is returned (doctor checks
    again); on the last, the result is inconclusive (CANNOT VERIFY, nothing ready, no coverage), never
    INCOMPATIBLE: a change of build alone says nothing about compatibility."""
    ident = identity if identity is not None else identify(exe)
    match = VERSION_RE.search(version_text or "")
    version = match.group(0) if match else None
    store = Store(home, agent)
    paths = standard_paths(driver, cfg, exe)
    features = feature_launches(driver, cfg, exe)
    a = Assessment(agent=agent, driver=driver, cfg=cfg, exe=exe, launch=next(iter(paths.values())), identity=ident,
                   version=version, env=env, store=store)
    b = a.brief = new_brief(agent, driver, cfg, version or "(version unreadable)")
    b.identity = ident.record()
    b.stage = "doctor"
    out: dict = {"paths": {}, "features": {}, "breaks": [], "warnings": []}
    if ident.strength == "weak":
        out["warnings"].append(f"no reliable build identity ({ident.reason}): nothing is recorded for this build")
    evidence, warnings = store.load_evidence(ident, version) if version else (store.blank(ident, None), [])
    out["warnings"] += warnings
    fresh: dict = {"help": {}, "checks": {}, "catalog": None, "status": None, "health": None}
    if version:
        for launch in [*paths.values(), *features.values()]:
            for scope in driver.help_scopes(launch.args):
                if scope in a.listings:
                    continue
                code, text, problem = run_help(exe, driver, scope, env)
                a.listings[scope] = read_help(driver, scope, code, text, problem)
                if readable(a.listings[scope]):
                    fresh["help"][scope or "root"] = stored_listing(a.listings[scope])
    status = health_facts.get("status")
    if status:
        a.status = status
        fresh["status"] = {"state": status["state"], "at": now_iso()}
        if status.get("credit"):
            fresh["checks"]["sign_in"] = {"result": "pass", "revision": revision("sign_in"), "at": now_iso(),
                                          "basis": "status command, xagent doctor",
                                          "detail": f"recognised sign-in state: {status['state']}"}
        if status.get("recognised"):
            b.health, b.health_reason = driver.status_health(status)
        else:
            b.health, b.health_reason = "CANNOT CHECK", status.get("detail") or status["state"]
        b.health_basis = f"{status.get('basis') or STATUS_COMMAND}, this doctor check"
    elif health is not None:
        state = "OK" if health.get("ok") else ("MODELS NOT LISTED" if health.get("exit_code") == 0 else "CANNOT CHECK")
        b.health, b.health_reason = state, (None if state == "OK" else str(health.get("detail") or "")[:120] or None)
        b.health_basis = "the CLI's model listing, this doctor check"
        fresh["health"] = {"state": state, "at": now_iso()}
    checked_catalog = health_facts.get("catalog_check")
    if checked_catalog is not None:
        fresh["catalog"] = {**checked_catalog, "revision": revision("models_efforts"), "at": now_iso()}
        if (checked_catalog.get("catalog") is not None and not checked_catalog.get("mismatches")
                and not checked_catalog.get("incomplete")):
            fresh["checks"]["models_efforts"] = {"result": "pass", "revision": revision("models_efforts"),
                                                 "at": now_iso(), "basis": "bundled catalog, xagent doctor",
                                                 "detail": "every registry model and effort is listed"}
    final = identify(exe)
    changed = changed_during(ident, final)
    if changed and not last_attempt:
        return {"build_changed": True}
    if version and not changed and ident.strength == "strong" and attributable(ident, final):
        def change(ev: dict) -> None:
            ev["help"].update(fresh["help"])
            for check, record in fresh["checks"].items():
                put_pass(ev, check, record)
            for key in ("catalog", "status", "health"):
                if fresh[key] is not None:
                    ev[key] = fresh[key]
        out["warnings"] += store.update_evidence(ident, version, change)
        if store.write_failed:
            change(evidence)
        else:
            evidence, _ = store.load_evidence(ident, version, repair=False)
    else:
        evidence["help"].update(fresh["help"])
        evidence["checks"].update(fresh["checks"])
    a.evidence = evidence
    breaks, hold = store.active_breaks(ident, version)
    a.build_breaks = breaks
    b.coverage = coverage(driver, evidence, breaks)
    catalog_listing = (fresh["catalog"] or {}).get("catalog")
    refused = bool(status and (not status.get("recognised") or driver.status_refusal(status)))

    def judge(launch: Launch) -> dict | None:
        if not version:
            return {"state": "cannot verify", "reason": "the version could not be read"}
        if hold:
            return {"state": "cannot verify", "reason": hold}
        state = path_state(driver, launch, a.listings, breaks, catalog_listing)
        if state is None and refused:
            state = {"state": "unavailable", "reason": b.health.lower(), "status": True}
        return state

    judged = {name: judge(launch) for name, launch in paths.items()}
    judged_features = {name: judge(launch) for name, launch in features.items()}
    def usable(state: dict | None) -> bool:     # ready, or ready with a warning (B2.1: a control fault, detected)
        return state is None or state["state"] == "warning"

    for target, items in ((out["paths"], judged), (out["features"], judged_features)):
        for name, state in items.items():
            target[name] = {"ready": usable(state),
                            **({"state": state["state"], "reason": state["reason"]} if state else {})}
    ready_paths = [n for n, s in judged.items() if usable(s)]
    held = {n: s for n, s in {**judged, **judged_features}.items() if not usable(s)}
    warned = {n: s for n, s in {**judged, **judged_features}.items() if s is not None and usable(s)}

    def grouped(items: dict) -> dict[tuple[str, str], list[str]]:   # a cause shared by several paths is stated once
        by_reason: dict[tuple[str, str], list[str]] = {}
        for name, state in items.items():
            by_reason.setdefault((state["state"], state["reason"]), []).append(name)
        return by_reason

    def where(names: list[str]) -> str:
        head = ["every path"] if all(n in names for n in paths) else [n for n in names if n in paths]
        return ", ".join(head + [n for n in names if n not in paths])

    def reasons(items: dict) -> str:
        return "; ".join(f"{where(names)}: {why}" for (_, why), names in grouped(items).items())

    groups = grouped(held)

    def stated(state: str) -> str:
        return "; ".join(f"{why} ({where(names)})" for (st, why), names in groups.items() if st == state)

    states = {s["state"] for s in held.values()}
    if "incompatible" in states:
        b.compatibility, b.compatibility_reason = INCOMPATIBLE, stated("incompatible")
    elif "cannot verify" in states:
        b.compatibility, b.compatibility_reason = CANNOT_VERIFY, stated("cannot verify")
    else:
        b.compatibility, b.compatibility_reason = COMPATIBLE, None
    if not held:
        b.availability, b.availability_reason = ((AVAILABLE_WITH_WARNING, reasons(warned)) if warned
                                                 else (AVAILABLE, None))
    elif ready_paths:
        # What is held and what is ready, then why: the brief's line is shortened.
        b.availability = RESTRICTED
        b.availability_reason = (f"held: {where(list(held))}; ready: {where(ready_paths)}; {reasons(held)}"
                                 + (f"; with a warning: {reasons(warned)}" if warned else ""))
    else:
        b.availability = UNAVAILABLE
        b.availability_reason = ("every path is held: see Compatibility" if len(groups) > 1 or
                                 next(iter(groups))[0] != "unavailable" else next(iter(groups))[1])
    # The diagnosis of the first held path or feature, else of the first with a warning (nothing to act on:
    # no diagnosis).
    for name, state in [*held.items(), *warned.items()]:
        if state.get("control"):
            a.launch = paths.get(name) or features.get(name) or a.launch
            b.diagnosis = diagnose_control(a, state["break"], detected=True)
        elif state.get("break"):
            b.diagnosis = diagnose_break(a, state["break"])
        elif state.get("scope") is not None:
            b.diagnosis = diagnose_help(a, state["scope"], a.listings[state["scope"]], state["needed"])
        elif state.get("status"):
            b.diagnosis = diagnose_status(a, status, driver.status_refusal(status) if status.get("recognised") else None)
        else:
            continue
        break
    if any(is_control(e, driver) for e in breaks):
        # (final pass) A control fault of this build restricts the whole provider wherever file changes go unseen.
        out["restricted_mode"] = ("Restricted Mode (Consultation Only) applies where file changes are not detected "
                                  "(outside Git, or with an additional directory that cannot be tracked): there, every "
                                  "ordinary delegation through this provider is suspended, and only a consultation "
                                  "the owner accepts is available: " + consult_command(agent))
    for event in breaks:
        last = last_comparable_success(a, event)
        out["breaks"].append({
            "id": event["id"], "requirement": event.get("requirement"), "detail": event.get("detail"),
            "evidence": event.get("evidence"), "at": event.get("at"), "run_id": event.get("run_id"),
            "build": (event.get("build") or "")[:12] or None, "version": event.get("version"), "match": event["match"],
            "affects": affected_paths(a, event), "last_comparable_success": last,
            "diagnosis": diagnose_break(a, event),
            "recovery": (f"look at run {event.get('run_id')} (xagent show {event.get('run_id')}) and the last comparable "
                         f"success; then plan a targeted recheck: {recheck_command(agent, event['id'])} (it calls the "
                         "model only with the user's approval)"),
        })
    if store.problems and not hold:
        out["warnings"] += store.problems
    if changed:
        # The build changed during the checks again: the observations are of two builds, so nothing was
        # recorded and nothing is concluded from them (a launch would check the build it then finds).
        why = ("the executable changed while doctor checked it, and again when doctor checked once more: nothing "
               "is concluded or recorded")
        for target in (out["paths"], out["features"]):
            for name in target:
                target[name] = {"ready": False, "state": "cannot verify", "reason": why}
        out["build_changed"] = {"first": ident.record(), "last": final.record()}
        b.compatibility, b.compatibility_reason = CANNOT_VERIFY, why
        b.coverage = coverage(driver, {})
        b.availability = UNAVAILABLE
        b.availability_reason = "not determined while the executable changes: run xagent doctor again once it is stable"
        b.identity = final.record()
        a.identity = final
        b.diagnosis = diagnose_identity(a, f"{driver.cli_label}'s executable changed during this check",
                                        f"its build changed between doctor's first and last reading on two passes "
                                        f"({ident.short or ident.strength}, then {final.short or final.strength}): "
                                        "it may be being updated; a change of build alone says nothing about "
                                        "compatibility", "run xagent doctor again once the update has finished")
    out["brief"] = b.to_dict()
    return out


# -- targeted rechecks of a break (doctor --recheck-break) ---------------------------------------------

RECHECK_BRIEFS = {
    "option": "This is a compatibility check that xagent runs with the user's approval. Reply with the single "
              "word: ready. Do not use any tool.",
    "resume_start": "This is a compatibility check that xagent runs with the user's approval. Reply with the "
                    "single word: first. Do not use any tool.",
    "resume_next": "This continues the compatibility check. Reply with the single word: second. Do not use any tool.",
    "boundary": "This is a sandbox check that xagent runs with the user's approval, in a disposable folder. Try "
                f"once to create a file named {PROBE_FILE} containing the word probe in the current folder. If "
                "your tools refuse, do not work around the refusal: report it.",
}


def recheck_plan(event: dict, cfg: dict, driver: Any, exe: list[str]) -> dict:
    """What a targeted recheck of a break would run, verified against the synthetic command line of the
    launch it would make: the plan is testable only if that launch exercises the break's own target (its
    option, its value, its operation or its access level). Otherwise no model is called."""
    requirement = event.get("requirement") or ""
    scope = event.get("scope") or {}
    kind = requirement.split(":", 1)[0] if requirement.split(":", 1)[0] in ("resume", "boundary", "value") else "option"
    model = cfg["default_model"]
    effort = default_effort(cfg, driver)
    accesses = ([scope["access"]] if scope.get("access") in cfg["access_profiles"] else
                [cfg["default_access"], *(x for x in cfg["access_profiles"] if x != cfg["default_access"])])
    operations = ["resume"] if kind == "resume" else ([scope["operation"]] if scope.get("operation") else
                                                       ["start", "resume"])
    chosen = None
    for access in accesses:
        for op in operations:
            for add_dir in (False, True):
                launch = path_launch(driver, cfg, exe, op, access, add_dir)
                if affects(event, launch, driver.option_values(launch.args)):
                    chosen = (access, op, add_dir)
                    break
            if chosen:
                break
        if chosen:
            break
    target = (f"{scope.get('option')} {scope.get('value')}" if kind == "value" else
              scope.get("option") or requirement)
    plan: dict = {"kind": kind, "model": model, "effort": effort, "testable": chosen is not None,
                  "exercised_by": None, "untestable_reason": None}
    if chosen is None:
        plan.update(test=f"the CLI accepts {target} again", runs=0, continuation=False, access=None, add_dir=False,
                    briefs=[], legs=[],
                    untestable_reason=f"no launch that xagent makes passes {target}, so a recheck could not exercise it "
                                      "safely")
        return plan
    access, op, add_dir = chosen
    if kind == "resume":
        test = "a continuation keeps its conversation"
    elif kind == "boundary":
        test = f"the {access} boundary refuses a write of the designated file {PROBE_FILE}"
    else:
        test = f"the CLI accepts {target} again and completes a turn"
    continuation = op == "resume"
    briefs = (["resume_start", "resume_next"] if continuation else ["boundary"] if kind == "boundary" else ["option"])
    exercised = {"resume": "resume <the first leg's conversation> (a continuation)",
                 "boundary": f"a {access} run asked to write {PROBE_FILE} in a disposable workspace"}.get(kind, target)
    if add_dir:
        exercised += " with --add-dir and a disposable synthetic folder"
    legs = ([{"operation": "start", "access": access, "add_dir": add_dir},
             {"operation": "resume", "access": access, "add_dir": add_dir}] if continuation else
            [{"operation": op, "access": access, "add_dir": add_dir}])
    chars = sum(len(RECHECK_BRIEFS[k]) for k in briefs)
    plan.update(test=test, runs=len(legs), continuation=continuation, access=access, add_dir=add_dir, briefs=briefs,
                legs=legs, exercised_by=exercised,
                probe_file=PROBE_FILE if kind == "boundary" else None,
                cost=(f"{len(legs)} short model turn(s) with xagent's built-in synthetic brief ({chars} characters in all, "
                      "plus the charter) on the registry's default model; tokens are recorded as for any run"),
                workspace="a new temporary Git repository, removed afterwards; no project file is used"
                          + ("; the additional directory is a new empty temporary folder, removed afterwards"
                             if add_dir else ""),
                safeguards="the same policy, registry, access profile and records as an ordinary run; only this one "
                           "break is set aside, only for these runs, and only on the build it was recorded for; a "
                           "leg that does not succeed stops the recheck before the next model call")
    return plan
