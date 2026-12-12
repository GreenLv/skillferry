"""Thin migration from the legacy codex-profile-sync bundle format.

The old bundle's portable pieces — the skills directory and the MCP servers
declared in config/common.toml — become workspace assets. Literal env values
turn into ``secret:env/NAME`` references. Codex-only named profiles are listed
as manual follow-ups and never copied. The old bundle is never modified.
"""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .importers.base import (
    ImportReport,
    empty_manifests,
    import_skills,
    prepare_output,
    registry_entries,
    workspace_manifest_text,
    write_registry,
)
from .paths import is_linklike
from .workspace import _safe_relative


@dataclass(frozen=True)
class MigrationNote:
    kind: str
    rel: str
    note: str


@dataclass
class MigrationReport:
    bundle: Path
    output: Path
    notes: list[MigrationNote] = field(default_factory=list)

    def public_dict(self) -> dict:
        return {
            "schema_version": 1,
            "bundle": str(self.bundle),
            "output": str(self.output),
            "notes": [asdict(item) for item in self.notes],
        }


def _read_sync_toml(bundle: Path) -> dict:
    manifest = _safe_relative(bundle, "sync.toml", "sync.toml")
    if not manifest.is_file():
        raise ValueError(f"not a codex-profile-sync bundle (missing sync.toml): {bundle}")
    with manifest.open("rb") as handle:
        return tomllib.load(handle)


def _registry_from_config(bundle: Path, report: MigrationReport) -> dict[str, dict]:
    path = _safe_relative(bundle, "config/common.toml", "config")
    if not path.is_file():
        return {}
    with path.open("rb") as handle:
        config = tomllib.load(handle)
    servers = config.get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("invalid legacy MCP settings")
    draft = ImportReport("codex", report.output)
    entries = registry_entries(servers, draft, codex=True)
    report.notes.extend(MigrationNote(item.action, item.rel, item.note) for item in draft.findings)
    return entries


def migrate_codex_profile_sync(bundle: Path, output: Path) -> MigrationReport:
    bundle = bundle.expanduser().absolute()
    if is_linklike(bundle):
        raise ValueError(f"bundle may not be a symlink or junction: {bundle}")
    bundle = bundle.resolve()
    data = _read_sync_toml(bundle)
    destination = prepare_output(output)
    report = MigrationReport(bundle=bundle, output=destination)
    empty_manifests(destination)

    skills = data.get("skills", {})
    skills_enabled = bool(skills.get("enabled", False)) if isinstance(skills, dict) else False
    skills_rel = str(skills.get("directory", "skills")) if isinstance(skills, dict) else "skills"
    skills_dir = _safe_relative(bundle, skills_rel, "skills.directory")
    if skills_enabled and skills_dir.is_dir():
        draft = ImportReport("codex", destination)
        import_skills(skills_dir, draft)
        report.notes.extend(
            MigrationNote(item.action, item.rel, item.note) for item in draft.findings
        )
    else:
        report.notes.append(
            MigrationNote("skipped", "skills", "skills were disabled in the old bundle")
        )

    named_profiles = data.get("named_profiles", {})
    if isinstance(named_profiles, dict) and named_profiles.get("directory"):
        report.notes.append(
            MigrationNote(
                "manual",
                str(named_profiles.get("directory")),
                "Codex-only named profile configs are not portable assets; "
                "review them manually or drop them",
            )
        )

    entries = _registry_from_config(bundle, report)
    if entries:
        write_registry(destination, entries)
        report.notes.append(
            MigrationNote("copied", "mcp/servers.toml", f"{len(entries)} server(s) converted")
        )

    manifest = destination / "workspace.toml"
    manifest.write_text(workspace_manifest_text(), encoding="utf-8")
    report.notes.append(
        MigrationNote(
            "written",
            "workspace.toml",
            "draft workspace manifest; review and git-commit before applying",
        )
    )
    return report
