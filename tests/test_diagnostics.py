"""Diagnostics never leak personal data."""

from __future__ import annotations

import json

from typing import Any
from unittest.mock import patch

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator

from homeassistant.core import HomeAssistant

from .const import LONG_ID
from .test_sensor import advertisement, fake_client, gatt


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    api: AiohttpClientMocker,
    entry: MockConfigEntry,
    mock_bluetooth_api: dict[str, Any],
) -> None:
    """Enough to understand a problem, with tokens, contact details, ids, PIN and serials redacted."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    with patch("custom_components.inemotion.coordinator.establish_connection", return_value=fake_client(gatt())):
        mock_bluetooth_api["callbacks"][0](advertisement(), None)
        await hass.async_block_till_done()
    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = json.dumps(diag)
    for secret in ("jane@example.com", "acc-1", "ref-1", "Jane", "Doe", "+3360", "+3361", LONG_ID, "AA:", "1234567", "9999", "SER-1", "secret-tag"):
        assert secret not in text, secret
    assert diag["cloud"]["masters"][0]["available_detection_modes"] == [0, 1]
    assert diag["bluetooth"]["connectable_scanners"] == 1
    assert diag["cloud_status"] == {"last_update_success": True, "last_exception": None}
    assert diag["integration"]["app_version"] == "4.7.1"
    assert diag["bluetooth"]["scanners"][0]["connectable"] is True
    attempt = diag["bluetooth"]["attempts"][0]
    assert attempt["outcome"] == "read" and attempt["rssi"] == -71
    assert diag["bluetooth"]["readings"][0]["battery"] == 60
