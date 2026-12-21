"""The MightyRC RF Outlets integration."""

from __future__ import annotations

import logging
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
import homeassistant.helpers.config_validation as cv

from .const import (
    CONF_ADDRESS,
    DOMAIN,
    SERVICE_PAIR_OUTLET,
    SERVICE_SEND_RF,
)
from .coordinator import MightyRCBLEManager, parse_rf_addr

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SWITCH]

SERVICE_SEND_RF_SCHEMA = vol.Schema(
    {
        vol.Required("rf_addr"): cv.string,
        vol.Required("action"): vol.In(["on", "off"]),
        vol.Optional("repeat", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
        vol.Optional("address"): cv.string,
    }
)

SERVICE_PAIR_OUTLET_SCHEMA = vol.Schema(
    {
        vol.Required("rf_addr"): cv.string,
        vol.Optional("count", default=15): vol.All(vol.Coerce(int), vol.Range(min=1, max=30)),
        vol.Optional("interval", default=1.5): vol.All(vol.Coerce(float), vol.Range(min=0.3, max=5.0)),
        vol.Optional("address"): cv.string,
    }
)


def _get_manager(hass: HomeAssistant, address: str | None = None) -> MightyRCBLEManager:
    managers: dict[str, MightyRCBLEManager] = hass.data.get(DOMAIN, {})
    if not managers:
        raise HomeAssistantError("尚未設定任何 MightyRC 裝置。")
    if address:
        target = address.upper()
        for mgr in managers.values():
            if mgr.address == target:
                return mgr
        raise HomeAssistantError(f"找不到位址為 {target} 的 MightyRC。")
    return next(iter(managers.values()))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up MightyRC RF Outlets from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    address: str = entry.data[CONF_ADDRESS]

    manager = MightyRCBLEManager(hass, address)
    await manager.async_start()
    hass.data[DOMAIN][entry.entry_id] = manager

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    _async_register_services(hass)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload integration when outlets are added or removed in Options UI."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    manager: MightyRCBLEManager | None = hass.data.get(DOMAIN, {}).pop(
        entry.entry_id, None
    )
    if manager is not None:
        await manager.async_stop()

    if not hass.data.get(DOMAIN):
        hass.services.async_remove(DOMAIN, SERVICE_SEND_RF)
        hass.services.async_remove(DOMAIN, SERVICE_PAIR_OUTLET)

    return unload_ok


def _async_register_services(hass: HomeAssistant) -> None:
    """Register mightyrc_rf.send_rf and mightyrc_rf.pair_outlet services."""
    if not hass.services.has_service(DOMAIN, SERVICE_SEND_RF):

        async def handle_send_rf(call: ServiceCall) -> None:
            rf_addr = parse_rf_addr(call.data["rf_addr"])
            turn_on = call.data["action"] == "on"
            repeat = call.data["repeat"]
            manager = _get_manager(hass, call.data.get("address"))
            await manager.async_send_rf(rf_addr, turn_on, repeat=repeat)

        hass.services.async_register(
            DOMAIN, SERVICE_SEND_RF, handle_send_rf, schema=SERVICE_SEND_RF_SCHEMA
        )

    if not hass.services.has_service(DOMAIN, SERVICE_PAIR_OUTLET):

        async def handle_pair_outlet(call: ServiceCall) -> None:
            rf_addr = parse_rf_addr(call.data["rf_addr"])
            count = call.data["count"]
            interval = call.data["interval"]
            manager = _get_manager(hass, call.data.get("address"))
            # Run pairing loop in background so service call returns promptly
            hass.async_create_task(
                manager.async_pair_outlet(rf_addr, count=count, interval=interval)
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_PAIR_OUTLET,
            handle_pair_outlet,
            schema=SERVICE_PAIR_OUTLET_SCHEMA,
        )
