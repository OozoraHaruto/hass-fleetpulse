"""Config and options flows for FleetPulse."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import CannotConnect, FleetPulseClient, InvalidAuth, InvalidResponse
from .const import (
    CONF_IP,
    CONF_PORT,
    CONF_SELECTED_SENSOR_GROUP_KEYS,
    CONF_SELECTED_SENSOR_KEYS,
    CONF_SENSOR_FILTER_MODE,
    CONF_SSL,
    CONF_TOKEN,
    DEFAULT_PORT,
    DOMAIN,
    FILTER_EXCLUDE,
    FILTER_INCLUDE,
)
from .models import (
    DEFAULT_FILTER_MODE,
    build_device_identifier,
    discover_sensor_descriptions,
)

_LOGGER = logging.getLogger(__name__)


class FleetPulseConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):  # type: ignore[call-arg]
    """Handle a FleetPulse config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Create a new FleetPulse entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                stats = await self._async_validate_input(user_input)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error while validating FleetPulse")
                errors["base"] = "unknown"
            else:
                unique_id = build_device_identifier(
                    stats, ip=user_input[CONF_IP], port=user_input[CONF_PORT]
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=user_input,
                    options={
                        CONF_SENSOR_FILTER_MODE: FILTER_EXCLUDE,
                        CONF_SELECTED_SENSOR_GROUP_KEYS: [],
                        CONF_SELECTED_SENSOR_KEYS: [],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input),
            errors=errors,
        )

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None):
        """Update endpoint settings for an existing FleetPulse entry."""
        entry = self._get_reconfigure_entry()
        defaults = dict(entry.data)
        if user_input:
            defaults.update(user_input)
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                stats = await self._async_validate_input(defaults)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except InvalidResponse:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error while reconfiguring FleetPulse")
                errors["base"] = "unknown"
            else:
                unique_id = build_device_identifier(
                    stats, ip=defaults[CONF_IP], port=defaults[CONF_PORT]
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates=defaults)
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=defaults,
                    title=defaults[CONF_NAME],
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema(defaults),
            errors=errors,
        )

    async def _async_validate_input(self, user_input: dict[str, Any]) -> dict[str, Any]:
        client = FleetPulseClient(
            async_get_clientsession(self.hass),
            ip=user_input[CONF_IP],
            port=user_input[CONF_PORT],
            token=user_input[CONF_TOKEN],
            ssl=user_input.get(CONF_SSL, False),
        )
        return await client.async_get_stats()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Create the options flow."""
        return FleetPulseOptionsFlow()


class FleetPulseOptionsFlow(config_entries.OptionsFlow):
    """Handle FleetPulse sensor filtering options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Edit FleetPulse options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_options = dict(self.config_entry.options)
        discovered_descriptions = _current_descriptions(self.hass, self.config_entry)
        sensor_options = [
            SelectOptionDict(
                value=description.key,
                label=f"{description.category}: {description.name}",
            )
            for description in discovered_descriptions
        ]

        stale_keys = sorted(
            set(current_options.get(CONF_SELECTED_SENSOR_KEYS, []))
            - {description.key for description in discovered_descriptions}
        )
        sensor_options.extend(
            SelectOptionDict(value=key, label=f"Stale: {key}") for key in stale_keys
        )
        sensor_group_options = _sensor_group_options(
            discovered_descriptions, current_options
        )

        if not sensor_options:
            empty_sensor_schema: dict[Any, Any] = {
                vol.Required(
                    CONF_SENSOR_FILTER_MODE,
                    default=current_options.get(
                        CONF_SENSOR_FILTER_MODE, DEFAULT_FILTER_MODE
                    ),
                ): vol.In([FILTER_EXCLUDE, FILTER_INCLUDE])
            }
            if sensor_group_options:
                empty_sensor_schema[_sensor_group_schema_key(current_options)] = (
                    SelectSelector(
                        SelectSelectorConfig(
                            options=sensor_group_options,
                            multiple=True,
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                )
            else:
                empty_sensor_schema[
                    vol.Optional(
                        CONF_SELECTED_SENSOR_GROUP_KEYS,
                        default=current_options.get(
                            CONF_SELECTED_SENSOR_GROUP_KEYS, []
                        ),
                    )
                ] = list
            empty_sensor_schema[
                vol.Optional(
                    CONF_SELECTED_SENSOR_KEYS,
                    default=current_options.get(CONF_SELECTED_SENSOR_KEYS, []),
                )
            ] = list
            return self.async_show_form(
                step_id="init",
                data_schema=vol.Schema(empty_sensor_schema),
                description_placeholders={"reason": "no_sensor_keys"},
            )

        sensor_schema: dict[Any, Any] = {
            vol.Required(
                CONF_SENSOR_FILTER_MODE,
                default=current_options.get(
                    CONF_SENSOR_FILTER_MODE, DEFAULT_FILTER_MODE
                ),
            ): vol.In([FILTER_EXCLUDE, FILTER_INCLUDE])
        }
        if sensor_group_options:
            sensor_schema[_sensor_group_schema_key(current_options)] = SelectSelector(
                SelectSelectorConfig(
                    options=sensor_group_options,
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                )
            )
        sensor_schema[
            vol.Optional(
                CONF_SELECTED_SENSOR_KEYS,
                default=current_options.get(CONF_SELECTED_SENSOR_KEYS, []),
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=sensor_options,
                multiple=True,
                mode=SelectSelectorMode.LIST,
            )
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(sensor_schema),
        )


def _connection_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    defaults = defaults or {}
    required_string = vol.All(str, vol.Length(min=1))
    return vol.Schema(
        {
            vol.Required(
                CONF_NAME, default=defaults.get(CONF_NAME, "")
            ): required_string,
            vol.Required(CONF_IP, default=defaults.get(CONF_IP, "")): required_string,
            vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): int,
            vol.Required(
                CONF_TOKEN, default=defaults.get(CONF_TOKEN, "")
            ): required_string,
            vol.Optional(CONF_SSL, default=defaults.get(CONF_SSL, False)): bool,
        }
    )


def _current_descriptions(hass, config_entry) -> list:
    runtime = hass.data.get(DOMAIN, {}).get(config_entry.entry_id)
    if not runtime or not runtime.get("coordinator").data:
        return []
    return discover_sensor_descriptions(runtime["coordinator"].data)


def _sensor_group_schema_key(current_options: dict[str, Any]) -> vol.Optional:
    return vol.Optional(
        CONF_SELECTED_SENSOR_GROUP_KEYS,
        default=current_options.get(CONF_SELECTED_SENSOR_GROUP_KEYS, []),
    )


def _sensor_group_options(
    discovered_descriptions: list,
    current_options: dict[str, Any],
) -> list[SelectOptionDict]:
    groups: dict[str, str] = {}
    for description in discovered_descriptions:
        group_key = description.filter_group_key
        group_label = description.filter_group_label
        if group_key and group_label and group_key not in groups:
            groups[group_key] = group_label

    stale_keys = sorted(
        set(current_options.get(CONF_SELECTED_SENSOR_GROUP_KEYS, [])) - set(groups)
    )
    return [
        *(SelectOptionDict(value=key, label=label) for key, label in groups.items()),
        *(SelectOptionDict(value=key, label=f"Stale: {key}") for key in stale_keys),
    ]
