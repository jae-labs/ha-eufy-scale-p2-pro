# AGENTS.md

## Overview

- Standalone Home Assistant custom integration (`eufy_scale_p2_pro`) exclusively for the eufy Smart Scale P2 Pro (`T9149`).
- Direct EufyLife Cloud (`api.eufylife.com`) polling with automatic session re-login on expiry or rejection.

## Commands

- `uv run --with pytest --with aiohttp pytest -v` — run unit tests
- `uv run --with ruff ruff check .` — lint

## Constraints

- Scope strictly to `T9149`; ignore all other devices.
- Re-authenticate automatically before token expiry and on session rejection so users do not have to log in every 30 days.
- Keep zero external pip dependencies beyond Home Assistant's bundled `aiohttp`; keep `uv.lock` untracked.
