"""Diagnostics never leak personal data."""

from __future__ import annotations

import json

from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator

from homeassistant.core import HomeAssistant

from .const import LONG_ID


async def test_diagnostics(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, api: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """Tokens, email, names, ids, PIN and serials are redacted."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    diag = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    text = json.dumps(diag)
    for secret in ("jane@example.com", "acc-1", "ref-1", "Jane", "Doe", "+3360", LONG_ID, "1234567", "9999", "SER-1", "secret-tag"):
        assert secret not in text, secret
    assert diag["cloud"]["masters"][0]["available_detection_modes"] == [0, 1]
    assert diag["bluetooth"]["connectable_scanners"] == 1
