# port-ingestion Specification

## Purpose

Describes how yagsvc ingests an app release from a ports YAML descriptor, including IGDB lookups and commit behaviour. Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: Port upsert ingests a release
yagsvc `POST /ports/apps/{igdb_slug}/releases/{app_release_uuid}` SHALL parse a raw YAML body (not described in OpenAPI). The path ids SHALL override the required-but-ignored body ids. The steps SHALL be:
1. Infer `ua.lock_pointer` from the runner if absent; failure → 422 `ua-lock-pointer-unknown`.
2. Update the game's refs, ESRB and tags by IGDB slug. If no game exists, fetch it from IGDB and insert it, **committing immediately**. Not on IGDB → 404 `app-not-found`; more than one match → 500 `inconsistent-data`.
3. Resolve the publisher by exact name and the platform by slug; failure → 422.
4. Upsert the release by uuid and commit.
Owner: yagsvc · Producers: ports tooling, run from a developer devcontainer [Inferred] (Q-07) · [Confirmed] · Evidence: yagsvc `port/api.py:31-79`, `port/service.py:83,118-179`. Issue: X-44.

#### Scenario: Malformed YAML
- **WHEN** the body is not valid YAML
- **THEN** yagsvc returns 400 `malformed-body`

#### Scenario: Unknown publisher after a game insert
- **WHEN** the game was just fetched from IGDB and `descr.publisher` matches no company
- **THEN** yagsvc returns 422 `company-not-found`, the new game row stays committed, and no release is written
