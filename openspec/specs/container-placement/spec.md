# container-placement Specification

## Purpose

Describes how yagsvc chooses a jukebox node and CPU core for a new game container, using session-derived occupancy. Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: Node occupancy is derived from sessions
For placement, scaling and the status view, yagsvc SHALL work out each node's used cores from `sessions.sessions.container`, not from Docker. Only `GET /jukebox/cluster/state` SHALL query Docker.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `jukebox/cluster.py:22-59` (`init_containers_from_sessions`).

#### Scenario: Container started outside a session
- **WHEN** a container is started via `/jukebox/containers/run` or `/apps/run`, with no session row
- **THEN** placement does not see its core, and jobs stops the container as an orphan once it is more than 30 s old

### Requirement: Node and core selection
yagsvc SHALL select a node and core as follows:
1. Consider only jukebox nodes in `preferred_dcs[0]`. An empty list gives 500. There is no fallback to other regions.
2. Order the nodes by `created_ts` ascending. Dedicated nodes have a fixed 2026-01-01, so they come before cloud nodes created later.
3. Choose the first node that has a free core and, if the app needs a GPU, a GPU model at least as good as required (P630 < UHD750 < GTX1060 < V100S < L4).
4. Pick one free core at random.

When `APP_RESERVE_ADMIN_CPU_CORE` is true, core 0 in `us-west-1` SHALL be reserved for user 0, after the node has been chosen. The flag is false in every deployed environment.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `jukebox/service.py:97-130,246-266`; infra `tofu/modules/yagsvc/main.tf:135`. Issue: X-34.

#### Scenario: GPU requirement not met
- **WHEN** an app needs `NVIDIA_L4` and the region has only Intel nodes with free cores
- **THEN** no node qualifies and yagsvc returns 503 `cluster-out-of-resources`
