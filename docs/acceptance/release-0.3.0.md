# skillferry 0.3.0 acceptance

[Development plan](../PLAN_0.3.0.md) · [Client paths and sources](../AGENT_MATRIX.md) · [Upgrade and recovery](../UPGRADE_0.3.0.md)

## What to verify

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

An isolated pre-release installation produced a synthetic stdio declaration recognized by Codex, Claude Code, DSH and the Antigravity CLI. The ZCode Agent Skill list identified both shared and private sources. When given the same Skill name in both folders, it listed both. Verify the active source in the client.

Antigravity shared Skill discovery is documented in the [release history](https://antigravity.google/docs/changelog/). The isolated client required sign-in for a new session, so this check did not establish authenticated Skill loading. ZCode MCP checks cover JSON structure and fallback protection. Neither server execution nor model invocation was tested.

## Upgrade exercise

Starting with a 0.2.0 workspace, verify the unchanged Codex-only and three-client previews. Try an excluded Skill, enable it with its dependency, switch to an Antigravity reference and a ZCode copy, then confirm repeat application is idle. Restore the client files, permissions, workspace and ledger in reverse application order. Check that the previous CLI reproduces its original preview and diagnostics.

## Distribution checks

Compare the tag's commit with the successful source run and the embedded commit in each distribution. Install the same wheel on hosted Linux, macOS and Windows runners and the source package on Linux. Verify both named GitHub Release assets and PyPI files against the original bytes. GitHub's automatically generated source archives are separate from the Python source distribution.
