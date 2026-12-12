"""Own individual Antigravity discovery entries without taking over the manifest."""

from __future__ import annotations

import os
from pathlib import Path

from ..adapters.json_config import read_object, write_object
from ..models import GradeReport
from ..routing import Selection
from ..transfer import ignored, inspect_tree
from ..workspace import _safe_relative
from . import RenderContext


def _key(path: Path) -> str:
    # Do not resolve or read arbitrary paths supplied by an existing manifest.
    return os.path.normcase(os.path.normpath(path))


def _entries(document: dict) -> list[dict]:
    entries = document.setdefault("entries", [])
    inherited = document.get("inherits", [])
    if not isinstance(entries, list) or not isinstance(inherited, list):
        raise ValueError
    for item in [*entries, *inherited]:
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("path"), str)
            or not item["path"]
            or "\x00" in item["path"]
        ):
            raise ValueError
        for key in ("include_only", "exclude"):
            values = item.get(key, [])
            if not isinstance(values, list) or not all(isinstance(x, str) for x in values):
                raise ValueError
    excluded = document.get("exclude", [])
    if not isinstance(excluded, list) or not all(isinstance(x, str) for x in excluded):
        raise ValueError
    return entries


def _overlaps(entry, parent, source):
    """Compare folder, collection and single-file references without reading them."""
    candidate = Path(os.path.normpath(parent / entry["path"]))
    if candidate.name.casefold() == "skill.md":
        candidate = candidate.parent
    return _key(candidate) == _key(source.parent) or _key(candidate.name) == _key(source.name)


def _review_source(ctx, name):
    skill = ctx.skills[name]
    tree = ctx.plan.observe_tree(skill.directory)
    # A live folder exposes every file, including normally filtered caches.
    if any(ignored(Path(item).name) for item in tree):
        return False
    if {item for item in tree if not item.endswith("/")} != set(skill.files):
        return False
    _, findings = inspect_tree(skill.directory)
    return not findings


def plan_references(ctx: RenderContext, selection: Selection) -> None:
    path = ctx.env.antigravity_home / "skills.json"
    old = ctx.previous.get("references", {})
    desired = selection.ordered if ctx.ws.skills.antigravity_mode == "reference" else ()
    names = set(desired) | set(old)
    if selection.scope is not None:
        names.intersection_update(selection.scope)
    if not names and not selection.ordered:
        return
    ctx.plan.observe(path)
    if not names and not path.exists():
        return
    try:
        document = read_object(path)
        entries = _entries(document)
    except ValueError:
        if not names:
            ctx.plan.warnings.append("antigravity: check the existing skills.json for errors")
            return
        ctx.conflict(
            "skill", "all", str(path), "invalid skill discovery manifest", "references:antigravity"
        )
        return
    for name in selection.ordered:
        if name in desired:
            continue
        # Personal manifests supplement the standard folders. Exclusions are literal.
        if name in document.get("exclude", ()):
            ctx.plan.warnings.append(f"antigravity: skills.json excludes {name} from discovery")
        elif any(
            item != old.get(name) and _overlaps(item, path.parent, ctx.skills[name].directory)
            for item in entries
        ):
            selection.routes[name]["possible_shadow"] = True
            ctx.plan.warnings.append(f"antigravity: skills.json may also supply {name}")
    if not names:
        return
    if desired:
        ctx.plan.warnings.append(
            "Antigravity reads live folders. Later edits and new files are visible without apply."
        )
        if document.get("inherits"):
            ctx.plan.warnings.append("Check inherited Antigravity manifests for name collisions.")
    records = dict(old)
    ctx.next_ledger["references"] = records
    changed = []
    remove = {op.target for op in ctx.apply.deletes}
    for name in sorted(names):
        identifier = f"skill:antigravity:{name}:reference"
        prior = old.get(name)
        route = selection.routes.get(name, {})
        if prior is not None:
            if (
                not isinstance(prior, dict)
                or set(prior) != {"path"}
                or not isinstance(prior["path"], str)
                or Path(prior["path"]).name != name
                or not Path(prior["path"]).is_absolute()
                or entries.count(prior) != 1
                or any(
                    item != prior and _overlaps(item, path.parent, Path(prior["path"]))
                    for item in entries
                )
            ):
                ctx.conflict(
                    "skill", name, str(path), "managed reference changed or missing", identifier
                )
                continue
        if name not in desired:
            entries.remove(prior)
            records.pop(name)
            changed.append(name)
            continue
        source = ctx.skills[name].directory
        wanted = {"path": str(source)}
        private = _safe_relative(ctx.adapter.skill_dir(ctx.env), f"{name}/SKILL.md", "Skill")
        if private.exists() and private not in remove:
            ctx.conflict(
                "skill", name, str(private), "a private copy would shadow the reference", identifier
            )
            continue
        if not _review_source(ctx, name):
            ctx.conflict(
                "skill",
                name,
                str(path),
                "unsafe or excluded content in reference folder",
                identifier,
            )
            continue
        if name in document.get("exclude", ()):
            ctx.conflict("skill", name, str(path), "manifest excludes this Skill", identifier)
            continue
        collisions = [
            entry for entry in entries if entry != prior and _overlaps(entry, path.parent, source)
        ]
        if collisions:
            ctx.conflict("skill", name, str(path), "ambiguous existing reference", identifier)
            continue
        ctx.plan.grades.append(
            GradeReport("skill", name, ctx.target, "translated", ("live folder via skills.json",))
        )
        if prior == wanted:
            continue
        if prior:
            entries[entries.index(prior)] = wanted
        else:
            entries.append(wanted)
        records[name] = wanted
        changed.append(name)
        route["files_match"] = False
    if changed:
        write_object(ctx, "skill", path, document, changed)
