# service-operability Specification

## Purpose
Defines how the service is operated: process lifecycle, health probes, request correlation, log formats, tracing and
the container image runtime contract.

## Requirements
### Requirement: Network listener
The service SHALL accept HTTP connections on `APP_HOST`:`APP_PORT` using `APP_WORKERS` worker processes, and SHALL NOT
send a `Server` response header.

#### Scenario: Default bind
- **WHEN** the service starts with default settings
- **THEN** it listens on port 8080 on all interfaces and its responses carry no `Server` header

### Requirement: Graceful shutdown
On SIGTERM the service SHALL stop accepting new connections, allow in-flight requests up to
`APP_GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` to complete, release its database connections, and log
`application_shutdown_complete`.

#### Scenario: Shutdown during a request
- **WHEN** SIGTERM arrives while a 2-second request is in progress and the timeout is 30 s
- **THEN** the request completes before the process exits

### Requirement: Startup event
After it is ready to serve requests, the service SHALL log `application_startup_complete` with an `environment`
attribute.

#### Scenario: Startup log
- **WHEN** the service starts with `APP_ENVIRONMENT=dev`
- **THEN** an `application_startup_complete` record with `environment` = `dev` is logged

### Requirement: Liveness probe
`GET /healthz` SHALL return 200 `{"status": "ok"}` whenever the process can serve HTTP, without checking any external
dependency.

#### Scenario: Database down
- **WHEN** the database is unreachable
- **THEN** `GET /healthz` returns 200 `{"status": "ok"}`

### Requirement: Readiness probe
`GET /readyz` SHALL run a trivial query on the database and return 200 `{"status": "ok", "database": "ok"}` on success,
or 503 `{"status": "unavailable", "database": "unavailable"}` and log a WARNING `readiness_check_failed` with
`dependency` = `database` on failure.

#### Scenario: Database unavailable
- **WHEN** the readiness query fails
- **THEN** the response is 503 with `"database": "unavailable"`

### Requirement: Request correlation
Each HTTP request SHALL be assigned the value of its `X-Request-ID` header, or a newly generated 32-character lowercase
hexadecimal id when absent. The id SHALL be returned in the `X-Request-ID` response header and attached to every log
record produced while handling the request.

#### Scenario: Honoured request id
- **WHEN** a request carries `X-Request-ID: abc`
- **THEN** the response carries `X-Request-ID: abc` and the request's log records have `request_id` = `abc`

### Requirement: JSON log format
With log format `json`, each log record SHALL be written to standard output as one line holding a JSON object with the
members in the JSON Log Record contract, plus any structured attributes attached to the record.

#### Scenario: Structured attribute
- **WHEN** the readiness check fails
- **THEN** the emitted line is one JSON object containing `"message":"readiness_check_failed"` and
  `"dependency":"database"`

### Requirement: Console log format
With log format `console`, each record SHALL be written to standard output as one human-readable, color-coded line
with the local time (millisecond precision), level, logger name, the first 8 characters of the request id (when
present), the message and the structured attributes as `key=value`.

#### Scenario: Local development line
- **WHEN** a request with id `0123456789abcdef` logs a message in `console` format
- **THEN** the line contains `[01234567]` and the message

### Requirement: Log levels
The service SHALL write records at or above `APP_LOG_LEVEL`. When `APP_DEBUG` is true it SHALL additionally log
executed database statements at INFO level; otherwise database statements SHALL NOT be logged.

#### Scenario: Debug mode
- **WHEN** `APP_DEBUG=true` and `APP_LOG_LEVEL=INFO`
- **THEN** database statements appear in the log

### Requirement: Tracing
The service SHALL produce OpenTelemetry telemetry for inbound HTTP requests and for outbound database, HTTP and AWS
calls, configured only through the standard `OTEL_*` environment variables with service name `yagsvc`. Log records
SHALL carry the active trace id (32 hex chars) and span id (16 hex chars), or `null` without an active span.

#### Scenario: Tracing disabled
- **WHEN** no span is active
- **THEN** `trace_id` and `span_id` are `null` in JSON log records

### Requirement: Container image runtime
The service SHALL be packaged as a container image that runs as non-root user and group id 1001, exposes port 8080,
stops on SIGTERM, and declares a health check calling `http://127.0.0.1:8080/healthz` every 30 s with a 3 s timeout, a
10 s start period and 3 retries.

#### Scenario: Mounted secret
- **WHEN** a secret file is mounted readable by group 1001
- **THEN** the service process can read it

## Contracts

All contracts in this section are normative.

### JSON Log Record

| Member | Type | Meaning |
|---|---|---|
| `timestamp` | string | record time, ISO 8601 in UTC |
| `severity` | string | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `service` | string | `APP_SERVICE_NAME` |
| `environment` | string | `APP_ENVIRONMENT` |
| `logger` | string | name of the emitting logger |
| `message` | string | formatted message |
| `request_id` | string \| null | request correlation id |
| `trace_id` | string \| null | active trace id |
| `span_id` | string \| null | active span id |
| `exception` | string | formatted exception, when present |
| `stack` | string | stack information, when present |

## Open Questions

- **OQ-OPS-1 [Architecture]**: The current implementation creates a per-request access record (`http_request` with
  method, path, status and duration, excluding `/healthz` and `/readyz`) but always suppresses it, so no access logs
  are written. Decide whether access logging is required.
- **OQ-OPS-2 [Architecture]**: The OpenTelemetry exporter configuration for non-local environments is not known
  (locally all exporters are disabled).

## Non-Requirements

- Per-library log level tuning, the debug-level logging of function arguments and results, and the specific HTTP
  server software are not required.
