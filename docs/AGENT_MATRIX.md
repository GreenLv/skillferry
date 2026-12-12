# Adapter capability matrix

[简体中文](zh-CN/AGENT_MATRIX.md) · [0.3.0 verification](acceptance/release-0.3.0.md)

Use the paths below to check a preview. Grades describe the format skillferry writes. Only a separate client observation can establish loading in a particular session.

| Target | Skill directory | Global rules | MCP over stdio |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `~/.codex/AGENTS.md` | `~/.codex/config.toml` under `mcp_servers` |
| Claude Code | `~/.claude/skills/` | `~/.claude/CLAUDE.md` | `~/.claude.json` under `mcpServers` |
| DeepSeek Harness (DSH) | `~/.agents/skills/` | `~/.dsh/AGENTS.md` | `~/.dsh/profiles/PROFILE/cordis.patch.yml` |
| Antigravity App and CLI | Shared or `~/.gemini/config/skills/` | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` under `mcpServers` |
| ZCode Agent | Shared or `~/.zcode/skills/` | `~/.zcode/AGENTS.md` | `~/.zcode/cli/config.json` under `mcp.servers` |

## When a second copy is necessary

The new clients are opt-in. Select `--target antigravity` or `--target zcode`. The following options go inside the existing `[skills]` table. Neither option selects a client.

| Mode | Result |
| --- | --- |
| `antigravity_mode = "auto"` or `zcode_mode = "auto"` (default) | Keep an existing private installation. Otherwise reuse a matching `~/.agents/skills/NAME/`, including one the same command will create. With no shared Skill, install a private copy. Different shared contents stop the plan. |
| `antigravity_mode = "copy"` or `zcode_mode = "copy"` | Install a private copy even when a shared one exists. Check for duplicate names. |
| `antigravity_mode = "reference"` | Register each eligible, unpinned Skill folder by absolute path in `~/.gemini/config/skills.json`. The client reads the entire folder directly. Changes after verification are immediately exposed. |

[Antigravity App 2.36.0 and CLI 1.5.16](https://antigravity.google/docs/changelog/) introduced user-level `~/.agents/skills/` discovery. Use `copy` on older clients. Same-name Skills under `~/.gemini` win over shared ones. The CLI also scans `~/.gemini/skills/` and `~/.gemini/antigravity-cli/skills/`. Check [discovery and precedence](https://antigravity.google/docs/customization-discovery/) for inherited manifests, exclusions, plugins and project-specific overrides. A project’s `.agents/skills/` is separate from the user directory.

[ZCode Agent](https://zcode.z.ai/en/docs/skill) can list both shared and private Skills with the same name. Check the source and enablement in the client. Other agents launched from ZCode may have their own discovery rules.

## Custom locations

- `--home` isolates the base path and ignores inherited client homes and the DSH profile. Explicit per-client flags still apply. Select a separate `SKILLFERRY_STATE_DIR` as well for a rehearsal.
- `--codex-home` or `CODEX_HOME` and `--dsh-home` or `DSH_HOME` change the respective client directories. Both clients still look for Skills under the shared base home. DSH uses `--dsh-profile`, then `DSH_PROFILE`, then `web`.
- Claude uses `--claude-home`, `CLAUDE_CONFIG_DIR` or the compatibility setting `CLAUDE_HOME`. A directory named `.claude` uses its sibling `.claude.json`. Other configuration roots contain their own `.claude.json`. The project file `.mcp.json` is outside scope. [Check old installations before upgrading](UPGRADE.md).

- `--antigravity-home` sets the configuration root itself, normally `~/.gemini/config`. `--zcode-home` sets the root that contains `skills/` and `cli/`. These flags change skillferry's destinations. They do not configure the clients to search other paths.

## Format support

| Asset or strategy | Codex | Claude Code | DSH | Antigravity | ZCode Agent |
| --- | --- | --- | --- | --- | --- |
| Skill folders with `SKILL.md` | `native` | `native` | `native` | `native`, `translated` for references | `native` |
| Instruction blocks with `marker` | `native` | `translated` | `native` | `native` | `native` |
| Instruction file reference with `include` | `translated` | `translated` | `degraded` | `degraded` | `degraded` |
| Whole-file instructions with `copy` | `degraded` | `degraded` | `degraded` | `degraded` | `degraded` |
| MCP over stdio | `native` without secret references, otherwise `translated` | `translated` | `translated` | `translated` | `translated` |
| MCP over HTTP or SSE, extensions | `manual` | `manual` | `manual` | `manual` | `manual` |

Markers keep text outside managed blocks. Claude receives plain Markdown with ownership comments. `include` writes an `@path` reference whose interpretation depends on the client. DSH import behavior is unverified. `copy` can replace an entire file. Check its contents before confirming a takeover.

Codex preserves unrelated TOML fields and comments. Claude preserves unrelated keys and normalizes JSON formatting. DSH owns a single marked block of `dsh-mcp-client` insertions per profile. One workspace cannot overwrite another workspace's block.

For [Antigravity](https://antigravity.google/docs/rules/) and [ZCode](https://zcode.z.ai/en/docs/agents), `include` embeds the current text in `AGENTS.md`. Apply again after editing the source. Both JSON adapters manage `command`, `args` and `env` by service name. They preserve unrelated keys and disabled states and normalize formatting. See [Antigravity MCP](https://antigravity.google/docs/mcp/) and [ZCode MCP](https://zcode.z.ai/en/docs/mcp-services).

ZCode may fall back to `~/.agents/mcp.json` (`mcpServers`) when the native user list is empty. Creating the first native server or removing the last can change the whole active list. A populated fallback blocks either transition. Keep service names distinct across project and user scopes.

## How to check a claim

[Adapter contract tests](../tests/test_adapter_contracts.py) compare independently specified paths, grades, protected entries, repeat writes, conflicts and recovery. [Scope tests](../tests/test_scope.py) distinguish file matching from a caller's loading report. The [Claude Skills](https://code.claude.com/docs/en/skills) and [MCP](https://code.claude.com/docs/en/mcp) guides describe client-side scope.

To check a synthetic declaration, inspect `codex mcp get NAME --json`, `claude mcp get NAME` or `dsh --profile PROFILE --dump-config` in an isolated home. Verify the expected command and arguments privately. A successful lookup establishes configuration discovery only. Server start, model invocation and an active session's Skill selection require separate tests.


For [the new clients](../tests/test_new_targets.py), `doctor --json` reports the `agy` or `zcode` command separately from desktop installation hints. Check Antigravity's `/skills` and `agy mcp list`, or ZCode Agent's Skill list, in an isolated session. Check which folder supplied each Skill. A listing does not establish model invocation.
