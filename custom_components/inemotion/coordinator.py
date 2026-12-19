"""Coordinators: cloud polling and In&box Bluetooth readings."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import InemotionAuthError, InemotionClient, InemotionError
from .ble import BleReading, read_inebox
from .const import BLE_MIN_INTERVAL, BLE_NAMES, BLE_SERVICE_UUID, DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


@dataclass
class CloudData:
    """Everything read from the cloud in one poll."""

    user: dict[str, Any]
    masters: list[dict[str, Any]]
    account: dict[str, Any]
    rides: dict[str, Any]
    inflations: list[dict[str, Any]]

    @property
    def membership(self) -> dict[str, Any] | None:
        """Main membership (the account usually has one)."""
        memberships = self.account.get("memberships") or []
        return memberships[0] if memberships else None


@dataclass
class InemotionRuntime:
    """Objects shared by the platforms."""

    client: InemotionClient
    cloud: InemotionCloudCoordinator
    ble: InemotionBleCoordinator


type InemotionConfigEntry = ConfigEntry[InemotionRuntime]


class InemotionCloudCoordinator(DataUpdateCoordinator[CloudData]):
    """Poll the IN&motion cloud."""

    config_entry: InemotionConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: InemotionConfigEntry, client: InemotionClient
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> CloudData:
        try:
            masters = await self.client.masters()
            modes = sorted(
                {m for b in masters for m in b.get("available_detection_modes") or []}
            )
            user, account, rides, inflations = await asyncio.gather(
                self.client.me(),
                self.client.account_summary(),
                self.client.rides_summary(modes or [0]),
                self.client.inflations(),
            )
        except InemotionAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except InemotionError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        return CloudData(user, masters, account, rides, inflations)


@dataclass
class BleState:
    """Last Bluetooth reading of each In&box, by long id."""

    readings: dict[str, BleReading] = field(default_factory=dict)
    read_at: dict[str, datetime] = field(default_factory=dict)


class InemotionBleCoordinator(DataUpdateCoordinator[BleState]):
    """Read an In&box over Bluetooth each time it wakes up near Home Assistant.

    The In&box sleeps at rest and only advertises once moved, so there is
    nothing to poll: each advertisement triggers at most one short connection
    per BLE_MIN_INTERVAL. Readings are stored so values survive a restart.
    """

    config_entry: InemotionConfigEntry

    def __init__(self, hass: HomeAssistant, entry: InemotionConfigEntry) -> None:
        """Initialize."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN}_ble")
        self._store: Store[dict[str, Any]] = Store(
            hass, 1, f"{DOMAIN}.{entry.entry_id}"
        )
        self._last_attempt: dict[str, datetime] = {}
        # Last connection attempts, for diagnostics (no address, no identifier).
        self.attempts: deque[dict[str, Any]] = deque(maxlen=10)
        self._lock = asyncio.Lock()
        self.data = BleState()

    async def _async_update_data(self) -> BleState:
        # Readings arrive with advertisements; a manual refresh has nothing to fetch.
        return self.data

    @property
    def available(self) -> bool:
        """True if Home Assistant has a Bluetooth adapter or proxy able to connect."""
        return bluetooth.async_scanner_count(self.hass, connectable=True) > 0

    def wanted(self, long_id: str) -> bool:
        """Create Bluetooth entities only if they can ever get a value.

        Without a connectable adapter or proxy they would stay unavailable forever.
        """
        return self.available or long_id in self.data.readings

    async def async_start(self) -> None:
        """Load saved readings and listen for In&box advertisements."""
        if saved := await self._store.async_load():
            for long_id, item in saved.get("readings", {}).items():
                self.data.readings[long_id] = BleReading(**item["reading"])
                self.data.read_at[long_id] = (
                    dt_util.parse_datetime(item["read_at"]) or dt_util.utcnow()
                )
        matchers = [
            bluetooth.BluetoothCallbackMatcher(local_name=name, connectable=True)
            for name in BLE_NAMES
        ]
        matchers.append(
            bluetooth.BluetoothCallbackMatcher(
                service_uuid=BLE_SERVICE_UUID, connectable=True
            )
        )
        for matcher in matchers:
            self.config_entry.async_on_unload(
                bluetooth.async_register_callback(
                    self.hass,
                    self._async_advertisement,
                    matcher,
                    bluetooth.BluetoothScanningMode.ACTIVE,
                )
            )

    @callback
    def _async_advertisement(
        self,
        info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        now = dt_util.utcnow()
        last = self._last_attempt.get(info.address)
        if last and now - last < BLE_MIN_INTERVAL:
            return
        self._last_attempt[info.address] = now
        self.config_entry.async_create_background_task(
            self.hass, self._async_read(info), f"{DOMAIN} read {info.address}"
        )

    def _pin(self, long_id: str) -> str | None:
        """PIN code of one of the account's In&box, as the app sends it."""
        masters = self.config_entry.runtime_data.cloud.data.masters
        return next(
            (
                str(m["pincode"])
                for m in masters
                if m.get("long_id") == long_id and m.get("pincode")
            ),
            None,
        )

    def _attempt(self, info: bluetooth.BluetoothServiceInfoBleak, outcome: str) -> None:
        scanner = bluetooth.async_scanner_by_source(self.hass, info.source)
        self.attempts.append(
            {
                "at": dt_util.utcnow().isoformat(),
                "rssi": info.rssi,
                "scanner": scanner.name if scanner else None,
                "outcome": outcome,
            }
        )

    async def _async_read(self, info: bluetooth.BluetoothServiceInfoBleak) -> None:
        async with self._lock:  # one connection at a time is plenty
            device = (
                bluetooth.async_ble_device_from_address(
                    self.hass, info.address, connectable=True
                )
                or info.device
            )
            try:
                client = await establish_connection(
                    BleakClientWithServiceCache, device, info.name or info.address
                )
                try:
                    reading = await read_inebox(client, self._pin)
                finally:
                    await client.disconnect()
            # IndexError: a characteristic answered empty (decode reads its first byte).
            except (BleakError, TimeoutError, IndexError) as err:
                _LOGGER.debug("In&box %s not read: %s", info.address, err)
                self._attempt(info, f"failed: {type(err).__name__}: {err}")
                return
            known = {
                m["long_id"] for m in self.config_entry.runtime_data.cloud.data.masters
            }
            if reading.long_id not in known:
                _LOGGER.debug("In&box %s belongs to another account", info.address)
                self._attempt(info, "another account's In&box")
                return
            self._attempt(
                info, "read" if reading.mode is not None else "read, mode not answered"
            )
            _LOGGER.debug(
                "In&box read: battery %s%%, charging %s, state %s, sync %s/%s, mode %s",
                reading.battery,
                reading.charging,
                reading.state,
                reading.sync_sent,
                reading.sync_total,
                reading.mode,
            )
            self.data.readings[reading.long_id] = reading
            self.data.read_at[reading.long_id] = dt_util.utcnow()
            self.async_set_updated_data(self.data)
            await self._store.async_save(
                {
                    "readings": {
                        long_id: {
                            "reading": r.as_dict(),
                            "read_at": self.data.read_at[long_id].isoformat(),
                        }
                        for long_id, r in self.data.readings.items()
                    }
                }
            )
