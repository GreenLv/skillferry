# Import a legacy profile bundle

[简体中文](zh-CN/MIGRATION.md) · [Upgrade skillferry itself](UPGRADE.md)

Use the `codex-profile-sync` format selector for a bundle containing `sync.toml`. Work from a trusted copy. Choose an empty output directory outside the input tree.

```sh
skillferry migrate --from codex-profile-sync old-bundle --output draft-workspace
skillferry plan --workspace draft-workspace
```

When `skills.enabled` is true the converter checks the declared Skill directory, skips unsuitable items and reports missing dependencies. It reads supported stdio entries from `config/common.toml`, converts environment settings to `secret:env/NAME` references and leaves embedded services alone. Review skipped commands, named profiles, environment settings, and the initial instructions before applying.

The output is a draft. No previous ownership record is imported. Keep the original bundle unchanged and use the [conflict rules](PORTABILITY_CONTRACT.md#conflicts) to decide how to handle existing files.
