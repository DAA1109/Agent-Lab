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

from . import concurrency, policy
from .common import (
    ERROR_EXIT, EXIT_INTERNAL, EXIT_OK, EXIT_POLICY_REVIEW, MAX_TIMEOUT_S, MAX_USAGE_ALERT, MIN_TIMEOUT_S, RESULT_SCHEMA,
    XAGENT_VERSION, XagentError, force_utf8_stdio, now_iso, print_json, process_exit,
)
from .config import ACCESS_LEVELS, checked_effort, coordination_limits, load_charter, load_registry
from .governance import find_git
from .process import child_environment, resolve_executable
from .runner import (
    CONTINUE_PURPOSES, RunSpec, check_caller_workspace, compatibility, execute, read_brief, resolve_dirs,
    resolve_workspace,
)
from .storage import (conversation_figure, labelled_conversations, load_result, run_dir_for, xagent_home,
                      xagent_home_with_source)
from .workspace import (
    added_dirs_note, base_python, claude_additional_dirs, environment_context, git_context,
    instruction_files, project_environments,
)
from .drivers import DRIVERS


def cmd_run(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    agents = registry["agents"]
    if args.agent not in agents:
        raise XagentError("policy_refused", f"unknown agent '{args.agent}' (registered: {', '.join(sorted(agents))})")
    cfg = agents[args.agent]
    model = args.model or cfg["default_model"]
    if model not in cfg["models"]:
        raise XagentError("policy_refused", f"model '{model}' is not allowed for {args.agent} "
                                            f"(allowed: {', '.join(cfg['models'])})")
    effort = checked_effort(cfg, args.agent, model, args.effort)
    access = args.access or cfg["default_access"]
    if access not in cfg["access_profiles"]:
        raise XagentError("policy_refused", f"access level '{access}' is not defined for {args.agent}")
    timeout_s = args.timeout if args.timeout is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    workspace = resolve_workspace(args.workspace)
    explicit_dirs = resolve_dirs(args.add_dir)
    git_top, branch = git_context(find_git(), workspace)
    inherited, setup_warnings = ([], []) if args.no_inherit_dirs else claude_additional_dirs(workspace, git_top)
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
                   inherited_dirs=inherited, context=first_context(cfg, access, workspace, add_dirs),
                   setup_warnings=setup_warnings, policy=policy_state, effort=effort,
                   inherit_dirs=not args.no_inherit_dirs, usage_alert=alert, usage_limit=limit,
                   render=args.render, exit_mode=exit_mode(args))
    return execute(spec, args.dry_run)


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
    nothing, so it reports the status instead of being refused."""
    home = xagent_home()
    if dry_run:
        return policy.summary(policy.check(home))
    return policy.summary(policy.require_consistent(home))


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


def continuation_spec(registry: dict, parent: dict, brief_text: str, *, extra_dirs: list[str] | None,
                      timeout: int | None, label: str | None, purpose: str, dry_run: bool,
                      alert_tokens: int | None = None, limit_tokens: int | None = None,
                      review: str | None = None, approved: str | None = None, render: bool = False,
                      mode: str = "standard", workspace_arg: str | None = None) -> RunSpec:
    agent, cfg, workspace, effort = parent_context(registry, parent, parent["run_id"], workspace_arg)
    alert, limit = usage_alert(alert_tokens, parent), usage_limit(limit_tokens, parent)
    gate = usage_gate(cfg, parent["conversation_id"], parent, alert, limit, review, approved, dry_run)
    add_dirs, new_dirs, inherited, setup_warnings = directories_now(parent, workspace, extra_dirs)
    return RunSpec(agent_name=agent, cfg=cfg, model=parent["model"], access=parent["access"],
                   timeout_s=checked_timeout(timeout, cfg), workspace=workspace, add_dirs=add_dirs,
                   label=label or parent.get("label"),
                   use_charter=bool((parent.get("versions") or {}).get("charter")), brief_text=brief_text,
                   conversation_id=parent["conversation_id"], parent_run_id=parent["run_id"],
                   inherited_dirs=inherited, inherit_dirs=parent.get("inherit_dirs", True),
                   context=added_dirs_note(new_dirs) if new_dirs else None, setup_warnings=setup_warnings,
                   purpose=purpose, parent_result=parent, policy=policy_gate(dry_run), effort=effort,
                   usage_alert=alert, usage_limit=limit, usage_gate=gate, render=inherits_render(parent, render),
                   exit_mode=mode)


def cmd_continue(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    parent = load_result(xagent_home(), args.run_id)
    if not parent.get("conversation_id"):
        raise XagentError("policy_refused", f"run {args.run_id} has no conversation id to continue")
    brief_text = read_brief(Path(args.brief_file))
    spec = continuation_spec(registry, parent, brief_text, extra_dirs=args.add_dir, timeout=args.timeout,
                             label=args.label, purpose=args.purpose, dry_run=args.dry_run,
                             alert_tokens=args.usage_alert, limit_tokens=args.usage_limit,
                             review=args.usage_review, approved=args.usage_approved, render=args.render,
                             mode=exit_mode(args), workspace_arg=args.workspace)
    return execute(spec, args.dry_run)


def cmd_retry(args: argparse.Namespace) -> int:
    """Run a failed invocation again: in the same conversation if it has one, else afresh."""
    home = xagent_home()
    registry, _ = load_registry()
    parent = load_result(home, args.run_id)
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
                                 workspace_arg=args.workspace)
    else:
        agent, cfg, workspace, effort = parent_context(registry, parent, args.run_id, args.workspace)
        add_dirs, _, inherited, setup_warnings = directories_now(parent, workspace, args.add_dir)
        spec = RunSpec(agent_name=agent, cfg=cfg, model=parent["model"], access=parent["access"],
                       timeout_s=checked_timeout(args.timeout, cfg), workspace=workspace, add_dirs=add_dirs,
                       label=parent.get("label"), use_charter=bool((parent.get("versions") or {}).get("charter")),
                       brief_text=brief_text, parent_run_id=parent["run_id"],
                       inherited_dirs=inherited, inherit_dirs=parent.get("inherit_dirs", True),
                       context=first_context(cfg, parent["access"], workspace, add_dirs),
                       setup_warnings=setup_warnings,
                       purpose="retry", parent_result=parent, policy=policy_gate(args.dry_run), effort=effort,
                       usage_alert=usage_alert(args.usage_alert, parent),
                       usage_limit=usage_limit(args.usage_limit, parent),
                       render=inherits_render(parent, args.render), exit_mode=exit_mode(args))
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
        try:
            exe = resolve_executable(cfg["executable"])
            entry["executable"] = exe[0]
            driver = DRIVERS[cfg["driver"]]
            env, entry["environment"] = child_environment(cfg.get("environment"), cfg.get("environment_remove"))
            entry["version"], warning = driver.version(exe, env)
            if warning:
                entry["version_warning"] = warning
            entry["compatibility"] = compatibility(entry["version"], cfg)
            entry["sign_in_and_models"] = driver.health(exe, cfg["default_model"], env, cfg)
            entry["ok"] = bool(entry["version"]) and entry["sign_in_and_models"]["ok"]
        except XagentError as exc:
            entry = {"ok": False, "error": exc.message}
        ok = ok and entry["ok"]
        report["agents"][name] = entry
    report["ok"] = ok
    print_json(report)
    return EXIT_OK if ok else EXIT_INTERNAL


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


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xagent", description="Invocation Adapter for external agent CLIs.")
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


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    if sys.version_info < (3, 10):
        sys.stderr.write("xagent needs Python 3.10 or later\n")
        return EXIT_INTERNAL
    # Errors before a run (usage, policy, registry, the usage gate, the consistency check) keep their
    # non-zero exit status in both modes; the mode is recorded so that the result says which applied.
    mode = "background" if "--background" in (sys.argv[1:] if argv is None else argv) else "standard"
    try:
        args = build_parser().parse_args(argv)
        return args.func(args)
    except XagentError as exc:
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": exc.exit_code,
                    "error": exc.to_dict(), "process_exit": process_exit(exc.exit_code, mode)})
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
