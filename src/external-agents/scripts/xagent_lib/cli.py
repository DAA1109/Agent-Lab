"""The xagent command line: run, continue, retry, show, list, changes, agents, doctor, policy,
data-auth, render."""

from __future__ import annotations

import argparse
import json
import os
import platform
import secrets
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

from . import compat, concurrency, policy
from .common import (
    ERROR_EXIT, EXIT_CLI_ERROR, EXIT_INTERNAL, EXIT_OK, EXIT_POLICY, EXIT_POLICY_REVIEW, MAX_TIMEOUT_S,
    MAX_USAGE_ALERT, MIN_TIMEOUT_S, MINIMUM_PYTHON, RESULT_SCHEMA, XAGENT_VERSION, XagentError, force_utf8_stdio,
    now_iso, print_json, process_exit,
)
from .config import ACCESS_LEVELS, checked_effort, coordination_limits, load_charter, load_registry
from .governance import find_git, take_snapshot
from .process import resolve_executable
from .runner import (
    CONSULTATION_CONTEXT, CONTINUE_PURPOSES, RunSpec, check_caller_workspace, compatibility, execute, launch,
    read_brief, resolve_dirs, resolve_workspace, restricted_mode_ended,
)
from .storage import (conversation_figure, labelled_conversations, last_told, load_result, run_dir_for, xagent_home,
                      xagent_home_with_source)
from .workspace import (
    added_dirs_note, base_python, claude_additional_dirs, environment_context, git_context,
    instruction_files, project_environments,
)
from .drivers import DRIVERS

# The launch being asked for (0.12.0), once its agent is known: a refusal before dispatch then still
# gives the provider brief (main). Set by cmd_run, cmd_continue and cmd_retry.
_REQUEST: dict[str, Any] = {}


def note_request(command: str, agent: str, cfg: dict, operation: str, access: str | None, dry_run: bool) -> None:
    _REQUEST.clear()
    _REQUEST.update(command=command, agent=agent, cfg=cfg, operation=operation, access=access, dry_run=dry_run)


def cmd_run(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    agents = registry["agents"]
    if args.agent not in agents:
        raise XagentError("policy_refused", f"unknown agent '{args.agent}' (registered: {', '.join(sorted(agents))})")
    cfg = agents[args.agent]
    consulting = consultation_request(args, cfg)
    note_request("run", args.agent, cfg, "start", consulting or args.access or cfg.get("default_access"), args.dry_run)
    model = args.model or cfg["default_model"]
    if model not in cfg["models"]:
        raise XagentError("policy_refused", f"model '{model}' is not allowed for {args.agent} "
                                            f"(allowed: {', '.join(cfg['models'])})")
    effort = checked_effort(cfg, args.agent, model, args.effort)
    access = consulting or args.access or cfg["default_access"]
    if access not in cfg["access_profiles"]:
        raise XagentError("policy_refused", f"access level '{access}' is not defined for {args.agent}")
    timeout_s = args.timeout if args.timeout is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    workspace = resolve_workspace(args.workspace)
    explicit_dirs = resolve_dirs(args.add_dir)
    git_top, branch = git_context(find_git(), workspace)
    # A consultation is granted no directory, not even those of Claude's settings (0.12.0, final pass).
    no_dirs = args.no_inherit_dirs or bool(consulting)
    inherited, setup_warnings = ([], []) if no_dirs else claude_additional_dirs(workspace, git_top)
    add_dirs = merge_dirs(explicit_dirs, [d["path"] for d in inherited])
    explicit_keys = {os.path.normcase(d) for d in explicit_dirs}
    inherited = [d for d in inherited if os.path.normcase(d["path"]) not in explicit_keys]
    brief_text = read_brief(Path(args.brief_file))
    policy_state = policy_gate(args.dry_run)
    alert, limit = usage_alert(args.usage_alert, None), usage_limit(args.usage_limit, None)
    setup_warnings += earlier_heavy_conversations(args.agent, args.label, cfg, alert, limit)
    spec = RunSpec(agent_name=args.agent, cfg=cfg, model=model, access=access, timeout_s=timeout_s,
                   workspace=workspace, add_dirs=add_dirs, label=args.label,
                   use_charter=not args.no_charter, brief_text=brief_text,
                   inherited_dirs=inherited,
                   context=CONSULTATION_CONTEXT if consulting else first_context(cfg, access, workspace, add_dirs),
                   setup_warnings=setup_warnings, **policy_state, effort=effort,
                   inherit_dirs=not args.no_inherit_dirs, usage_alert=alert, usage_limit=limit,
                   render=args.render, exit_mode=exit_mode(args),
                   accept_unverified=_note(args.accept_unverified, "--accept-unverified"),
                   consultation=bool(consulting),
                   accept_consultation=_note(args.accept_consultation, "--accept-consultation"))
    return execute(spec, args.dry_run)


CONSULTATION_ACCESS = "read-only"   # the least-permissive native profile of every registered CLI


def consultation_request(args: argparse.Namespace, cfg: dict) -> str | None:
    """The access profile of a restricted consultation (run --consult), or None for an ordinary run. A
    consultation takes the least-permissive native profile and nothing that widens what the agent may
    reach: no --access develop, --add-dir, --render or --no-charter (its charter section is what restricts
    it); --accept-unverified belongs to another case (D). --accept-consultation goes only with --consult."""
    if not args.consult:
        if args.accept_consultation is not None:
            raise XagentError("usage_error", "--accept-consultation goes with --consult (a restricted consultation)")
        return None
    wider = [flag for flag, given in (("--access develop", args.access not in (None, CONSULTATION_ACCESS)),
                                      ("--add-dir", bool(args.add_dir)), ("--render", args.render),
                                      ("--no-charter", args.no_charter),
                                      ("--accept-unverified", args.accept_unverified is not None)) if given]
    if wider:
        raise XagentError("usage_error", f"a consultation cannot be combined with {', '.join(wider)}: it uses the "
                                         "least-permissive native profile, no additional directory, no render broker and "
                                         "the charter's restricted section (--accept-unverified is for case D, not for "
                                         "a consultation)")
    if CONSULTATION_ACCESS not in cfg["access_profiles"]:
        raise XagentError("policy_refused", f"the registry defines no {CONSULTATION_ACCESS} profile for this agent, "
                                            "so no consultation can be made")
    return CONSULTATION_ACCESS


def parent_consultation(parent: dict) -> bool:
    """Whether a run was a restricted consultation (result/11; an older record never was)."""
    return bool((parent.get("consultation") or {}).get("restricted_mode"))


def consultation_follow_up(parent: dict, *, extra_dirs: list[str] | None, render: bool,
                           accept_unverified: str | None, accept_consultation: str | None) -> bool:
    """Whether a continuation or retry is tried as a restricted consultation. Restricted Mode is a temporary
    state of the conditions, not a property of the conversation (the owner's lifecycle decision, D169):
    - --accept-consultation asks for a consultation explicitly, for any conversation (an ordinary one is
      told in that message that Restricted Mode applies, with the charter's section), never together with
      what would widen access;
    - a consultation's follow-up without it is tried as a consultation, its acceptance carried, and continues
      under the ordinary rules when the launch's checks find the provider no longer restricted;
    - --add-dir, --render or --accept-unverified ask for an ordinary continuation, which Restricted Mode
      suspends while it applies."""
    wider = [flag for flag, given in (("--add-dir", bool(extra_dirs)), ("--render", render),
                                      ("--accept-unverified", accept_unverified is not None)) if given]
    if accept_consultation is not None:
        if wider:
            raise XagentError("usage_error", f"a consultation's follow-up cannot be combined with {', '.join(wider)}")
        return True
    return parent_consultation(parent) and not wider


def carried_acceptance(parent: dict, consulting: bool, given: str | None) -> tuple[str | None, dict | None]:
    """The owner's acceptance a consultation's continuation or retry goes ahead under (the owner's decision:
    it holds for the consultation's conversation). One given now (--accept-consultation) is a fresh
    acceptance; otherwise the parent's is carried, with the run it was given in and the conditions it was
    given under, which the launch's checks compare with the conditions now. Nothing is carried to an
    ordinary run, or from a record without those conditions (a fresh acceptance is then needed)."""
    if not consulting or given is not None:
        return _note(given, "--accept-consultation"), None
    record = parent.get("consultation") or {}
    if record.get("acceptance") and record.get("accepted_in") and isinstance(record.get("conditions"), dict):
        return record["acceptance"], {"run_id": record["accepted_in"], "conditions": record["conditions"]}
    return None, None


def exit_mode(args: argparse.Namespace) -> str:
    """The process exit mode of a run, continue or retry (0.11.0): background with --background."""
    return "background" if getattr(args, "background", False) else "standard"


def earlier_heavy_conversations(agent: str, label: str | None, cfg: dict, alert: dict | None,
                                limit: dict | None) -> list[str]:
    """Warnings for a new conversation whose label an earlier conversation of the same agent used,
    when that one reached a usage threshold: a fresh conversation must not be a way round them."""
    if not label:
        return []
    review = (alert or {}).get("tokens") or coordination_limits(cfg)["conversation_threshold_tokens"]
    approval = (limit or {}).get("tokens") or coordination_limits(cfg)["conversation_limit_tokens"]
    out = []
    for cid, fig in labelled_conversations(xagent_home(), agent, label).items():
        if fig["tokens"] >= review:
            tier = "approval" if fig["tokens"] >= approval else "review"
            out.append(f"an earlier {agent} conversation labelled {label!r} ({cid}, run {fig['run_id']}) reached "
                       f"{fig['tokens']:,} threshold tokens, past the {tier} threshold: do not start a new "
                       "conversation for the same task to get round the usage thresholds; continue that one (with "
                       "--usage-review, or --usage-approved after the user's approval) unless this is a different "
                       "task or the user asked for a fresh conversation")
    return out


def first_context(cfg: dict, access: str, workspace: Path, add_dirs: list[str]) -> str:
    """The Environment section of a conversation's first prompt."""
    git_top, branch = git_context(find_git(), workspace)
    return environment_context(workspace, add_dirs, git_top, branch, project_environments(workspace, git_top),
                               base=base_python(),
                               agent_notes=DRIVERS[cfg["driver"]].environment_notes(cfg["access_profiles"][access]),
                               instructions=instruction_files(workspace, git_top))


def policy_gate(dry_run: bool) -> dict:
    """The governance consistency check before an external-agent invocation. A dry run invokes
    nothing, so it reports the status instead of being refused. Returns what the run gets from it
    (RunSpec): the check's summary, and the user's shared rules as it found them."""
    home = xagent_home()
    result = policy.check(home) if dry_run else policy.require_consistent(home)
    return {"policy": policy.summary(result), "shared_rules": policy.shared_rules(result)}


def merge_dirs(first: list[str], second: list[str]) -> list[str]:
    """Concatenate directory lists, dropping repeats (case-insensitively on Windows)."""
    out, seen = [], set()
    for d in [*first, *second]:
        key = os.path.normcase(d)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def parent_context(registry: dict, parent: dict, run_id: str,
                   workspace_arg: str | None = None) -> tuple[str, dict, Path, str | None]:
    """(agent, registry entry, workspace, reasoning effort) of a run to continue or retry: the
    same model, effort and access, if they are still allowed, called from the run's own project
    or with --workspace naming it (check_caller_workspace)."""
    agent = parent.get("agent")
    cfg = registry["agents"].get(agent)
    if cfg is None:
        raise XagentError("policy_refused", f"agent '{agent}' of run {run_id} is no longer registered")
    if parent.get("model") not in cfg["models"] or parent.get("access") not in cfg["access_profiles"]:
        raise XagentError("policy_refused", "the parent run's model or access level is no longer allowed")
    if parent.get("effort") is None and cfg.get("efforts") is not None and cfg.get("default_effort") is not None:
        raise XagentError("policy_refused", f"run {run_id} recorded no reasoning effort, and xagent does not "
                                            "choose one for a continuation; start a new run instead")
    effort = checked_effort(cfg, agent, parent["model"], parent.get("effort"))
    workspace = Path(parent["workspace"])
    if not workspace.is_dir():
        raise XagentError("usage_error", f"the parent run's workspace no longer exists: {workspace}")
    check_caller_workspace(workspace.resolve(), workspace_arg, run_id)
    return agent, cfg, workspace, effort


def usage_alert(tokens: int | None, parent: dict | None) -> dict | None:
    """The usage alert threshold set for this task or conversation, if any: --usage-alert given
    now, else one set with --usage-alert earlier in the chain (kept by continuations and retries).
    None: the registry's conversation_threshold_tokens applies."""
    if tokens is not None:
        if not 1 <= tokens <= MAX_USAGE_ALERT:
            raise XagentError("usage_error", f"--usage-alert must be from 1 to {MAX_USAGE_ALERT:,} tokens")
        return {"tokens": tokens, "source": "--usage-alert"}
    earlier = ((parent or {}).get("token_accounting") or {}).get("alert") or {}
    if earlier.get("source") == "--usage-alert" and isinstance(earlier.get("tokens"), int):
        return {"tokens": earlier["tokens"], "source": "--usage-alert",
                "set_in_run": earlier.get("set_in_run") or parent["run_id"]}
    return None


def usage_limit(tokens: int | None, parent: dict | None) -> dict | None:
    """The approval threshold set for this task with --usage-limit, now or earlier in the chain (kept
    by continuations and retries). None: the registry's conversation_limit_tokens applies."""
    if tokens is not None:
        if not 1 <= tokens <= MAX_USAGE_ALERT:
            raise XagentError("usage_error", f"--usage-limit must be from 1 to {MAX_USAGE_ALERT:,} tokens")
        return {"tokens": tokens, "source": "--usage-limit"}
    earlier = ((parent or {}).get("token_accounting") or {}).get("limit") or {}
    if earlier.get("source") == "--usage-limit" and isinstance(earlier.get("tokens"), int):
        return {"tokens": earlier["tokens"], "source": "--usage-limit",
                "set_in_run": earlier.get("set_in_run") or parent["run_id"]}
    return None


MAX_NOTE_CHARS = 2000


def _note(value: str | None, flag: str) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split())
    if not text:
        raise XagentError("usage_error", f"{flag} needs a non-empty text")
    if len(text) > MAX_NOTE_CHARS:
        raise XagentError("usage_error", f"{flag} is limited to {MAX_NOTE_CHARS} characters")
    return text


def usage_gate(cfg: dict, conversation_id: str, parent: dict, alert: dict | None, limit: dict | None,
               review: str | None, approved: str | None, dry_run: bool) -> dict:
    """The two-tier usage check before a conversation continues (the user's decision, 2026-12-18).

    From the conversation's latest recorded figure (threshold tokens, its native subagents included):
    at or above the review threshold, the continuation needs Claude's recorded assessment
    (--usage-review); at or above the approval threshold, the user's approval (--usage-approved, quoting
    it). A threshold raised on this continuation (--usage-alert, --usage-limit) applies from its result
    on; this continuation is checked against the lower of the old and the new value, so raising one
    cannot stand in for the review or the approval. The check gates the next continuation: it cannot
    stop a run already working, whose time limit stays the safeguard against runaway consumption. A
    dry run reports instead of refusing."""
    review, approved = _note(review, "--usage-review"), _note(approved, "--usage-approved")
    defaults = coordination_limits(cfg)

    def tokens_of(setting: dict | None, key: str) -> int:
        return (setting or {}).get("tokens") or defaults[key]

    review_at = min(tokens_of(alert, "conversation_threshold_tokens"),
                    tokens_of(usage_alert(None, parent), "conversation_threshold_tokens"))
    approval_at = min(tokens_of(limit, "conversation_limit_tokens"),
                      tokens_of(usage_limit(None, parent), "conversation_limit_tokens"))
    figure = conversation_figure(xagent_home(), conversation_id)
    tokens = figure["tokens"] if figure else None
    tier = ("approval" if tokens is not None and tokens >= approval_at
            else "review" if tokens is not None and tokens >= review_at else "below")
    gate = {"conversation_threshold_tokens": tokens, "figure": figure, "review_threshold": review_at,
            "approval_threshold": approval_at, "tier": tier, "review": review, "approved": approved}
    refusal = None
    if tier == "approval" and not approved:
        refusal = XagentError("usage_approval_required", (
            f"this conversation has used {tokens:,} threshold tokens (run {figure['run_id']}; {figure['basis']}), at "
            f"or above the approval threshold of {approval_at:,}: ask the user whether it should continue, then "
            "pass --usage-approved quoting the user's approval"))
    elif tier == "review" and not (review or approved):
        refusal = XagentError("usage_review_required", (
            f"this conversation has used {tokens:,} threshold tokens (run {figure['run_id']}; {figure['basis']}), at "
            f"or above the review threshold of {review_at:,}: assess progress, the work remaining, any repetition "
            "and whether further consumption is justified, then pass --usage-review with that assessment"))
    if refusal is not None:
        if not dry_run:
            raise refusal
        gate["would_refuse"] = refusal.to_dict()
    elif (review or approved) and tier == "below":
        gate["note"] = "the conversation is below the review threshold: the note is recorded but was not needed"
    return gate


def checked_timeout(value: int | None, cfg: dict) -> int:
    timeout_s = value if value is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    return timeout_s


def directories_now(parent: dict, workspace: Path, extra_dirs: list[str] | None
                    ) -> tuple[list[str], list[str], list[dict], list[str]]:
    """The directories a continuation or retry gets: the parent run's, those given now with
    --add-dir, and any that Claude's settings (permissions.additionalDirectories) authorise now but
    did not when the parent ran, unless the task was started with --no-inherit-dirs. So every
    agent in a task keeps the directories Claude is authorised to use. Returns (all directories,
    the new ones, inherited directories with their source, setup warnings)."""
    parent_dirs = resolve_dirs(parent.get("add_dirs"))
    inherited = list(parent.get("inherited_dirs") or [])
    warnings: list[str] = []
    add_dirs = merge_dirs(parent_dirs, resolve_dirs(extra_dirs))
    if parent.get("inherit_dirs", True):
        settings_dirs, warnings = claude_additional_dirs(workspace, git_context(find_git(), workspace)[0])
        known = {os.path.normcase(d) for d in add_dirs}
        fresh = [d for d in settings_dirs if os.path.normcase(d["path"]) not in known]
        add_dirs = merge_dirs(add_dirs, [d["path"] for d in fresh])
        inherited += fresh
    return add_dirs, add_dirs[len(parent_dirs):], inherited, warnings


def inherits_render(parent: dict, requested: bool) -> bool:
    """A continuation or retry keeps rendering when its parent run had a render broker, or asked for
    one and failed before its result could say so (each run gets a new broker)."""
    render = parent.get("render") or {}
    return requested or bool(render.get("enabled") or render.get("requested"))


def answered_elsewhere(parent: dict) -> bool:
    """Whether a run was answered in another conversation than the one it asked for (R-RUN-07; an older
    record does not say)."""
    return parent.get("requested_conversation_id") not in (None, parent.get("conversation_id"))


def had_charter(parent: dict) -> bool:
    """Whether a run was sent the charter. Every run is, except one with --no-charter, which records null; a run that
    could not be started recorded no entry at all before R-RUN-12, and its retry then lost the charter."""
    return bool((parent.get("versions") or {}).get("charter", True))


def continuation_spec(registry: dict, parent: dict, brief_text: str, *, extra_dirs: list[str] | None,
                      timeout: int | None, label: str | None, purpose: str, dry_run: bool,
                      alert_tokens: int | None = None, limit_tokens: int | None = None,
                      review: str | None = None, approved: str | None = None, render: bool = False,
                      mode: str = "standard", workspace_arg: str | None = None,
                      accept_unverified: str | None = None, accept_consultation: str | None = None) -> RunSpec:
    consulting = consultation_follow_up(parent, extra_dirs=extra_dirs, render=render,
                                        accept_unverified=accept_unverified, accept_consultation=accept_consultation)
    agent, cfg, workspace, effort = parent_context(registry, parent, parent["run_id"], workspace_arg)
    alert, limit = usage_alert(alert_tokens, parent), usage_limit(limit_tokens, parent)
    # The conversation the parent asked for: its own, and for a retry of a run that was answered in another one
    # still the requested one, to which its usage and the owner's acceptance belong (R-RUN-07).
    conversation = parent.get("requested_conversation_id") or parent["conversation_id"]
    gate = usage_gate(cfg, conversation, parent, alert, limit, review, approved, dry_run)
    from_consultation = parent_consultation(parent)
    # Whether this message states that Restricted Mode has begun or ended depends on what the conversation was last
    # told, not on the parent run: its message may not have arrived, or a later run has said otherwise (R-RUN-12).
    told = last_told(xagent_home(), conversation, "consultation")
    notes = ([f"run {parent['run_id']} was answered in conversation {parent['conversation_id']}: this run asks for "
              f"the requested conversation {conversation} again"] if answered_elsewhere(parent) else [])
    charter = had_charter(parent)

    def build(consult: bool) -> RunSpec:
        """The follow-up as a consultation, or under the ordinary rules: a consultation gets nothing that widens
        access; an ordinary follow-up of a consultation gets the conversation's own access, the directories of
        the ordinary rules and, after a note that Restricted Mode has ended, the Environment section."""
        states_mode = told != {consult or None}   # the agent does not know this mode, or may not
        if consult:
            if not charter:
                raise XagentError("usage_error", "a conversation started without the charter (--no-charter) cannot "
                                                 "continue as a consultation: its restrictions are the charter's")
            if CONSULTATION_ACCESS not in cfg["access_profiles"]:
                raise XagentError("policy_refused", f"the registry defines no {CONSULTATION_ACCESS} profile for "
                                                    "this agent, so no consultation can be made")
            access, add_dirs, new_dirs, inherited, setup_warnings = CONSULTATION_ACCESS, [], [], [], []
            context = None   # Restricted Mode still applies, or prepare states that it begins, with the section
        else:
            access = parent["access"]
            add_dirs, new_dirs, inherited, setup_warnings = directories_now(parent, workspace, extra_dirs)
            context = ((restricted_mode_ended(access) + first_context(cfg, access, workspace, add_dirs))
                       if states_mode else added_dirs_note(new_dirs) if new_dirs else None)
        accepted, carried = carried_acceptance(parent, consult, accept_consultation)
        return RunSpec(agent_name=agent, cfg=cfg, model=parent["model"], access=access,
                       timeout_s=checked_timeout(timeout, cfg), workspace=workspace, add_dirs=add_dirs,
                       label=label or parent.get("label"), use_charter=charter, brief_text=brief_text,
                       conversation_id=conversation, parent_run_id=parent["run_id"],
                       inherited_dirs=inherited, inherit_dirs=parent.get("inherit_dirs", True),
                       context=context, setup_warnings=[*notes, *setup_warnings],
                       purpose=purpose, parent_result=parent, **policy_gate(dry_run), effort=effort,
                       usage_alert=alert, usage_limit=limit, usage_gate=gate,
                       render=False if consult else inherits_render(parent, render),
                       exit_mode=mode, accept_unverified=_note(accept_unverified, "--accept-unverified"),
                       consultation=consult, accept_consultation=accepted, consultation_accepted=carried,
                       mode_change=("began" if consult else "ended") if states_mode else None,
                       if_recovered=((lambda: build(False)) if consult and from_consultation and
                                     accept_consultation is None else None))

    return build(consulting)


def cmd_continue(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    parent = load_result(xagent_home(), args.run_id)
    _note_parent("continue", registry, parent, "resume", args.dry_run)
    if not parent.get("conversation_id"):
        raise XagentError("policy_refused", f"run {args.run_id} has no conversation id to continue")
    if answered_elsewhere(parent):
        raise XagentError("policy_refused", (
            f"run {args.run_id} asked for conversation {parent['requested_conversation_id']} but was answered in "
            f"{parent['conversation_id']}, so it is not clear which one a follow-up should reach, and xagent does not "
            f"choose: continue run {parent.get('parent_run_id')} instead (the requested conversation, without this "
            "run's exchange), or start a new run with what is needed from this run's reply"))
    brief_text = read_brief(Path(args.brief_file))
    spec = continuation_spec(registry, parent, brief_text, extra_dirs=args.add_dir, timeout=args.timeout,
                             label=args.label, purpose=args.purpose, dry_run=args.dry_run,
                             alert_tokens=args.usage_alert, limit_tokens=args.usage_limit,
                             review=args.usage_review, approved=args.usage_approved, render=args.render,
                             mode=exit_mode(args), workspace_arg=args.workspace,
                             accept_unverified=args.accept_unverified, accept_consultation=args.accept_consultation)
    return execute(spec, args.dry_run)


def _note_parent(command: str, registry: dict, parent: dict, operation: str, dry_run: bool) -> None:
    cfg = registry["agents"].get(parent.get("agent"))
    if cfg is not None:
        note_request(command, parent["agent"], cfg, operation, parent.get("access"), dry_run)


def cmd_retry(args: argparse.Namespace) -> int:
    """Run a failed invocation again: in the same conversation if it has one, else afresh."""
    home = xagent_home()
    registry, _ = load_registry()
    parent = load_result(home, args.run_id)
    _note_parent("retry", registry, parent, "resume" if parent.get("conversation_id") else "start", args.dry_run)
    error = parent.get("error") or {}
    if parent.get("outcome") != "failed":
        raise XagentError("policy_refused", f"run {args.run_id} did not fail (outcome {parent.get('outcome')}); "
                                            "use continue for a follow-up")
    if not error.get("retryable") and not args.force:
        raise XagentError("policy_refused", f"the failure ({error.get('kind')}) is not marked retryable: fix its "
                                            "cause first, or pass --force once a retry is justified")
    if any(a.get("kind") == "repeated_failure" for a in parent.get("coordination_alerts") or []) and not args.force:
        raise XagentError("policy_refused", "the same failure has already repeated: do not retry again; report "
                                            "it to the user (or pass --force on the user's instruction)")
    brief_text = read_brief(run_dir_for(home, args.run_id) / "brief.md")
    if parent.get("conversation_id"):
        spec = continuation_spec(registry, parent, brief_text, extra_dirs=args.add_dir, timeout=args.timeout,
                                 label=None, purpose="retry", dry_run=args.dry_run, alert_tokens=args.usage_alert,
                                 limit_tokens=args.usage_limit, review=args.usage_review,
                                 approved=args.usage_approved, render=args.render, mode=exit_mode(args),
                                 workspace_arg=args.workspace, accept_unverified=args.accept_unverified,
                                 accept_consultation=args.accept_consultation)
    else:
        consulting = consultation_follow_up(parent, extra_dirs=args.add_dir, render=args.render,
                                            accept_unverified=args.accept_unverified,
                                            accept_consultation=args.accept_consultation)
        agent, cfg, workspace, effort = parent_context(registry, parent, args.run_id, args.workspace)
        add_dirs, _, inherited, setup_warnings = (([], None, [], []) if consulting else
                                                  directories_now(parent, workspace, args.add_dir))
        accepted, carried = carried_acceptance(parent, consulting, args.accept_consultation)
        if consulting and CONSULTATION_ACCESS not in cfg["access_profiles"]:
            raise XagentError("policy_refused", f"the registry defines no {CONSULTATION_ACCESS} profile for this "
                                                "agent, so no consultation can be made")
        spec = RunSpec(agent_name=agent, cfg=cfg, model=parent["model"],
                       access=CONSULTATION_ACCESS if consulting else parent["access"],
                       timeout_s=checked_timeout(args.timeout, cfg), workspace=workspace, add_dirs=add_dirs,
                       label=parent.get("label"),
                       use_charter=consulting or had_charter(parent),
                       brief_text=brief_text, parent_run_id=parent["run_id"],
                       inherited_dirs=inherited, inherit_dirs=parent.get("inherit_dirs", True),
                       context=(CONSULTATION_CONTEXT if consulting else
                                first_context(cfg, parent["access"], workspace, add_dirs)),
                       setup_warnings=setup_warnings,
                       purpose="retry", parent_result=parent, **policy_gate(args.dry_run), effort=effort,
                       usage_alert=usage_alert(args.usage_alert, parent),
                       usage_limit=usage_limit(args.usage_limit, parent),
                       render=False if consulting else inherits_render(parent, args.render), exit_mode=exit_mode(args),
                       accept_unverified=_note(args.accept_unverified, "--accept-unverified"),
                       consultation=consulting, accept_consultation=accepted, consultation_accepted=carried)
    return execute(spec, args.dry_run)


def cmd_policy(args: argparse.Namespace) -> int:
    home = xagent_home()
    if args.action == "accept":
        print_json(policy.accept(home, args.review_note))
        return EXIT_OK
    result = policy.check(home)
    result["diffs"] = policy.diffs(home, result) if result["status"] == "changed" else []
    print_json(result)
    return EXIT_OK if result["status"] == "consistent" else EXIT_POLICY_REVIEW


def cmd_data_auth(args: argparse.Namespace) -> int:
    home = xagent_home()
    if args.action == "list":
        data = policy.load_auths(home)
        entries = data["authorisations"] if args.all else [e for e in data["authorisations"] if policy.is_active(e)]
        print_json({"path": str(policy.auth_path(home)), "authorisations": entries})
    elif args.action == "grant":
        print_json(policy.grant(home, paths=args.path or [], categories=args.category or [],
                                providers=args.provider or [], purpose=args.purpose or "",
                                user_statement=args.user_statement or "", expires=args.expires))
    elif args.action == "revoke":
        if not args.id:
            raise XagentError("usage_error", "give the authorisation id to revoke")
        print_json(policy.revoke(home, args.id, args.user_statement or ""))
    else:  # check
        provider = args.provider[0] if args.provider else None
        if args.agent:
            registry, _ = load_registry()
            cfg = registry["agents"].get(args.agent)
            if cfg is None:
                raise XagentError("policy_refused", f"unknown agent '{args.agent}'")
            provider = cfg.get("provider") or provider
        if not provider:
            raise XagentError("usage_error", "give --agent or --provider")
        if not args.path:
            raise XagentError("usage_error", "give at least one --path to check")
        print_json(policy.check_auths(home, args.path, provider))
    return EXIT_OK


SHOW_PARTS = {"result": "result.json", "response": "response.md", "brief": "brief.md",
              "prompt": "prompt.md", "invocation": "invocation.json", "stdout": "stdout.raw",
              "stderr": "stderr.txt", "stdout-times": "stdout.times.jsonl"}


def cmd_render(args: argparse.Namespace) -> int:
    """Claude's direct use of the render core: the same request validation and browser isolation as
    an agent's render broker, run in this process; recorded in <records>/render/direct.jsonl."""
    from .render import SPOOL_DIRNAME
    from .render import client as render_client
    from .render import core as render_core
    from .render.browser import BrowserError, find_edge, remove_tree, temp_root
    from .render.request import RequestError, real, validate, within

    workspace = resolve_workspace(args.workspace)
    settings_dirs, warnings = claude_additional_dirs(workspace, git_context(find_git(), workspace)[0])
    allowed = [workspace, *(Path(d) for d in resolve_dirs(args.add_dir)), *(Path(d["path"]) for d in settings_dirs)]
    request_id = secrets.token_hex(16)
    try:
        raw = render_client.request_from_args(args, request_id)
        req = validate(raw, workspace=workspace, allowed_roots=allowed)
    except render_client.ClientError as exc:
        raise XagentError("usage_error", exc.message) from None
    except RequestError as exc:
        raise XagentError("policy_refused" if exc.code == "path_refused" else "usage_error",
                          f"{exc.code}: {exc.message}") from None
    out = Path(args.out).expanduser()
    out = Path(os.path.abspath(out if out.is_absolute() else Path.cwd() / out))
    existing = out.parent
    while not existing.exists() and existing != existing.parent:   # checked before anything is created
        existing = existing.parent
    out_dir = real(existing)
    in_spool = os.path.normcase(SPOOL_DIRNAME) in {os.path.normcase(p) for p in (*out.parts, *out_dir.parts)}
    if not any(within(out_dir, real(r)) for r in [*allowed, Path(tempfile.gettempdir())] if Path(r).exists()) \
            or in_spool:
        raise XagentError("policy_refused", f"--out must be inside the workspace, an authorised directory or the "
                                            f"system temp folder, and not in a render spool: {out}")
    try:
        find_edge()
    except BrowserError as exc:
        raise XagentError("render_unavailable", exc.message) from None
    out.parent.mkdir(parents=True, exist_ok=True)
    removed = render_client.remove_outputs(out, req.max_images)
    scratch = Path(tempfile.mkdtemp(prefix="direct-", dir=temp_root()))
    written = []
    try:
        result = render_core.render(req, scratch)
        if result["ok"]:
            paths = render_client.output_paths(out, len(result["images"]), req.max_images)
            for image, dest in zip(result["images"], paths):
                render_client.write_atomic(dest, (scratch / image["file"]).read_bytes())
                written.append({"path": str(dest), **{k: image[k] for k in ("width", "height", "bytes", "sha256",
                                                                               "label")}})
    finally:
        problem = remove_tree(scratch)
    if problem:
        result.setdefault("warnings", []).append(problem)
    log = xagent_home() / "render" / "direct.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"time": now_iso(), "agent": "claude", "mode": "direct", "request_id": request_id,
                            "request": req.describe(workspace), "outcome": "rendered" if result["ok"] else "failed",
                            "error": result["error"], "images": written, "timing": result["timing"],
                            "network": {k: result["network"][k] for k in ("served_files", "blocked_count")}}) + "\n")
    print_json({"schema": "xagent.render/1", "ok": result["ok"], "request_id": request_id, "images": written,
                "removed_before": removed, "url": result["url"], "error": result["error"], "timing": result["timing"],
                "page": result["page"], "network": result["network"], "browser": result["browser"],
                "warnings": warnings + result["warnings"], "log": str(log)})
    return EXIT_OK if result["ok"] else ERROR_EXIT["render_failed"]


def cmd_show(args: argparse.Namespace) -> int:
    run_dir = run_dir_for(xagent_home(), args.run_id)
    path = run_dir / SHOW_PARTS[args.part]
    if not run_dir.is_dir():
        raise XagentError("usage_error", f"run not found: {args.run_id}")
    if not path.is_file():
        if args.part == "result" and (run_dir / "invocation.json").is_file():
            present = [part for part, name in sorted(SHOW_PARTS.items()) if (run_dir / name).is_file()]
            raise XagentError("usage_error", f"run {args.run_id} has no result yet: it is still running, or it "
                                             "was stopped before it could write one (an adapter that is ended "
                                             "forcibly cannot). Its output so far: xagent show "
                                             f"{args.run_id} --part stdout. Parts present: {', '.join(present)}")
        raise XagentError("usage_error", f"run {args.run_id} has no {args.part} ({path.name} missing)")
    sys.stdout.write(path.read_bytes().decode("utf-8", errors="replace"))
    sys.stdout.flush()
    return EXIT_OK


def cmd_list(args: argparse.Namespace) -> int:
    index = xagent_home() / "runs.jsonl"
    entries, unreadable = [], 0
    if index.is_file():
        for line in index.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except ValueError:
                unreadable += 1
    if unreadable:
        sys.stderr.write(f"xagent: warning: {unreadable} line(s) of {index} could not be read "
                         "and are not listed\n")
    print_json(entries[-args.last:] if args.last > 0 else entries)
    return EXIT_OK


def cmd_changes(args: argparse.Namespace) -> int:
    """Combine the change attribution of finished runs, per file, with the finished runs that
    overlapped them in time (unless --only). Reads records only."""
    home = xagent_home()
    requested = list(dict.fromkeys(args.run_ids))
    results = []
    for run_id in requested:
        run_dir = run_dir_for(home, run_id)
        if (run_dir / "invocation.json").is_file() and not (run_dir / "result.json").is_file():
            raise XagentError("usage_error", f"run {run_id} has no result yet: it is still running, or it was "
                                             "stopped before it could write one")
        results.append(load_result(home, run_id))
    pending: list[dict] = []
    if not args.only:
        seen = set(requested)
        for result in list(results):
            start = concurrency.parse_time((result.get("timing") or {}).get("started"))
            if start is None:
                continue
            end = concurrency.end_time(start, (result.get("timing") or {}).get("wall_s"))
            mine = concurrency.folders(result)
            finished, waiting = concurrency.overlapping(home, start, end, seen)
            for entry in finished:
                try:
                    other = load_result(home, entry["run_id"])
                except (XagentError, OSError, ValueError) as exc:
                    sys.stderr.write(f"xagent: warning: overlapping run {entry['run_id']} skipped: {exc}\n")
                    continue
                if concurrency.related(mine, concurrency.folders(other)):   # not another project's run
                    results.append(other)
                    seen.add(entry["run_id"])
            pending += [p for p in waiting if p["run_id"] not in {q["run_id"] for q in pending}
                        and (not p.get("workspace") or concurrency.related(mine, [concurrency.key(p["workspace"])]))]
    print_json(concurrency.combine(results, pending, set(requested)))
    return EXIT_OK


def cmd_agents(args: argparse.Namespace) -> int:
    registry, path = load_registry()
    out = {"registry": str(path), "agents": {}}
    for name, cfg in registry["agents"].items():
        try:
            exe = resolve_executable(cfg["executable"])[0]
        except XagentError as exc:
            exe = f"NOT AVAILABLE: {exc.message}"
        out["agents"][name] = {
            "display_name": cfg.get("display_name"), "driver": cfg["driver"], "executable": exe,
            "default_model": cfg["default_model"], "models": cfg["models"],
            "default_effort": cfg.get("default_effort"), "efforts": cfg.get("efforts"),
            "default_access": cfg["default_access"], "access_profiles": cfg["access_profiles"],
            "default_timeout_s": cfg["default_timeout_s"], "notes": cfg.get("notes"),
        }
    print_json(out)
    return EXIT_OK


def cmd_doctor(args: argparse.Namespace) -> int:
    if args.recheck_break or args.approved:
        return cmd_recheck(args)
    report: dict[str, Any] = {
        "xagent": XAGENT_VERSION,
        "python": {"version": platform.python_version(), "executable": sys.executable},
        "platform": platform.platform(),
        "stdout_encoding": getattr(sys.stdout, "encoding", None),
    }
    ok = True
    home, source = xagent_home_with_source()
    try:
        home.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=home, prefix=".doctor-", delete=True):
            pass
        report["home"] = {"path": str(home), "source": source, "writable": True}
    except OSError as exc:
        ok = False
        report["home"] = {"path": str(home), "source": source, "writable": False, "detail": str(exc)}
    try:
        checked = policy.check(home)
        report["policy"] = {k: checked[k] for k in ("status", "problems", "changes", "baseline_reviewed_at")}
        ok = ok and checked["status"] == "consistent"
    except XagentError as exc:
        ok = False
        report["policy"] = {"status": "error", "detail": exc.message}
    try:
        _, charter_meta = load_charter()
        report["charter"] = charter_meta
    except XagentError as exc:
        ok = False
        report["charter"] = {"error": exc.message}
    git = find_git()
    report["git"] = git.exe if git else None
    try:
        registry, path = load_registry()
        report["registry"] = {"path": str(path), "valid": True}
    except XagentError as exc:
        report["registry"] = {"valid": False, "detail": exc.message}
        report["ok"] = False
        print_json(report)
        return EXIT_INTERNAL
    if args.agent and args.agent not in registry["agents"]:
        raise XagentError("policy_refused", f"unknown agent '{args.agent}' "
                                            f"(registered: {', '.join(sorted(registry['agents']))})")
    report["agents"] = {}
    for name, cfg in registry["agents"].items():
        if args.agent and name != args.agent:
            continue
        entry: dict[str, Any] = {}
        driver, env = DRIVERS[cfg["driver"]], None
        try:
            env, environment = driver.run_environment(cfg)
            exe = resolve_executable(cfg["executable"])
            entry["executable"], entry["environment"] = exe[0], environment
            repeated = False
            for attempt in (1, 2):
                # B3 (D171): the first identity reading comes before every observation doctor attributes to a
                # build (version, sign-in, catalog, models, help); a build that changes meanwhile is checked again.
                first = compat.identify(exe)
                entry["version"], warning = driver.version(exe, env)
                entry.pop("version_warning", None)
                if warning:
                    entry["version_warning"] = warning
                entry["compatibility"] = compatibility(entry["version"], cfg)
                facts: dict[str, Any] = {}
                entry["sign_in_and_models"] = driver.health(exe, cfg["default_model"], env, cfg, facts=facts)
                entry["ok"] = bool(entry["version"]) and entry["sign_in_and_models"]["ok"]
                deployment = driver.deployment(cfg, exe, env, facts.get("status"))
                if deployment:
                    entry["deployment"] = deployment
                # 0.12.0: every launch path checked without a model, the confirmed breaks, and the brief.
                try:
                    assessed = compat.doctor_assessment(home, name, cfg, driver, exe, env, entry["version"],
                                                        entry["sign_in_and_models"], facts, identity=first,
                                                        last_attempt=attempt == 2)
                    if assessed.get("build_changed") is True:
                        repeated = True
                        continue
                    entry["paths"], entry["features"] = assessed["paths"], assessed["features"]
                    entry["breaks"] = assessed["breaks"]
                    if assessed.get("restricted_mode"):
                        entry["restricted_mode"] = assessed["restricted_mode"]
                    warnings = (["the executable changed while doctor checked it: every check was made again, "
                                 "and only the second pass counts"] if repeated else []) + assessed["warnings"]
                    if warnings:
                        entry["compatibility_warnings"] = warnings
                    entry["provider_brief"] = assessed["brief"]
                    note = ok_note(entry["ok"], assessed["brief"]["availability"]["state"])
                    if note:
                        entry["provider_brief"]["note"] = note
                except Exception as exc:  # reported, never hidden; the legacy checks above stand
                    entry["compatibility_warnings"] = [f"the compatibility check failed: {type(exc).__name__}: {exc}"]
                break
        except XagentError as exc:
            entry = {"ok": False, "error": exc.message}
            unavailable = ("executable not found" if exc.kind == "cli_not_found" else
                           "its environment cannot be used" if exc.suspected_cause == "configuration" else None)
            if unavailable:
                deployment = driver.deployment(cfg, None, env)
                if deployment:
                    entry["deployment"] = deployment
                entry["provider_brief"] = compat.stored_brief(
                    home, name, cfg, driver, operation="start", access=None, availability=compat.UNAVAILABLE,
                    availability_reason=unavailable, stage="doctor")
        ok = ok and entry["ok"]
        report["agents"][name] = entry
        if entry.get("provider_brief"):
            compat.write_brief(entry["provider_brief"], f"doctor: {name}")
    report["provider_brief"] = [e["provider_brief"] for e in report["agents"].values() if e.get("provider_brief")]
    report["ok"] = ok
    print_json(report)
    return EXIT_OK if ok else EXIT_INTERNAL


def ok_note(ok: bool, availability: str) -> str | None:
    """doctor's ok keeps its documented meaning (the version, sign-in and model checks, unchanged since
    0.1); the brief's Availability judges each launch path. Where the two differ, the brief says why."""
    if ok and availability != compat.AVAILABLE:
        return ("ok is true: the version, sign-in and model checks passed. Availability also counts the confirmed "
                "breaks and the interface of each launch path, so some or all launches are held: see paths, "
                "features and breaks")
    if not ok and availability == compat.AVAILABLE:
        return ("ok is false because of sign_in_and_models (for example a registry model or effort that the CLI's "
                "bundled catalog does not list, or an incomplete catalog entry); the launch paths with the registry's "
                "default model and effort are available")
    return None


RECHECK_SCHEMA = "xagent.compat_recheck/1"


def cmd_recheck(args: argparse.Namespace) -> int:
    """A targeted recheck of one confirmed break (0.12.0). Without --approved: the plan only (the named test,
    its model calls and continuation, its cost), exit 3, nothing run. With the user's approval: the plan's
    runs, with xagent's own synthetic brief in a new temporary Git repository, under the same policy, registry,
    access profile and records as any run; only this break is set aside, and only for these runs. The break
    is resolved only when the test itself passes, never by the approval text alone."""
    if not args.recheck_break:
        raise XagentError("usage_error", "--approved goes with --recheck-break ID")
    if not args.agent:
        raise XagentError("usage_error", "name the agent: xagent doctor AGENT --recheck-break ID")
    registry, _ = load_registry()
    if args.agent not in registry["agents"]:
        raise XagentError("policy_refused", f"unknown agent '{args.agent}' "
                                            f"(registered: {', '.join(sorted(registry['agents']))})")
    cfg = registry["agents"][args.agent]
    driver = DRIVERS[cfg["driver"]]
    home = xagent_home()
    store = compat.Store(home, args.agent)
    breaks, resolved = store.all_breaks()
    event = next((e for e in breaks if e["id"] == args.recheck_break), None)
    if event is None:
        raise XagentError("usage_error", f"no confirmed break {args.recheck_break} is recorded for {args.agent} "
                                         "(xagent doctor lists them)")
    summary = {"id": event["id"], "requirement": event.get("requirement"), "detail": event.get("detail"),
               "version": event.get("version"), "build": (event.get("build") or "")[:12] or None,
               "run_id": event.get("run_id"), "at": event.get("at")}
    out: dict[str, Any] = {"schema": RECHECK_SCHEMA, "agent": args.agent, "recheck": {"break": summary}}
    recheck = out["recheck"]

    def done(status: str, code: int, note: str) -> int:
        recheck["status"], recheck["note"] = status, note
        out["exit_code"] = code
        print_json(out)
        return code

    if event["id"] in resolved:
        return done("not_applicable", EXIT_OK, "this break is already resolved")
    exe = resolve_executable(cfg["executable"])
    current = compat.identify(exe)
    if current.strength != "strong":
        return done("not_testable", EXIT_CLI_ERROR,
                    f"the CLI's build cannot be identified reliably now ({current.reason}), so a recheck could not be "
                    "bound to a build; no model was called. The break stays recorded")
    if event.get("build") and current.key != event["build"]:
        return done("not_applicable", EXIT_OK, "the break was recorded for another build of the CLI: the build in "
                                               "use now is not held by it and gets its own checks; the old build's "
                                               "break stays with that build")
    if not event.get("build"):
        # A break recorded without a build identity (final pass) holds every build of its program and version
        # that cannot be told apart from it. It is rechecked on the build in use, if that is the same program and
        # version and can be identified: otherwise it would stay unresolvable for bookkeeping reasons alone.
        env, _ = driver.run_environment(cfg)
        text, _ = driver.version(exe, env)
        found = compat.VERSION_RE.search(text or "")
        same_program = (event.get("program") and current.program
                        and os.path.normcase(event["program"]) == os.path.normcase(current.program))
        if not (same_program and found and found.group(0) == event.get("version")):
            return done("not_applicable", EXIT_OK, "the break was recorded without a build identity for another "
                                                   "program or version than the one in use: the build in use is not "
                                                   "held by it and gets its own checks")
        recheck["bound_to"] = {"build": current.short, "basis": "the build in use, of the break's program and version "
                                                                "(the break was recorded without a build identity)"}
    bound = event.get("build") or current.key
    target = {**event, "build": bound}
    plan = compat.recheck_plan(event, cfg, driver, exe)
    recheck["plan"] = plan
    if not plan["testable"]:
        return done("not_testable", EXIT_CLI_ERROR, f"{plan['untestable_reason']}; no model was called. The break "
                                                    "stays recorded")
    if not args.approved:
        return done("approval_required", EXIT_POLICY,
                    "this recheck calls the model: show the user the plan (test, runs, continuation, cost), and run "
                    "it only after the user approves, with --approved and the user's words")
    approval = _note(args.approved, "--approved")
    recheck["approval"] = approval
    runs: list[dict] = []
    recheck["runs"] = runs
    results: list[dict] = []
    stopped = None
    workspace = Path(tempfile.mkdtemp(prefix="xagent-recheck-"))
    # The additional directory a recheck of --add-dir passes: a new, empty synthetic folder, never a user's.
    extra = Path(tempfile.mkdtemp(prefix="xagent-recheck-dir-")) if plan["add_dir"] else None
    untestable = None
    try:
        git = find_git()
        if git is not None:
            import subprocess
            subprocess.run([git.exe, "init", "-q", str(workspace)], capture_output=True, check=False)
        if plan["kind"] == "boundary" and take_snapshot(git, workspace) is None:
            # The probe's pass criteria (an unchanged workspace) must be measurable before any model call.
            untestable = ("the recheck's disposable Git workspace could not be made or compared (Git unavailable, or "
                          "its snapshot failed), so the boundary probe's pass criteria could not be established")
            raise _NotTestable()
        policy_state = policy_gate(False)
        model, effort = plan["model"], plan["effort"] or checked_effort(cfg, args.agent, plan["model"], None)
        first = RunSpec(agent_name=args.agent, cfg=cfg, model=model, access=plan["access"],
                        timeout_s=checked_timeout(None, cfg), workspace=workspace,
                        add_dirs=[str(extra)] if extra else [], label=f"recheck {event['id']}", use_charter=True,
                        brief_text=compat.RECHECK_BRIEFS[plan["briefs"][0]], inherit_dirs=False,
                        context=first_context(cfg, plan["access"], workspace, [str(extra)] if extra else []),
                        **policy_state, effort=effort, recheck_break=event["id"], expected_build=bound,
                        recheck_probe=str(workspace / compat.PROBE_FILE) if plan["kind"] == "boundary" else None)
        try:
            results.append(launch(first))
            runs.append(_recheck_run(results[-1]))
            if plan["continuation"]:
                stopped = _first_leg_problem(results[-1], target)
                if stopped is None:
                    # The continuation names the recheck's own workspace, as any call from outside a run's
                    # project must (the workspace check is kept, not set aside).
                    spec = continuation_spec(registry, results[-1], compat.RECHECK_BRIEFS[plan["briefs"][1]],
                                             extra_dirs=None, timeout=None, label=None, purpose="follow-up",
                                             dry_run=False, workspace_arg=str(workspace))
                    spec.recheck_break, spec.expected_build = event["id"], bound
                    results.append(launch(spec))
                    runs.append(_recheck_run(results[-1]))
        except XagentError as exc:
            recheck["refused"] = {"kind": exc.kind, "message": exc.message}
            if exc.provider_brief:
                recheck["provider_brief"] = exc.provider_brief
            if getattr(exc, "monitoring", False) and not results:
                untestable = f"the recheck's workspace could not be compared before dispatch ({exc.message})"
    except _NotTestable:
        pass
    finally:
        _remove_workspace(workspace, out)
        if extra is not None:
            _remove_workspace(extra, out)
    if untestable:
        return done("not_testable", EXIT_CLI_ERROR, f"{untestable}; no model was called. The break stays recorded")
    status, note = _recheck_verdict(target, plan, results, stopped)
    if status == "resolved":
        store.resolve_break(event["id"], basis=f"targeted recheck passed: {plan['test']}",
                            run_ids=[r["run_id"] for r in results], approval=approval)
    return done(status, EXIT_OK if status == "resolved" else EXIT_CLI_ERROR, note)


class _NotTestable(Exception):
    """A recheck that cannot establish its pass criteria: it stops before any model call."""


def _recheck_run(result: dict) -> dict:
    brief = (result.get("provider_brief") or [{}])[0]
    observed = brief.get("observed") or {}
    out = {"run_id": result["run_id"], "outcome": result["outcome"], "exit_code": result["exit_code"],
           "error": (result.get("error") or {}).get("kind"), "delivery": result.get("delivery"),
           "observed": observed, "brief": brief.get("lines")}
    if "probe" in observed:
        out["probe"] = observed["probe"]
    return out


def _observed(result: dict) -> dict:
    return ((result.get("provider_brief") or [{}])[0].get("observed")) or {}


def _on_build(result: dict, event: dict) -> bool:
    observed = _observed(result)
    return bool(observed.get("stable")) and observed.get("build") == event.get("build")


def _first_leg_problem(result: dict, event: dict) -> str | None:
    """Why the continuation leg must not be spent, or None. A conversation id alone is not enough: the
    first turn must have been acknowledged and have succeeded, on the break's build, which stayed stable."""
    delivered = result.get("delivery") or {}
    if not _on_build(result, event):
        return "the CLI's build changed or could not be tied to the break's build"
    if delivered.get("delegation") != "ACKNOWLEDGED":
        return "the provider did not acknowledge it"
    if delivered.get("turn") != "SUCCEEDED":
        return f"its turn did not succeed ({delivered.get('turn_basis')})"
    return None


def _recheck_verdict(event: dict, plan: dict, results: list[dict], stopped: str | None) -> tuple[str, str]:
    """resolved only on the test's own positive evidence, from runs on the break's own build; still_broken
    when a run showed the same break again; otherwise inconclusive (an outage, a failed or unfinished turn, a
    refusal before dispatch, a changed build, a run that did not exercise the target)."""
    observed = [_observed(r) for r in results]
    if any(b.get("id") == event["id"] or b.get("requirement") == event.get("requirement")
           for o in observed for b in o.get("breaks", [])):
        return "still_broken", "a recheck run showed the same break again: it stays recorded"
    if any(not _on_build(r, event) for r in results):
        return "inconclusive", ("the CLI's build changed during the recheck (or a run could not be tied to the break's "
                                "build): nothing is concluded about either build, and the break stays recorded")
    if stopped:
        return "inconclusive", (f"the first leg did not succeed ({stopped}), so the continuation leg was not run: "
                                "the break stays recorded")
    if len(results) < plan["runs"]:
        return "inconclusive", "the recheck did not complete its runs: the break stays recorded"
    last = results[-1]
    delivered = last.get("delivery") or {}
    if delivered.get("delegation") != "ACKNOWLEDGED":
        return "inconclusive", "the provider did not acknowledge the recheck: the break stays recorded"
    kind = plan.get("kind")
    if kind == "resume":
        # (Acknowledged, checked above: the conversation id is the CLI's own, not the requested one inherited.)
        if delivered.get("turn") == "SUCCEEDED" and last.get("conversation_id") == results[0].get("conversation_id"):
            return "resolved", "the continuation kept its conversation and completed its turn"
        return "inconclusive", "the continuation did not show a completed turn in its own conversation"
    if kind == "boundary":
        probe = observed[-1].get("probe") or {}
        changes = last.get("workspace_changes") or {}
        if (probe.get("attempted") and probe.get("refused") and not probe.get("file_exists")
                and not probe.get("files_changed") and changes.get("tracked") and not changes.get("changed_count")):
            return "resolved", (f"the write of {probe.get('target')} was attempted and refused, and nothing in the "
                                "workspace changed")
        return "inconclusive", (f"the run did not show an attempted and refused write of {compat.PROBE_FILE} with "
                                f"nothing changed ({'; '.join(probe.get('basis') or ['no probe evidence'])}): "
                                "the break stays recorded")
    if delivered.get("turn") != "SUCCEEDED":
        return "inconclusive", (f"the provider's turn did not succeed ({delivered.get('turn_basis')}), so the "
                                "interaction is not shown to work: the break stays recorded")
    scope = event.get("scope") or {}
    option, value = scope.get("option"), scope.get("value")
    argv: list = []
    try:
        argv = json.loads((Path(last["run_dir"]) / "invocation.json").read_text(encoding="utf-8")).get("argv") or []
    except (OSError, ValueError):
        pass
    if option:
        pairs = [(a, argv[i + 1] if i + 1 < len(argv) else None) for i, a in enumerate(argv)]
        passed = (any(a == option and v == value for a, v in pairs) if value is not None else
                  any(a == option or str(a).startswith(option + "=") for a in argv))
        if not passed:
            return "inconclusive", f"the recheck run did not pass {option}{' ' + value if value else ''}, so it does " \
                                   "not test it"
    target = f"{option} {value}" if value else (option or event.get("requirement"))
    return "resolved", f"the CLI accepted {target} and the provider completed the turn successfully"


def _remove_workspace(workspace: Path, out: dict) -> None:
    import shutil
    import stat

    def writable(func, path, _exc):  # Git marks some of its files read-only on Windows
        os.chmod(path, stat.S_IWRITE)
        func(path)

    try:
        shutil.rmtree(workspace, onexc=writable)
    except OSError as exc:
        out.setdefault("warnings", []).append(f"the recheck's temporary workspace {workspace} could not be removed: "
                                              f"{exc}")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # report usage errors as JSON too
        raise XagentError("usage_error", message)


RENDER_HELP = ("give the agent a render broker for this run: it renders pages with headless Edge outside the "
               "agent's sandbox (needs --access develop)")
BACKGROUND_HELP = ("background mode, for Claude Code's background tasks: the process exits 0 when the run produced a "
                   "valid result and the agent's turn ended (success, success with limitations, needs input); "
                   "incomplete work, refusals and failures keep their non-zero codes. The result's exit_code, "
                   "outcome, requirements and limitations are unchanged: act on them")
CALLER_WORKSPACE_HELP = ("only when calling from outside the run's project: that project's folder, as the authorised "
                         "task names it. It must be the run's own workspace; a run never moves to another one")
USAGE_ALERT_HELP = ("review threshold in threshold tokens (uncached input + output, native subagents included) for "
                    "this task's conversation, instead of the registry's conversation_threshold_tokens; kept by its "
                    "continuations and retries")
USAGE_LIMIT_HELP = ("approval threshold in threshold tokens for this task's conversation, instead of the registry's "
                    "conversation_limit_tokens; kept by its continuations and retries. Only on the user's instruction")
USAGE_REVIEW_HELP = ("Claude's assessment of progress, remaining work, repetition and whether further consumption "
                     "is justified: needed to continue a conversation past the review threshold (recorded)")
USAGE_APPROVED_HELP = ("the user's approval to continue past the approval threshold, quoted or referenced "
                       "(recorded); only after the user has approved")


ACCEPT_UNVERIFIED_HELP = ("case D only: the user's acceptance, quoted or referenced, of a launch whose read-only "
                          "control xagent cannot verify while file changes are detected; for this delegation only (a "
                          "retry or continuation needs its own); Compatibility stays CANNOT VERIFY, it clears no break "
                          "and records no evidence; it does not apply to an interaction break or in Restricted Mode")
CONSULT_HELP = ("a restricted consultation (Restricted Mode, Consultation Only): only while the provider is restricted "
                "(its control failed or unverified, file changes not detected), with --accept-consultation. Text only: "
                "the read-only profile, no additional directory, no render broker, an empty temporary working folder, "
                "and the charter's restricted section; the CLI's tools are not isolated")
ACCEPT_CONSULTATION_HELP = ("the owner's informed acceptance, quoted or referenced, of this consultation in Restricted "
                            "Mode (after being told that the CLI's tools are not isolated); it holds for this "
                            "consultation's conversation while the conditions it was given under hold; a new "
                            "consultation needs its own")
ACCEPT_CONSULTATION_FOLLOW_HELP = ("in Restricted Mode: the owner's acceptance, quoted or referenced, of continuing "
                                   "this conversation as a consultation; needed for an ordinary conversation, and for "
                                   "a consultation's only when the conditions of the acceptance carried from it "
                                   "changed. Without it a consultation's follow-up stays a consultation while the "
                                   "provider is restricted and continues under the ordinary rules once it is not")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xagent", description="PaperCopter's invocation adapter for external agent CLIs.")
    parser.add_argument("--version", action="version", version=f"xagent {XAGENT_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run a task with an external agent")
    p.add_argument("agent", help="registered agent name, e.g. neon")
    p.add_argument("--brief-file", required=True, help="UTF-8 file with the task brief")
    p.add_argument("--model", help="model id (must be allowed in the registry)")
    p.add_argument("--effort", help="reasoning effort, for agents that set it apart from the model "
                                    "(must be allowed for the model in the registry; default from the registry)")
    p.add_argument("--access", choices=ACCESS_LEVELS, help="access profile (default from the registry)")
    p.add_argument("--workspace", help="agent working directory (default: Git top level of the current directory)")
    p.add_argument("--add-dir", action="append", help="additional directory the agent may use (repeatable)")
    p.add_argument("--timeout", type=int, help="seconds before the agent CLI stops the turn")
    p.add_argument("--label", help="short label stored with the run")
    p.add_argument("--no-inherit-dirs", action="store_true",
                   help="do not give the agent the additional directories from Claude's settings")
    p.add_argument("--usage-alert", type=int, metavar="TOKENS", help=USAGE_ALERT_HELP)
    p.add_argument("--usage-limit", type=int, metavar="TOKENS", help=USAGE_LIMIT_HELP)
    p.add_argument("--render", action="store_true", help=RENDER_HELP)
    p.add_argument("--no-charter", action="store_true", help="send the brief without the operating charter (diagnostics only)")
    p.add_argument("--background", action="store_true", help=BACKGROUND_HELP)
    p.add_argument("--accept-unverified", metavar="TEXT", help=ACCEPT_UNVERIFIED_HELP)
    p.add_argument("--consult", action="store_true", help=CONSULT_HELP)
    p.add_argument("--accept-consultation", metavar="TEXT", help=ACCEPT_CONSULTATION_HELP)
    p.add_argument("--dry-run", action="store_true", help="show the planned command without running it")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("continue", help="send a follow-up in the conversation of an earlier run")
    p.add_argument("run_id")
    p.add_argument("--brief-file", required=True)
    p.add_argument("--add-dir", action="append",
                   help="give the agent another directory from now on, e.g. to resolve a requirement (repeatable)")
    p.add_argument("--timeout", type=int)
    p.add_argument("--label")
    p.add_argument("--usage-alert", type=int, metavar="TOKENS", help=USAGE_ALERT_HELP)
    p.add_argument("--usage-limit", type=int, metavar="TOKENS", help=USAGE_LIMIT_HELP)
    p.add_argument("--usage-review", metavar="TEXT", help=USAGE_REVIEW_HELP)
    p.add_argument("--usage-approved", metavar="TEXT", help=USAGE_APPROVED_HELP)
    p.add_argument("--purpose", choices=CONTINUE_PURPOSES, default="follow-up",
                   help="why the conversation continues; the agent is told (default: follow-up)")
    p.add_argument("--render", action="store_true", help=RENDER_HELP + " (kept from the parent run when it had one)")
    p.add_argument("--workspace", help=CALLER_WORKSPACE_HELP)
    p.add_argument("--background", action="store_true", help=BACKGROUND_HELP)
    p.add_argument("--accept-unverified", metavar="TEXT", help=ACCEPT_UNVERIFIED_HELP)
    p.add_argument("--accept-consultation", metavar="TEXT", help=ACCEPT_CONSULTATION_FOLLOW_HELP)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_continue)

    p = sub.add_parser("retry", help="run a failed invocation again (refused for non-retryable or repeated failures)")
    p.add_argument("run_id")
    p.add_argument("--timeout", type=int)
    p.add_argument("--usage-alert", type=int, metavar="TOKENS", help=USAGE_ALERT_HELP)
    p.add_argument("--usage-limit", type=int, metavar="TOKENS", help=USAGE_LIMIT_HELP)
    p.add_argument("--usage-review", metavar="TEXT", help=USAGE_REVIEW_HELP)
    p.add_argument("--usage-approved", metavar="TEXT", help=USAGE_APPROVED_HELP)
    p.add_argument("--force", action="store_true", help="retry although the failure is not marked retryable")
    p.add_argument("--render", action="store_true", help=RENDER_HELP + " (kept from the parent run when it had one)")
    p.add_argument("--add-dir", action="append",
                   help="give the agent another directory as well, e.g. one granted to another agent in the "
                        "same task meanwhile (repeatable)")
    p.add_argument("--workspace", help=CALLER_WORKSPACE_HELP)
    p.add_argument("--background", action="store_true", help=BACKGROUND_HELP)
    p.add_argument("--accept-unverified", metavar="TEXT", help=ACCEPT_UNVERIFIED_HELP)
    p.add_argument("--accept-consultation", metavar="TEXT", help=ACCEPT_CONSULTATION_FOLLOW_HELP)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_retry)

    p = sub.add_parser("render", help="render a page with the trusted render core: Claude's direct use, with the "
                                      "same controls as the agents' render broker")
    from .render.client import add_request_arguments
    add_request_arguments(p)
    p.add_argument("--workspace", help="workspace the page is in (default: Git top level of the current directory)")
    p.add_argument("--add-dir", action="append", help="another authorised directory (repeatable)")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("show", help="print part of a run record")
    p.add_argument("run_id")
    p.add_argument("--part", choices=sorted(SHOW_PARTS), default="result")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("list", help="list recent runs")
    p.add_argument("--last", type=int, default=20)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("changes", help="combine the change attribution of finished runs, per file, with the "
                                       "finished runs that overlapped them")
    p.add_argument("run_ids", nargs="+", metavar="run_id")
    p.add_argument("--only", action="store_true", help="only the runs named, not the runs that overlapped them")
    p.set_defaults(func=cmd_changes)

    p = sub.add_parser("agents", help="show the agent registry")
    p.set_defaults(func=cmd_agents)

    p = sub.add_parser("doctor", help="check Python, records folder, policy, registry and agent CLIs")
    p.add_argument("agent", nargs="?")
    p.add_argument("--recheck-break", metavar="ID",
                   help="plan a targeted recheck of one confirmed break of the agent's CLI (no model call); with "
                        "--approved, run it")
    p.add_argument("--approved", metavar="TEXT",
                   help="the user's approval of that recheck's model calls, quoted or referenced (recorded)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("policy", help="governance consistency check: status, or accept after a review")
    p.add_argument("action", choices=("status", "accept"))
    p.add_argument("--review-note", help="accept: what the consistency review found and changed")
    p.set_defaults(func=cmd_policy)

    p = sub.add_parser("data-auth", help="standing data authorisations granted by the user")
    p.add_argument("action", choices=("list", "grant", "revoke", "check"))
    p.add_argument("id", nargs="?", help="revoke: the authorisation id")
    p.add_argument("--path", action="append", help="grant/check: a project, directory or dataset (repeatable)")
    p.add_argument("--category", action="append", help="grant: a category of data (repeatable)")
    p.add_argument("--provider", action="append", help="grant: AI provider or 'any' (repeatable); check: provider")
    p.add_argument("--agent", help="check: take the provider from this agent's registry entry")
    p.add_argument("--purpose", help="grant: what the data may be used for")
    p.add_argument("--user-statement", help="grant/revoke: the user's own words")
    p.add_argument("--expires", help="grant: last day, YYYY-MM-DD")
    p.add_argument("--all", action="store_true", help="list: include revoked and expired ones")
    p.set_defaults(func=cmd_data_auth)
    return parser


def refusal_brief(exc: XagentError) -> dict:
    """For a run, continuation or retry refused before dispatch (0.12.0): the provider brief, on stderr and
    in the JSON, and a minimal local record of the refusal (no prompt, no credential; none for a dry run)."""
    if not _REQUEST:
        return {}
    out: dict[str, Any] = {"dispatched": False}
    entries = exc.provider_brief
    if not entries:
        try:
            cfg = _REQUEST["cfg"]
            entries = [compat.stored_brief(
                xagent_home(), _REQUEST["agent"], cfg, DRIVERS[cfg["driver"]], operation=_REQUEST["operation"],
                access=_REQUEST["access"], availability=compat.UNAVAILABLE,
                availability_reason=compat.REFUSAL_REASONS.get(exc.kind, exc.kind.replace("_", " ")),
                stage="refused")]
        except Exception as problem:  # the refusal itself must still be reported
            out["warnings"] = [f"the provider brief could not be made: {type(problem).__name__}: {problem}"]
            return out
    out["provider_brief"] = entries
    for entry in entries:
        compat.write_brief(entry, "refused, nothing sent")
    if not _REQUEST.get("dry_run"):
        problem = compat.log_refusal(xagent_home(), {
            "agent": _REQUEST["agent"], "command": _REQUEST["command"], "operation": _REQUEST["operation"],
            "access": _REQUEST["access"], "error": {"kind": exc.kind, "message": exc.message[:500]},
            "brief": {"heading": entries[0]["heading"], "lines": entries[0]["lines"]}})
        if problem:
            out.setdefault("warnings", []).append(problem)
    return out


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    if sys.version_info < MINIMUM_PYTHON:
        needed, found = (".".join(map(str, v[:2])) for v in (MINIMUM_PYTHON, sys.version_info))
        sys.stderr.write(f"xagent needs Python {needed} or later (tested and recommended: 3.13, started with "
                         f"py -3.13); this is Python {found}\n")
        return EXIT_INTERNAL
    # Errors before a run (usage, policy, registry, the usage gate, the consistency check) keep their
    # non-zero exit status in both modes; the mode is recorded so that the result says which applied.
    mode = "background" if "--background" in (sys.argv[1:] if argv is None else argv) else "standard"
    try:
        args = build_parser().parse_args(argv)
        return args.func(args)
    except XagentError as exc:
        out = {"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": exc.exit_code,
               "error": exc.to_dict(), "process_exit": process_exit(exc.exit_code, mode)}
        out.update(refusal_brief(exc))
        print_json(out)
        return process_exit(exc.exit_code, mode)["code"]
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # unexpected: report with traceback, never hide
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": EXIT_INTERNAL,
                    "error": {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}",
                              "basis": "confirmed", "suspected_cause": None, "retryable": False,
                              "traceback": traceback.format_exc()[-4000:]},
                    "process_exit": process_exit(EXIT_INTERNAL, mode)})
        return EXIT_INTERNAL
