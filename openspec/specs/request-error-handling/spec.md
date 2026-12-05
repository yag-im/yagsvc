# request-error-handling Specification

## Purpose

Describes yagsvc-internal error behaviour: faults that surface as generic 500s and mid-request commits that survive later failures. Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: Some invalid inputs and environment faults surface as 500
yagsvc SHALL return a generic 500 in these cases:
- an unknown runner name;
- an unknown platform slug;
- a `preferred_dcs` string that is not a valid region;
- unparseable WebRTC stats JSON;
- a reserved-core node with no other free core;
- a node with no GPU;
- an OVH server with an unknown status, flavour or region;
- an untagged image or unlabelled `jukebox_*` container while building cluster state;
- an SSH connection or authentication failure during clone;
- a cross-provider OAuth id collision.
Owner: yagsvc · [Confirmed] code paths · Evidence: yagsvc `app/service.py:240-271`, `session/stats.py:28`, `jukebox/service.py:163-183,246-274`, `jukebox/ovh_client.py:112-151`, `jukebox/container.py:71-104`, `account/service.py:76-88`. Issues: X-23, X-30, X-33, X-34, X-47.

#### Scenario: Invalid preferred DC from a client
- **WHEN** sigsvc forwards `preferred_dcs: ["mars-1"]`
- **THEN** yagsvc returns 500 after the pending session row is already committed

### Requirement: Partial commits inside yagsvc requests
A yagsvc request SHALL commit on success and roll back on exception. These steps commit mid-request, and a later failure in the same request SHALL NOT undo them:
- the pending-session insert, before placement;
- the resume path's update to `pending` with the new `ws_conn`, before `resume_app`;
- the container assignment;
- the WebRTC stats insert;
- the port game insert from IGDB;
- cluster sync, per service type.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `api/dependencies.py:16-30`, `session/repository.py:37,50,69`, `session/service.py:54-71`, `session/stats.py:54`, `port/service.py:83,177`, `jukebox/cluster_scaler.py:75`. Issues: X-38, X-44.

#### Scenario: Container run fails after the session insert
- **WHEN** `run_app` raises during `POST /sessions/create`
- **THEN** the `pending` row stays until jobs' long-pending rule deletes it (> 20 s)
