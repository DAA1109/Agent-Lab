"""The interface every provider-specific driver implements."""

from __future__ import annotations

from pathlib import Path


class Driver:
    """Translates between xagent and one agent CLI.

    A driver builds the command line for a run and interprets the CLI's output.
    It holds no state and starts no run processes itself: process.run_process
    does that, so time limits and cleanup are the same for every agent. The
    short version and health checks are the exception.

    To support another agent CLI (for example Codex), subclass Driver in a new
    module of this package and register an instance in drivers/__init__.py.
    """

    name: str = ""

    @classmethod
    def check_profile_args(cls, args: list[str]) -> str | None:
        """Return a problem description if an access profile's flags are not allowed."""
        raise NotImplementedError

    def build_command(self, exe: list[str], *, prompt_arg: str, model: str,
                      profile_args: list[str], add_dirs: list[str],
                      conversation_id: str | None, timeout_s: int) -> list[str]:
        """Return the argument vector for one headless turn."""
        raise NotImplementedError

    def version(self, exe: list[str]) -> tuple[str | None, str | None]:
        """Return (version text, warning)."""
        raise NotImplementedError

    def health(self, exe: list[str], model: str) -> dict:
        """Check sign-in and model availability without spending model tokens."""
        raise NotImplementedError

    def parse_output(self, text: str) -> tuple[dict | None, list[str]]:
        """Return the CLI's JSON result (or None) and warnings about its format."""
        raise NotImplementedError

    @staticmethod
    def agent_error(data: dict | None) -> str | None:
        """Return the error the CLI reported inside its JSON result, if any."""
        raise NotImplementedError

    @staticmethod
    def environment_notes(profile_args: list[str]) -> list[str]:
        """Limits of the agent's own CLI (the provider's, not the user's policy) under an access
        profile, for the Environment section of the first prompt, so the agent can ask before an
        action that would be refused. Label each note as a limit of the CLI."""
        return []

    @staticmethod
    def prompt_warnings(prompt: str, profile_args: list[str]) -> list[str]:
        """Warnings about text in the prompt that the CLI may interpret instead of passing on."""
        return []

    @staticmethod
    def denied_actions(data: dict | None) -> list[str]:
        """Return the tool actions the CLI reports it denied during the turn (none by default)."""
        return []

    @staticmethod
    def transcript_path(options: dict, conversation_id: str | None) -> Path | None:
        """Return where the CLI keeps the conversation transcript, if known."""
        raise NotImplementedError
