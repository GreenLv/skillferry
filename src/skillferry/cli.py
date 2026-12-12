"""skillferry CLI: init / import / plan / apply / doctor / status / export / migrate.

Exit codes (doctor semantics carry the contract):
0 = in sync · 1 = error · 2 = safe-to-apply drift · 3 = conflict needs a human.

The tool performs zero network requests; every command is local.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .diagnostics import diagnose
from .importers.base import empty_manifests, workspace_manifest_text
from .importers.claude import import_claude
from .importers.codex import import_codex
from .io_ops import ApplyError, VerificationConflict, apply_plan
from .migrate import migrate_codex_profile_sync
from .paths import is_linklike
from .planner import build_plan, detect_platform
from .routing import DependencyError, skill_digest
from .state import load_ledger
from .targets import SUPPORTED_TARGETS, TARGETS
from .transfer import export_workspace
from .workspace import WorkspaceError, load_skills, load_workspace

EXIT_ERROR = 1
EXIT_DRIFT = 2
EXIT_CONFLICT = 3


def _workspace_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--workspace", type=Path, default=Path.cwd(), help="workspace root (default: cwd)"
    )


def _sync_arguments(parser: argparse.ArgumentParser) -> None:
    _workspace_argument(parser)
    parser.add_argument("--platform", choices=("auto", "macos", "windows", "linux"), default="auto")
    parser.add_argument(
        "--target",
        action="append",
        choices=SUPPORTED_TARGETS,
        help="repeat to override sync_targets or the default clients (codex, claude, dsh)",
    )
    parser.add_argument(
        "--skill", action="append", help="sync only this Skill and its dependencies (repeatable)"
    )
    parser.add_argument("--home", type=Path, help="override the base home directory")
    parser.add_argument("--codex-home", type=Path, help="override CODEX_HOME")
    parser.add_argument("--claude-home", type=Path, help="override the Claude home")
    parser.add_argument("--dsh-home", type=Path, help="override $DSH_HOME")
    parser.add_argument(
        "--antigravity-home", type=Path, help="override the Antigravity config root"
    )
    parser.add_argument("--zcode-home", type=Path, help="override the ZCode root")
    parser.add_argument("--dsh-profile", help="DSH profile name (default: web)")
    parser.add_argument("--json", action="store_true", dest="as_json")


class _JsonParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse includes the raw argument, which may be private.
        raise WorkspaceError("invalid arguments; check the command help")


def _parser(*, json_errors: bool = False) -> argparse.ArgumentParser:
    parser = (_JsonParser if json_errors else argparse.ArgumentParser)(prog="skillferry")
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="create a workspace skeleton")
    init_parser.add_argument("workspace_dir", type=Path)

    import_parser = subparsers.add_parser(
        "import", help="draft a workspace from an existing agent setup"
    )
    import_parser.add_argument("--from", required=True, choices=("codex", "claude"), dest="source")
    import_parser.add_argument("--output", type=Path, required=True)
    import_parser.add_argument("--home", type=Path, help="override the base home directory")
    import_parser.add_argument("--codex-home", type=Path, help="override CODEX_HOME")
    import_parser.add_argument("--claude-home", type=Path, help="override the Claude home")
    import_parser.add_argument("--skills-home", type=Path, help="override ~/.agents/skills")
    import_parser.add_argument("--json", action="store_true", dest="as_json")

    digest = subparsers.add_parser("digest", help="print a Skill content SHA-256")
    _workspace_argument(digest)
    digest.add_argument("name")
    digest.add_argument("--target", choices=SUPPORTED_TARGETS, default="codex")
    digest.add_argument("--platform", default="auto")
    digest.add_argument("--json", action="store_true", dest="as_json")

    for name in ("plan", "apply", "doctor", "status"):
        sub = subparsers.add_parser(name, help=f"{name} the workspace")
        _sync_arguments(sub)
        if name == "doctor":
            sub.add_argument(
                "--strict", action="store_true", help="exit 1 if secret comparisons await apply"
            )
            sub.add_argument("--load-evidence", type=Path, help="external client observations")
        if name == "apply":
            sub.add_argument("--yes", action="store_true", help="skip confirmation")
            sub.add_argument(
                "--resolve",
                action="append",
                default=[],
                metavar="ID=DECISION",
                help="resolve a conflict: <id>=adopt|overwrite|keep-local (repeatable)",
            )

    export_parser = subparsers.add_parser(
        "export", help="copy the workspace without ever expanding secrets"
    )
    _workspace_argument(export_parser)
    export_parser.add_argument("destination", type=Path)
    export_parser.add_argument("--forbid", action="append", default=[])

    migrate_parser = subparsers.add_parser(
        "migrate", help="convert a legacy codex-profile-sync bundle"
    )
    migrate_parser.add_argument(
        "--from", required=True, choices=("codex-profile-sync",), dest="source"
    )
    migrate_parser.add_argument("bundle", type=Path)
    migrate_parser.add_argument("--output", type=Path, required=True)
    migrate_parser.add_argument("--json", action="store_true", dest="as_json")
    return parser


def _init_workspace(path: Path) -> None:
    path = path.expanduser().absolute()
    if is_linklike(path):
        raise WorkspaceError(f"destination may not be a symlink or junction: {path}")
    path = path.resolve()
    if path.exists() and any(path.iterdir()):
        raise WorkspaceError(f"destination is not empty: {path}")
    path.mkdir(parents=True, exist_ok=True)
    empty_manifests(path)
    (path / "workspace.toml").write_text(workspace_manifest_text(), encoding="utf-8")


def _print_plan(plan, *, as_json: bool, extra: dict | None = None) -> None:
    if as_json:
        payload = plan.public_dict()
        if extra:
            payload.update(extra)
        print(json.dumps(payload, indent=2, sort_keys=True))
        return
    print(f"Workspace: {plan.workspace_root}")
    print(f"Platform: {plan.platform}   Targets: {', '.join(plan.targets)}")
    for target, routes in plan.routes.items():
        for name, route in routes.items():
            state = (
                "paused"
                if route["paused"]
                else "selected"
                if target in route["targets"]
                else "excluded"
            )
            version = route["version"] or "unversioned"
            print(
                f"  {target} / {name} ({version}, {state}, {route['source']}, {route['directory']})"
            )
        for key, layers in plan.provenance[target].items():
            print(f"  {target} / {key} from {', '.join(layers)}")
    if plan.pending:
        print("Pending secret verification at apply: " + ", ".join(plan.pending))
    if plan.grades:
        print("\nPortability grades:")
        current: tuple[str, str] | None = None
        for grade in plan.grades:
            key = (grade.kind, grade.name)
            if key != current:
                print(f"  {grade.kind.upper()} {grade.name}")
                current = key
            notes = "   " + "; ".join(grade.notes) if grade.notes else ""
            print(f"    {grade.target:6} {grade.grade}{notes}")
    if plan.changes:
        print("\nChanges:")
        for change in plan.changes:
            print(
                f"  {change.action:7} {change.kind:9} {change.target:6} "
                f"{change.name:24} {change.path}"
            )
    else:
        print("\nChanges: none")
    if plan.conflicts:
        print("\nConflicts:")
        for conflict in plan.conflicts:
            print(
                f"  {conflict.kind:7} {conflict.target:6} {conflict.name:24} "
                f"{conflict.path}\n      {conflict.reason}\n      ID: {conflict.resolution_id}"
            )
    if plan.manual_steps:
        print("\nManual steps:")
        for target, steps in sorted(plan.manual_steps.items()):
            for step in steps:
                print(f"  [{target}] {step}")
    for warning in plan.warnings:
        print(f"Warning: {warning}")
    if extra:
        print("\n" + "\n".join(f"{key}: {value}" for key, value in extra.items()))


def _parse_resolutions(raw: Sequence[str]) -> dict[str, str]:
    resolutions: dict[str, str] = {}
    for item in raw:
        if "=" not in item:
            raise WorkspaceError("--resolve must be <id>=<decision>")
        identifier, decision = item.split("=", 1)
        if decision not in ("adopt", "overwrite", "keep-local"):
            raise WorkspaceError("decision must be adopt|overwrite|keep-local")
        if not identifier or identifier in resolutions:
            raise WorkspaceError("empty or duplicate resolution identifier")
        resolutions[identifier] = decision
    return resolutions


def _build_from_args(args, *, resolutions: dict[str, str] | None = None):
    return build_plan(
        args.workspace,
        requested_platform=args.platform,
        targets=tuple(args.target) if args.target else None,
        home=str(args.home) if args.home else None,
        codex_home=str(args.codex_home) if args.codex_home else None,
        claude_home=str(args.claude_home) if args.claude_home else None,
        dsh_home=str(args.dsh_home) if args.dsh_home else None,
        dsh_profile=args.dsh_profile,
        antigravity_home=str(args.antigravity_home) if args.antigravity_home else None,
        zcode_home=str(args.zcode_home) if args.zcode_home else None,
        resolutions=resolutions,
        skill_names=tuple(args.skill or []),
    )


def _export_shareable(workspace: Path, destination: Path, forbid: list[str]) -> None:
    count = export_workspace(workspace, destination, forbid)
    print(f"Exported {count} file(s) to {destination}")


def main(argv: Sequence[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    json_errors = "--json" in arguments
    try:
        args = _parser(json_errors=json_errors).parse_args(arguments)
        if args.command == "digest":
            ws = load_workspace(
                args.workspace, target=args.target, platform=detect_platform(args.platform)
            )
            skill = load_skills(ws).get(args.name)
            if not skill:
                raise WorkspaceError("unknown Skill")
            digest = skill_digest(skill)
            print(
                json.dumps({"name": skill.name, "version": skill.version, "sha256": digest})
                if args.as_json
                else digest
            )
            return 0
        if args.command == "init":
            _init_workspace(args.workspace_dir)
            print(f"Created workspace skeleton: {args.workspace_dir.expanduser().resolve()}")
            print("No Git repository or remote was created.")
            return 0

        if args.command == "import":
            if args.source == "codex":
                report = import_codex(
                    output=args.output,
                    codex_home=args.codex_home or (args.home / ".codex" if args.home else None),
                    skills_home=args.skills_home
                    or (args.home / ".agents" / "skills" if args.home else None),
                )
            else:
                report = import_claude(
                    output=args.output,
                    claude_home=args.claude_home or (args.home / ".claude" if args.home else None),
                )
            if args.as_json:
                print(json.dumps(report.public_dict(), indent=2, sort_keys=True))
            else:
                for finding in report.findings:
                    print(f"  {finding.classification:10} {finding.rel:56} {finding.note}")
                print(f"\nDraft workspace written to {report.output}")
                print("Review the draft, then git-commit it before running `skillferry apply`.")
            return 0

        if args.command == "export":
            _export_shareable(args.workspace, args.destination, args.forbid)
            return 0

        if args.command == "migrate":
            report = migrate_codex_profile_sync(args.bundle, args.output)
            if args.as_json:
                print(json.dumps(report.public_dict(), indent=2, sort_keys=True))
            else:
                for note in report.notes:
                    print(f"  {note.kind:8} {note.rel:40} {note.note}")
                print(f"\nDraft workspace written to {report.output}")
            return 0

        resolutions = _parse_resolutions(args.resolve) if getattr(args, "resolve", None) else {}
        plan = _build_from_args(args, resolutions=resolutions)

        if args.command == "plan":
            _print_plan(plan, as_json=args.as_json)
            return EXIT_CONFLICT if plan.conflicts else 0

        if args.command == "doctor":
            diagnostics = diagnose(plan, args.load_evidence)
            binaries = {
                name: {
                    "available": info["client_available"],
                    "path": shutil.which(TARGETS[name].command),
                }
                for name, info in diagnostics.items()
            }
            _print_plan(
                plan,
                as_json=args.as_json,
                extra={
                    "binaries": binaries,
                    "env": {"dsh_profile": plan.dsh_profile},
                    "diagnostics": diagnostics,
                },
            )
            if plan.conflicts:
                return EXIT_CONFLICT
            if args.strict and plan.pending:
                return EXIT_ERROR
            return EXIT_DRIFT if plan.changes else 0

        if args.command == "status":
            ledger = load_ledger(plan.workspace_root)
            if args.as_json:
                payload = plan.public_dict()
                payload["ledger"] = {
                    "platform": ledger.get("platform"),
                    "targets": sorted(ledger.get("targets", {})),
                }
                print(json.dumps(payload, indent=2, sort_keys=True))
            else:
                _print_plan(plan, as_json=False)
                print(f"Ledger platform: {ledger.get('platform') or 'never applied'}")
                print(f"Ledger targets: {', '.join(sorted(ledger.get('targets', {}))) or 'none'}")
            return 0

        if args.command == "apply":
            if not args.as_json or plan.conflicts:
                _print_plan(plan, as_json=args.as_json)
            if plan.conflicts:
                return EXIT_CONFLICT
            if plan.changes and not args.yes:
                if args.as_json:
                    raise WorkspaceError("use --yes for noninteractive JSON apply")
                try:
                    answer = input("Apply these changes? [y/N] ")
                except EOFError:
                    return EXIT_ERROR
                if answer.strip().lower() not in {"y", "yes"}:
                    print("Aborted.")
                    return EXIT_ERROR
            changed = plan.ledger_changed or plan.changes
            if changed or plan.pending:
                backup = apply_plan(plan)
                changed = plan.ledger_changed or plan.changes
            if args.as_json:
                _print_plan(plan, as_json=True, extra={"applied": bool(changed)})
            elif changed:
                message = "Applied successfully" if plan.changes else "Ownership ledger updated"
                print(f"{message}. Recoverable backups: {backup}")
            else:
                print("Nothing to apply: the workspace is already in sync.")
            return 0
    except VerificationConflict as exc:
        _print_plan(exc.plan, as_json=args.as_json)
        return EXIT_CONFLICT
    except (WorkspaceError, ApplyError, OSError, ValueError) as exc:
        if json_errors:
            error = {"schema_version": 1, "error": str(exc)}
            if isinstance(exc, DependencyError):
                error["diagnostics"] = {
                    "skill_dependencies": "blocked",
                    "client_loading": "unknown",
                }
            print(json.dumps(error, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_ERROR
