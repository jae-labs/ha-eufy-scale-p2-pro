"""Sensors for Eufy Smart Scale P2 Pro (T9149)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api.measurements import FIELDS, value
from .const import DOMAIN, MODEL_P2_PRO
from .coordinator import ScaleCoordinator

_WEIGHT_KEYS = frozenset(
    {"weight", "body_fat_mass", "muscle_mass", "skeletal_muscle_mass", "bone_mass"}
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: ScaleCoordinator = entry.runtime_data
    known: set[str] = set()

    def add_profiles() -> None:
        new = set(coordinator.data or {}) - known
        if new:
            async_add_entities(
                ScaleSensor(coordinator, entry, customer, key)
                for customer in new
                for key in FIELDS
            )
            known.update(new)

    add_profiles()
    entry.async_on_unload(coordinator.async_add_listener(add_profiles))


class ScaleSensor(CoordinatorEntity[ScaleCoordinator], SensorEntity):
    """Profile measurement sensor for T9149."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: ScaleCoordinator,
        entry: ConfigEntry,
        customer: str,
        key: str,
    ) -> None:
        super().__init__(coordinator)
        self.customer = customer
        self.key = key
        self._attr_unique_id = f"{entry.entry_id}_{customer}_{key}"
        self._attr_name, self._attr_native_unit_of_measurement = FIELDS[key][:2]
        if key in _WEIGHT_KEYS:
            self._attr_device_class = SensorDeviceClass.WEIGHT
        profile_name = coordinator.client.customer_names.get(customer)
        device_name = (
            f"P2 Pro {profile_name}"
            if profile_name
            else f"P2 Pro profile {customer[-6:]}"
        )
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{customer}")},
            name=device_name,
            manufacturer="eufy",
            model=f"Smart Scale P2 Pro ({MODEL_P2_PRO})",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.entity_id:
            self.coordinator.import_entity_history(
                self.entity_id, self.customer, self.key
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        if self.entity_id:
            self.coordinator.import_entity_history(
                self.entity_id, self.customer, self.key
            )
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> float | None:
        return value(
            (self.coordinator.data or {}).get(self.customer, {}).get("values", {}),
            self.key,
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        timestamp = (self.coordinator.data or {}).get(self.customer, {}).get("timestamp")
        if not timestamp or self.native_value is None:
            return {}
        return {"measurement_time": datetime.fromtimestamp(timestamp, UTC).isoformat()}
