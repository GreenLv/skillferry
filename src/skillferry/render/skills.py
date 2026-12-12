"""Reconcile each physical Skill file once, across all requested adapters."""

from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from ..models import Change, FileCopy, FileDelete, GradeReport
from ..paths import is_linklike
from ..routing import Selection
from ..state import file_record
from ..workspace import SKILL_NAME_RE, WorkspaceError, _safe_relative
from . import RenderContext
from .discovery import select_copies, shared_updates
from .references import plan_references


@dataclass
class Claim:
    ctx: RenderContext
    name: str
    relative: str
    source: Path | None
    previous: dict | None

    @property
    def identifier(self) -> str:
        return f"skill:{self.ctx.target}:{self.name}:{self.relative}"

    def register(self, record: dict) -> None:
        entries = self.ctx.next_ledger["skills"].setdefault(self.name, {})
        entries[self.relative] = record


def plan_skills(
    contexts: list[tuple[RenderContext, Selection]],
    retained: dict[Path, list[dict]],
) -> None:
    owners = [pair for pair in contexts if pair[0].target not in ("antigravity", "zcode")]
    _plan_copies(owners, retained)
    updates = shared_updates(owners)
    borrowers = []
    for ctx, selection in contexts:
        if ctx.target in ("antigravity", "zcode"):
            borrowers.append((ctx, select_copies(ctx, selection, updates)))
    _plan_copies(borrowers, retained)
    for ctx, selection in contexts:
        if ctx.target == "antigravity":
            plan_references(ctx, selection)


def _plan_copies(contexts, retained) -> None:
    claims: dict[Path, list[Claim]] = defaultdict(list)
    for ctx, selection in contexts:
        directory = ctx.adapter.skill_dir(ctx.env)
        previous = ctx.previous.get("skills", {})
        records = deepcopy(previous)
        # An entirely borrowed selection grants no ownership. Clear old records
        # on removal, but never create a claim just for discovering a Skill.
        if previous or selection.ordered or "skills" in ctx.legacy:
            ctx.next_ledger["skills"] = records
        for name in selection.ordered:
            skill = ctx.skills[name]
            if directory is None:
                report = GradeReport("skill", name, ctx.target, "unsupported", ("no directory",))
            else:
                report = ctx.adapter.grade_skill(skill)
            ctx.plan.grades.append(report)
        if directory is None:
            continue
        for name in [*selection.ordered, *sorted(set(previous) - set(selection.ordered))]:
            if selection.scope is not None and name not in selection.scope:
                continue
            if not SKILL_NAME_RE.fullmatch(name):
                raise WorkspaceError("invalid Skill name in ledger")
            records.pop(name, None)
            old = previous.get(name, {})
            sources = ctx.skills[name].files if name in selection.ordered else {}
            for rel in sorted(set(sources) | set(old)):
                path = _safe_relative(directory, f"{name}/{rel}", "Skill destination")
                claims[path].append(Claim(ctx, name, rel, sources.get(rel), old.get(rel)))

    for path, group in claims.items():
        _reconcile(path, group, retained.get(path, []))


def _reconcile(path: Path, claims: list[Claim], retained: list[dict]) -> None:
    desired = [claim for claim in claims if claim.source]
    owner = (desired or claims)[0]
    ctx = owner.ctx
    plan = ctx.plan

    def conflict(reason: str) -> None:
        ctx.conflict("skill", owner.name, str(path), reason, owner.identifier)

    def change(action: str) -> None:
        plan.changes.append(Change("skill", ctx.target, owner.name, action, str(path)))

    if is_linklike(path) or (path.exists() and not path.is_file()):
        conflict("target is a link or non-file entry")
        return
    plan.observe(path)
    current = file_record(path) if path.exists() else None
    previous = [c.previous for c in claims if c.previous and "skills" not in c.ctx.legacy]
    if not desired:
        if retained or not current:
            return
        for claim in claims:
            route = plan.routes[claim.ctx.target].get(claim.name)
            if route is not None and "files_match" in route:
                route["files_match"] = False
        if not previous or any(record != current for record in previous):
            decision = ctx.resolve(owner.identifier)
            if decision == "adopt":
                return
            if decision != "overwrite":
                conflict("ownership unverified or file changed before source removal")
                return
        change("delete")
        ctx.apply.deletes.append(FileDelete(path))
        return

    inputs = []
    for claim in desired:
        plan.observe(claim.source)
        inputs.append(file_record(claim.source))
    expected = inputs[0]
    if any(record != expected for record in inputs):
        conflict("different sources require different content at the same path")
        return
    if current != expected:
        for claim in desired:
            plan.routes[claim.ctx.target][claim.name]["files_match"] = False
    if current == expected:
        if not any(c.previous for c in desired):
            change("adopt")
    elif any(record != expected for record in retained):
        conflict("another owner requires this shared file; include all affected targets")
        return
    elif current is None:
        change("create")
        ctx.apply.copies.append(FileCopy(owner.source, path))
    else:
        if not previous or any(record != current for record in previous):
            choices = {c.ctx.resolve(c.identifier) for c in desired} - {"conflict"}
            if choices == {"adopt"}:
                for claim in desired:
                    claim.register(current)
                return
            if choices != {"overwrite"}:
                conflict("unregistered file or managed file modified locally")
                return
        change("update")
        ctx.apply.copies.append(FileCopy(owner.source, path))
    for claim in desired:
        claim.register(expected)
