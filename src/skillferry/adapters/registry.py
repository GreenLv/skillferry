"""Adapter registry: the single place new targets are registered."""

from __future__ import annotations

from .base import Adapter
from .claude import ClaudeAdapter
from .codex import CodexAdapter
from .dsh import DshAdapter
from .json_config import AntigravityAdapter, ZCodeAdapter

ADAPTERS: dict[str, Adapter] = {
    adapter.name: adapter
    for adapter in (
        CodexAdapter(),
        ClaudeAdapter(),
        DshAdapter(),
        AntigravityAdapter(),
        ZCodeAdapter(),
    )
}


def get_adapter(name: str) -> Adapter:
    try:
        return ADAPTERS[name]
    except KeyError as exc:
        raise ValueError(f"unsupported target: {name}") from exc
