"""Sensor platform for FleetPulse."""

from __future__ import annotations

from typing import cast

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_SELECTED_SENSOR_GROUP_KEYS,
    CONF_SELECTED_SENSOR_KEYS,
    CONF_SENSOR_FILTER_MODE,
    DOMAIN,
    FILTER_EXCLUDE,
)
from .entity import FleetPulseEntity
from .models import (
    FleetPulseSensorDescription,
    apply_sensor_description_filter,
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
        active_descriptions = apply_sensor_description_filter(
            descriptions,
            entry.options.get(CONF_SENSOR_FILTER_MODE, FILTER_EXCLUDE),
            entry.options.get(CONF_SELECTED_SENSOR_KEYS, []),
            entry.options.get(CONF_SELECTED_SENSOR_GROUP_KEYS, []),
        )
        new_entities = [
            FleetPulseSensor(runtime, entry, description)
            for description in active_descriptions
            if description.key not in known_keys
        ]
        known_keys.update(entity._fleetpulse_description.key for entity in new_entities)
        if new_entities:
            async_add_entities(new_entities)

    async_add_discovered_sensors()
    entry.async_on_unload(coordinator.async_add_listener(async_add_discovered_sensors))


class FleetPulseSensor(FleetPulseEntity, SensorEntity):
    """FleetPulse stats sensor."""

    def __init__(
        self,
        runtime: dict,
        entry: ConfigEntry,
        description: FleetPulseSensorDescription,
    ) -> None:
        super().__init__(runtime, entry, description)
        self.entity_description = SensorEntityDescription(
            key=description.key,
            translation_key=description.translation_key,
            name=description.name,
            device_class=cast(SensorDeviceClass | None, description.device_class),
            state_class=cast(SensorStateClass | None, description.state_class),
            native_unit_of_measurement=description.native_unit_of_measurement,
            entity_category=cast(EntityCategory | None, description.entity_category),
            options=list(description.options) if description.options else None,
        )
        self._attr_device_class = cast(
            SensorDeviceClass | None, description.device_class
        )
        self._attr_state_class = cast(SensorStateClass | None, description.state_class)
        self._attr_native_unit_of_measurement = description.native_unit_of_measurement
        self._attr_entity_category = cast(
            EntityCategory | None, description.entity_category
        )
        self._attr_options = list(description.options) if description.options else None
        self._attr_name = description.name

    @property
    def native_value(self):
        """Return the native sensor value from coordinator memory."""
        return get_sensor_native_value(
            self._fleetpulse_description, self.coordinator.data or {}
        )

    @property
    def available(self) -> bool:
        """Return whether this sensor currently has a value."""
        return super().available and self.native_value is not None
