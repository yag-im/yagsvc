# api-error-contract Specification

## Purpose
Defines the HTTP API surface shared by all components: the complete list of operations, API description endpoints,
request-object strictness, success response conventions, and the RFC 9457 problem-details error contract, including
the problem type catalog. Component specs refer to problems by `type`; their status, title and members are defined
here once.

## Requirements
### Requirement: Operation catalog
The service SHALL expose exactly the operations in the Operations contract, with the given method, path, operation
id, tag and success status, exchanging JSON bodies (`application/json`) unless a component spec states otherwise.

#### Scenario: Unknown operation
- **WHEN** a client calls `DELETE /users/1`
- **THEN** the response is 405 because the operation is not in the catalog

### Requirement: API description
The service SHALL publish an OpenAPI 3 description at `GET /openapi.json` and an interactive UI at `GET /docs`, and
SHALL NOT publish other documentation UIs. Each operation SHALL document every problem type it can return, and
response fields that are always present SHALL be marked required.

#### Scenario: Problem responses documented
- **WHEN** a client fetches `/openapi.json`
- **THEN** `get_user` documents a 404 `user-not-found` response and a 422 `validation` response

### Requirement: Request object strictness
Request objects marked "closed" in component contracts SHALL reject unknown members with a `validation` problem;
objects marked "open" SHALL ignore unknown members.

#### Scenario: Unknown member in a closed object
- **WHEN** `PATCH /users/1` is sent with `{"nickname": "x"}`
- **THEN** the response is a `validation` problem

### Requirement: Command responses
Operations whose success status in the Operations contract is `204` SHALL return no body; operations listed with
success `200 ""` SHALL return status 200 with the JSON string `""` as body.

#### Scenario: Session pause
- **WHEN** `POST /sessions/{id}/pause` succeeds
- **THEN** the response is 200 with body `""`

### Requirement: Problem details
Every failure that is not a framework routing error SHALL be returned as `application/problem+json` with members
`type`, `title`, `status`, optional `detail`, `instance` (the request path) and the extension members of its type, as
defined in the Problem Catalog. A `detail` template, when defined, SHALL be rendered with the member values.

#### Scenario: Unknown node
- **WHEN** a container is paused on unregistered node `1c26ab02-dcdc-4bdb-ab51-d87cb26010c7`
- **THEN** the response is 404 `node-not-found` with `detail` `Node not found: 1c26ab02-dcdc-4bdb-ab51-d87cb26010c7`
  and member `node_id`

### Requirement: Stable problem identifiers
Problem `type` identifiers SHALL be unique across the service and SHALL NOT change when the implementation changes.

#### Scenario: Refactoring
- **WHEN** the implementation is regenerated
- **THEN** every problem in the catalog keeps its `type` value

### Requirement: Request validation problems
Invalid path, query or body input, including an unparsable JSON body, SHALL produce a `validation` problem with
`detail` `Request validation failed (N error).` or `(N errors).` and one `errors` item per failure. Submitted input
values SHALL NOT be echoed in the response.

#### Scenario: Non-integer path parameter
- **WHEN** a client calls `GET /users/abc`
- **THEN** the response is a 422 `validation` problem with an item whose `loc` is `["path", "user_id"]`

### Requirement: Upstream failures
Failures of an external system SHALL produce the 502 problem associated with it in the Problem Catalog, and SHALL be
logged with diagnostic information. For container-engine failures, `detail` SHALL carry the engine's error message,
or the connection error when the engine is unreachable.

#### Scenario: Unreachable container engine
- **WHEN** the container engine of the selected node refuses the connection
- **THEN** the response is a 502 `docker-api-failed` problem

### Requirement: Unexpected failures
Any failure without a specified problem type SHALL produce an `internal-server` problem that reveals no internal
details, and SHALL be logged exactly once with diagnostic stack information.

#### Scenario: Internal secret not leaked
- **WHEN** an unexpected failure's message contains a credential
- **THEN** the response body is `{"type": "internal-server", "title": "Internal Server Error", "status": 500, "instance": ...}`
  without the credential

### Requirement: Problem logging
Every problem response SHALL be logged at ERROR level with the complete serialized problem body.

#### Scenario: Not-found logged
- **WHEN** a `user-not-found` problem is returned
- **THEN** one ERROR log record contains the problem JSON

### Requirement: Routing errors
Requests for an unknown path SHALL receive 404 and requests with an unsupported method on a known path SHALL receive
405, both as `application/json` with body `{"detail": "Not Found"}` or `{"detail": "Method Not Allowed"}`.

#### Scenario: Unknown route
- **WHEN** a client calls `GET /does-not-exist`
- **THEN** the response is 404 with body `{"detail": "Not Found"}`

## Contracts

All contracts in this section are normative.

### Operations

| Method | Path | Operation id | Tag | Success |
|---|---|---|---|---|
| GET | `/healthz` | `liveness` | health | 200 |
| GET | `/readyz` | `readiness` | health | 200 |
| GET | `/users/{user_id}` | `get_user` | account | 200 |
| PUT | `/users/{user_id}` | `replace_user` | account | 200 |
| PATCH | `/users/{user_id}` | `patch_user` | account | 200 |
| POST | `/users/oauth/sign_in` | `oauth_sign_in` | account | 200 |
| GET | `/apps/{app_release_uuid}` | `get_app_release` | app | 200 |
| POST | `/apps/run` | `run_app` | app | 200 |
| POST | `/apps/pause` | `pause_app` | app | 200 `""` |
| POST | `/apps/resume` | `resume_app` | app | 200 `""` |
| POST | `/apps/stop` | `stop_app` | app | 200 `""` |
| POST | `/apps/search/acl` | `search_apps_acl` | app | 200 |
| POST | `/apps/search` | `search_apps` | app | 200 |
| POST | `/ports/apps/{igdb_slug}/releases/{app_release_uuid}` | `upsert_port` | port | 200 |
| POST | `/ports/apps/{igdb_slug}/releases/{app_release_uuid}/publish` | `publish_port` | port | 204 |
| POST | `/sessions/create` | `create_session` | session | 200 |
| POST | `/sessions/{session_id}/start` | `start_session` | session | 200 `""` |
| POST | `/sessions/{session_id}/pause` | `pause_session` | session | 200 `""` |
| POST | `/sessions/{session_id}/close` | `close_session` | session | 200 `""` |
| POST | `/sessions/{session_id}/stats` | `submit_stats` | session | 200 `""` |
| GET | `/sessions/{session_id}` | `get_session` | session | 200 |
| GET | `/sessions` | `get_sessions` | session | 200 |
| GET | `/sessions/consumers/{consumer_id}/sessions` | `get_consumer_sessions` | session | 200 |
| GET | `/sessions/producers/{producer_id}/sessions` | `get_producer_sessions` | session | 200 |
| GET | `/sessions/users/{user_id}/sessions` | `get_user_sessions` | session | 200 |
| POST | `/jukebox/containers/run` | `run_container` | jukebox | 200 |
| POST | `/jukebox/nodes/{node_id}/containers/{container_id}/pause` | `pause_container` | jukebox | 204 |
| POST | `/jukebox/nodes/{node_id}/containers/{container_id}/resume` | `resume_container` | jukebox | 204 |
| POST | `/jukebox/nodes/{node_id}/containers/{container_id}/stop` | `stop_container` | jukebox | 204 |
| GET | `/jukebox/cluster/status` | `get_cluster_status` | jukebox | 200 |
| GET | `/jukebox/cluster/state` | `get_cluster_state` | jukebox | 200 |
| POST | `/jukebox/cluster/pull_image` | `pull_cluster_image` | jukebox | 204 |
| POST | `/jukebox/cluster/scale` | `scale_cluster` | jukebox | 204 |
| POST | `/jukebox/cluster/state/sync` | `sync_cluster_state` | jukebox | 204 |
| GET | `/jukebox/ovh/cluster/nodes` | `get_ovh_cluster_nodes` | jukebox | 200 |
| POST | `/jukebox/ovh/cluster/nodes/create` | `create_ovh_cluster_node` | jukebox | 200 |
| POST | `/jukebox/ovh/cluster/nodes/{node_id}/delete` | `delete_ovh_cluster_node` | jukebox | 204 |

Path parameters are strings except `user_id`, which is an integer.

### Problem Catalog

| type | status | title | detail template | extension members |
|---|---|---|---|---|
| `validation` | 422 | Unprocessable Content | `Request validation failed (N error[s]).` | `errors` |
| `internal-server` | 500 | Internal Server Error | - | - |
| `missing-setting` | 500 | Service is misconfigured | `Required setting is not configured: {setting}` | `setting` |
| `user-not-found` | 404 | User not found | `User '{user_id}' was not found.` | `user_id` (integer) |
| `app-release-not-found` | 404 | App release not found | `App release not found: {app_release_uuid}` | `app_release_uuid`, `igdb_slug` (nullable) |
| `app-not-found` | 404 | App not found | `App not found: {igdb_slug}` | `igdb_slug` |
| `session-not-found` | 404 | Session not found | `Session not found: {session_id}` | `session_id` |
| `node-not-found` | 404 | Node not found | `Node not found: {node_id}` | `node_id` |
| `container-not-found` | 404 | Container not found | `Container not found: {container_id}` | `container_id` |
| `cloud-instance-not-found` | 404 | Cloud instance not found | `Cloud instance not found in any region: {instance_id}` | `instance_id` |
| `malformed-body` | 400 | Malformed request body | `Request body is not a valid YAML, see error for parser message` | `error` |
| `session-conflict` | 409 | Session state conflict | case-specific | - |
| `company-not-found` | 422 | Company not found | `Company not found: {publisher}` | `publisher` |
| `platform-not-found` | 422 | Platform not found | `Platform not found: {platform}` | `platform` |
| `ua-lock-pointer-unknown` | 422 | UA lock pointer state cannot be determined | `Cannot determine UA lock pointer state for runner: {runner}, set descr.reqs.ua.lock_pointer explicitly` | `runner` |
| `invalid-cloud-instance-request` | 422 | Invalid cloud instance request | case-specific | - |
| `sessions-quota-exceeded` | 429 | Sessions quota limit exceeded | `Sessions quota limit exceeded for user: {user_id}` | `user_id` (integer) |
| `inconsistent-data` | 500 | Inconsistent app data | `Multiple apps match IGDB slug: {igdb_slug}, please investigate` | `igdb_slug` |
| `igdb-failed` | 502 | IGDB request failed | - | - |
| `s3-failed` | 502 | S3 request failed | - | - |
| `app-clone-failed` | 502 | App clone failed | case-specific | - |
| `docker-api-failed` | 502 | Docker API request failed | case-specific | - |
| `cloud-api-failed` | 502 | Cloud API request failed | - | - |
| `cluster-out-of-resources` | 503 | No resources available in the cluster | case-specific or none | - |

### Validation Error Item

| Member | Type | Meaning |
|---|---|---|
| `loc` | array of string/integer | location: first element `path`, `query` or `body` (omitted for bodies parsed by the operation itself, see `app-release-publishing`), then the member path |
| `detail` | string | human-readable message |
| `type` | string | machine-readable error code (OQ-API-1) |

## Open Questions

- **OQ-API-1 [Architecture]**: Validation error `type` codes and `detail` texts currently follow one validation
  library's vocabulary (e.g. `missing`, `extra_forbidden`, `int_parsing`, `string_too_short`, `json_invalid`).
  Decide whether clients depend on them and, if so, freeze the vocabulary.
- **OQ-API-2 [Architecture]**: Command operations use two response styles (204 without body vs 200 with `""`).
  Decide whether to unify.
- **OQ-API-3 [Architecture]**: Whether `instance` should contain only the path (current) or the full request URI.

## Non-Requirements

- The web framework, the problem-details library and the OpenAPI generator are not specified; only the observable
  contract above is.
