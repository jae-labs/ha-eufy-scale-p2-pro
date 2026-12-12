"""Diagnostics for Eufy Smart Scale P2 Pro (T9149)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api.measurements import parse_measurement_time
from .coordinator import ScaleCoordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    coordinator: ScaleCoordinator = entry.runtime_data
    raw = coordinator.last_raw_records
    timestamps = [parsed[0] for record in raw if (parsed := parse_measurement_time(record)) is not None]
    return {
        "raw_record_count": len(raw),
        "oldest_time": min(timestamps) if timestamps else None,
        "newest_time": max(timestamps) if timestamps else None,
        "parsed_profile_count": len(coordinator.data or {}),
        "named_profile_count": len(coordinator.client.customer_names),
        "imported_stat_points": coordinator.imported_stat_points,
    }
