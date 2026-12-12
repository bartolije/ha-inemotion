"""In&box Bluetooth GATT reading (no Home Assistant imports).

Layout taken from the My In&box app 4.7.0 and checked on a real In&box
(firmware stable_1.2.1): the characteristics below are readable without the PIN code.
The detection mode goes through the app's command channel ("passthrough"): write
[fragment 0][length][command][0x04 request] on TX, answer notified on RX as
[fragment][length][command][action 0x01 data][value]; the app writes the PIN first.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any, Protocol

from bleak.exc import BleakError

SERIAL_UUID = "00002a25-0000-1000-8000-00805f9b34fb"  # In&box long id
FIRMWARE_UUID = "00002a26-0000-1000-8000-00805f9b34fb"
BATTERY_UUID = "496e0052-0000-696f-6e01-000000000000"
STATE_UUID = "496e0057-0000-696f-6e01-000000000000"
SYNC_UUID = "496e0058-0000-696f-6e01-000000000000"
PIN_UUID = "496e0041-0000-696f-6e01-000000000000"
TX_UUID = "496e0061-0000-696f-6e01-000000000000"
RX_UUID = "496e0062-0000-696f-6e01-000000000000"
READ_MODE = (
    0x34  # READ_CURRENT_ALGORITHM_2: answers the algo_id of the API (0 road, 1 track…)
)
ANSWER_TIMEOUT = 3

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

    async def write_gatt_char(
        self, char_specifier: str, data: bytes, *, response: bool
    ) -> None:
        """Write a characteristic."""

    async def start_notify(
        self, char_specifier: str, callback: Callable[[Any, bytearray], None]
    ) -> None:
        """Subscribe to a characteristic."""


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
    mode: int | None = (
        None  # None: not answered (older firmware, or readings saved before)
    )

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
    charging = raw > 100  # noqa: PLR2004 (protocol constant)
    return max(0, min(100, raw - 101 if charging else raw)), charging


def decode_state(value: bytes) -> str:
    """State is held in the 4 low bits."""
    index = value[0] & 0x0F
    return STATES[index] if index < len(STATES) else "invalid"


def decode_sync(value: bytes) -> tuple[int, int]:
    """Two little-endian int32: files uploaded, files in total."""
    return int.from_bytes(value[0:4], "little"), int.from_bytes(value[4:8], "little")


def decode_mode(answer: bytes) -> int | None:
    """Mode from the answer to READ_MODE, None if the In&box answered something else."""
    if (
        len(answer) > 4  # noqa: PLR2004 (header of 4 bytes + value)
        and answer[0] == 0
        and answer[2] == READ_MODE
        and answer[3] == 0x01
    ):
        return answer[4]
    return None


async def read_mode(client: GattReader, pin: str | None) -> int | None:
    """Ask the In&box its current detection mode; None when it does not answer."""
    answers: asyncio.Queue[bytes] = asyncio.Queue()
    try:
        if pin:
            await client.write_gatt_char(PIN_UUID, pin.encode(), response=True)
        await client.start_notify(
            RX_UUID, lambda _, data: answers.put_nowait(bytes(data))
        )
        await client.write_gatt_char(
            TX_UUID, bytes([0, 2, READ_MODE, 0x04]), response=True
        )
        return decode_mode(await asyncio.wait_for(answers.get(), ANSWER_TIMEOUT))
    except (BleakError, TimeoutError):
        return None


async def read_inebox(
    client: GattReader, pin_for: Callable[[str], str | None] = lambda _: None
) -> BleReading:
    """Read what we expose from a connected In&box (pin_for: PIN of a long id)."""

    async def read(uuid: str) -> bytes:
        return bytes(await client.read_gatt_char(uuid))

    long_id = (await read(SERIAL_UUID)).decode(errors="replace").strip("\x00 ")
    battery, charging = decode_battery(await read(BATTERY_UUID))
    sent, total = decode_sync(await read(SYNC_UUID))
    return BleReading(
        long_id=long_id,
        firmware=(await read(FIRMWARE_UUID)).decode(errors="replace").strip("\x00 "),
        battery=battery,
        charging=charging,
        state=decode_state(await read(STATE_UUID)),
        sync_sent=sent,
        sync_total=total,
        mode=await read_mode(client, pin_for(long_id)),
    )
