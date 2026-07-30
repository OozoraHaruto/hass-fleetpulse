"""Sensor platform for FleetPulse."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any, cast

from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_UNIT_OF_MEASUREMENT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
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

SENSOR_PRIVATE_OPTIONS_DOMAIN = f"{SENSOR_DOMAIN}.private"
SUGGESTED_UNIT_OF_MEASUREMENT = "suggested_unit_of_measurement"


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
        active_keys = {description.key for description in active_descriptions}
        inactive_keys = {description.key for description in descriptions} - active_keys
        _remove_inactive_sensor_registry_entries(
            hass,
            entry,
            runtime["device_identifier"],
            inactive_keys,
        )
        _sync_active_sensor_registry_units(
            hass,
            entry,
            runtime["device_identifier"],
            active_descriptions,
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


def _remove_inactive_sensor_registry_entries(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device_identifier: str,
    inactive_keys: set[str],
) -> None:
    """Remove registry entries for sensors hidden by the current filter."""
    if not inactive_keys:
        return
    inactive_unique_ids = {
        f"{device_identifier}_{sensor_key}" for sensor_key in inactive_keys
    }
    entity_registry = er.async_get(hass)
    for registry_entry in er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    ):
        if registry_entry.unique_id in inactive_unique_ids:
            entity_registry.async_remove(registry_entry.entity_id)


def _sync_active_sensor_registry_units(
    hass: HomeAssistant,
    entry: ConfigEntry,
    device_identifier: str,
    active_descriptions: Iterable[FleetPulseSensorDescription],
) -> None:
    """Refresh stale suggested units for active sensors."""
    active_descriptions_by_unique_id = {
        f"{device_identifier}_{description.key}": description
        for description in active_descriptions
        if description.native_unit_of_measurement is not None
    }
    if not active_descriptions_by_unique_id:
        return

    entity_registry = er.async_get(hass)
    for registry_entry in er.async_entries_for_config_entry(
        entity_registry, entry.entry_id
    ):
        description = active_descriptions_by_unique_id.get(registry_entry.unique_id)
        if description is None or _has_user_configured_sensor_unit(registry_entry):
            continue

        private_options = _mapping_options(
            registry_entry.options.get(SENSOR_PRIVATE_OPTIONS_DOMAIN)
        )
        if (
            private_options.get(SUGGESTED_UNIT_OF_MEASUREMENT)
            == description.native_unit_of_measurement
        ):
            continue

        updated_private_options = dict(private_options)
        updated_private_options[SUGGESTED_UNIT_OF_MEASUREMENT] = (
            description.native_unit_of_measurement
        )
        entity_registry.async_update_entity_options(
            registry_entry.entity_id,
            SENSOR_PRIVATE_OPTIONS_DOMAIN,
            updated_private_options,
        )


def _has_user_configured_sensor_unit(registry_entry: Any) -> bool:
    sensor_options = _mapping_options(registry_entry.options.get(SENSOR_DOMAIN))
    return CONF_UNIT_OF_MEASUREMENT in sensor_options


def _mapping_options(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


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
            suggested_display_precision=description.suggested_display_precision,
            entity_category=cast(EntityCategory | None, description.entity_category),
            options=list(description.options) if description.options else None,
        )
        self._attr_device_class = cast(
            SensorDeviceClass | None, description.device_class
        )
        self._attr_state_class = cast(SensorStateClass | None, description.state_class)
        self._attr_native_unit_of_measurement = description.native_unit_of_measurement
        self._attr_suggested_display_precision = description.suggested_display_precision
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
