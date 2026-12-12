"""Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .ble import STATES, BleReading
from .const import DETECTION_MODES
from .coordinator import CloudData, InemotionConfigEntry
from .entity import InemotionBleEntity, InemotionCloudEntity

PARALLEL_UPDATES = 0  # coordinator based


def _ts(value: Any) -> datetime | None:
    return dt_util.utc_from_timestamp(int(value)) if value else None


def _month_meters(data: CloudData) -> int:
    period = dt_util.now().strftime("%Y-%m")
    months = (data.rides.get("user") or {}).get("by_months") or []
    return sum(
        int(m.get("driving_meters") or 0) for m in months if m.get("period") == period
    )


def _mode(data: CloudData) -> str | None:
    membership = data.membership
    return DETECTION_MODES.get(membership.get("algo_id", -1)) if membership else None


def _last_inflation(data: CloudData) -> datetime | None:
    dates = [
        dt_util.parse_datetime(str(i["inflatedAt"]))
        for i in data.inflations
        if i.get("inflatedAt")
    ]
    return max((d for d in dates if d), default=None)


@dataclass(frozen=True, kw_only=True)
class CloudSensorDescription(SensorEntityDescription):
    """Sensor computed from cloud data."""

    value_fn: Callable[[CloudData], Any]


@dataclass(frozen=True, kw_only=True)
class InboxSensorDescription(SensorEntityDescription):
    """Sensor computed from one In&box in the cloud data."""

    value_fn: Callable[[dict[str, Any], CloudData], Any]


@dataclass(frozen=True, kw_only=True)
class BleSensorDescription(SensorEntityDescription):
    """Sensor computed from a Bluetooth reading."""

    value_fn: Callable[[BleReading], Any]


ACCOUNT_SENSORS = (
    CloudSensorDescription(
        key="membership_status",
        translation_key="membership_status",
        value_fn=lambda d: (d.membership or {}).get("status"),
    ),
    CloudSensorDescription(
        key="membership_renewal",
        translation_key="membership_renewal",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: _ts((d.membership or {}).get("next_process")),
    ),
    CloudSensorDescription(
        key="distance_12_months",
        translation_key="distance_12_months",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        value_fn=lambda d: (d.rides.get("user") or {}).get("driving_meters"),
    ),
    CloudSensorDescription(
        key="distance_this_month",
        translation_key="distance_this_month",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        suggested_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        value_fn=_month_meters,
    ),
    CloudSensorDescription(
        key="inflations",
        translation_key="inflations",
        value_fn=lambda d: len(d.inflations),
    ),
    CloudSensorDescription(
        key="last_inflation",
        translation_key="last_inflation",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_last_inflation,
    ),
    CloudSensorDescription(
        key="ecall",
        translation_key="ecall",
        device_class=SensorDeviceClass.ENUM,
        options=["not_available", "available", "purchased"],
        value_fn=lambda d: d.user.get("ecall_status"),
    ),
    CloudSensorDescription(
        key="unpaid_invoices",
        translation_key="unpaid_invoices",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: (d.account.get("summary") or {}).get(
            "unpaid_invoices_count"
        ),
    ),
)

INBOX_SENSORS = (
    InboxSensorDescription(
        key="detection_mode",
        translation_key="detection_mode",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(DETECTION_MODES.values()),
        value_fn=lambda _m, d: _mode(d),
    ),
    InboxSensorDescription(
        key="last_sync",
        translation_key="last_sync",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda m, _d: _ts(m.get("last_synchronized_file")),
    ),
)

BLE_SENSORS = (
    BleSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda r: r.battery,
    ),
    BleSensorDescription(
        key="state",
        translation_key="state",
        device_class=SensorDeviceClass.ENUM,
        options=list(STATES),
        value_fn=lambda r: r.state,
    ),
    BleSensorDescription(
        key="box_mode",
        translation_key="box_mode",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(DETECTION_MODES.values()),
        value_fn=lambda r: DETECTION_MODES.get(r.mode) if r.mode is not None else None,
    ),
    BleSensorDescription(
        key="sync_progress",
        translation_key="sync_progress",
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda r: r.sync_percent,
    ),
    BleSensorDescription(
        key="firmware",
        translation_key="firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda r: r.firmware,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InemotionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors; new In&box units get their sensors on the next poll."""
    runtime = entry.runtime_data
    entities: list[SensorEntity] = [
        AccountSensor(runtime.cloud, d) for d in ACCOUNT_SENSORS
    ]
    known: set[str] = set()

    def add_inboxes() -> None:
        new = [
            m["long_id"]
            for m in runtime.cloud.data.masters
            if m["long_id"] not in known
        ]
        known.update(new)
        added: list[SensorEntity] = []
        for long_id in new:
            added += [InboxSensor(runtime.cloud, d, long_id) for d in INBOX_SENSORS]
            if runtime.ble.wanted(long_id):
                added += [BleSensor(runtime.ble, d, long_id) for d in BLE_SENSORS]
                added.append(BleReadAtSensor(runtime.ble, long_id))
        if added:
            async_add_entities(added)

    async_add_entities(entities)
    add_inboxes()
    entry.async_on_unload(runtime.cloud.async_add_listener(add_inboxes))


class AccountSensor(InemotionCloudEntity, SensorEntity):
    """Account level sensor."""

    entity_description: CloudSensorDescription

    def __init__(self, coordinator: Any, description: CloudSensorDescription) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value_fn(self.cloud)


class InboxSensor(InemotionCloudEntity, SensorEntity):
    """In&box sensor from the cloud."""

    entity_description: InboxSensorDescription

    def __init__(
        self, coordinator: Any, description: InboxSensorDescription, long_id: str
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key, long_id)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Current value."""
        master = self.master
        return self.entity_description.value_fn(master, self.cloud) if master else None


class BleSensor(InemotionBleEntity, SensorEntity):
    """In&box sensor from the last Bluetooth reading."""

    entity_description: BleSensorDescription

    def __init__(
        self, coordinator: Any, description: BleSensorDescription, long_id: str
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description.key, long_id)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Last read value."""
        reading = self.reading
        return self.entity_description.value_fn(reading) if reading else None


class BleReadAtSensor(InemotionBleEntity, SensorEntity):
    """When the In&box was last read over Bluetooth (age of the values above)."""

    _attr_translation_key = "last_bluetooth_reading"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: Any, long_id: str) -> None:
        """Initialize."""
        super().__init__(coordinator, "last_bluetooth_reading", long_id)

    @property
    def native_value(self) -> datetime | None:
        """Time of the last reading."""
        return self.coordinator.data.read_at.get(self.long_id)
