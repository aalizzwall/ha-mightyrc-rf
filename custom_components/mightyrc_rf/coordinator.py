"""Persistent BLE connection manager for MightyRC RF transmitter."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import (
    CHAR_NOTIFY,
    CHAR_RF_CMD,
    CHAR_STATUS_KEEPER,
    KEEPALIVE_INTERVAL,
    RECONNECT_DELAY,
)

_LOGGER = logging.getLogger(__name__)


def parse_rf_addr(addr: int | str) -> int:
    """Parse a 20-bit RF base address (low nibble must be 0)."""
    val = int(addr, 0) if isinstance(addr, str) else int(addr)
    if val < 0 or val > 0xFFFFF0:
        raise ValueError(f"RF address out of range (0x000000..0xFFFFF0): {hex(val)}")
    if (val & 0xF) != 0:
        raise ValueError(f"RF base address must end in 0 (e.g. 0x123450): {hex(val)}")
    return val


def build_rf_payload(base_addr: int, turn_on: bool) -> bytes:
    """Build MightyRC 5-byte 433.92MHz RF payload."""
    addr = parse_rf_addr(base_addr)
    code = (addr | 0x03) if turn_on else (addr | 0x0C)
    return bytes(
        [
            0x07,
            (code >> 24) & 0xFF,
            (code >> 16) & 0xFF,
            (code >> 8) & 0xFF,
            code & 0xFF,
        ]
    )


class MightyRCBLEManager:
    """Manages a persistent BLE connection to MightyRC with ffcb=0x01 keepalive."""

    def __init__(self, hass: HomeAssistant, address: str) -> None:
        self.hass = hass
        self.address = address.upper()
        self._client: BleakClient | None = None
        self._lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._bg_task: asyncio.Task[None] | None = None

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    async def async_start(self) -> None:
        """Start background persistent connection & keepalive loop."""
        if self._bg_task is None or self._bg_task.done():
            self._stop_event.clear()
            self._bg_task = self.hass.async_create_background_task(
                self._connection_loop(),
                name=f"mightyrc_rf_keepalive_{self.address}",
            )

    async def async_stop(self) -> None:
        """Stop background loop and disconnect cleanly."""
        self._stop_event.set()
        if self._bg_task is not None:
            self._bg_task.cancel()
            try:
                await self._bg_task
            except asyncio.CancelledError:
                pass
            self._bg_task = None
        await self._async_disconnect()

    async def _async_disconnect(self) -> None:
        async with self._lock:
            if self._client is not None:
                try:
                    await self._client.disconnect()
                except Exception:  # noqa: BLE001
                    pass
                self._client = None

    async def _async_ensure_connected(self) -> BleakClient:
        """Ensure an active BLE connection exists (caller holds self._lock)."""
        if self._client is not None and self._client.is_connected:
            return self._client

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )
        if ble_device is None:
            raise HomeAssistantError(
                f"找不到 MightyRC ({self.address})，請確認裝置已通電並在藍牙範圍內。"
            )

        _LOGGER.debug("Connecting to MightyRC at %s", self.address)
        client = await establish_connection(
            BleakClient,
            ble_device,
            name=f"MightyRC-{self.address}",
            disconnected_callback=self._on_disconnected,
        )
        # Official MightyRC connection keeper handshake (BLEHelper$h.onServicesDiscovered)
        try:
            await client.start_notify(CHAR_NOTIFY, self._on_notify)
        except Exception:  # noqa: BLE001
            _LOGGER.debug("Optional notify subscribe on %s skipped", CHAR_NOTIFY)

        await client.write_gatt_char(CHAR_STATUS_KEEPER, bytes([0x01]), response=True)
        self._client = client
        _LOGGER.info("Connected to MightyRC (%s) with ffcb=0x01 keepalive", self.address)
        return client

    def _on_disconnected(self, client: BleakClient) -> None:
        _LOGGER.warning("MightyRC (%s) disconnected; will auto-reconnect", self.address)
        if self._client is client:
            self._client = None

    def _on_notify(self, _sender: Any, data: bytearray) -> None:
        _LOGGER.debug("MightyRC (%s) notify: %s", self.address, data.hex())

    async def _connection_loop(self) -> None:
        """Keep BLE connected and send ffcb=0x01 heartbeat every KEEPALIVE_INTERVAL."""
        while not self._stop_event.is_set():
            try:
                async with self._lock:
                    client = await self._async_ensure_connected()
                    await client.write_gatt_char(
                        CHAR_STATUS_KEEPER, bytes([0x01]), response=True
                    )
                    _LOGGER.debug("MightyRC (%s) keepalive ffcb=0x01 OK", self.address)
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=KEEPALIVE_INTERVAL
                )
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug(
                    "MightyRC (%s) keepalive/connect retry in %ss: %s",
                    self.address,
                    RECONNECT_DELAY,
                    err,
                )
                await self._async_disconnect()
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(), timeout=RECONNECT_DELAY
                    )
                except asyncio.TimeoutError:
                    continue

    async def async_send_rf(
        self, base_addr: int | str, turn_on: bool, repeat: int = 1
    ) -> None:
        """Send 433.92MHz RF ON/OFF command via MightyRC."""
        payload = build_rf_payload(parse_rf_addr(base_addr), turn_on)
        repeat = max(1, min(int(repeat), 5))
        async with self._lock:
            try:
                client = await self._async_ensure_connected()
                for idx in range(repeat):
                    await client.write_gatt_char(CHAR_RF_CMD, payload, response=True)
                    if idx + 1 < repeat:
                        await asyncio.sleep(0.25)
            except (BleakError, TimeoutError, OSError) as err:
                # Reset stale client and retry once
                if self._client is not None:
                    try:
                        await self._client.disconnect()
                    except Exception:  # noqa: BLE001
                        pass
                    self._client = None
                try:
                    client = await self._async_ensure_connected()
                    await client.write_gatt_char(CHAR_RF_CMD, payload, response=True)
                except Exception as retry_err:  # noqa: BLE001
                    raise HomeAssistantError(
                        f"無法傳送指令到 MightyRC ({self.address}): {retry_err}"
                    ) from err

    async def async_pair_outlet(
        self, base_addr: int | str, count: int = 15, interval: float = 1.5
    ) -> None:
        """Continuously emit ON RF pulses to pair a BH9907U outlet in learning mode."""
        payload = build_rf_payload(parse_rf_addr(base_addr), True)
        count = max(1, min(int(count), 30))
        interval = max(0.3, min(float(interval), 5.0))
        _LOGGER.info(
            "Starting BH9907U pairing loop for %s (%s pulses every %ss)",
            hex(parse_rf_addr(base_addr)),
            count,
            interval,
        )
        for idx in range(count):
            async with self._lock:
                client = await self._async_ensure_connected()
                await client.write_gatt_char(CHAR_RF_CMD, payload, response=True)
            if idx + 1 < count:
                await asyncio.sleep(interval)
