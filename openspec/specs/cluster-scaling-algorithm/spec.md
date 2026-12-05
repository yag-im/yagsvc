# cluster-scaling-algorithm Specification

## Purpose

Describes the scale-up and scale-down algorithms yagsvc runs when its cluster scale endpoint is invoked (currently not invoked in any environment). Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: Scale-up algorithm (when invoked)
When invoked, scale-up SHALL compute utilisation per region as used cores ÷ total cores, from session data. For each region above 0.95 that has at least one registered node, it SHALL create one cloud instance:
- name `jukebox{N}-{region}`, where N is one more than the highest index among all `jukebox*` OVH nodes in any region, status or environment;
- flavour `l4-90`, image `debian13-jukebox-gpu-nvidia`;
- a fixed private IP, and cloud-init `boot.env`.

It SHALL create nothing while any jukebox node is `BUILD` or `BUILDING`.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `jukebox/cluster_scaler.py:89-150`, `ovh_utils.py:71-94`. Issue: X-40.

#### Scenario: Region without nodes
- **WHEN** a region has no `cluster.nodes` rows
- **THEN** it is never scaled up

### Requirement: Scale-down algorithm (when invoked)
When invoked, scale-down SHALL delete every ACTIVE, non-dedicated `jukebox*` OpenStack instance in the project that is at least 55 minutes old and has no session with a container on it. This includes instances not yet in `cluster.nodes` and instances not created by this environment. Dedicated servers SHALL never be deleted.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `jukebox/cluster_scaler.py:144-170`. Issue: X-40; Q-16.

#### Scenario: Node holding only a pending session
- **WHEN** a cloud node's only session is still `pending` with no container recorded
- **THEN** the node counts as idle and may be deleted
