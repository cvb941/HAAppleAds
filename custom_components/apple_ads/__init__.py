"""Apple Ads custom integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

from .const import (
    CONF_CLIENT_ID,
    CONF_KEY_ID,
    CONF_ORG_ID,
    CONF_PRIVATE_KEY,
    CONF_TEAM_ID,
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Apple Ads from a config entry."""
    from homeassistant.const import Platform
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .api import AppleAdsApi
    from .coordinator import AppleAdsCoordinator

    api = AppleAdsApi(
        async_get_clientsession(hass),
        entry.data[CONF_CLIENT_ID],
        entry.data[CONF_TEAM_ID],
        entry.data[CONF_KEY_ID],
        entry.data[CONF_PRIVATE_KEY],
        entry.data[CONF_ORG_ID],
    )
    coordinator = AppleAdsCoordinator(hass, entry, api)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, (Platform.SENSOR,))
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload an Apple Ads config entry."""
    from homeassistant.const import Platform

    return await hass.config_entries.async_unload_platforms(entry, (Platform.SENSOR,))


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry after options are changed."""
    await hass.config_entries.async_reload(entry.entry_id)
