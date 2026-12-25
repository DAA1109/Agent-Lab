"""Governance consistency check and standing data authorisations.

Consistency check. The operating charter is the framework the user has adopted for every agent.
The user may add two files: the global CLAUDE.md, with instructions for Claude, which is never
transmitted, and the shared rules, whose text goes to every external agent with the charter
(D208). Before every external-agent run or continuation the adapter computes SHA-256 digests of
the charter and of these policy sources (config/policy.json; with the files they import with
Claude Code's @path syntax), and compares them with the baseline that Claude recorded after the
last review. Unchanged: the run proceeds, with no model call and nothing sent anywhere. Changed
or without a baseline: the run is refused (exit 12, policy_review_required) until Claude has
made the review of SKILL.md, section 6, and recorded a new baseline with `xagent policy accept
--review-note ...`. A source that is not required may be absent; one that appears or disappears
is a change (D206). A required source that is missing, and any source that cannot be read, is
reported (exit 12, policy_unavailable); a baseline is never accepted automatically. A file that
is now shared, or no longer, is a change even if its text is the same (D210). The check is local
and deterministic: no watcher, no network.

Data authorisations. The user may grant standing authorisations for AI providers to process
specified projects, directories, datasets or categories of data. They are recorded with the
user's own words, limited to their stated scope, and can be checked by path and provider
(`xagent data-auth check`). The adapter does not classify data; Claude does, under the
governance rules, and uses these records instead of asking again for what is already granted.
"""

from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import re
from pathlib import Path

from .common import XAGENT_VERSION, XagentError, now_iso, sha256_bytes, write_json
from .config import CHARTER_FILE, SKILL_DIR, charter_version


POLICY_CONFIG = SKILL_DIR / "config" / "policy.json"
CONFIG_SCHEMA = "xagent.policy/1"
BASELINE_SCHEMA = "xagent.policy-baseline/1"
AUTH_SCHEMA = "xagent.data-authorisations/1"
MAX_IMPORT_DEPTH = 5            # Claude Code follows imports to the same depth
MIN_REVIEW_NOTE = 20
MAX_DIFF_LINES = 400

# Claude Code's import syntax: "@path" at the start of a word. Only tokens that look like paths
# (a separator or a file extension) count, so "@name" mentions and e-mail addresses do not.
_IMPORT_RE = re.compile(r"(?<![\w@`])@([^\s`'\"()<>\[\]]+)")
_FENCE_RE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.S | re.M)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


# ---------------------------------------------------------------- consistency check

def claude_config_dir() -> Path:
    d = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(d).expanduser() if d else Path.home() / ".claude"


def load_policy_config() -> dict:
    path = Path(os.environ.get("XAGENT_POLICY_CONFIG") or POLICY_CONFIG)
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise XagentError("registry_invalid", f"policy configuration unreadable: {path}: {exc}") from None
    sources = cfg.get("sources") if isinstance(cfg, dict) else None
    if (not isinstance(cfg, dict) or cfg.get("schema") != CONFIG_SCHEMA or not isinstance(sources, list)
            or not sources or not all(isinstance(s, dict) and isinstance(s.get("path"), str) and s["path"]
                                      for s in sources)):
        raise XagentError("registry_invalid", f"{path}: expected schema {CONFIG_SCHEMA!r} with a "
                                              "non-empty list of sources, each with a path")
    return {"path": str(path), "sources": sources, "follow_imports": cfg.get("follow_imports", True) is True,
            "include_charter": cfg.get("include_charter", True) is True}


def expand_source(template: str) -> Path:
    return Path(os.path.expanduser(template.replace("{claude_config_dir}", str(claude_config_dir()))))


def imports_of(text: str) -> list[str]:
    """Files imported with @path, outside code blocks and inline code."""
    text = _INLINE_CODE_RE.sub("", _FENCE_RE.sub("", text))
    out = []
    for ref in _IMPORT_RE.findall(text):
        ref = ref.rstrip(".,;:")
        if ("/" in ref or "\\" in ref or re.search(r"\.\w{1,8}$", ref)) and ref not in out:
            out.append(ref)
    return out


def read_source(path: Path) -> tuple[bytes | None, str | None]:
    try:
        return path.read_bytes(), None
    except FileNotFoundError:
        return None, "missing"
    except OSError as exc:  # a folder in its place, no permission, a locked file
        return None, f"unreadable ({type(exc).__name__}: {exc})"


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def current_state(cfg: dict, charter_path: Path = CHARTER_FILE) -> tuple[dict, list[str]]:
    """Digests of the policy sources and the charter, and the problems: a required file that is missing, and any
    file that cannot be read (never taken for an absent one, R-GOV-10)."""
    sources: list[dict] = []
    problems: list[str] = []
    queue = [(expand_source(s["path"]), str(s.get("role") or "policy source"), s.get("required", True) is not False,
              None, 0) for s in cfg["sources"]]
    shared = {_key(str(expand_source(s["path"]))) for s in cfg["sources"] if s.get("shared") is True}
    seen: set[str] = set()
    while queue:
        path, role, required, parent, depth = queue.pop(0)
        if _key(str(path)) in seen:
            continue
        seen.add(_key(str(path)))
        data, problem = read_source(path)
        entry: dict = {"path": str(path), "role": role, "imported_from": parent, "required": required}
        if _key(str(path)) in shared:
            entry["shared"] = True
            if data is not None and rules_text(data) is None:
                data, problem = None, "unreadable (not UTF-8 text)"
        if data is None:
            entry["problem"] = problem
            if required or problem != "missing":
                problems.append(f"{path} ({role}): {problem}")
        else:
            entry.update({"sha256": sha256_bytes(data), "bytes": len(data)})
            if cfg["follow_imports"] and depth < MAX_IMPORT_DEPTH:
                for ref in imports_of(data.decode("utf-8", errors="replace")):
                    target = Path(os.path.expanduser(ref))
                    queue.append((target if target.is_absolute() else path.parent / target,
                                  f"imported by {path.name}", True, str(path), depth + 1))
        sources.append(entry)
    state: dict = {"sources": sources, "charter": None}
    if cfg["include_charter"]:
        data, problem = read_source(charter_path)
        if data is None:
            problems.append(f"{charter_path} (operating charter): {problem}")
            state["charter"] = {"path": str(charter_path), "problem": problem}
        else:
            state["charter"] = {"path": str(charter_path), "sha256": sha256_bytes(data), "bytes": len(data),
                                "version": charter_version(data.decode("utf-8", errors="replace"))}
    return state, problems


def rules_text(data: bytes) -> str | None:
    """The shared rules as text ("" for a file without any), or None when it is not UTF-8 text."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    return None if "\x00" in text else text.strip()


def shared_rules(result: dict) -> str:
    """The user's shared rules, exactly as this check found them ("": none). Nothing else is ever sent: a file that
    has changed since the check stops the run."""
    for entry in result["state"]["sources"]:
        if entry.get("shared") and entry.get("sha256"):
            data, _ = read_source(Path(entry["path"]))
            if data is None or sha256_bytes(data) != entry["sha256"]:
                raise XagentError("policy_review_required", f"{entry['path']} changed while this run was prepared: "
                                                            "nothing was sent. Run the command again.")
            return rules_text(data) or ""
    return ""


def policy_dir(home: Path) -> Path:
    return home / "policy"


def load_baseline(home: Path) -> dict | None:
    path = policy_dir(home) / "baseline.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise XagentError("policy_unavailable", f"the reviewed policy baseline is unreadable: {path}: {exc}. "
                                                "Report this to the user; do not delete it.") from None
    if not isinstance(data, dict) or data.get("schema") != BASELINE_SCHEMA:
        raise XagentError("policy_unavailable", f"{path} is not a policy baseline ({BASELINE_SCHEMA})")
    return data


def _digests(state: dict) -> dict[str, tuple[str, str | None, bool]]:
    """By file: its path, its digest, and whether its text goes to the external agents."""
    items = {_key(s["path"]): (s["path"], s.get("sha256"), s.get("shared") is True) for s in state.get("sources") or []}
    charter = state.get("charter")
    if charter:
        # Keyed by role, not path: an installed copy of the skill with the reviewed charter text
        # is consistent; any change to the text is not.
        items["charter"] = (charter["path"], charter.get("sha256"), False)
    return items


def compare(state: dict, baseline: dict) -> list[dict]:
    """What differs from the reviewed state. A file that was, or is, not there has no digest. A review of private
    instructions releases nothing: a file that is now shared, or no longer, is a change of its own."""
    now, then = _digests(state), _digests(baseline)
    changes = []
    for key, (path, *_) in {**then, **now}.items():
        (_, current, shared), (_, reviewed, was_shared) = (side.get(key, (path, None, False)) for side in (now, then))
        if current != reviewed:
            changes.append({"path": path, "change": "added"} if reviewed is None else
                           {"path": path, "change": "removed"} if current is None else
                           {"path": path, "change": "modified", "reviewed_sha256": reviewed, "current_sha256": current})
        if shared != was_shared and current and reviewed:
            changes.append({"path": path, "change": "now shared" if shared else "no longer shared"})
    return changes


def check(home: Path, charter_path: Path = CHARTER_FILE) -> dict:
    cfg = load_policy_config()
    state, problems = current_state(cfg, charter_path)
    baseline = load_baseline(home)
    if problems:
        status, changes = "unavailable", []
    elif baseline is None:
        status, changes = "no_baseline", []
    else:
        changes = compare(state, baseline)
        status = "changed" if changes else "consistent"
    return {"status": status, "problems": problems, "changes": changes, "state": state,
            "baseline_reviewed_at": (baseline or {}).get("reviewed_at"),
            "baseline_path": str(policy_dir(home) / "baseline.json"), "config": cfg["path"]}


def summary(result: dict) -> dict:
    """The part of a check stored in run results."""
    return {"status": result["status"], "baseline_reviewed_at": result["baseline_reviewed_at"],
            "sources": len(result["state"]["sources"])}


def require_consistent(home: Path) -> dict:
    """Raise unless the policy is consistent with the reviewed baseline."""
    result = check(home)
    if result["status"] == "consistent":
        return result
    how = ("Make the governance review of SKILL.md, section 6 (`xagent policy status` shows the differences; a "
           "first review needs the user's adoption of the framework), record it with `xagent policy accept "
           "--review-note \"...\"`, then rerun this command.")
    if result["status"] == "unavailable":
        raise XagentError("policy_unavailable", "a policy file is unavailable: "
                          + "; ".join(result["problems"])
                          + ". External delegation is paused; report the problem to the user.")
    if result["status"] == "no_baseline":
        raise XagentError("policy_review_required", "no reviewed policy baseline exists yet. " + how)
    changed = ", ".join(f"{c['path']} ({c['change']})" for c in result["changes"])
    raise XagentError("policy_review_required",
                      f"the governance policy changed since the review of {result['baseline_reviewed_at']}: "
                      f"{changed}. " + how)


def snapshot_path(home: Path, digest: str) -> Path:
    return policy_dir(home) / "reviewed" / f"{digest}.txt"


def diffs(home: Path, result: dict) -> list[dict]:
    """Unified diffs of modified sources against their reviewed copies."""
    out = []
    for change in result["changes"]:
        if change["change"] != "modified":
            continue
        old = snapshot_path(home, change["reviewed_sha256"])
        new_data, problem = read_source(Path(change["path"]))
        if not old.is_file() or new_data is None:
            out.append({"path": change["path"], "diff": None,
                        "note": "no reviewed copy to compare with" if not old.is_file() else problem})
            continue
        lines = list(difflib.unified_diff(
            old.read_bytes().decode("utf-8", errors="replace").splitlines(),
            new_data.decode("utf-8", errors="replace").splitlines(),
            "reviewed", "current", lineterm="", n=2))
        truncated = len(lines) > MAX_DIFF_LINES
        out.append({"path": change["path"], "diff": "\n".join(lines[:MAX_DIFF_LINES]), "truncated": truncated})
    return out


def accept(home: Path, note: str, charter_path: Path = CHARTER_FILE) -> dict:
    """Record the current state as reviewed. Called by Claude after a consistency review."""
    note = (note or "").strip()
    if len(note) < MIN_REVIEW_NOTE:
        raise XagentError("usage_error", f"--review-note must describe the consistency review "
                                         f"(at least {MIN_REVIEW_NOTE} characters)")
    cfg = load_policy_config()
    state, problems = current_state(cfg, charter_path)
    if problems:
        raise XagentError("policy_unavailable", "cannot record a baseline while a policy file is "
                          "unavailable: " + "; ".join(problems))
    previous = load_baseline(home)
    if previous is not None and not compare(state, previous):
        return {"status": "already_consistent", "baseline_reviewed_at": previous.get("reviewed_at")}
    folder = policy_dir(home)
    (folder / "reviewed").mkdir(parents=True, exist_ok=True)
    for entry in [*state["sources"], state.get("charter") or {}]:
        if entry.get("sha256"):
            copy = snapshot_path(home, entry["sha256"])
            if not copy.exists():
                copy.write_bytes(Path(entry["path"]).read_bytes())
    baseline = {"schema": BASELINE_SCHEMA, "reviewed_at": now_iso(), "review_note": note,
                "xagent": XAGENT_VERSION, "config": cfg["path"], "sources": state["sources"],
                "charter": state["charter"],
                "changes_reviewed": compare(state, previous) if previous else "initial review",
                "previous_reviewed_at": (previous or {}).get("reviewed_at")}
    write_json(folder / "baseline.json", baseline)
    with (folder / "reviews.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({k: baseline[k] for k in ("reviewed_at", "review_note", "changes_reviewed")},
                            ensure_ascii=False) + "\n")
    return {"status": "recorded", "baseline_reviewed_at": baseline["reviewed_at"],
            "baseline_path": str(folder / "baseline.json"), "changes_reviewed": baseline["changes_reviewed"]}


# ---------------------------------------------------------------- data authorisations

def auth_path(home: Path) -> Path:
    return policy_dir(home) / "data-authorisations.json"


def load_auths(home: Path) -> dict:
    path = auth_path(home)
    if not path.is_file():
        return {"schema": AUTH_SCHEMA, "authorisations": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise XagentError("registry_invalid", f"data authorisations unreadable: {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != AUTH_SCHEMA or not isinstance(data.get("authorisations"), list):
        raise XagentError("registry_invalid", f"{path} is not a data authorisation file ({AUTH_SCHEMA})")
    return data


def _today() -> str:
    return _dt.date.today().isoformat()


def is_active(entry: dict, today: str | None = None) -> bool:
    today = today or _today()
    return not entry.get("revoked") and (not entry.get("expires") or today <= entry["expires"])


def grant(home: Path, *, paths: list[str], categories: list[str], providers: list[str], purpose: str,
          user_statement: str, expires: str | None) -> dict:
    if not (user_statement or "").strip():
        raise XagentError("usage_error", "--user-statement must quote the user's grant")
    if not (purpose or "").strip():
        raise XagentError("usage_error", "--purpose is required")
    if not paths and not categories:
        raise XagentError("usage_error", "give at least one --path or --category")
    if not providers:
        raise XagentError("usage_error", "give at least one --provider (or 'any')")
    if expires and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires):
        raise XagentError("usage_error", "--expires must be a date, YYYY-MM-DD")
    resolved = []
    for p in paths:
        path = Path(p).expanduser()
        if not path.exists():
            raise XagentError("usage_error", f"--path does not exist: {p}")
        resolved.append(str(path.resolve()))
    data = load_auths(home)
    entry = {"id": f"DA-{len(data['authorisations']) + 1:03d}", "granted_at": now_iso(),
             "paths": resolved, "categories": [c.strip() for c in categories if c.strip()],
             "providers": [p.strip() for p in providers if p.strip()], "purpose": purpose.strip(),
             "user_statement": user_statement.strip(), "expires": expires, "revoked": None}
    data["authorisations"].append(entry)
    auth_path(home).parent.mkdir(parents=True, exist_ok=True)
    write_json(auth_path(home), data)
    return entry


def revoke(home: Path, auth_id: str, user_statement: str) -> dict:
    if not (user_statement or "").strip():
        raise XagentError("usage_error", "--user-statement must quote the user's revocation")
    data = load_auths(home)
    for entry in data["authorisations"]:
        if entry["id"] == auth_id:
            if entry.get("revoked"):
                raise XagentError("usage_error", f"{auth_id} is already revoked")
            entry["revoked"] = {"at": now_iso(), "user_statement": user_statement.strip()}
            write_json(auth_path(home), data)
            return entry
    raise XagentError("usage_error", f"no data authorisation {auth_id}")


def _within(path: str, scope: str) -> bool:
    p, s = os.path.normcase(path), os.path.normcase(scope)
    return p == s or p.startswith(s.rstrip("\\/") + os.sep)


def check_auths(home: Path, paths: list[str], provider: str) -> dict:
    """Which active authorisations cover each path for a provider. Category grants are listed
    separately: whether data falls into a category is Claude's judgement, not a path match."""
    active = [e for e in load_auths(home)["authorisations"] if is_active(e)]
    for_provider = [e for e in active if "any" in [p.lower() for p in e["providers"]]
                    or provider.lower() in [p.lower() for p in e["providers"]]]
    out = []
    for p in paths:
        resolved = str(Path(p).expanduser().resolve())
        out.append({"path": resolved, "covered_by": [e["id"] for e in for_provider
                                                     if any(_within(resolved, s) for s in e["paths"])]})
    return {"provider": provider, "paths": out,
            "category_authorisations": [{"id": e["id"], "categories": e["categories"], "purpose": e["purpose"]}
                                        for e in for_provider if e["categories"]],
            "note": "A path not covered needs the user's approval if it holds data that the user's rules "
                    "restrict (for example research data). Ordinary project files and synthetic test data "
                    "need none."}
