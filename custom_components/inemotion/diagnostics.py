"""Diagnostics (personal data and identifiers redacted)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant

from .const import APP_BUILD, APP_VERSION, CONF_ACCESS_TOKEN, CONF_REFRESH_TOKEN
from .coordinator import InemotionConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_ACCESS_TOKEN,
    CONF_REFRESH_TOKEN,
    "email",
    "firstname",
    "lastname",
    "phone",
    "phone_ecall",
    "incidents",
    "last_invoice_id",
    "lat",
    "lng",
    "latitude",
    "longitude",
    "location",
    "position",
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
    cloud = runtime.cloud
    return {
        "integration": {"app_version": APP_VERSION, "app_build": APP_BUILD},
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "cloud_status": {
            "last_update_success": cloud.last_update_success,
            "last_exception": repr(cloud.last_exception)
            if cloud.last_exception
            else None,
        },
        "cloud": async_redact_data(asdict(cloud.data), TO_REDACT),
        "bluetooth": {
            "connectable_scanners": bluetooth.async_scanner_count(
                hass, connectable=True
            ),
            "scanners": [
                {"name": s.name, "connectable": s.connectable}
                for s in bluetooth.async_current_scanners(hass)
            ],
            "attempts": list(runtime.ble.attempts),
            "readings": [
                {
                    **async_redact_data(r.as_dict(), {"long_id"}),
                    "read_at": ble.read_at[k].isoformat(),
                }
                for k, r in ble.readings.items()
            ],
        },
    }
