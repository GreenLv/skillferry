# Upgrade from skillferry 0.1.0

[简体中文](zh-CN/UPGRADE.md) · [Documentation](README.md)

Keep the workspace and its state directory at their existing locations for the first full preview. Workspace schema 1 still works. The 0.2.0 ownership ledger uses schema 2 to distinguish installations at different destinations.

## Before the first apply

1. Keep the same targets, homes and profile you used before. The commands below use a Codex-only setup. Repeat `--target` for each client you normally manage. Omitting `--target` selects **all three clients**. Stop concurrent edits. Save a private copy of the workspace, the state directory, and the target files listed in the [adapter matrix](AGENT_MATRIX.md). Include the exact previous CLI version. Do not commit this backup.
2. If you installed with pipx, run `pipx install --force skillferry==0.2.0`. In an existing virtual environment use `python -m pip install skillferry==0.2.0`. Check `skillferry --version`.
3. If you manage Claude Code, check its settings before allowing changes. The standard user file is `~/.claude.json`. The earlier adapter could write `~/.claude/.claude.json`. If the nested file exists, preserve it privately, compare its `mcpServers` with the user file and reconcile the required entries. Move the nested copy outside the active configuration directory. Keep unrelated settings in both backups. With both files present, import refuses to guess. With only the old file, import can draft a workspace, but apply still requires reconciliation. A custom configuration root uses its own `.claude.json`.
4. From the workspace run `skillferry plan --target codex` without `--skill` to review every asset for that target. Review the destinations, dependencies and conflicts. An old record cannot prove the current target path. Identical copies can be registered again. Review differing content and pending removals before choosing a [resolution](PORTABILITY_CONTRACT.md#conflicts).
5. Run `skillferry apply --target codex`, read its backup location, then run `skillferry plan --target codex` and `skillferry doctor --target codex`. Expect an empty second plan. `doctor --strict` treats unverified secret values as an error. Applying a verified no-op is safe.

A full apply migrates the selected records and saves the previous ledger. Other targets retain their old records until checked. Use the same `SKILLFERRY_STATE_DIR` for all workspaces that write the same files. The default is the platform state directory for skillferry.

## Restore a previous installation

If a write fails, review the rollback result first. When an independent edit prevents automatic recovery, preserve the newer file and compare it with the backup. Do not overwrite that edit blindly.

1. Stop writers and make a separate private copy of the current state. Use the backup directory printed by the affected apply. For several applies, work backward from the most recent.
2. Read `restore.json`. Each entry identifies the destination, a backup path relative to this directory, and the original mode. Verify each destination against the intended home. Restore the raw file and its permissions. A null backup means that file was absent. Remove it only after confirming the failed or reverted run created it and it has no later edits. A `.redacted` summary cannot restore content.
3. Restore the previous ownership ledger as well as the client files, including any Claude settings moved manually. Restore the matching workspace revision and settings. Remove 0.2.0-only declarations such as `skills.routes` or `requires` before running the older CLI.
4. Reinstall `skillferry==0.1.0` with the same installer and verify `skillferry --version`. Keep the original target selection for both checks, for example `skillferry plan --target codex` and `skillferry doctor --target codex`. Investigate any difference from the saved baseline.

To revert just a pinned Skill on 0.2.0, restore its previous files, `version` and `sha256` together. Preview and apply with `--skill NAME`, including all owners of a shared destination.
