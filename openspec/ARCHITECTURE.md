# yagsvc Architecture Overview (non-normative)

This is a reader's guide. The authoritative architecture is
[specs/system-architecture](./specs/system-architecture/spec.md); behavior is defined by the capability specs. If
this document and a spec disagree, the spec wins. Open issues are indexed in
[BASELINE-REVIEW.md](./BASELINE-REVIEW.md).

## Context

```mermaid
flowchart LR
    callers["Callers (OQ-ARCH-5): web API / gateway, signaling service, porting tools, scheduler"] -->|HTTP JSON, unauthenticated| svc[yagsvc]
    svc --> pg[(PostgreSQL)]
    svc -->|Docker Engine API| nodes[Jukebox nodes]
    svc -->|SSH| appstor[Appstor nodes]
    svc -->|REST| ovh[OVH API]
    svc -->|OpenStack APIs| os[OpenStack]
    svc -->|HTTPS| igdb[Twitch OAuth / IGDB]
    svc -->|S3| s3[CDN bucket]
```

## Components and dependencies

```mermaid
flowchart TD
    Sessions --> AppLaunch[App Launch]
    AppLaunch --> Catalog
    AppLaunch --> Telemetry
    AppLaunch --> Orchestration[Container Orchestration]
    Catalog --> Accounts
    Catalog -. catalog data .-> Publishing
    Telemetry -. GetSession .-> Sessions
    Orchestration --> Cluster[Cluster Management]
    Orchestration -. ListContainerAllocations .-> Sessions
    Cluster -. ListContainerAllocations .-> Sessions
```

Dotted edges are read-only interfaces; two of them close dependency cycles (OQ-ARCH-6). Every component uses the
Platform (configuration, API/error contract, operability, persistence).

## Capability map

| Component | Specs |
|---|---|
| Platform | [service-configuration](./specs/service-configuration/spec.md), [api-error-contract](./specs/api-error-contract/spec.md), [service-operability](./specs/service-operability/spec.md), [data-persistence](./specs/data-persistence/spec.md) |
| Accounts | [user-accounts](./specs/user-accounts/spec.md) |
| Catalog | [app-catalog](./specs/app-catalog/spec.md) |
| Publishing | [app-release-publishing](./specs/app-release-publishing/spec.md) |
| App Launch | [app-launch](./specs/app-launch/spec.md) |
| Sessions | [play-sessions](./specs/play-sessions/spec.md) |
| Telemetry | [streaming-telemetry](./specs/streaming-telemetry/spec.md) |
| Container Orchestration | [container-orchestration](./specs/container-orchestration/spec.md) |
| Cluster Management | [cluster-management](./specs/cluster-management/spec.md) |

## Key flow: starting a game

```mermaid
sequenceDiagram
    participant C as Caller
    participant S as Sessions
    participant L as App Launch
    participant O as Container Orchestration
    participant N as Node engine
    participant A as Appstor
    C->>S: POST /sessions/create
    S->>S: quota check, persist pending session
    S->>L: RunApp
    L->>L: ResolveRunnableRelease, GetRttHistory, build run request
    L->>O: RunContainer
    O->>O: ListNodes + ListContainerAllocations, pick node and core
    O->>A: clone_app.sh (non-local)
    O->>N: start container (one pinned core)
    S->>S: record container (core uniqueness; up to 3 launches)
    S-->>C: {session_id}
    Note over C,S: later, the signaling side calls POST /sessions/{id}/start
```

## Spec conventions

- `## Requirements` hold verifiable behavior (`SHALL`) with scenarios.
- `## Contracts` hold normative schemas, tables and external protocols referenced by requirements.
- `## Open Questions` (`OQ-<AREA>-<n>`, tagged `[Product]` or `[Architecture]`) record where intended behavior could
  not be determined; the current behavior is described there and is not a requirement.
- `## Non-Requirements` list implementation characteristics that are deliberately not required.
