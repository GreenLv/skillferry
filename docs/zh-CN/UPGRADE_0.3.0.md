# 从 skillferry 0.2.0 升级

[English](../UPGRADE_0.3.0.md) · [各客户端的目录与同步方式](AGENT_MATRIX.md) · [从 0.1.0 升级](UPGRADE.md)

**可以先升级工具，再决定是否启用新客户端。** 工作区格式仍为版本 1，所有权账本仍为版本 2。只要不新增 `sync_targets`，省略 `--target` 的旧命令仍只处理原来的三个客户端。即使没有启用新目标，Antigravity 和 ZCode 也可能已经能看到 Codex 或 DSH 安装的 Skill。

## 核对原有配置

1. 暂停会修改这些文件的操作。记下版本、目标、配置档和目录参数。在工作区内运行原来的 `plan` 和 `doctor` 命令，私下保存结果。将工作区、客户端文件和 skillferry 的完整状态目录一起备份到工作区以外的私有位置。检查[新增的目标路径](AGENT_MATRIX.md)，备份已有文件，记下哪些文件原先不存在。
2. 使用 pipx 时运行 `pipx install --force skillferry==0.3.0`。如果沿用原有虚拟环境，则运行 `python -m pip install skillferry==0.3.0`。用 `skillferry --version` 确认版本。
3. 重复原来的预览。例如原先只管理 Codex，就运行 `skillferry plan --target codex`。和升级前的结果对照。如果出现意料之外的接管、删除或目标路径变化，先查明原因。

## 试用新客户端

在工作区中把 `check-draft` 换成实际的 Skill 名称，逐条运行以下命令。检查预览后再确认应用。

```sh
skillferry plan --target antigravity --target zcode --skill check-draft
skillferry apply --target antigravity --target zcode --skill check-draft
skillferry doctor --target antigravity --target zcode --skill check-draft
```

- **显示 `excluded`** 时，检查 `[skills.routes.check-draft]`、Skill 文件头和 `skills.default_targets`，三者按此顺序生效。旧版 `init` 生成的工作区可能明确限定了三个客户端。要让五个客户端都能使用这一个 Skill，请在 `workspace.toml` 新增或修改下表。逐一检查它的依赖，保留已有的版本锁定和其他字段。

```toml
[skills.routes.check-draft]
targets = ["codex", "claude", "dsh", "antigravity", "zcode"]
```

- **显示 `shared`** 时，新客户端可直接读取 `~/.agents/skills/` 里内容一致的 Skill，无需再复制或写入引用清单。Antigravity 桌面版低于 2.36.0 或 CLI 低于 1.5.16 时，请在原有 `[skills]` 段内设置 `antigravity_mode = "copy"`。如果共享内容有差异，先核对归属和文件，再决定更新共享版本还是使用专属副本。
- **显示 `target-specific`** 时，工具将写入或沿用专属副本。它可能与共享版本并存。若改用 Antigravity 实时引用，先检查整个源目录。后续编辑无需同步即可被客户端读到。迁移源码前，可先暂停该 Skill 并对 Antigravity 应用变更，以撤下受管引用。
- 预览没有变更后，在新会话中查看客户端自己的 Skill 列表。文件检查无法确认活动会话已加载预期版本。

准备检查全局规则和 MCP 服务后再省略 `--skill`。ZCode 专属服务列表为空时，可能改读 `~/.agents/mcp.json`。若预览提示服务列表会切换，请先手动核对两份配置。要让五个客户端长期参与同步，可在 `workspace.toml` 第一个配置段之前添加 `sync_targets = ["codex", "claude", "dsh", "antigravity", "zcode"]`。命令行的 `--target` 仍然优先。

## 回到 0.2.0

1. 暂停其他写入，单独保存升级后的新编辑。用同一份私有快照恢复工作区、客户端文件和所有权账本，同时还原旧的分发范围，去掉旧版无法识别的新字段。旧版预览不会列出两个新客户端，它们的文件仍需核对。
2. 如需逐次撤销应用，从最近一次开始倒序查看各备份目录的 `restore.json`。逐项核对目标，恢复原文件和权限，别漏掉账本。备份为 `null` 表示该文件原先不存在。确认文件由此次操作创建且后来没有改动，才可移除。保留无关条目，切勿删除被引用的源目录。脱敏摘要无法还原原文。
3. 用原安装方式重装 `skillferry==0.2.0`，执行 `skillferry --version`。使用原来的参数重新运行 `plan` 和 `doctor`，对照升级前保存的结果后再继续使用。
