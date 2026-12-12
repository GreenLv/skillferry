---
name: setup-skillferry
description: Install, verify, and re-apply a portable skillferry workspace across Codex, Claude Code, DeepSeek Harness, Antigravity and ZCode Agent on macOS, Windows, and Linux.
---

# setup-skillferry

Use a portable definition of Skills, rules and MCP templates. Keep
client settings and backups private. Check what a client actually loads
separately from file installation.

## When to use

- Installing skillferry on a new machine or after a reinstall.
- Adding a new agent (target) to an existing workspace.
- Diagnosing `skillferry doctor` exit codes 1/2/3.
- Deciding whether an asset belongs in the workspace or stays machine-local.

## Workflow

1. **Install**: `pipx install skillferry` (or `python -m pip install skillferry`).
   Confirm with `skillferry --version`.
2. **Create or fetch a workspace**: `skillferry init my-workspace`, or clone the
   private Git repository that holds your workspace definition.
3. **Preview** with `skillferry plan --target codex` for a Codex-only setup.
   Repeat `--target` for additional clients and keep the same selection throughout.
   Without `--target`, inspect `sync_targets` in the base manifest. The fallback is
   Codex, Claude Code and DSH. Use `--skill NAME` for one Skill
   and its dependencies. Read the portability
   grade for every asset — `native`, `translated`, `degraded`, `manual`,
   `unsupported` — and resolve every conflict before applying.
4. **Apply** with `skillferry apply --target codex` for the example above. The tool backs up every changed file
   (recoverable under the local state directory) and writes only files it
   owns, tracked in a per-path hash ledger.
5. **Verify** with `skillferry doctor --target codex`. Exit 0 means no known
   changes. Exit 1 means an error, 2 means pending changes, and 3 means a
   conflict. With `--strict`, pending secret checks also give exit 1 unless a
   conflict takes precedence. Check actual client discovery separately.
6. **Review** the shareable export for personal material before committing
   any portable definitions. Repeat the same scoped preview on other machines.

## Add Antigravity or ZCode Agent

Run `skillferry plan --target antigravity --target zcode --skill NAME`.
Replace `NAME` with a Skill folder name. Check existing target filters on
the Skill and its dependencies. The default `auto` mode can reuse the same
`~/.agents/skills/` folder without creating a second copy. Check the client
list for conflicting private copies. Use `antigravity_mode = "copy"` under
`[skills]` for versions before Antigravity App 2.36.0 or CLI 1.5.16.
A live Antigravity reference exposes all future source changes. Use it
only for trusted, unpinned Skills.

## Rules of thumb

- Anything a machine owns (auth, sessions, caches, sqlite state, absolute
  machine paths) never belongs in the workspace. `[protect]` exists to make
  that refusal explicit.
- Secrets are references, not values: MCP env entries are
  `secret:env/NAME` or `secret:file/PATH`. Each machine supplies the real
  values locally; the shareable export (`skillferry export <destination>`)
  never expands them.
- The workspace is target-neutral. Use `overlays/platform/*.toml` for OS
  differences and `overlays/target/*.toml` for agent differences — never
  fork the workspace per agent.

## See also

- `skillferry import --from codex|claude` to draft a workspace from an
  existing agent setup.
- `skillferry migrate --from codex-profile-sync <bundle>` for the legacy
  bundle format.
- Repo docs: `docs/AGENT_MATRIX.md`, `docs/PORTABILITY_CONTRACT.md`,
  `docs/THREAT_MODEL.md`.
