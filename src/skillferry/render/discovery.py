"""Decide when clients can use a shared Skill without owning or copying it."""

from __future__ import annotations

from pathlib import Path

from ..models import GradeReport
from ..routing import Selection
from ..state import file_record
from ..workspace import _safe_relative
from . import RenderContext


def shared_updates(contexts) -> dict[Path, Path | None]:
    """Project pending installs and removals before either borrowing client plans."""
    updates = {}
    for ctx, _ in contexts:
        for op in ctx.apply.copies:
            updates[op.target] = op.source
        for removal in ctx.apply.deletes:
            updates[removal.target] = None
    return updates


def _shared_match(ctx, name, root, updates):
    entries = ctx.plan.observe_tree(root)
    files = {rel: root / rel for rel in entries if not rel.endswith("/")}
    for path, source in updates.items():
        if path.is_relative_to(root):
            rel = path.relative_to(root).as_posix()
            if source is None:
                files.pop(rel, None)
            else:
                files[rel] = source
    wanted = ctx.skills[name].files
    if files.keys() != wanted.keys():
        return False
    for rel, actual in files.items():
        ctx.plan.observe(actual)
        if file_record(actual) != file_record(wanted[rel]):
            return False
    return True


def _warn_cli_shadow(ctx, name):
    """The Antigravity CLI also searches two legacy personal directories."""
    for folder in (".gemini/skills", ".gemini/antigravity-cli/skills"):
        path = _safe_relative(ctx.env.home, f"{folder}/{name}/SKILL.md", "CLI Skill")
        ctx.plan.observe(path)
        if path.is_file():
            ctx.plan.warnings.append(
                f"antigravity: {name} may be shadowed by a CLI-specific Skill, check /skills"
            )
            ctx.plan.routes[ctx.target][name]["possible_shadow"] = True
            return


def select_copies(
    ctx: RenderContext, selection: Selection, updates: dict[Path, Path | None]
) -> Selection:
    """Only an owner may write the shared tree. Borrowers only compare contents."""
    target = ctx.target
    plan = ctx.plan
    mode = getattr(ctx.ws.skills, f"{target}_mode")
    previous = ctx.previous.get("skills", {})
    directory = ctx.adapter.skill_dir(ctx.env)
    copies = []
    for name, route in selection.routes.items():
        requested = name in selection.ordered
        if target not in route["targets"] and selection.scope is not None:
            plan.warnings.append(
                f"{target}: {name} is excluded by its {route['source']} target list"
            )
        if not requested and not route["paused"] and name not in previous:
            continue
        shared = _safe_relative(ctx.env.home, f".agents/skills/{name}", "shared Skill")
        entry = _safe_relative(shared, "SKILL.md", "shared Skill")
        plan.observe(entry)
        visible = updates.get(entry, entry if entry.is_file() else None) is not None
        if not requested:
            if visible:
                plan.warnings.append(
                    f"{target}: {name} may remain visible in the shared Skill directory"
                )
            continue
        private = _safe_relative(directory, f"{name}/SKILL.md", "private Skill")
        plan.observe(private)
        if target == "antigravity":
            _warn_cli_shadow(ctx, name)
        if target == "zcode" and len(ctx.skills[name].description) > 1024:
            plan.warnings.append(f"zcode: {name} description exceeds 1024 characters")
        if mode == "reference":
            continue
        if mode == "copy" or private.exists() or name in previous or not visible:
            copies.append(name)
            if visible:
                route["possible_shadow"] = True
                plan.warnings.append(
                    f"antigravity: private {name} takes priority over the shared copy"
                    if target == "antigravity"
                    else f"zcode: both private and shared copies of {name} may appear, "
                    "check the active Skill in the client"
                )
            continue

        # No prior private copy, no manifest and no additional claim on the file.
        route["directory"] = "shared"
        route["ownership"] = "external"
        if not _shared_match(ctx, name, shared, updates):
            route["files_match"] = False
            ctx.conflict(
                "skill",
                name,
                str(entry),
                f'shared Skill differs, reconcile it or select skills.{target}_mode = "copy"',
                f"skill:{target}:{name}:shared",
            )
            continue
        if any(p.is_relative_to(shared) for p in updates):
            route["files_match"] = False
        note = "reuses the shared Skill without acquiring ownership"
        plan.grades.append(GradeReport("skill", name, target, "native", (note,)))
        if target == "antigravity":
            plan.warnings.append(
                f"antigravity: shared {name} requires App 2.36.0+ or CLI 1.5.16+, "
                "use copy mode on older versions"
            )
    # Keep the dependency order from the original selection, even when some are reused.
    chosen = set(copies)
    ordered = tuple(n for n in selection.ordered if n in chosen)
    return Selection(ordered, selection.scope, selection.routes)
