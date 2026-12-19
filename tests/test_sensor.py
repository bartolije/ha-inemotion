"""Entities from the cloud and from Bluetooth readings."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.exc import BleakError
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.inemotion.ble import (
    BATTERY_UUID,
    FIRMWARE_UUID,
    PIN_UUID,
    RX_UUID,
    SERIAL_UUID,
    STATE_UUID,
    SYNC_UUID,
    TX_UUID,
)
from custom_components.inemotion.const import BLE_MIN_INTERVAL

from .const import LONG_ID


def gatt(long_id: str = LONG_ID, battery: int = 0xA1) -> dict[str, bytes]:
    """GATT values like the real In&box read on 12/12/2026."""
    return {
        SERIAL_UUID: long_id.encode(),
        FIRMWARE_UUID: b"stable_1.2.1",
        BATTERY_UUID: bytes([battery]),
        STATE_UUID: b"\x01",
        SYNC_UUID: bytes.fromhex("3d0200003d020000"),
    }


# Answer of the real In&box to READ_CURRENT_ALGORITHM_2 on 12/12/2026 (Street).
MODE_ANSWER = bytes.fromhex("0012340100000000000000000000000000000000")


def fake_client(values: dict[str, bytes], mode_answer: bytes | None = MODE_ANSWER) -> MagicMock:
    """A connected BleakClient answering from `values`, and on the command channel."""
    client = MagicMock()
    client.read_gatt_char = AsyncMock(side_effect=lambda uuid, **_: bytearray(values[uuid]))
    client.disconnect = AsyncMock()
    notify: list[Any] = []

    async def start_notify(uuid: str, cb: Any) -> None:
        if mode_answer is None:  # firmware without the command channel
            raise BleakError("characteristic not found")
        notify.append(cb)

    client.start_notify = AsyncMock(side_effect=start_notify)

    async def write(uuid: str, data: bytes, response: bool) -> None:
        if uuid == TX_UUID and data == bytes.fromhex("00023404") and notify:
            notify[0](None, bytearray(mode_answer))

    client.write_gatt_char = AsyncMock(side_effect=write)
    return client


def advertisement(address: str = "AA:BB:CC:DD:EE:FF") -> Any:
    """Minimal service info for the callback."""
    info = MagicMock()
    info.address = address
    info.name = "In&box"
    info.rssi = -71
    info.source = "AA:00:00:00:00:01"
    return info


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Load the entry."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_cloud_sensors(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Membership, distances, mode, synchronization and inflations."""
    freezer.move_to("2026-12-12 12:00:00+00:00")
    await setup(hass, entry)
    state = lambda e: hass.states.get(e).state  # noqa: E731
    assert state("sensor.in_motion_membership") == "active"
    assert state("sensor.in_motion_membership_renewal") == "2027-03-06T09:07:06+00:00"
    assert state("sensor.in_motion_distance_12_months") == "15330.672"
    assert state("sensor.in_motion_distance_this_month") == "13.449"
    assert state("sensor.in_motion_inflations") == "1"
    assert state("sensor.in_motion_ecall_emergency_call") == "purchased"
    assert state("sensor.in_motion_last_inflation") == "2025-05-01T10:00:00+00:00"
    assert state("sensor.in_box_detection_mode") == "moto_road"
    assert state("sensor.in_box_last_synchronization") == "2026-12-12T15:47:13+00:00"


async def test_bluetooth_reading(
    hass: HomeAssistant,
    api: AiohttpClientMocker,
    entry: MockConfigEntry,
    mock_bluetooth_api: dict[str, Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A wake-up advertisement leads to one reading; values are kept and saved."""
    await setup(hass, entry)
    assert hass.states.get("sensor.in_box_battery").state == STATE_UNAVAILABLE
    callback = mock_bluetooth_api["callbacks"][0]
    client = fake_client(gatt())
    with patch("custom_components.inemotion.coordinator.establish_connection", return_value=client) as connect:
        callback(advertisement(), None)
        await hass.async_block_till_done()
        callback(advertisement(), None)  # within BLE_MIN_INTERVAL: ignored
        await hass.async_block_till_done()
    assert connect.call_count == 1
    client.disconnect.assert_awaited_once()
    assert hass.states.get("sensor.in_box_battery").state == "60"
    assert hass.states.get("binary_sensor.in_box_charging").state == "on"
    assert hass.states.get("sensor.in_box_state").state == "idle"
    assert hass.states.get("sensor.in_box_synchronization_progress").state == "100"
    assert hass.states.get("sensor.in_box_mode_in_the_in_box").state == "moto_road"
    client.write_gatt_char.assert_any_await(PIN_UUID, b"9999", response=True)
    assert hass.states.get("sensor.in_box_last_bluetooth_reading").state != STATE_UNAVAILABLE

    freezer.tick(BLE_MIN_INTERVAL)
    with patch(
        "custom_components.inemotion.coordinator.establish_connection",
        return_value=fake_client(gatt(battery=80), mode_answer=None),
    ):
        callback(advertisement(), None)
        await hass.async_block_till_done()
    assert hass.states.get("sensor.in_box_battery").state == "80"
    # An In&box without the command channel: the mode is unknown, the rest is read.
    assert hass.states.get("sensor.in_box_mode_in_the_in_box").state == "unknown"
    assert hass.states.get("binary_sensor.in_box_charging").state == "off"

    # Values survive a reload (stored), before the In&box is seen again.
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.in_box_battery").state == "80"


async def test_nameless_advertisement(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry, mock_bluetooth_api: dict[str, Any]
) -> None:
    """A passive scan gets no name: the In&box is still recognised by its service."""
    from homeassistant.components.bluetooth import BluetoothServiceInfoBleak  # noqa: PLC0415
    from homeassistant.components.bluetooth.match import ble_device_matches  # noqa: PLC0415
    from pytest_homeassistant.components.bluetooth import (  # noqa: PLC0415
        generate_advertisement_data,
        generate_ble_device,
    )

    await setup(hass, entry)
    address = "FF:8F:DD:50:5F:46"
    # As a Home Assistant adapter saw a real In&box on 13/12/2026: no local name.
    info = BluetoothServiceInfoBleak(
        name=address,
        address=address,
        rssi=-72,
        manufacturer_data={89: bytes.fromhex("005336c900")},
        service_data={},
        service_uuids=["496e0040-0000-696f-6e01-000000000000"],
        source="local",
        device=generate_ble_device(address, None),
        advertisement=generate_advertisement_data(),
        connectable=True,
        time=0,
        tx_power=None,
    )
    matching = [m for m in mock_bluetooth_api["matchers"] if ble_device_matches(m, info)]
    assert len(matching) == 1
    with patch(
        "custom_components.inemotion.coordinator.establish_connection", return_value=fake_client(gatt())
    ) as connect:
        mock_bluetooth_api["callbacks"][0](info, None)
        await hass.async_block_till_done()
    assert connect.call_count == 1
    assert hass.states.get("sensor.in_box_battery").state == "60"


async def test_bluetooth_failures_and_other_box(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry, mock_bluetooth_api: dict[str, Any]
) -> None:
    """A failed connection or an In&box of another account changes nothing."""
    await setup(hass, entry)
    callback = mock_bluetooth_api["callbacks"][0]
    with patch("custom_components.inemotion.coordinator.establish_connection", side_effect=BleakError("x")):
        callback(advertisement("11:11:11:11:11:11"), None)
        await hass.async_block_till_done()
    with patch(
        "custom_components.inemotion.coordinator.establish_connection",
        return_value=fake_client(gatt(long_id="SOMEONE-ELSE")),
    ):
        callback(advertisement("22:22:22:22:22:22"), None)
        await hass.async_block_till_done()
    with patch(
        "custom_components.inemotion.coordinator.establish_connection",
        return_value=fake_client({**gatt(), BATTERY_UUID: b""}),
    ):
        callback(advertisement("33:33:33:33:33:33"), None)
        await hass.async_block_till_done()
    assert hass.states.get("sensor.in_box_battery").state == STATE_UNAVAILABLE
    outcomes = [a["outcome"] for a in entry.runtime_data.ble.attempts]
    assert outcomes[0].startswith("failed: BleakError")
    assert outcomes[1] == "another account's In&box"
    assert outcomes[2].startswith("failed: IndexError")


@pytest.mark.parametrize("scanners", [0])
async def test_without_bluetooth(hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry) -> None:
    """Without any Bluetooth adapter or proxy, no Bluetooth entity is created."""
    await setup(hass, entry)
    registry = er.async_get(hass)
    ids = {e.unique_id for e in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert f"{LONG_ID}_detection_mode" in ids
    assert not {f"{LONG_ID}_battery", f"{LONG_ID}_charging"} & ids


async def test_new_inbox_gets_entities(
    hass: HomeAssistant, api: AiohttpClientMocker, entry: MockConfigEntry
) -> None:
    """An In&box paired later gets its entities at the next poll."""
    await setup(hass, entry)
    data = entry.runtime_data.cloud.data
    data.masters.append({**data.masters[0], "long_id": "LONGID0002", "short_id": "7654321"})
    entry.runtime_data.cloud.async_set_updated_data(data)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", "inemotion", "LONGID0002_detection_mode")
    assert registry.async_get_entity_id("binary_sensor", "inemotion", "LONGID0002_charging")
    data.masters.pop()
    entry.runtime_data.cloud.async_set_updated_data(data)
    await hass.async_block_till_done()
    # Unpaired from the account: device and entities are removed (stale devices).
    assert registry.async_get_entity_id("sensor", "inemotion", "LONGID0002_detection_mode") is None
