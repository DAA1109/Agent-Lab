"""The agent registry (agents.json) and the operating charter (charter.md)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .common import MAX_TIMEOUT_S, MIN_TIMEOUT_S, XagentError, allowed_efforts, first_line, sha256_bytes
from .drivers import DRIVERS


REGISTRY_SCHEMA = "xagent.registry/1"

SKILL_DIR = Path(__file__).resolve().parents[2]  # .../external-agents (scripts/xagent_lib/config.py)
DEFAULT_REGISTRY = SKILL_DIR / "config" / "agents.json"
CHARTER_FILE = SKILL_DIR / "config" / "charter.md"

ACCESS_LEVELS = ("develop", "read-only")


def load_registry() -> tuple[dict, Path]:
    path = Path(os.environ.get("XAGENT_REGISTRY") or DEFAULT_REGISTRY)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise XagentError("registry_invalid", f"agent registry not found: {path}") from None
    except (OSError, ValueError) as exc:
        raise XagentError("registry_invalid", f"agent registry unreadable: {path}: {exc}") from None
    if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
        raise XagentError("registry_invalid", f"{path}: expected schema {REGISTRY_SCHEMA!r}")
    agents = data.get("agents")
    if not isinstance(agents, dict) or not agents:
        raise XagentError("registry_invalid", f"{path}: no agents defined")
    for name, cfg in agents.items():
        validate_agent(name, cfg)
    return data, path


def validate_agent(name: str, cfg: Any) -> None:
    def bad(msg: str) -> XagentError:
        return XagentError("registry_invalid", f"agent '{name}': {msg}")

    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name):
        raise bad("invalid agent name")
    if not isinstance(cfg, dict):
        raise bad("entry must be an object")
    driver = DRIVERS.get(cfg.get("driver"))
    if driver is None:
        raise bad(f"unknown driver {cfg.get('driver')!r} (known: {', '.join(DRIVERS)})")
    exe = cfg.get("executable")
    if not ((isinstance(exe, str) and exe) or
            (isinstance(exe, list) and exe and all(isinstance(x, str) and x for x in exe))):
        raise bad("executable must be a string or a list of strings")
    models = cfg.get("models")
    if not (isinstance(models, list) and models and all(isinstance(m, str) and m for m in models)):
        raise bad("models must be a non-empty list of strings")
    if cfg.get("default_model") not in models:
        raise bad("default_model must be one of models")
    validate_efforts(cfg, models, driver, bad)
    profiles = cfg.get("access_profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise bad("access_profiles must be a non-empty object")
    for pname, pargs in profiles.items():
        if pname not in ACCESS_LEVELS:
            raise bad(f"unknown access profile {pname!r} (known: {', '.join(ACCESS_LEVELS)})")
        if not (isinstance(pargs, list) and all(isinstance(x, str) for x in pargs)):
            raise bad(f"access profile {pname!r} must be a list of strings")
        problem = driver.check_profile_args(pargs)
        if problem:
            raise bad(f"access profile {pname!r}: {problem}")
    if cfg.get("default_access") not in profiles:
        raise bad("default_access must be one of access_profiles")
    timeout = cfg.get("default_timeout_s")
    if not (isinstance(timeout, int) and MIN_TIMEOUT_S <= timeout <= MAX_TIMEOUT_S):
        raise bad(f"default_timeout_s must be an integer from {MIN_TIMEOUT_S} to {MAX_TIMEOUT_S}")
    grace = cfg.get("kill_grace_s", 30)
    if not (isinstance(grace, (int, float)) and 0 <= grace <= 300):
        raise bad("kill_grace_s must be a number from 0 to 300")
    if not isinstance(cfg.get("driver_options", {}), dict):
        raise bad("driver_options must be an object")
    spare = cfg.get("spare_background_processes", [])
    if not (isinstance(spare, list) and all(isinstance(m, str) and len(m) >= 3 for m in spare)):
        raise bad("spare_background_processes must be a list of command-line markers (3+ characters)")
    env_name = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
    environment = cfg.get("environment", {})
    if not (isinstance(environment, dict) and all(isinstance(k, str) and env_name.fullmatch(k) and isinstance(v, str)
                                                  for k, v in environment.items())):
        raise bad("environment must map variable names to strings")
    remove = cfg.get("environment_remove", [])
    if not (isinstance(remove, list) and all(isinstance(k, str) and env_name.fullmatch(k) for k in remove)):
        raise bad("environment_remove must be a list of variable names")
    if not isinstance(cfg.get("provider", ""), str):
        raise bad("provider must be a string (the AI provider, for data authorisations)")
    for key in ("validated_cli_versions", "compatibility_checks"):
        value = cfg.get(key, [])
        if not (isinstance(value, list) and all(isinstance(v, str) and v for v in value)):
            raise bad(f"{key} must be a list of strings")
    coordination = cfg.get("coordination", {})
    if isinstance(coordination, dict) and "chain_tokens" in coordination:
        raise bad("coordination.chain_tokens was replaced in xagent 0.9.0 by conversation_threshold_tokens: "
                  "uncached input + output tokens per conversation (cached input excluded), a different "
                  "measure, so the old value is not carried over")
    if not (isinstance(coordination, dict)
            and all(k in COORDINATION_DEFAULTS and isinstance(v, int) and not isinstance(v, bool) and v > 0
                    for k, v in coordination.items())):
        raise bad("coordination must map " + ", ".join(COORDINATION_DEFAULTS) + " to positive integers")
    tiers = {**COORDINATION_DEFAULTS, **coordination}
    if tiers["conversation_limit_tokens"] < tiers["conversation_threshold_tokens"]:
        raise bad("coordination.conversation_limit_tokens (the user's approval) must not be below "
                  "conversation_threshold_tokens (Claude's review)")


EFFORT_NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")


def validate_efforts(cfg: dict, models: list[str], driver, bad) -> None:
    """Reasoning efforts, for CLIs that set them apart from the model: "efforts" is a list for
    every model, or maps each model to its list; "default_effort" must be allowed for
    default_model. Agents whose model ids carry the effort (Neon) set neither."""
    efforts = cfg.get("efforts")
    if efforts is None:
        if cfg.get("default_effort") is not None:
            raise bad("default_effort needs efforts")
        return
    if not driver.supports_effort:
        raise bad(f"driver {driver.name!r} does not pass a reasoning effort to its CLI, so efforts cannot be set")

    def is_list(value: Any) -> bool:
        return (isinstance(value, list) and bool(value)
                and all(isinstance(e, str) and EFFORT_NAME_RE.fullmatch(e) for e in value))

    if isinstance(efforts, dict):
        if set(efforts) != set(models) or not all(is_list(v) for v in efforts.values()):
            raise bad("efforts must map every model in models (and only those) to a non-empty list of effort "
                      "names (lower-case letters, digits, '-' or '_')")
    elif not is_list(efforts):
        raise bad("efforts must be a non-empty list of effort names, or map each model to one")
    default = cfg.get("default_effort")
    if default is not None and default not in allowed_efforts(cfg, cfg["default_model"]):
        raise bad("default_effort must be one of the efforts allowed for default_model")


def checked_effort(cfg: dict, agent: str, model: str, requested: str | None) -> str | None:
    """The reasoning effort of a run: the requested one, else the registry's default. Refused,
    never replaced, when the model does not allow it."""
    if cfg.get("efforts") is None:
        if requested is not None:
            raise XagentError("policy_refused", f"{agent} has no separate reasoning-effort setting (its model ids "
                                                f"carry it: {', '.join(cfg['models'])})")
        return None
    effort = requested if requested is not None else cfg.get("default_effort")
    if effort is None:
        return None
    allowed = allowed_efforts(cfg, model)
    if effort not in allowed:
        source = "requested" if requested is not None else "default"
        raise XagentError("policy_refused", f"reasoning effort '{effort}' ({source}) is not allowed for model "
                                            f"'{model}' of {agent} (allowed: {', '.join(allowed)}); xagent does "
                                            "not substitute another effort")
    return effort


# Thresholds for coordination alerts over a chain of runs (one task's run and its continuations).
COORDINATION_DEFAULTS = {
    "identical_failures": 2,      # the same error kind in this many consecutive runs
    "repeated_requirement": 2,    # the same requirement in this many consecutive runs
    "no_progress_runs": 2,        # consecutive runs with no file change and no completed task
    "chain_runs": 12,             # runs in one chain
    # threshold tokens (uncached input + output, tokens.py) in one conversation, native subagents
    # included (0.10.0): operational alerts, not a cost or quota. Two tiers (the user's decision,
    # 2026-12-18): at the first, Claude assesses the work and records its review before continuing
    # (--usage-review); at the second, the conversation continues only with the user's approval
    # (--usage-approved). 1,000,000 from the replay of all recorded runs (H3, D108).
    "conversation_threshold_tokens": 1_000_000,
    "conversation_limit_tokens": 2_000_000,
}


def coordination_limits(cfg: dict) -> dict:
    return {**COORDINATION_DEFAULTS, **(cfg.get("coordination") or {})}


def charter_version(text: str) -> str | None:
    match = re.search(r"\(v(\d+)\)", first_line(text))
    return match.group(1) if match else None


# The charter's conditional section (0.12.0, D168): it reaches the agent only in a restricted consultation that
# xagent itself started; every other prompt gets the charter without it.
RESTRICTED_SECTION = "## Restricted Mode: consultation only"


def restricted_section(text: str) -> str:
    """The charter's Restricted Mode section alone (from its heading to the next section), delivered to an
    ordinary conversation when xagent continues it as a consultation (0.12.0, D169)."""
    lines, out, taking = text.splitlines(keepends=True), [], False
    for line in lines:
        if line.rstrip("\r\n") == RESTRICTED_SECTION:
            taking = True
        elif taking and line.startswith("## "):
            break
        if taking:
            out.append(line)
    return "".join(out).strip() + "\n"


def charter_for(text: str, *, consultation: bool) -> str:
    """The charter as one conversation receives it: whole for a restricted consultation, without its
    Restricted Mode section otherwise (so an ordinary prompt keeps exactly the ordinary sections)."""
    if consultation:
        return text
    lines = text.splitlines(keepends=True)
    out, skipping = [], False
    for line in lines:
        if line.rstrip("\r\n") == RESTRICTED_SECTION:
            skipping = True
            continue
        if skipping and line.startswith("## "):
            skipping = False
        if not skipping:
            out.append(line)
    return "".join(out).rstrip("\n") + "\n"


def load_charter() -> tuple[str, dict]:
    try:
        raw = CHARTER_FILE.read_bytes()
    except OSError as exc:
        raise XagentError("registry_invalid", f"operating charter unreadable: {CHARTER_FILE}: {exc}") from None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise XagentError("registry_invalid", f"operating charter is not valid UTF-8: {CHARTER_FILE}: {exc}") from None
    return text, {"version": charter_version(text), "sha256": sha256_bytes(raw)[:16]}
