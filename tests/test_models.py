from __future__ import annotations

import unittest
from copy import deepcopy
from typing import Any

from custom_components.fleetpulse.models import (
    DEFAULT_FILTER_MODE,
    apply_sensor_description_filter,
    apply_sensor_filter,
    build_device_identifier,
    build_suggested_object_id,
    discover_sensor_descriptions,
    get_sensor_native_value,
)

STATS: dict[str, Any] = {
    "timestamp": "2026-07-28T12:00:00Z",
    "schema_version": "v1",
    "target": {
        "hostname": "Server Room",
        "platform": "linux",
        "architecture": "x86_64",
        "machine_id": "machine-123",
    },
    "system": {
        "status": "available",
        "scope": "host",
        "error": None,
        "uptime_seconds": 0,
        "load_average": {
            "one_minute": 0,
            "five_minutes": 0.5,
            "fifteen_minutes": None,
        },
    },
    "cpu": {
        "status": "available",
        "scope": "host",
        "model": "Apple M2",
        "core_count": 2,
        "utilization_percent": 0,
        "per_core_utilization_percent": [0, 12.5],
    },
    "memory": {
        "status": "available",
        "scope": "host",
        "total_bytes": 100,
        "used_bytes": 0,
        "free_bytes": None,
        "available_bytes": 80,
        "percent_used": 0,
    },
    "disks": {
        "status": "available",
        "scope": "host",
        "volumes": [
            {
                "mount_point": "/",
                "filesystem_type": "apfs",
                "total_bytes": 500,
                "used_bytes": 250,
                "free_bytes": 250,
                "percent_used": 50,
                "health": {
                    "status": "ok",
                    "temperature_celsius": 42,
                    "warnings": ["wear", "backup"],
                },
            }
        ],
    },
    "gpu": {
        "status": "unsupported",
        "scope": "unavailable",
        "devices": [
            {
                "vendor": "Apple",
                "model": "M2 GPU",
                "memory_total_bytes": 0,
                "memory_used_bytes": None,
                "utilization_percent": None,
                "temperature_celsius": None,
            }
        ],
    },
}


class FleetPulseModelsTest(unittest.TestCase):
    def test_device_identifier_prefers_machine_id(self) -> None:
        self.assertEqual(
            build_device_identifier(STATS, ip="10.0.0.7", port=35338),
            "machine-123",
        )

    def test_device_identifier_falls_back_to_stable_endpoint_identity(self) -> None:
        stats = {**STATS, "target": {**STATS["target"], "machine_id": ""}}

        self.assertEqual(
            build_device_identifier(stats, ip="10.0.0.7", port=35338),
            "server_room-linux-x86_64-10_0_0_7-35338",
        )

    def test_suggested_object_id_uses_connection_name_and_sensor_key(self) -> None:
        self.assertEqual(
            build_suggested_object_id("Server Room", "cpu_utilization_percent"),
            "fleetpulse_server_room_cpu_utilization_percent",
        )

    def test_sensor_description_registry_includes_static_and_dynamic_prd_fields(
        self,
    ) -> None:
        keys = {description.key for description in discover_sensor_descriptions(STATS)}

        self.assertLessEqual(
            {
                "api_timestamp",
                "api_schema_version",
                "target_hostname",
                "target_platform",
                "target_architecture",
                "target_machine_id",
                "system_status",
                "system_scope",
                "system_error",
                "system_uptime_seconds",
                "system_load_1m",
                "system_load_5m",
                "system_load_15m",
                "cpu_status",
                "cpu_scope",
                "cpu_error",
                "cpu_model",
                "cpu_core_count",
                "cpu_utilization_percent",
                "cpu_core_0_utilization_percent",
                "cpu_core_1_utilization_percent",
                "memory_status",
                "memory_scope",
                "memory_error",
                "memory_total_bytes",
                "memory_used_bytes",
                "memory_free_bytes",
                "memory_available_bytes",
                "memory_percent_used",
                "disks_status",
                "disks_scope",
                "disks_error",
                "disk_0_root_mount_point",
                "disk_0_root_filesystem_type",
                "disk_0_root_total_bytes",
                "disk_0_root_used_bytes",
                "disk_0_root_free_bytes",
                "disk_0_root_percent_used",
                "disk_0_root_health_status",
                "disk_0_root_health_temperature_celsius",
                "disk_0_root_health_warnings",
                "gpu_status",
                "gpu_scope",
                "gpu_error",
                "gpu_0_m2_gpu_vendor",
                "gpu_0_m2_gpu_model",
                "gpu_0_m2_gpu_memory_total_bytes",
                "gpu_0_m2_gpu_memory_used_bytes",
                "gpu_0_m2_gpu_utilization_percent",
                "gpu_0_m2_gpu_temperature_celsius",
            },
            keys,
        )

    def test_numeric_zero_values_remain_available_sensor_states(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertEqual(
            get_sensor_native_value(descriptions["cpu_utilization_percent"], STATS), 0
        )
        self.assertEqual(
            get_sensor_native_value(descriptions["memory_used_bytes"], STATS), 0
        )
        self.assertEqual(
            get_sensor_native_value(descriptions["system_uptime_seconds"], STATS), 0
        )

    def test_byte_backed_sensors_expose_megabyte_values(self) -> None:
        stats = deepcopy(STATS)
        stats["memory"]["total_bytes"] = 123_456_789
        stats["disks"]["volumes"][0]["total_bytes"] = 500_000_000
        stats["gpu"]["devices"][0]["memory_total_bytes"] = 64_000_000
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(stats)
        }

        self.assertEqual(
            descriptions["memory_total_bytes"].native_unit_of_measurement,
            "MB",
        )
        self.assertEqual(
            get_sensor_native_value(descriptions["memory_total_bytes"], stats),
            123.456789,
        )
        self.assertEqual(
            get_sensor_native_value(descriptions["disk_0_root_total_bytes"], stats),
            500,
        )
        self.assertEqual(
            get_sensor_native_value(
                descriptions["gpu_0_m2_gpu_memory_total_bytes"], stats
            ),
            64,
        )

    def test_percentage_sensors_are_limited_to_three_decimal_places(self) -> None:
        stats = deepcopy(STATS)
        stats["cpu"]["utilization_percent"] = 12.34567
        stats["cpu"]["per_core_utilization_percent"] = [0.00049, 99.9999]
        stats["memory"]["percent_used"] = 42.42424
        stats["disks"]["volumes"][0]["percent_used"] = 66.66666
        stats["gpu"]["status"] = "available"
        stats["gpu"]["devices"][0]["utilization_percent"] = 33.33333
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(stats)
        }

        for sensor_key, expected_value in (
            ("cpu_utilization_percent", 12.346),
            ("cpu_core_0_utilization_percent", 0.0),
            ("cpu_core_1_utilization_percent", 100.0),
            ("memory_percent_used", 42.424),
            ("disk_0_root_percent_used", 66.667),
            ("gpu_0_m2_gpu_utilization_percent", 33.333),
        ):
            with self.subTest(sensor_key=sensor_key):
                self.assertEqual(
                    get_sensor_native_value(descriptions[sensor_key], stats),
                    expected_value,
                )
                self.assertEqual(
                    descriptions[sensor_key].suggested_display_precision,
                    3,
                )

    def test_missing_nullable_values_are_unavailable(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertIsNone(
            get_sensor_native_value(descriptions["memory_free_bytes"], STATS)
        )
        self.assertIsNone(
            get_sensor_native_value(descriptions["system_load_15m"], STATS)
        )

    def test_status_and_scope_remain_available_for_unsupported_gpu(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertEqual(
            get_sensor_native_value(descriptions["gpu_status"], STATS), "unsupported"
        )
        self.assertEqual(
            get_sensor_native_value(descriptions["gpu_scope"], STATS), "unavailable"
        )

    def test_disk_health_warning_list_is_joined(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertEqual(
            get_sensor_native_value(descriptions["disk_0_root_health_warnings"], STATS),
            "wear; backup",
        )

    def test_disk_sensor_names_include_mount_point(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertEqual(
            descriptions["disk_0_root_total_bytes"].name,
            "Disk / Total",
        )
        self.assertEqual(
            descriptions["disk_0_root_health_temperature_celsius"].name,
            "Disk / Health Temperature",
        )

    def test_disk_sensor_descriptions_share_mount_point_filter_group(self) -> None:
        descriptions = {
            description.key: description
            for description in discover_sensor_descriptions(STATS)
        }

        self.assertEqual(
            descriptions["disk_0_root_total_bytes"].filter_group_key,
            "disk_0_root",
        )
        self.assertEqual(
            descriptions["disk_0_root_total_bytes"].filter_group_label,
            "Disk /",
        )
        self.assertEqual(
            descriptions["disk_0_root_health_temperature_celsius"].filter_group_key,
            "disk_0_root",
        )

    def test_excluded_group_hides_all_matching_disk_mount_point_sensors(self) -> None:
        descriptions = discover_sensor_descriptions(STATS)
        active = apply_sensor_description_filter(
            descriptions,
            "exclude",
            selected_sensor_keys=[],
            selected_sensor_group_keys=["disk_0_root"],
        )
        active_keys = {description.key for description in active}

        self.assertIn("disks_status", active_keys)
        self.assertNotIn("disk_0_root_mount_point", active_keys)
        self.assertNotIn("disk_0_root_total_bytes", active_keys)
        self.assertNotIn("disk_0_root_free_bytes", active_keys)
        self.assertNotIn("disk_0_root_health_temperature_celsius", active_keys)

    def test_exclude_filter_keeps_new_unselected_keys_by_default(self) -> None:
        self.assertEqual(
            apply_sensor_filter(["a", "b", "c"], "exclude", ["b"]), ["a", "c"]
        )

    def test_include_filter_only_keeps_selected_discovered_keys(self) -> None:
        self.assertEqual(
            apply_sensor_filter(["a", "b", "c"], "include", ["b", "stale"]),
            ["b"],
        )

    def test_default_filter_mode_is_exclude(self) -> None:
        self.assertEqual(DEFAULT_FILTER_MODE, "exclude")
