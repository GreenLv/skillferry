# 贡献指南

[English](CONTRIBUTING.md)

请用隔离目录和合成输入验证改动，确保生成的配置与目标格式一致，并保留用户的其他内容。

## 基本规则

- 引擎内无网络请求。每条命令都只在本机执行。
- 报告、日志、JSON 输出、导出或状态账本中不允许出现解析后的秘密。只允许
  引用。
- 没有证据就没有等级：在修改任何 `native`/`translated`/… 标签前，先更新
  [docs/AGENT_MATRIX.md](docs/AGENT_MATRIX.md) 与验收记录。
- 冲突从不静默。新的接管路径必须走所有权账本与 `--resolve`。
- Windows 与 macOS 验收是彼此独立的记录；CI 变绿只是自动化证据，不是原生
  验收。

## 开发循环

```console
$ python -m pip install -e ".[dev]"
$ python -m pytest          # 一切必须保持绿色
$ python -m ruff check .    # E, F, I, UP, B
$ python scripts/audit_public_tree.py .
$ python scripts/check_seed_skills_parity.py
$ python scripts/validate_workspace.py examples/starter-workspace
```

任何影响行为的改动都需要测试；安全相关行为需要负向测试（禁止的文件、
软链接、路径穿越、秘密泄露）。

## 新增适配器

在 `src/skillferry/targets.py` 中添加客户端信息。新客户端默认不启用，验证默认命令不会改动其目录。用 `scripts/accept_distribution.py` 在隔离目录中分别检查两个安装包。

实现 [Adapter 接口](src/skillferry/adapters/base.py)，在 `adapters/registry.py` 注册，并扩展[共用契约测试](tests/test_adapter_contracts.py)。独立列出目标路径，核对首次接管、保留原文、重复应用、受保护项、删除冲突及回滚。各目标的等级和加载证据分开记录。

## 版本发布

遵循[发布检查清单](skills/release-checklist/SKILL.md)。在 `src/skillferry/__init__.py` 设置版本，同步更新双语文档和发布说明。先核对主分支成功的 CI 运行、两份包的摘要以及各平台安装结果。为该提交创建带注释的 `vX.Y.Z` 标签。然后对标签手动运行 `release.yml`，选择目标仓库，填写运行编号、wheel 和源码包的 SHA-256。发布任务只上传经过验证的原文件。GitHub Release 标题使用 `skillferry X.Y.Z`。按[验收说明](docs/acceptance/release-0.3.0.md)核对两个渠道公开下载的字节。
