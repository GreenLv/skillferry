"""Adapter contract: every rendering target implements this interface.

An adapter declares *where* each asset type lands, the grade (and evidence
notes) each asset receives, and how MCP servers are rendered into the target's
native format. Grades must be backed by the capability evidence in
docs/AGENT_MATRIX.md — an adapter never claims ``native`` for an untested
behavior.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..models import GradeReport
from ..paths import claude_directory, is_linklike
from ..targets import DEFAULT_TARGETS
from ..workspace import Extension, ServerSpec, Skill

if TYPE_CHECKING:
    from ..render import RenderContext


@dataclass(frozen=True)
class TargetEnv:
    platform: str
    home: Path
    codex_home: Path
    claude_home: Path
    dsh_home: Path
    dsh_profile: str
    antigravity_home: Path
    zcode_home: Path

    def directory(self, name: str) -> Path:
        return getattr(self, f"{name}_home")


def _pick(override: str | None, env_name: str, default: Path, label: str) -> Path:
    if override:
        candidate = Path(override).expanduser()
    elif os.environ.get(env_name):
        candidate = Path(os.environ[env_name]).expanduser()
    else:
        candidate = default
    if is_linklike(candidate):
        raise ValueError(f"{label} may not be a symlink or junction: {candidate}")
    return candidate.resolve()


def _config_root(base: Path, override: str | None, relative: str, active: bool) -> Path:
    # Do not inspect an unselected client's directories, even if they contain links.
    if not active:
        return base / relative
    path = Path(override).expanduser().absolute() if override else base / relative
    if ".." in path.parts:
        raise ValueError("parent traversal in client directory")
    # Check the outer container before resolving a nested root such as .gemini/config.
    current = base if path.is_relative_to(base) else Path(path.anchor)
    parts = path.relative_to(current).parts
    if not parts:
        raise ValueError("select a dedicated client directory")
    for part in parts:
        current = current / part
        if is_linklike(current) or (current.exists() and not current.is_dir()):
            raise ValueError("client directory must not traverse a link, junction or file")
    return current


def resolve_target_env(
    *,
    platform: str,
    home: str | None = None,
    codex_home: str | None = None,
    claude_home: str | None = None,
    dsh_home: str | None = None,
    dsh_profile: str | None = None,
    antigravity_home: str | None = None,
    zcode_home: str | None = None,
    targets: tuple[str, ...] = DEFAULT_TARGETS,
) -> TargetEnv:
    base = Path(home).expanduser().resolve() if home else Path.home()
    if home:
        # An explicitly isolated home must not inherit the user's live agent homes.
        codex_home = codex_home or str(base / ".codex")
        claude_home = claude_home or str(base / ".claude")
        dsh_home = dsh_home or str(base / ".dsh")
    codex, claude, dsh = base / ".codex", base / ".claude", base / ".dsh"
    if "codex" in targets or "dsh" in targets:
        codex = _pick(codex_home, "CODEX_HOME", codex, "codex home")
    if "claude" in targets:
        claude = claude_directory(claude_home, base)
    if "dsh" in targets:
        dsh = _pick(dsh_home, "DSH_HOME", dsh, "dsh home")
    profile = dsh_profile or (os.environ.get("DSH_PROFILE") if not home else None) or "web"
    return TargetEnv(
        platform=platform,
        home=base,
        codex_home=codex,
        claude_home=claude,
        dsh_home=dsh,
        dsh_profile=profile,
        antigravity_home=_config_root(
            base, antigravity_home, ".gemini/config", "antigravity" in targets
        ),
        zcode_home=_config_root(base, zcode_home, ".zcode", "zcode" in targets),
    )


class Adapter(ABC):
    name: str
    label: str
    protected_names: tuple[str, ...] = ()
    protected_mcp_servers: tuple[str, ...] = ()
    inline_includes = False

    @abstractmethod
    def skill_dir(self, env: TargetEnv) -> Path | None: ...

    @abstractmethod
    def rules_file(self, env: TargetEnv) -> Path | None: ...

    @abstractmethod
    def mcp_file(self, env: TargetEnv) -> Path: ...

    @abstractmethod
    def managed_roots(self, env: TargetEnv) -> list[Path]: ...

    def grade_skill(self, skill: Skill) -> GradeReport:
        return GradeReport("skill", skill.name, self.name, "native", ())

    @abstractmethod
    def rules_grade(self, strategy: str) -> tuple[str, tuple[str, ...]]: ...

    @abstractmethod
    def grade_mcp(self, server: ServerSpec) -> tuple[str, tuple[str, ...]]: ...

    @abstractmethod
    def grade_extension(self, extension: Extension) -> tuple[str, tuple[str, ...]]: ...

    def mcp_plan_server(
        self, ctx: RenderContext, server: ServerSpec, next_state: dict[str, dict[str, Any]]
    ) -> None:
        """Plan one stdio server. Adapters that render all servers into one
        file override ``mcp_plan_all`` instead and declare ``plan_all_servers``."""
        raise NotImplementedError(
            f"{self.name} adapter implements neither mcp_plan_server nor mcp_plan_all"
        )

    @abstractmethod
    def manual_mcp_instructions(self, server: ServerSpec) -> str: ...

    @abstractmethod
    def extension_instructions(self, extension: Extension) -> str: ...


def _matches(ctx, actual: dict, expected: dict) -> bool:
    if ctx.plan.resolving:
        return actual == expected
    return actual.keys() == expected.keys()


def _verified_prior(ctx, name, prior, current_values, current_env):
    from ..render.mcp import env_values

    if not prior or "mcp" in ctx.legacy or prior.get("adopted"):
        return False
    if current_values != prior.get("values"):
        return False
    if ctx.resolve(f"mcp:{ctx.target}:{name}") in ("adopt", "overwrite"):
        return False
    expected = env_values(ctx, name, prior.get("env_refs", {}))
    return expected is not None and _matches(ctx, current_env, expected)


def mcp_entry_decision(
    ctx: RenderContext,
    *,
    name: str,
    path: str,
    current_values: dict | None,
    source_values: dict,
    current_env: dict,
    resolved_env: dict,
    env_refs: dict,
    prior: dict,
) -> tuple[str, dict]:
    """A preview compares keys only. Recompute against values during locked apply."""
    next_entry = {"values": source_values, "env_refs": dict(env_refs)}
    if current_values is None:
        return "create", next_entry
    if (
        not ctx.plan.resolving
        and resolved_env
        and ctx.resolve(f"mcp:{ctx.target}:{name}") == "overwrite"
    ):
        # The approved preview includes the possible write if the value rotated.
        return "update", next_entry
    if current_values == source_values and _matches(ctx, current_env, resolved_env):
        return ("adopt" if not prior else "none"), next_entry
    identifier = f"mcp:{ctx.target}:{name}"
    if _verified_prior(ctx, name, prior, current_values, current_env):
        return "update", next_entry
    if ctx.resolve(identifier) == "overwrite":
        return "update", next_entry
    if ctx.resolve(identifier) == "adopt":
        return "adopt-local", {"adopted": True}
    ctx.conflict(
        "mcp",
        name,
        path,
        "unregistered or locally modified service; verify any rotated values",
        identifier,
    )
    return "conflict", {}


def mcp_removal_decision(
    ctx: RenderContext,
    *,
    name: str,
    path: str,
    current_values: dict | None,
    current_env: dict,
    prior: dict,
) -> str:
    if current_values is None:
        return "absent"
    identifier = f"mcp:{ctx.target}:{name}"
    if prior.get("adopted") or ctx.resolve(identifier) == "adopt":
        return "keep"
    if ctx.resolve(identifier) == "overwrite" or _verified_prior(
        ctx, name, prior, current_values, current_env
    ):
        return "delete"
    ctx.conflict(
        "mcp",
        name,
        path,
        "managed entry changed before source removal",
        identifier,
    )
    return "conflict"
