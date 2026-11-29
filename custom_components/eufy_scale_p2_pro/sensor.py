"""Read-only scale sensors."""
from datetime import UTC, datetime
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .api.measurements import FIELDS, value
from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = entry.runtime_data
    known = set()

    def add_profiles():
        new = set(coordinator.data or {}) - known
        if new:
            async_add_entities(ScaleSensor(coordinator, entry, customer, key) for customer in new for key in FIELDS)
            known.update(new)

    add_profiles()
    entry.async_on_unload(coordinator.async_add_listener(add_profiles))


class ScaleSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry, customer, key):
        super().__init__(coordinator)
        self.customer, self.key = customer, key
        self._attr_unique_id = f"{entry.entry_id}_{customer}_{key}"
        self._attr_name, self._attr_native_unit_of_measurement = FIELDS[key][:2]
        if key in ("weight", "body_fat_mass", "muscle_mass", "skeletal_muscle_mass", "bone_mass"):
            self._attr_device_class = SensorDeviceClass.WEIGHT
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{entry.entry_id}_{customer}")}, name=f"P2 Pro profile {customer[-6:]}", manufacturer="Eufy", model="Smart Scale P2 Pro")

    @property
    def native_value(self):
        return value(self.coordinator.data.get(self.customer, {}).get("values", {}), self.key)

    @property
    def extra_state_attributes(self):
        timestamp = self.coordinator.data.get(self.customer, {}).get("timestamp")
        return {"measurement_time": datetime.fromtimestamp(timestamp, UTC).isoformat()} if timestamp else {}
