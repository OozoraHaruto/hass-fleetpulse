from __future__ import annotations

import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

from homeassistant.helpers.selector import SelectSelector

from custom_components.fleetpulse.config_flow import FleetPulseOptionsFlow
from custom_components.fleetpulse.const import (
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
            ),
            SimpleNamespace(
                key="memory_used_bytes",
                category="Memory",
                name="Used",
            ),
        ]

        with patch(
            "custom_components.fleetpulse.config_flow._current_descriptions",
            return_value=descriptions,
        ):
            result = await flow.async_step_init()

        schema_values = result["data_schema"].schema.values()
        selector = next(
            value for value in schema_values if isinstance(value, SelectSelector)
        )

        config = selector.serialize()["selector"]["select"]

        self.assertIs(config["multiple"], True)
        self.assertEqual(config["mode"], "list")
