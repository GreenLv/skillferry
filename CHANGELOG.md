# Changelog

[简体中文](CHANGELOG.zh-CN.md)

Public releases are listed newest first. `0.1.0` is the latest published version.

## Unreleased

### Documentation

- Moved installation and the first `plan` → `apply` → `doctor` workflow to the beginning of both READMEs.
- Replaced product slogans and release-process narration with the exact assets skillferry moves, the assets it refuses to move, and its conflict, backup, and rollback behavior.
- Kept the real `skillferry export <destination>` command and linked detailed release evidence instead of repeating it in the README.

There is no runtime behavior change in this documentation update.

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
