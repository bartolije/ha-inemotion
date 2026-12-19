"""API client edge cases."""

from __future__ import annotations

import asyncio

import aiohttp
import pytest
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.inemotion.api import (
    InemotionAuthError,
    InemotionClient,
    InemotionConnectionError,
    Token,
)

from .const import API, FAR, MASTERS, ok

VALID = Token("acc-1", FAR, "ref-1", FAR)
NEW = {"access": "acc-2", "access_expiration_date": FAR, "refresh_access": "ref-2", "refresh_access_expiration_date": FAR}


async def test_401_refreshes_once_and_retries(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A revoked access token is refreshed, saved and the call replayed."""
    aioclient_mock.get(f"{API}masters.json", status=401)
    aioclient_mock.post(f"{API}token/refresh.json", json=ok({"token": NEW}))
    saved: list[Token] = []
    client = InemotionClient(async_get_clientsession(hass), VALID, saved.append)
    with pytest.raises(InemotionAuthError):
        await client.masters()  # the mock keeps answering 401
    assert saved and saved[0].access == "acc-2"
    assert client.token.refresh == "ref-2"


async def test_retry_after_refresh_succeeds(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """After a refresh the replayed call uses the new access token."""
    answers = iter([(401, None), (200, MASTERS)])

    async def handler(method, url, data):  # noqa: ANN001, ANN202
        from pytest_homeassistant.test_util.aiohttp import AiohttpClientMockResponse  # noqa: PLC0415

        status, body = next(answers)
        return AiohttpClientMockResponse(method, url, status=status, json=body)

    aioclient_mock.get(f"{API}masters.json", side_effect=handler)
    aioclient_mock.post(f"{API}token/refresh.json", json=ok({"token": NEW}))
    client = InemotionClient(async_get_clientsession(hass), VALID)
    assert (await client.masters())[0]["short_id"] == "1234567"
    assert aioclient_mock.mock_calls[-1][3]["Auth-Token"] == "acc-2"


@pytest.mark.parametrize(
    ("status", "body"),
    [(200, {"status": "error", "data": {"code": "RP00086"}}), (401, {"code": "NF00072"})],
)
async def test_refresh_rejected(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, body: dict
) -> None:
    """An expired refresh token means signing in again."""
    aioclient_mock.post(f"{API}token/refresh.json", status=status, json=body)
    client = InemotionClient(async_get_clientsession(hass), Token("a", 0, "r", FAR))
    with pytest.raises(InemotionAuthError):
        await client.masters()


async def test_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Network errors, bad answers and missing tokens."""
    session = async_get_clientsession(hass)
    with pytest.raises(InemotionAuthError):
        await InemotionClient(session).masters()
    with pytest.raises(InemotionAuthError):
        await InemotionClient(session).refresh()
    aioclient_mock.get(f"{API}masters.json", exc=aiohttp.ClientError("down"))
    with pytest.raises(InemotionConnectionError):
        await InemotionClient(session, VALID).masters()
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}masters.json", text="<html>")
    with pytest.raises(InemotionConnectionError, match="HTTP 200"):
        await InemotionClient(session, VALID).masters()


async def test_concurrent_calls_refresh_once(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Two calls with an expired token share one refresh (a second would reuse a spent refresh token)."""
    aioclient_mock.get(f"{API}masters.json", json=MASTERS)

    async def slow_refresh(method, url, data):  # noqa: ANN001, ANN202
        from pytest_homeassistant.test_util.aiohttp import AiohttpClientMockResponse  # noqa: PLC0415

        await asyncio.sleep(0)  # let the second call reach the lock meanwhile
        return AiohttpClientMockResponse(method, url, json=ok({"token": NEW}))

    aioclient_mock.post(f"{API}token/refresh.json", side_effect=slow_refresh)
    client = InemotionClient(async_get_clientsession(hass), Token("acc-1", 0, "ref-1", FAR))
    await asyncio.gather(client.masters(), client.masters())
    assert [c[0] for c in aioclient_mock.mock_calls].count("POST") == 1
    assert all(c[3]["Auth-Token"] == "acc-2" for c in aioclient_mock.mock_calls if c[0] == "GET")
