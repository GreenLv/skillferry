"""Build a full SyncPlan: grades, changes, conflicts, and apply operations."""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

from .adapters.base import TargetEnv, resolve_target_env
from .adapters.registry import get_adapter
from .models import SUPPORTED_PLATFORMS, SUPPORTED_TARGETS, SyncPlan, TargetApply
from .paths import is_linklike
from .render import RenderContext
from .render.mcp import plan_extensions, plan_mcp
from .render.rules import plan_rules
from .render.skills import plan_skills
from .routing import select
from .state import (
    bind,
    bound_records,
    ledger_file,
    ledger_target,
    load_ledger,
    read_ledger,
    state_root,
    workspace_id,
)
from .transfer import secret_files
from .workspace import (
    WorkspaceError,
    _validate_protect_declarations,
    load_extensions,
    load_mcp_registry,
    load_skills,
    load_workspace,
    workspace_targets,
)


def detect_platform(requested: str) -> str:
    if requested != "auto":
        if requested not in SUPPORTED_PLATFORMS:
            raise WorkspaceError(f"unsupported platform: {requested}")
        return requested
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise WorkspaceError(f"cannot map host platform {sys.platform!r}")


def _check_protect(
    plan: SyncPlan, apply: TargetApply, env: TargetEnv, declared: tuple[str, ...]
) -> None:
    """Any operation target covered by [protect] or an adapter-protected name
    becomes a conflict instead of a write."""
    adapter = get_adapter(apply.target)
    for op_path in (
        [copy.target for copy in apply.copies]
        + [write.target for write in apply.writes]
        + [delete.target for delete in apply.deletes]
    ):
        for entry in declared:
            candidate = (env.home / entry).resolve()
            if op_path.resolve() == candidate or candidate in op_path.resolve().parents:
                plan.conflicts.append(
                    _conflict_protect(apply.target, op_path, f"[protect] path: {entry}")
                )
                continue
            if "/" not in entry and entry in op_path.parts:
                plan.conflicts.append(
                    _conflict_protect(apply.target, op_path, f"[protect] name: {entry}")
                )
        for name in adapter.protected_names:
            if name in op_path.parts:
                plan.conflicts.append(
                    _conflict_protect(apply.target, op_path, f"protected on this target: {name}")
                )


def _conflict_protect(target: str, path: Path, reason: str):
    from .models import Conflict

    return Conflict("protect", target, str(path), str(path), reason, f"protect:{target}")


def _check_client_roots(env: TargetEnv, selected: tuple[str, ...], workspace: Path) -> None:
    """An override cannot turn a private install into a shared or cross-client write."""
    for name in ("antigravity", "zcode"):
        if name not in selected:
            continue
        root = env.directory(name)
        reserved = [
            workspace.resolve(),
            state_root(),
            env.home / ".agents",
            *(env.directory(other) for other in SUPPORTED_TARGETS if other != name),
        ]
        for path in reserved:
            if root.is_relative_to(path) or path.is_relative_to(root):
                raise WorkspaceError(f"{name} needs a separate client directory")


def build_plan(
    workspace_root: Path,
    *,
    requested_platform: str = "auto",
    targets: tuple[str, ...] | None = None,
    hostname: str | None = None,
    home: str | None = None,
    codex_home: str | None = None,
    claude_home: str | None = None,
    dsh_home: str | None = None,
    antigravity_home: str | None = None,
    zcode_home: str | None = None,
    dsh_profile: str | None = None,
    resolutions: dict[str, str] | None = None,
    allow_local: bool = True,
    skill_names: tuple[str, ...] = (),
    _resolving: bool = False,
) -> SyncPlan:
    workspace_root = workspace_root.expanduser().absolute()
    platform = detect_platform(requested_platform)
    selected = tuple(dict.fromkeys(targets)) if targets else workspace_targets(workspace_root)
    unknown = sorted(set(selected) - set(SUPPORTED_TARGETS))
    if unknown:
        raise WorkspaceError(f"unsupported targets: {unknown}")
    env = resolve_target_env(
        platform=platform,
        home=home,
        codex_home=codex_home,
        claude_home=claude_home,
        dsh_home=dsh_home,
        antigravity_home=antigravity_home,
        zcode_home=zcode_home,
        targets=selected,
        dsh_profile=dsh_profile,
    )
    _check_client_roots(env, selected, workspace_root)
    plan = SyncPlan(
        workspace_root=workspace_root,
        platform=platform,
        targets=selected,
        homes={name: env.directory(name) for name in selected},
        dsh_profile=env.dsh_profile,
    )
    plan.resolving = _resolving
    if not _resolving:

        def refresh(resolve: bool) -> SyncPlan:
            return build_plan(
                workspace_root,
                requested_platform=platform,
                targets=selected,
                hostname=hostname,
                home=str(env.home),
                codex_home=str(env.codex_home),
                claude_home=str(env.claude_home),
                dsh_home=str(env.dsh_home),
                antigravity_home=str(env.antigravity_home),
                zcode_home=str(env.zcode_home),
                dsh_profile=env.dsh_profile,
                resolutions=resolutions,
                allow_local=allow_local,
                skill_names=skill_names,
                _resolving=resolve,
            )

        plan.refresh = refresh
    if state_root().is_relative_to(workspace_root.resolve()):
        raise WorkspaceError("state storage must stay outside the workspace")
    ledger_path = ledger_file(workspace_id(workspace_root))
    plan.observe(ledger_path)
    ledger = load_ledger(workspace_root)
    contexts = []
    destinations = {}
    hidden = secret_files(workspace_root.resolve())
    for secret in hidden:
        if secret == workspace_root.resolve() / "workspace.toml":
            raise WorkspaceError("secret source overlaps the workspace manifest")
    resources = set()

    for target in selected:
        adapter = get_adapter(target)
        ws = load_workspace(
            workspace_root,
            target=target,
            platform=platform,
            hostname=hostname,
            allow_local=allow_local,
        )
        _validate_protect_declarations(ws)
        skills = load_skills(ws)
        selection = select(ws, skills, skill_names)
        plan.routes[target] = selection.routes
        servers = {} if skill_names else load_mcp_registry(ws)
        extensions = {} if skill_names else load_extensions(ws)
        plan.provenance[target] = {
            key: [
                "host overlay" if layer.startswith("overlays/host/") else layer for layer in layers
            ]
            for key, layers in ws.provenance.items()
            if any(label != "workspace.toml" for label in layers)
        }
        apply = TargetApply(target=target, roots=adapter.managed_roots(env))
        locations = {"skills": adapter.skill_dir(env)}
        if target == "antigravity":
            locations["references"] = env.antigravity_home / "skills.json"
        if not skill_names:
            locations.update(
                rules=adapter.rules_file(env),
                mcp=adapter.mcp_file(env),
                extensions=plan.homes[target],
            )
        locations = {k: path for k, path in locations.items() if path is not None}
        destinations[target] = locations
        entry = ledger_target(ledger, target)
        previous, legacy = bound_records(entry, locations)
        if skill_names and previous.get("skills") and "skills" in legacy:
            raise WorkspaceError("run a full target sync to verify the legacy ledger first")
        for name in selection.ordered:
            resources.update(skills[name].files.values())
        if not skill_names:
            resources.update(ws.instructions.blocks.values())
            if ws.instructions.common:
                resources.add(ws.instructions.common)
            resources.update([ws.mcp.registry, ws.extensions.manifest])
        resources.update(
            [
                ws.root / "workspace.toml",
                ws.overlays.target_dir / f"{target}.toml",
                ws.overlays.platform_dir / f"{platform}.toml",
            ]
        )
        if allow_local:
            resources.add(ws.root / "workspace.local.toml")
        if ws.overlays.host_dir:
            resources.add(ws.overlays.host_dir / f"{ws.hostname}.toml")
        if hidden.intersection(resources):
            raise WorkspaceError("secret file overlaps a portable input")
        ctx = RenderContext(
            ws=ws,
            adapter=adapter,
            env=env,
            target=target,
            plan=plan,
            apply=apply,
            skills=skills,
            servers=servers,
            extensions=extensions,
            previous=previous,
            legacy=legacy,
            resolutions=resolutions or {},
        )
        contexts.append((ctx, selection))
        if not skill_names:
            plan.observe(locations["rules"])
            plan_rules(ctx)
            if servers or previous.get("mcp"):
                plan.observe(locations["mcp"])
        plan.applies[target] = apply

    for source in resources:
        plan.observe(source)
    retained, services = _retained_claims(ledger, destinations, ledger_path, plan, contexts)
    if not skill_names:
        for ctx, _ in contexts:
            path = destinations[ctx.target]["mcp"]
            owners = services[path]
            prior = ctx.previous.get("mcp", {})
            requested = {
                name
                for name, server in ctx.servers.items()
                if server.transport == "stdio"
                and (server.targets is None or ctx.target in server.targets)
            }
            collisions = owners & (requested | prior.keys())
            if ctx.target == "dsh" and (requested or prior) and owners:
                # This adapter rewrites one block. A service-level decision cannot
                # authorize replacing a peer workspace's part of that block.
                collisions = owners
            for name in sorted(collisions):
                ctx.conflict(
                    "mcp",
                    name,
                    str(path),
                    "another workspace owns this service; reconcile ownership first",
                    f"mcp:{ctx.target}:{name}",
                )
            if not collisions:
                plan_mcp(ctx)
            plan_extensions(ctx)
    plan_skills(contexts, retained)
    seen = set()
    for ctx, _ in contexts:
        apply = ctx.apply
        target = ctx.target
        entry = ledger_target(ledger, target)
        apply.ledger = bind(entry, destinations[target], ctx.next_ledger)
        if apply.ledger != entry:
            plan.ledger_changed = True
        for item in [*apply.copies, *apply.writes, *apply.deletes]:
            path = item.target
            if path in seen or path in hidden or path.is_relative_to(workspace_root.resolve()):
                ctx.conflict("protect", "all", str(path), "overlapping output path", "path")
            seen.add(path)
        _check_protect(plan, apply, env, ctx.ws.protect.paths)
        # A coalesced write to a shared directory is subject to every owner's protection.
        for other, _ in contexts:
            if other is ctx or not destinations[target].get("skills"):
                continue
            if destinations[target].get("skills") == destinations[other.target].get("skills"):
                shared = TargetApply(
                    target=other.target, copies=apply.copies, deletes=apply.deletes
                )
                _check_protect(plan, shared, env, other.ws.protect.paths)
    if any(name in ("codex", "dsh") and routes for name, routes in plan.routes.items()):
        plan.warnings.append(
            "Codex and DSH share a Skill directory. Recent Antigravity and ZCode clients "
            "can also discover those Skills even when not selected."
        )

    plan.changes.sort(key=lambda item: (item.target, item.kind, item.name, item.path))
    plan.conflicts.sort(key=lambda item: (item.target, item.kind, item.name, item.path))
    plan.grades.sort(key=lambda item: (item.kind, item.name, item.target))
    return plan


def _retained_claims(ledger, destinations, ledger_path, plan, contexts):
    """Retain every claim not reconciled in the current target, location and scope."""
    retained = defaultdict(list)
    services = defaultdict(set)
    scopes = {ctx.target: selection.scope for ctx, selection in contexts}
    roots = {loc["skills"] for loc in destinations.values() if "skills" in loc}
    configs = {loc["mcp"] for loc in destinations.values() if "mcp" in loc}
    ledgers = [(ledger, True)]
    for other in ledger_path.parent.glob("ws-*.json"):
        if other == ledger_path:
            continue
        if is_linklike(other):
            raise WorkspaceError("unsafe ownership ledger")
        plan.observe(other)
        ledgers.append((read_ledger(other), False))
    for data, own in ledgers:
        for target, entry in data["targets"].items():
            active = destinations.get(target, {}) if own else {}
            locations = entry.get("locations", {})
            legacy = entry.get("legacy", {})
            for root in roots:
                scope = scopes.get(target)
                records = locations.get("skills", {}).get(str(root), legacy.get("skills", {}))
                for name, items in records.items():
                    if root == active.get("skills") and (scope is None or name in scope):
                        continue
                    for rel, record in items.items():
                        retained[root / name / rel].append(record)
            for path in configs:
                if path == active.get("mcp"):
                    continue
                records = locations.get("mcp", {}).get(str(path), {})
                if (
                    not records
                    and target in destinations
                    and destinations[target].get("mcp") == path
                ):
                    records = legacy.get("mcp", {})
                services[path].update(records)
    return retained, services
