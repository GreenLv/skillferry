# skillferry

[![CI](https://github.com/GreenLv/skillferry/actions/workflows/ci.yml/badge.svg)](https://github.com/GreenLv/skillferry/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/GreenLv/skillferry)](https://github.com/GreenLv/skillferry/releases)
[![PyPI](https://img.shields.io/pypi/v/skillferry)](https://pypi.org/project/skillferry/)
[![License](https://img.shields.io/github/license/GreenLv/skillferry)](https://github.com/GreenLv/skillferry/blob/main/LICENSE)

[简体中文](https://github.com/GreenLv/skillferry/blob/main/README.zh-CN.md) · [Upgrade from 0.2.0](https://github.com/GreenLv/skillferry/blob/main/docs/UPGRADE_0.3.0.md) · [Changelog](https://github.com/GreenLv/skillferry/blob/main/CHANGELOG.md)

Preview and sync Skills, global instructions and Model Context Protocol (MCP) server templates from one workspace to Codex, Claude Code, DeepSeek Harness (DSH), Antigravity or ZCode Agent. In 0.3.0, Antigravity and ZCode can reuse a matching Skill from the shared directory without a second copy.

## Try one Skill

Use Python 3.11 or later. This example creates a small workspace and installs a writing checklist for Codex. skillferry writes it to `~/.agents/skills/`. DSH, recent Antigravity versions and ZCode can see this directory even when you select only Codex.

```sh
pipx install skillferry==0.3.0
skillferry --version
skillferry init my-workspace
cd my-workspace
mkdir skills/check-draft
```

Create `skills/check-draft/SKILL.md` with the following contents.

```markdown
---
name: check-draft
description: Check a draft for missing citations.
version: 1.0.0
---
List claims that need a source. Leave the draft unchanged.
```

```sh
skillferry plan --target codex --skill check-draft
skillferry apply --target codex --skill check-draft
skillferry doctor --target codex --skill check-draft
```

The first preview should propose creating the file. Review the destination and confirm `apply`. A second preview should have no changes. `doctor` checks files and reports available commands. A running client can take longer to load a Skill. Without separate evidence, loading is `unknown`.

For a complete example, use the [starter workspace](https://github.com/GreenLv/skillferry/tree/main/examples/starter-workspace). The two [Agent Skills](https://github.com/GreenLv/skillferry/tree/main/skills) installed by `npx skills add GreenLv/skillferry` provide setup and release guidance. Install the Python CLI separately.

## Choose what to sync

Use the same selection for `plan`, `apply` and `doctor`. Add `--target` once per client and `--skill` once per Skill. Each selected Skill brings its dependencies. Without `--skill` the command covers all eligible Skills, global rules, MCP servers and extension instructions.

After the example above, check whether the two new clients can reuse the Codex copy.

```sh
skillferry plan --target antigravity --target zcode --skill check-draft
```

On a clean setup, expect `shared` and no changes. [Antigravity App 2.36.0 and CLI 1.5.16](https://antigravity.google/docs/changelog/) added user-level discovery. A same-name Skill under `~/.gemini` takes priority. [ZCode Agent](https://zcode.z.ai/en/docs/skill) can list both versions. Check which one the client uses.

- **Choose clients.** Explicit `--target` options replace the workspace selection. Otherwise, skillferry uses `sync_targets` from the top of `workspace.toml`. The default remains Codex, Claude Code and DSH. To include both new clients by default, add this line above the first table.

```toml
sync_targets = ["codex", "claude", "dsh", "antigravity", "zcode"]
```

- **Choose eligible Skills.** Older workspaces may still restrict a Skill to three clients. Review its route, header and `skills.default_targets`, in that order. The following example lets all five clients use one Skill. A route alone never adds a client to a command.

```toml
[skills.routes.check-draft]
targets = ["codex", "claude", "dsh", "antigravity", "zcode"]
paused = false
```

In `auto` mode, Antigravity and ZCode keep existing private copies. On a new installation, a missing shared Skill leads to a private copy. A different shared version triggers a conflict. For older clients use `antigravity_mode = "copy"` under `[skills]`. [See all modes](https://github.com/GreenLv/skillferry/blob/main/docs/AGENT_MATRIX.md), including live Antigravity references that expose later edits immediately.

Add `requires = ["citation-tools"]` only if the workspace contains that Skill. Set `paused = true` to withdraw managed copies while retaining the source. A dependent Skill must release it first. To pin an exact revision, run `skillferry digest check-draft` and record both `version` and `sha256` in the route. The [portability contract](https://github.com/GreenLv/skillferry/blob/main/docs/PORTABILITY_CONTRACT.md) covers precedence, dependency checks, pins, and conflict decisions.

## Start from existing settings

```sh
skillferry import --from codex --output draft-workspace
skillferry plan --workspace draft-workspace
skillferry export shareable-copy --workspace draft-workspace
```

Use `--from claude` for Claude Code. Check the import report for skipped files, dependencies, environment settings, and instructions that should stay specific to one client. Export inspects the files it copies and excludes private overlays and referenced secret files. Review the resulting text and filenames before sharing. Scanners cannot recognize every private fact.

## Review changes and recover

- `plan` shows destinations, proposed actions, portability grades and conflicts without writing. Review the actual Skill code and MCP commands before trusting a workspace.
- `apply` rechecks the inputs and stops on conflicts. It keeps a private ownership record and recoverable backups. A failed write triggers rollback. If a file changed again, inspect the reported path and backup before continuing.
- `doctor` returns `0` for no known changes, `1` for an error, `2` for pending changes, and `3` for conflicts. `doctor --strict` also returns `1` for pending secret verification unless there is a known conflict.
- Use `secret:env/NAME` or `secret:file/PATH` in an MCP environment. Only `apply` resolves the values. The client configuration and raw backups can contain them. Keep both private.
- `plan`, `apply --yes`, `doctor`, and `status` support `--json`. Treat reports as private because they describe the workspace and its destinations.

## Supported files

| Asset | Codex | Claude Code | DSH | Antigravity | ZCode Agent |
| --- | --- | --- | --- | --- | --- |
| Skills | `native` | `native` | `native` | `native` or `translated` for references | `native` |
| Global rules with markers | `native` | `translated` | `native` | `native` | `native` |
| MCP over stdio | `native` or `translated` with secrets | `translated` | `translated` | `translated` | `translated` |
| HTTP/SSE servers and extensions | `manual` | `manual` | `manual` | `manual` | `manual` |

A grade describes the format and any conversion or limitation. The [adapter matrix](https://github.com/GreenLv/skillferry/blob/main/docs/AGENT_MATRIX.md) lists exact paths and the evidence behind each grade. Accounts, sessions, memories, caches, and plugin installation stay outside the sync.

## Further reading

[Documentation](https://github.com/GreenLv/skillferry/tree/main/docs) · [Threat model](https://github.com/GreenLv/skillferry/blob/main/docs/THREAT_MODEL.md) · [Distribution](https://github.com/GreenLv/skillferry/blob/main/docs/distribution.md) · [Contributing](https://github.com/GreenLv/skillferry/blob/main/CONTRIBUTING.md) · [Apache 2.0 license](https://github.com/GreenLv/skillferry/blob/main/LICENSE)
