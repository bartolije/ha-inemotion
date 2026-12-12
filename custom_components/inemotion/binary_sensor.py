"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import InemotionBleCoordinator, InemotionConfigEntry
from .entity import InemotionBleEntity

PARALLEL_UPDATES = 0  # coordinator based


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InemotionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors; new In&box units get theirs on the next poll."""
    runtime = entry.runtime_data
    known: set[str] = set()

    def add_inboxes() -> None:
        new = [
            m["long_id"]
            for m in runtime.cloud.data.masters
            if m["long_id"] not in known
        ]
        known.update(new)
        async_add_entities(
            ChargingSensor(runtime.ble, long_id)
            for long_id in new
            if runtime.ble.wanted(long_id)
        )

    add_inboxes()
    entry.async_on_unload(runtime.cloud.async_add_listener(add_inboxes))


class ChargingSensor(InemotionBleEntity, BinarySensorEntity):
    """In&box charging, from the last Bluetooth reading."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator: InemotionBleCoordinator, long_id: str) -> None:
        """Initialize."""
        super().__init__(coordinator, "charging", long_id)

    @property
    def is_on(self) -> bool | None:
        """Last known charging state."""
        reading = self.reading
        return reading.charging if reading else None
