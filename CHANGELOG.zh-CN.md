# 更新日志

[English](CHANGELOG.md)

## 0.2.0 - 2026-12-12

现在可以只更新一个 Skill 和它的依赖。已有工作区仍使用格式版本 1。升级前请阅读[升级与回退指南](docs/zh-CN/UPGRADE.md)，尤其要检查旧版 Claude 配置。

### 按需同步

- 在工作区为每个 Skill 选择目标、声明依赖、暂停和恢复。可重复指定 `--skill`，只处理选定项及其依赖。
- 用 `skillferry digest NAME` 计算文件摘要，配合版本号锁定已确认的内容。依赖冲突或版本不匹配时停止规划。

### 数据保护与兼容性

- 按工作区和实际路径登记所有权，保护仍被其他目标使用的共享文件、手改规则块和其他工作区管理的服务。恢复失败时列出未恢复项。
- 保留自定义清单路径和 Codex 的非受管字段。统一 Claude 用户配置的导入和写入位置。DSH 支持在现有受管块中独立增删服务。
- 导出排除各层配置引用的秘密文件和私有覆盖项。导入报告列出需核查的内容及缺失依赖。应用前核验秘密值，冲突时先停止。

### 诊断和分发

- 自动化调用获得单个 JSON 文档。诊断区分文件、依赖和外部加载证据。`doctor --strict` 可识别待核验的秘密值。
- 安装验收与发布共用同一组 wheel 和源码包。详见[发布说明](docs/releases/0.2.0.md)和[验收记录](docs/acceptance/release-0.2.0.md)。

## 0.1.0 - 2026-08-20

首个公开版本允许用户在一份 workspace 中描述 Skills、全局指令和不含秘密值的 MCP 模板，预览它们将如何映射到 Codex、Claude Code 和 DeepSeek Harness，再应用已经审阅的结果；已有本地修改不会被静默覆盖。

### 新增

- `skillferry init` 创建 workspace，`import` 导入受支持的 Codex 或 Claude Code 资产，`plan` 预览各目标变化，`apply` 写入审阅后的结果，`doctor` 报告漂移或冲突。
- 每项资产都有明确的可移植性等级：`native` 表示目标可以直接加载，`translated` 表示需要转换，`degraded` 会说明已知损失，`manual` 给出用户操作，`unsupported` 则明确拒绝假装兼容。
- Secret 值只作为本地引用存在。公开导出会扫描凭据形态内容，发现风险时拒绝生成结果，不会展开这些引用。
- 基于哈希的所有权记录会区分 skillferry 以前写入的文件与无关本地文件。`apply` 修改受管文件前会创建可恢复备份，遇到冲突时要求用户明确选择处理方式。
- 提供 Codex、Claude Code 和 DeepSeek Harness 适配器、可运行的 starter workspace，以及从 `codex-profile-sync` 迁移的入口。

### 技术说明

- Workspace 格式版本 1 使用 `workspace.toml` 描述 Skills、指令渲染、MCP server、扩展、overlay 和受保护路径。
- 运行时会拒绝明文 Secret、路径穿越、不安全链接和 Windows reparse point、不可审计二进制，以及管理受保护运行时状态的声明。
- 打包固定 `hatchling<1.32`，使发布产物的元数据继续通过严格发布检查。

### 验证与发布

- 发布门禁通过 81 项测试、3 项平台条件跳过、Ruff、公共树与种子 Skill 检查、starter workspace 校验、发行包构建和严格包元数据检查。
- macOS 和 Windows 原生验收在各自记录的平台边界内通过。GitHub Release `v0.1.0` 与 PyPI `skillferry==0.1.0` 已公开；精确提交、产物、检查和限制见[发布验收记录](docs/acceptance/release-0.1.0.md)。
