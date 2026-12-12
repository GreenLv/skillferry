# skillferry

[![CI](https://github.com/GreenLv/skillferry/actions/workflows/ci.yml/badge.svg)](https://github.com/GreenLv/skillferry/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/GreenLv/skillferry)](https://github.com/GreenLv/skillferry/releases)
[![PyPI](https://img.shields.io/pypi/v/skillferry)](https://pypi.org/project/skillferry/)
[![License](https://img.shields.io/github/license/GreenLv/skillferry)](LICENSE)

[English](README.md) · [从 0.1.0 升级](docs/zh-CN/UPGRADE.md) · [更新日志](CHANGELOG.zh-CN.md)

在一个工作区维护 Codex、Claude Code 和 DeepSeek Harness（DSH）的 Skill、全局指令和模型上下文协议（MCP）服务模板。0.2.0 支持单独预览并更新一个 Skill 及其依赖，其他 Skill、规则和服务保持不变。

## 先试用一个 Skill

需要 Python 3.11 或更高版本。下面以给 Codex 安装一个写作检查工具为例。Codex 与 DSH 共用 Skill 目录，所以 DSH 也可能发现它。

```sh
pipx install skillferry==0.2.0
skillferry --version
skillferry init my-workspace
cd my-workspace
mkdir skills/check-draft
```

创建 `skills/check-draft/SKILL.md`，写入以下内容。

```markdown
---
name: check-draft
description: 检查草稿中缺少引用的陈述。
version: 1.0.0
---
列出需要补充来源的陈述。保留原稿，不直接改写。
```

```sh
skillferry plan --target codex --skill check-draft
skillferry apply --target codex --skill check-draft
skillferry doctor --target codex --skill check-draft
```

首次预览应列出要创建的文件。核对路径后确认应用，再次预览时应没有变更。`doctor` 检查文件并报告命令是否可用。客户端可能需要稍后才加载 Skill，缺少独立加载证据时会显示 `unknown`。

[示例工作区](examples/starter-workspace)提供了更完整的配置。`npx skills add GreenLv/skillferry` 可安装两个提供设置和发版指引的 [Agent Skills](skills/)，Python 命令行工具需要单独安装。

## 选择同步范围

省略 `--skill` 时会同时处理全局规则、MCP 服务及扩展安装说明。省略 `--target` 时会检查三个客户端。两个选项都可以重复指定。长期有效的选择可写入 `workspace.toml`。

```toml
[skills.routes.check-draft]
targets = ["codex", "claude"]
paused = false
```

如果工作区已经提供 `citation-tools`，可以加上 `requires = ["citation-tools"]` 声明依赖。设置 `paused = true` 可以撤下受管副本并保留源码。仍有其他 Skill 依赖它时，先解除依赖。要锁定版本，运行 `skillferry digest check-draft`，在同一个配置段写入 `version` 和 `sha256`。配置优先级、依赖检查、版本锁定和冲突处理见[可移植性契约](docs/zh-CN/PORTABILITY_CONTRACT.md)。

## 从已有配置开始

```sh
skillferry import --from codex --output draft-workspace
skillferry plan --workspace draft-workspace
skillferry export shareable-copy --workspace draft-workspace
```

导入 Claude Code 时改用 `--from claude`。先核对报告里跳过的文件、缺失依赖、省略的环境设置和应留在单个客户端的指令。导出时会检查实际复制的文件，排除私有覆盖配置和被引用的秘密文件。分享前仍要人工复核文字和文件名，扫描工具无法识别所有隐私信息。

## 核对变更与恢复

- `plan` 只预览目标位置、操作、可移植性等级和冲突。信任工作区之前，请检查 Skill 代码和 MCP 启动命令。
- `apply` 会重新核对输入，遇到冲突就停止。所有权记录和可恢复备份保存在私有状态目录。写入失败会尝试回滚。文件若已被再次修改，请先检查报告列出的路径和备份。
- `doctor` 返回 `0` 表示没有已知变更，`1` 表示出错，`2` 表示有待处理的变更，`3` 表示存在冲突。若没有已知冲突但秘密值仍待核验，`doctor --strict` 也会返回 `1`。
- MCP 环境变量使用 `secret:env/NAME` 或 `secret:file/PATH`。只有 `apply` 会解析实际值。客户端配置和原始备份都可能包含这些值，请妥善保管。
- `plan`、`apply --yes`、`doctor` 和 `status` 支持 `--json`。报告含工作区及目标路径，请勿直接公开。

## 支持的文件

| 资产 | Codex | Claude Code | DSH |
| --- | --- | --- | --- |
| Skill | 原生 | 原生 | 原生 |
| 带标记的全局规则 | 原生 | 转换 | 原生 |
| 通过标准输入输出通信的 MCP 服务 | 原生，含秘密引用时转换 | 转换 | 转换 |
| HTTP/SSE 服务和扩展 | 手动 | 手动 | 手动 |

等级说明文件格式、转换方式及限制。[适配器能力矩阵](docs/zh-CN/AGENT_MATRIX.md)列出了具体路径和证据。同步范围不包括账号、会话、记忆、缓存或插件安装。

## 进一步阅读

[文档索引](docs/zh-CN/README.md) · [威胁模型](docs/zh-CN/THREAT_MODEL.md) · [分发渠道](docs/distribution.md) · [贡献指南](CONTRIBUTING.zh-CN.md) · [Apache 2.0 许可](LICENSE)
