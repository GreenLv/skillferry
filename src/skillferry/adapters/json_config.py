"""User-level JSON configuration for Antigravity and ZCode."""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..models import Change, TextWrite
from ..paths import is_linklike
from ..workspace import Extension, ServerSpec, WorkspaceError, _safe_relative
from .base import Adapter, TargetEnv
from .table import reconcile_services


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _number(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("invalid JSON number")
    return value


def read_object(path: Path) -> dict:
    """Reject ambiguous JSON without including private configuration in errors."""
    if is_linklike(path) or (path.exists() and not path.is_file()):
        raise ValueError("unsafe JSON destination")
    if not path.exists():
        return {}
    try:
        document = json.loads(
            path.read_bytes().decode("utf-8-sig"),
            object_pairs_hook=_object,
            parse_constant=_number,
            parse_float=_number,
        )
    except (ValueError, RecursionError):
        raise ValueError("invalid JSON configuration") from None
    if not isinstance(document, dict):
        raise ValueError("expected a JSON object")
    return document


def write_object(ctx, kind, path, document, names):
    rendered = json.dumps(document, indent=2, allow_nan=False) + "\n"
    action = "update" if path.exists() else "create"
    ctx.plan.changes.append(Change(kind, ctx.target, ", ".join(names), action, str(path)))
    ctx.apply.writes.append(TextWrite(path, rendered, 0o600, path.name))


class JsonAdapter(Adapter):
    plan_all_servers = True
    inline_includes = True
    protected_mcp_servers = ("node_repl",)
    protected_names = ("auth.json", "history.jsonl", ".credentials.json", "sessions", "telemetry")
    mcp_relative: str
    server_keys: tuple[str, ...]
    toggle: str

    def skill_dir(self, env: TargetEnv) -> Path:
        return _safe_relative(env.directory(self.name), "skills", "Skill directory")

    def rules_file(self, env: TargetEnv) -> Path:
        return env.directory(self.name) / "AGENTS.md"

    def mcp_file(self, env: TargetEnv) -> Path:
        return _safe_relative(env.directory(self.name), self.mcp_relative, "MCP destination")

    def managed_roots(self, env: TargetEnv) -> list[Path]:
        return [env.directory(self.name)]

    def rules_grade(self, strategy: str) -> tuple[str, tuple[str, ...]]:
        if strategy == "copy":
            return "degraded", ("whole-file copy can replace existing AGENTS.md content",)
        if strategy == "include":
            return "degraded", ("inline text in AGENTS.md, refresh after source edits",)
        return "native", ("marked Markdown blocks in AGENTS.md",)

    def grade_mcp(self, server: ServerSpec) -> tuple[str, tuple[str, ...]]:
        if server.transport != "stdio":
            return "manual", ("only stdio connections are managed automatically",)
        return "translated", (
            f"{'.'.join(self.server_keys)} in {self.mcp_relative}, JSON formatting normalized",
            "existing enablement is preserved",
        )

    def grade_extension(self, extension: Extension) -> tuple[str, tuple[str, ...]]:
        return "manual", ("plugin installation stays under client control",)

    def manual_mcp_instructions(self, server: ServerSpec) -> str:
        return f"Configure {server.name} ({server.transport}) in {self.label} MCP settings"

    def extension_instructions(self, extension: Extension) -> str:
        return extension.instructions or f"Check and install {extension.name} in {self.label}"

    def fallback_active(self, ctx) -> bool:
        return False

    def mcp_plan_all(self, ctx, servers, next_state) -> None:
        path = self.mcp_file(ctx.env)
        try:
            document = table = read_object(path)
            for key in self.server_keys:
                table = table.setdefault(key, {})
                if not isinstance(table, dict):
                    raise ValueError("invalid service table")
        except ValueError:
            ctx.conflict("mcp", "all", str(path), "invalid JSON or table", f"mcp:{self.name}:all")
            return
        for service in servers:
            entry = table.get(service.name)
            disabled_value = self.toggle == "disabled"
            if isinstance(entry, dict) and entry.get(self.toggle) is disabled_value:
                ctx.plan.warnings.append(f"{self.name}: {service.name} remains disabled")
        had_servers = bool(table)
        changed = reconcile_services(ctx, path, servers, next_state, table, typed=False)
        if not changed:
            return
        if had_servers != bool(table) and self.fallback_active(ctx):
            ctx.conflict(
                "mcp",
                "all",
                str(path),
                "change would switch the active server list, review .agents/mcp.json first",
                f"mcp:{self.name}:fallback",
            )
            return
        write_object(ctx, "mcp", path, document, changed)


class AntigravityAdapter(JsonAdapter):
    name = "antigravity"
    label = "Antigravity"
    mcp_relative = "mcp_config.json"
    server_keys = ("mcpServers",)
    toggle = "disabled"


class ZCodeAdapter(JsonAdapter):
    name = "zcode"
    label = "ZCode"
    mcp_relative = "cli/config.json"
    server_keys = ("mcp", "servers")
    toggle = "enabled"

    def fallback_active(self, ctx) -> bool:
        # The native list replaces (rather than merges with) the shared list.
        # Check both transitions: hiding existing tools and reactivating dormant ones.
        fallback = _safe_relative(ctx.env.home, ".agents/mcp.json", "MCP fallback")
        ctx.plan.observe(fallback)
        try:
            shared = read_object(fallback).get("mcpServers", {})
        except ValueError as exc:
            raise WorkspaceError("cannot verify ZCode fallback configuration") from exc
        if not isinstance(shared, dict):
            raise WorkspaceError("invalid ZCode fallback server list")
        return bool(shared)
