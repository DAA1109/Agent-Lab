"""Provider-specific drivers, one module per agent CLI.

To add an agent CLI, subclass drivers.base.Driver in a new module and
register an instance here under the name used by agents.json."""

from __future__ import annotations

from .agy import AgyDriver
from .base import Driver
from .codex import CodexDriver

__all__ = ["DRIVERS", "Driver"]


DRIVERS = {"agy": AgyDriver(), "codex": CodexDriver()}
