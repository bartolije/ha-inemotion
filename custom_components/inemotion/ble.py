"""In&box Bluetooth GATT reading (no Home Assistant imports).

Layout taken from the My In&box app 4.7.0 and checked on a real In&box
(firmware stable_1.2.1): every value below is readable without the PIN code.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Protocol

SERIAL_UUID = "00002a25-0000-1000-8000-00805f9b34fb"  # In&box long id
FIRMWARE_UUID = "00002a26-0000-1000-8000-00805f9b34fb"
BATTERY_UUID = "496e0052-0000-696f-6e01-000000000000"
STATE_UUID = "496e0057-0000-696f-6e01-000000000000"
SYNC_UUID = "496e0058-0000-696f-6e01-000000000000"

STATES = (
    "invalid",
    "idle",
    "fall_detection",
    "usb_connection",
    "synchronizing",
    "hotspot_mode",
    "stop",
    "sleep",
    "test_bench",
    "remote_ble_off",
    "start_up_usb",
    "bonding",
)


class GattReader(Protocol):
    """What we need from a connected BleakClient."""

    async def read_gatt_char(self, char_specifier: str, **kwargs: Any) -> bytearray:
        """Read a characteristic."""


@dataclass(frozen=True)
class BleReading:
    """One reading of an In&box."""

    long_id: str
    firmware: str
    battery: int
    charging: bool
    state: str
    sync_sent: int
    sync_total: int

    @property
    def sync_percent(self) -> int:
        """Share of ride files already uploaded to the cloud."""
        return 100 * self.sync_sent // self.sync_total if self.sync_total else 100

    def as_dict(self) -> dict[str, Any]:
        """Serializable form, for storage."""
        return asdict(self)


def decode_battery(value: bytes) -> tuple[int, bool]:
    """Return (level %, charging): above 100 means charging, level = value - 101."""
    raw = value[0]
    charging = raw > 100
    return max(0, min(100, raw - 101 if charging else raw)), charging


def decode_state(value: bytes) -> str:
    """State is held in the 4 low bits."""
    index = value[0] & 0x0F
    return STATES[index] if index < len(STATES) else "invalid"


def decode_sync(value: bytes) -> tuple[int, int]:
    """Two little-endian int32: files uploaded, files in total."""
    return int.from_bytes(value[0:4], "little"), int.from_bytes(value[4:8], "little")


async def read_inebox(client: GattReader) -> BleReading:
    """Read everything we expose from a connected In&box."""

    async def read(uuid: str) -> bytes:
        return bytes(await client.read_gatt_char(uuid))

    battery, charging = decode_battery(await read(BATTERY_UUID))
    sent, total = decode_sync(await read(SYNC_UUID))
    return BleReading(
        long_id=(await read(SERIAL_UUID)).decode(errors="replace").strip("\x00 "),
        firmware=(await read(FIRMWARE_UUID)).decode(errors="replace").strip("\x00 "),
        battery=battery,
        charging=charging,
        state=decode_state(await read(STATE_UUID)),
        sync_sent=sent,
        sync_total=total,
    )
