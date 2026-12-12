"""Setup, devices, tokens and unload."""

from __future__ import annotations

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.inemotion.const import DOMAIN

from .const import API, LONG_ID, MASTERS, ME, ok


async def test_setup_unload(hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """The entry loads, creates the devices, and unloads."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    registry = dr.async_get(hass)
    inebox = registry.async_get_device_by_identifier((DOMAIN, LONG_ID), entry.entry_id)
    assert inebox and inebox.serial_number == "1234567" and inebox.hw_version == "4"
    assert registry.async_get_device_by_identifier((DOMAIN, "account_4242"), entry.entry_id)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """A 401 that the refresh token cannot fix asks the user to sign in again."""
    aioclient_mock.get(f"{API}masters.json", status=401)
    aioclient_mock.post(f"{API}token/refresh.json", status=400, json={"status": "error", "code": "NF00072"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_server_down_retries(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """A server error is retried later."""
    aioclient_mock.get(f"{API}masters.json", status=503)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_expired_access_token_is_refreshed_and_saved(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """An expired access token is renewed before the call and saved in the entry."""
    new = {"access": "acc-2", "access_expiration_date": 4102444801,
           "refresh_access": "ref-2", "refresh_access_expiration_date": 4102444801}
    api.post(f"{API}token/refresh.json", json=ok({"token": new}))
    entry = MockConfigEntry(domain=DOMAIN, unique_id="4242", title="t", data={**entry.data, "access_expires": 0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.data["access_token"] == "acc-2"
    assert entry.data["refresh_token"] == "ref-2"
    sent = [c[3]["Auth-Token"] for c in api.mock_calls if c[3] and "Auth-Token" in c[3]]
    assert sent and set(sent) == {"acc-2"}

