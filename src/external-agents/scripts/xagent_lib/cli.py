"""The xagent command line: run, continue, show, list, agents, doctor."""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

from .common import (
    EXIT_INTERNAL, EXIT_OK, MAX_TIMEOUT_S, MIN_TIMEOUT_S, RESULT_SCHEMA, XAGENT_VERSION,
    XagentError, force_utf8_stdio, print_json,
)
from .config import ACCESS_LEVELS, load_charter, load_registry
from .governance import find_git
from .process import resolve_executable
from .runner import RunSpec, execute, read_brief, resolve_dirs, resolve_workspace
from .storage import load_result, run_dir_for, xagent_home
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
    context = environment_context(workspace, add_dirs, git_top, branch,
                                  project_environments(workspace, git_top), base=base_python(),
                                  agent_notes=DRIVERS[cfg["driver"]].environment_notes(
                                      cfg["access_profiles"][access]),
                                  instructions=instruction_files(workspace, git_top))
    spec = RunSpec(agent_name=args.agent, cfg=cfg, model=model, access=access, timeout_s=timeout_s,
                   workspace=workspace, add_dirs=add_dirs, label=args.label,
                   use_charter=not args.no_charter, brief_text=read_brief(Path(args.brief_file)),
                   inherited_dirs=inherited, context=context, setup_warnings=setup_warnings)
    return execute(spec, args.dry_run)


def merge_dirs(first: list[str], second: list[str]) -> list[str]:
    """Concatenate directory lists, dropping repeats (case-insensitively on Windows)."""
    out, seen = [], set()
    for d in [*first, *second]:
        key = os.path.normcase(d)
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def cmd_continue(args: argparse.Namespace) -> int:
    registry, _ = load_registry()
    parent = load_result(xagent_home(), args.run_id)
    if not parent.get("conversation_id"):
        raise XagentError("policy_refused", f"run {args.run_id} has no conversation id to continue")
    agent = parent.get("agent")
    cfg = registry["agents"].get(agent)
    if cfg is None:
        raise XagentError("policy_refused", f"agent '{agent}' of run {args.run_id} is no longer registered")
    if parent.get("model") not in cfg["models"] or parent.get("access") not in cfg["access_profiles"]:
        raise XagentError("policy_refused", "the parent run's model or access level is no longer allowed")
    workspace = Path(parent["workspace"])
    if not workspace.is_dir():
        raise XagentError("usage_error", f"the parent run's workspace no longer exists: {workspace}")
    timeout_s = args.timeout if args.timeout is not None else cfg["default_timeout_s"]
    if not MIN_TIMEOUT_S <= timeout_s <= MAX_TIMEOUT_S:
        raise XagentError("usage_error", f"--timeout must be from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S} seconds")
    charter_used = bool((parent.get("versions") or {}).get("charter"))
    parent_dirs = resolve_dirs(parent.get("add_dirs"))
    add_dirs = merge_dirs(parent_dirs, resolve_dirs(args.add_dir))
    new_dirs = add_dirs[len(parent_dirs):]
    spec = RunSpec(agent_name=agent, cfg=cfg, model=parent["model"], access=parent["access"],
                   timeout_s=timeout_s, workspace=workspace, add_dirs=add_dirs,
                   label=args.label or parent.get("label"), use_charter=charter_used,
                   brief_text=read_brief(Path(args.brief_file)),
                   conversation_id=parent["conversation_id"], parent_run_id=parent["run_id"],
                   inherited_dirs=parent.get("inherited_dirs") or [],
                   context=added_dirs_note(new_dirs) if new_dirs else None)
    return execute(spec, args.dry_run)


SHOW_PARTS = {"result": "result.json", "response": "response.md", "brief": "brief.md",
              "prompt": "prompt.md", "invocation": "invocation.json", "stdout": "stdout.raw",
              "stderr": "stderr.txt"}


def cmd_show(args: argparse.Namespace) -> int:
    run_dir = run_dir_for(xagent_home(), args.run_id)
    path = run_dir / SHOW_PARTS[args.part]
    if not run_dir.is_dir():
        raise XagentError("usage_error", f"run not found: {args.run_id}")
    if not path.is_file():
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
    home = xagent_home()
    try:
        home.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=home, prefix=".doctor-", delete=True):
            pass
        report["home"] = {"path": str(home), "writable": True}
    except OSError as exc:
        ok = False
        report["home"] = {"path": str(home), "writable": False, "detail": str(exc)}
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
            entry["version"], warning = driver.version(exe)
            if warning:
                entry["version_warning"] = warning
            entry["sign_in_and_models"] = driver.health(exe, cfg["default_model"])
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


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="xagent", description="Invocation Adapter for external agent CLIs.")
    parser.add_argument("--version", action="version", version=f"xagent {XAGENT_VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="run a task with an external agent")
    p.add_argument("agent", help="registered agent name, e.g. neon")
    p.add_argument("--brief-file", required=True, help="UTF-8 file with the task brief")
    p.add_argument("--model", help="model id (must be allowed in the registry)")
    p.add_argument("--access", choices=ACCESS_LEVELS, help="access profile (default from the registry)")
    p.add_argument("--workspace", help="agent working directory (default: Git top level of the current directory)")
    p.add_argument("--add-dir", action="append", help="additional directory the agent may use (repeatable)")
    p.add_argument("--timeout", type=int, help="seconds before the agent CLI stops the turn")
    p.add_argument("--label", help="short label stored with the run")
    p.add_argument("--no-inherit-dirs", action="store_true",
                   help="do not give the agent the additional directories from Claude's settings")
    p.add_argument("--no-charter", action="store_true", help="send the brief without the operating charter (diagnostics only)")
    p.add_argument("--dry-run", action="store_true", help="show the planned command without running it")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("continue", help="send a follow-up in the conversation of an earlier run")
    p.add_argument("run_id")
    p.add_argument("--brief-file", required=True)
    p.add_argument("--add-dir", action="append",
                   help="give the agent another directory from now on, e.g. to resolve a requirement (repeatable)")
    p.add_argument("--timeout", type=int)
    p.add_argument("--label")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_continue)

    p = sub.add_parser("show", help="print part of a run record")
    p.add_argument("run_id")
    p.add_argument("--part", choices=sorted(SHOW_PARTS), default="result")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("list", help="list recent runs")
    p.add_argument("--last", type=int, default=20)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("agents", help="show the agent registry")
    p.set_defaults(func=cmd_agents)

    p = sub.add_parser("doctor", help="check Python, records folder, registry and agent CLIs")
    p.add_argument("agent", nargs="?")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    if sys.version_info < (3, 10):
        sys.stderr.write("xagent needs Python 3.10 or later\n")
        return EXIT_INTERNAL
    try:
        args = build_parser().parse_args(argv)
        return args.func(args)
    except XagentError as exc:
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": exc.exit_code,
                    "error": exc.to_dict()})
        return exc.exit_code
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # unexpected: report with traceback, never hide
        print_json({"schema": RESULT_SCHEMA, "outcome": "failed", "exit_code": EXIT_INTERNAL,
                    "error": {"kind": "internal_error", "message": f"{type(exc).__name__}: {exc}",
                              "basis": "confirmed", "suspected_cause": None, "retryable": False,
                              "traceback": traceback.format_exc()[-4000:]}})
        return EXIT_INTERNAL
