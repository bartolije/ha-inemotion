"""GATT decoding (values read on a real In&box on 12/12/2026)."""

from unittest.mock import AsyncMock, MagicMock, patch

from custom_components.inemotion.ble import BleReading, decode_battery, decode_mode, decode_state, decode_sync, read_mode


def test_battery() -> None:
    """Above 100 means charging; the level is the value minus 101."""
    assert decode_battery(bytes([0xA1])) == (60, True)
    assert decode_battery(bytes([80])) == (80, False)
    assert decode_battery(bytes([201])) == (100, True)
    assert decode_battery(bytes([255])) == (100, True)


def test_state() -> None:
    """Only the low 4 bits carry the state."""
    assert decode_state(b"\x01") == "idle"
    assert decode_state(b"\x14") == "synchronizing"
    assert decode_state(b"\x0f") == "invalid"


def test_sync() -> None:
    """Two little-endian counters."""
    assert decode_sync(bytes.fromhex("3d0200003d020000")) == (573, 573)
    assert BleReading("x", "f", 1, False, "idle", 1, 4).sync_percent == 25
    assert BleReading("x", "f", 1, False, "idle", 0, 0).sync_percent == 100


def test_mode() -> None:
    """Answer to READ_CURRENT_ALGORITHM_2; anything else is no mode."""
    assert decode_mode(bytes.fromhex("00123401") + bytes(16)) == 0
    assert decode_mode(bytes.fromhex("0012340101")) == 1
    assert decode_mode(bytes.fromhex("000334ff07")) is None  # error answer
    assert decode_mode(bytes.fromhex("0012270102")) is None  # another command
    assert decode_mode(b"") is None


async def test_mode_without_answer() -> None:
    """An In&box that never answers gives no mode instead of blocking the reading."""
    client = MagicMock(write_gatt_char=AsyncMock(), start_notify=AsyncMock())
    with patch("custom_components.inemotion.ble.ANSWER_TIMEOUT", 0.01):
        assert await read_mode(client, None) is None
    client.write_gatt_char.assert_awaited_once()  # no PIN known: only the request
