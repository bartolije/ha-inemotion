"""Constants for the IN&motion integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "inemotion"

API_URL: Final = "https://api.inemotion.com/v1/"
BFF_URL: Final = "https://bff-mobile.inemotion.com/"
# Public key shipped in the My In&box app (needed for login and token refresh only).
API_KEY: Final = "d6ede5e19792143565ace38b4fec4daa660129031e4cd"
APP_VERSION: Final = "4.7.1"
APP_BUILD: Final = "351"

CONF_ACCESS_TOKEN: Final = "access_token"  # noqa: S105 (a key name)
CONF_ACCESS_EXPIRES: Final = "access_expires"
CONF_REFRESH_TOKEN: Final = "refresh_token"  # noqa: S105 (a key name)
CONF_REFRESH_EXPIRES: Final = "refresh_expires"

# Data changes a few times a day at most (a ride, a synchronisation).
SCAN_INTERVAL: Final = timedelta(minutes=30)
# The In&box only advertises when awake; one short read per wake-up is enough.
BLE_MIN_INTERVAL: Final = timedelta(minutes=5)
# Bluetooth names accepted by the app.
BLE_NAMES: Final = ("In&box", "In_Et_Motion", "Inbox_dev_V1")
# Service in the In&box advertisement itself: the name only comes in the scan
# response, which a passive scan never asks for.
BLE_SERVICE_UUID: Final = "496e0040-0000-696f-6e01-000000000000"

# Detection modes (algo ids) as named by the app.
DETECTION_MODES: Final[dict[int, str]] = {
    0: "moto_road",
    1: "moto_track",
    2: "moto_gp",
    3: "moto_offroad",
    4: "e_bike",
    5: "horse",
    6: "moto_offroad_race",
    7: "moto_offroad_pro",
    11: "moto_mx",
    13: "mountain_bike",
    14: "mountain_bike_pro",
    15: "horse_riding_pro",
    16: "dh",
    17: "dh_pro",
    18: "road_cycling",
    19: "road_cycling_pro",
    20: "e_trot",
    21: "horse_riding_intensive",
}
