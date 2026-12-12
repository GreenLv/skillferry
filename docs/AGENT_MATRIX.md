# Adapter capability matrix

[简体中文](zh-CN/AGENT_MATRIX.md) · [0.2.0 verification](acceptance/release-0.2.0.md)

Use the paths below to check a preview. Grades describe the format skillferry writes. Only a separate client observation can establish loading in a particular session.

| Target | Skill directory | Global rules | MCP over stdio |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `~/.codex/AGENTS.md` | `~/.codex/config.toml` under `mcp_servers` |
| Claude Code | `~/.claude/skills/` | `~/.claude/CLAUDE.md` | `~/.claude.json` under `mcpServers` |
| DeepSeek Harness (DSH) | `~/.agents/skills/` | `~/.dsh/AGENTS.md` | `~/.dsh/profiles/PROFILE/cordis.patch.yml` |

## Custom locations

- `--home` isolates the base path and ignores inherited client homes and the DSH profile. Explicit per-client flags still apply. Select a separate `SKILLFERRY_STATE_DIR` as well for a rehearsal.
- `--codex-home` or `CODEX_HOME` and `--dsh-home` or `DSH_HOME` change the respective client directories. Both clients still look for Skills under the shared base home. DSH uses `--dsh-profile`, then `DSH_PROFILE`, then `web`.
- Claude uses `--claude-home`, `CLAUDE_CONFIG_DIR` or the compatibility setting `CLAUDE_HOME`. A directory named `.claude` uses its sibling `.claude.json`. Other configuration roots contain their own `.claude.json`. The project file `.mcp.json` is outside scope. [Check old installations before upgrading](UPGRADE.md).

## Format support

| Asset or strategy | Codex | Claude Code | DSH |
| --- | --- | --- | --- |
| Skill folders with `SKILL.md` | `native` | `native` | `native` |
| Instruction blocks with `marker` | `native` | `translated` | `native` |
| Instruction file reference with `include` | `translated` | `translated` | `degraded` |
| Whole-file instructions with `copy` | `degraded` | `degraded` | `degraded` |
| MCP over stdio | `native` without secret references, otherwise `translated` | `translated` | `translated` |
| MCP over HTTP or SSE, extensions | `manual` | `manual` | `manual` |

Markers keep text outside managed blocks. Claude receives plain Markdown with ownership comments. `include` writes an `@path` reference whose interpretation depends on the client. DSH import behavior is unverified. `copy` can replace an entire file. Check its contents before confirming a takeover.

Codex preserves unrelated TOML fields and comments. Claude preserves unrelated keys and normalizes JSON formatting. DSH owns a single marked block of `dsh-mcp-client` insertions per profile. One workspace cannot overwrite another workspace's block.

## How to check a claim

[Adapter contract tests](../tests/test_adapter_contracts.py) compare independently specified paths, grades, protected entries, repeat writes, conflicts and recovery. [Scope tests](../tests/test_scope.py) distinguish file matching from a caller's loading report. The [Claude Skills](https://code.claude.com/docs/en/skills) and [MCP](https://code.claude.com/docs/en/mcp) guides describe client-side scope.

To check a synthetic declaration, inspect `codex mcp get NAME --json`, `claude mcp get NAME` or `dsh --profile PROFILE --dump-config` in an isolated home. Verify the expected command and arguments privately. A successful lookup establishes configuration discovery only. Server start, model invocation and an active session's Skill selection require separate tests.
