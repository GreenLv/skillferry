# Release 0.2.0 acceptance record

[Release notes](../releases/0.2.0.md) · [Upgrade and recovery](../UPGRADE.md) · [Development plan](../DEVELOPMENT_PLAN.md)

On 2026-12-12, skillferry 0.2.0 shipped on [GitHub](https://github.com/GreenLv/skillferry/releases/tag/v0.2.0) and [PyPI](https://pypi.org/project/skillferry/0.2.0/). The annotated tag `v0.2.0` points to [`b99c66f7a99381048012c5b43f2965f15b7c36b8`](https://github.com/GreenLv/skillferry/commit/b99c66f7a99381048012c5b43f2965f15b7c36b8).

## Published files

The [publishing run](https://github.com/GreenLv/skillferry/actions/runs/48968434765) reused the two packages from the [accepted CI run](https://github.com/GreenLv/skillferry/actions/runs/48967894829). Both files downloaded anonymously from GitHub and PyPI matched the CI files byte for byte. The GitHub tag archive also matched all 100 files in the release commit.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `skillferry-0.2.0-py3-none-any.whl` | 77,356 | `781c15cf5a1579aa9a77ffac9e05b16110c7a55871cc45e1f575c6dc79607aef` |
| `skillferry-0.2.0.tar.gz` | 95,203 | `96f59be93ba0718a07c3335bf152c1d28d35f0b57eb70501d1959dc354790697` |

Use the two named release assets for checksum comparisons. GitHub generates its own source archives from the tag.

## Platform and package results

- All 14 CI jobs passed. Nine source jobs covered Python 3.11, 3.12 and 3.13 on Ubuntu, macOS and Windows. They ran the test suite, Ruff, the public-tree audit, seed Skill comparisons and starter workspace validation. The packaging job compared two clean builds and checked metadata and contents against Git.
- Four fresh installations passed on hosted runners. The same wheel ran on all three systems. Ubuntu also installed the source distribution. The Windows tests rejected NTFS junctions. The Windows wheel check confirmed that access rules on the backup directory and its contents granted access only to the current user.
- Fresh installs from PyPI with `pip` and `pipx` passed the English and Chinese quick starts in isolated homes. Reinstalling 0.1.0 with `pipx` and then upgrading to 0.2.0 produced the expected CLI version at each step.

## Upgrade and client results

Upgrade and rollback passed with the published 0.1.0 and 0.2.0 wheels for Codex alone and for all three targets together. With older nested Claude settings present, the three-target upgrade stopped before writing. After reconciliation, a second application made no changes. Restoring the backups and previous Claude settings recovered the original file bytes, permissions and ownership ledger. The 0.1.0 checks then passed.

In isolated macOS homes, Codex, Claude Code and DeepSeek Harness each reported the expected command and arguments for a synthetic MCP entry written by the published wheel. Claude Code also found the entry in a custom configuration directory. These checks establish configuration discovery only. Server startup, model calls and Skill loading in a live session remain unverified.

## Coverage by task

All thirteen tasks shipped in 0.2.0. The linked tests use synthetic workspaces. Each row describes the behavior checked within those fixtures.

| Task | Evidence | Behavior verified |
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

## Reproducing the checks

For the exact test versions, open the [tagged source](https://github.com/GreenLv/skillferry/tree/v0.2.0). The [CI workflow](https://github.com/GreenLv/skillferry/blob/v0.2.0/.github/workflows/ci.yml) runs the [release integrity tests](https://github.com/GreenLv/skillferry/blob/v0.2.0/tests/test_release_integrity.py) and [installation checks](https://github.com/GreenLv/skillferry/blob/v0.2.0/scripts/accept_distribution.py). The installation checks use temporary homes to exercise UTF-8 text, repeat application, shared ownership, conflicts, import, export and private backups. Backup permission checks do not cover existing client directories. See the [adapter matrix](../AGENT_MATRIX.md) for the client lookup commands.
