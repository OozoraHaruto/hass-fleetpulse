"""Sensor platform for FleetPulse."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_SELECTED_SENSOR_KEYS,
    CONF_SENSOR_FILTER_MODE,
    DOMAIN,
    FILTER_EXCLUDE,
)
from .entity import FleetPulseEntity
from .models import (
    FleetPulseSensorDescription,
    apply_sensor_filter,
    discover_sensor_descriptions,
    get_sensor_native_value,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up FleetPulse sensors for a config entry."""
    runtime = hass.data[DOMAIN][entry.entry_id]
    coordinator = runtime["coordinator"]
    known_keys: set[str] = set()

    @callback
    def async_add_discovered_sensors() -> None:
        descriptions = discover_sensor_descriptions(coordinator.data or {})
        discovered_keys = [description.key for description in descriptions]
        active_keys = set(
            apply_sensor_filter(
                discovered_keys,
                entry.options.get(CONF_SENSOR_FILTER_MODE, FILTER_EXCLUDE),
                entry.options.get(CONF_SELECTED_SENSOR_KEYS, []),
            )
        )
        new_entities = [
            FleetPulseSensor(runtime, entry, description)
            for description in descriptions
            if description.key in active_keys and description.key not in known_keys
        ]
        known_keys.update(entity.entity_description.key for entity in new_entities)
        if new_entities:
            async_add_entities(new_entities)

    async_add_discovered_sensors()
    entry.async_on_unload(coordinator.async_add_listener(async_add_discovered_sensors))


class FleetPulseSensor(FleetPulseEntity, SensorEntity):
    """FleetPulse stats sensor."""

    entity_description: FleetPulseSensorDescription

    def __init__(
        self,
        runtime: dict,
        entry: ConfigEntry,
        description: FleetPulseSensorDescription,
    ) -> None:
        super().__init__(runtime, entry, description)
        self._attr_device_class = description.device_class
        self._attr_state_class = description.state_class
        self._attr_native_unit_of_measurement = description.native_unit_of_measurement
        self._attr_entity_category = description.entity_category
        self._attr_options = description.options
        self._attr_name = description.name

    @property
    def native_value(self):
        """Return the native sensor value from coordinator memory."""
        return get_sensor_native_value(
            self.entity_description, self.coordinator.data or {}
        )

    @property
    def available(self) -> bool:
        """Return whether this sensor currently has a value."""
        return super().available and self.native_value is not None
