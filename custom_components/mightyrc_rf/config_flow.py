"""Config flow and Options flow (UI outlet management) for MightyRC RF Outlets."""

from __future__ import annotations

from typing import Any
import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ADDRESS,
    CONF_OUTLET_ADDR,
    CONF_OUTLET_NAME,
    CONF_OUTLETS,
    DEFAULT_FIRST_ADDR,
    DOMAIN,
    SERVICE_UUID,
)
from .coordinator import MightyRCBLEManager, parse_rf_addr


def _suggest_next_addr(outlets: list[dict[str, Any]]) -> str:
    """Suggest the next unused 20-bit RF base address (incrementing by 0x10)."""
    used = {parse_rf_addr(o[CONF_OUTLET_ADDR]) for o in outlets}
    candidate = DEFAULT_FIRST_ADDR
    while candidate in used and candidate < 0xFFFFF0:
        candidate += 0x10
    return hex(candidate)


class MightyRCConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MightyRC RF Outlets."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered_devices: dict[str, str] = {}

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle automatic Bluetooth discovery."""
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {
            "name": discovery_info.name or f"MightyRC ({discovery_info.address})"
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm discovered MightyRC device."""
        assert self._discovery_info is not None
        if user_input is not None:
            return self.async_create_entry(
                title=self._discovery_info.name or "MightyRC",
                data={CONF_ADDRESS: self._discovery_info.address.upper()},
                options={
                    CONF_OUTLETS: [
                        {
                            CONF_OUTLET_NAME: "BH9907U 插座 1",
                            CONF_OUTLET_ADDR: hex(DEFAULT_FIRST_ADDR),
                        }
                    ]
                },
            )
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={
                "name": self._discovery_info.name or "MightyRC",
                "address": self._discovery_info.address,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle manual setup from the HA UI."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input[CONF_ADDRESS].strip().upper()
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()

            initial_outlets: list[dict[str, Any]] = []
            first_name = user_input.get(CONF_OUTLET_NAME, "").strip()
            first_addr_raw = user_input.get(CONF_OUTLET_ADDR, "").strip()
            if first_name and first_addr_raw:
                try:
                    parsed = parse_rf_addr(first_addr_raw)
                    initial_outlets.append(
                        {
                            CONF_OUTLET_NAME: first_name,
                            CONF_OUTLET_ADDR: hex(parsed),
                        }
                    )
                except ValueError:
                    errors["base"] = "invalid_rf_addr"

            if not errors:
                return self.async_create_entry(
                    title=self._discovered_devices.get(address, f"MightyRC ({address})"),
                    data={CONF_ADDRESS: address},
                    options={CONF_OUTLETS: initial_outlets},
                )

        # Populate discovered MightyRC devices if any are currently visible
        current_addresses = self._async_current_ids()
        for info in async_discovered_service_info(self.hass, connectable=True):
            addr = info.address.upper()
            if addr in current_addresses:
                continue
            uuids = [u.lower() for u in (info.service_uuids or [])]
            if "mighty" in (info.name or "").lower() or SERVICE_UUID in uuids:
                self._discovered_devices[addr] = f"{info.name or 'MightyRC'} ({addr})"

        if self._discovered_devices:
            addr_field: Any = vol.In(self._discovered_devices)
        else:
            addr_field = str

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): addr_field,
                    vol.Optional(CONF_OUTLET_NAME, default="BH9907U 插座 1"): str,
                    vol.Optional(
                        CONF_OUTLET_ADDR, default=hex(DEFAULT_FIRST_ADDR)
                    ): str,
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MightyRCOptionsFlow(config_entry)


class MightyRCOptionsFlow(OptionsFlow):
    """Manage BH9907U outlets (add, remove, pair) directly from the HA UI."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    def _get_outlets(self) -> list[dict[str, Any]]:
        return list(self._entry.options.get(CONF_OUTLETS, []))

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Show management menu: Add, Remove, or Pair outlet."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["add_outlet", "remove_outlet", "pair_outlet"],
        )

    async def async_step_add_outlet(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Add a new BH9907U RF outlet."""
        errors: dict[str, str] = {}
        outlets = self._get_outlets()

        if user_input is not None:
            name = user_input[CONF_OUTLET_NAME].strip()
            addr_raw = user_input[CONF_OUTLET_ADDR].strip()
            start_pair = user_input.get("start_pair", False)
            try:
                parsed = parse_rf_addr(addr_raw)
                addr_hex = hex(parsed)
                if any(
                    parse_rf_addr(o[CONF_OUTLET_ADDR]) == parsed for o in outlets
                ):
                    errors["base"] = "duplicate_rf_addr"
            except ValueError:
                errors["base"] = "invalid_rf_addr"

            if not errors:
                outlets.append(
                    {CONF_OUTLET_NAME: name, CONF_OUTLET_ADDR: addr_hex}
                )
                if start_pair:
                    manager: MightyRCBLEManager | None = self.hass.data.get(
                        DOMAIN, {}
                    ).get(self._entry.entry_id)
                    if manager is not None:
                        self.hass.async_create_task(
                            manager.async_pair_outlet(parsed, count=15, interval=1.5)
                        )
                return self.async_create_entry(
                    title="", data={CONF_OUTLETS: outlets}
                )

        return self.async_show_form(
            step_id="add_outlet",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_OUTLET_NAME): str,
                    vol.Required(
                        CONF_OUTLET_ADDR, default=_suggest_next_addr(outlets)
                    ): str,
                    vol.Optional("start_pair", default=True): bool,
                }
            ),
            errors=errors,
        )

    async def async_step_remove_outlet(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Remove an existing BH9907U RF outlet and clean up its entity."""
        outlets = self._get_outlets()
        if not outlets:
            return self.async_abort(reason="no_outlets")

        if user_input is not None:
            target_addr = parse_rf_addr(user_input[CONF_OUTLET_ADDR])
            remaining = [
                o
                for o in outlets
                if parse_rf_addr(o[CONF_OUTLET_ADDR]) != target_addr
            ]
            # Remove orphaned entity from HA entity registry
            ent_reg = er.async_get(self.hass)
            unique_id = f"{self._entry.data[CONF_ADDRESS].upper()}_{hex(target_addr)}"
            entity_id = ent_reg.async_get_entity_id("switch", DOMAIN, unique_id)
            if entity_id:
                ent_reg.async_remove(entity_id)

            return self.async_create_entry(
                title="", data={CONF_OUTLETS: remaining}
            )

        choices = {
            o[CONF_OUTLET_ADDR]: f"{o[CONF_OUTLET_NAME]} ({o[CONF_OUTLET_ADDR]})"
            for o in outlets
        }
        return self.async_show_form(
            step_id="remove_outlet",
            data_schema=vol.Schema({vol.Required(CONF_OUTLET_ADDR): vol.In(choices)}),
        )

    async def async_step_pair_outlet(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Trigger 15-pulse RF pairing loop for an existing outlet."""
        outlets = self._get_outlets()
        if not outlets:
            return self.async_abort(reason="no_outlets")

        if user_input is not None:
            target_addr = parse_rf_addr(user_input[CONF_OUTLET_ADDR])
            manager: MightyRCBLEManager | None = self.hass.data.get(DOMAIN, {}).get(
                self._entry.entry_id
            )
            if manager is not None:
                self.hass.async_create_task(
                    manager.async_pair_outlet(target_addr, count=15, interval=1.5)
                )
            return self.async_create_entry(title="", data={CONF_OUTLETS: outlets})

        choices = {
            o[CONF_OUTLET_ADDR]: f"{o[CONF_OUTLET_NAME]} ({o[CONF_OUTLET_ADDR]})"
            for o in outlets
        }
        return self.async_show_form(
            step_id="pair_outlet",
            data_schema=vol.Schema({vol.Required(CONF_OUTLET_ADDR): vol.In(choices)}),
        )
