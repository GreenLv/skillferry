# 更新日志

[English](CHANGELOG.md)

这里按时间倒序记录公开版本。`0.1.0` 是当前最新版本。

## 未发布

### 文档

- 把安装和第一条 `plan` → `apply` → `doctor` 使用路径移到中英文 README 开头。
- 删除产品口号和发布过程叙述，直接说明 skillferry 会搬运哪些资产、拒绝搬运哪些内容，以及如何处理冲突、备份和回滚。
- 保留真实的 `skillferry export <目标目录>` 命令，并链接详细发布证据，不再在 README 重复验收过程。

本次文档更新没有改变运行时行为。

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
