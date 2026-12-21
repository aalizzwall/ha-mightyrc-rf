"""Switch platform for MightyRC 433.92MHz RF outlets (BH9907U)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CONF_ADDRESS,
    CONF_OUTLET_ADDR,
    CONF_OUTLET_NAME,
    CONF_OUTLETS,
    DOMAIN,
)
from .coordinator import MightyRCBLEManager, parse_rf_addr


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up MightyRC RF switch entities from config entry options."""
    manager: MightyRCBLEManager = hass.data[DOMAIN][entry.entry_id]
    outlets: list[dict[str, Any]] = entry.options.get(CONF_OUTLETS, [])

    entities = [
        MightyRCRFSwitch(
            manager=manager,
            hub_address=entry.data[CONF_ADDRESS].upper(),
            name=o[CONF_OUTLET_NAME],
            rf_addr=parse_rf_addr(o[CONF_OUTLET_ADDR]),
        )
        for o in outlets
    ]
    async_add_entities(entities)


class MightyRCRFSwitch(SwitchEntity, RestoreEntity):
    """Representation of a BH9907U 433.92MHz RF outlet controlled via MightyRC."""

    _attr_device_class = SwitchDeviceClass.OUTLET
    _attr_assumed_state = True  # One-way RF: allows re-sending ON or OFF anytime

    def __init__(
        self,
        manager: MightyRCBLEManager,
        hub_address: str,
        name: str,
        rf_addr: int,
    ) -> None:
        self._manager = manager
        self._hub_address = hub_address
        self._rf_addr = rf_addr
        self._attr_name = name
        self._attr_unique_id = f"{hub_address}_{hex(rf_addr)}"
        self._attr_is_on = False
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, hub_address)},
            name=f"MightyRC ({hub_address})",
            manufacturer="MightyRC",
            model="MightyRC BLE-to-433MHz Bridge",
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "rf_addr": hex(self._rf_addr),
            "mightyrc_address": self._hub_address,
            "mightyrc_connected": self._manager.is_connected,
        }

    async def async_added_to_hass(self) -> None:
        """Restore last known switch state across Home Assistant restarts."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state is not None:
            self._attr_is_on = last_state.state == STATE_ON

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Send discrete 433MHz ON command."""
        await self._manager.async_send_rf(self._rf_addr, True)
        self._attr_is_on = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Send discrete 433MHz OFF command."""
        await self._manager.async_send_rf(self._rf_addr, False)
        self._attr_is_on = False
        self.async_write_ha_state()
