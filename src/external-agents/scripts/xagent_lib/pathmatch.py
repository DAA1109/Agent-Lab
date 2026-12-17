"""Canonical file paths, and the files that an action or a report names, for change attribution.

A changed file is matched to evidence by its canonical absolute path, never by its bare name
(defect H5, found in the DCGG LP pilot: every changed `layout.json` was credited to an agent that
had written its own `layout.json`). A path in the evidence is resolved against the working
directory it was written in, normalised (separators, `.` and `..`, repeated backslashes from
shell or code quoting), put in Unicode NFC form, and compared case-insensitively where the file
system is (Windows). `study.js` in a command run in `variants/n1/` therefore names
`variants/n1/study.js` and no other `study.js`.

Command lines and reports are text, so their paths are found by extraction: quoted strings, and
the words between shell separators. This finds paths with spaces when they are quoted, as a
shell needs them to be. Words that are not paths simply match nothing.
"""

from __future__ import annotations

import os
import re
import unicodedata
from fnmatch import fnmatchcase
from urllib.parse import unquote, urlparse

MAX_TEXT = 20_000            # characters of one command or report examined
MAX_CANDIDATES = 2_000       # path candidates taken from one text
MAX_PATTERN_CANDIDATES = 50  # wildcard candidates examined per text

_QUOTED_RE = re.compile(r'"([^"\r\n]{1,1000})"|\'([^\'\r\n]{1,1000})\'|`([^`\r\n]{1,1000})`')
_QUOTE_CHARS_RE = re.compile(r"[\"'`]")
# Separators between words of a command (shell syntax, code punctuation, option values).
_SPLIT_RE = re.compile(r"[\s;|&<>(){}\[\],=+]+")
_BACKSLASH_RUN_RE = re.compile(r"(?<=.)\\{2,}")
_PS_ENV_RE = re.compile(r"\$env:([A-Za-z_][A-Za-z0-9_]*)", re.I)
_TRAILING_RE = re.compile(r"[,;:)\]}>!?]+$")
_CD_WORDS = {"cd", "chdir", "set-location", "sl", "push-location", "pushd"}
_DIR_FLAGS = {"-c", "--cwd", "--cd", "--workdir", "--working-directory", "-workingdirectory", "--directory"}
_COMMAND_PART_RE = re.compile(r"\r?\n|\s*(?:;|&&|\|\||\|)\s*")


def key(path: str) -> str:
    """The comparison key of an absolute path."""
    return os.path.normcase(os.path.normpath(unicodedata.normalize("NFC", path)))


def clean(candidate: str) -> str | None:
    """A path candidate without decoration, with variables expanded, or None if it cannot be a path."""
    text = candidate.strip().strip("\"'`").strip()
    text = _TRAILING_RE.sub("", text)
    if text.endswith(".") and text not in (".", "..") and not text.endswith("/.") and not text.endswith("\\."):
        text = text[:-1]
    if not text or len(text) > 1000 or "\n" in text or "\0" in text:
        return None
    if text.lower().startswith("file:"):
        parsed = urlparse(text)
        text = unquote(parsed.path)
        if re.match(r"^/[A-Za-z]:", text):   # file:///C:/x -> C:/x
            text = text[1:]
    elif "://" in text:
        return None                          # a URL, not a file
    if text.startswith("-"):
        if ":" not in text[1:]:
            return None                      # an option, not a path
        text = text.split(":", 1)[1]         # PowerShell -Name:value
        if not text:
            return None
    text = os.path.expandvars(_PS_ENV_RE.sub(r"%\1%", text))
    text = os.path.expanduser(text)
    lead = "\\\\" if text.startswith("\\\\") else ""
    return lead + _BACKSLASH_RUN_RE.sub(lambda m: "\\", text[len(lead):])


def resolve(candidate: str, base: str) -> str | None:
    """The key of candidate, resolved against base when it is relative (None: not a path)."""
    text = clean(candidate)
    if text is None:
        return None
    try:
        joined = text if os.path.isabs(text) else os.path.join(base, text)
        return key(joined)
    except (ValueError, TypeError):
        return None


def words(text: str) -> list[str]:
    """Path candidates in a text: quoted strings whole, and the words between separators."""
    text = text[:MAX_TEXT]
    found: list[str] = []
    for match in _QUOTED_RE.finditer(text):
        found.append(next(g for g in match.groups() if g is not None))
    found += [w for w in _SPLIT_RE.split(_QUOTE_CHARS_RE.sub(" ", text)) if w]
    return list(dict.fromkeys(found))[:MAX_CANDIDATES]


def component_names(candidates: list[str]) -> frozenset[str]:
    """The path components named in a list of candidates, in comparison form (for PathIndex.match)."""
    out = set()
    for cand in candidates:
        for part in re.split(r"[\\/]+", cand):
            part = part.strip().strip("\"'`")
            if part and part not in (".", ".."):
                out.add(os.path.normcase(unicodedata.normalize("NFC", part)))
    return frozenset(out)


def command_parts(command: str) -> list[str]:
    """The parts of a command line or script: lines, and pieces between ; && || and |."""
    return [p for p in _COMMAND_PART_RE.split(command[:MAX_TEXT]) if p.strip()]


def directory_changes(command: str, cwd: str) -> list[str]:
    """Working directories a command switches to (cd, Set-Location, git -C and the like), as plain
    paths resolved against cwd. Paths after such a switch may be relative to it."""
    out = []
    for part in command_parts(command):
        tokens = [t.strip("\"'`") for t in part.split()]
        for i, tok in enumerate(tokens[:-1]):
            if (i == 0 and tok.lower() in _CD_WORDS) or tok.lower() in _DIR_FLAGS:
                nxt = next((t for t in tokens[i + 1:] if not t.startswith("-")), None)
                text = clean(nxt) if nxt else None
                if text:
                    out.append(os.path.normpath(text if os.path.isabs(text) else os.path.join(cwd, text)))
    return list(dict.fromkeys(out))


class PathIndex:
    """The changed files of one snapshot (relative to base), for matching evidence paths.

    roots are the folders the agent was given (workspace, additional directories). A folder named in
    the evidence matches the changed files below it only when it lies strictly inside one of them:
    naming the workspace itself (or a folder above it) says nothing about which file changed.

    A path is often built from parts (Path('variants') / sid, with sid from a list of names). When
    the same text names the folder and some of its subfolders, the folder stands for those
    subfolders (and the files directly in it), not for its other subfolders: a script that writes
    variants/a1 and variants/a2 does not name variants/n1 (H5, DCGG LP pilot).
    """

    def __init__(self, base: str, rel_paths: list[str], roots: list[str]) -> None:
        self.base = base
        self.files: dict[str, str] = {}
        self.dirs: dict[str, list[str]] = {}
        for rel in rel_paths:
            k = key(os.path.join(base, rel))
            self.files[k] = rel
            parent = os.path.dirname(k)
            while parent and os.path.dirname(parent) != parent:
                self.dirs.setdefault(parent, []).append(rel)
                parent = os.path.dirname(parent)
        self.roots = [key(root) for root in roots]

    def _strictly_inside_a_root(self, k: str) -> bool:
        return any(k != root and k.startswith(root.rstrip(os.sep) + os.sep) for root in self.roots)

    def match(self, k: str, names: set[str] | frozenset[str] = frozenset()) -> list[tuple[str, str]]:
        """(relative path, "exact" or "directory") for a candidate key. names: the path components
        named anywhere in the same text (component_names), which narrow a folder to the
        subfolders named."""
        if k in self.files:
            return [(self.files[k], "exact")]
        if k not in self.dirs or not self._strictly_inside_a_root(k):
            return []
        below = {rel: self._first_component_below(k, rel) for rel in self.dirs[k]}
        named = {c for c in below.values() if c is not None and c in names}
        return [(rel, "directory") for rel, c in below.items() if not named or c is None or c in named]

    def _first_component_below(self, folder: str, rel: str) -> str | None:
        """The subfolder of folder that holds rel (None: rel lies directly in folder)."""
        rest = key(os.path.join(self.base, rel))[len(folder.rstrip(os.sep)) + 1:]
        return rest.split(os.sep, 1)[0] if os.sep in rest else None

    def match_pattern(self, k: str) -> list[tuple[str, str]]:
        """Changed files matching a wildcard in the last component of a candidate (dir/*.png)."""
        folder, name = os.path.split(k)
        if not any(c in name for c in "*?") or any(c in folder for c in "*?"):
            return []
        return [(rel, "pattern") for fk, rel in self.files.items()
                if os.path.dirname(fk) == folder and fnmatchcase(os.path.basename(fk), name)]

    def match_suffix(self, text: str) -> list[str]:
        """Changed files whose path ends with a relative path of two or more components (for an
        agent's report, which may give paths relative to another folder). A single component, a
        bare file name, never matches this way."""
        cleaned = clean(text)
        if not cleaned or os.path.isabs(cleaned):
            return []
        norm = key(cleaned)
        parts = [p for p in re.split(r"[\\/]", norm) if p]
        if len(parts) < 2 or ".." in parts or "." in parts or any(c in norm for c in "*?"):
            return []
        tail = os.sep + os.path.join(*parts)
        return [rel for fk, rel in self.files.items() if fk.endswith(tail)]
