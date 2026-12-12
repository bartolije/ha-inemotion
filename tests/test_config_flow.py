"""Config flow tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.inemotion.api import InemotionConnectionError
from custom_components.inemotion.const import DOMAIN

from .const import API, LOGIN, ok

CREDS = {"email": "jane@example.com", "password": "pw"}


@pytest.fixture(autouse=True)
def no_setup():
    """Config flow tests do not load the integration."""
    with patch("custom_components.inemotion.async_setup_entry", return_value=True) as m:
        yield m


async def test_user_flow(hass: HomeAssistant, api: AiohttpClientMocker) -> None:
    """Sign in creates the entry with tokens, never the password."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "jane@example.com"
    assert result["result"].unique_id == "4242"
    assert result["data"]["refresh_token"] == "ref-1"
    assert "password" not in result["data"]
    login = api.mock_calls[0]
    assert login[2] == CREDS
    assert login[3]["Api-Key"]


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {"status": "error", "message": "bad"}, "invalid_auth"),
        (500, None, "cannot_connect"),
        (200, {"status": "error"}, "cannot_connect"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, body: object, error: str
) -> None:
    """Errors are shown and the user can retry."""
    aioclient_mock.post(f"{API}user/login.json", status=status, json=body)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{API}user/login.json", json=LOGIN)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_network_and_unexpected(hass: HomeAssistant) -> None:
    """A network error and an unexpected exception are both reported."""
    for side_effect, error in ((InemotionConnectionError("x"), "cannot_connect"), (ValueError, "unknown")):
        with patch(
            "custom_components.inemotion.config_flow.InemotionClient.login", side_effect=side_effect
        ):
            result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
            result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
        assert result["errors"] == {"base": error}


async def test_already_configured(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """The same account cannot be added twice."""
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Reauth stores the new tokens; the email is prefilled."""
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"


async def test_reauth_wrong_account(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """Signing in with another account is refused."""
    other = ok({"user": {"id": 1}, "token": LOGIN["data"]["token"]})
    aioclient_mock.post(f"{API}user/login.json", json=other)
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["reason"] == "wrong_account"


async def test_reconfigure(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """Reconfigure signs in again."""
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["reason"] == "reconfigure_successful"


async def test_bluetooth_discovery(hass: HomeAssistant, api: AiohttpClientMocker) -> None:
    """An In&box seen nearby offers to sign in, once."""
    from homeassistant.components.bluetooth import BluetoothServiceInfoBleak  # noqa: PLC0415
    from pytest_homeassistant.components.bluetooth import (  # noqa: PLC0415
        generate_advertisement_data,
        generate_ble_device,
    )

    info = BluetoothServiceInfoBleak(
        name="In&box",
        address="AA:BB:CC:DD:EE:FF",
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=[],
        source="local",
        device=generate_ble_device("AA:BB:CC:DD:EE:FF", "In&box"),
        advertisement=generate_advertisement_data(local_name="In&box"),
        connectable=True,
        time=0,
        tx_power=None,
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result2 = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
    )
    assert result2["reason"] == "already_in_progress"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], CREDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    result3 = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
    )
    assert result3["reason"] == "already_configured"
