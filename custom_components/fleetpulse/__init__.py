"""FleetPulse Home Assistant custom integration."""

from __future__ import annotations

from .const import DOMAIN, PLATFORMS


async def async_setup_entry(hass, entry) -> bool:
    """Set up FleetPulse from a config entry."""
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .api import FleetPulseClient
    from .coordinator import FleetPulseDataUpdateCoordinator
    from .models import build_device_identifier

    client = FleetPulseClient(
        async_get_clientsession(hass),
        ip=entry.data["ip"],
        port=entry.data["port"],
        token=entry.data["token"],
        ssl=entry.data.get("ssl", False),
    )
    coordinator = FleetPulseDataUpdateCoordinator(hass, client)
    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "client": client,
        "coordinator": coordinator,
        "device_identifier": build_device_identifier(
            coordinator.data, ip=entry.data["ip"], port=entry.data["port"]
        ),
    }
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry) -> bool:
    """Unload a FleetPulse config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    return unload_ok


async def _async_update_listener(hass, entry) -> None:
    """Reload FleetPulse when config entry data or options are changed."""
    await hass.config_entries.async_reload(entry.entry_id)
