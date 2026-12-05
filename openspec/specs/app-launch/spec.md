# app-launch Specification

## Purpose
Defines the App Launch component: turning a catalog release into a container run request (runner, display,
color depth and hardware requirements), choosing the user's preferred data centers, and the app-level run, pause,
resume and stop operations, which delegate to Container Orchestration.

## Requirements
### Requirement: Run an app
`POST /apps/run` (and `RunApp`) with a Run App Request SHALL resolve the release through `ResolveRunnableRelease`,
build a Container Run Request per the Run Request Mapping contract, run it through `RunContainer`, and return a Run
App Response. Problems from release resolution and container orchestration SHALL be returned unchanged.

#### Scenario: Successful run
- **WHEN** a visible release is run for user 5 and the first preferred region has a free core
- **THEN** the response contains the container id, node id, region value (e.g. `us-east-1`) and the allocated core

#### Scenario: Hidden release
- **WHEN** the release is not visible
- **THEN** the response is `app-release-not-found` and no container is started

### Requirement: Runner resolution
The runner version SHALL be the release's `runner.ver` when set, else `ver` of the runner's entry in
`APP_RUNNERS_CONF`; the window system SHALL be the release's `runner.window_system` when set, else that entry's
`window_system`.

#### Scenario: Release pins a version
- **WHEN** the release has `runner.ver = "0.81"` and the runner configuration has `ver = "0.82.0"`
- **THEN** the run request uses version `0.81`

### Requirement: Display normalization
If the release's screen height is below 400 or its width below 640, both dimensions SHALL be doubled once. The color
depth SHALL be the release's `color_bits` (24 when null or 0) clamped to 16..24, and SHALL be 24 instead of 16 for
runner `wine`.

#### Scenario: Low-resolution game
- **WHEN** the release requires 320x200
- **THEN** the run request asks for 640x400

#### Scenario: 8-bit color game
- **WHEN** the release requires `color_bits = 8` with runner `dosbox`
- **THEN** the run request asks for 16 color bits

### Requirement: Hardware requirements
The run request SHALL require: the release's GPU model, if any; memory = max(release memory, runner memory, 1 GiB);
shared memory = release + runner shared memory, or none when the sum is 0; CPU = release nanocpus + runner nanocpus +
1,000,000,000 (one core).

#### Scenario: QEMU memory
- **WHEN** the `qemu` runner configuration declares `memory = 2147483648` and the release declares none
- **THEN** the run request requires 2 GiB of memory

### Requirement: Explicit data-center preference
When the Run App Request contains a non-empty `preferred_dcs`, it SHALL be used as the preference order unchanged.

#### Scenario: Caller pins a region
- **WHEN** `preferred_dcs: ["us-east-1"]` is sent
- **THEN** placement is attempted in `us-east-1` regardless of the user's RTT history

### Requirement: Computed data-center preference
Otherwise the preference SHALL come from `GetRttHistory`: without history, the `APP_DATA_CENTERS` order; with
history, each configured data center at index `i` scores `0.05 + i/1000`, each region with recorded RTTs scores the
median of its RTTs, and all scored regions are ordered by ascending score.

#### Scenario: New user
- **WHEN** a user without RTT history runs an app and `APP_DATA_CENTERS=["us-west-1","us-east-1"]`
- **THEN** the preference is `us-west-1`, `us-east-1`

#### Scenario: East coast user
- **WHEN** the user's median RTT is 0.03 s for `us-east-1` and nothing is recorded for `us-west-1`
- **THEN** the preference is `us-east-1` (0.03), `us-west-1` (0.05)

### Requirement: Pause and resume an app
`POST /apps/pause` (`PauseApp`) with a Container Reference SHALL pause the container through `PauseContainer`;
`POST /apps/resume` (`ResumeApp`) with a Container Reference and `ws_conn` SHALL resume it through `ResumeContainer`
with that `ws_conn`. Problems SHALL be returned unchanged.

#### Scenario: Resume on an unknown node
- **WHEN** `POST /apps/resume` names an unregistered node
- **THEN** the response is `node-not-found`

### Requirement: Stop an app
`POST /apps/stop` (`StopApp`) with a Container Reference SHALL stop the container through `StopContainer`, treating
`node-not-found` and `container-not-found` as already stopped (success, warning logged) and returning other problems
unchanged.

#### Scenario: Stop on a removed node
- **WHEN** `POST /apps/stop` names a node that is no longer registered
- **THEN** the response is 200 `""`

## Contracts

All contracts in this section are normative.

### Run App Request (closed)

| Member | Type | Default |
|---|---|---|
| `app_release_uuid` | string (release identifier) | required |
| `user_id` | integer | required |
| `ws_conn` | `{id: string, consumer_id: string}` (closed) | required |
| `preferred_dcs` | [region value] \| null | [] |

### Run App Response

`{container: {id: string, node_id: string, region: region value, cpuset_cpus: [integer]}}`

### Container Reference (closed)

`{container: {id: string, node_id: string}}`; for resume additionally `ws_conn: {id: string, consumer_id: string}`
(closed).

### Run Request Mapping

| Container Run Request member | Value |
|---|---|
| `app_descr.slug` | game `igdb.slug` |
| `app_descr.release_uuid` / `release_uuidv4` | release `uuid` / `uuidv4` |
| `app_descr.platform` | platform `slug` |
| `reqs.app.screen_width` / `screen_height` / `color_bits` | normalized display values |
| `reqs.app.midi` | release `midi` |
| `reqs.app.loading_duration` | release `loading_duration` |
| `reqs.container.runner` | `{name, ver, window_system}` as resolved |
| `reqs.hw` | hardware requirements; GPU model translated `INTEL_UHD_P630`→`intel-uhd-p630`, `INTEL_UHD_750`→`intel-uhd-750`, `NVIDIA_GTX_1060`→`nvidia-gtx-1060`, `NVIDIA_TESLA_V100S`→`nvidia-tesla-v100s`, `NVIDIA_L4`→`nvidia-l4` |
| `user_id`, `ws_conn` | from the request |
| `preferred_dcs` | preference order |

## Open Questions

- **OQ-LAU-1 [Product]**: A release whose runner has no `APP_RUNNERS_CONF` entry, whose platform slug is not a
  supported platform, or a `preferred_dcs` value that is not a known region currently fails with `internal-server`.
  Decide the intended problem types.
- **OQ-LAU-2 [Product]**: Caller-supplied `preferred_dcs` is honoured although an implementation comment calls it
  unsupported. Confirm callers may pin regions.
- **OQ-LAU-3 [Product]**: Regions present in a user's RTT history but absent from `APP_DATA_CENTERS` are also
  included in the computed preference. Confirm.
- **OQ-LAU-4 [Product]**: The West-to-East ordering of `APP_DATA_CENTERS` is meant to support a refinement ("do not
  go further East if the current data center is slower than the previous one") that is not implemented. Decide.

## Non-Requirements

- Whether App Launch is invoked over HTTP or in-process by Sessions is not specified beyond `system-architecture`.
