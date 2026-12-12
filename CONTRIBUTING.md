# Contributing

[简体中文](CONTRIBUTING.zh-CN.md)

Test changes with isolated directories and synthetic inputs. Keep generated files compatible with the target format and preserve unrelated user content.

## Ground rules

- No network requests in the engine. Every command is local-only.
- No resolved secrets in reports, logs, JSON output, exports, or the state
  ledger. References only.
- No grade without evidence: update
  [docs/AGENT_MATRIX.md](docs/AGENT_MATRIX.md) and the acceptance record
  before changing any `native`/`translated`/… label.
- Conflicts are never silent. New takeover paths must go through the
  ownership ledger and `--resolve`.
- Windows and macOS acceptance stay independent records; CI greenness is
  automated evidence, not native acceptance.

## Development loop

```console
$ python -m pip install -e ".[dev]"
$ python -m pytest          # everything must stay green
$ python -m ruff check .    # E, F, I, UP, B
$ python scripts/audit_public_tree.py .
$ python scripts/check_seed_skills_parity.py
$ python scripts/validate_workspace.py examples/starter-workspace
```

Every change that affects behavior needs tests; security-relevant behavior
needs negative tests (prohibited files, symlinks, path traversal, secret
leakage).

## Adding an adapter

Add the client metadata in `src/skillferry/targets.py`. Keep new clients opt-in. Verify that default commands leave their directories untouched. Run `scripts/accept_distribution.py` against both packages with isolated homes.

Implement the [Adapter interface](src/skillferry/adapters/base.py), register it in `adapters/registry.py`, and extend the [shared contract tests](tests/test_adapter_contracts.py). Specify expected paths independently and exercise adoption, preservation, repeat application, protection, removal conflicts and rollback. Record grades and actual client loading separately.

## Releasing a version

Follow the [release checklist](skills/release-checklist/SKILL.md). Set the version in `src/skillferry/__init__.py` and update both languages and release notes. Check a successful main-branch CI run, both package digests and the platform install results. Create the annotated `vX.Y.Z` tag at that commit. Dispatch `release.yml` on the tag with the registry, run ID, wheel SHA-256 and sdist SHA-256. The publishing job uploads only the verified files. Use `skillferry X.Y.Z` as the GitHub Release title. Verify the public bytes on both channels as described in the [acceptance guide](docs/acceptance/release-0.3.0.md).
