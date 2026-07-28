"""DataUpdateCoordinator for FleetPulse."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntryAuthFailed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ApiPathError, FleetPulseClient, InvalidAuth, ServerError
from .const import DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


class FleetPulseDataUpdateCoordinator(DataUpdateCoordinator[dict]):
    """Fetch FleetPulse stats on one shared interval per config entry."""

    def __init__(self, hass: HomeAssistant, client: FleetPulseClient) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=DEFAULT_SCAN_INTERVAL,
            always_update=False,
        )
        self.client = client

    async def _async_update_data(self) -> dict:
        try:
            return await self.client.async_get_stats()
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed("FleetPulse rejected the token") from err
        except ApiPathError as err:
            raise UpdateFailed("FleetPulse /v1/stats endpoint was not found") from err
        except ServerError as err:
            raise UpdateFailed("FleetPulse returned a server error") from err
        except Exception as err:
            raise UpdateFailed("Could not update FleetPulse stats") from err
