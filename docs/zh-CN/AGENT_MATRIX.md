# 适配器能力矩阵

[English](../AGENT_MATRIX.md) · [0.2.0 验收](../acceptance/release-0.2.0.md)

用下表核对预览中的目标位置。等级说明 skillferry 写入的格式。要确认某次会话是否加载了内容，需要另外观察客户端。

| 客户端 | Skill 目录 | 全局规则 | 通过标准输入输出通信的 MCP 服务 |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `~/.codex/AGENTS.md` | `~/.codex/config.toml` 的 `mcp_servers` |
| Claude Code | `~/.claude/skills/` | `~/.claude/CLAUDE.md` | `~/.claude.json` 的 `mcpServers` |
| DeepSeek Harness（DSH） | `~/.agents/skills/` | `~/.dsh/AGENTS.md` | `~/.dsh/profiles/PROFILE/cordis.patch.yml` |

## 自定义位置

- `--home` 指定独立的基础目录，忽略环境中已有的客户端目录和 DSH 配置档。显式指定的客户端参数仍有效。演练时也请单独设置 `SKILLFERRY_STATE_DIR`。
- `--codex-home` 或 `CODEX_HOME`、`--dsh-home` 或 `DSH_HOME` 分别修改对应的客户端目录。两者仍从基础目录下的共享位置发现 Skill。DSH 按 `--dsh-profile`、`DSH_PROFILE`、`web` 的顺序选择配置档。
- Claude 按 `--claude-home`、`CLAUDE_CONFIG_DIR`、兼容设置 `CLAUDE_HOME` 的顺序选择目录。目录名为 `.claude` 时，用户文件 `.claude.json` 与目录同级。其他自定义配置目录使用目录内的 `.claude.json`。项目文件 `.mcp.json` 不在管理范围内。升级前请[检查旧配置](UPGRADE.md)。

## 支持的格式

| 资产或策略 | Codex | Claude Code | DSH |
| --- | --- | --- | --- |
| 含 `SKILL.md` 的目录 | 原生 | 原生 | 原生 |
| `marker` 指令块 | 原生 | 转换 | 原生 |
| `include` 指令文件引用 | 转换 | 转换 | 有限制 |
| `copy` 整份指令文件 | 有限制 | 有限制 | 有限制 |
| 标准输入输出 MCP 服务 | 无秘密引用时原生，否则转换 | 转换 | 转换 |
| HTTP 或 SSE 服务、扩展 | 手动 | 手动 | 手动 |

标记模式保留受管块外的文字。Claude 收到的是带归属注释的 Markdown。`include` 写入 `@路径` 引用，具体解释取决于客户端。DSH 的导入行为尚未验证。`copy` 可能替换整个文件，确认接管前要检查文件内容。

Codex 保留无关 TOML 字段和注释。Claude 保留无关键值，重新格式化 JSON。DSH 在每个配置档的一个受管块中加入 `dsh-mcp-client` 条目。一个工作区无法直接覆盖另一工作区管理的块。

## 怎样核验

[适配器契约测试](../../tests/test_adapter_contracts.py)按独立指定的路径检查等级、受保护条目、重复写入、冲突和恢复。[范围测试](../../tests/test_scope.py)将文件一致与调用方提供的加载记录分开核对。Claude 官方的 [Skill 指南](https://code.claude.com/docs/en/skills)和 [MCP 指南](https://code.claude.com/docs/en/mcp)解释了不同配置的作用范围。

在隔离目录中使用合成服务，分别运行 `codex mcp get NAME --json`、`claude mcp get NAME` 或 `dsh --profile PROFILE --dump-config`，私下核对命令及参数。这一步只能确认配置能被识别。服务是否启动、模型是否调用，以及活动会话是否选择了某个 Skill，需要分别验证。
