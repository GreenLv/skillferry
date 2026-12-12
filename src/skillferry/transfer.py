"""Select, inspect and copy the same immutable input bytes for portable transfers."""

from __future__ import annotations

import os
import stat
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .paths import is_linklike
from .secrets import parse_secret_ref, scan_text, validate_secret_ref
from .workspace import (
    WorkspaceError,
    _parse_server_spec,
    _split_mcp_overlay,
    load_mcp_registry,
    load_workspace,
)

IGNORED = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "build",
    "dist",
    "node_modules",
    ".ds_store",
    "thumbs.db",
    ".distribution",
    ".tox",
    ".cache",
}
PRIVATE = {
    "state",
    "backups",
    "secrets",
    "workspace.local.toml",
    "auth.json",
    "history.jsonl",
    ".credentials.json",
    "credentials.json",
    "sessions",
    "logs",
    ".claude.json",
    ".codex",
    ".claude",
    ".dsh",
    ".gemini",
    ".zcode",
    ".agents",
    ".antigravity",
    "shell-snapshots",
    "telemetry",
    ".netrc",
    ".npmrc",
    ".pypirc",
    ".git-credentials",
    ".config",
    "usage-data",
    "cache",
    ".env",
    ".codex-global-state.json",
    ".ssh",
    ".aws",
    ".gnupg",
}
PRIVATE_SUFFIXES = (
    ".sqlite",
    ".sqlite-shm",
    ".sqlite-wal",
    ".db",
    ".secret",
    ".key",
    ".pem",
    ".db-wal",
    ".db-shm",
    ".sqlite3",
    ".local.toml",
    ".pfx",
    ".p12",
)


def ignored(name: str) -> bool:
    return name.casefold() in IGNORED or name.casefold().endswith((".pyc", ".pyo"))


def private(name: str) -> bool:
    name = name.casefold()
    return name in PRIVATE or name.endswith(PRIVATE_SUFFIXES) or name.startswith(".env.")


def walk_files(source: Path, *, exclude=()):
    """Do not descend into caches or traverse directory links on any platform."""
    if is_linklike(source):
        raise ValueError(f"symlink or junction is not portable: {source.name}")
    for entry in sorted(source.iterdir()):
        if is_linklike(entry):
            raise ValueError(f"symlink or junction is not portable: {entry.name}")
        if ignored(entry.name) or entry in exclude:
            continue
        if entry.is_dir():
            if private(entry.name):
                yield entry
            else:
                yield from walk_files(entry, exclude=exclude)
        elif entry.is_file():
            yield entry
        else:
            raise ValueError(f"non-regular file: {entry.name}")


@dataclass(frozen=True)
class Asset:
    relative: Path
    data: bytes
    executable: bool

    def write(self, destination: Path) -> None:
        path = destination / self.relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(self.data)
        if self.executable:
            path.chmod(0o755)


def inspect_tree(source: Path, *, export=False, exclude=(), forbid=(), classify=None):
    files: list[Asset] = []
    findings: list[str] = []
    for entry in walk_files(source, exclude=exclude):
        rel = entry.relative_to(source)
        if private(entry.name) or (
            classify and classify(entry.name) in ("LOCAL-ONLY", "SENSITIVE")
        ):
            if not export:
                findings.append(f"{rel}: private or runtime filename")
            continue
        try:
            info = entry.stat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                findings.append(f"{rel}: linked or irregular file")
                continue
            data = entry.read_bytes()
            text = data.decode("utf-8")
            if "\x00" in text:
                raise UnicodeError
        except UnicodeError:
            findings.append(f"{rel}: opaque binary content requires manual review")
            continue
        except OSError:
            findings.append(f"{rel}: cannot inspect content")
            continue
        findings.extend(scan_text(text, label=str(rel)))
        if any(
            word and (word.casefold() in text.casefold() or word.casefold() in str(rel).casefold())
            for word in forbid
        ):
            findings.append(f"{rel}: forbidden literal present")
        files.append(Asset(rel, data, bool(info.st_mode & 0o111)))
    return files, findings


def _values(data):
    if isinstance(data, dict):
        for child in data.values():
            yield from _values(child)
    elif isinstance(data, list):
        for child in data:
            yield from _values(child)
    elif isinstance(data, str):
        yield data


def secret_files(root: Path, *, exporting: bool = False) -> set[Path]:
    """Find references in every layer, including inactive and private overrides."""
    from pathlib import PurePosixPath

    ws = load_workspace(root, target="codex", platform="linux", base_only=True)
    local = root / "workspace.local.toml"
    host = ws.overlays.host_dir
    configs = {root / "workspace.toml", ws.mcp.registry, local}
    for layer in (ws.overlays.target_dir, ws.overlays.platform_dir, host):
        if layer and layer.is_dir():
            configs.update(layer.glob("*.toml"))
    hidden = set()
    if exporting:
        from .state import state_root

        if host:
            hidden.add(host)
        if state_root().is_relative_to(root):
            raise WorkspaceError("state storage must stay outside the workspace")
        load_mcp_registry(ws)
    documents = {}
    for path in sorted(configs):
        if is_linklike(path):
            raise WorkspaceError("configuration may not be a symlink or junction")
        if not path.exists():
            continue
        try:
            with path.open("rb") as handle:
                doc = tomllib.load(handle)
        except (OSError, ValueError) as exc:
            raise WorkspaceError("cannot inspect secret references in configuration") from exc
        documents[path] = doc
        portable = path != local and not (host and path.is_relative_to(host))
        for value in _values(doc):
            if not parse_secret_ref(value):
                continue
            kind, spec = validate_secret_ref(value, workspace_root=root, label="configuration")
            if kind == "file":
                if exporting and portable and PurePosixPath(spec).is_absolute():
                    raise WorkspaceError("use a relative file reference or a private overlay")
                hidden.add((root / spec).resolve())
    if exporting:
        servers = documents.get(ws.mcp.registry, {}).get("servers", {})
        for path, doc in documents.items():
            if path in (root / "workspace.toml", ws.mcp.registry):
                continue
            for name, override in _split_mcp_overlay(doc.get("mcp", {}), "mcp").items():
                if name not in servers or "platform" in override:
                    raise WorkspaceError("invalid service in configuration overlay")
                _parse_server_spec(
                    name, {**servers[name], **override}, ws=ws, label=f"mcp.servers.{name}"
                )
        if hidden.intersection({root / "workspace.toml", ws.mcp.registry, ws.extensions.manifest}):
            raise WorkspaceError("secret source overlaps a portable manifest")
    return hidden


def export_workspace(workspace: Path, destination: Path, forbid: list[str]) -> int:
    source = workspace.expanduser().absolute()
    destination = destination.expanduser().absolute()
    if is_linklike(source) or is_linklike(destination):
        raise WorkspaceError("export refused: linked source or destination")
    source, destination = source.resolve(), destination.resolve()
    if source in destination.parents or source == destination:
        raise WorkspaceError("export refused: choose a destination outside the workspace")
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise WorkspaceError(f"export destination is not empty: {destination}")
    try:
        hidden = secret_files(source, exporting=True)
        files, findings = inspect_tree(source, export=True, exclude=hidden, forbid=forbid)
    except ValueError as exc:
        raise WorkspaceError(f"export refused: {exc}") from exc
    if findings:
        raise WorkspaceError("export refused: " + "; ".join(findings))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "export"
        stage.mkdir()
        for file in files:
            file.write(stage)
        # Check the exact staged configuration. An edit during selection must
        # never turn a private input into an exported file.
        try:
            prohibited = secret_files(stage, exporting=True)
            if any(path.exists() for path in prohibited):
                raise WorkspaceError("secret source in staged output")
        except ValueError as exc:
            raise WorkspaceError("export refused: inconsistent staged configuration") from exc
        # Windows cannot atomically replace an existing directory.
        existing = destination.exists()
        if existing:
            destination.rmdir()
        try:
            os.rename(stage, destination)
        except OSError:
            if existing:
                destination.mkdir(exist_ok=True)
            raise
    return len(files)
