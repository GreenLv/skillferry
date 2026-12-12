"""Import classification: PORTABLE / LOCAL-ONLY / SENSITIVE / UNKNOWN.

Importers read an existing agent's local state and draft a target-neutral
workspace: portable assets are copied, secrets are converted to
``secret:env/NAME`` references and never copied, machine-local state is
skipped, and everything unrecognized is listed for human review.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import tomlkit

from ..paths import is_linklike
from ..secrets import ENV_NAME_RE, check_command, looks_like_secret
from ..targets import SUPPORTED_TARGETS
from ..transfer import ignored, inspect_tree
from ..workspace import SERVER_NAME_RE, WorkspaceError, skill_metadata

CLASSIFICATIONS = ("PORTABLE", "LOCAL-ONLY", "SENSITIVE", "UNKNOWN")

RUNTIME_NAMES = (
    "sessions",
    "logs",
    "cache",
    "state",
    "backups",
    "projects",
    "desktop",
    "marketplace",
    "trust",
    "plugins",
    "node_modules",
    ".git",
    "debug",
    "ide",
    "telemetry",
    "usage-data",
    "stats-cache.json",
    "shell-snapshots",
)
SENSITIVE_NAMES = ("auth.json", ".credentials.json", "credentials.json", "history.jsonl")
IGNORED_NAMES = {".DS_Store", "Thumbs.db", ".gitkeep"}
RULE_MARKER_RE = re.compile(r"<!--\s*(?:BEGIN|END)\s+SKILLFERRY\s+RULES\s+[A-Za-z0-9_.-]+\s*-->")


@dataclass(frozen=True)
class Finding:
    rel: str
    classification: str
    note: str
    action: str  # copied | converted | skipped | listed


@dataclass
class ImportReport:
    source: str
    output: Path
    findings: list[Finding] = field(default_factory=list)

    def public_dict(self) -> dict:
        return {
            "schema_version": 1,
            "source": self.source,
            "output": str(self.output),
            "findings": [asdict(item) for item in self.findings],
        }


def dematerialize_rules(text: str) -> str:
    """Remove target-side ownership delimiters while preserving rule content."""

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [
        line
        for line in normalized.splitlines()
        if not RULE_MARKER_RE.fullmatch(line.strip())
        and not line.startswith("<!-- SKILLFERRY OWNER")
    ]
    rendered = "\n".join(lines).rstrip("\n")
    return rendered + "\n" if rendered else ""


def prepare_output(path: Path) -> Path:
    path = path.expanduser().absolute()
    if is_linklike(path):
        raise ValueError(f"destination may not be a symlink or junction: {path}")
    path = path.resolve()
    if path.exists() and any(path.iterdir()):
        raise ValueError(f"destination is not empty: {path}")
    path.mkdir(parents=True, exist_ok=True)
    return path


def audit_tree(source: Path, *, label: str) -> list[str]:
    return inspect_tree(source, classify=classify_name)[1]


def copy_tree(source: Path, destination: Path, *, label: str) -> None:
    files, findings = inspect_tree(source, classify=classify_name)
    if findings:
        raise ValueError(f"{label} is not safely portable: {findings[0]}")
    for asset in files:
        asset.write(destination)


def import_skills(source: Path, report: ImportReport) -> None:
    if is_linklike(source):
        raise ValueError("skills root may not be a symlink or junction")
    if not source.is_dir():
        return
    requirements = {}
    for child in sorted(source.iterdir()):
        if is_linklike(child):
            raise ValueError("skills contain a symlink or junction")
        if ignored(child.name) or not (child / "SKILL.md").is_file():
            continue
        rel = f"skills/{child.name}"
        files, findings = inspect_tree(child, classify=classify_name)
        if findings:
            review = all(
                "long base64-ish blob" in reason or "opaque binary" in reason for reason in findings
            )
            report.findings.append(
                Finding(
                    rel,
                    "UNKNOWN" if review else "SENSITIVE",
                    f"{'review required' if review else 'blocked'} ({findings[0]})",
                    "skipped",
                )
            )
            continue
        try:
            content = next(asset.data for asset in files if asset.relative == Path("SKILL.md"))
            *_, requirements[child.name] = skill_metadata(child / "SKILL.md", content)
        except WorkspaceError:
            report.findings.append(Finding(rel, "UNKNOWN", "review skill metadata", "skipped"))
            continue
        for asset in files:
            asset.write(report.output / rel)
        report.findings.append(Finding(rel, "PORTABLE", "inspected skill files", "copied"))
    for name, deps in requirements.items():
        for dep in deps:
            if dep not in requirements:
                report.findings.append(
                    Finding(
                        f"skills/{name}/requires/{dep}",
                        "UNKNOWN",
                        "dependency missing from draft; resolve before applying",
                        "listed",
                    )
                )


def registry_entries(servers: dict, report: ImportReport, *, codex: bool) -> dict:
    """Produce only valid stdio templates. Never write the original environment."""
    entries = {}
    for name, server in sorted(servers.items()):
        label = f"config.toml [mcp_servers.{name}]" if codex else f".claude.json mcpServers.{name}"
        if codex and name == "node_repl":
            report.findings.append(Finding(label, "LOCAL-ONLY", "embedded server", "skipped"))
            continue
        if not SERVER_NAME_RE.fullmatch(name):
            report.findings.append(Finding("mcp", "UNKNOWN", "invalid service name", "skipped"))
            continue
        if (
            not isinstance(server, dict)
            or "url" in server
            or server.get("type", "stdio") != "stdio"
        ):
            report.findings.append(Finding(label, "UNKNOWN", "unsupported transport", "skipped"))
            continue
        command, args, env = server.get("command"), server.get("args", []), server.get("env", {})
        if (
            not isinstance(command, str)
            or not command.strip()
            or not isinstance(args, list)
            or not all(isinstance(arg, str) for arg in args)
            or not isinstance(env, dict)
            or not all(ENV_NAME_RE.fullmatch(k) and isinstance(v, str) for k, v in env.items())
        ):
            report.findings.append(
                Finding(label, "UNKNOWN", "invalid command, arguments or environment", "skipped")
            )
            continue
        try:
            check_command(command, args, label)
        except WorkspaceError:
            report.findings.append(
                Finding(label, "SENSITIVE", "review service command privately", "skipped")
            )
            continue
        entry = {"command": command}
        if args:
            entry["args"] = args
        if env:
            entry["env"] = {key: f"secret:env/{key}" for key in sorted(env)}
            for key, value in sorted(env.items()):
                classification = "SENSITIVE" if looks_like_secret(value) else "PORTABLE"
                report.findings.append(
                    Finding(
                        f"{label}.env.{key}",
                        classification,
                        "value omitted; set the environment variable on each target",
                        "converted",
                    )
                )
        for key in sorted(set(server) - {"command", "args", "env", "type"}):
            sensitive = key.lower() in ("headers", "http_headers", "bearer_token_env_var")
            report.findings.append(
                Finding(
                    f"{label}.{key}",
                    "SENSITIVE" if sensitive else "UNKNOWN",
                    "target-specific setting omitted",
                    "skipped",
                )
            )
        entries[name] = entry
    return entries


def write_registry(destination: Path, entries: dict[str, dict]) -> None:
    text = tomlkit.dumps({"servers": entries})
    (destination / "mcp/servers.toml").write_text(text, encoding="utf-8")


def classify_name(name: str) -> str:
    if name in SENSITIVE_NAMES:
        return "SENSITIVE"
    if name in RUNTIME_NAMES:
        return "LOCAL-ONLY"
    if name.endswith((".sqlite", ".sqlite-shm", ".sqlite-wal", ".db")):
        return "LOCAL-ONLY"
    return "UNKNOWN"


def workspace_manifest_text() -> str:
    return """schema_version = 1

[skills]
directory = "skills"
# Set default_targets here only to restrict which clients may use these Skills.

[instructions]
common = "instructions/global.md"

[mcp]
registry = "mcp/servers.toml"

[extensions]
manifest = "extensions/manifest.toml"

[overlays]
platform_dir = "overlays/platform"
target_dir = "overlays/target"

[protect]
paths = []
"""


def empty_manifests(output: Path) -> None:
    (output / "instructions").mkdir(parents=True, exist_ok=True)
    (output / "instructions" / "global.md").write_text(
        "# Portable instructions\n"
        "\n"
        "# Rules written here are rendered into each agent's global instructions\n"
        "# file by `skillferry apply` (marker-delimited blocks by default).\n",
        encoding="utf-8",
    )
    (output / "mcp").mkdir(parents=True, exist_ok=True)
    (output / "mcp" / "servers.toml").write_text(
        "# Non-secret MCP connection templates.\n"
        "# env values must be secret:env/NAME or secret:file/PATH references.\n"
        "\n"
        "[servers]\n",
        encoding="utf-8",
    )
    (output / "extensions").mkdir(parents=True, exist_ok=True)
    (output / "extensions" / "manifest.toml").write_text(
        "# Expected-state extension declarations (source + pinned version).\n\n[extensions]\n",
        encoding="utf-8",
    )
    (output / "overlays" / "platform").mkdir(parents=True, exist_ok=True)
    (output / "overlays" / "target").mkdir(parents=True, exist_ok=True)
    for platform in ("macos", "windows", "linux"):
        (output / "overlays" / "platform" / f"{platform}.toml").write_text(
            f"# Platform-specific overrides for {platform}.\n", encoding="utf-8"
        )
    for target in SUPPORTED_TARGETS:
        (output / "overlays" / "target" / f"{target}.toml").write_text(
            f"# Target-specific overrides for {target}.\n", encoding="utf-8"
        )
    (output / "skills").mkdir(parents=True, exist_ok=True)
    (output / "skills" / ".gitkeep").write_text("", encoding="utf-8")
    (output / ".gitignore").write_text(
        "workspace.local.toml\nstate/\nbackups/\nsecrets/\n*.secret\n.DS_Store\n",
        encoding="utf-8",
    )
