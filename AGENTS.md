# AGENTS.md

## Overview

- Standalone Home Assistant custom integration (`eufy_scale_p2_pro`) exclusively for the eufy Smart Scale P2 Pro (`T9149`).
- Direct EufyLife Cloud (`api.eufylife.com`) polling with automatic session re-login on expiry or rejection.

## Commands

- `uv run --locked --no-build ruff check .` — lint
- `lefthook run pre-commit` — run configured pre-commit checks (`lefthook.yml`)

## Constraints

- Scope strictly to `T9149`; ignore all other devices.
- Re-authenticate automatically before token expiry and on session rejection so users do not have to log in every 30 days.
- Keep zero external pip dependencies beyond Home Assistant's bundled `aiohttp`. Commit `uv.lock` whenever development dependencies change.
- All code changes must go through a pull request with passing CI checks; merge only after CI passes.
- Every time code changes, scan and update affected docs and CI workflows in the same change.

## Testing

Follow the [JAE Labs testing guidelines](https://github.com/jae-labs/.github/blob/main/AGENTS.md#testing).

- Run `uv run --locked --no-build pytest -v` for unit tests.

## Engineering Principles & Org Standards

Follow the shared JAE Labs [engineering principles](https://github.com/jae-labs/.github/blob/main/AGENTS.md#engineering-principles), [CI and security](https://github.com/jae-labs/.github/blob/main/AGENTS.md#ci-and-security), [dependencies and releases](https://github.com/jae-labs/.github/blob/main/AGENTS.md#dependencies-and-releases), and [pull request rules](https://github.com/jae-labs/.github/blob/main/AGENTS.md#pull-requests).
