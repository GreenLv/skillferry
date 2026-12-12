"""Ownership decisions for MCP entries stored as separate TOML or JSON tables."""

from __future__ import annotations

from collections.abc import MutableMapping

from ..render.mcp import resolved_env
from .base import mcp_entry_decision, mcp_removal_decision


def reconcile_services(ctx, target, servers, next_state, table: MutableMapping, *, typed: bool):
    """Patch only managed keys and keep all other fields, even on adoption."""
    changed = []
    previous = ctx.previous.get("mcp", {})
    desired = {server.name: server for server in servers}
    owned = {"command", "args", "env"}
    if typed:
        owned.add("type")

    for name in sorted(desired.keys() | previous.keys()):
        identifier = f"mcp:{ctx.target}:{name}"
        prior = previous.get(name, {})
        current = table.get(name)
        values = None
        env = {}
        if name in table:
            if not isinstance(current, MutableMapping):
                ctx.conflict("mcp", name, str(target), "invalid service table", identifier)
                continue
            plain = current.unwrap() if hasattr(current, "unwrap") else current
            args = plain.get("args", [])
            env = plain.get("env", {})
            if (
                not isinstance(plain.get("command"), str)
                or plain.get("type", "stdio") != "stdio"
                or "url" in plain
                or "serverUrl" in plain
                or "httpUrl" in plain
                or not isinstance(args, list)
                or not all(isinstance(arg, str) for arg in args)
                or not isinstance(env, dict)
                or not all(isinstance(v, str) for v in env.values())
            ):
                ctx.conflict(
                    "mcp",
                    name,
                    str(target),
                    "existing service is not a valid stdio entry; review its transport and fields",
                    identifier,
                )
                continue
            values = {"command": plain["command"], "args": args}
            if typed:
                values["type"] = "stdio"

        if name not in desired:
            action = mcp_removal_decision(
                ctx,
                name=name,
                path=str(target),
                current_values=values,
                current_env=env,
                prior=prior,
            )
            if action == "delete":
                if set(current) - owned and ctx.resolve(identifier) != "overwrite":
                    ctx.conflict(
                        "mcp",
                        name,
                        str(target),
                        "service has unowned fields; keep it or confirm removal",
                        identifier,
                    )
                    continue
                del table[name]
                changed.append(name)
            if action != "conflict":
                next_state.pop(name, None)
            continue

        server = desired[name]
        resolved = resolved_env(ctx, server)
        if resolved is None:
            continue
        source = {"command": server.command, "args": list(server.args)}
        if typed:
            source["type"] = "stdio"
        action, record = mcp_entry_decision(
            ctx,
            name=name,
            path=str(target),
            current_values=values,
            current_env=env,
            source_values=source,
            resolved_env=resolved,
            env_refs=server.env,
            prior=prior,
        )
        if action == "conflict":
            continue
        next_state[name] = record
        if action not in ("create", "update"):
            continue
        if current is None:
            table[name] = {}
            current = table[name]
        for field, value in {**source, "env": resolved}.items():
            if field in ("args", "env") and not value:
                current.pop(field, None)
            elif current.get(field) != value:
                current[field] = value
        changed.append(name)
    return changed
