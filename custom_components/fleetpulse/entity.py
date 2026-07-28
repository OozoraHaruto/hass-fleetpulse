"""Base entity helpers for FleetPulse."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .models import FleetPulseSensorDescription, build_suggested_object_id


class FleetPulseEntity(CoordinatorEntity):
    """Base FleetPulse entity tied to a config entry and device."""

    _attr_has_entity_name = True

    def __init__(
        self, runtime: dict, entry, description: FleetPulseSensorDescription
    ) -> None:
        super().__init__(runtime["coordinator"])
        self._fleetpulse_description = description
        self._entry = entry
        self._device_identifier = runtime["device_identifier"]
        self._attr_unique_id = f"{self._device_identifier}_{description.key}"
        self._attr_translation_key = description.translation_key
        self._attr_suggested_object_id = build_suggested_object_id(
            entry.data["name"], description.key
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return the FleetPulse host device info."""
        data = self.coordinator.data or {}
        target = data.get("target") or {}
        platform = target.get("platform") or "unknown"
        architecture = target.get("architecture") or "unknown"
        scheme = "https" if self._entry.data.get("ssl", False) else "http"
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_identifier)},
            name=self._entry.data["name"],
            manufacturer=MANUFACTURER,
            model=f"{platform} {architecture}",
            sw_version=data.get("schema_version"),
            configuration_url=(
                f"{scheme}://{self._entry.data['ip']}:{self._entry.data['port']}/v1/stats"
            ),
        )
