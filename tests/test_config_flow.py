from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from homeassistant.helpers.selector import SelectSelector

from custom_components.fleetpulse.config_flow import FleetPulseOptionsFlow
from custom_components.fleetpulse.const import (
    CONF_SELECTED_SENSOR_GROUP_KEYS,
    CONF_SELECTED_SENSOR_KEYS,
    CONF_SENSOR_FILTER_MODE,
    DOMAIN,
)


class FleetPulseConfigFlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_sensor_key_options_use_list_mode_for_fast_multi_select(
        self,
    ) -> None:
        entry = SimpleNamespace(
            domain=DOMAIN,
            entry_id="entry-id",
            options={
                CONF_SENSOR_FILTER_MODE: "exclude",
                CONF_SELECTED_SENSOR_GROUP_KEYS: ["disk_0_root"],
                CONF_SELECTED_SENSOR_KEYS: ["cpu_utilization_percent"],
            },
        )
        flow = FleetPulseOptionsFlow()
        flow.hass = cast(
            Any,
            SimpleNamespace(
                config_entries=SimpleNamespace(
                    async_get_known_entry=lambda entry_id: entry
                )
            ),
        )
        flow.handler = entry.entry_id
        descriptions = [
            SimpleNamespace(
                key="cpu_utilization_percent",
                category="CPU",
                name="Utilization",
                filter_group_key=None,
                filter_group_label=None,
            ),
            SimpleNamespace(
                key="memory_used_bytes",
                category="Memory",
                name="Used",
                filter_group_key=None,
                filter_group_label=None,
            ),
        ]

        with patch(
            "custom_components.fleetpulse.config_flow._current_descriptions",
            return_value=descriptions,
        ):
            result = await flow.async_step_init()

        selectors = [
            value
            for value in result["data_schema"].schema.values()
            if isinstance(value, SelectSelector)
        ]
        selector = next(
            selector
            for selector in selectors
            if selector.serialize()["selector"]["select"]["options"]
            == [
                {"label": "CPU: Utilization", "value": "cpu_utilization_percent"},
                {"label": "Memory: Used", "value": "memory_used_bytes"},
            ]
        )

        config = selector.serialize()["selector"]["select"]

        self.assertIs(config["multiple"], True)
        self.assertEqual(config["mode"], "list")

    async def test_sensor_group_options_include_discovered_mount_point_groups(
        self,
    ) -> None:
        entry = SimpleNamespace(
            domain=DOMAIN,
            entry_id="entry-id",
            options={
                CONF_SENSOR_FILTER_MODE: "exclude",
                CONF_SELECTED_SENSOR_GROUP_KEYS: ["disk_0_root"],
                CONF_SELECTED_SENSOR_KEYS: [],
            },
        )
        flow = FleetPulseOptionsFlow()
        flow.hass = cast(
            Any,
            SimpleNamespace(
                config_entries=SimpleNamespace(
                    async_get_known_entry=lambda entry_id: entry
                )
            ),
        )
        flow.handler = entry.entry_id
        descriptions = [
            SimpleNamespace(
                key="disk_0_root_total_bytes",
                category="Disk",
                name="Disk / Total",
                filter_group_key="disk_0_root",
                filter_group_label="Disk /",
            ),
            SimpleNamespace(
                key="disk_0_root_free_bytes",
                category="Disk",
                name="Disk / Free",
                filter_group_key="disk_0_root",
                filter_group_label="Disk /",
            ),
            SimpleNamespace(
                key="cpu_utilization_percent",
                category="CPU",
                name="Utilization",
                filter_group_key=None,
                filter_group_label=None,
            ),
        ]

        with patch(
            "custom_components.fleetpulse.config_flow._current_descriptions",
            return_value=descriptions,
        ):
            result = await flow.async_step_init()

        selectors = [
            value
            for value in result["data_schema"].schema.values()
            if isinstance(value, SelectSelector)
        ]
        group_selector = next(
            selector
            for selector in selectors
            if selector.serialize()["selector"]["select"]["options"]
            == [{"label": "Disk /", "value": "disk_0_root"}]
        )

        config = group_selector.serialize()["selector"]["select"]

        self.assertIs(config["multiple"], True)
        self.assertEqual(config["mode"], "list")
