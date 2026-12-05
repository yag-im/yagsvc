# data-persistence Specification

## Purpose
Defines the persistent domain data model, the existing PostgreSQL database layout the service must use, the integrity
invariants the database enforces, and the unit-of-work semantics of API operations. Business rules over the data are
specified by the owning components (see `system-architecture`).

## Requirements
### Requirement: Existing database layout
The service SHALL persist its entities in the existing PostgreSQL database using exactly the schemas, tables, columns
and enum types in the Data Model contract, and SHALL NOT create, migrate or alter any schema object.

#### Scenario: Missing schema
- **WHEN** the database lacks the `sessions` schema
- **THEN** the service does not create it, and operations that need it fail with an `internal-server` problem

### Requirement: Unit of work
Each API operation SHALL run as one unit of work: its changes SHALL be persisted together when it succeeds and
discarded when it fails, except for the persisted intermediate steps that component specs explicitly define.

#### Scenario: Failed patch
- **WHEN** `PATCH /users/1` fails after applying the first field
- **THEN** no field of user 1 is changed

### Requirement: Persisted intermediate steps
Only these steps SHALL be persisted before their operation completes: the pending session reservation and the resume
preparation in `play-sessions`; the game record bootstrapped from IGDB in `app-release-publishing` (OQ-PUB-3); and
each service type's registry update in `cluster-management`.

#### Scenario: Launch failure after reservation
- **WHEN** `POST /sessions/create` reserves a pending session and the app launch then fails
- **THEN** the pending session remains persisted

### Requirement: Integrity invariants
The database SHALL enforce the invariants in the Invariants contract atomically, and components SHALL treat a
violation as the outcome specified in their capability spec.

#### Scenario: Concurrent session creation for one user
- **WHEN** two requests insert a session for the same user concurrently
- **THEN** exactly one insert succeeds

### Requirement: Time values
Timestamps SHALL be stored in UTC without time-zone information, and SHALL be presented in API responses as ISO 8601
date-times (session `updated` with an explicit `+00:00` offset).

#### Scenario: Session timestamp
- **WHEN** a session's `updated` value is 2026-12-03 03:00:00 UTC
- **THEN** the API returns `2026-12-03T03:00:00+00:00`

### Requirement: Absent JSON values
When the service writes the `games.games` record bootstrapped from IGDB, attributes without a value SHALL be omitted
(stored as SQL `NULL`), and a release without localized media assets SHALL store SQL `NULL` in
`games.releases.media_assets`, never a JSON `null` document.

#### Scenario: Release without localized media
- **WHEN** a release is registered without `media_assets`
- **THEN** `games.releases.media_assets IS NULL` holds

## Contracts

All contracts in this section are normative. Column types are PostgreSQL types; "PK" is the primary key; JSON
document shapes are defined by the owning component spec.

### Data Model: `accounts` (owner: Accounts)

| Table | Column | Type | Notes |
|---|---|---|---|
| `users` (User) | `id` | bigint PK | generated |
| | `email` | text null | |
| | `name` | text null | |
| | `tz` | text | database default `UTC` |
| | `apps_lib` | jsonb null | `{favorite_games: [int], recently_played_games: [int]}` (release ids) |
| | `dob` | date | database default: current date |
| | `is_active` | boolean | database default `TRUE` |
| `flask_dance_oauth` (OAuthLink) | `id` | bigint PK | generated |
| | `provider` | varchar(50) | |
| | `provider_user_id` | varchar(256) null | unique (constraint `flask_dance_oauth_provider_user_id_key`) |
| | `token` | json | provider token object |
| | `created_at` | timestamp | UTC |
| | `user_id` | bigint null | references `users.id` |

### Data Model: `games` (owner: Publishing; reference tables read-only)

| Table | Column | Type | Notes |
|---|---|---|---|
| `games` (Game) | `id` | bigint PK | generated |
| | `name` | text | |
| | `alternative_names` | text[] null | |
| | `companies` | jsonb null | IGDB involved companies |
| | `esrb_rating` | integer null | IGDB ESRB rating id |
| | `genres` | integer[] null | genre ids (`1000000` = educational) |
| | `platforms` | integer[] null | |
| | `tags` | text[] null | e.g. `kids`, `adults`, `mature` |
| | `igdb` | jsonb | `{id, slug, similar_ids}` |
| | `refs` | jsonb null | `{ag_id, lutris_id, mg_id, pcgw_id, qz_id}` |
| | `media_assets` | jsonb null | `{cover: {image_id} \| null, screenshots: [{width, height, image_id}]}` |
| | `short_descr`, `long_descr` | text null | |
| | `addl_artifacts` | jsonb null | opaque |
| `companies` (Company) | `id` | integer PK | read-only |
| | `name` | text null | |
| `platforms` (Platform) | `id` | integer PK | read-only |
| | `name`, `abbreviation`, `alternative_name`, `slug` | text null | |
| `releases` (Release) | `id` | bigint PK | generated; public numeric id |
| | `uuid` | text | unique; UUIDv7 (creation-ordered) |
| | `uuidv4` | uuid null | legacy id, part of older app storage paths |
| | `game_id` | bigint | references `games.id` |
| | `platform_id` | integer | references `platforms.id` |
| | `name`, `lang` | text null | |
| | `year_released` | integer null | |
| | `is_visible` | boolean null | only `TRUE` is visible |
| | `app_reqs` | jsonb | App requirements (`app-catalog`) |
| | `companies` | jsonb | `[{id, developer, porting, publisher, supporting}]` |
| | `distro` | jsonb | `{format, url, files}` |
| | `runner` | jsonb | `{name, ver, window_system?}` |
| | `media_assets` | jsonb null | localized media assets |

### Data Model: `sessions` (owner: Sessions)

| Table | Column | Type | Notes |
|---|---|---|---|
| `sessions` (Session) | `id` | text PK | UUIDv4 |
| | `user_id` | bigint | unique |
| | `app_release_uuid` | text | |
| | `status` | `sessions.session_status` | |
| | `ws_conn` | jsonb | `{id, consumer_id, producer_id}` |
| | `container` | jsonb null | `{id, node_id, region, cpuset_cpus}`, `region` stored by name (e.g. `US_EAST_1`) |
| | `updated` | timestamp null | maintained by the database (OQ-DATA-2) |
| `sessions_logs` | - | - | exists; not used by the service (OQ-DATA-3) |

### Data Model: `stats` (owner: Telemetry)

| Table | Column | Type | Notes |
|---|---|---|---|
| `webrtc_stats_logs` (WebRtcStatsLog) | `id` | bigint PK | generated |
| | `session_id`, `app_release_uuid`, `region` | text | region value, e.g. `us-east-1` |
| | `stats` | jsonb null | submitted stats document |
| | `user_id` | bigint null | |
| `users_dcs` (UserRttHistory) | `id` | bigint PK | generated |
| | `user_id` | bigint null | one row per user (by convention, OQ-DATA-4) |
| | `dcs` | jsonb null | `{region value: [rtt seconds]}` |

### Data Model: `cluster` (owner: Cluster Management)

| Table | Column | Type | Notes |
|---|---|---|---|
| `nodes` (ClusterNode) | `id` | bigint PK | generated |
| | `uuid` | uuid | unique; provider instance id |
| | `region` | `cluster.region` | |
| | `service_type` | `cluster.service_type` | |
| | `node_ix` | smallint | node index |
| | `node_type` | `cluster.node_type` | |
| | `node_flavor` | `cluster.node_flavor` | lower-case |
| | `created_ts` | timestamp | provider creation time (UTC) |

### Enum Types

| Type | Values |
|---|---|
| `sessions.session_status` | `pending`, `active`, `paused`, `closed` |
| `cluster.region` | `eu-central-1`, `us-east-1`, `us-west-1` |
| `cluster.service_type` | `jukebox`, `appstor` |
| `cluster.node_type` | `dedicated`, `public-cloud-instance` |
| `cluster.node_flavor` | `custom-1`, `rise-3`, `sys-3`, `b2-7`, `b3-8`, `d2-2`, `d2-8`, `l4-90`, `l4-180`, `t2-le-45`, `t2-le-90` |

### Invariants

| Invariant | Enforced on | Outcome on violation |
|---|---|---|
| One OAuth link per provider user id (across providers) | `accounts.flask_dance_oauth.provider_user_id` | `user-accounts`: concurrent sign-in recovery |
| At most one session per user | `sessions.sessions.user_id` | `play-sessions`: `sessions-quota-exceeded` |
| At most one session container per (node, CPU core) | `sessions.sessions.container` node id + each core | `play-sessions`: core-conflict retry |
| Unique release uuid | `games.releases.uuid` | `app-release-publishing`: upsert |
| Unique provider id per node | `cluster.nodes.uuid` | - |

## Open Questions

- **OQ-DATA-1 [Architecture]**: The DDL, including the session-per-user key and the (node, core) uniqueness over the
  session container document, is not in this repository; the quota and core-allocation rules are only race-safe if
  those invariants exist. Confirm them and their owner (see OQ-ARCH-4).
- **OQ-DATA-2 [Architecture]**: `sessions.sessions.updated` is expected to be maintained by the database (default or
  trigger); the exact rule (insert only, or every update) is unknown.
- **OQ-DATA-3 [Product]**: `sessions.sessions_logs` exists with columns mirroring `sessions` plus `session_id`, but
  nothing writes or reads it. Decide whether session history must be recorded.
- **OQ-DATA-4 [Architecture]**: Uniqueness of `stats.users_dcs.user_id` is not known; the service assumes at most one
  row per user.
- **OQ-DATA-5 [Architecture]**: Explicitly setting a nullable JSON attribute to `null` through the account API may store
  a JSON `null` rather than SQL `NULL`; readers treat both alike. Decide on a single representation.
- **OQ-DATA-6 [Product]**: The region is stored by name in `sessions.container` but by value elsewhere (see
  OQ-SES-6).

## Non-Requirements

- The data-access technology (ORM, query builder, driver) is not specified.
- The service need not map `sessions.sessions_logs`.
