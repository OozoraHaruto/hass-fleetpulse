from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from homeassistant.helpers.entity_platform import AddEntitiesCallback

from custom_components.fleetpulse.const import (
    CONF_SELECTED_SENSOR_GROUP_KEYS,
    CONF_SELECTED_SENSOR_KEYS,
    CONF_SENSOR_FILTER_MODE,
    DOMAIN,
)
from custom_components.fleetpulse.sensor import async_setup_entry

STATS: dict[str, Any] = {
    "timestamp": "2026-07-28T12:00:00Z",
    "schema_version": "v1",
    "target": {
        "hostname": "Server Room",
        "platform": "linux",
        "architecture": "x86_64",
        "machine_id": "machine-123",
    },
    "system": {"status": "available", "scope": "host"},
    "cpu": {"status": "available", "scope": "host"},
    "memory": {"status": "available", "scope": "host"},
    "disks": {
        "status": "available",
        "scope": "host",
        "volumes": [
            {
                "mount_point": "/",
                "filesystem_type": "apfs",
                "total_bytes": 500_000_000,
                "used_bytes": 250_000_000,
                "free_bytes": 250_000_000,
                "percent_used": 50,
                "health": {"status": "ok"},
            }
        ],
    },
    "gpu": {"status": "unsupported", "scope": "unavailable", "devices": []},
}


class FakeCoordinator:
    def __init__(self) -> None:
        self.data = STATS

    def async_add_listener(self, update_callback):
        return lambda: None


class FakeEntityRegistry:
    def __init__(self) -> None:
        self.removed_entity_ids: list[str] = []

    def async_remove(self, entity_id: str) -> None:
        self.removed_entity_ids.append(entity_id)


class FleetPulseSensorTest(unittest.IsolatedAsyncioTestCase):
    async def test_setup_removes_registry_entries_for_excluded_group_sensors(
        self,
    ) -> None:
        coordinator = FakeCoordinator()
        hass = SimpleNamespace(
            data={
                DOMAIN: {
                    "entry-id": {
                        "coordinator": coordinator,
                        "device_identifier": "machine-123",
                    }
                }
            }
        )
        entry = SimpleNamespace(
            entry_id="entry-id",
            options={
                CONF_SENSOR_FILTER_MODE: "exclude",
                CONF_SELECTED_SENSOR_GROUP_KEYS: ["disk_0_root"],
                CONF_SELECTED_SENSOR_KEYS: [],
            },
            data={"name": "Server Room", "ip": "10.0.0.7", "port": 35338},
            async_on_unload=lambda unsubscribe: None,
        )
        registry = FakeEntityRegistry()
        registered_entries = [
            SimpleNamespace(
                entity_id="sensor.fleetpulse_server_room_disk_0_root_total_bytes",
                unique_id="machine-123_disk_0_root_total_bytes",
            ),
            SimpleNamespace(
                entity_id="sensor.fleetpulse_server_room_cpu_utilization_percent",
                unique_id="machine-123_cpu_utilization_percent",
            ),
        ]
        added_entities = []

        def add_entities(entities, update_before_add: bool = False) -> None:
            added_entities.extend(entities)

        with (
            patch(
                "homeassistant.helpers.entity_registry.async_get",
                return_value=registry,
            ),
            patch(
                "homeassistant.helpers.entity_registry.async_entries_for_config_entry",
                return_value=registered_entries,
            ),
        ):
            await async_setup_entry(
                cast(Any, hass),
                cast(Any, entry),
                cast(AddEntitiesCallback, add_entities),
            )

        self.assertEqual(
            registry.removed_entity_ids,
            ["sensor.fleetpulse_server_room_disk_0_root_total_bytes"],
        )
