# yagsvc

`yagsvc` is the yag platform service: a single FastAPI service (a modular monolith) organized in domains, with one
database user, one connection pool and one deployment:

| Domain    | Paths           | Responsibility                                                     |
|-----------|-----------------|--------------------------------------------------------------------|
| `account` | `/users/...`    | user identities, profiles and account lifecycle                    |
| `port`    | `/ports/...`    | publishing new app releases (DB records, CDN media assets)         |
| `jukebox` | `/jukebox/...`  | jukebox cluster: nodes, containers, OVH cloud instances, autoscale |
| `app`     | `/apps/...`     | apps search and app lifecycle (run, pause, resume, stop)           |
| `session` | `/sessions/...` | app sessions lifecycle and WebRTC stats                            |

Domains call each other in-process within a request, sharing its DB session: `session` runs, pauses, resumes and
stops apps through `app`, which places and manages their containers through `jukebox`, which derives the cluster
usage from the active sessions.

## API

Routes are named after their resources (`GET /users/{user_id}`, `POST /apps/run`,
`POST /ports/apps/{igdb_slug}/releases/{app_release_uuid}`, `POST /sessions/create`,
`GET /sessions/users/{user_id}/sessions`); jukebox routes are served under the `/jukebox` prefix
(`GET /jukebox/cluster/status`). See `/docs` (Swagger UI), `/openapi.json` and
[tests/requests.http](tests/requests.http). Operations are tagged by domain. `GET /healthz` (liveness) and
`GET /readyz` (readiness, checks the database) are served at the root.

### Errors

All errors are returned as [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) problem details
(`application/problem+json`) by [fastapi-rfc9457](https://pypi.org/project/fastapi-rfc9457/):

```json
{
  "type": "node-not-found",
  "title": "Node not found",
  "status": 404,
  "detail": "Node not found: 1c26ab02-dcdc-4bdb-ab51-d87cb26010c7",
  "instance": "/jukebox/nodes/1c26ab02-dcdc-4bdb-ab51-d87cb26010c7/containers/c1/pause",
  "node_id": "1c26ab02-dcdc-4bdb-ab51-d87cb26010c7"
}
```

* problem types are declared in `src/yagsvc/errors.py` (shared) and `src/yagsvc/<domain>/errors.py`; their
  `type` ids are explicit and unique; each operation documents the problems it may return in the OpenAPI spec;
* request validation errors are `422` `validation` problems with per-field `errors`;
* upstream failures (docker daemons, OVH/OpenStack, IGDB, S3, appstor clone) are `502`, cluster out of
  resources is `503`, sessions quota exceeded is `429`, session state conflicts are `409`;
* unhandled errors are `500` problems without internal details; every problem response is logged;
* framework errors (unknown route `404`, `405`) keep FastAPI's default format.

## Project layout

```
src/yagsvc/
    main.py, __main__.py   app factory and uvicorn entrypoint
    errors.py              problem base class and shared problem types
    core/                  settings, database engine, JSON logging, OpenTelemetry helpers, lifespan
    api/                   health probes, request-id/access-log middleware, problem handlers, router
    models/                ORM models, one module per database schema, each table mapped once
    account/ port/ jukebox/ app/ session/
        api.py             routes
        schemas.py         API contract (pydantic models)
        service.py, ...    business logic; repository.py where data access is separated
        errors.py          domain problem types
tests/unit/                no external dependencies (run by CI)
tests/integration/         against a running sqldb
```

Request handlers are sync (run in the threadpool) because the domain logic is blocking (docker, fabric, boto3,
openstack, requests). The request-scoped SQLAlchemy session is injected (`SessionDep`), committed on success
and rolled back on error.

## Configuration

Settings are typed and validated at startup ([config.py](src/yagsvc/core/config.py)). They are read from
`APP_`-prefixed environment variables, then from the `.env` (committed, non-secret local defaults) and
`secrets.env` (git-ignored, see [secrets.env.example](secrets.env.example)) files. Empty values count as unset.
Optional credentials (IGDB, OVH, OpenStack, ECR, appstor) are only required by the features that use them; a
`missing-setting` problem is returned otherwise.

| Group    | Settings                                                                                              |
|----------|-------------------------------------------------------------------------------------------------------|
| service  | `APP_ENVIRONMENT` (`local`, `dev`, `stage`, `prod`), `APP_LOG_LEVEL`, `APP_LOG_FORMAT` (`console` for `local`, `json` otherwise), `APP_DEBUG`, `APP_HOST`, `APP_PORT` (`8080`), `APP_WORKERS` |
| database | `APP_DB_HOST`, `APP_DB_PORT`, `APP_DB_NAME` (`yag`), `APP_DB_USER` (`yag`), `APP_DB_PASSWORD`, `APP_DB_POOL_*`, `APP_SQLDB_ENGINE_OPTIONS` |
| port     | `APP_PORTS_DATA_MEDIA_DIR`, `APP_PORTS_CDN_BUCKET`, `APP_PORTS_AWS_PROFILE`, `APP_IGDB_CLIENT_ID`, `APP_IGDB_CLIENT_SECRET` |
| app      | `APP_DATA_CENTERS` (West to East), `APP_RUNNERS_CONF`                                                  |
| jukebox  | `APP_FPS`, `APP_SIGNALER_*`, `APP_STUN_URI`, `APP_JUKEBOX_*`, `APP_DATA_DIR`, `APP_GPU_*`, `APP_RESERVE_ADMIN_CPU_CORE`, `APP_DOCKER_API_PORT`, `APP_APPSTOR_*`, `APP_AWS_ECR_*`, `APP_OVH_*`, `APP_OS_*` |

The image runs as a non-root user (uid/gid `1001`): mounted secrets such as the appstor ssh key
(`APP_APPSTOR_SSH_KEY_PATH`) must be readable by it (e.g. pod `securityContext.fsGroup: 1001` and secret
`defaultMode: 0440`).

### Database

A single `yag` user owns the `yag` database and creates everything in it (schemas `accounts`, `games`,
`sessions`, `stats`, `cluster` and their objects), so it has all permissions on them.

## Observability

* logs are single-line JSON with service, environment, request id and OpenTelemetry trace/span ids; health
  probes are excluded from access logs; `X-Request-ID` is honoured (or generated) and returned;
  `APP_ENVIRONMENT=local` defaults to colored human-readable lines instead (`APP_LOG_FORMAT` overrides it);
* the container runs under `opentelemetry-instrument` (zero-code instrumentation of FastAPI, SQLAlchemy,
  psycopg, requests, urllib3 and botocore), configured with the standard `OTEL_*` environment variables
  (e.g. `OTEL_TRACES_EXPORTER=otlp`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_LOGS_EXPORTER=otlp`).

## Development

### Prerequisite

On the host machine:

* the `sqldb` devcontainer is up and running, and the `yag` database user exists (see above);
* `~/.ssh` and `~/.aws` exist (AWS profile `yag-prod` is used to publish media assets to the CDN);
* the ports data directory `~/yag/data/ports` exists and contains `media/{covers,screenshots}`, `apps` and
  `clones` folders (mounted as `/mnt/data`); in local mode apps are copied from `apps` to `clones` on app run;
* the `appstor0-vol` docker volume (sourced from `~/yag/data/ports/clones`) exists; it is mounted inside the
  jukebox containers on app start:

      docker volume create --driver local \
          --opt type=none \
          --opt o=bind \
          --opt device=$HOME/yag/data/ports/clones \
          appstor0-vol

* `APP_GPU_CARD_ID` and `APP_GPU_RENDER_DEVICE_ID` in `.env` match the jukebox node's GPU.

Then open this project in any IDE that supports devcontainers (VS Code is recommended). `secrets.env` is created
from [secrets.env.example](secrets.env.example) on first start: fill in at least `APP_DB_PASSWORD`. The service
is published on host port `8090`.

### Common tasks

    make bootstrap         # create .venv, install dependencies and git hooks
    make run               # run the service (uvicorn on :8080)
    make format            # ruff format + ruff check --fix
    make lint typecheck    # ruff, pyright
    make precommit         # all pre-commit hooks (uv lock check, ruff, pyright, ...)
    make test              # unit tests
    make test-integration  # integration tests (sqldb, .env/secrets.env)
    make audit             # pip-audit of the locked dependencies
    make docker-build docker-run

Commit messages are checked by gitlint ([lint/.gitlint](lint/.gitlint)); PR titles must follow
[Conventional Commits](https://www.conventionalcommits.org), as releases are cut by python-semantic-release.

## CI/CD

* [ci.yml](.github/workflows/ci.yml) (branches and PRs): lint, dependency audit, type check, unit tests, image
  build and Trivy scan, PR title check;
* [release.yml](.github/workflows/release.yml) (`main`): the same checks, semantic version tag and GitHub release,
  then the image is pushed to `ghcr.io` (immutable `sha-*` tag with SBOM and provenance, Trivy-scanned) and
  promoted to the release version and `latest`.
