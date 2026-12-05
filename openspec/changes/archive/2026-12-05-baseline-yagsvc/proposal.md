# Proposal: Baseline yagsvc repo-local specs

## Why

yag.im keeps shared architecture and cross-service contracts in the OpenSpec store `yag-specs`, which this repository references. This change gives `yagsvc` its own baseline for behaviour that only `yagsvc` owns. The requirements move unchanged from the store (store change `move-repo-internal-requirements`), so each one exists in exactly one place.

## What Changes

- Add 10 requirements describing current `yagsvc`-internal behaviour, including known defects. Those defects cite `X-nn` from the store's `ISSUES.md`.
- No code changes.

## Capabilities

### New Capabilities

- `domain-structure`: Describes how yagsvc is structured internally (domains, request-scoped DB session) and which tables its code writes at runtime.
- `container-placement`: Describes how yagsvc chooses a jukebox node and CPU core for a new game container, using session-derived occupancy.
- `cluster-scaling-algorithm`: Describes the scale-up and scale-down algorithms yagsvc runs when its cluster scale endpoint is invoked (currently not invoked in any environment).
- `catalog-query`: Describes how yagsvc filters catalogue search results by the requesting user's age mode.
- `port-ingestion`: Describes how yagsvc ingests an app release from a ports YAML descriptor, including IGDB lookups and commit behaviour.
- `request-error-handling`: Describes yagsvc-internal error behaviour: faults that surface as generic 500s and mid-request commits that survive later failures.

### Modified Capabilities

None.

## Impact

- Specs only. Store capabilities relevant to `yagsvc` remain in `yag-specs`; use `openspec list --specs --store yag-specs` to see them.
