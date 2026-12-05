# app-release-publishing Specification

## Purpose
Defines the Publishing component: registering or updating app releases ("ports") from a release descriptor,
bootstrapping missing game records from IGDB, and publishing release media to the CDN bucket.

## Requirements
### Requirement: Descriptor body
`POST /ports/apps/{igdb_slug}/releases/{app_release_uuid}` SHALL accept a YAML document (JSON is valid YAML) conforming
to the Release Descriptor contract. A body that is not valid YAML SHALL fail with `malformed-body` whose `error` is the
parser message with whitespace runs collapsed to single spaces; a contract violation SHALL fail with `validation`.

#### Scenario: Broken YAML
- **WHEN** the body is `descr: [`
- **THEN** the response is `malformed-body` with the parser message in `error`

#### Scenario: Unknown descriptor member
- **WHEN** `descr` contains `foo: 1`
- **THEN** the response is a `validation` problem

### Requirement: Release identity
The path parameters `igdb_slug` and `app_release_uuid` SHALL identify the game and the release; the descriptor's
`igdb_slug` and `uuid` SHALL NOT be used (OQ-PUB-1). On success the response SHALL be `{app_release_uuid}` with the
path value.

#### Scenario: Descriptor uuid differs from path
- **WHEN** the path uuid is `A` and `descr.uuid` is `B`
- **THEN** the release is stored under uuid `A` and the response is `{"app_release_uuid": "A"}`

### Requirement: Lock-pointer derivation
When `descr.reqs.ua` or `descr.reqs.ua.lock_pointer` is absent, the lock-pointer value SHALL be derived from the
runner name (case-insensitive) and installer tasks by the Lock-Pointer Rules contract; when no rule decides, the
operation SHALL fail with `ua-lock-pointer-unknown` (`runner` = the runner name). An explicit value SHALL be kept.

#### Scenario: Unknown runner
- **WHEN** `runner.name` is `pcem` and `reqs.ua` is absent
- **THEN** the response is `ua-lock-pointer-unknown` with `runner` = `pcem`

#### Scenario: Windows 3.11 under dosbox-x
- **WHEN** the runner is `dosbox-x` and the first installer task with a `dosbox` key has `flavor: WIN311`
- **THEN** the stored lock-pointer value is false

### Requirement: Game update
The service SHALL update every game whose `igdb.slug` equals the path `igdb_slug`, setting `refs` to the descriptor
refs (all five members), `esrb_rating` when the descriptor value is non-zero, and `tags` when non-empty. If more than
one game matches, the operation SHALL fail with `inconsistent-data`.

#### Scenario: Duplicate games
- **WHEN** two games have `igdb.slug` = `loom`
- **THEN** the response is `inconsistent-data` and no game is changed

### Requirement: Game bootstrap
When no game matches, the service SHALL fetch the game from IGDB by slug; if IGDB has none, the operation SHALL fail
with `app-not-found`; otherwise it SHALL create a game per the IGDB Game Mapping contract and persist it immediately,
before the remaining steps (OQ-PUB-3).

#### Scenario: Unknown everywhere
- **WHEN** neither the catalog nor IGDB has slug `no-such-game`
- **THEN** the response is `app-not-found` with `igdb_slug` = `no-such-game`

### Requirement: Reference resolution
The service SHALL resolve `descr.publisher` to the company with exactly that name, else fail with `company-not-found`,
and `descr.platform` to the platform with that slug, else fail with `platform-not-found`.

#### Scenario: Unknown publisher
- **WHEN** no company is named `Acme`
- **THEN** the response is `company-not-found` with `publisher` = `Acme`

### Requirement: Release upsert
The service SHALL create or replace the release with the path uuid from the descriptor per the Release Mapping
contract; an existing release SHALL keep its `id`, and concurrent creation of the same uuid SHALL result in one
release.

#### Scenario: Existing release updated in place
- **WHEN** a release with the path uuid exists with `id` 55
- **THEN** after the upsert it still has `id` 55 and the descriptor's values

### Requirement: IGDB access
The service SHALL call IGDB per the IGDB Integration contract, using an access token obtained with
`APP_IGDB_CLIENT_ID`/`APP_IGDB_CLIENT_SECRET` (else `missing-setting`) and reused for 24 hours per instance. Token,
network or IGDB error responses SHALL fail with `igdb-failed`.

#### Scenario: Token rejected
- **WHEN** the token endpoint responds without `access_token`
- **THEN** the response is `igdb-failed`

### Requirement: IGDB resilience
IGDB and token requests SHALL be retried up to 5 times with exponential backoff (factor 3 s) on HTTP 429, 500, 502,
503 and 504, SHALL use a 3 s connect and 120 s read timeout, and result pages SHALL be fetched at most every 0.25 s.

#### Scenario: Transient 503
- **WHEN** IGDB answers 503 once and then succeeds
- **THEN** the operation succeeds

### Requirement: Publish media
`POST .../publish` SHALL find the release with the path uuid whose game has the path slug, regardless of visibility,
else fail with `app-release-not-found` (with `igdb_slug`); upload its media per the Media Publishing contract to bucket
`APP_PORTS_CDN_BUCKET` using AWS profile `APP_PORTS_AWS_PROFILE`; return 204; and change no persistent data.

#### Scenario: S3 rejects the upload
- **WHEN** the bucket denies access
- **THEN** the response is `s3-failed`

#### Scenario: IGDB image unavailable
- **WHEN** downloading an IGDB screenshot fails
- **THEN** the response is `igdb-failed`

## Contracts

All contracts in this section are normative.

### Release Descriptor (request, closed at every level)

| Member | Type | Default |
|---|---|---|
| `descr.distro` | `{format: string, url: string, files: [string]}` | `files` = [] |
| `descr.esrb_rating` | integer \| null | null |
| `descr.igdb_slug` | string | required |
| `descr.lang` | string | required |
| `descr.media_assets` | `{cover: {image_id} \| null, screenshots: [{width, height, image_id}] \| null}` \| null | null |
| `descr.name` | string | required |
| `descr.platform` | string (platform slug) | required |
| `descr.publisher` | string (company name) | required |
| `descr.refs` | `{ag_id: string \| integer \| null, lutris_id: string \| null, mg_id: integer \| null, pcgw_id: string \| null, qz_id: integer \| null}` | required; members default null |
| `descr.reqs` | `{screen_width: integer, screen_height: integer, color_bits: integer \| null, midi: boolean \| null, ua: {lock_pointer: boolean \| null} \| null, loading_duration: integer \| null}` | `midi` false, `loading_duration` 0 |
| `descr.runner` | `{name: string, ver: string}` | required |
| `descr.uuid` | string | required |
| `descr.year_released` | integer | required |
| `descr.is_visible` | boolean | true |
| `descr.tags` | [string] \| null | [] |
| `installer.tasks` | [object] | [] |

### Lock-Pointer Rules

| Runner | Lock pointer |
|---|---|
| `scummvm`, `qemu`, `wine` | false |
| `dosbox`, `dosbox-staging` | true |
| `dosbox-x` | first installer task having key `dosbox`: false if its `flavor` is `WIN311`, else true |
| `retroarch` | scanning installer tasks having key `retroarch`, then their `tasks` having key `gen_run_script`: first whose `core` (default `default`) is `fuse` → false, or is `same_cdi`, `genesis_plus_gx`, `puae`, `mame` → true |
| other | no rule |

### IGDB Game Mapping

Game created from the first IGDB game with the slug; members without a value are omitted:

| Game member | IGDB source |
|---|---|
| `name` | `name` |
| `alternative_names` | `alternative_names[].name` |
| `companies` | `involved_companies` (as returned) |
| `esrb_rating` | `rating` of the first `age_ratings` item with `category` = 1 |
| `genres` | `genres[].id` (OQ-PUB-2) |
| `platforms` | `platforms` |
| `short_descr` | `summary` |
| `long_descr` | `storyline` |
| `media_assets` | `{cover: {image_id: cover.image_id} \| null, screenshots: [{height, width, image_id}]}` |
| `igdb` | `{id, slug, similar_ids: similar_games or []}` |
| `refs`, `esrb_rating`, `tags` | overridden as in the Game update requirement |

### Release Mapping

| Release member | Value |
|---|---|
| `uuid` | path `app_release_uuid` |
| `game_id` | the matched or bootstrapped game |
| `platform_id` | resolved platform |
| `companies` | `[{id: <publisher id>, publisher: true, developer: false, porting: false, supporting: false}]` |
| `app_reqs` | `descr.reqs` with the final `ua.lock_pointer` |
| `distro`, `runner`, `name`, `lang`, `year_released`, `is_visible` | from `descr` |
| `media_assets` | `descr.media_assets`, or none |

### IGDB Integration

- Token: `POST https://id.twitch.tv/oauth2/token?client_id=…&client_secret=…&grant_type=client_credentials`;
  the JSON response's `access_token` is used.
- Query: `POST https://api.igdb.com/v4/games` with headers `Client-ID`, `Authorization: Bearer <token>`,
  `Accept: application/json` and body
  `fields *, alternative_names.name, bundles.name, cover.image_id, franchises.name, game_modes.name, genres.name,
  involved_companies.*, game_engines.name, release_dates.human, release_dates.region, age_ratings.category,
  age_ratings.rating, age_ratings.synopsis, age_ratings.content_descriptions.description, screenshots.image_id,
  screenshots.height, screenshots.width; where slug = "<slug>"; sort id asc;` followed by
  `offset <n>;limit 500;`, repeated with `n` += 500 until an empty list.
- A response that is not a list (and not empty), or whose first element has no `id` and a `status` other than 200,
  is an IGDB error.

### Media Publishing

| Media | Source | Bucket key | Condition |
|---|---|---|---|
| release cover | file `{APP_PORTS_DATA_MEDIA_DIR}/covers/{image_id}.jpg` | `covers/{image_id}.jpg` | release has media assets with a cover |
| release screenshots | files `{APP_PORTS_DATA_MEDIA_DIR}/screenshots/{image_id}.jpg` | `screenshots/{image_id}.jpg` | release has media assets with screenshots |
| game cover | `https://images.igdb.com/igdb/image/upload/t_cover_big/{image_id}.jpg` | `covers/{image_id}.jpg` | release has no media assets and the game has a cover |
| game screenshots | `https://images.igdb.com/igdb/image/upload/t_screenshot_huge/{image_id}.jpg` | `screenshots/{image_id}.jpg` | always, for each game screenshot |

IGDB image downloads use a 3 s connect and 10 s read timeout.

## Open Questions

- **OQ-PUB-1 [Product]**: `descr.igdb_slug` and `descr.uuid` are required but ignored; a mismatch with the path is
  silently accepted. Decide whether to reject mismatches or drop the members.
- **OQ-PUB-2 [Architecture]**: IGDB genre ids are currently written as strings into an integer-array column;
  whether the database accepts them is unverified. Intended type: integer ids.
- **OQ-PUB-3 [Architecture]**: The bootstrapped game is persisted before publisher/platform validation, so a
  `company-not-found`/`platform-not-found` response can leave a new game behind. Decide whether the whole upsert
  must be atomic.
- **OQ-PUB-4 [Product]**: Release hardware requirements (`app_reqs.hw`) cannot be set through the descriptor, so
  published releases always have default hardware requirements. Confirm.
- **OQ-PUB-5 [Product]**: The release `companies` list is replaced by a single publisher entry on every upsert, and
  game `refs` are fully replaced. Confirm.
- **OQ-PUB-6 [Product]**: `publish` is documented as also uploading app bundle files, but only media are uploaded;
  it also ignores release visibility. Confirm scope.
- **OQ-PUB-7 [Product]**: Callers of the publishing operations are not documented (assumed: porting tools).

## Non-Requirements

- The YAML parser, HTTP client and AWS SDK are not specified.
