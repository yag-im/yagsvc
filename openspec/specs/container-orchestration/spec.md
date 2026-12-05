# container-orchestration Specification

## Purpose
Defines the Container Orchestration component: placing app containers on jukebox nodes, allocating CPU cores,
preparing the user's copy of the app, configuring and starting containers, controlling them (pause, resume, stop) and
pre-pulling container images. Node registry, hardware model and provider integration are defined in
`cluster-management`.

## Requirements
### Requirement: Run a container
`POST /jukebox/containers/run` (and `RunContainer`) with a Container Run Request SHALL select a node, allocate a core,
prepare the app copy, start a container per the Container Specification contract, and return a Container Run
Response.

#### Scenario: Container started
- **WHEN** a valid request is posted and a suitable node has a free core
- **THEN** the response holds the node id, its container-engine URI, its region and the container id with one core

### Requirement: Node selection
Candidates SHALL be the registered jukebox nodes (`ListNodes`) in the first region of `preferred_dcs`, ordered by
recorded creation time, oldest first. The first candidate with at least one free core that meets the GPU requirement
SHALL be chosen; other regions SHALL NOT be tried (OQ-ORC-1).

#### Scenario: Oldest node first
- **WHEN** two nodes in `us-east-1` have free cores
- **THEN** the container is placed on the node with the earlier creation time

### Requirement: GPU matching
When a GPU model is required, a node SHALL qualify only if one of its GPUs ranks at or above the required model in
the GPU Ranking contract.

#### Scenario: Insufficient GPU
- **WHEN** `nvidia-l4` is required and the region only has nodes with `intel-uhd-p630`
- **THEN** no node qualifies

### Requirement: No capacity
When no candidate qualifies, the operation SHALL fail with `cluster-out-of-resources` and start nothing.

#### Scenario: Preferred region full
- **WHEN** every node in the first preferred region is fully allocated and another region has capacity
- **THEN** the response is `cluster-out-of-resources`

### Requirement: Core allocation
A node's busy cores SHALL be the union of the cores of its entries in `ListContainerAllocations`; its free cores are
`0..cpus-1` minus busy cores. A container SHALL be pinned to exactly one core chosen uniformly at random among the free
cores, to reduce collisions between concurrent placements.

#### Scenario: Busy cores excluded
- **WHEN** a node with 8 cores has allocations on cores 0-6
- **THEN** the container is pinned to core 7

### Requirement: Administrator core
When `APP_RESERVE_ADMIN_CPU_CORE` is true, core 0 of nodes in region `us-west-1` SHALL NOT be allocated to users other
than user id 0 (OQ-ORC-4).

#### Scenario: Reserved core
- **WHEN** the setting is true and user 5 is placed on a `us-west-1` node with free cores {0, 3}
- **THEN** the container is pinned to core 3

### Requirement: Local app copy
In environment `local`, before starting the container, the service SHALL copy directory
`{APP_DATA_DIR}/apps/{slug}/{app uuid}` to `{APP_DATA_DIR}/clones/{user_id}/{slug}/{app uuid}` preserving symbolic
links, unless the destination exists. The app uuid SHALL be `release_uuidv4` when present, else `release_uuid`.

#### Scenario: Legacy release
- **WHEN** `release_uuidv4 = "u4"` and `release_uuid = "u7"`
- **THEN** the copy uses `u4` in both paths

### Requirement: Remote app clone
In other environments, before starting the container, the service SHALL run the clone command of the Appstor contract
over SSH; a non-zero exit SHALL fail with `app-clone-failed` whose `detail` contains the command, exit code, stdout
and stderr, and no container SHALL be started. Without `APP_APPSTOR_USER` it SHALL fail with `missing-setting`.

#### Scenario: Clone fails
- **WHEN** the clone command exits with code 1
- **THEN** the response is `app-clone-failed` and no container exists

### Requirement: Container specification
The container SHALL be started on the chosen node with the name, labels, image, resources, network, mount, devices,
privileges and environment defined in the Container Specification, Image Naming, Devices and Environment contracts.

#### Scenario: NVIDIA node image
- **WHEN** a `wine` 11.0 X11 app is placed on an `l4-90` node with repository prefix `ghcr.io/yag-im/jukebox`
- **THEN** the image is `ghcr.io/yag-im/jukebox/x11_gpu-nvidia_wine:11.0` and the container is privileged

### Requirement: Loading duration
The container's `LOADING_DURATION` SHALL be the base duration from the Loading Durations contract plus the request's
`reqs.app.loading_duration` (0 when null).

#### Scenario: Philips CD-i
- **WHEN** a `retroarch` app on platform `philips-cd-i` has `loading_duration = 3`
- **THEN** `LOADING_DURATION` is 15

### Requirement: Container engine access
The service SHALL control a node's containers through its container engine as defined in the Container Engine
contract. Engine errors and connection failures SHALL fail with `docker-api-failed`.

#### Scenario: Engine endpoint
- **WHEN** node `jukebox3` in `us-west-1` is used and `APP_DOCKER_API_PORT=2375`
- **THEN** the service calls `http://jukebox3-us-west-1:2375`

### Requirement: Container node resolution
`POST /jukebox/nodes/{node_id}/containers/{container_id}/pause|resume|stop` SHALL fail with `node-not-found` when
`node_id` is not a well-formed UUID or no registered node has it, and SHALL return 204 on success.

#### Scenario: Malformed node id
- **WHEN** `POST /jukebox/nodes/not-a-uuid/containers/c1/stop` is called
- **THEN** the response is `node-not-found`

### Requirement: Pause a container
Pausing SHALL fail with `container-not-found` when the container does not exist, and SHALL succeed (with a warning)
when the container is already paused.

#### Scenario: Double pause
- **WHEN** a paused container is paused again
- **THEN** the response is 204

### Requirement: Resume a container
Resuming with `{ws_conn: {id, consumer_id}}` (open) SHALL unpause the container and then start, detached and as user
`APP_JUKEBOX_CONTAINER_USER`, the stream restart command of the Jukebox Image contract with the new `ws_conn`; a
missing container SHALL fail with `container-not-found`.

#### Scenario: New signaling connection
- **WHEN** a paused container is resumed with `ws_conn {id: "w2", consumer_id: "c2"}`
- **THEN** it is unpaused and `/home/gamer/restart_streamd.sh w2 c2` is run inside it (default user)

### Requirement: Stop a container
Stopping SHALL request a graceful stop with a 5-second grace period and SHALL succeed (with a warning) when the
container no longer exists.

#### Scenario: Already gone
- **WHEN** the container no longer exists
- **THEN** the response is 204

### Requirement: Pre-pull images
`POST /jukebox/cluster/pull_image` with `{repository: string, tag: string}` (open) SHALL return 204 immediately and
afterwards pull the image concurrently on every jukebox node registered at request time; a failure on one node SHALL
be logged and SHALL NOT affect the others.

#### Scenario: One node unreachable
- **WHEN** one of three nodes is unreachable
- **THEN** the other two pull the image and the failure is logged

## Contracts

All contracts in this section are normative.

### Container Run Request (open)

| Member | Type |
|---|---|
| `app_descr` | `{slug: string, release_uuid: string, release_uuidv4: string \| null, platform: "dos" \| "mac" \| "philips-cd-i" \| "genesis-slash-megadrive" \| "win" \| "zxs" \| "amiga" \| "trs-80"}` |
| `preferred_dcs` | [region value], non-empty (OQ-ORC-3) |
| `reqs.app` | `{color_bits: integer, midi: boolean, screen_width: integer, screen_height: integer, loading_duration: integer \| null}` |
| `reqs.container.runner` | `{name: string, ver: string, window_system: "x11" \| "wayland"}` |
| `reqs.hw` | `{gpu: GPU id \| null, memory: integer bytes, memory_shared: integer bytes \| null, nanocpus: integer}` |
| `user_id` | integer |
| `ws_conn` | `{id: string, consumer_id: string}` |

### Container Run Response

`{node: {id: string, api_uri: string, region: region value}, container: {id: string, cpuset_cpus: [integer]}}`

### GPU Ranking

`intel-uhd-p630` < `intel-uhd-750` < `nvidia-gtx-1060` < `nvidia-tesla-v100s` < `nvidia-l4`. Vendor: `intel-*` →
Intel, `nvidia-*` → NVIDIA.

### Container Specification

| Aspect | Value |
|---|---|
| name | `jukebox_{user_id}_{slug}_{first 8 characters of a random UUID}` |
| labels | `app_slug` = slug, `app_release_uuid` = release uuid, `user_id` = user id (string) |
| CPU | pinned to the allocated core; CPU limit `reqs.hw.nanocpus` |
| memory | limit `reqs.hw.memory`; shared memory `reqs.hw.memory_shared` when set |
| network | host network |
| lifecycle | started detached; removed automatically when it exits |
| mount | volume `appstor0-vol`, sub-path `{user_id}/{slug}/{app uuid}`, at `APP_JUKEBOX_CONTAINER_APP_DIR`, read-write |

### Image Naming

`{APP_JUKEBOX_DOCKER_REPO_PREFIX}/{window_system}_{video_enc}_{runner name}:{runner ver}`, where `video_enc` is
`gpu-intel` or `gpu-nvidia` by the vendor of the node's first GPU.

### Devices

| Condition | Devices and privileges |
|---|---|
| always | `/dev/snd/seq` (read, write, mknod) |
| Intel node | `/dev/dri/card{APP_GPU_CARD_ID}`, `/dev/dri/renderD{APP_GPU_RENDER_DEVICE_ID}` |
| NVIDIA node | all GPUs requested; privileged |
| runner `qemu` | `/dev/kvm`; capability `SYS_ADMIN` |

### Environment

| Variable | Value |
|---|---|
| `COLOR_BITS`, `SCREEN_WIDTH`, `SCREEN_HEIGHT` | from `reqs.app` |
| `RUN_MIDI_SYNTH` | `true` or `false` from `reqs.app.midi` |
| `FPS` | `APP_FPS` |
| `LOADING_DURATION` | see Loading duration requirement |
| `MAX_INACTIVITY_DURATION` | `APP_JUKEBOX_CONTAINER_STREAMD_MAX_INACTIVITY_DURATION` |
| `SIGNALER_HOST`, `SIGNALER_URI`, `STUN_URI` | `APP_SIGNALER_HOST`, `APP_SIGNALER_URI`, `APP_STUN_URI` |
| `WS_CONN_ID`, `WS_CONSUMER_ID` | `ws_conn.id`, `ws_conn.consumer_id` |
| `GST_DEBUG` | `APP_JUKEBOX_CONTAINER_ENV_GST_DEBUG`, absent when unset |
| `DISPLAY` | X11 only: `:N` with N random in 100..50000 (OQ-ORC-7); absent for Wayland |
| `SHOW_POINTER` | X11 only: `True` for runner `wine`, else `False`; absent for Wayland |
| `NVIDIA_DRIVER_CAPABILITIES` | `all` on NVIDIA nodes; absent otherwise |

### Loading Durations

| Runner | Platform | Base seconds |
|---|---|---|
| `scummvm`, `wine` | any | 0 |
| `qemu` | any | 5 |
| `dosbox`, `dosbox-staging`, `dosbox-x` | `dos` | 2 |
| `dosbox`, `dosbox-staging`, `dosbox-x` | `win` | 5 |
| `retroarch` | `philips-cd-i` | 12 |
| `retroarch` | `trs-80` | 22 |
| `retroarch` | `zxs`, `genesis-slash-megadrive`, `amiga` | 0 |
| any other combination | | `APP_JUKEBOX_CONTAINER_STREAMD_LOADING_DURATION` |

### Container Engine

- Endpoint: `http://{node hostname}:{APP_DOCKER_API_PORT}` (hostname from `cluster-management`), Docker Engine API
  version 1.45, unauthenticated plain HTTP (OQ-ORC-8).
- Timeouts: 55 s for run, pause, unpause, stop and exec; 10 s for listing containers and image pulls.
- A pause rejected by the engine with HTTP 409 means "already paused"; a stop answered with HTTP 404 means "already
  gone".

### Jukebox Image

- Reads the Environment variables above and serves the app from the mount point.
- Provides `/home/{APP_JUKEBOX_CONTAINER_USER}/restart_streamd.sh <ws_conn id> <consumer_id>` to reconnect the
  stream to a new signaling connection after unpause.

### Appstor

- SSH to host `appstor0-{region value}` port 22 as `APP_APPSTOR_USER` with private key `APP_APPSTOR_SSH_KEY_PATH`.
- Command: `/opt/yag/appstor/clone_app.sh <user_id> <slug> <app uuid>`; exit status 0 means the user's copy exists.
- Every jukebox node provides docker volume `appstor0-vol` exposing the cloned copies at
  `{user_id}/{slug}/{app uuid}`.

## Open Questions

- **OQ-ORC-1 [Product]**: Only the first preferred region is tried; a full region yields `cluster-out-of-resources`
  even when the next preferred region has capacity. Decide whether to fall back.
- **OQ-ORC-2 [Architecture]**: Nodes without GPUs (e.g. `b2-7`, `d2-2`, `t2-le-90` as modelled) cannot be used:
  choosing one currently fails with `internal-server`. A CPU video-encoding variant (`cpu`) exists in the image naming
  scheme but is never selected. Decide.
- **OQ-ORC-3 [Product]**: An empty `preferred_dcs` currently fails with `internal-server`.
- **OQ-ORC-4 [Product]**: The administrator-core rule is fixed to region `us-west-1` and user id 0; if it leaves no
  free core, placement fails with `internal-server`. Decide scope and handling.
- **OQ-ORC-5 [Architecture]**: SSH failures other than a non-zero exit (unreachable host, authentication) currently
  fail with `internal-server` instead of `app-clone-failed`.
- **OQ-ORC-6 [Architecture]**: Appstor shard and volume are fixed to `appstor0` / `appstor0-vol` regardless of user
  or region. Define the user → appstor mapping.
- **OQ-ORC-7 [Architecture]**: Random X display numbers can collide between containers on the same host network.
  Decide on a collision-free allocation.
- **OQ-ORC-8 [Architecture, Security]**: Container engines are controlled over unauthenticated plain HTTP, and NVIDIA
  containers run privileged. Decide the security posture.
- **OQ-ORC-9 [Product]**: Exactly one core per container is a fixed rule (multi-core containers were observed to
  degrade audio). Confirm.
- **OQ-ORC-10 [Product]**: Image pre-pull reports nothing back; failures are only logged. Confirm.

## Non-Requirements

- The container-engine client library, SSH library and the concurrency mechanism of pre-pulls are not specified.
- Container registry login is not performed (see OQ-CFG-2).
