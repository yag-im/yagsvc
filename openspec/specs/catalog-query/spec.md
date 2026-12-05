# catalog-query Specification

## Purpose

Describes how yagsvc filters catalogue search results by the requesting user's age mode. Shared contracts and system context live in the `yag-specs` store.

## Requirements

### Requirement: Age-mode filtering of search results
yagsvc search SHALL return only visible releases, filtered by the requesting user's age mode:
- `K`: ESRB < 10, or tag `kids`, or genre 1000000 without the `adults`/`mature` tags;
- `T` (also anonymous users): ESRB < 11, or no ESRB and no `adults`/`mature` tags;
- `A`: everything.
Owner: yagsvc · [Confirmed] · Evidence: yagsvc `app/service.py:311-345`.

#### Scenario: Anonymous visitor
- **WHEN** an anonymous request searches
- **THEN** teen rules apply
