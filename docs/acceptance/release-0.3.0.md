# skillferry 0.3.0 acceptance

[Development plan](../PLAN_0.3.0.md) · [Client paths and sources](../AGENT_MATRIX.md) · [Upgrade and recovery](../UPGRADE_0.3.0.md)

## Published files

On 2026-12-12, [GitHub Release v0.3.0](https://github.com/GreenLv/skillferry/releases/tag/v0.3.0) and [PyPI 0.3.0](https://pypi.org/project/skillferry/0.3.0/) served the same two files accepted by [CI run 48972814574](https://github.com/GreenLv/skillferry/actions/runs/48972814574). The annotated tag points to [afffdd3](https://github.com/GreenLv/skillferry/commit/afffdd3cc0593ae2d03825a036ebaab0c3d1df36). Both packages contain that commit identifier. The [publication workflow](https://github.com/GreenLv/skillferry/actions/runs/48973315944) verified the original pair before upload.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `skillferry-0.3.0-py3-none-any.whl` | 87,643 | `955e74af2aa5226ba5da24e98b85b1e5def4e73262a740bef9e6f751e85319a4` |
| `skillferry-0.3.0.tar.gz` | 110,777 | `37e56e3eb11dcc16d50afdb87d543e13f98d1bee10ee1b80105acc1acd06b318` |

Use the two named assets for byte comparisons. GitHub also generates separate source archives from the tag. The release title and both language sections matched the reviewed notes, and the source archive matched all 113 files in the tagged tree.

## Platform and installation results

- All 14 CI jobs passed. Python 3.11, 3.12 and 3.13 each passed 240 tests on Ubuntu and macOS and 245 on Windows. Six Windows-only tests covered junctions and backup permissions. Windows skipped one POSIX permission test.
- Two clean builds produced identical distributions. The 38 wheel entries and 78 source package entries passed the inventory and privacy checks. Hosted Linux, macOS and Windows runners installed the same wheel. Linux also installed the source distribution. Each fresh install passed 14 checks.
- Separate installations from the public PyPI index using `pip` and `pipx` passed the English and Chinese quick starts. A `pipx` downgrade to 0.2.0 and upgrade back to 0.3.0 returned the expected version at each step.

## Coverage by plan item

Use synthetic homes and separate state directories. Run `python -m pytest` and check the [adapter contracts](../../tests/test_adapter_contracts.py), [new client tests](../../tests/test_new_targets.py) and [package exercise](../../scripts/accept_distribution.py).

| Plan item | Expected result |
| --- | --- |
| T1 | Old defaults select three clients. Explicit targets override workspace choices. Skill routes still gate each dependency. |
| T2 | Separate roots stay isolated. Reject overlapping destinations and links. Report command lookup and desktop detection independently of observed loading. |
| A1 | On a clean install with all five targets, a common Skill needs only the shared and Claude copies. Antigravity can reuse the shared folder with no ledger entry. |
| A2 | Live references are scoped to individual folders. Foreign entries survive. Edits, exclusions or unexpected files stop unsafe changes. Both mode transitions roll back after a failed write. |
| Z1 | Shared discovery, private copies, same-name warnings, marked instructions and inline fallback agree with the preview. |
| M1 | Both JSON formats preserve unrelated content and disabled services. Adding the first or removing the last ZCode service cannot silently switch a populated fallback. |
| V1 | Repeat application is idle. Ownership disputes, changed inputs, protection and secret checks stop unsafe writes. Recovery restores files and the ledger together. |
| V2 | Check the previous release, two reproducible builds, clean package installs and independent downloads using the same two CI digests. |

## Client observations

Both the accepted wheel and the public PyPI installation produced a synthetic stdio declaration recognized by Codex, Claude Code, DSH and the Antigravity CLI. The ZCode Agent Skill list identified both shared and private sources. When given the same Skill name in both folders, it listed both. Verify the active source in the client.

Antigravity shared Skill discovery is documented in the [release history](https://antigravity.google/docs/changelog/). The isolated client required sign-in for a new session, so this check did not establish authenticated Skill loading. ZCode MCP checks cover JSON structure and fallback protection. Neither server execution nor model invocation was tested.

## Upgrade exercise

The previously published 0.2.0 wheel created the baseline. The 0.3.0 preview preserved both the Codex-only and default three-client scopes. A legacy filter excluded the new targets. After enabling the requested Skill and dependency, the new clients reused the shared files without changing the ledger. The same selection then installed an Antigravity reference and a ZCode copy while leaving unrelated settings alone. A full sync preserved unrelated content and a repeat made no changes.

Restoring the files and ledger from two backups in reverse order and reinstating the original workspace reproduced the baseline bytes and modes. The 0.2.0 CLI again reported a clean preview and diagnostics. Both the candidate and public wheel passed this exercise.
