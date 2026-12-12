"""Devices and base entities."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .ble import BleReading
from .const import DOMAIN
from .coordinator import CloudData, InemotionBleCoordinator, InemotionCloudCoordinator

MANUFACTURER = "IN&motion"


def account_device_id(entry: ConfigEntry) -> str:
    """Identifier of the account device."""
    return f"account_{entry.unique_id}"


def account_device_info(entry: ConfigEntry) -> DeviceInfo:
    """The account (membership, statistics)."""
    return DeviceInfo(
        identifiers={(DOMAIN, account_device_id(entry))},
        name=f"IN&motion {entry.title}",
        manufacturer=MANUFACTURER,
        model="Account",
        entry_type=DeviceEntryType.SERVICE,
    )


def inebox_device_info(master: dict[str, Any]) -> DeviceInfo:
    """An In&box unit."""
    return DeviceInfo(
        identifiers={(DOMAIN, master["long_id"])},
        name="In&box",
        manufacturer=MANUFACTURER,
        model="In&box",
        hw_version=str(master.get("hardware_version") or "") or None,
        serial_number=master.get("short_id"),
    )


def product_device_info(product: dict[str, Any], via_device_id: str | None) -> DeviceInfo:
    """An airbag vest, linked to the In&box device."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"product_{product['id']}")},
        name=product.get("model") or "Airbag",
        manufacturer=product.get("brand") or MANUFACTURER,
        model=product.get("model"),
        serial_number=product.get("serial"),
        via_device_id=via_device_id,
    )


class InemotionCloudEntity(CoordinatorEntity[InemotionCloudCoordinator]):
    """Entity fed by the cloud coordinator, on the account or on an In&box."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: InemotionCloudCoordinator, key: str, long_id: str | None = None
    ) -> None:
        """Attach to the In&box `long_id`, or to the account when None."""
        super().__init__(coordinator)
        self.long_id = long_id
        entry = coordinator.config_entry
        device = long_id or account_device_id(entry)
        self._attr_unique_id = f"{device}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device)})

    @property
    def cloud(self) -> CloudData:
        """Latest cloud data."""
        return self.coordinator.data

    @property
    def master(self) -> dict[str, Any] | None:
        """This In&box in the latest data (None once removed from the account)."""
        return next((m for m in self.cloud.masters if m["long_id"] == self.long_id), None)

    @property
    def available(self) -> bool:
        """Unavailable when the cloud fails or the In&box left the account."""
        return super().available and (self.long_id is None or self.master is not None)


class InemotionBleEntity(CoordinatorEntity[InemotionBleCoordinator]):
    """Entity fed by Bluetooth readings of an In&box; keeps the last value."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: InemotionBleCoordinator, key: str, long_id: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self.long_id = long_id
        self._attr_unique_id = f"{long_id}_{key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, long_id)})

    @property
    def reading(self) -> BleReading | None:
        """Last reading of this In&box."""
        return self.coordinator.data.readings.get(self.long_id)

    @property
    def available(self) -> bool:
        """Available once the In&box has been read at least once."""
        return self.reading is not None
