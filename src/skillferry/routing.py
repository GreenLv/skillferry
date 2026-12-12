"""Resolve one target's Skill dependency graph before making any file decisions."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .targets import TARGETS
from .workspace import Skill, SkillRoute, Workspace, WorkspaceError


def skill_digest(skill: Skill) -> str:
    digest = hashlib.sha256()
    for name, path in sorted(skill.files.items(), key=lambda pair: pair[0].encode()):
        for data in (name.encode("utf-8"), path.read_bytes()):
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)
    return digest.hexdigest()


@dataclass(frozen=True)
class Selection:
    ordered: tuple[str, ...]
    scope: frozenset[str] | None
    routes: dict[str, dict]


class DependencyError(WorkspaceError):
    """Dependency graph prevents safe planning."""


def select(ws: Workspace, skills: dict[str, Skill], requested: tuple[str, ...] = ()) -> Selection:
    rules = ws.skills.routes
    unknown = set(rules) - skills.keys()
    if unknown:
        raise WorkspaceError(f"missing routed Skill: {', '.join(sorted(unknown))}")
    roots = set(requested) if requested else set(skills)
    if roots - skills.keys():
        raise WorkspaceError(f"unknown Skill: {', '.join(sorted(roots - skills.keys()))}")

    ordered: list[str] = []
    visiting: list[str] = []
    routes = {}
    completed = set()

    def visit(name: str) -> None:
        chain = " -> ".join([*visiting, name])
        if name in visiting:
            raise DependencyError(f"dependency cycle: {chain}")
        if name not in skills:
            raise DependencyError(f"missing dependency: {chain}")
        skill = skills[name]
        route = rules.get(name, SkillRoute())
        targets = route.targets or skill.targets or ws.skills.default_targets
        if visiting and (ws.target not in targets or route.paused):
            reason = "paused" if route.paused else f"incompatible with {ws.target}"
            raise DependencyError(f"dependency {reason}: {chain}")
        if name in completed:
            return
        origin = "workspace default"
        if route.targets:
            origin = "workspace route"
        elif skill.targets:
            origin = "Skill metadata"
        deps = route.requires if route.requires is not None else skill.requires
        routes[name] = {
            "targets": list(targets),
            "source": origin,
            "directory": "shared" if TARGETS[ws.target].shared_skills else "target-specific",
            "requires": list(deps),
            "paused": route.paused,
            "version": skill.version,
            "pinned": bool(route.sha256),
        }
        if ws.target in targets and not route.paused:
            if ws.target == "antigravity" and ws.skills.antigravity_mode == "reference":
                if route.sha256:
                    raise WorkspaceError(f"pinned Skill requires copy mode: {name}")
                routes[name]["directory"] = "reference"
            digest = skill_digest(skill)
            if route.sha256 and (skill.version != route.version or digest != route.sha256):
                raise WorkspaceError(f"version or digest mismatch: {chain}")
            routes[name]["sha256"] = digest
            routes[name]["files_match"] = True
            visiting.append(name)
            for dependency in deps:
                visit(dependency)
            visiting.pop()
            ordered.append(name)
        completed.add(name)

    for name in sorted(roots):
        visit(name)
    # Pausing a selected dependency must also respect active users outside the scope.
    if requested and any(n not in ordered for n in roots):
        for name, skill in sorted(skills.items()):
            route = rules.get(name, SkillRoute())
            targets = route.targets or skill.targets or ws.skills.default_targets
            if route.paused or ws.target not in targets:
                continue
            for dep in route.requires if route.requires is not None else skill.requires:
                if dep in roots and dep not in ordered:
                    reason = "paused" if rules.get(dep, SkillRoute()).paused else "incompatible"
                    raise DependencyError(f"dependency {reason}: {name} -> {dep}")
    return Selection(tuple(ordered), frozenset(completed) if requested else None, routes)
