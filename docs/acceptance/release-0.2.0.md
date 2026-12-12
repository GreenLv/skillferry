# Release 0.2.0 verification

[Release notes](../releases/0.2.0.md) · [Upgrade and recovery](../UPGRADE.md) · [Development plan](../DEVELOPMENT_PLAN.md)

The release uses one version for all thirteen tasks below. Each row states the behavior to check. The linked tests use synthetic workspaces. A passing test establishes the listed behavior within that fixture.

| Task | Evidence | Expected outcome |
| --- | --- | --- |
| A1 | [Portable inputs](../../tests/test_portable_inputs.py), [adapter contracts](../../tests/test_adapter_contracts.py) | Skip referenced files, refuse literal environment values and verify rotation before any write. |
| A2 | [Workspace checks](../../tests/test_workspace.py), [regressions](../../tests/test_regressions.py) | Honor manifest paths and validate merged overrides before planning removal. |
| A3 | [Transactions](../../tests/test_transactions.py), [adapter contracts](../../tests/test_adapter_contracts.py) | Preserve shared files and independently owned blocks and services. |
| A4 | [Transactions](../../tests/test_transactions.py), [apply tests](../../tests/test_plan_apply.py) | Refuse stale inputs, restore earlier bytes and permissions, and identify incomplete rollback. |
| A5 | [Adapter contracts](../../tests/test_adapter_contracts.py), [regressions](../../tests/test_regressions.py) | Check the three destination formats, edits, protection and repeat application. |
| A6 | [CLI](../../tests/test_cli.py), [transactions](../../tests/test_transactions.py) | Keep exit codes and single JSON responses. Back up the old ledger before migration. |
| B1 | [Selection](../../tests/test_scope.py) | Override metadata with explicit targets and expose the selection source. |
| B2 | [Selection](../../tests/test_scope.py), [transactions](../../tests/test_transactions.py) | Expand dependencies once, reject invalid chains and preserve unselected assets. |
| B3 | [Selection](../../tests/test_scope.py) | Block an unsafe pause and resume from the latest source. |
| B4 | [Import](../../tests/test_importers.py), [portable inputs](../../tests/test_portable_inputs.py) | Skip caches and unsuitable content, distinguish checksums and report missing dependencies. |
| C1 | [Adapter contracts](../../tests/test_adapter_contracts.py) | Run the same ownership, rollback, destination and grade checks against each adapter. |
| C2 | [Pins](../../tests/test_scope.py) | Check raw bytes, reject mismatches and allow the prior version to be restored. |
| C3 | [Diagnostics](../../tests/test_scope.py) | Report file state separately from availability and evidence of loading. |

## Package and platform checks

The [CI workflow](../../.github/workflows/ci.yml) tests the source on Linux, macOS and Windows with Python 3.11, 3.12 and 3.13. It compares two builds, checks the package inventory against Git and runs fresh installs from the same wheel on all three systems. The source distribution gets a separate Linux install. The [release checks](../../tests/test_release_integrity.py) reject unexpected files, versions, source identity and digests.

[Installation checks](../../scripts/accept_distribution.py) use temporary homes. They verify configuration files, UTF-8 text, repeat application, shared ownership, conflicts, import, export and private backup access. The Windows check reads the backup ACL. It makes no claim about access controls on existing client directories.

## Evidence limits

An isolated upgrade exercise using the 0.1.0 source and all three synthetic targets reproduced the need to reconcile the previous Claude settings. Restoring the previous files and ledger returned the earlier CLI to a clean check. Client configuration lookup is separate from starting a server, invoking a model or observing a live session. See the [adapter matrix](../AGENT_MATRIX.md) for client-specific checks.

For published files, compare the hashes of the [GitHub assets](https://github.com/GreenLv/skillferry/releases/tag/v0.2.0) with [PyPI](https://pypi.org/project/skillferry/0.2.0/). Use the tag commit for source comparisons. Later documentation updates do not change the packages.
