"""Diagnostics (personal data and identifiers redacted)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from .const import CONF_ACCESS_TOKEN, CONF_REFRESH_TOKEN
from .coordinator import InemotionConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_ACCESS_TOKEN,
    CONF_REFRESH_TOKEN,
    "email",
    "firstname",
    "lastname",
    "phone",
    "civility",
    "birth_date",
    "address_street",
    "address_street_2",
    "address_city",
    "address_postal_code",
    "address_state_code",
    "company_name",
    "vat_number",
    "eori",
    "token",
    "access",
    "refresh_access",
    "id",
    "user_id",
    "long_id",
    "short_id",
    "hardware_id",
    "pincode",
    "serial",
    "img",
    "stripe_id",
    "stripe_account_id",
    "hubspot_id",
    "salesforce_id",
    "subscription_id",
    "order_id",
    "orderitem_id",
    "plan_id",
    "referral",
    "referral_code",
    "referral_id",
    "zitadel_id",
    "bc_id",
    "tags_list",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: InemotionConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    runtime = entry.runtime_data
    ble = runtime.ble.data
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "cloud": async_redact_data(asdict(runtime.cloud.data), TO_REDACT),
        "bluetooth": {
            "connectable_scanners": bluetooth.async_scanner_count(
                hass, connectable=True
            ),
            "readings": [
                {
                    **async_redact_data(r.as_dict(), {"long_id"}),
                    "read_at": ble.read_at[k].isoformat(),
                }
                for k, r in ble.readings.items()
            ],
        },
    }
