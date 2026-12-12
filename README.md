<p align="center">
<a href="https://github.com/jae-labs/ha-eufy-scale-p2-pro/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/jae-labs/ha-eufy-scale-p2-pro/ci.yml?branch=main&label=CI" alt="CI"></a>
<a href="https://app.codecov.io/gh/jae-labs/ha-eufy-scale-p2-pro"><img src="https://codecov.io/gh/jae-labs/ha-eufy-scale-p2-pro/branch/main/graph/badge.svg" alt="Integration test coverage"></a>
<a href="https://github.com/jae-labs/ha-eufy-scale-p2-pro/releases"><img src="https://img.shields.io/github/v/release/jae-labs/ha-eufy-scale-p2-pro" alt="Release"></a>
<a href="LICENSE"><img src="https://img.shields.io/github/license/jae-labs/ha-eufy-scale-p2-pro" alt="License"></a>
<a href="https://github.com/jae-labs/ha-eufy-scale-p2-pro/issues"><img src="https://img.shields.io/github/issues/jae-labs/ha-eufy-scale-p2-pro" alt="GitHub issues"></a>
<a href="https://github.com/jae-labs/ha-eufy-scale-p2-pro/stargazers"><img src="https://img.shields.io/github/stars/jae-labs/ha-eufy-scale-p2-pro" alt="GitHub stars"></a>
<a href="https://github.com/jae-labs/ha-eufy-scale-p2-pro/network"><img src="https://img.shields.io/github/forks/jae-labs/ha-eufy-scale-p2-pro" alt="GitHub forks"></a>
<a href="https://www.home-assistant.io"><img src="https://img.shields.io/badge/Home%20Assistant-custom%20integration-41bdf5?logo=homeassistant&logoColor=white" alt="Home Assistant"></a>
<a href="https://hacs.xyz"><img src="https://img.shields.io/badge/HACS-custom-41bdf5?logo=homeassistantcommunitystore&logoColor=white" alt="HACS"></a>
<a href="https://buymeacoffee.com/luiz1361"><img src="https://img.shields.io/badge/Buy%20Me%20A%20Coffee-donate-orange.svg?logo=buymeacoffee" alt="Buy Me A Coffee"></a>
</p>

Standalone Home Assistant custom integration dedicated exclusively to the **eufy Smart Scale P2 Pro (`T9149`)**.

Polls EufyLife cloud measurements directly (`api.eufylife.com`) with automatic session re-login.
Measurements with unusable timestamps are ignored in both sensor readings and hourly history. Boolean update timestamps are invalid, not a signal to fall back to creation time. Empty payloads do not replace the most recent measurement.
Nonfinite or overflowing values are ignored without discarding other measurements.
Diagnostics report a date range only for usable timestamps, while counting all received records.
The first successful history import backfills all available hourly statistics. Later polls import new hours and refresh the most recently imported hour only when the new report changes the bucket and retains all previously accepted sample timestamps, including duplicates. Older hours are not re-imported, even when a poll crosses into a new hour.

## Stack

- Python, Home Assistant
- `aiohttp`
- EufyLife Cloud HTTPS API (`api.eufylife.com`)
- Pytest and Ruff

## Entities

| Platform | Entities |
| --- | --- |
| `sensor` | Weight, Body fat, Body fat mass, Muscle mass, Skeletal muscle mass, Bone mass, Body water, Subcutaneous fat, Visceral fat, BMI, Basal metabolic rate, Body age, Protein, Heart rate (per account profile; each sensor reports `measurement_time` only when it has a usable reading) |

## Quick Start

Home Assistant compatibility is declared in [`hacs.json`](hacs.json).

### Home Assistant (HACS / Marketplace)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=jae-labs&repository=ha-eufy-scale-p2-pro&category=integration)

1. Add `https://github.com/jae-labs/ha-eufy-scale-p2-pro` as a custom **Integration** repository in HACS / Marketplace.
2. Install **Eufy Smart Scale P2 Pro** and restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration → Eufy Smart Scale P2 Pro** and sign in with your EufyLife account and its two-letter country code (for example, `IE`).

### Local Development

Python requirements are in [`pyproject.toml`](pyproject.toml) and the development version is in
[`.python-version`](.python-version). Use [`uv`](https://docs.astral.sh/uv/) with [`uv.lock`](uv.lock).

1. Run the test suite.

   ```bash
   uv run --locked --no-build pytest -v
   ```

2. Run the linter.

   ```bash
   uv run --locked --no-build ruff check .
   ```

Run the offline measurement properties with `uv run --locked --no-build pytest tests/test_measurement_properties.py`. They also run with the full suite.

Common commands:

| Command | Purpose |
| --- | --- |
| `uv run --locked --no-build pytest -v` | Run unit tests |
| `uv run --locked --no-build ruff check .` | Run Ruff lint checks |
| `python3 -m py_compile custom_components/eufy_scale_p2_pro/*.py custom_components/eufy_scale_p2_pro/api/*.py` | Verify syntax |

## Project Structure

```text
custom_components/eufy_scale_p2_pro/
  __init__.py                  integration setup and unload
  const.py                     domain and T9149 model constant
  config_flow.py               credentials and reauth flow
  coordinator.py               15m EufyLife cloud polling and statistics import
  diagnostics.py               redacted integration diagnostics
  sensor.py                    per-profile body composition sensors
  api/client.py                EufyLife login, automatic re-login, and measurement fetch
  api/measurements.py          T9149 filtering and sensor value mapping
  manifest.json                Home Assistant integration manifest
  strings.json                 UI strings
  translations/en.json         English translations
tests/                         unit tests for auth/re-login and measurement parsing
hacs.json                      HACS metadata
pyproject.toml                 test dependency declarations and pytest/Ruff configuration
uv.lock                        locked development and CI dependencies
```

## Contributing

See [CONTRIBUTING.md](https://github.com/jae-labs/ha-eufy-scale-p2-pro?tab=contributing-ov-file).

## Agent Notes

See [AGENTS.md](AGENTS.md).

## License

See [LICENSE](LICENSE).

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=jae-labs/ha-eufy-scale-p2-pro&type=date&legend=top-left)](https://www.star-history.com/#jae-labs/ha-eufy-scale-p2-pro&type=date&legend=top-left)
