# skillferry 0.3.0 development and acceptance plan

[简体中文](zh-CN/PLAN_0.3.0.md) · [Documentation](README.md) · [0.2.0 plan](DEVELOPMENT_PLAN.md)

Add Antigravity App and CLI and the built-in ZCode Agent to the existing three targets. A user should be able to preview one Skill, see where each client will find it and undo a change without losing unrelated files. Ship both adapters in one release.

## Decisions and acceptance criteria

| ID | Work | Required outcome |
| --- | --- | --- |
| T1 | Register all targets and separate selection from Skill eligibility | Explicit `--target` options win over the base manifest's `sync_targets`. With neither, only Codex, Claude Code and DSH participate. Adding a Skill route alone never enables another client. Preserve existing filters. |
| T2 | Resolve client directories and report discovery | Support isolated homes and explicit directory overrides. Reject unsafe destinations. Report command lookup, desktop detection, file checks and evidence of loading separately. A missing command cannot prove that the desktop app is absent. |
| A1 | Reuse or install Antigravity Skills and merge global instructions | Prefer a matching shared Skill in automatic mode. Write a private copy for a new independent installation or when explicitly requested. Preserve existing rules outside managed blocks. Explain which clients can see the result. |
| A2 | Offer an explicit Antigravity reference mode | Manage only the selected entries in `skills.json`. Point to individual reviewed Skill folders. Reject excluded files and unsafe links. Keep unrelated entries, prevent ambiguous ownership and handle pauses and switches back to copies without deleting source files. |
| Z1 | Reconcile ZCode Skills and global instructions | Use the private Skill directory for new independent copies. Reuse matching shared Skills without taking ownership. Report shadowing or mismatches. Preserve existing settings and render unsupported rule imports as inline text. |
| M1 | Merge stdio MCP servers by name | Use Antigravity's `mcpServers` and ZCode's `mcp.servers`. Preserve unrelated fields and enablement. Refuse changes that would hide or reactivate a ZCode fallback server list. Never change trust, authentication or model settings. |
| V1 | Exercise transactions on five targets | Use synthetic homes. Test selective dependencies, edits during confirmation, competing owners, protected files, secret rotation, repeat application and recovery after a failure. |
| V2 | Verify packages, upgrade and distribution | Test the previous public version, restore its files and ledger, and check a fresh installation. Keep client observations separate from format tests. Reuse the two accepted CI artifacts for GitHub and PyPI and compare downloads with both original digests. |

## How to test the boundaries

1. Start with a 0.2.0 workspace. An unqualified preview must leave both new clients out. Select one additional target and one Skill with a dependency. Other Skills, rules and services must stay untouched. A second application should make no changes.
2. Try automatic reuse, copies and references for Antigravity. Change an entry by hand, pause a single Skill and change the source while a preview is open. Live references expose edits immediately, so reserve them for trusted, unpinned sources. The generated paths belong only in the client's configuration and private state.
3. Give ZCode a matching shared Skill, then a divergent one. Try creating a first native MCP server with a populated fallback, and removing the last native server with that same fallback. Conflicts must stop all writes. Use distinct service names across scopes until precedence is verified for each client version.
4. Run source tests on Python 3.11–3.13 on Linux, macOS and Windows. Compare two clean builds. Install the wheel on all three systems and the source distribution on Linux. Inspect each available client using synthetic fixtures in isolation. Record skipped or unverified behavior in the acceptance record.
5. Review both language editions and the exact released files for private content. Verify the annotated tag, CI identity, package contents and checksums before publication. Read back both public channels and the bilingual release text.

T1 and T2 precede the adapters. A1, A2, Z1 and M1 feed the combined V1 tests. V2 requires the same candidate to pass V1 and the package checks. The existing workspace and ledger formats remain in use.

## Safety and migration

Antigravity App 2.36.0 and CLI 1.5.16 added user-level `~/.agents/skills/` discovery. A same-name Skill under `~/.gemini` takes precedence. See the [release history](https://antigravity.google/docs/changelog/). Test a five-target preview with matching Skills and verify that it plans one shared copy and one Claude copy. Existing shared copies require neither a new file nor a discovery manifest. Keep explicit copy mode for older clients.

- The target IDs are `antigravity` and `zcode`. Reject unknown, duplicate or empty manifest selections. Target selection controls writes. Other clients can still see shared files after a scoped operation or pause.
- Recheck the full reference folder before writing, including changes to excluded files and links. If a new file or link appears **after** application, Antigravity can read it without consulting skillferry. Test that the next preview refuses an unsafe reference. Pausing a reference withdraws the entry only. Test switching between copies and references in both directions as transactions by interrupting each and comparing the original files, source and ledger.
- For both new clients, prefer an existing private copy and warn about shared copies. Never claim a reused file. Recheck its bytes on every preview. Report divergence and propose a private copy if the shared file disappears. Preserve disabled services. Test empty and missing server tables. Stop client tests at a sign-in or trust prompt.
- Before changing versions, back up the workspace, client files and ownership ledger together. To return to 0.2.0, save intervening edits and restore all three from the same snapshot, including any previously absent files. Removing new fields alone leaves client changes in place.

## Scope and references

This release manages user-level files. Project settings, accounts, session data, trust decisions, plugin installation and externally hosted agents stay outside the write scope. Import from existing clients remains limited to Codex and Claude Code. HTTP and SSE connections require manual setup.

Consult the Antigravity [discovery](https://antigravity.google/docs/customization-discovery/), [rules](https://antigravity.google/docs/rules/) and [MCP](https://antigravity.google/docs/mcp/) guides and the ZCode [Skill](https://zcode.z.ai/en/docs/skill), [Agent](https://zcode.z.ai/en/docs/agents) and [MCP](https://zcode.z.ai/en/docs/mcp-services) guides. Client settings and behavior can change independently of skillferry.
