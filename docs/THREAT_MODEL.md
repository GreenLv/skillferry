# Protecting workspace and client data

[简体中文](zh-CN/THREAT_MODEL.md) · [Security policy](../SECURITY.md) · [Recovery](UPGRADE_0.3.0.md)

Treat an unfamiliar workspace like code. Read its instructions, Skill scripts, MCP commands and arguments before using it. A digest confirms the bytes you selected. It cannot tell you whether those bytes are safe.

## Control who can read a Skill

Target selection limits what skillferry manages. Codex, DSH, recent Antigravity releases and ZCode may all read `~/.agents/skills/`. A private copy can coexist with a shared one. Before distributing sensitive material, review every client's discovery settings, including project folders and other copies. A pause removes only managed files or entries for selected clients.

With `antigravity_mode = "reference"`, a local manifest points at the full source folder. The preview and apply check for links, excluded files and changes. Future additions, including ignored files, can be visible before the next check. Use only trusted folders. Keep the manifest private and use a copy for pinned or isolated content. Export omits runtime directories such as `.agents`, `.gemini`, `.antigravity` and `.zcode`. Check the exported files manually.

## What stays private

| Data | Handling |
| --- | --- |
| Credentials | MCP environment values must be `secret:env/NAME` or `secret:file/PATH` references. Keep actual values out of Git and out of commands, instructions and Skill files. |
| Client configuration | A client may need plaintext values. Only apply expands references. Existing target files are read for comparison. Protect the client home and its backups. |
| State directory | The ownership ledger records destinations, hashes, managed non-secret fields and references. Raw backups contain the exact earlier bytes, including any credentials. The restore manifest and reports can identify directories. Never publish them. |
| Host and private settings | Keep host overrides and `workspace.local.toml` out of Git. Export excludes them and files referenced by any configuration layer, including inactive overrides. |

## Before sharing

1. Import into an empty draft. Unknown metadata, opaque files, suspect content, and omitted settings require review. Commands with recognizable credential flags are refused. Unrecognized private arguments may still look ordinary.
2. Run `skillferry export DESTINATION` from the workspace. The exporter rejects literal MCP environment values, checks the selected bytes, omits known caches and runtime names, and stages output separately. Portable file references must use relative paths. Use `--forbid TEXT` for additional non-sensitive phrases that must stay out of the export. Avoid placing a real secret in a command line.
3. Inspect both filenames and content. Text scanning cannot prove confidentiality. An unrelated note with an ordinary name may be copied. Git's ignore rules alone do not define what the exporter includes.

## Before writing

- The preview checks reference syntax and source availability. It can detect changed field names without resolving values. Use `doctor --strict` to reject an unverified comparison. At apply time, a changed secret that no longer matches the previous reference can produce a conflict before any backup or target write.
- Each adapter protects reserved names and checks managed roots. Workspace paths cannot escape through parent traversal. The engine rejects links and junctions at checked boundaries. Keep the workspace, state and destination directories under trusted control.
- File ownership is scoped to a destination. Sharing requires a common state directory. For edited content, review the conflict and the source before confirming an overwrite. Protected entries and foreign ownership cannot be overridden this way.

## If a write fails

The engine serializes applies using the same state directory, rechecks inputs, records backups and permissions, then replaces files individually. Raw backups use mode `0600` on POSIX systems. On Windows a restricted backup directory grants the current account access. Client files still depend on the target directory's access controls. A redacted summary contains no original text.

The engine attempts to restore files and the ledger in reverse order. If an edit is detected during recovery, it keeps the newer content and reports incomplete recovery. Inspect the [restore manifest](UPGRADE.md#restore-a-previous-installation) privately. File replacement cannot prevent every race with independent editors, power loss or a process running as the same user. Keep an independent backup and avoid concurrent edits.

The [transfer tests](../tests/test_portable_inputs.py), [transaction tests](../tests/test_transactions.py) and [adapter tests](../tests/test_adapter_contracts.py) exercise these boundaries with synthetic data.
