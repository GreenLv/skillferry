# What a sync changes

[简体中文](zh-CN/PORTABILITY_CONTRACT.md) · [Upgrade and restore](UPGRADE_0.3.0.md)

A workspace is a set of source files. A target is a client such as Codex. `plan` reads the workspace, selected target files and private ownership records. It reports proposed changes without writing. `apply` rebuilds the plan under a lock before updating those files.

## Choose clients

`--target` replaces any `sync_targets` list. The latter belongs at the top level in `workspace.toml` only. Both absent means `codex`, `claude` and `dsh`. An empty, repeated or unknown name in the manifest list is invalid. Skill filters cannot opt extra clients into a sync. If no filter applies, all five clients are eligible.

## Select a Skill

`--target` selects clients. `--skill` selects named Skills and their transitive dependencies, skipping global rules, servers and extensions. Both options can be repeated. Omitting `--skill` evaluates the full target, including managed files whose sources disappeared. A named Skill must still exist, so pause it before retiring its source if you want a scoped removal.

```toml
[skills.routes.write-report]
targets = ["codex", "claude"]
requires = ["format-tables"]
paused = false
```

A route overrides the corresponding `targets` or `requires` in the Skill header. Without a target declaration `skills.default_targets` applies. A dependency must exist and be active on the same target. Missing, cyclic, paused or incompatible dependencies stop the plan with the failing chain. Shared dependencies are installed once before their users.

To pause a Skill, set `paused = true`, preview and apply. This withdraws only removable managed copies. Active dependents block the pause. Remove the setting or set it to false to install the latest source. A partially selected owner cannot change a shared file required by another owner. Include all affected targets. Codex and DSH can discover the same files regardless of the selected target.

## Use one shared copy

Antigravity and ZCode use [automatic discovery](AGENT_MATRIX.md) by default. When reusing a shared Skill they compare file names, bytes and executable flags, including pending updates by Codex or DSH. A match does not grant ownership. The same preview works in either client order. A borrowed Skill can disappear when its last owner removes it. The next preview proposes a private installation if it remains selected. Pausing a borrowing client cannot remove shared files.

An identical private copy can be adopted. An edited private copy requires a decision. To switch from a managed private copy to a matching shared copy, pause that Skill on the private target alone, review the proposed removal and apply. Resume it on that target in `auto` mode. To switch to or from `reference`, change the mode and preview the managed entries and files together. Modified, missing or ambiguous manifest entries stop the operation. Review other workspaces and client-specific discovery sources separately.

## Pin a revision

Read `version` from the Skill header and run `skillferry digest NAME`. Set both `version` and the 64-character lowercase `sha256` in its route. A missing source or mismatching version or digest stops planning. To roll back, restore the previous source and pin together. No fetch occurs.

The digest uses installable files only. Sort the relative paths by UTF-8 bytes using `/` as the separator. For each path, feed the path bytes and then the raw file bytes into SHA-256. Prefix each field with an eight-byte unsigned big-endian byte length. Line endings matter. Executable status is checked separately. Excluded build and cache files do not affect the digest.

## Merge configuration

Workspace schema 1 starts with `workspace.toml`. Target, platform, optional host, and `workspace.local.toml` settings apply in that order. Tables merge recursively and later lists replace earlier lists. Server fields start from the declared registry, followed by its active `platform` section and then the merged workspace overrides. Explicit registry and extension manifest paths must exist. A manifest path cannot be changed by a partial server override. Review the layer names in `provenance`.

## Conflicts

Each workspace records the target and destination of the files, instruction blocks, and service entries it manages. Changing a home or DSH profile leaves the previous location alone. Identical copies may be registered without rewriting. If a managed item still matches its last recorded state, a source change may update or remove it. Removal requires the last owner to release it. Other workspaces cannot take over a marked block or an owned MCP service. A DSH patch has a single managed block.

For an ordinary content conflict, inspect the path and the ID in the plan. `skillferry apply --resolve ID=overwrite` chooses the workspace version or confirms removal. `ID=adopt` and its alias `ID=keep-local` retain the current bytes for this decision. They do not pin a permanent exception. Review the next preview before applying. On removal they can leave the local copy unmanaged. A protected name, invalid path, missing secret, incompatible transport or another workspace's ownership requires fixing the cause.

## Read the result

| Command | Result |
| --- | --- |
| `plan` | 0 for a valid preview, including pending changes. 3 for conflicts. |
| `apply` | 0 after a successful update or no-op. 3 for unresolved conflicts, including those found when resolving secrets. |
| `doctor` | 0 for no known changes, 2 for pending changes, 3 for conflicts. With `--strict`, pending secret verification returns 1 unless a conflict takes precedence. |
| `status` | 0 for a readable report. Inspect its changes and conflicts. |
| Any of the four | Runtime or configuration errors return 1. For automation use `--json` and pass `--yes` to apply. |

Secret references are checked for syntax and availability during preview. `pending_verification` lists fields that still require value comparison. `apply` resolves them under the lock before backups. A rotated value that cannot be verified against the previous reference requires a decision. See the [threat model](THREAT_MODEL.md).

The [adapter matrix](AGENT_MATRIX.md) explains `native` (direct format), `translated` (converted), `degraded` (known limitation), `manual` (user action) and `unsupported` (skipped). `doctor --json` separates file state, Skill dependencies, MCP command discovery, client availability and reported loading. A found executable has not been run.

For externally observed loading, supply `doctor --load-evidence FILE` with a JSON object containing `schema_version` equal to `1` and a `loaded` array. Each entry has `target`, `skill` and the observed `sha256`. A matching digest and matching files yield `reported-loaded`, a mismatch yields `stale` and no observation yields `unknown`. The report is supplied by the caller. It cannot prove which session is using a Skill.
