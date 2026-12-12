"""GATT decoding (values read on a real In&box on 12/12/2026)."""

from custom_components.inemotion.ble import BleReading, decode_battery, decode_state, decode_sync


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
