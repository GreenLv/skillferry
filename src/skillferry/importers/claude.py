"""Import from an existing Claude Code setup into a draft workspace."""

from __future__ import annotations

import json
from pathlib import Path

from ..paths import claude_config, claude_directory, is_linklike
from ..secrets import scan_text
from .base import (
    Finding,
    ImportReport,
    classify_name,
    dematerialize_rules,
    empty_manifests,
    import_skills,
    prepare_output,
    registry_entries,
    workspace_manifest_text,
    write_registry,
)


def _registry_entries(claude_json: Path, report: ImportReport) -> dict[str, dict]:
    try:
        document = json.loads(claude_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        report.findings.append(
            Finding(".claude.json", "UNKNOWN", "cannot parse configuration", "listed")
        )
        return {}
    if not isinstance(document, dict):
        report.findings.append(
            Finding(".claude.json", "UNKNOWN", "root is not an object", "listed")
        )
        return {}
    servers_table = document.get("mcpServers", {})
    if not isinstance(servers_table, dict):
        report.findings.append(
            Finding(".claude.json", "UNKNOWN", "mcpServers is not an object", "listed")
        )
        return {}
    return registry_entries(servers_table, report, codex=False)


def import_claude(*, output: Path, claude_home: Path | None = None) -> ImportReport:
    home = Path.home()
    claude = claude_directory(claude_home, home)

    claude_json = claude_config(claude)
    legacy = claude / ".claude.json"
    if claude_json != legacy and legacy.exists():
        if claude_json.exists():
            raise ValueError("both current and legacy Claude settings exist; reconcile first")
        claude_json = legacy
    destination = prepare_output(output)
    report = ImportReport(source=f"claude:{claude}", output=destination)
    empty_manifests(destination)

    skills = claude / "skills"
    import_skills(skills, report)

    claude_md = claude / "CLAUDE.md"
    if claude_md.is_file() and not is_linklike(claude_md):
        text = dematerialize_rules(claude_md.read_text(encoding="utf-8"))
        report.findings.append(
            Finding(
                "instructions/scope",
                "UNKNOWN",
                "review target-specific rules before sharing the common instructions",
                "listed",
            )
        )
        findings = scan_text(text, label="CLAUDE.md")
        if findings:
            report.findings.append(
                Finding(
                    "CLAUDE.md",
                    "SENSITIVE",
                    f"credential-looking content found ({findings[0]}); not copied",
                    "skipped",
                )
            )
        else:
            (destination / "instructions" / "global.md").write_text(text, encoding="utf-8")
            report.findings.append(
                Finding("instructions/global.md", "PORTABLE", "CLAUDE.md content", "copied")
            )

    if claude_json.is_file() and not is_linklike(claude_json):
        entries = _registry_entries(claude_json, report)
        if entries:
            write_registry(destination, entries)
            report.findings.append(
                Finding(
                    "mcp/servers.toml",
                    "PORTABLE",
                    f"registry written with {len(entries)} server(s)",
                    "copied",
                )
            )

    for child in sorted(claude.iterdir()) if claude.is_dir() else []:
        if child.name in ("CLAUDE.md", ".claude.json", "skills", ".git"):
            continue
        classification = classify_name(child.name)
        if classification == "UNKNOWN":
            report.findings.append(
                Finding(child.name, "UNKNOWN", "not classified; review manually", "listed")
            )
        else:
            report.findings.append(Finding(child.name, classification, "left untouched", "skipped"))

    (destination / "workspace.toml").write_text(workspace_manifest_text(), encoding="utf-8")
    return report
