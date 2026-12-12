"""Local-only ownership ledger for skillferry.

The ledger records, per workspace and per target, the hash of every file,
marker block, and MCP section that skillferry wrote. ``plan`` uses it to tell
"changed by the user since last apply" (conflict) from "stale managed content"
(safe update), and to adopt identical pre-existing content instead of
overwriting it. The ledger lives under the platform state directory and never
inside the workspace tree, so a public workspace repository stays clean.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Any

from platformdirs import user_state_path

from .paths import is_linklike

STATE_SCHEMA = 2


class StateError(ValueError):
    pass


def state_root() -> Path:
    override = os.environ.get("SKILLFERRY_STATE_DIR")
    root = (
        Path(override).expanduser() if override else user_state_path("skillferry", appauthor=False)
    )
    if is_linklike(root):
        raise StateError("state root must not be a link")
    return root.resolve()


def workspace_id(workspace_root: Path) -> str:
    digest = hashlib.sha256(str(workspace_root.resolve()).encode("utf-8")).hexdigest()
    return f"ws-{digest[:16]}"


def ledger_file(workspace_id: str) -> Path:
    return state_root() / "workspaces" / f"{workspace_id}.json"


def backup_root(workspace_id: str) -> Path:
    return state_root() / "backups" / workspace_id


def empty_ledger(workspace_root: Path) -> dict[str, Any]:
    return {
        "schema_version": STATE_SCHEMA,
        "workspace_id": workspace_id(workspace_root),
        "workspace_root": str(workspace_root.resolve()),
        "platform": None,
        "targets": {},
    }


def load_ledger(workspace_root: Path) -> dict[str, Any]:
    identifier = workspace_id(workspace_root)
    path = ledger_file(identifier)
    if is_linklike(path.parent) or is_linklike(path):
        raise StateError("unsafe ledger path")
    if not path.exists():
        return empty_ledger(workspace_root)
    data = read_ledger(path)
    if data["workspace_root"] != str(workspace_root.resolve()):
        raise StateError("ledger does not match this workspace")
    return data


def read_ledger(path: Path) -> dict[str, Any]:
    """Validate both local and peer ownership data before relying on its claims."""
    if is_linklike(path) or is_linklike(path.parent):
        raise StateError("unsafe ledger path")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StateError("cannot read ownership ledger") from exc
    if (
        not isinstance(data, dict)
        or type(data.get("schema_version")) is not int
        or data["schema_version"] not in (1, STATE_SCHEMA)
        or not isinstance(data.get("workspace_root"), str)
        or data.get("workspace_id") != path.stem
        or not isinstance(data.get("targets"), dict)
    ):
        raise StateError("invalid ownership ledger")
    if data["schema_version"] == 1:
        data["targets"] = {target: {"legacy": entry} for target, entry in data["targets"].items()}
    for entry in data["targets"].values():
        if not isinstance(entry, dict) or not isinstance(entry.get("locations", {}), dict):
            raise StateError("invalid ledger destination")
        for kind, locations in entry.get("locations", {}).items():
            if not isinstance(locations, dict):
                raise StateError("invalid ledger locations")
            for records in locations.values():
                _check_records(kind, records)
        if not isinstance(entry.get("legacy", {}), dict):
            raise StateError("invalid legacy ledger")
        for kind, records in entry.get("legacy", {}).items():
            _check_records(kind, records)
    return data


def _check_records(kind: str, records: dict) -> None:
    if not isinstance(records, dict):
        raise StateError("invalid ledger records")
    if kind in ("skills", "mcp", "extensions", "references") and any(
        not isinstance(record, dict) for record in records.values()
    ):
        raise StateError("invalid ledger entry")
    if kind == "skills" and any(
        not isinstance(record, dict) for files in records.values() for record in files.values()
    ):
        raise StateError("invalid ledger file")
    if kind == "mcp" and any(
        not isinstance(record.get("env_refs", {}), dict)
        or not all(isinstance(v, str) for v in record.get("env_refs", {}).values())
        for record in records.values()
    ):
        raise StateError("invalid ledger references")


def ledger_target(ledger: dict[str, Any], target: str) -> dict[str, dict[str, Any]]:
    entries = ledger["targets"].setdefault(target, {})
    if not isinstance(entries, dict):
        raise StateError(f"ledger target entry must be an object: {target}")
    return entries


def ledger_bytes(ledger: dict[str, Any]) -> bytes:
    return (json.dumps(ledger, indent=2, sort_keys=True) + "\n").encode("utf-8")


def save_ledger(ledger: dict[str, Any], *, expected: tuple | None) -> Path:
    path = ledger_file(str(ledger["workspace_id"]))
    payload = ledger_bytes(ledger)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    from .io_ops import _atomic_write

    _atomic_write(path, payload, 0o600, expected=expected)
    return path


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bytes_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def text_hash(text: str) -> str:
    return bytes_hash(text.encode("utf-8"))


def executable(path: Path) -> bool:
    return bool(stat.S_IMODE(path.stat().st_mode) & 0o111)


def file_record(path: Path) -> dict[str, Any]:
    return {"hash": file_hash(path), "executable": executable(path)}


def snapshot(path: Path) -> tuple | None:
    """Transient confirmation guard. Never serialize content digests of runtime configs."""
    if is_linklike(path):
        raise StateError(f"unsafe link or junction: {path.name}")
    if not path.exists():
        return None
    if not path.is_file():
        raise StateError(f"expected regular file: {path.name}")
    return file_hash(path), stat.S_IMODE(path.stat().st_mode)


def tree_entries(root: Path) -> tuple[str, ...]:
    """Compare membership including excluded files without dereferencing entries."""
    if is_linklike(root):
        raise StateError("unsafe Skill root")
    if not root.exists():
        return ()
    if not root.is_dir():
        raise StateError("expected a Skill directory")
    entries = []
    pending = [root]
    while pending:
        for child in pending.pop().iterdir():
            if is_linklike(child):
                raise StateError("unsafe link or junction in Skill")
            name = child.relative_to(root).as_posix()
            if child.is_dir():
                entries.append(name + "/")
                pending.append(child)
            elif child.is_file() and child.stat().st_nlink == 1:
                entries.append(name)
            else:
                raise StateError("linked or non-regular Skill entry")
    return tuple(sorted(entries))


def bound_records(entry: dict, locations: dict[str, Path]) -> tuple[dict, set[str]]:
    """v1 lacks destination identity. Its records can never authorize silent replacement."""
    result = {}
    legacy = set()
    for kind, path in locations.items():
        records = entry.get("locations", {}).get(kind, {}).get(str(path))
        if records is None and kind in entry.get("legacy", {}):
            records = entry["legacy"][kind]
            legacy.add(kind)
        result[kind] = records or {}
    return result, legacy


def bind(entry: dict, locations: dict[str, Path], updates: dict) -> dict:
    from copy import deepcopy

    result = deepcopy(entry)
    for kind, value in updates.items():
        if kind not in locations:
            continue
        result.setdefault("locations", {}).setdefault(kind, {})[str(locations[kind])] = value
        result.get("legacy", {}).pop(kind, None)
    if not result.get("legacy"):
        result.pop("legacy", None)
    return result
