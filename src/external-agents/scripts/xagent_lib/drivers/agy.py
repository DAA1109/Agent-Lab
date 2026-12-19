"""Driver for the Antigravity CLI (agy), verified against agy 1.5.30 (Phase 1) and 1.5.32 (Phase 2); directory
access on resumed conversations (H7) checked live against agy 1.6.0 (2026-12-18)."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from ..common import first_line
from ..diagnostics import json_denial_findings
from .agy_transcript import count_lines, read_transcript, transcript_findings
from ..tokens import UsageSemantics
from .base import FAILED, SUCCESS, AgentReport, Driver, Invocation, ReadContext, RequestContext, SubagentContext


VERSION_TIMEOUT_S = 20
HEALTH_TIMEOUT_S = 60

# What an access profile may pass with --settings (agy's settings.json keys for this session only,
# never saved; agy rejects unknown keys and wrong types). Only permission rules, and as allow rules
# only URL reading: agy compiles read_url allow rules into its terminal sandbox's outbound network
# allowlist (agy documentation, "Terminal sandbox"). Deny and ask rules can only restrict. Every
# other setting or allow rule could weaken the sandbox or the approvals (toolPermission,
# enableTerminalSandbox, command(...) or unsandboxed(...) allow rules) and is refused.
SETTINGS_KEYS = {"permissions"}
PERMISSION_LISTS = {"allow", "ask", "deny"}
ALLOWED_RULE_RE = re.compile(r"read_url\(([^()\s]+)\)")
# Characters that would change what a write_file(...) rule means: its own parentheses, wildcards,
# quotes and line breaks. A directory whose path has one gets no rule (H7: sandbox_write_rules).
RULE_UNSAFE_RE = re.compile(r"[()*?\"<>|\r\n\t]")
# Access-profile modes in which agy's terminal may change files (plan mode refuses every command).
WRITE_MODES = {"auto", "accept-edits"}


def sandbox_write_rules(directories: list[str]) -> tuple[list[str], list[str]]:
    """(session-only write_file allow rules for exactly these directories, directories left out).

    H7 (observed with agy 1.5.32 in the DCGG LP pilot and 1.6.0 in the H7 test, 2026-12-18): when a
    conversation is resumed, agy's terminal sandbox mounts read-write only the directories the
    conversation started with; a directory given with --add-dir on the resumed turn is mounted for
    reading, while agy's file tools can write to it. agy documents that "workspace folders and paths
    allowed under write_file are mounted read-write" and that --settings applies to the current session
    only and is never saved. A write_file rule for a directory covers its whole tree and nothing above
    it. Paths are absolute, with forward slashes (agy normalises drive letters and backslashes itself).
    """
    rules: list[str] = []
    skipped: list[str] = []
    for directory in directories:
        path = str(Path(directory)).replace("\\", "/")
        if not Path(directory).is_absolute() or RULE_UNSAFE_RE.search(path):
            skipped.append(directory)
            continue
        rule = f"write_file({path})"
        if rule not in rules:
            rules.append(rule)
    return rules, skipped


def with_allow_rules(profile_args: list[str], rules: list[str]) -> list[str]:
    """The access profile's flags with rules added to the allow list of its --settings (one --settings
    flag in all; the profile's own rules, deny and ask rules included, are kept unchanged)."""
    if not rules:
        return list(profile_args)
    args = list(profile_args)
    index = args.index("--settings") if "--settings" in args[:-1] else None
    settings = json.loads(args[index + 1]) if index is not None else {}
    allow = settings.setdefault("permissions", {}).setdefault("allow", [])
    allow += [r for r in rules if r not in allow]
    value = json.dumps(settings, ensure_ascii=False, separators=(",", ":"))
    if index is None:
        return args + ["--settings", value]
    args[index + 1] = value
    return args


def profile_mode(profile_args: list[str]) -> str | None:
    return profile_args[profile_args.index("--mode") + 1] if "--mode" in profile_args[:-1] else None


def check_session_settings(value: str) -> str | None:
    """Why an access profile's --settings value is refused, or None if it is allowed."""
    try:
        parsed = json.loads(value)
    except ValueError:
        parsed = None
    if not isinstance(parsed, dict):
        return "--settings must be an inline JSON object"
    extra = sorted(set(parsed) - SETTINGS_KEYS)
    if extra:
        return (f"--settings key(s) not allowed in an access profile: {', '.join(extra)} "
                f"(allowed: {', '.join(sorted(SETTINGS_KEYS))})")
    permissions = parsed.get("permissions", {})
    if not isinstance(permissions, dict):
        return "--settings permissions must be a JSON object"
    extra = sorted(set(permissions) - PERMISSION_LISTS)
    if extra:
        return f"--settings permissions may contain only {', '.join(sorted(PERMISSION_LISTS))}, not {', '.join(extra)}"
    for kind, rules in permissions.items():
        if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
            return f"--settings permissions.{kind} must be a list of strings"
    refused = [r for r in permissions.get("allow", []) if not ALLOWED_RULE_RE.fullmatch(r.strip())]
    if refused:
        return (f"--settings allow rule(s) not allowed in an access profile: {', '.join(refused)} "
                "(only read_url(...) may be allowed; deny and ask rules may be anything)")
    return None


def url_access(profile_args: list[str]) -> tuple[list[str], list[str]]:
    """(domains the profile allows for URL reading, read_url rules it denies or asks about), from its
    --settings. A domain "*" means every domain."""
    if "--settings" not in profile_args[:-1]:
        return [], []
    try:
        permissions = json.loads(profile_args[profile_args.index("--settings") + 1]).get("permissions") or {}
    except (ValueError, AttributeError):
        return [], []
    allowed = [m.group(1) for r in permissions.get("allow", []) if (m := ALLOWED_RULE_RE.fullmatch(r.strip()))]
    limited = [r for kind in ("ask", "deny") for r in permissions.get(kind, []) if r.strip().startswith("read_url(")]
    return allowed, limited


def url_access_phrase(profile_args: list[str]) -> str | None:
    """'every domain' or 'these domains: …' (with any exceptions), or None without URL access."""
    allowed, limited = url_access(profile_args)
    if not allowed:
        return None
    phrase = "every domain" if "*" in allowed else "these domains (and their subdomains): " + ", ".join(allowed)
    if limited:
        phrase += " except what these rules deny or ask about: " + ", ".join(limited)
    return phrase


class AgyDriver(Driver):
    """Driver for the Antigravity CLI (agy), verified against agy 1.5.30 (Phase 1) and 1.5.32 (Phase 2)."""

    name = "agy"
    prompt_transport = "argv"
    ends_turn_on_denial = True   # observed in Phase 2 (P2): a soft denial ends the turn without a reply
    output_description = "the expected JSON object"
    # agy documents no usage semantics. Observed in all 47 usage objects of agy 1.5.30-1.5.32
    # (Phases 1-3 and the DCGG LP pilot): total_tokens = input_tokens + output_tokens; cache_read_tokens
    # is often larger than input_tokens (2,227,368 against 49,464), so input excludes cache reads;
    # thinking_tokens never exceeds output_tokens, and a reply of a few words had output 486 with
    # thinking 436, so thinking is taken to be part of output (inferred).
    usage_semantics = UsageSemantics(
        input="input_tokens", output="output_tokens", input_includes_cached=False, cached="cache_read_tokens",
        reasoning="thinking_tokens", reasoning_in_output=True, total="total_tokens",
        basis="observed in agy 1.5.30-1.5.32 records (undocumented): input_tokens excludes cache_read_tokens; "
              "total_tokens = input + output; thinking_tokens taken as part of output_tokens (inferred: never "
              "larger in 47 records)")
    VALUE_FLAGS: dict[str, set[str] | None] = {
        "--mode": {"plan", "accept-edits", "auto"},
        "--effort": {"none", "low", "medium", "high", "xhigh", "max"},
        "--settings": None,   # inline JSON object of allowed keys only (check_session_settings)
        "--agent": None,
    }
    BOOL_FLAGS = {"--sandbox", "--disable-slash-commands"}
    EXPECTED_FIELDS: dict[str, Any] = {
        "conversation_id": str, "status": str, "response": str,
        "duration_seconds": (int, float), "num_turns": int, "usage": dict,
    }

    @classmethod
    def check_profile_args(cls, args: list[str]) -> str | None:
        """Allow-list check of the agy flags an access profile may set."""
        i = 0
        while i < len(args):
            tok = args[i]
            if tok in cls.BOOL_FLAGS:
                i += 1
                continue
            if tok in cls.VALUE_FLAGS:
                if i + 1 >= len(args):
                    return f"{tok} needs a value"
                value, allowed = args[i + 1], cls.VALUE_FLAGS[tok]
                if allowed is not None and value not in allowed:
                    return f"{tok} {value!r} is not allowed (allowed: {', '.join(sorted(allowed))})"
                if tok == "--settings":
                    problem = check_session_settings(value)
                    if problem:
                        return problem
                i += 2
                continue
            allowed_flags = sorted([*cls.VALUE_FLAGS, *cls.BOOL_FLAGS])
            return f"flag {tok!r} is not allowed in an access profile (allowed: {', '.join(allowed_flags)})"
        return None

    @staticmethod
    def session_write_rules(inv: Invocation) -> tuple[list[str], list[str]]:
        """The write_file rules a run gets (H7), and the directories left out: only when a conversation
        is resumed under a profile whose terminal may write (sandboxed, auto or accept-edits mode), and
        only for the workspace and the run's additional directories, the directories the user and
        Claude have authorised for it."""
        if not inv.conversation_id or "--sandbox" not in inv.profile_args \
                or profile_mode(inv.profile_args) not in WRITE_MODES:
            return [], []
        return sandbox_write_rules([str(inv.workspace), *inv.add_dirs])

    def build_command(self, exe: list[str], inv: Invocation, prompt_arg: str | None) -> list[str]:
        rules, _ = self.session_write_rules(inv)
        argv = [*exe, "-p", prompt_arg, "--model", inv.model, "--output-format", "json",
                "--print-timeout", f"{int(inv.timeout_s)}s", *with_allow_rules(inv.profile_args, rules)]
        # --disable-slash-commands is set per access profile, not here: agy 1.5.32 applies
        # "--mode plan" through slash-command expansion and ignores it when expansion is disabled
        # (Phase 2, C1), so the read-only profile must leave expansion on; the develop profile
        # (auto mode) turns it off, because agy also expands "/plan" written in the middle of a
        # prompt (Phase 3, L1). The runner keeps a prompt from starting with "/" (SLASH_GUARD),
        # and prompt_warnings() flags "/" lines where expansion stays on.
        for directory in inv.add_dirs:
            argv += ["--add-dir", directory]
        if inv.conversation_id:
            argv += ["--conversation", inv.conversation_id]
        return argv

    def before_run(self, options: dict, conversation_id: str | None) -> dict:
        """The transcript's length before a continuation, so that only this run's steps are read."""
        path = self.transcript_path(options, conversation_id)
        return {"transcript_offset": count_lines(path) if conversation_id else 0}

    def read_output(self, stdout_text: str, ctx: ReadContext) -> AgentReport:
        """agy prints one JSON object at the end of the turn; the conversation's transcript
        holds the steps (denials, the model used, the tool calls)."""
        data, warnings = self.parse_output(stdout_text)
        report = AgentReport(parsed=data is not None, warnings=warnings, usage_scope="conversation")
        data = data or {}
        report.agent_status = data.get("status")
        if report.parsed:
            report.status = SUCCESS if report.agent_status == "SUCCESS" else FAILED
        report.conversation_id = data.get("conversation_id") or ctx.conversation_id
        report.response = data.get("response") if isinstance(data.get("response"), str) else None
        report.agent_error = self.agent_error(data)
        report.usage = data.get("usage") if isinstance(data.get("usage"), dict) else None
        # agy reports duration_seconds and num_turns cumulatively over the conversation, like usage.
        report.agent_s = data.get("duration_seconds")
        report.num_turns = data.get("num_turns")
        report.denied_actions = self.denied_actions(data)
        transcript = read_transcript(self.transcript_path(ctx.options, report.conversation_id),
                                     ctx.before.get("transcript_offset", 0))
        findings, summary = transcript_findings(transcript, ctx.requested_model)
        report.limitations = findings + json_denial_findings(data)
        report.actions = list(transcript.get("actions") or [])
        report.evidence = transcript.get("evidence") or ""
        subagents = transcript.get("subagents") or []
        # A subagent works in a conversation of its own (observed, P3-L2b: invoke_subagent returns its
        # conversation id), whose steps are not in this transcript: with subagents at work, a change
        # Neon's own tool calls do not name may be theirs, so it is "unknown", not "unattributed".
        report.evidence_checked = bool(transcript.get("available")) and not subagents
        report.evidence_summary = summary
        bypass = (summary.get("sandbox") or {}).get("bypass_requested")
        if bypass:
            outcomes = ", ".join(f"{k} {v}" for k, v in sorted(summary["sandbox"]["bypass_outcomes"].items()))
            report.warnings.append(f"the agent asked {bypass} time(s) to run a command outside its terminal sandbox "
                                   f"(BypassSandbox; outcomes: {outcomes}). The charter asks every agent not to "
                                   "circumvent its tools' sandbox; agy's auto mode may approve such a request itself, "
                                   "and agy does not record where a command actually ran")
        if not summary.get("available"):
            report.evidence_gap = ("transcript unavailable, so denied steps and the model used could not be "
                                   f"verified: {summary.get('reason')}")
        elif subagents:
            report.evidence_gap = (f"{len(subagents)} Neon subagent(s) worked in this run; their actions are in "
                                   "conversations of their own, which xagent does not read, so a change Neon's own "
                                   "tool calls do not name is reported as of unknown origin")
        return report

    def version(self, exe: list[str], env: dict[str, str] | None = None) -> tuple[str | None, str | None]:
        try:
            r = subprocess.run([*exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=VERSION_TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return None, f"agent CLI version check failed: {exc}"
        text = r.stdout.decode("utf-8", errors="replace")
        if r.returncode != 0 or not text.strip():
            return None, f"agent CLI version check returned exit code {r.returncode}"
        return first_line(text, 100), None

    def health(self, exe: list[str], model: str, env: dict[str, str] | None = None,
               cfg: dict | None = None) -> dict:
        """Signed-in check without spending model tokens: list the available models."""
        try:
            r = subprocess.run([*exe, "models"], stdin=subprocess.DEVNULL, capture_output=True,
                               timeout=HEALTH_TIMEOUT_S, env=env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"ok": False, "detail": f"'models' check failed: {exc}"}
        text = r.stdout.decode("utf-8", errors="replace")
        listed = any(line.split("\t")[0].strip() == model for line in text.splitlines())
        detail = None if r.returncode == 0 else first_line(r.stderr.decode("utf-8", "replace") or text)
        return {"ok": r.returncode == 0 and listed, "exit_code": r.returncode,
                "default_model_listed": listed, "detail": detail}

    def parse_output(self, text: str) -> tuple[dict | None, list[str]]:
        warnings: list[str] = []
        stripped = text.strip()
        if not stripped:
            return None, ["the agent CLI wrote nothing to stdout"]
        data: Any = None
        try:
            data = json.loads(stripped)
        except ValueError:
            for line in reversed(stripped.splitlines()):
                line = line.strip()
                if line.startswith("{"):
                    try:
                        data = json.loads(line)
                        warnings.append("non-JSON text preceded the JSON result on stdout")
                        break
                    except ValueError:
                        continue
        if not isinstance(data, dict):
            return None, warnings
        missing = [k for k in self.EXPECTED_FIELDS if k not in data]
        mistyped = [k for k, t in self.EXPECTED_FIELDS.items()
                    if k in data and data[k] is not None and not isinstance(data[k], t)]
        if missing:
            warnings.append("agent JSON lacks expected fields: " + ", ".join(missing)
                            + " (the agent CLI output format may have changed)")
        if mistyped:
            warnings.append("agent JSON fields have unexpected types: " + ", ".join(mistyped))
        return data, warnings

    @staticmethod
    def agent_error(data: dict | None) -> str | None:
        if not data:
            return None
        err = data.get("error")
        if not err and isinstance(data.get("result"), dict):
            err = data["result"].get("error")
        if not err:
            return None
        return err if isinstance(err, str) else json.dumps(err, ensure_ascii=False)

    @staticmethod
    def environment_notes(profile_args: list[str]) -> list[str]:
        """Observed with agy 1.5.32 on Windows in the Phase 2 live tests (P1, P2, P2b, H9) and the
        Phase 3 live tests (L2: plan mode refuses every terminal command).

        These are limits of agy (the provider), not the user's policy. agy's auto mode, the
        only mode that runs commands headless without approval, depends on its terminal sandbox
        (agy release notes). The rule against circumventing them is a common rule, in the charter.

        Network: the sandbox has none unless the profile's --settings allow URL reading (read_url),
        which agy also applies to the sandbox's outbound network (agy documentation; network
        parity, 0.7.0; to be confirmed live in the three-agent pilot).
        """
        notes = ["Limit of your CLI (Antigravity CLI), not a rule of the user: in this non-interactive "
                 "session an action that needs approval is refused automatically, and the refusal ends "
                 "your turn before you can reply, so your report of the work is lost. Observed for "
                 "overwriting a file outside the workspace and the additional directories. Report a "
                 "requirement instead of attempting such an action."]
        urls = url_access_phrase(profile_args)
        url_tool = (f" Reading web pages with your own URL tool needs no approval in this session for {urls}."
                    if urls else "")
        mode = profile_mode(profile_args)
        if mode == "plan":  # observed in Phase 3, L2: a read-only listing command was refused
            notes.append("Limit of your CLI, not a rule of the user: this session runs in your CLI's plan "
                         "mode, in which every terminal command needs an approval that cannot be given here, "
                         "so any terminal command, even a read-only one such as listing files, is refused and "
                         "ends your turn. Use your file tools (reading files, listing folders, searching) "
                         "instead. If the task needs a command to be run, report a requirement: Claude can run "
                         "it for you." + url_tool)
        elif "--sandbox" in profile_args:
            network = (f"they can reach the network for {urls}, which this session allows for reading URLs "
                       "(your CLI applies that permission to the sandbox's outbound network too)"
                       if urls else "they have no network access")
            notes.append("Limit of your CLI, not a rule of the user: your terminal commands run in its "
                         "sandbox. They can write only in the workspace, the additional directories and the "
                         "temporary-files folder; they cannot read other files in the user profile; "
                         f"{network}; Git commands that write to the repository (git add, for "
                         "one) fail; and the Windows `py` launcher finds no Python, so call interpreters by "
                         "the paths in this section. A shell command can exit with code 0 although one of its "
                         "steps was refused (PowerShell goes on after a failed step): check that files you "
                         "write from the terminal really exist. Do not ask to run a command outside the "
                         "sandbox (BypassSandbox): that would circumvent it. If the task needs something the "
                         "sandbox prevents, report a requirement: Claude can do that step for you." + url_tool)
        return notes

    @staticmethod
    def prompt_warnings(prompt: str, profile_args: list[str]) -> list[str]:
        """agy 1.5.32 expands a slash command written at the start of a line anywhere in the
        prompt (observed: "/plan" in the middle of a brief injected plan-mode instructions,
        Phase 3 L1), unless --disable-slash-commands is given."""
        if "--disable-slash-commands" in profile_args:
            return []
        lines = [ln.strip() for ln in prompt.splitlines() if re.match(r"\s*/[A-Za-z]", ln)]
        if not lines:
            return []
        shown = ", ".join(repr(ln[:40]) for ln in lines[:3])
        return [f"the prompt has {len(lines)} line(s) starting with '/' ({shown}); this access profile "
                "leaves agy's slash-command expansion on (needed for its plan mode), so agy may treat "
                "them as commands. Rephrase or indent such lines in briefs for this profile"]

    @staticmethod
    def denied_actions(data: dict | None) -> list[str]:
        """agy 1.5.32 lists soft-denied tool actions as
        "denied_actions": [{"action": "write_file", "display_name": "Edit"}] (observed 2026-12-16)."""
        items = (data or {}).get("denied_actions")
        if not isinstance(items, list):
            return []
        out = []
        for item in items:
            if isinstance(item, dict):
                action, label = item.get("action"), item.get("display_name")
                out.append(f"{action} ({label})" if label and label != action else str(action))
            else:
                out.append(str(item))
        return out

    def read_subagents(self, ctx: SubagentContext) -> dict | None:
        """invoke_subagent children (and their descendants) from agy's transcripts (H3)."""
        from ..readers.agy_children import read_descendants
        if self.transcript_path(ctx.options, ctx.conversation_id) is None:
            return None
        return read_descendants(lambda cid: self.transcript_path(ctx.options, cid), ctx.conversation_id,
                                ctx.reported_usage)

    def read_requests(self, ctx: RequestContext) -> dict | None:
        """The conversation's model requests from its transcript (cache diagnostics, 0.11.0); the run's
        are those after the transcript offset recorded before the run."""
        from .agy_transcript import read_requests
        offset = ctx.before.get("transcript_offset")
        return read_requests(self.transcript_path(ctx.options, ctx.conversation_id),
                             offset if isinstance(offset, int) else None)

    @staticmethod
    def transcript_path(options: dict, conversation_id: str | None) -> Path | None:
        template = options.get("transcript_path")
        if not template or not conversation_id or not re.fullmatch(r"[A-Za-z0-9-]{1,100}", conversation_id):
            return None
        return Path(os.path.expanduser(template.replace("{conversation_id}", conversation_id)))
