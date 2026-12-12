"""Anonymised API answers, shaped like the real ones captured on 12/12/2026."""

from __future__ import annotations

from typing import Any

API = "https://api.inemotion.com/v1/"
BFF = "https://bff-mobile.inemotion.com/"
LONG_ID = "LONGID0001"
FAR = 4102444800  # 2100-01-01

TOKEN = {
    "access": "acc-1",
    "access_expiration_date": FAR,
    "refresh_access": "ref-1",
    "refresh_access_expiration_date": FAR,
}
USER = {
    "id": 4242,
    "firstname": "Jane",
    "lastname": "Doe",
    "email": "jane@example.com",
    "phone": "+33600000000",
    "memberships_status": "active",
    "ecall_status": "purchased",
    "tags_list": ["secret-tag"],
}


def ok(data: Any) -> dict[str, Any]:
    """Envelope used by api.inemotion.com."""
    return {"status": "success", "message": "", "data": data}


LOGIN = ok({"user": USER, "token": TOKEN})
ME = ok({"user": USER})
MASTERS = ok(
    {
        "masters": [
            {
                "id": 1,
                "long_id": LONG_ID,
                "short_id": "1234567",
                "hardware_id": 9,
                "pincode": "9999",
                "firmware_category": "stable",
                "region": "eu",
                "last_synchronized_file": 1797090433,
                "available_detection_modes": [0, 1],
                "hardware_version": 4,
            }
        ]
    }
)
PRODUCTS = ok(
    {
        "products": [
            {"id": 11, "model": "Ixon IX-Airbag U03", "brand": "Ixon", "serial": "SER-1", "img": "x"},
            {"id": 12, "model": "Ixon IX-Airbag U04 - Essential", "serial": "SER-2", "img": "y"},
        ]
    }
)
SUMMARY = ok(
    {
        "summary": {"unpaid_invoices_count": 0, "orders_in_progress_count": 0},
        "memberships": [
            {
                "item_name": "IM_FORMULE_REVOLUTION_YEAR",
                "periodicity": "year",
                "algo": "road",
                "algo_id": 0,
                "status": "active",
                "next_process": 1804324026,
                "lifecycle": {"will_be_canceled": False},
                "options": [{"item_name": "IM_OPTION_TRACK_YEAR", "algo_id": 1, "next_process": 1815167214}],
            }
        ],
    }
)
RIDES = ok(
    {
        "community": {"driving_meters": 509213379443},
        "user": {
            "driving_meters": 15330672,
            "by_months": [
                {"driving_meters": 222705, "period": "2026-02"},
                {"driving_meters": 13449, "period": "2026-12"},
            ],
        },
    }
)
INFLATIONS: list[dict[str, Any]] = [
    {"id": 7, "inflatedAt": "2025-05-01T10:00:00+00:00", "state": "done", "incidentType": "fall"}
]
