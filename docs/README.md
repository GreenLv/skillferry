# Documentation index

Start with the bilingual root READMEs ([English](../README.md) / [简体中文](../README.zh-CN.md)). This index routes detailed operation, security, migration, contribution, release, and acceptance documents by role.

## Reading paths

| You are… | Read in this order |
| --- | --- |
| New user evaluating skillferry | [README](../README.md) → [PORTABILITY_CONTRACT](PORTABILITY_CONTRACT.md) → [COMPARISON](COMPARISON.md) |
| Security reviewer / cautious user | [THREAT_MODEL](THREAT_MODEL.md) → [SECURITY.md](../SECURITY.md) → the acceptance records |
| Contributor / adapter author | [CONTRIBUTING.md](../CONTRIBUTING.md) → [AGENT_MATRIX](AGENT_MATRIX.md) → [acceptance/](acceptance/) |
| Developer or tester planning work | [Development plan](DEVELOPMENT_PLAN.md) for 0.2.0 tasks, dependencies, and acceptance criteria |

## Documents

| Document | Contents |
| --- | --- |
| [PORTABILITY_CONTRACT.md](PORTABILITY_CONTRACT.md) | What the five grades promise, overlay merge order, ownership/conflict rules, secret handling, exit codes |
| [THREAT_MODEL.md](THREAT_MODEL.md) | Private data, export checks, file permissions and recovery limits |
| [AGENT_MATRIX.md](AGENT_MATRIX.md) | Per-target loading paths (where each asset lands) and the evidence behind every grade |
| [COMPARISON.md](COMPARISON.md) | Measured landscape comparison; what we can and cannot claim about competitors |
| [Upgrade and recovery](UPGRADE.md) | Reconcile previous settings and restore files and the ledger |
| [Legacy migration](MIGRATION.md) | Convert an older profile bundle to a draft workspace |
| [0.2.0 release notes](releases/0.2.0.md) | Features and upgrade considerations in both languages |
| [0.2.0 acceptance](acceptance/release-0.2.0.md) | Test coverage by task, packages and platform scope |
| [0.1.0 acceptance](acceptance/release-0.1.0.md) | Historical release and validation results |

Acceptance records are maintained in English. See also the [Chinese documentation](zh-CN/README.md) and [changelog](../CHANGELOG.md).
