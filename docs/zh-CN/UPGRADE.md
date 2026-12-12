# 从 skillferry 0.1.0 升级

[English](../UPGRADE.md) · [文档索引](README.md)

第一次完整预览前请保留工作区和状态目录的原有位置。工作区仍使用格式版本 1。0.2.0 将所有权账本升级为格式版本 2，以区分不同位置的安装记录。

## 首次应用前

1. 沿用之前选择的客户端、目录和配置档。下文以只管理 Codex 为例。管理多个客户端时，请逐个重复指定 `--target`。省略 `--target` 会选择**全部三个客户端**。暂停其他写入。私下备份工作区、状态目录以及[适配器能力矩阵](AGENT_MATRIX.md)列出的目标文件，记下原来的命令行工具版本。备份不要提交到仓库。
2. 通过 pipx 安装的用户运行 `pipx install --force skillferry==0.2.0`。使用虚拟环境时运行 `python -m pip install skillferry==0.2.0`。执行 `skillferry --version` 核对版本。
3. 如果管理 Claude Code，请检查其配置。默认用户文件是 `~/.claude.json`，旧版可能写入 `~/.claude/.claude.json`。若存在内层文件，请先单独备份，将其中的 `mcpServers` 与用户文件进行比较，合并需要的条目，再把内层文件移出有效配置目录。两份文件的其他设置都应保留在备份中。新旧文件同时存在时，导入会停止。只存在旧文件时可以导入为草稿，但写入前仍需处理旧文件。自定义配置目录使用该目录下的 `.claude.json`。
4. 在工作区执行 `skillferry plan --target codex`，首次不要加 `--skill`，这样会检查所选目标的全部资产。检查目标位置、依赖和冲突。旧记录无法证明当时写入的位置，完全相同的副本可以重新登记。有差异或拟删除的内容需要先核对，再选择[冲突处理方式](PORTABILITY_CONTRACT.md#处理冲突)。
5. 运行 `skillferry apply --target codex`，记下备份位置，再执行 `skillferry plan --target codex` 和 `skillferry doctor --target codex`。第二次预览应没有变更。`doctor --strict` 将待核验的秘密值视为错误。可以再次执行应用来核验，确认没有变更时不会重复写入。

完整应用会迁移所选目标的记录，并保存旧账本。其他目标保留旧记录，等到相应目标接受检查时再迁移。写入同一批文件的工作区应使用同一个 `SKILLFERRY_STATE_DIR`。默认位置是系统为 skillferry 提供的状态目录。

## 恢复之前的安装

写入失败时先查看自动回滚结果。遇到其他程序或用户刚做的修改，保留新文件，逐项与备份比较，避免直接覆盖。

1. 暂停其他写入，另存一份当前状态。找到相关应用操作打印的备份目录。若要撤销多次操作，从最近一次开始逆序处理。
2. 查看 `restore.json`。每一项都列出目标文件、相对于备份目录的备份路径和原权限。确认目标属于预期目录后，恢复原始文件及其权限。备份路径为 `null` 表示该文件原本不存在。只有确认文件由本次操作创建且后来无人编辑，才可移除。`.redacted` 只供查看，无法用于恢复。
3. 同时恢复原所有权账本与客户端文件，别遗漏手动移出的 Claude 配置。恢复对应版本的工作区和设置。运行旧版前移除 `skills.routes`、`requires` 等新增字段。
4. 使用原安装方式重新安装 `skillferry==0.1.0`，核对 `skillferry --version`。沿用原来的目标范围进行检查，例如执行 `skillferry plan --target codex` 和 `skillferry doctor --target codex`。若与升级前记录不一致，查明原因后再允许写入。

在 0.2.0 上只回退一个已锁定的 Skill 时，同时恢复旧文件、`version` 和 `sha256`。用 `--skill NAME` 预览并应用，包含共享目录的全部使用方。
