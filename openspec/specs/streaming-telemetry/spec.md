# streaming-telemetry Specification

## Purpose
Defines the Telemetry component: ingestion of WebRTC streaming statistics for running sessions and the per-user,
per-region round-trip-time (RTT) history used by App Launch to choose data centers.

## Requirements
### Requirement: Submit stats
`POST /sessions/{session_id}/stats` with `{stats: string}` (open), where `stats` is a JSON-encoded document, SHALL fail
with `session-not-found` for an unknown session and with `session-conflict` (detail `session <id> has no container`)
when the session has no container; otherwise it SHALL record a stats log entry and update the RTT history.

#### Scenario: Session without container
- **WHEN** stats are submitted for a `pending` session without container
- **THEN** the response is `session-conflict`

### Requirement: Stats log
Each accepted submission SHALL persist one WebRtcStatsLog entry with the session id, its release uuid, the container's
region value, the user id and the decoded stats document.

#### Scenario: Stats logged
- **WHEN** stats are submitted for a session running in `us-west-1`
- **THEN** an entry with region `us-west-1` and the decoded document exists

### Requirement: RTT history
When the decoded document has `remote_inbound_rtp.round_trip_time` greater than 0 and less than 5 (seconds), the
service SHALL append it to the user's RTT list for the session's region (creating the user's history when absent) and
keep only the 100 most recent values per region. Other values SHALL NOT change the history.

#### Scenario: First measurement
- **WHEN** user 5 has no history and submits `round_trip_time = 0.042` from `us-east-1`
- **THEN** the history is `{"us-east-1": [0.042]}`

#### Scenario: History cap
- **WHEN** the user has 100 RTTs for `us-east-1` and submits another valid value
- **THEN** the oldest is dropped and 100 values remain

#### Scenario: Implausible RTT
- **WHEN** `round_trip_time = 7.5`
- **THEN** the history is unchanged and the stats are still logged

### Requirement: RTT history access
Telemetry SHALL provide `GetRttHistory(user_id)` returning the user's map of region value to RTT list, or none.

#### Scenario: Unknown user
- **WHEN** a user has never submitted stats
- **THEN** `GetRttHistory` returns none

## Contracts

All contracts in this section are normative.

### Stats Document

The decoded `stats` document is stored as submitted. The only member interpreted by the service is
`remote_inbound_rtp.round_trip_time` (number, seconds). Example submission:

```json
{"stats": "{\"remote_inbound_rtp\": {\"round_trip_time\": 0.222, \"packetsLost\": 567}, \"inbound_rtp\": {\"framesPerSecond\": 59}}"}
```

## Open Questions

- **OQ-TEL-1 [Product]**: An implementation comment says only the best RTT per region is recorded, but the last 100
  values are kept and their median is used. Confirm the intended statistic.
- **OQ-TEL-2 [Product]**: A `stats` string that is not valid JSON, or `remote_inbound_rtp` without
  `round_trip_time`, currently fails with `internal-server`. Decide the intended handling (e.g. `validation`).
- **OQ-TEL-3 [Architecture]**: Concurrent submissions for the same user may lose RTT values (read-modify-write
  without locking). Decide whether this is acceptable.
- **OQ-TEL-4 [Product]**: The submitter of stats is not documented (assumed: the browser client through the public
  API).

## Non-Requirements

- Statistics other than the RTT are not interpreted or validated.
