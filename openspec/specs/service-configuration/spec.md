# service-configuration Specification

## Purpose
Defines the configuration interface of the service: the settings it accepts, how their values are sourced and
validated, which settings are required at startup versus only when a feature is used, and the database connection
parameters derived from configuration. How individual settings affect behavior is specified by the capability that
uses them.

## Requirements
### Requirement: Configuration interface
The service SHALL be configured only through the settings in the Settings contract, supplied as environment variables
named `APP_<SETTING>` (names case-insensitive) or as `KEY=value` lines in the optional dotenv files `.env` and
`secrets.env` in the working directory.

#### Scenario: Setting from environment
- **WHEN** the process environment contains `APP_PORT=9000`
- **THEN** the service listens on port 9000

### Requirement: Source precedence
For each setting the service SHALL use, in order of precedence, the process environment, then `secrets.env`, then
`.env`, then the contract default. Empty values SHALL count as unset, and unknown variables SHALL be ignored.

#### Scenario: secrets.env overrides .env
- **WHEN** the same setting is in both `.env` and `secrets.env` and not in the environment
- **THEN** the value from `secrets.env` is used

#### Scenario: Empty placeholder
- **WHEN** `secrets.env` contains `APP_IGDB_CLIENT_ID=` (empty)
- **THEN** the setting is treated as unset

### Requirement: Startup validation
The service SHALL read and validate configuration once at startup and SHALL refuse to start when a required setting
is missing or any provided value violates its contract type, range or allowed values. Configuration changes SHALL take
effect only after a restart.

#### Scenario: Missing database password
- **WHEN** the service starts without `APP_DB_PASSWORD`
- **THEN** startup fails with a configuration error

#### Scenario: Invalid log level
- **WHEN** `APP_LOG_LEVEL=verbose`
- **THEN** startup fails with a configuration error

### Requirement: Value formats
List and object settings SHALL be given as JSON; boolean settings SHALL accept `true`/`false` (case-insensitive);
`APP_LOG_LEVEL` SHALL be accepted case-insensitively and normalized to upper case.

#### Scenario: JSON list
- **WHEN** `APP_DATA_CENTERS=["us-west-1", "us-east-1"]`
- **THEN** the configured data centers are `us-west-1` then `us-east-1`

### Requirement: Derived log format default
When `APP_LOG_FORMAT` is unset, the service SHALL use `console` if `APP_ENVIRONMENT` is `local` and `json` otherwise.

#### Scenario: Production default
- **WHEN** `APP_ENVIRONMENT=prod` and `APP_LOG_FORMAT` is unset
- **THEN** logs are written in the `json` format

### Requirement: Feature-scoped settings
Settings marked "on use" in the Settings contract SHALL be optional at startup. When an operation needs such a setting
and it is unset, the service SHALL log an error and fail the operation with a `missing-setting` problem whose
`setting` member is the environment variable name.

#### Scenario: OVH credentials missing
- **WHEN** `GET /jukebox/ovh/cluster/nodes` is called and `APP_OVH_APPLICATION_KEY` is unset
- **THEN** the response is a `missing-setting` problem with `setting` = `APP_OVH_APPLICATION_KEY`

### Requirement: Secret settings
Settings marked "secret" SHALL NOT be written to logs and SHALL NOT appear in API responses or problem details.

#### Scenario: Failure while connecting to the database
- **WHEN** a request fails because the database rejects the password
- **THEN** neither the log records nor the response contain the value of `APP_DB_PASSWORD`

### Requirement: Database connection
The service SHALL connect to PostgreSQL at `APP_DB_HOST`:`APP_DB_PORT`, database `APP_DB_NAME`, as user
`APP_DB_USER` with `APP_DB_PASSWORD` (correctly escaped when embedded in a connection URL), SHALL report
`APP_SERVICE_NAME` as the connection's application name, and SHALL use `APP_DB_POOL_TIMEOUT_SECONDS` as the connect
timeout.

#### Scenario: Password with reserved characters
- **WHEN** `APP_DB_PASSWORD` contains `@`, `/` or `:`
- **THEN** the service connects successfully with that password

### Requirement: Statement timeout
Every database session SHALL be configured server-side with a statement timeout of `APP_DB_COMMAND_TIMEOUT_SECONDS`.

#### Scenario: Long-running statement
- **WHEN** a query runs longer than `APP_DB_COMMAND_TIMEOUT_SECONDS`
- **THEN** the database cancels it and the operation fails

### Requirement: Connection pool
The service SHALL pool database connections per process with at most `APP_DB_POOL_SIZE` persistent plus
`APP_DB_MAX_OVERFLOW` temporary connections, wait at most `APP_DB_POOL_TIMEOUT_SECONDS` for a free connection,
replace connections older than `APP_DB_POOL_RECYCLE_SECONDS`, and verify a pooled connection is alive before use.

#### Scenario: Stale connection
- **WHEN** a pooled connection was closed by the database server
- **THEN** it is replaced transparently before the next query

### Requirement: Pool overrides
`APP_SQLDB_ENGINE_OPTIONS` SHALL be a JSON object whose keys `pool_size`, `max_overflow`, `pool_timeout`,
`pool_recycle` and `pool_pre_ping` override the corresponding pool parameters derived from the `APP_DB_*` settings.
(Other keys: OQ-CFG-1.)

#### Scenario: Pool size override
- **WHEN** `APP_SQLDB_ENGINE_OPTIONS={"pool_size": 2}` and `APP_DB_POOL_SIZE=5`
- **THEN** the pool holds at most 2 persistent connections

## Contracts

All contracts in this section are normative. "Required" settings must be set at startup; "on use" settings are
validated when a feature needs them; other settings have the listed default.

### Settings: service

| Setting | Type | Default | Notes |
|---|---|---|---|
| `APP_ENVIRONMENT` | `local` \| `dev` \| `stage` \| `prod` | `local` | |
| `APP_SERVICE_NAME` | string | `yagsvc` | appears in logs and DB connection name |
| `APP_DEBUG` | boolean | `false` | enables database statement logging |
| `APP_LOG_LEVEL` | `CRITICAL` \| `ERROR` \| `WARNING` \| `INFO` \| `DEBUG` \| `NOTSET` | `INFO` | |
| `APP_LOG_FORMAT` | `json` \| `console` | derived | |
| `APP_HOST` | string | `0.0.0.0` | |
| `APP_PORT` | integer 1-65535 | `8080` | |
| `APP_WORKERS` | integer ≥ 1 | `1` | worker processes |
| `APP_GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` | integer ≥ 0 | `30` | |

### Settings: database

| Setting | Type | Default | Notes |
|---|---|---|---|
| `APP_DB_HOST` | string | required | |
| `APP_DB_PORT` | integer 1-65535 | `5432` | |
| `APP_DB_USER` | string | `yag` | |
| `APP_DB_PASSWORD` | string | required | secret |
| `APP_DB_NAME` | string | `yag` | |
| `APP_DB_POOL_SIZE` | integer ≥ 1 | `5` | |
| `APP_DB_MAX_OVERFLOW` | integer ≥ 0 | `10` | |
| `APP_DB_POOL_TIMEOUT_SECONDS` | number > 0 | `30` | |
| `APP_DB_POOL_RECYCLE_SECONDS` | integer > 0 | `1800` | |
| `APP_DB_COMMAND_TIMEOUT_SECONDS` | number > 0 | `30` | |
| `APP_SQLDB_ENGINE_OPTIONS` | JSON object | `{}` | pool overrides |

### Settings: publishing

| Setting | Type | Default | Notes |
|---|---|---|---|
| `APP_PORTS_DATA_MEDIA_DIR` | path | `/mnt/data/media` | localized media source directory |
| `APP_PORTS_CDN_BUCKET` | string | `cdn.yag.im` | S3 bucket |
| `APP_PORTS_AWS_PROFILE` | string | `yag-prod` | AWS credentials profile |
| `APP_IGDB_CLIENT_ID` | string | on use | |
| `APP_IGDB_CLIENT_SECRET` | string | on use | secret |

### Settings: app launch

| Setting | Type | Default | Notes |
|---|---|---|---|
| `APP_DATA_CENTERS` | JSON array of region values | required | ordered West to East |
| `APP_RUNNERS_CONF` | JSON object (Runner configuration) | required | |

### Settings: containers and cluster

| Setting | Type | Default | Notes |
|---|---|---|---|
| `APP_FPS` | integer | `60` | |
| `APP_SIGNALER_HOST` | string | required | |
| `APP_SIGNALER_URI` | string | required | |
| `APP_STUN_URI` | string | required | |
| `APP_JUKEBOX_CONTAINER_APP_DIR` | string | `/opt/yag` | app mount point in containers |
| `APP_JUKEBOX_CONTAINER_ENV_GST_DEBUG` | string | unset | |
| `APP_JUKEBOX_CONTAINER_STREAMD_LOADING_DURATION` | integer seconds | `5` | |
| `APP_JUKEBOX_CONTAINER_STREAMD_MAX_INACTIVITY_DURATION` | integer seconds | `600` | |
| `APP_JUKEBOX_CONTAINER_USER` | string | `gamer` | |
| `APP_JUKEBOX_DOCKER_REPO_PREFIX` | string | required | image repository prefix |
| `APP_DOCKER_API_PORT` | integer 1-65535 | `2375` | |
| `APP_DATA_DIR` | path | `/mnt/data` | local-environment app storage |
| `APP_GPU_CARD_ID` | string | `0` | |
| `APP_GPU_RENDER_DEVICE_ID` | string | `128` | |
| `APP_RESERVE_ADMIN_CPU_CORE` | boolean | `false` | |
| `APP_APPSTOR_USER` | string | on use (non-local) | |
| `APP_APPSTOR_SSH_KEY_PATH` | path | `/opt/yag/yagsvc/.ssh/id_ed25519` | secret file location |
| `APP_OVH_ENDPOINT` | string | `ovh-us` | OVH API endpoint name |
| `APP_OVH_PROJECT_ID` | string | on use | OpenStack project |
| `APP_OVH_APPLICATION_KEY` | string | on use | secret |
| `APP_OVH_APPLICATION_SECRET` | string | on use | secret |
| `APP_OVH_CONSUMER_KEY` | string | on use | secret |
| `APP_OS_AUTH_URL` | string | on use | |
| `APP_OS_IDENTITY_API_VERSION` | string | `3` | |
| `APP_OS_USERNAME` | string | on use | |
| `APP_OS_PASSWORD` | string | on use | secret |
| `APP_OS_USER_DOMAIN_NAME` | string | `Default` | |

### Runner configuration

`APP_RUNNERS_CONF` maps a runner name (e.g. `scummvm`, `dosbox`, `dosbox-x`, `dosbox-staging`, `wine`, `retroarch`,
`qemu`) to an object:

| Key | Type | Required | Meaning |
|---|---|---|---|
| `ver` | string | yes | default runner version |
| `window_system` | `x11` \| `wayland` | yes | default window system |
| `memory` | integer bytes | no | runner memory requirement |
| `memory_shared` | integer bytes | no | runner shared-memory requirement |
| `nanocpus` | integer | no | runner CPU requirement (1e9 = one core) |

## Open Questions

- **OQ-CFG-1 [Architecture]**: `APP_SQLDB_ENGINE_OPTIONS` currently passes any other key straight to the database
  client library, so its accepted keys depend on the implementation. Decide whether to restrict it to the pool keys.
- **OQ-CFG-2 [Architecture]**: Container registry credentials (`APP_AWS_ECR_ACCESS_KEY`, `APP_AWS_ECR_SECRET_KEY`,
  `APP_AWS_ECR_REGION`) are accepted but never used; images are pulled without registry login. Decide whether
  registry authentication is needed or the settings should be dropped.
- **OQ-CFG-3 [Product]**: Runner configuration entries carry a `gpu` key that has no effect. Confirm whether runners
  should be able to require a GPU.
- **OQ-CFG-4 [Architecture]**: Values for `dev`, `stage` and `prod` are not part of this repository; confirm where
  they are managed.

## Non-Requirements

- The configuration library and caching mechanism are not specified.
- `APP_AWS_ECR_*` settings are not part of the configuration interface (see OQ-CFG-2).
