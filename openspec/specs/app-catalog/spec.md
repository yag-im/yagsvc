# app-catalog Specification

## Purpose
Defines the Catalog component: resolving app releases, presenting release details, searching the catalog,
auto-completing release names, and filtering listings by the requesting user's age.

## Requirements
### Requirement: Release identifiers
A release identifier SHALL be interpreted as the release `uuid` when it is exactly 36 characters long, otherwise as
the numeric release `id` when it consists only of decimal digits; any other identifier SHALL be treated as not found.

#### Scenario: Human-readable id
- **WHEN** the identifier is `1234`
- **THEN** the release with `id` 1234 is resolved

### Requirement: Release visibility
Only releases whose `is_visible` is true SHALL be resolvable, searchable or listed. Resolving an unknown or invisible
release SHALL fail with `app-release-not-found` (`app_release_uuid` = the identifier).

#### Scenario: Hidden release
- **WHEN** `GET /apps/{id}` names a release with `is_visible = false`
- **THEN** the response is `app-release-not-found`

### Requirement: Release details
`GET /apps/{app_release_uuid}` SHALL return the Release Details contract built from the release, its game, its
platform and the names of its companies. The same resolution and details SHALL be provided to App Launch through
`ResolveRunnableRelease`.

#### Scenario: Company names resolved
- **WHEN** the release's `companies` contains `{id: 7, publisher: true}` and company 7 is named `Sierra`
- **THEN** the details contain `{id: 7, name: "Sierra", publisher: true, ...}`

### Requirement: External reference normalization
In release details, game `refs` values equal to `-1` or the empty string SHALL be returned as `null`.

#### Scenario: Unset external reference
- **WHEN** the game's `refs.mg_id` is stored as `-1`
- **THEN** the details contain `"mg_id": null`

### Requirement: Age mode derivation
The age mode SHALL be `T` (teen) when no user id is given or the user does not exist; otherwise it SHALL be derived
from the user's age in completed years on the current UTC date: below 13 → `K` (kid), below 18 → `T`, otherwise `A`
(adult).

#### Scenario: 15-year-old user
- **WHEN** the requesting user turned 15 last month
- **THEN** the age mode is `T`

### Requirement: Age mode filters
Listings SHALL contain only releases whose game passes the age-mode filter: `K` admits ESRB rating id < 10, or tag
`kids`, or genre `1000000` without tags `adults` and `mature`; `T` admits ESRB rating id < 11, or no ESRB rating
without tags `adults` and `mature`; `A` admits all.

#### Scenario: Mature game hidden from teens
- **WHEN** a game has ESRB rating id 11 and the age mode is `T`
- **THEN** none of its releases are listed

### Requirement: Catalog search
`POST /apps/search` with a Search Request SHALL return `{apps: [Search Result Item]}` of visible, age-filtered releases
(age mode from `user_id`) matched by exactly one mode, the first present of: `app_name`, `publisher_name`, `lang`,
`my_stuff`, or none (all releases).

#### Scenario: Name wins over language
- **WHEN** both `app_name: "monkey"` and `lang: "de"` are sent
- **THEN** results are matched on name only

### Requirement: Search matching
Mode `app_name` SHALL match a case-insensitive substring of the release name, the game name or any game alternative
name. Mode `publisher_name` SHALL match a case-insensitive substring of the name of a company flagged `publisher` in
the release. Mode `lang` SHALL match the release language exactly.

#### Scenario: Alternative name
- **WHEN** `app_name: "kq1"` and a game's alternative names include `KQ1`
- **THEN** that game's visible releases are returned

### Requirement: Search ordering and paging
Modes other than `my_stuff` SHALL order by `order_by`: `ts_added` → release `uuid` descending; `year_released` → year
descending, then `uuid` descending; `name` or `null` → release name ascending. Every mode SHALL skip `offset` results
and return at most `min(limit, 200)`.

#### Scenario: Limit cap
- **WHEN** `limit: 1000` is sent
- **THEN** at most 200 items are returned

### Requirement: My-stuff search
Mode `my_stuff` SHALL list the releases whose ids are in the user's `apps_lib.favorite_games` (`FAVORITES`, ordered by
release name) or `apps_lib.recently_played_games` (`RECENTLY_PLAYED`, ordered as in the list), ignoring `order_by`,
and SHALL return an empty list when the user does not exist, has no `apps_lib`, or the list is empty.

#### Scenario: Recently played order
- **WHEN** the user's `recently_played_games` is `[7, 3, 9]`
- **THEN** visible, age-appropriate releases are returned in the order 7, 3, 9

### Requirement: Name auto-completion
`POST /apps/search/acl` with an Auto-Complete Request SHALL return `{acl: [string]}` with at most 25 names of visible,
age-filtered releases (age mode from `user_id`), restricted to names containing `app_name` case-insensitively when
it is given.

#### Scenario: Auto-complete by name
- **WHEN** `{app_name: "isl"}` is posted
- **THEN** up to 25 visible release names containing `isl` are returned

## Contracts

All contracts in this section are normative.

### Release Details (response)

| Member | Type | Source |
|---|---|---|
| `id` | integer | release |
| `uuid` | string | release |
| `uuidv4` | string \| null | release (legacy) |
| `name` | string \| null | release |
| `lang` | string \| null | release |
| `year_released` | integer \| null | release |
| `is_visible` | boolean \| null | release |
| `app_reqs` | App Requirements | release |
| `distro` | `{files: [string], format: string, url: string}` | release |
| `runner` | `{name: string, ver: string \| null, window_system: "x11" \| "wayland" \| null}` | release |
| `platform` | `{id: integer, name, abbreviation, alternative_name, slug: string \| null}` | release platform |
| `companies` | `[{id: integer, name, developer, porting, publisher, supporting}]` (all but `id` nullable) | release, names from companies |
| `media_assets_localized` | Media Assets \| null | release |
| `igdb` | `{id: integer, slug: string, similar_ids: [integer] \| null}` | game |
| `alternative_names` | [string] \| null | game |
| `esrb_rating` | integer \| null | game |
| `long_descr`, `short_descr` | string \| null | game |
| `tags` | [string] \| null | game |
| `addl_artifacts` | object \| null | game |
| `media_assets` | Media Assets | game |
| `refs` | `{ag_id: string \| integer \| null, lutris_id: string \| null, mg_id: integer \| null, pcgw_id: string \| null, qz_id: integer \| null}` | game |

### App Requirements

| Member | Type | Default |
|---|---|---|
| `screen_width`, `screen_height` | integer | required |
| `color_bits` | integer \| null | null |
| `midi` | boolean | false |
| `loading_duration` | integer seconds \| null | 0 |
| `ua.lock_pointer` | boolean | false |
| `hw.gpu` | `INTEL_UHD_P630` \| `INTEL_UHD_750` \| `NVIDIA_GTX_1060` \| `NVIDIA_TESLA_V100S` \| `NVIDIA_L4` \| null | null |
| `hw.memory`, `hw.memory_shared` | integer bytes | 0 |
| `hw.nanocpus` | integer | 0 |

### Media Assets

`{cover: {image_id: string} | null, screenshots: [{width: integer, height: integer, image_id: string}] | null}`

### Search Request (closed)

| Member | Type | Default |
|---|---|---|
| `app_name` | string, min 2 chars \| null | null |
| `publisher_name` | string \| null | null |
| `lang` | string \| null | null |
| `my_stuff` | `FAVORITES` \| `RECENTLY_PLAYED` \| null | null |
| `user_id` | integer \| null | null |
| `offset` | integer | 0 |
| `limit` | integer | 100 |
| `order_by` | `ts_added` \| `year_released` \| `name` \| null | `ts_added` |

### Search Result Item

| Member | Type | Source |
|---|---|---|
| `id` | string | release id as decimal string |
| `name` | string \| null | release name |
| `lang` | string \| null | release |
| `year_released` | integer \| null | release |
| `slug` | string \| null | game `igdb.slug` |
| `platform` | string \| null | platform slug |
| `distro_format` | string \| null | release `distro.format` |
| `esrb_rating` | integer \| null | game |
| `tags` | [string] \| null | game |
| `cover_image_id` | string \| null | release media cover if the release has media assets, else game media cover |

### Auto-Complete Request (closed)

`app_name` (string, min 2 \| null), `publisher_name` (string, min 2 \| null), `my_stuff` (as above \| null),
`user_id` (integer \| null).

## Open Questions

- **OQ-CAT-1 [Product]**: A release referencing a company absent from the company table currently fails with
  `internal-server`; a game without `media_assets` would fail the same way. Decide the intended handling.
- **OQ-CAT-2 [Product]**: Auto-completion accepts `publisher_name` and `my_stuff` but ignores them, and its result
  order is unspecified. Decide whether they should filter and how results are ordered.
- **OQ-CAT-3 [Product]**: `offset` and `limit` have no lower bound; negative values currently produce a database
  error (`internal-server`).
- **OQ-CAT-4 [Product]**: A 36-character identifier is always treated as a uuid, even if numeric. Confirm.
- **OQ-CAT-5 [Product]**: ESRB rating ids are assumed to follow IGDB's enumeration (10 = T, 11 = M). Confirm.
- **OQ-CAT-6 [Product]**: `apps_lib.favorite_games` and `recently_played_games` hold release ids, not game ids, and
  are maintained only through the account `PUT`/`PATCH` operations. Confirm naming and ownership.
- **OQ-CAT-7 [Product]**: `order_by: null` sorts by name, while omission sorts by `ts_added`. Confirm.

## Non-Requirements

- Query construction and indexing strategy are not specified.
