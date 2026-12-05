# play-sessions Specification

## Purpose
Defines the Sessions component: the lifecycle of a user's play session, which binds a user, an app release, a
signaling (websocket) connection and, once launched, a jukebox container. Covers creation (launch or resume), the
per-user quota, activation, pausing, closing, CPU-core conflict recovery and session queries.

## Requirements
### Requirement: Session resource
Session operations SHALL represent sessions in the Session contract shape.

#### Scenario: Region by name
- **WHEN** a session's container runs in `us-east-1`
- **THEN** `GET /sessions/{id}` returns `"region": "US_EAST_1"`

### Requirement: Session states
A session SHALL be in state `pending` (created or being resumed), `active` (stream producer connected) or `paused`,
and SHALL change state only as defined in the State Transitions contract. Closed sessions SHALL be deleted rather than
kept in state `closed` (OQ-SES-4).

#### Scenario: Activation
- **WHEN** a `pending` session is started
- **THEN** its state becomes `active`

### Requirement: Per-user quota
A user SHALL have at most one session. `POST /sessions/create` SHALL fail with `sessions-quota-exceeded` when the user
has more than one session, has one session for a different release, or when creating the session violates the
one-session-per-user invariant.

#### Scenario: Second app
- **WHEN** user 5 has a session for release A and requests release B
- **THEN** the response is `sessions-quota-exceeded` with `user_id` = 5

### Requirement: Create a session
`POST /sessions/create` with a Create Session Request for a user without sessions SHALL persist a `pending` session
(new UUIDv4 id, `ws_conn` from the request with `producer_id` null, no container) before launching, run the app
through `RunApp`, record the resulting container on the session, and return `{session_id}`.

#### Scenario: First session
- **WHEN** user 5 without sessions requests a visible release
- **THEN** a `pending` session with the launched container exists and its id is returned

#### Scenario: Launch fails after reservation
- **WHEN** `RunApp` fails with `cluster-out-of-resources`
- **THEN** that problem is returned and the `pending` session without container remains (OQ-SES-1)

### Requirement: CPU core conflict recovery
When recording the container violates the one-session-per-(node, core) invariant, the service SHALL discard that
recording, stop the container through `StopApp` (logging and ignoring failures), and launch again, at most 3 launches
in total; after the third conflict it SHALL fail with `cluster-out-of-resources`, detail
`failed to allocate a free cpu core after 3 attempts`.

#### Scenario: One conflict
- **WHEN** the first launch's core was taken concurrently and the second launch gets a free core
- **THEN** the first container is stopped and the session records the second container

### Requirement: Resume a paused session
When the user's session is for the requested release, `POST /sessions/create` SHALL fail with `session-conflict` if
it is not `paused` or has no container; otherwise it SHALL persist state `pending` and `ws_conn` = request `id` and
`consumer_id` with `producer_id` null, resume the container through `ResumeApp` with the new `ws_conn`, and return
the existing `session_id`.

#### Scenario: Re-open a paused game
- **WHEN** user 5's session for release A is `paused` with a container and release A is requested
- **THEN** the same session id is returned, the session is `pending` and its container is unpaused

#### Scenario: Fast double click
- **WHEN** user 5's session for release A is `pending` or `active` and release A is requested again
- **THEN** the response is `session-conflict` with detail `found existing session in a non-paused state (id: <id>)`

### Requirement: Start a session
`POST /sessions/{session_id}/start` with a Start Session Request SHALL set the session's `ws_conn.producer_id` to the
given `producer_id` and its state to `active`, whatever its current state (OQ-SES-3), and SHALL fail with
`session-not-found` for an unknown session.

#### Scenario: Producer connects
- **WHEN** `producer_id = "p1"` is reported for a `pending` session
- **THEN** the session is `active` with `ws_conn.producer_id = "p1"`

### Requirement: Pause a session
`POST /sessions/{session_id}/pause` SHALL fail with `session-not-found` for an unknown session and with
`session-conflict` (detail `session.container is empty`) when it has no container; otherwise it SHALL pause the
container through `PauseApp`, returning its problems unchanged, and set the state to `paused`.

#### Scenario: Pause without container
- **WHEN** a `pending` session without container is paused
- **THEN** the response is `session-conflict`

### Requirement: Close a session
`POST /sessions/{session_id}/close` SHALL stop the container through `StopApp` when the session is `paused` or
`active` and has a container (logging and ignoring stop failures), then delete the session. Closing an unknown session
SHALL succeed with a warning logged.

#### Scenario: Node unreachable
- **WHEN** stopping the container fails with `docker-api-failed`
- **THEN** the session is deleted and the response is 200 `""`

#### Scenario: Pending session with container
- **WHEN** a `pending` session with a container is closed
- **THEN** the session is deleted and its container is not stopped (OQ-SES-2)

### Requirement: Session queries
The service SHALL return `{session}` for `GET /sessions/{session_id}` (else `session-not-found`) and `{sessions}`
for `GET /sessions` (optionally only sessions whose container is on `?node_id=`), and for the user, consumer and
producer listings filtered by `user_id`, `ws_conn.consumer_id` or `ws_conn.producer_id`.

#### Scenario: Sessions on a node
- **WHEN** `GET /sessions?node_id=N` is called
- **THEN** only sessions whose container runs on node `N` are returned

### Requirement: Container allocations
Sessions SHALL provide `ListContainerAllocations`, returning for every session with a container (optionally only on
one node) its node id, container id, CPU cores, state, user id and release uuid.

#### Scenario: Pending session without container
- **WHEN** a session has no container yet
- **THEN** it is not part of the allocations

## Contracts

All contracts in this section are normative.

### Session (response)

| Member | Type |
|---|---|
| `id` | string (UUIDv4) |
| `app_release_uuid` | string |
| `user_id` | integer |
| `status` | `pending` \| `active` \| `paused` \| `closed` |
| `ws_conn` | `{id: string, consumer_id: string, producer_id: string \| null}` |
| `container` | `{id: string, node_id: string, region: "EU_CENTRAL_1" \| "US_EAST_1" \| "US_WEST_1", cpuset_cpus: [integer]}` \| null |
| `updated` | date-time with `+00:00` offset |

`ws_conn.id` is a unique websocket connection id (used as a sticky-session cookie value); `consumer_id` is the peer id
of the party receiving the stream; `producer_id` is the peer id of the streaming container.

### Create Session Request (open)

`{app_release_uuid: string, user_id: integer, ws_conn: {id: string, consumer_id: string}, preferred_dcs: [string] |
null}` (`preferred_dcs` defaults to []); response `{session_id: string}`.

### Start Session Request (open)

`{ws_conn: {id: string, consumer_id: string, producer_id: string}}`; only `producer_id` is used.

### Session Listings

`GET /sessions/{session_id}` → `{session: Session}`; `GET /sessions[?node_id=]`,
`GET /sessions/users/{user_id}/sessions`, `GET /sessions/consumers/{consumer_id}/sessions`,
`GET /sessions/producers/{producer_id}/sessions` → `{sessions: [Session]}`.

### State Transitions

| From | Event | To |
|---|---|---|
| - | create (new) | `pending` without container, then with container |
| `paused` with container | create for the same release (resume) | `pending` |
| any | start | `active` |
| any, with container | pause | `paused` |
| any | close | deleted |

### Session Conflict Details

| Case | `detail` |
|---|---|
| same release, not paused | `found existing session in a non-paused state (id: <session id>)` |
| same release, paused without container | `found paused session without a container (id: <session id>)` |
| pause without container | `session.container is empty` |

## Open Questions

- **OQ-SES-1 [Product]**: A failed launch or resume leaves the session `pending` (without container, or with a
  paused container), which blocks the user (`session-conflict` for the same release, `sessions-quota-exceeded` for
  others) until the session is closed. Decide whether failures must remove or roll back the session.
- **OQ-SES-2 [Product]**: Closing a `pending` session that has a container deletes it without stopping the
  container, relying on an external orphan reclaimer (OQ-ARCH-3). Decide whether close must always stop the
  container.
- **OQ-SES-3 [Product]**: Start and pause do not check the current state (e.g. a `paused` session can be started
  without being resumed). Decide the allowed transitions.
- **OQ-SES-4 [Product]**: State `closed` exists but is never used. Decide whether to keep closed sessions.
- **OQ-SES-5 [Product]**: The quota of one session per user is a fixed rule; an implementation note anticipates a
  quota service. Confirm.
- **OQ-SES-6 [Architecture]**: Session containers report the region by name (`US_EAST_1`) while App Launch,
  Container Orchestration and Telemetry use the value (`us-east-1`). Decide whether to unify.
- **OQ-SES-7 [Architecture]**: Session requests are "open" (unknown members ignored), unlike the closed `/apps`
  and `/users` requests. Decide.
- **OQ-SES-8 [Product]**: The start operation is assumed to be called by the signaling service once the streaming
  container connects; confirm the caller.

## Non-Requirements

- The UUID generation library and the way the core-conflict violation is detected are not specified, provided the
  invariant is enforced atomically.
