# Specification Review Register

Index of all open questions in the spec set (77). Each entry is defined, with its current observed behavior, in the
linked spec. Resolve an entry by deciding the intended behavior and recording it through an OpenSpec change that
updates the spec (adding or changing requirements and removing the open question).

## Priority 1: security and data integrity

| ID | Spec | Topic |
|---|---|---|
| OQ-ARCH-1 | [system-architecture](./specs/system-architecture/spec.md) | API has no authentication/authorization |
| OQ-ORC-8 | [container-orchestration](./specs/container-orchestration/spec.md) | unauthenticated container engines; privileged NVIDIA containers |
| OQ-SES-1 | [play-sessions](./specs/play-sessions/spec.md) | failed launch/resume leaves a blocking `pending` session |
| OQ-SES-2 | [play-sessions](./specs/play-sessions/spec.md) | closing a `pending` session leaks its container |
| OQ-ARCH-2 | [system-architecture](./specs/system-architecture/spec.md) | core occupancy derived only from sessions |
| OQ-CLU-1 | [cluster-management](./specs/cluster-management/spec.md) | scale-down deletes unregistered/foreign instances without draining |
| OQ-CLU-8 | [cluster-management](./specs/cluster-management/spec.md) | sync unregisters nodes in transient states |
| OQ-DATA-1 | [data-persistence](./specs/data-persistence/spec.md) | invariants enforced by an external, unverified DDL |
| OQ-PUB-3 | [app-release-publishing](./specs/app-release-publishing/spec.md) | non-atomic release upsert |
| OQ-ACC-1 | [user-accounts](./specs/user-accounts/spec.md) | provider user id unique across providers |

## Priority 2: architecture and ownership

| ID | Spec | Topic |
|---|---|---|
| OQ-ARCH-3 | [system-architecture](./specs/system-architecture/spec.md) | external scheduler and orphan reclaimer contracts |
| OQ-ARCH-4 | [system-architecture](./specs/system-architecture/spec.md) | database schema ownership |
| OQ-ARCH-5 | [system-architecture](./specs/system-architecture/spec.md) | callers of each API group |
| OQ-ARCH-6 | [system-architecture](./specs/system-architecture/spec.md) | dependency cycles via read interfaces |
| OQ-ORC-6 | [container-orchestration](./specs/container-orchestration/spec.md) | fixed appstor shard and volume |
| OQ-ORC-7 | [container-orchestration](./specs/container-orchestration/spec.md) | X display collisions |
| OQ-CLU-7 | [cluster-management](./specs/cluster-management/spec.md) | dedicated-node preference via placeholder time |
| OQ-CLU-11 | [cluster-management](./specs/cluster-management/spec.md) | environment isolation of provider nodes |
| OQ-SES-6, OQ-DATA-6 | [play-sessions](./specs/play-sessions/spec.md) | region by name vs by value |
| OQ-DATA-2, OQ-DATA-3, OQ-DATA-4, OQ-DATA-5 | [data-persistence](./specs/data-persistence/spec.md) | timestamp maintenance, unused history table, RTT row uniqueness, JSON null |
| OQ-CFG-1, OQ-CFG-2, OQ-CFG-4 | [service-configuration](./specs/service-configuration/spec.md) | engine option pass-through, unused registry credentials, environment values |
| OQ-OPS-1, OQ-OPS-2 | [service-operability](./specs/service-operability/spec.md) | suppressed access logs, exporter configuration |
| OQ-API-1, OQ-API-2, OQ-API-3 | [api-error-contract](./specs/api-error-contract/spec.md) | validation code vocabulary, response styles, `instance` |
| OQ-TEL-3 | [streaming-telemetry](./specs/streaming-telemetry/spec.md) | lost RTT updates under concurrency |
| OQ-PUB-2 | [app-release-publishing](./specs/app-release-publishing/spec.md) | genre id type |
| OQ-ORC-2, OQ-ORC-5 | [container-orchestration](./specs/container-orchestration/spec.md) | GPU-less nodes, unmapped SSH failures |
| OQ-CLU-6 | [cluster-management](./specs/cluster-management/spec.md) | unknown provider values |
| OQ-SES-7 | [play-sessions](./specs/play-sessions/spec.md) | open vs closed request objects |

## Priority 3: product behavior to confirm

| ID | Spec | Topic |
|---|---|---|
| OQ-SES-3, OQ-SES-4, OQ-SES-5, OQ-SES-8 | [play-sessions](./specs/play-sessions/spec.md) | unchecked transitions, unused `closed`, fixed quota, start caller |
| OQ-ORC-1, OQ-ORC-3, OQ-ORC-4, OQ-ORC-9, OQ-ORC-10 | [container-orchestration](./specs/container-orchestration/spec.md) | no region fallback, empty preference, admin core, one core, pre-pull feedback |
| OQ-CLU-2, OQ-CLU-3, OQ-CLU-4, OQ-CLU-5, OQ-CLU-9, OQ-CLU-10 | [cluster-management](./specs/cluster-management/spec.md) | scale-up scope, `eu-central-1`, `t2-le-90` GPU, manual appstor, partial state, usage metric |
| OQ-LAU-1, OQ-LAU-2, OQ-LAU-3, OQ-LAU-4 | [app-launch](./specs/app-launch/spec.md) | unmapped runner/platform/region, caller-pinned regions, extra regions, East-bound refinement |
| OQ-CAT-1, OQ-CAT-2, OQ-CAT-3, OQ-CAT-4, OQ-CAT-5, OQ-CAT-6, OQ-CAT-7 | [app-catalog](./specs/app-catalog/spec.md) | missing references, auto-complete filters, paging bounds, identifiers, ESRB ids, `apps_lib`, null ordering |
| OQ-PUB-1, OQ-PUB-4, OQ-PUB-5, OQ-PUB-6, OQ-PUB-7 | [app-release-publishing](./specs/app-release-publishing/spec.md) | descriptor identity, hardware reqs, replaced companies/refs, publish scope, callers |
| OQ-ACC-2, OQ-ACC-3, OQ-ACC-4, OQ-ACC-5 | [user-accounts](./specs/user-accounts/spec.md) | nullable fields, default `dob`, user lifecycle, token refresh |
| OQ-TEL-1, OQ-TEL-2, OQ-TEL-4 | [streaming-telemetry](./specs/streaming-telemetry/spec.md) | RTT statistic, invalid input, submitter |
| OQ-CFG-3 | [service-configuration](./specs/service-configuration/spec.md) | runner GPU key |

## Recurring theme: unspecified failures

Several open questions (OQ-CAT-1, OQ-CAT-3, OQ-LAU-1, OQ-ORC-2, OQ-ORC-3, OQ-ORC-4, OQ-ORC-5, OQ-CLU-6, OQ-TEL-2,
OQ-ACC-1, OQ-ACC-2) concern inputs or states for which the current system returns a generic `internal-server`
problem. The specs deliberately do not require that outcome; each needs an explicit problem type or validation rule.
