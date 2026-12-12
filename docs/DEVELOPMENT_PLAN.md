# skillferry 0.2.0 development and acceptance plan

[简体中文](zh-CN/DEVELOPMENT_PLAN.md) · [Documentation index](README.md)

Protect user content and secrets first. Then let users sync individual Skills with their dependencies and give adapter authors a way to verify compatibility. All three groups ship together in one release. The table sets acceptance criteria. Record results separately.

| Group | User outcome | Completion criteria |
| --- | --- | --- |
| A | Export safely, preview changes, keep existing content on conflict, and recover from a failed write | A1–A6 pass regression tests, including upgrades and recovery with older workspaces |
| B | Sync selected Skills with their dependencies, pause them, and restore them | B1–B4 pass with unrelated assets and ownership records unchanged |
| C | Evaluate a new target, verify source versions, and tell file parity from client loading | C1–C3 have separate evidence and the capability matrix reflects verified behavior |

Use the [portability contract](PORTABILITY_CONTRACT.md) and [threat model](THREAT_MODEL.md) to guide implementation. Use synthetic data and isolated directories for examples and tests. Follow the [security policy](../SECURITY.md) for private handling of unresolved security issues. Public plans describe expected behavior and acceptance criteria.

## A · Protect user data

Start each change with a regression test. Prioritize A1–A4. A2 and A3 determine which changes may proceed. A4 rechecks those decisions before writing. A5 applies the same checks to each adapter, and A6 covers the full CLI workflow. Module paths below are relative to [src/skillferry/](../src/skillferry/).

### A1 · Export and sensitive data

- Align file selection and content review across `cli.py`, `secrets.py`, and `importers/`. Build one list of approved files before copying. Exclude secret files referenced by any configuration layer, private overrides, and runtime files. Stop the export and explain any unresolved safety decision.
- During preview, check reference syntax and source availability only. Flag comparisons that require secret values and finish them before `apply` writes anything. Report the field and corrective action without echoing its value. For pending comparisons, `doctor` reports unknown and `doctor --strict` exits `1` unless a known conflict takes precedence. Complete verification under the apply lock before backup. Require explicit resolution if rotation prevents proving that the old value still matches.
- **Acceptance tests** use a synthetic value with no recognizable credential pattern. Check exports, errors, JSON, logs, the ledger, and redacted backups for that value. A rejected export must leave no partial output. Valid references must survive unchanged.

### A2 · Workspace configuration

- Preserve explicit MCP registry and extension manifest paths in `workspace.py`. After merging overlays in the documented order, validate fields, types, target names, and secret references again. Show which layers affected the plan without exposing private values.
- **Acceptance tests** cover default paths, custom paths, and multiple overlays. A missing declared manifest, misspelled target, or invalid type must stop planning before any deletion is proposed. Existing services and ledger entries must survive unchanged.

### A3 · Shared files and instruction blocks

- In `planner.py`, `state.py`, and `render/`, bind ownership to the workspace and physical destination before grouping requests. A change of directory or profile cannot transfer deletion rights. Preserve and flag same-name blocks belonging to another workspace. Write identical content once and report conflicting content. Allow automatic deletion only when the last consumer leaves and the file still matches the ownership ledger.
- Compare each block with its last recorded state and its source. Preserve blocks owned by other workspaces and the original text outside managed blocks. Updates and deletions involving local edits need stable conflict IDs and applicable resolution options.
- **Acceptance tests** start with Codex and DSH sharing a synthetic Skill. Remove one target and verify that the other retains the file with the expected contents. Repeat with reversed target order, a single selected target, and edited or removed instruction blocks. Unresolved conflicts must return `3` without writes.

### A4 · Writes, backups, and recovery

- In `io_ops.py`, serialize writes to the same resource. Recheck sources, destinations, and ledger state before applying a plan. If anything changed during confirmation, stop and require a fresh plan.
- Distinguish backups by managed root and relative path. Store original permissions separately for restoration. Restrict raw backups to `0600` on systems with POSIX permissions and verify Windows access controls separately. Identify any item that could not be restored.
- **Acceptance tests** cover duplicate filenames in different directories, similar names, concurrent edits, and multiple targets. Inject failures during writes and ledger persistence. Check original bytes, permissions, ledger contents, and removal of newly created files. Simulate a failed restore and verify that the report identifies incomplete recovery.

### A5 · MCP adapters

| Target | Implementation | Acceptance scenario |
| --- | --- | --- |
| Codex | Merge only owned fields and preserve other settings and comments | Changing arguments preserves timeouts. An existing HTTP service with the same name as a proposed stdio service causes a conflict |
| Claude Code | Locate the user-level MCP file per the [capability matrix](AGENT_MATRIX.md). Share that logic across import and apply, independently of the Skill directory | Import, apply, and reimport with default and custom directories. Preserve both files and request a decision when old and new locations both contain settings |
| DSH | Identify previously managed entries from the old ledger before computing additions and removals | Add a second service, then remove one. Preserve surrounding text and report collisions with handwritten entries |

Use independent fixtures to verify where `adapters/` write and where supported `importers/` read. A round trip can pass when both use the same incorrect location. For each target, cover initial adoption, preservation of handwritten settings, a repeat run with no changes, and conflicts on removal.

### A6 · CLI and upgrades

- Cover text and JSON output for `plan`, `apply`, `doctor`, and `status`. With `--json` in noninteractive use, success, no changes, conflicts, and errors must each produce one JSON document on standard output. Check exit codes per command.
- Exercise upgrades with a 0.1.0 workspace and an existing ledger. Keep files and request a decision when older records leave ownership uncertain. Retain a recoverable copy before any ledger conversion.
- **Acceptance tests** require an empty change list after a successful first apply. Verify that `doctor` returns `0` for parity, `2` for safe changes, `3` for conflicts, and `1` for configuration errors. Restore the previous data and compare it with the starting state.

## B · Sync selected Skills

Implement B1, B2, then B3 so the pause operation can identify dependents. B4 can start independently and uses B2 to check the resulting import. Resolve scope and dependencies before planning additions or removals.

| Task | Implementation | Acceptance criteria |
| --- | --- | --- |
| B1 Target selection | Allow per-Skill targets in the workspace. Prefer these over Skill frontmatter, then fall back to workspace defaults | Existing workspaces retain their selection. Preview explains the choice, distinguishes shared and target-specific directories, and describes visibility limits for shared locations |
| B2 Dependencies and scope | Add a repeatable `--skill` option for preview, apply, and diagnosis. Resolve all dependencies before processing them in dependency order | Handle shared dependencies once. Show the dependency chain and stop on missing, cyclic, paused, or incompatible dependencies. Leave unrelated Skills, rules, and MCP settings untouched |
| B3 Pause and restore | Keep the source and remove only managed copies that are safe to withdraw. Restore from the latest source | Block a pause when active dependents remain and explain why. Treat edited copies as conflicts. Repeating a pause or restore causes no additional writes |
| B4 Import quality | Use the same list for inspection and copying. Exclude caches and build products. Assess version digests in context and distinguish blocked, review-required, and approved content | Test synthetic caches, digests, suspicious values, and missing dependencies. Length alone cannot establish safety. Report omitted dependencies, environment settings, and target-specific rules |

### End-to-end test

Create three Skills, two of which depend on the third. Update just one, then try to pause their common dependency. The plan must explain which files change, which stay untouched, and why the pause is blocked. Remove the dependencies and verify pause, source update, and restore.

## C · Extend adapters and diagnostics

Credential distribution, session sync, automatic downloads, and management of entire client environments remain out of scope.

### C1 · Adapter tests

Provide reusable tests for destination paths, protected content, conflicts, rollback, and portability grades. Run them against all three existing adapters before evaluating another target. Support each loading claim with the evidence required by the [capability matrix](AGENT_MATRIX.md).

### C2 · Source versions

Allow a pinned version and content digest for assets supplied by the user. Hash installable files only, sorted by UTF-8 relative path bytes. Append each path and its raw file contents, each prefixed by an 8-byte big-endian length. Use `/` separators, preserve line endings, and check permissions separately. Keep the engine offline and show proposed version changes in the plan. Test matching, missing, and mismatched inputs. Preserve the installed version in the latter two cases and verify restoration of the last accepted version.

### C3 · Diagnostics

Report file parity, dependency availability, and evidence of client loading separately. Mark unverified states as unknown. Cover matching files with a missing dependency, an unavailable client, and verified loading. Preserve existing exit code meanings.

## Release acceptance for 0.2.0

- Use one candidate commit for all 13 tasks and the same verified packages for installation tests and publication. The publishing workflow verifies commit and SHA-256, then consumes the accepted wheel and source archive without rebuilding. Download and compare digests from PyPI and GitHub independently. Record tests, pass conditions, and remaining gaps for each task. Update both languages when behavior changes. Update the threat model for secret handling and the capability matrix for loading claims.
- Follow the [contribution guide](../CONTRIBUTING.md) for tests, lint, public-tree inspection, seed Skill parity, and starter workspace validation. Build audit fixtures from version-controlled files and inspect the actual distribution contents separately.
- Use the [release checklist](../skills/release-checklist/SKILL.md) for package builds, fresh installs, and rollback. Record automated checks, native macOS and Windows acceptance, and actual client loading separately. Limit capability claims to what the evidence supports.
