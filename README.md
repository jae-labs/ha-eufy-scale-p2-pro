# Eufy Smart Scale P2 Pro

Standalone Home Assistant custom integration for Eufy Smart Scale P2 Pro (`T9149`). Reads EufyLife cloud measurements for each account profile. No scale controls.

## Stack

- Python 3.12+ and Home Assistant 2025.1+
- `aiohttp` (bundled with Home Assistant)
- Pytest and Ruff

## Sensors

Weight, body fat, body fat mass, muscle mass, skeletal muscle mass, bone mass, body water, subcutaneous fat, visceral fat, BMI, basal metabolic rate, body age, protein and heart rate. Available fields depend on the measurement. Each sensor reports its measurement time.

## Quick Start

1. Add `https://github.com/jae-labs/ha-eufy-scale-p2-pro` as a custom integration repository in HACS.
2. Install **Eufy Smart Scale P2 Pro** and restart Home Assistant.
3. In **Settings → Devices & Services → Add Integration**, select **Eufy Smart Scale P2 Pro** and enter your EufyLife email, password and account country.

The integration polls every 15 minutes and automatically signs in again when its session expires. Home Assistant requests reauthentication if credentials are rejected. EufyLife cloud access and a synced measurement are required. The existing Bluetooth integration can remain installed.

## Development

```bash
uv run --with pytest --with aiohttp pytest -v
uv run --with ruff ruff check .
python3 -m compileall -q custom_components
```

## Limitations

The EufyLife cloud protocol is undocumented. Model identification and individual metric values require validation against the P2 Pro. Profile sensors appear once measurements are available. Credentials are stored in the Home Assistant config entry.
