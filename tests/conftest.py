"""Fixtures."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import MagicMock, patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.inemotion.const import DOMAIN

from .const import API, BFF, INFLATIONS, LOGIN, MASTERS, ME, RIDES, SUMMARY


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None, mock_bleak_scanner_start: object
) -> None:
    """Load custom_components/ in every test, with a fake Bluetooth adapter."""


@pytest.fixture
def scanners() -> int:
    """Connectable Bluetooth scanners Home Assistant has (0 = no Bluetooth)."""
    return 1


@pytest.fixture(autouse=True)
def mock_bluetooth_api(scanners: int) -> Generator[dict[str, object]]:
    """Replace the Bluetooth stack: tests call the advertisement callback themselves."""
    callbacks: list[object] = []
    matchers: list[object] = []
    scanner = MagicMock(connectable=True)
    scanner.name = "garage-proxy"

    def register(hass: object, cb: object, matcher: object, mode: object) -> object:
        callbacks.append(cb)
        matchers.append(matcher)
        return lambda: None

    with (
        patch("homeassistant.components.bluetooth.async_scanner_count", return_value=scanners),
        patch("homeassistant.components.bluetooth.async_register_callback", side_effect=register),
        patch("homeassistant.components.bluetooth.async_ble_device_from_address", return_value=None),
        patch("homeassistant.components.bluetooth.async_scanner_by_source", return_value=scanner),
        patch("homeassistant.components.bluetooth.async_current_scanners", return_value=[scanner] * scanners),
    ):
        yield {"callbacks": callbacks, "matchers": matchers}


@pytest.fixture
def api(aioclient_mock: AiohttpClientMocker) -> AiohttpClientMocker:
    """Every endpoint answers like the real account."""
    aioclient_mock.post(f"{API}user/login.json", json=LOGIN)
    aioclient_mock.get(f"{API}user/me.json", json=ME)
    aioclient_mock.get(f"{API}masters.json", json=MASTERS)
    aioclient_mock.get(f"{API}user/account/summary.json", json=SUMMARY)
    aioclient_mock.get(f"{API}dataviz/ridessummary.json?detection_modes[]=0&detection_modes[]=1", json=RIDES)
    aioclient_mock.get(f"{BFF}inflations.json", json=INFLATIONS)
    return aioclient_mock


@pytest.fixture
def entry() -> MockConfigEntry:
    """A configured account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="jane@example.com",
        unique_id="4242",
        data={
            "email": "jane@example.com",
            "access_token": "acc-1",
            "access_expires": 4102444800,
            "refresh_token": "ref-1",
            "refresh_expires": 4102444800,
        },
    )
