"""Import from an existing Codex setup into a draft workspace."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

from ..paths import is_linklike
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


def import_codex(
    *,
    output: Path,
    codex_home: Path | None = None,
    skills_home: Path | None = None,
) -> ImportReport:
    home = Path.home()
    configured = os.environ.get("CODEX_HOME")
    codex = (
        codex_home or (Path(configured).expanduser() if configured else home / ".codex")
    ).expanduser()
    if is_linklike(codex):
        raise ValueError(f"codex home may not be a symlink or junction: {codex}")
    codex = codex.resolve()
    skills = (skills_home or home / ".agents" / "skills").expanduser()
    if is_linklike(skills):
        raise ValueError(f"skills root may not be a symlink or junction: {skills}")
    skills = skills.resolve()

    destination = prepare_output(output)
    report = ImportReport(source=f"codex:{codex}", output=destination)
    empty_manifests(destination)

    import_skills(skills, report)

    config_path = codex / "config.toml"
    if config_path.is_file() and not is_linklike(config_path):
        try:
            with config_path.open("rb") as handle:
                config = tomllib.load(handle)
        except (OSError, tomllib.TOMLDecodeError):
            report.findings.append(
                Finding("config.toml", "UNKNOWN", "cannot parse configuration", "listed")
            )
            config = {}
        mcp_servers = config.get("mcp_servers", {})
        if isinstance(mcp_servers, dict) and mcp_servers:
            entries = registry_entries(mcp_servers, report, codex=True)
            write_registry(destination, entries)
            report.findings.append(
                Finding(
                    "mcp/servers.toml",
                    "PORTABLE",
                    f"registry written with {len(entries)} server(s)",
                    "copied",
                )
            )

    agents_md = codex / "AGENTS.md"
    if agents_md.is_file() and not is_linklike(agents_md):
        text = dematerialize_rules(agents_md.read_text(encoding="utf-8"))
        report.findings.append(
            Finding(
                "instructions/scope",
                "UNKNOWN",
                "review target-specific rules before sharing the common instructions",
                "listed",
            )
        )
        findings = scan_text(text, label="AGENTS.md")
        if findings:
            report.findings.append(
                Finding(
                    "AGENTS.md",
                    "SENSITIVE",
                    f"credential-looking content found ({findings[0]}); not copied",
                    "skipped",
                )
            )
        else:
            (destination / "instructions" / "global.md").write_text(text, encoding="utf-8")
            report.findings.append(
                Finding("instructions/global.md", "PORTABLE", "AGENTS.md content", "copied")
            )

    for child in sorted(codex.iterdir()) if codex.is_dir() else []:
        if child.name in ("config.toml", "AGENTS.md", ".git"):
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
