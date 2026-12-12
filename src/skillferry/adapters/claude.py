"""Claude Code adapter.

Skills land in ``~/.claude/skills/<name>`` (Claude Code's documented personal
skills directory; see docs/AGENT_MATRIX.md). MCP servers are merged into the
user-level ``~/.claude.json`` ``mcpServers`` table — every other key in that
file is preserved, and the whole file is rewritten with normalized JSON
formatting (noted honestly in the grade). Rules go to ``~/.claude/CLAUDE.md``.
Project-level ``.mcp.json`` is intentionally outside the managed scope.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Change, TextWrite
from ..paths import claude_config, is_linklike
from ..workspace import Extension, ServerSpec
from .base import Adapter, TargetEnv


class ClaudeAdapter(Adapter):
    name = "claude"
    label = "Claude Code"
    plan_all_servers = True
    protected_names = (
        "config.json",
        "settings.json",
        "history.jsonl",
        ".credentials.json",
        "stats-cache.json",
        "projects",
        "sessions",
        "shell-snapshots",
        "ide",
        "plugins",
        "debug",
        "usage-data",
        "telemetry",
        "backups",
        "cache",
    )
    protected_mcp_servers = ("node_repl",)

    def skill_dir(self, env: TargetEnv) -> Path:
        raw = env.claude_home / "skills"
        if is_linklike(raw):
            raise ValueError(f"skills target may not be a symlink or junction: {raw}")
        return raw.resolve()

    def rules_file(self, env: TargetEnv) -> Path:
        return env.claude_home / "CLAUDE.md"

    def mcp_file(self, env: TargetEnv) -> Path:
        return claude_config(env.claude_home)

    def managed_roots(self, env: TargetEnv) -> list[Path]:
        return [env.claude_home, self.mcp_file(env)]

    def rules_grade(self, strategy: str) -> tuple[str, tuple[str, ...]]:
        if strategy == "marker":
            return "translated", (
                "CLAUDE.md has no managed-block concept; block appended verbatim",
            )
        if strategy == "include":
            return "translated", ("rendered as @path imports in CLAUDE.md",)
        return "degraded", ("copy strategy replaces the whole CLAUDE.md file",)

    def grade_mcp(self, server: ServerSpec) -> tuple[str, tuple[str, ...]]:
        if server.transport != "stdio":
            return "manual", (f"transport '{server.transport}' is not auto-rendered",)
        notes = [
            "user-level ~/.claude.json mcpServers; project .mcp.json is outside the managed scope",
            "~/.claude.json is rewritten with normalized JSON formatting "
            "(all other keys preserved)",
        ]
        if server.env:
            return "translated", ("secret references resolved at apply", *notes)
        return "translated", tuple(notes)

    def grade_extension(self, extension: Extension) -> tuple[str, tuple[str, ...]]:
        return "manual", ("Claude plugin installs are user-owned",)

    def manual_mcp_instructions(self, server: ServerSpec) -> str:
        return (
            f"claude mcp add {server.name} --scope user -- {server.command} "
            f"{' '.join(server.args)} (transport {server.transport})"
        )

    def extension_instructions(self, extension: Extension) -> str:
        if extension.source_kind == "manual":
            return extension.instructions or "follow the extension's own install notes"
        if extension.source_kind == "marketplace":
            return f"install '{extension.name}' from {extension.repo} via /plugin in Claude Code"
        if extension.source_kind == "github":
            return f"fetch {extension.repo}@{extension.ref or 'HEAD'} and follow its install docs"
        return f"enable the local extension at {extension.path} per Claude plugin docs"

    def mcp_plan_all(
        self, ctx, servers: list[ServerSpec], next_state: dict[str, dict[str, Any]]
    ) -> None:
        from .table import reconcile_services

        env: TargetEnv = ctx.env
        target = self.mcp_file(env)
        legacy = env.claude_home / ".claude.json"
        if legacy != target and (legacy.exists() or is_linklike(legacy)):
            ctx.conflict(
                "mcp",
                "all",
                str(target),
                "back up and reconcile legacy Claude settings before applying",
                "mcp:claude:location",
            )
            return
        if is_linklike(target) or (target.exists() and not target.is_file()):
            ctx.conflict(
                "mcp", "all", str(target), "unsafe configuration path", f"mcp:{ctx.target}:all"
            )
            return
        original = target.read_bytes().decode("utf-8") if target.exists() else ""
        try:
            document = json.loads(original) if original.strip() else {}
            if not isinstance(document, dict):
                raise ValueError("expected object")
            table = document.setdefault("mcpServers", {})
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
        changed = reconcile_services(ctx, target, servers, next_state, table, typed=True)
        if not changed:
            return
        rendered = json.dumps(document, indent=2) + "\n"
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
