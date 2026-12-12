"""DeepSeek Harness (DSH) adapter.

Skills use the shared discovery directory documented in the adapter matrix.
MCP servers
become ``dsh-mcp-client`` plugin insert entries inside one marker-delimited
block of ``$DSH_HOME/profiles/<profile>/cordis.patch.yml``; everything outside
that block is preserved byte-for-byte, and a handwritten entry that would
collide with a generated ``mcp-<name>`` id is a conflict. Rules go to
``$DSH_HOME/AGENTS.md`` marker blocks.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..models import Change, TextWrite
from ..paths import is_linklike
from ..workspace import Extension, ServerSpec, WorkspaceError
from .base import Adapter, TargetEnv
from .table import reconcile_services

BEGIN_MARKER = "# >>> BEGIN SKILLFERRY DSH MCP >>>"
END_MARKER = "# <<< END SKILLFERRY DSH MCP <<<"
PROFILE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
INSERT_ID_RE = re.compile(r"^    - id: (mcp-[A-Za-z0-9_-]+)\s*$")
SERVER_NAME_RE = re.compile(r'^\s+serverName: "?([A-Za-z0-9_-]+)"?\s*$')
COMMAND_RE = re.compile(r'^\s+command: ("(?:[^"\\]|\\.)*")\s*$')
ARGS_RE = re.compile(r"^\s+args: (\[.*\])\s*$")
ENV_KEY_RE = re.compile(r'^\s+"?([A-Za-z_][A-Za-z0-9_]*)"?\s*:\s*("(?:[^"\\]|\\.)*")\s*$')


def _entry_lines(
    server: ServerSpec, resolved: dict[str, str], *, legacy: bool = False
) -> list[str]:
    lines = [
        "- insert:",
        f"    - id: mcp-{server.name}",
        "      name: '@deepseek-ai/dsh-mcp-client'",
        "      config:",
        f"        serverName: {server.name if legacy else json.dumps(server.name)}",
        "        transport: stdio",
        f"        command: {json.dumps(server.command)}",
        f"        args: {json.dumps(list(server.args))}",
    ]
    if resolved:
        lines.append("        env:")
        for key, value in sorted(resolved.items()):
            lines.append(f"          {key if legacy else json.dumps(key)}: {json.dumps(value)}")
    lines.append("        failOnStartupError: false")
    return lines


def desired_block_text(
    servers: list[ServerSpec], resolved: dict[str, dict[str, str]], *, legacy: bool = False
) -> str:
    entries: list[str] = []
    for server in sorted(servers, key=lambda item: item.name):
        entries.extend(_entry_lines(server, resolved.get(server.name, {}), legacy=legacy))
    return "\n".join([BEGIN_MARKER, *entries, END_MARKER]) + "\n"


def _parse_current_block(text: str, known_names: set[str]) -> dict[str, dict[str, Any]] | None:
    """Parse the generated block shape; return None when it is unrecognizable."""
    entries: dict[str, dict[str, Any]] = {}
    current_name: str | None = None
    in_env = False
    for line in text.splitlines():
        match = INSERT_ID_RE.match(line)
        if match:
            # Sibling insert entries; each new id starts the next entry.
            current_name = match.group(1)
            in_env = False
            continue
        if current_name is None:
            continue
        stripped = line.strip()
        if stripped == "env:":
            in_env = True
            continue
        if in_env:
            env_match = ENV_KEY_RE.match(line)
            if env_match:
                entry = entries.setdefault(
                    current_name, {"command": None, "args": [], "env": {}, "server": None}
                )
                try:
                    entry["env"][env_match.group(1)] = json.loads(env_match.group(2))
                except json.JSONDecodeError:
                    return None
                continue
            in_env = False
        server_match = SERVER_NAME_RE.match(line)
        if server_match:
            entries.setdefault(
                current_name, {"command": None, "args": [], "env": {}, "server": None}
            )["server"] = server_match.group(1)
            continue
        command_match = COMMAND_RE.match(line)
        if command_match:
            try:
                value = json.loads(command_match.group(1))
            except json.JSONDecodeError:
                return None
            entries.setdefault(
                current_name, {"command": None, "args": [], "env": {}, "server": None}
            )["command"] = value
            continue
        args_match = ARGS_RE.match(line)
        if args_match:
            try:
                value = json.loads(args_match.group(1))
            except json.JSONDecodeError:
                return None
            entries.setdefault(
                current_name, {"command": None, "args": [], "env": {}, "server": None}
            )["args"] = list(value) if isinstance(value, list) else []
    for name in known_names:
        entry = entries.get(f"mcp-{name}")
        if entry is None or entry.get("server") != name or entry.get("command") is None:
            return None
    return entries


def _block_spans(lines: list[str]) -> tuple[int | None, int | None]:
    begin = [i for i, line in enumerate(lines) if line.rstrip("\r\n").strip() == BEGIN_MARKER]
    end = [i for i, line in enumerate(lines) if line.rstrip("\r\n").strip() == END_MARKER]
    if not begin and not end:
        return None, None
    if len(begin) != 1 or len(end) != 1 or begin[0] >= end[0]:
        raise WorkspaceError(
            "the DSH patch file must contain exactly one complete SKILLFERRY MCP block"
        )
    return begin[0], end[0]


def _preferred_newline(original: str, platform: str) -> str:
    first_lf = original.find("\n")
    if first_lf >= 0:
        return "\r\n" if first_lf > 0 and original[first_lf - 1] == "\r" else "\n"
    return "\r\n" if platform == "windows" else "\n"


def _with_newline(text: str, newline: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", newline)


class DshAdapter(Adapter):
    name = "dsh"
    label = "DeepSeek Harness"
    plan_all_servers = True
    protected_names = (
        "settings.yaml",
        "sessions",
        "storages",
        "cordis.yml",
        "package.json",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
        "node_modules",
    )
    protected_mcp_servers = ("node_repl",)

    def skill_dir(self, env: TargetEnv) -> Path:
        raw = env.home / ".agents" / "skills"
        if is_linklike(raw.parent) or is_linklike(raw):
            raise ValueError(f"skills target may not be a symlink or junction: {raw}")
        return raw.resolve()

    def rules_file(self, env: TargetEnv) -> Path:
        return env.dsh_home / "AGENTS.md"

    def managed_roots(self, env: TargetEnv) -> list[Path]:
        return [env.dsh_home, env.home / ".agents"]

    def mcp_file(self, env: TargetEnv) -> Path:
        if not PROFILE_NAME_RE.fullmatch(env.dsh_profile):
            raise ValueError(
                "DSH profile must be one directory name of letters, digits, dot, "
                "underscore, or hyphen, starting with a letter or digit"
            )
        target = env.dsh_home / "profiles" / env.dsh_profile / "cordis.patch.yml"
        codex_home = env.codex_home
        if target.resolve() == codex_home or codex_home in target.resolve().parents:
            raise ValueError("refusing to target Codex-owned configuration")
        return target

    def rules_grade(self, strategy: str) -> tuple[str, tuple[str, ...]]:
        if strategy == "marker":
            return "native", ("marker-delimited blocks in $DSH_HOME/AGENTS.md",)
        if strategy == "include":
            return "degraded", ("@path import behavior in DSH AGENTS.md is unverified",)
        return "degraded", ("copy strategy replaces the whole AGENTS.md file",)

    def grade_mcp(self, server: ServerSpec) -> tuple[str, tuple[str, ...]]:
        if server.transport != "stdio":
            return "manual", (f"transport '{server.transport}' is not auto-rendered",)
        notes = ["inserted as dsh-mcp-client entries in the profile cordis.patch.yml"]
        if server.env:
            return "translated", ("secret references resolved at apply", *notes)
        return "translated", tuple(notes)

    def grade_extension(self, extension: Extension) -> tuple[str, tuple[str, ...]]:
        return "manual", ("DSH plugin installs are user-owned",)

    def manual_mcp_instructions(self, server: ServerSpec) -> str:
        return (
            f"add an mcp-{server.name} entry to $DSH_HOME/profiles/<profile>/"
            f"cordis.patch.yml using '@deepseek-ai/dsh-mcp-client' "
            f"(transport {server.transport})"
        )

    def extension_instructions(self, extension: Extension) -> str:
        if extension.source_kind == "manual":
            return extension.instructions or "follow the extension's own install notes"
        if extension.source_kind == "marketplace":
            return f"install '{extension.name}' from {extension.repo} following DSH plugin docs"
        if extension.source_kind == "github":
            return f"fetch {extension.repo}@{extension.ref or 'HEAD'} and follow its install docs"
        return f"enable the local extension at {extension.path} per DSH plugin docs"

    def mcp_plan_all(
        self, ctx, servers: list[ServerSpec], next_state: dict[str, dict[str, Any]]
    ) -> None:
        target = self.mcp_file(ctx.env)
        original = target.read_bytes().decode("utf-8") if target.exists() else ""
        lines = original.splitlines(keepends=True)
        try:
            begin, end = _block_spans(lines)
        except WorkspaceError as exc:
            ctx.conflict("mcp", "all", str(target), str(exc), f"mcp:{ctx.target}:block")
            return
        prefix = "".join(lines[:begin]) if begin is not None else original
        suffix = "".join(lines[end + 1 :]) if end is not None else ""
        current = "".join(lines[begin : end + 1]) if begin is not None else ""
        prior = ctx.previous.get("mcp", {})
        known = set(prior) | {server.name for server in servers}
        for name in sorted(known):
            collision = re.compile(
                rf"""(?:\bid:\s*['"]?mcp-|\bserverName:\s*['"]?){re.escape(name)}(?![\w-])"""
            )
            if collision.search(prefix + suffix):
                ctx.conflict(
                    "mcp",
                    name,
                    str(target),
                    f"handwritten entry for {name} outside managed block",
                    f"mcp:dsh:{name}",
                )
                return

        parsed = _parse_current_block(current, set(prior)) if current else {}
        table = {}
        for identifier, item in (parsed or {}).items():
            name = identifier.removeprefix("mcp-")
            if name not in known or item["server"] != name or item["command"] is None:
                parsed = None
                break
            table[name] = {k: item[k] for k in ("command", "args", "env")}
        normalized = current.replace("\r\n", "\n")
        legacy = (
            _render_table(table) != normalized and _render_table(table, legacy=True) == normalized
        )
        unexpected = parsed is None or (not legacy and _render_table(table) != normalized)
        if unexpected:
            if ctx.resolve("mcp:dsh:block") != "overwrite":
                ctx.conflict(
                    "mcp",
                    "all",
                    str(target),
                    "unrecognized or edited DSH MCP block",
                    "mcp:dsh:block",
                )
                return
            table.clear()
        changed = reconcile_services(ctx, target, servers, next_state, table, typed=False)
        for name in table.keys() - next_state.keys():
            next_state[name] = {"adopted": True}
        if not changed and not unexpected and not legacy:
            return
        newline = _preferred_newline(original, ctx.env.platform)
        block = _with_newline(_render_table(table), newline)
        if begin is None and prefix and block and not prefix.endswith(("\r", "\n")):
            prefix += newline
        merged = prefix + block + suffix
        if merged != original:
            label = "create" if not current else "update"
            ctx.plan.changes.append(Change("mcp", ctx.target, "all", label, str(target)))
            ctx.apply.writes.append(
                TextWrite(target=target, text=merged, mode=0o600, label="cordis.patch.yml")
            )


def _render_table(table: dict, *, legacy: bool = False) -> str:
    if not table:
        return ""
    servers = [
        ServerSpec(name, fields["command"], tuple(fields.get("args", [])), {}, "stdio", None)
        for name, fields in table.items()
    ]
    return desired_block_text(
        servers, {name: fields.get("env", {}) for name, fields in table.items()}, legacy=legacy
    )
