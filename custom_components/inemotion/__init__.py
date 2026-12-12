"""The IN&motion integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import InemotionClient, Token
from .const import (
    CONF_ACCESS_EXPIRES,
    CONF_ACCESS_TOKEN,
    CONF_REFRESH_EXPIRES,
    CONF_REFRESH_TOKEN,
    DOMAIN,
)
from .coordinator import (
    InemotionBleCoordinator,
    InemotionCloudCoordinator,
    InemotionConfigEntry,
    InemotionRuntime,
)
from .entity import (
    account_device_info,
    inebox_device_info,
    product_device_info,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


def token_from_entry(data: dict[str, object]) -> Token:
    """Token saved in the config entry."""
    return Token(
        str(data[CONF_ACCESS_TOKEN]),
        int(str(data[CONF_ACCESS_EXPIRES])),
        str(data[CONF_REFRESH_TOKEN]),
        int(str(data[CONF_REFRESH_EXPIRES])),
    )


def token_to_data(token: Token) -> dict[str, object]:
    """Config entry fields for a token."""
    return {
        CONF_ACCESS_TOKEN: token.access,
        CONF_ACCESS_EXPIRES: token.access_expires,
        CONF_REFRESH_TOKEN: token.refresh,
        CONF_REFRESH_EXPIRES: token.refresh_expires,
    }


async def async_setup_entry(hass: HomeAssistant, entry: InemotionConfigEntry) -> bool:
    """Set up IN&motion from a config entry."""

    def save_token(token: Token) -> None:
        hass.config_entries.async_update_entry(entry, data={**entry.data, **token_to_data(token)})

    client = InemotionClient(
        async_get_clientsession(hass), token_from_entry(dict(entry.data)), save_token
    )
    cloud = InemotionCloudCoordinator(hass, entry, client)
    await cloud.async_config_entry_first_refresh()
    ble = InemotionBleCoordinator(hass, entry)
    entry.runtime_data = InemotionRuntime(client, cloud, ble)
    await ble.async_start()

    _async_sync_devices(hass, entry)
    entry.async_on_unload(cloud.async_add_listener(lambda: _async_sync_devices(hass, entry)))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: InemotionConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


def _async_sync_devices(hass: HomeAssistant, entry: InemotionConfigEntry) -> None:
    """Create the account, In&box and vest devices; drop the ones gone from the account."""
    data = entry.runtime_data.cloud.data
    registry = dr.async_get(hass)
    kept = {
        registry.async_get_or_create(
            config_entry_id=entry.entry_id, **account_device_info(entry).as_dict()
        ).id
    }
    inebox_id: str | None = None
    for master in data.masters:
        device = registry.async_get_or_create(
            config_entry_id=entry.entry_id, **inebox_device_info(master).as_dict()
        )
        inebox_id = inebox_id or device.id
        kept.add(device.id)
    for product in data.products:
        info = product_device_info(product, inebox_id)
        kept.add(registry.async_get_or_create(config_entry_id=entry.entry_id, **info.as_dict()).id)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if device.id not in kept:
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)
