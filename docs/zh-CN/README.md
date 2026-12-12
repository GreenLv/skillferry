# 文档索引（中文）

请先阅读根目录的双语 README（[中文](../../README.zh-CN.md) / [English](../../README.md)）。本索引按角色连接操作、安全、迁移、贡献、发布与验收文档。

## 按角色阅读

| 你的身份 | 阅读顺序 |
| --- | --- |
| 评估是否采用 skillferry 的新用户 | [README.zh-CN.md](../../README.zh-CN.md) → [可移植性契约](PORTABILITY_CONTRACT.md) → [与现有工具对比](COMPARISON.md) |
| 安全评审 / 谨慎用户 | [安全威胁模型](THREAT_MODEL.md) → [SECURITY.zh-CN.md](../../SECURITY.zh-CN.md) → 英文验收记录 |
| 贡献者 / 适配器作者 | [CONTRIBUTING.zh-CN.md](../../CONTRIBUTING.zh-CN.md) → [适配器能力矩阵](AGENT_MATRIX.md) |
| 开发者 / 测试人员 | [开发计划](PLAN_0.3.0.md) → 查找 0.3.0 任务、依赖和验收条件 |

## 文档清单

| 文档 | 内容 |
| --- | --- |
| [PORTABILITY_CONTRACT.md](PORTABILITY_CONTRACT.md) 可移植性契约 | 五个等级的含义、配置合并顺序、所有权与冲突规则、秘密处理、退出码 |
| [THREAT_MODEL.md](THREAT_MODEL.md) 安全威胁模型 | 私有数据、导出检查、权限与恢复边界 |
| [AGENT_MATRIX.md](AGENT_MATRIX.md) 适配器能力矩阵 | 各目标的资产落点（加载路径），以及每个等级背后的证据 |
| [COMPARISON.md](COMPARISON.md) 与现有工具对比 | 实测的生态对比；对竞品哪些能写、哪些不能写 |
| [从 0.2.0 升级](UPGRADE_0.3.0.md) | 选择新客户端和恢复旧版 |
| [0.3.0 发布说明](../releases/0.3.0.md) | 复用共享 Skill 和支持两个新客户端 |
| [0.3.0 验收记录](../acceptance/release-0.3.0.md) | 安装包、客户端和恢复检查 |
| [0.2.0 计划](DEVELOPMENT_PLAN.md) | 上一版的开发与验收条件 |
| [从 0.1.0 升级](UPGRADE.md) | 核对旧配置并还原账本 |
| [旧格式迁移](MIGRATION.md) | 从配置包生成工作区草稿 |
| [0.2.0 发布说明](../releases/0.2.0.md) | 功能变化和升级注意事项 |
| [0.2.0 验收记录](../acceptance/release-0.2.0.md) | 按任务核对测试依据、安装包与平台范围 |
| [0.1.0 历史记录](../acceptance/release-0.1.0.md) | 查阅上一个版本的发布与验证结果 |

验收记录以英文维护。另见[英文文档](../README.md)和[更新日志](../../CHANGELOG.zh-CN.md)。
