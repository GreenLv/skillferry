# 导入旧格式的配置包

[English](../MIGRATION.md) · [升级 skillferry](UPGRADE.md)

对于包含 `sync.toml` 的旧配置包，使用 `codex-profile-sync` 格式选项。从可信副本读取，选择输入目录之外的空目录保存草稿。

```sh
skillferry migrate --from codex-profile-sync old-bundle --output draft-workspace
skillferry plan --workspace draft-workspace
```

`skills.enabled` 为真时，转换器会检查指定的 Skill 目录，跳过不适合复制的项目并报告缺失依赖。它从 `config/common.toml` 读取支持的标准输入输出服务，将环境设置转为 `secret:env/NAME` 引用，跳过客户端内置服务。应用前请核对跳过的命令、命名配置档、环境设置和初始指令。

生成的草稿不导入旧所有权记录。请保留原配置包，按[冲突处理说明](PORTABILITY_CONTRACT.md#处理冲突)决定如何处理已有文件。
