"""Report separate evidence for files, dependencies and client discovery."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from .targets import SUPPORTED_TARGETS, TARGETS
from .workspace import SKILL_NAME_RE, WorkspaceError


def desktop_status(target: str) -> str:
    """A positive hint from a conventional installation. Never start a client."""
    app = TARGETS[target].desktop
    if not app:
        return "unknown"
    if sys.platform == "darwin":
        locations = [
            root / f"{app}.app" / "Contents" / "Info.plist"
            for root in (Path("/Applications"), Path.home() / "Applications")
        ]
    elif sys.platform == "win32":
        roots = [Path(os.environ[k]) for k in ("ProgramFiles", "LOCALAPPDATA") if os.getenv(k)]
        locations = [
            base / app / f"{app}.exe" for root in roots for base in (root, root / "Programs")
        ]
    elif sys.platform.startswith("linux"):
        locations = [
            root / f"{app.lower()}.desktop"
            for root in (Path("/usr/share/applications"), Path.home() / ".local/share/applications")
        ]
    else:
        return "unknown"
    return "detected" if any(p.is_file() for p in locations) else "unknown"


def diagnose(plan, evidence: Path | None = None) -> dict:
    observations = {}
    if evidence:
        try:
            data = json.loads(evidence.read_text(encoding="utf-8"))
            if (
                not isinstance(data, dict)
                or type(data.get("schema_version")) is not int
                or data["schema_version"] != 1
                or not isinstance(data.get("loaded"), list)
            ):
                raise ValueError
            for item in data["loaded"]:
                key = item["target"], item["skill"]
                if (
                    key in observations
                    or key[0] not in SUPPORTED_TARGETS
                    or not SKILL_NAME_RE.fullmatch(key[1])
                    or not re.fullmatch(r"[a-f0-9]{64}", item["sha256"])
                ):
                    raise ValueError
                observations[key] = item["sha256"]
        except (KeyError, TypeError, ValueError) as exc:
            raise WorkspaceError("invalid client load evidence") from exc

    result = {}
    for target in plan.targets:
        target_conflict = any(c.target == target for c in plan.conflicts)
        target_drift = any(c.target == target and c.action != "adopt" for c in plan.changes)
        binary = shutil.which(TARGETS[target].command)
        loads = {}
        for name, route in plan.routes[target].items():
            if "sha256" not in route:
                continue
            observed = observations.get((target, name))
            state = "unknown"
            if observed is not None:
                state = (
                    "reported-loaded"
                    if observed == route["sha256"] and route["files_match"]
                    else "stale"
                )
            loads[name] = state
            if not route["files_match"]:
                target_drift = True
        result[target] = {
            "files": "conflict" if target_conflict else "drift" if target_drift else "match",
            "secret_values": "unknown"
            if any(key.startswith(f"mcp:{target}:") for key in plan.pending)
            else "not-required",
            "skill_dependencies": "resolved",
            "mcp_commands": {
                name: "found" if shutil.which(command) else "missing"
                for name, command in sorted(plan.commands.get(target, {}).items())
            },
            "client_available": bool(binary),
            "cli_command": TARGETS[target].command,
            "desktop": desktop_status(target),
            "client_loading": loads,
        }
    return result
