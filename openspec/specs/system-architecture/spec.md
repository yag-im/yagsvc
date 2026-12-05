# system-architecture Specification

## Purpose
Defines the architecture of the yag platform service ("yagsvc"): its components and their responsibilities, the data
each component owns, the internal interfaces through which components collaborate, the permitted dependencies, the
external systems it integrates with, and the deployment-level constraints. Behavior of each component is specified
in its own capability spec; this spec defines how they fit together.

## Requirements
### Requirement: Single deployable service
The system SHALL be delivered as one deployable service that exposes one HTTP API (see `api-error-contract`) and
persists all its data in one PostgreSQL database accessed with a single database credential (see
`data-persistence`).

#### Scenario: One deployment
- **WHEN** the platform operator deploys the service
- **THEN** a single service image serves every operation listed in the operations contract

### Requirement: Component decomposition
The system SHALL consist of the components in the Components contract. Each component SHALL implement exactly the
responsibilities and API operations assigned to it there, and SHALL be specified by the capability spec named in that
contract.

#### Scenario: Ownership of an operation
- **WHEN** a client calls `POST /sessions/{session_id}/stats`
- **THEN** the Telemetry component handles it, not the Sessions component

### Requirement: Data ownership
Each persistent entity SHALL be created, modified and deleted only by its owning component as listed in the
Components contract. Other components MAY read an entity only through the read interfaces in the Internal
Interfaces contract.

#### Scenario: Catalog reads profiles
- **WHEN** the Catalog needs a user's date of birth for age filtering
- **THEN** it obtains it through `GetUserProfile` and never modifies the user

### Requirement: Permitted dependencies
A component SHALL depend only on the components listed as its dependencies in the Components contract, and only via
the interfaces in the Internal Interfaces contract. The Platform component SHALL be usable by all components and
SHALL NOT depend on any domain component.

#### Scenario: No back-dependency from accounts
- **WHEN** the Accounts component is changed
- **THEN** no change to Sessions, App Launch or Container Orchestration is needed, because Accounts depends on none
  of them

### Requirement: Shared unit of work
All internal interface calls made while handling one API request SHALL participate in that request's unit of work, so
that the persistence semantics defined in `data-persistence` apply to the request as a whole.

#### Scenario: Session creation spans components
- **WHEN** `POST /sessions/create` runs an app through App Launch and Container Orchestration
- **THEN** reads of sessions and nodes and the update of the session's container happen in the same unit of work as
  the request

### Requirement: Stateless instances
Service instances SHALL keep no authoritative state between requests; only caches of external credentials and
provider metadata (IGDB access token, provider connection/lookup data) MAY be kept per instance. Multiple instances or
worker processes SHALL be able to serve requests concurrently against the same database.

#### Scenario: Two workers
- **WHEN** the service runs with two worker processes
- **THEN** a session created through one worker is visible to the other

### Requirement: No internal scheduling
The service SHALL NOT run periodic or scheduled jobs. Cluster scaling and cluster registry synchronization SHALL run
only when their API operations are invoked by an external caller; reclaiming containers that outlive their sessions
is the responsibility of an external process.

#### Scenario: Idle service
- **WHEN** no API requests arrive for an hour
- **THEN** the service performs no cluster scaling, synchronization or container cleanup

### Requirement: Concurrency through persistent invariants
Cross-request races SHALL be resolved by uniqueness invariants enforced atomically by the database (see
`data-persistence`), with the owning component recovering from a violation as its capability spec defines. Components
SHALL NOT rely on in-memory locks shared between requests or instances.

#### Scenario: Concurrent sign-ins on two instances
- **WHEN** two instances sign in the same new OAuth account at the same time
- **THEN** the database uniqueness invariant decides the winner and both requests return the same user

### Requirement: Unauthenticated API
The HTTP API SHALL NOT require caller authentication or perform authorization; every operation is available to any
caller that can reach the service. (Flagged for review: OQ-ARCH-1.)

#### Scenario: Anonymous call
- **WHEN** a request without credentials calls `POST /jukebox/cluster/scale`
- **THEN** the operation is executed

## Contracts

All contracts in this section are normative.

### Components

| Component | Responsibilities | Owns (writes) | Depends on | Spec |
|---|---|---|---|---|
| Platform | configuration, HTTP surface and error contract, health, logging/tracing, persistence access | - | - | `service-configuration`, `api-error-contract`, `service-operability`, `data-persistence` |
| Accounts | user profiles, OAuth sign-in | User, OAuthLink | - | `user-accounts` |
| Catalog | release lookup, catalog search, age filtering, auto-completion | - | Accounts, Publishing (catalog data) | `app-catalog` |
| Publishing | release registration from descriptors, game bootstrap from IGDB, media publishing | Game, Release | - | `app-release-publishing` |
| App Launch | release → container requirements, data-center preference, app run/pause/resume/stop | - | Catalog, Telemetry, Container Orchestration | `app-launch` |
| Sessions | play-session lifecycle, quota, core-conflict recovery, session queries | Session | App Launch | `play-sessions` |
| Telemetry | WebRTC stats ingestion, per-user RTT history | WebRtcStatsLog, UserRttHistory | Sessions | `streaming-telemetry` |
| Container Orchestration | node selection, core allocation, app copy, container run/pause/resume/stop, image pre-pull | - | Cluster Management, Sessions (allocations) | `container-orchestration` |
| Cluster Management | node registry, hardware model, usage/state views, provider discovery, registry sync, autoscaling, manual instances | ClusterNode | Sessions (allocations) | `cluster-management` |

### Internal Interfaces

| Interface | Provider | Consumers | Input → Output |
|---|---|---|---|
| `GetUserProfile` | Accounts | Catalog | user id → `{dob, apps_lib}` or none |
| `ReadCatalogData` | Publishing | Catalog | read-only queries over Game, Release, Company and Platform |
| `ResolveRunnableRelease` | Catalog | App Launch | release identifier → ReleaseDetails, or `app-release-not-found` |
| `GetRttHistory` | Telemetry | App Launch | user id → map region → list of RTTs (seconds), or none |
| `RunApp` / `PauseApp` / `ResumeApp` / `StopApp` | App Launch | Sessions | as the `/apps/*` operations in `app-launch` |
| `RunContainer` / `PauseContainer` / `ResumeContainer` / `StopContainer` | Container Orchestration | App Launch | as the `/jukebox` container operations in `container-orchestration` |
| `GetSession` | Sessions | Telemetry | session id → Session, or `session-not-found` |
| `ListContainerAllocations` | Sessions | Container Orchestration, Cluster Management | optional node id → list of `{node_id, container_id, cores, status, user_id, app_release_uuid}` for sessions that have a container |
| `ListNodes` / `GetNode` | Cluster Management | Container Orchestration | optional region / node id → registered jukebox nodes with hardware model |

`ListContainerAllocations` is the only source of truth for which CPU cores are in use (see OQ-ARCH-2).
Company and Platform are reference data maintained outside the service; no component writes them.

### External Systems

| System | Protocol | Used by | Purpose |
|---|---|---|---|
| PostgreSQL database | SQL | all (via Platform) | persistence |
| Jukebox node container engines | Docker Engine HTTP API v1.45 | Container Orchestration, Cluster Management | run/inspect/control app containers, pull images |
| Appstor nodes | SSH | Container Orchestration | clone app files into the user's space |
| OVH API | HTTPS REST (OVH-signed) | Cluster Management | list dedicated servers |
| OpenStack (compute, image, network) | OpenStack APIs (Keystone v3 auth) | Cluster Management | list/create/delete cloud instances |
| Twitch OAuth + IGDB API v4 | HTTPS | Publishing | game metadata |
| IGDB image CDN | HTTPS | Publishing | cover/screenshot images |
| AWS S3 | S3 API (named AWS profile) | Publishing | CDN media bucket |
| OpenTelemetry collector | OTLP (standard `OTEL_*` configuration) | Platform | traces/metrics/logs export |
| Signaling service and STUN server | not called | Container Orchestration | URIs passed to containers |

## Open Questions

- **OQ-ARCH-1 [Architecture, Security]**: The API has no authentication or authorization, including operations that
  modify user data, create/delete cloud instances and scale the cluster. Safety currently depends on network
  placement, which is not specified. Decide the trust boundary and the required caller authentication.
- **OQ-ARCH-2 [Architecture]**: Core occupancy is derived only from sessions that have a container. Containers
  started through `/apps/run` or `/jukebox/containers/run` without a session, and orphaned containers, are invisible
  to placement, usage and scale-down. Decide whether core allocation should have its own authoritative record.
- **OQ-ARCH-3 [Architecture]**: The external scheduler (scale, sync) and the external process reclaiming orphaned
  containers are required but unspecified. Define their contracts (frequency, ownership, how orphans are detected).
- **OQ-ARCH-4 [Architecture]**: The database schema (tables, enum types, constraints, triggers) is owned outside this
  service. Decide the owner and whether this spec set should become the schema's source of truth.
- **OQ-ARCH-5 [Product]**: Callers of each API group are not documented (assumed: public web API/gateway for users,
  apps, sessions; the signaling service for session start; porting tools for `/ports`; operators/scheduler for
  `/jukebox`). Confirm, especially whether the lower-level `/apps/run|pause|resume|stop` and `/jukebox/containers/*`
  operations must remain public.
- **OQ-ARCH-6 [Architecture]**: Two dependency cycles exist: Sessions → App Launch → Container Orchestration →
  Sessions (`ListContainerAllocations`) and Sessions → App Launch → Telemetry → Sessions (`GetSession`); each is
  closed only by a read-only interface. Confirm this is acceptable.

## Non-Requirements

- Programming language, web framework, ORM, validation library, HTTP server and concurrency model (threads, async)
  are not specified.
- Components MAY be modules of a single codebase; physical module layout and naming are not specified, provided
  the shared unit-of-work requirement holds.
- Internal interfaces are logical contracts; they need not be remote calls.
