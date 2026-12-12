# Upgrade from skillferry 0.2.0

[简体中文](zh-CN/UPGRADE_0.3.0.md) · [Adapter paths and modes](AGENT_MATRIX.md) · [Earlier upgrade from 0.1.0](UPGRADE.md)

**You can upgrade without enabling another client.** Workspace schema 1 and ledger schema 2 still apply. An existing command without `--target` keeps its three clients unless you add `sync_targets`. Antigravity and ZCode may already see Skills installed by Codex or DSH.

## Check the existing installation

1. Stop writers. Record the version and the exact client, profile and directory options you use. From the workspace, save the current `plan` and `doctor` results privately. Back up the workspace, client files and entire skillferry state directory together. Include any files that already exist at the [new destinations](AGENT_MATRIX.md). Note which paths are absent. Keep the backup outside the workspace.
2. Run `pipx install --force skillferry==0.3.0` or, in the existing virtual environment, `python -m pip install skillferry==0.3.0`. Check `skillferry --version`.
3. Repeat your original preview. For example, use `skillferry plan --target codex` if you only managed Codex. Compare the proposed changes with the saved baseline. Stop and review any unexplained takeover, removal or change of destination.

## Try another client

Use a real Skill name in place of `check-draft`. From the workspace run the following commands one at a time. Confirm only after reviewing the preview.

```sh
skillferry plan --target antigravity --target zcode --skill check-draft
skillferry apply --target antigravity --target zcode --skill check-draft
skillferry doctor --target antigravity --target zcode --skill check-draft
```

- **Excluded** means a filter still applies. Check `[skills.routes.check-draft]` first, then the Skill header, then `skills.default_targets`. Older workspaces created with `init` may explicitly name only three clients. To allow all five for one Skill, add or edit the following table in `workspace.toml`. Check each dependency as well. Keep any existing pins and other fields.

```toml
[skills.routes.check-draft]
targets = ["codex", "claude", "dsh", "antigravity", "zcode"]
```

- **Shared** means the new client can use a matching Skill at `~/.agents/skills/`. No additional copy or manifest is necessary. On Antigravity versions older than App 2.36.0 or CLI 1.5.16, set `antigravity_mode = "copy"` in the existing `[skills]` table. If the shared files differ, review their owner and contents before updating them or choosing a separate copy.
- **Target-specific** means a private copy is planned or already present. A private installation can coexist with a shared one. When switching to a live Antigravity reference, review every file in the source folder. Later edits take effect without a sync. To withdraw a managed reference, pause that Skill and apply to Antigravity before moving its source.
- If the preview is clean, check the client's own Skill list in a fresh session. File checks cannot prove that a running session has loaded the expected version.

Omit `--skill` only when ready to review rules and MCP entries too. ZCode can fall back to `~/.agents/mcp.json` when its own server list is empty. Reconcile that list manually if the preview reports a switch. To opt in permanently, add `sync_targets = ["codex", "claude", "dsh", "antigravity", "zcode"]` before the first table in `workspace.toml`. Explicit `--target` options still override the list.

## Return to 0.2.0

1. Stop writers and save any intervening edits separately. Restore the matching workspace, client files and ownership ledger from the same private snapshot. This restores earlier target filters and removes declarations the older CLI cannot parse. Check both new clients even if an old preview omits them.
2. To undo individual applies, read each backup's `restore.json` in reverse application order. Confirm each destination, restore the named backup and original permissions, and include the ledger. A null backup indicates a previously absent file. Remove it only after checking the run created it and nobody changed it later. Preserve unrelated entries and never remove a referenced source folder. A redacted summary cannot restore raw content.
3. Reinstall `skillferry==0.2.0` with the same installer. Verify `skillferry --version` and repeat the original `plan` and `doctor` commands with the original scope. Compare with the saved baseline before resuming work.
