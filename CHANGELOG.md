# Changelog

[简体中文](CHANGELOG.zh-CN.md)

## 0.3.0 - 2026-12-12

Add support for Antigravity (App and CLI) and the built-in ZCode Agent. Existing commands still default to Codex, Claude Code and DeepSeek Harness. [Upgrade and restore](docs/UPGRADE_0.3.0.md) explains how to try an additional client without changing the default.

### Select clients and share Skills

- Repeat `--target` or set `sync_targets` in the base manifest. Keep per-Skill filters and dependency checks separate. New workspaces allow all five clients as eligible targets. Existing filters stay in effect.
- Reuse matching user-level Skills without copying them or acquiring ownership. Prefer an existing private installation. Report differing shared files and possible shadowing. Provide explicit copy mode and optional live Antigravity references.
- Check a referenced folder for excluded files and changes before writing. Back up and restore manifest entries and private files together. Reject overlapping roots, unsafe links and ambiguous ownership. Omit client runtime folders from exports.

### Rules, servers and diagnostics

- Merge marked instructions in both new clients. Inline imported text when a client cannot interpret the reference reliably.
- Merge stdio servers by name without changing unrelated settings or disabled states. Block changes that would switch ZCode's fallback server list. Reject duplicate JSON keys and incompatible transports.
- Report client commands, desktop detection, file checks and observed loading separately. Add five-client package exercises and keep default-scope and upgrade tests.

## 0.2.0 - 2026-12-12

Update one Skill and its dependencies at a time. Existing workspaces still use schema 1. Read the [upgrade and rollback guide](docs/UPGRADE.md) first, especially if you have older Claude settings.

### Selective sync

- Choose targets, declare dependencies, pause and resume each Skill in the workspace. Repeat `--skill` to limit work to selected names and their dependencies.
- Pair the output of `skillferry digest NAME` with the reviewed version. Conflicting dependencies or mismatched pins stop planning.

### Data protection and compatibility

- Track ownership by workspace and destination. Preserve shared files still in use, edited rule blocks and services belonging to other workspaces. Report incomplete recovery by path.
- Respect custom manifest paths and unrelated Codex fields. Use the same Claude user settings location for import and apply. Add and remove DSH services within an existing block.
- Exclude referenced secret files across configuration layers and omit private overlays during export. Report import items that need review and missing dependencies. Verify secrets before writing and stop on conflicts.

### Diagnosis and distribution

- Automation gets a single JSON document. Diagnostics distinguish files, dependencies, and external load observations. `doctor --strict` flags pending secret comparisons.
- Installation checks and publication use the same wheel and source distribution. See the [release notes](docs/releases/0.2.0.md) and [acceptance record](docs/acceptance/release-0.2.0.md).

## 0.1.0 - 2026-08-20

The first public release lets one workspace describe Skills, global instructions, and non-secret MCP templates, preview how they will map to Codex, Claude Code, and DeepSeek Harness, and apply the reviewed result without silently overwriting local changes.

### Added

- `skillferry init` creates a workspace; `import` brings in supported Codex or Claude Code assets; `plan` previews each target; `apply` writes the reviewed result; and `doctor` reports drift or conflicts.
- Every asset receives a portability grade: `native` means the target can load it directly, `translated` means skillferry converts it, `degraded` names a known limitation, `manual` prints a user action, and `unsupported` refuses to pretend the asset can move.
- Secret values remain local references. Public export scans copied files for credential-shaped content and refuses unsafe output instead of expanding those references.
- A hash-based ownership record distinguishes files previously written by skillferry from unrelated local files. Before changing an owned file, `apply` creates a recoverable backup; conflicts require an explicit resolution.
- Target adapters cover Codex, Claude Code, and DeepSeek Harness, with a starter workspace and migration from `codex-profile-sync`.

### Technical details

- Workspace format version 1 describes Skills, instruction rendering, MCP servers, extensions, overlays, and protected paths in `workspace.toml`.
- The runtime rejects literal secrets, path traversal, unsafe links and Windows reparse points, unauditable binaries, and attempts to manage protected runtime state.
- Packaging pins `hatchling<1.32` so the release artifacts retain metadata accepted by the strict publishing checks.

### Validation and release

- The release gate passed 81 tests with 3 platform-conditioned skips, Ruff, public-tree and seed-Skill checks, starter-workspace validation, package builds, and strict package metadata checks.
- Native macOS and Windows acceptance passed within their recorded platform limits. GitHub Release `v0.1.0` and PyPI `skillferry==0.1.0` are public; the exact commit, artifacts, checks, and limitations are in [the release acceptance record](docs/acceptance/release-0.1.0.md).
