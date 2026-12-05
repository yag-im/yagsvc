# domain-structure Specification

## Purpose

Describes how yagsvc is structured internally (domains, request-scoped DB session) and which tables its code writes at runtime. Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: yagsvc is a modular monolith with five domains
yagsvc SHALL serve the domains `account` (`/users`), `app` (`/apps`), `session` (`/sessions`), `jukebox` (`/jukebox`) and `port` (`/ports`), plus `/healthz` and `/readyz`, from one FastAPI application using one database user. Domains SHALL call each other in-process within one request-scoped DB session. Some repository functions commit part-way through a request.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `README.md`, `src/yagsvc/api/router.py`, `api/dependencies.py:16-30`, `session/repository.py:37,50,69`.

#### Scenario: Session creation crosses domains in-process
- **WHEN** `POST /sessions/create` is handled
- **THEN** the session domain calls the app domain, which calls the jukebox domain, within the same HTTP request

### Requirement: Runtime table writers
yagsvc SHALL write these tables at runtime:
- `accounts.users` (account domain: OAuth sign-in creates rows; PUT and PATCH update them);
- `accounts.flask_dance_oauth`;
- `games.games` and `games.releases` (port domain);
- `sessions.sessions` (session domain);
- `stats.webrtc_stats_logs` and `stats.users_dcs`;
- `cluster.nodes` (cluster sync).

No runtime code SHALL read `sessions.sessions_logs`, `stats.webrtc_stats_logs`, `games.regions` or `games.genres`. Rows for appstor nodes in `cluster.nodes` SHALL be synced but never read.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `account/repository.py`, `port/service.py:81,135,167-176`, `session/repository.py`, `session/stats.py:29-54`, `jukebox/cluster_scaler.py:48-72`, `jukebox/service.py:164`.

#### Scenario: Placement does not use the appstor inventory
- **WHEN** yagsvc clones an app
- **THEN** it uses the hard-coded host `appstor0-<region>`, not `cluster.nodes`
