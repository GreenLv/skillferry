"""Target metadata shared by configuration, command parsing and diagnostics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Target:
    command: str
    desktop: str | None = None
    default: bool = False
    shared_skills: bool = False


TARGETS = {
    "codex": Target("codex", "Codex", default=True, shared_skills=True),
    "claude": Target("claude", default=True),
    "dsh": Target("dsh", default=True, shared_skills=True),
    "antigravity": Target("agy", "Antigravity"),
    "zcode": Target("zcode", "ZCode"),
}

SUPPORTED_TARGETS = tuple(TARGETS)
# A new adapter never silently opts existing users into additional writes.
DEFAULT_TARGETS = tuple(name for name, spec in TARGETS.items() if spec.default)
