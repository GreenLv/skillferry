# 适配器能力矩阵

[English](../AGENT_MATRIX.md) · [0.3.0 验收](../acceptance/release-0.3.0.md)

用下表核对预览中的目标位置。等级说明 skillferry 写入的格式。要确认某次会话是否加载了内容，需要另外观察客户端。

| 客户端 | Skill 目录 | 全局规则 | 通过标准输入输出通信的 MCP 服务 |
| --- | --- | --- | --- |
| Codex | `~/.agents/skills/` | `~/.codex/AGENTS.md` | `~/.codex/config.toml` 的 `mcp_servers` |
| Claude Code | `~/.claude/skills/` | `~/.claude/CLAUDE.md` | `~/.claude.json` 的 `mcpServers` |
| DeepSeek Harness（DSH） | `~/.agents/skills/` | `~/.dsh/AGENTS.md` | `~/.dsh/profiles/PROFILE/cordis.patch.yml` |
| Antigravity 桌面版及 CLI | 共享目录或 `~/.gemini/config/skills/` | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` 的 `mcpServers` |
| ZCode Agent | 共享目录或 `~/.zcode/skills/` | `~/.zcode/AGENTS.md` | `~/.zcode/cli/config.json` 的 `mcp.servers` |

## 什么时候需要再复制一份

使用 `--target antigravity` 或 `--target zcode` 选择新客户端。下面的选项写入已有的 `[skills]` 配置段，只决定如何处理 Skill，不会自动选中客户端。

| 模式 | 结果 |
| --- | --- |
| `antigravity_mode = "auto"` 或 `zcode_mode = "auto"`（默认） | 沿用已有的专属副本。没有专属副本时，复用 `~/.agents/skills/NAME/` 下内容一致的 Skill，包括同一条命令将要创建的共享副本。没有共享 Skill 才新建专属副本。共享内容不同会报告冲突。 |
| `antigravity_mode = "copy"` 或 `zcode_mode = "copy"` | 即使已有共享版本，也会安装专属副本。注意核对同名 Skill。 |
| `antigravity_mode = "reference"` | 在 `~/.gemini/config/skills.json` 中逐个登记符合条件、未锁定版本的 Skill 目录绝对路径。客户端能读取整个目录，核验后的改动也会直接生效。 |

[Antigravity 桌面版 2.36.0 和 CLI 1.5.16](https://antigravity.google/docs/changelog/) 开始支持用户级 `~/.agents/skills/`。旧版可使用 `copy`。同名时，`~/.gemini` 里的 Skill 优先于共享版本。CLI 还会扫描 `~/.gemini/skills/` 和 `~/.gemini/antigravity-cli/skills/`。继承的清单、排除项、插件及项目设置也会影响最终结果，详见[发现方式和优先级](https://antigravity.google/docs/customization-discovery/)。项目内的 `.agents/skills/` 与用户级共享目录是两个位置。

[ZCode Agent](https://zcode.z.ai/cn/docs/skill) 可能同时列出共享目录和专属目录里的同名 Skill。请在客户端核对来源和启用状态。从 ZCode 启动的其他智能体可能使用自己的发现规则。

## 自定义位置

- `--home` 指定独立的基础目录，忽略环境中已有的客户端目录和 DSH 配置档。显式指定的客户端参数仍有效。演练时也请单独设置 `SKILLFERRY_STATE_DIR`。
- `--codex-home` 或 `CODEX_HOME`、`--dsh-home` 或 `DSH_HOME` 分别修改对应的客户端目录。两者仍从基础目录下的共享位置发现 Skill。DSH 按 `--dsh-profile`、`DSH_PROFILE`、`web` 的顺序选择配置档。
- Claude 按 `--claude-home`、`CLAUDE_CONFIG_DIR`、兼容设置 `CLAUDE_HOME` 的顺序选择目录。目录名为 `.claude` 时，用户文件 `.claude.json` 与目录同级。其他自定义配置目录使用目录内的 `.claude.json`。项目文件 `.mcp.json` 不在管理范围内。升级前请[检查旧配置](UPGRADE.md)。

- `--antigravity-home` 指定配置目录本身，默认为 `~/.gemini/config`。`--zcode-home` 指定包含 `skills/` 和 `cli/` 的目录。两个参数只改变 skillferry 的目标位置，客户端仍按自己的配置查找文件。

## 支持的格式

| 资产或策略 | Codex | Claude Code | DSH | Antigravity | ZCode Agent |
| --- | --- | --- | --- | --- | --- |
| 含 `SKILL.md` 的目录 | 原生 | 原生 | 原生 | 原生，实时引用时转换 | 原生 |
| `marker` 指令块 | 原生 | 转换 | 原生 | 原生 | 原生 |
| `include` 指令文件引用 | 转换 | 转换 | 有限制 | 有限制 | 有限制 |
| `copy` 整份指令文件 | 有限制 | 有限制 | 有限制 | 有限制 | 有限制 |
| 标准输入输出 MCP 服务 | 无秘密引用时原生，否则转换 | 转换 | 转换 | 转换 | 转换 |
| HTTP 或 SSE 服务、扩展 | 手动 | 手动 | 手动 | 手动 | 手动 |

标记模式保留受管块外的文字。Claude 收到的是带归属注释的 Markdown。`include` 写入 `@路径` 引用，具体解释取决于客户端。DSH 的导入行为尚未验证。`copy` 可能替换整个文件，确认接管前要检查文件内容。

Codex 保留无关 TOML 字段和注释。Claude 保留无关键值，重新格式化 JSON。DSH 在每个配置档的一个受管块中加入 `dsh-mcp-client` 条目。一个工作区无法直接覆盖另一工作区管理的块。

对 [Antigravity](https://antigravity.google/docs/rules/) 和 [ZCode](https://zcode.z.ai/cn/docs/agents)，`include` 会把当前指令正文写入 `AGENTS.md`。修改源码后需要再次应用。两种 JSON 配置都按服务名管理 `command`、`args` 和 `env`，保留其他字段及禁用状态，并统一格式。参见 [Antigravity MCP](https://antigravity.google/docs/mcp/) 和 [ZCode MCP](https://zcode.z.ai/cn/docs/mcp-services)。

ZCode 的专属用户服务列表为空时，可能改用 `~/.agents/mcp.json` 中的 `mcpServers`。新增首个或移除最后一个专属服务，可能导致整个生效列表切换。如果备用列表中已有服务，工具会阻止这两种变更。建议项目级和用户级服务使用不同名称。

## 怎样核验

[适配器契约测试](../../tests/test_adapter_contracts.py)按独立指定的路径检查等级、受保护条目、重复写入、冲突和恢复。[范围测试](../../tests/test_scope.py)将文件一致与调用方提供的加载记录分开核对。Claude 官方的 [Skill 指南](https://code.claude.com/docs/en/skills)和 [MCP 指南](https://code.claude.com/docs/en/mcp)解释了不同配置的作用范围。

在隔离目录中使用合成服务，分别运行 `codex mcp get NAME --json`、`claude mcp get NAME` 或 `dsh --profile PROFILE --dump-config`，私下核对命令及参数。这一步只能确认配置能被识别。服务是否启动、模型是否调用，以及活动会话是否选择了某个 Skill，需要分别验证。


[新客户端测试](../../tests/test_new_targets.py)覆盖共享、专属副本和实时引用。`doctor --json` 会分别报告 `agy` 或 `zcode` 命令是否可用，以及是否发现桌面应用。请在隔离会话中查看 Antigravity 的 `/skills`、`agy mcp list` 或 ZCode Agent 的 Skill 列表，并核对每个 Skill 的来源目录。列表无法证明模型实际调用了它。
