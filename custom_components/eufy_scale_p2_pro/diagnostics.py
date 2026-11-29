"""Diagnostics for Eufy Smart Scale P2 Pro (T9149)."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .coordinator import ScaleCoordinator

_META_KEYS = (
    "product_code",
    "model",
    "device_model",
    "device_type",
    "scale_type",
    "type",
    "update_time",
    "create_time",
)


def _summarize_record(record: dict[str, Any]) -> dict[str, Any]:
    scale_data = record.get("scale_data")
    summary: dict[str, Any] = {
        "keys": sorted(record.keys()),
        "has_customer_id": bool(record.get("customer_id")),
        "scale_data_type": type(scale_data).__name__,
        "scale_data_keys": sorted(scale_data.keys()) if isinstance(scale_data, dict) else [],
    }
    for key in _META_KEYS:
        if key in record:
            summary[key] = record[key]
    return summary


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: ConfigEntry,
) -> dict[str, Any]:
    coordinator: ScaleCoordinator = entry.runtime_data
    raw = coordinator.last_raw_records
    return {
        "raw_record_count": len(raw),
        "sample_records": [_summarize_record(r) for r in raw[:5]],
        "parsed_profile_count": len(coordinator.data or {}),
    }
