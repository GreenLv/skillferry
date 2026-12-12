"""Codex adapter.

Skills use the shared discovery directory documented in the adapter matrix.
MCP servers are rendered as native
``[mcp_servers.<name>]`` tables inside ``~/.codex/config.toml`` via tomlkit,
and global rules become marker-delimited blocks in ``~/.codex/AGENTS.md``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import tomlkit

from ..models import Change, TextWrite
from ..paths import is_linklike
from ..workspace import Extension, ServerSpec
from .base import Adapter, TargetEnv


class CodexAdapter(Adapter):
    name = "codex"
    label = "Codex"
    plan_all_servers = True
    protected_names = (
        "auth.json",
        "history.jsonl",
        "sessions",
        "logs",
        "cache",
        "desktop",
        "marketplace",
        "trust",
        "projects",
        "plugins",
        "state",
        "node_modules",
    )
    protected_mcp_servers = ("node_repl",)

    def skill_dir(self, env: TargetEnv) -> Path:
        raw = env.home / ".agents" / "skills"
        if is_linklike(raw.parent) or is_linklike(raw):
            raise ValueError(f"skills target may not be a symlink or junction: {raw}")
        return raw.resolve()

    def rules_file(self, env: TargetEnv) -> Path:
        return env.codex_home / "AGENTS.md"

    def mcp_file(self, env: TargetEnv) -> Path:
        return env.codex_home / "config.toml"

    def managed_roots(self, env: TargetEnv) -> list[Path]:
        return [env.codex_home, env.home / ".agents"]

    def rules_grade(self, strategy: str) -> tuple[str, tuple[str, ...]]:
        if strategy == "marker":
            return "native", ("marker-delimited blocks in AGENTS.md",)
        if strategy == "include":
            return "translated", ("rendered as @path imports in AGENTS.md",)
        return "degraded", ("copy strategy replaces the whole AGENTS.md file",)

    def grade_mcp(self, server: ServerSpec) -> tuple[str, tuple[str, ...]]:
        if server.transport != "stdio":
            return "manual", (f"transport '{server.transport}' is not auto-rendered",)
        notes = ["managed as [mcp_servers.<name>] in ~/.codex/config.toml"]
        if server.env:
            return "translated", ("secret references resolved at apply", *notes)
        return "native", tuple(notes)

    def grade_extension(self, extension: Extension) -> tuple[str, tuple[str, ...]]:
        return "manual", ("Codex plugin/marketplace installs are user-owned",)

    def manual_mcp_instructions(self, server: ServerSpec) -> str:
        return (
            f"codex mcp add {server.name} -- {server.command} "
            f"{' '.join(server.args)} (transport {server.transport})"
        )

    def extension_instructions(self, extension: Extension) -> str:
        if extension.source_kind == "manual":
            return extension.instructions or "follow the extension's own install notes"
        if extension.source_kind == "marketplace":
            return f"install '{extension.name}' from {extension.repo} in the Codex marketplace"
        if extension.source_kind == "github":
            return f"fetch {extension.repo}@{extension.ref or 'HEAD'} and follow its install docs"
        return f"enable the local extension at {extension.path} per Codex plugin docs"

    def mcp_plan_all(
        self, ctx, servers: list[ServerSpec], next_state: dict[str, dict[str, Any]]
    ) -> None:
        from .table import reconcile_services

        env: TargetEnv = ctx.env
        target = self.mcp_file(env)
        if is_linklike(target) or (target.exists() and not target.is_file()):
            ctx.conflict(
                "mcp", "all", str(target), "unsafe configuration path", f"mcp:{ctx.target}:all"
            )
            return
        original = target.read_bytes().decode("utf-8") if target.exists() else ""
        try:
            document = tomlkit.parse(original)
            if "mcp_servers" not in document:
                document["mcp_servers"] = tomlkit.table()
            table = document["mcp_servers"]
            if not isinstance(table, dict):
                raise ValueError("expected service table")
        except ValueError:
            ctx.conflict(
                "mcp",
                "all",
                str(target),
                "invalid configuration or service table",
                f"mcp:{ctx.target}:all",
            )
            return
        changed = reconcile_services(ctx, target, servers, next_state, table, typed=False)
        if not changed:
            return
        rendered = tomlkit.dumps(document)
        ctx.plan.changes.append(
            Change(
                "mcp",
                ctx.target,
                ", ".join(changed),
                "update" if original else "create",
                str(target),
            )
        )
        ctx.apply.writes.append(
            TextWrite(target=target, text=rendered, mode=0o600, label=target.name)
        )
