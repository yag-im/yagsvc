# user-accounts Specification

## Purpose
Defines the Accounts component: reading and updating user profiles and signing users in through OAuth provider
accounts. Users come into existence only through OAuth sign-in; there is no operation to create or delete a user
explicitly (OQ-ACC-4).

## Requirements
### Requirement: User resource
Account operations SHALL return users in the User contract shape.

#### Scenario: Read contract
- **WHEN** a client reads an existing user
- **THEN** the body contains exactly `id`, `email`, `name`, `tz`, `apps_lib`, `dob`, `is_active`

### Requirement: Retrieve a user
`GET /users/{user_id}` SHALL return the user, or `user-not-found` when no user has that id.

#### Scenario: Unknown user
- **WHEN** `GET /users/999999` is called and no such user exists
- **THEN** the response is `user-not-found` with detail `User '999999' was not found.`

### Requirement: Replace a user
`PUT /users/{user_id}` with a User Replacement body SHALL overwrite all six mutable fields with the given values
(nullable fields accept explicit `null`) and return the updated user, or `user-not-found`.

#### Scenario: Missing required field
- **WHEN** a `PUT` body omits `tz`
- **THEN** the response is a `validation` problem and the user is unchanged

### Requirement: Partially update a user
`PATCH /users/{user_id}` with a User Patch body SHALL change exactly the members present in the body, setting a member
sent as `null` to `null`, and return the updated user, or `user-not-found`. An empty body SHALL change nothing and
return the current user.

#### Scenario: Clear a nullable field
- **WHEN** `PATCH /users/1` is sent with `{"name": null}`
- **THEN** user 1's `name` becomes `null` and other fields are unchanged

#### Scenario: Empty patch
- **WHEN** `PATCH /users/1` is sent with `{}`
- **THEN** the response is 200 with the unchanged user

### Requirement: OAuth sign-in
`POST /users/oauth/sign_in` with an OAuth Sign-In body SHALL return, with status 200, the user bound to the OAuth link
identified by (`provider`, `provider_user_id`), creating link and/or user as specified below. Inactive users SHALL be
returned unchanged; deciding whether to admit them is the caller's responsibility.

#### Scenario: Inactive user
- **WHEN** the linked user has `is_active = false`
- **THEN** the user is returned with `is_active = false` and no error

### Requirement: Existing linked account
When the link exists and is bound to a user, sign-in SHALL return that user and SHALL NOT modify the link, its stored
token, or the user.

#### Scenario: Repeat sign-in with a new token
- **WHEN** a linked account signs in again with a different `token`, `email` and `name`
- **THEN** the existing user is returned and neither the stored token nor the user's email or name changes

### Requirement: First sign-in
When no link exists, sign-in SHALL create a user with the given `email` and `name` (other fields take their database
defaults) and a link bound to it that stores `token` and the current UTC time as `created_at`, and SHALL return the
new user.

#### Scenario: New account
- **WHEN** `{provider: "google", provider_user_id: "42", token: {...}, email: "a@b.c", name: "A"}` is posted and no
  link exists
- **THEN** a user with that email and name and a link holding the token exist, and the new user is returned

### Requirement: Unbound link
When the link exists but is bound to no user, sign-in SHALL, while holding an exclusive lock on the link, bind it to a
new user created from `email` and `name` unless it has meanwhile been bound, and SHALL return the bound user.

#### Scenario: Orphaned link
- **WHEN** the link `google`/`42` exists without a user
- **THEN** a new user is created, the link is bound to it, and that user is returned

### Requirement: Concurrent first sign-in
When concurrent first sign-ins for the same account race, exactly one link and one bound user SHALL result; a request
whose link creation violates the OAuth-link uniqueness invariant SHALL discard only its own uncommitted user and link
and return the user bound to the winning link.

#### Scenario: Lost race
- **WHEN** another request creates the link between this request's lookup and its insert
- **THEN** this request returns the other request's user and no extra user persists

## Contracts

All contracts in this section are normative.

### User (response)

| Member | Type |
|---|---|
| `id` | integer |
| `email` | string \| null |
| `name` | string \| null |
| `tz` | string |
| `apps_lib` | object \| null |
| `dob` | date (`YYYY-MM-DD`) |
| `is_active` | boolean |

### User Replacement (request, closed)

All of `email` (string \| null), `name` (string \| null), `tz` (string), `apps_lib` (object \| null), `dob` (date),
`is_active` (boolean) are required.

### User Patch (request, closed)

Any subset of `email`, `name`, `tz`, `apps_lib`, `dob`, `is_active`; each member may be `null` (OQ-ACC-2).

### OAuth Sign-In (request, closed)

| Member | Type | Required |
|---|---|---|
| `provider` | string, max 50 chars | yes |
| `provider_user_id` | string, max 256 chars | yes |
| `token` | object | yes |
| `email` | string \| null | no |
| `name` | string \| null | no |

## Open Questions

- **OQ-ACC-1 [Product]**: `provider_user_id` is unique across all providers. Signing in with a `provider_user_id`
  already linked under a different provider currently fails with `internal-server`. Decide whether ids should be
  unique per provider, or what the error should be.
- **OQ-ACC-2 [Product]**: `PATCH` accepts `null` for `tz`, `dob` and `is_active`; the result depends on database
  NOT NULL rules that are not known (likely `internal-server`). Decide whether these fields are nullable.
- **OQ-ACC-3 [Product]**: Users created by sign-in get the database default `dob` (the sign-up date), so they are
  treated as under 13 in catalog age filtering until `dob` is set. Confirm this is intended.
- **OQ-ACC-4 [Product]**: There is no way to delete or deactivate a user other than `PUT`/`PATCH` of `is_active`, and
  no explicit creation. Confirm.
- **OQ-ACC-5 [Product]**: The provider token is stored only on link creation and never refreshed; `email` and `name`
  are never updated from the provider. Confirm.

## Non-Requirements

- The table name `flask_dance_oauth` reflects a previous framework; no compatibility with that framework is required
  beyond the table layout in `data-persistence`.
