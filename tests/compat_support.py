"""Shared support for the CLI compatibility tests (xagent 0.12.0, D168).

Every provider command goes to a fake CLI that logs each invocation (kind and argument vector) to a
calls file, so a test can count ordinary submissions ("run") apart from the checks xagent makes
(version, help, login, catalog, models). Nothing here starts a real agent CLI.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from tests.helpers import FAKE_AGY, FAKE_CODEX, Result, Sandbox

# The registry's Codex entry narrowed to the fake's bundled catalog, so that "models and efforts" can pass.
CODEX_MATCHING_CATALOG = {
    "models": ["gpt-6.3-astra", "gpt-5.5"], "default_model": "gpt-6.3-astra", "default_effort": "xhigh",
    "efforts": {"gpt-6.3-astra": ["low", "medium", "high", "xhigh", "max", "ultra"],
                "gpt-5.5": ["low", "medium", "high", "xhigh"]},
}
NEON_BASELINE = {"validated_cli_versions": ["1.5.32"]}
# The only argument vectors a check may use: plain help, version, status and catalog, never a task's.
CODEX_PROBES = (["--version"], ["exec", "--help"], ["exec", "resume", "--help"], ["login", "status"],
                ["debug", "models", "--bundled"])
AGY_PROBES = (["--version"], ["--help"], ["models"])


class CompatSandbox(Sandbox):
    """A Sandbox whose fakes log their invocations; optionally with copies of the fakes, which a test may
    change to make a new build of the same version."""

    def __init__(self, testcase, *, copy_fakes: bool = False, **kw) -> None:
        kw.setdefault("agent_overrides", dict(NEON_BASELINE))
        super().__init__(testcase, **kw)
        self.calls_file = self.dir / "calls.jsonl"
        self.copies: dict[str, Path] = {}
        if copy_fakes:
            self.use_copies()

    def use_copies(self) -> None:
        """Point the registry at copies of the fakes in the sandbox (which a test may modify)."""
        folder = self.dir / "programs"
        folder.mkdir(exist_ok=True)
        self.copies = {"neon": folder / "fake_agy_copy.py", "codex": folder / "fake_codex_copy.py"}
        shutil.copyfile(FAKE_AGY, self.copies["neon"])
        shutil.copyfile(FAKE_CODEX, self.copies["codex"])
        data = json.loads(self.registry.read_text(encoding="utf-8"))
        for name, path in self.copies.items():
            if name in data["agents"]:
                data["agents"][name]["executable"] = [sys.executable, "-I", str(path)]
        self.write_registry(data)

    def rebuild(self, agent: str, note: str = "a new build") -> None:
        """A new build of the same version: the copy's content changes, its version text does not."""
        with self.copies[agent].open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"\n# {note}\n")

    def env(self, scenario: str, extra: dict | None = None) -> dict:
        env = super().env(scenario, extra)
        env.setdefault("FAKE_AGY_CALLS", str(self.calls_file))
        env.setdefault("FAKE_CODEX_CALLS", str(self.calls_file))
        return env

    def calls(self) -> list[dict]:
        if not self.calls_file.is_file():
            return []
        return [json.loads(line) for line in self.calls_file.read_text(encoding="utf-8").splitlines() if line.strip()]

    def kinds(self) -> list[str]:
        return [c["kind"] for c in self.calls()]

    def submissions(self) -> int:
        return self.kinds().count("run")

    def reset_calls(self) -> None:
        if self.calls_file.exists():
            self.calls_file.unlink()

    def index_lines(self) -> int:
        index = self.home / "runs.jsonl"
        return len(index.read_text(encoding="utf-8").splitlines()) if index.is_file() else 0

    def run_folders(self) -> list[Path]:
        runs = self.home / "runs"
        return sorted(p for p in runs.glob("*/*") if p.is_dir()) if runs.is_dir() else []

    def refusals(self) -> list[dict]:
        path = self.home / "compat" / "refusals.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def brief_of(result: Result, agent: str) -> dict:
    """The provider brief for an agent from a JSON response (a result, a refusal, a dry run)."""
    data = result.data or {}
    briefs = data.get("provider_brief") or []
    for entry in briefs:
        if entry.get("agent") == agent:
            return entry
    raise AssertionError(f"no provider brief for {agent} in: {result.stdout[:2000]}")


def lines_of(result: Result, agent: str) -> dict[str, str]:
    """The brief's four values by label (Compatibility, Validation coverage, Health, Availability)."""
    entry = brief_of(result, agent)
    out = {}
    for line in entry["lines"]:
        label, _, value = line.partition(":")
        out[label] = value.strip()
    return out


def stderr_brief_blocks(result: Result) -> list[list[str]]:
    """The provider briefs xagent wrote to its own stderr: the five lines after each marker line."""
    lines = result.stderr.splitlines()
    blocks = []
    for i, line in enumerate(lines):
        if line.startswith("xagent: provider brief"):
            blocks.append(lines[i + 1:i + 6])
    return blocks
