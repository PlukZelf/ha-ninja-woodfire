"""Config flow for Ninja Woodfire integration.

Supports:
- Automatic discovery via HA Bluetooth integration (preferred).
- Manual entry of any Bluetooth address.
- Options flow: rename the grill, link its device page to a dashboard.

Security:
- Only devices that broadcast as a Ninja grill are listed. Any other address
  can be typed, and is added only after a warning.
- User must explicitly confirm the device before it is stored.
- No automatic pairing with unknown devices.
"""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    BLE_NAME_PREFIX,
    COMPANY_ID,
    CONF_ADDRESS,
    CONF_DASHBOARD,
    DOMAIN,
    NINJA_SERVICE_UUID,
)
from .dashboards import async_get_pages

_LOGGER = logging.getLogger(__name__)

# A page in Home Assistant, also when pasted as a full address.
_DASHBOARD = re.compile(r"(?:https?://[^/\s]+)?/?([\w-]+(?:/[\w-]+)*)/?(?:[?#]\S*)?")
_ADDRESS = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}")

# Checkboxes shown only with a warning, about the address or the dashboard.
CONF_ADD_ANYWAY = "add_anyway"
CONF_USE_ANYWAY = "use_anyway"


def _pick_or_type(choices: dict[str, str]) -> Any:
    """A list that also takes typed text; only a text field without choices."""
    if not choices:
        return str
    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=value, label=label)
                for value, label in choices.items()
            ],
            custom_value=True,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


def _is_ninja_device(info: BluetoothServiceInfoBleak) -> bool:
    """Return True if the advertisement looks like a genuine Ninja Woodfire."""
    has_service = NINJA_SERVICE_UUID in (info.service_uuids or [])
    has_name = (info.name or "").startswith(BLE_NAME_PREFIX)
    return has_service and has_name


def _looks_like_grill(info: BluetoothServiceInfoBleak) -> bool:
    """Return True for a broadcast of a Ninja grill, by name or company id.

    Wider than _is_ninja_device: one broadcast does not always hold both the
    name and the service UUID.
    """
    return (info.name or "").startswith(BLE_NAME_PREFIX) or COMPANY_ID in (
        info.manufacturer_data or {}
    )


class NinjaWoodfireConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow for Ninja Woodfire."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_address: str | None = None
        self._discovered_name: str | None = None
        self._warned_address: str | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a device discovered via HA Bluetooth."""
        if not _is_ninja_device(discovery_info):
            return self.async_abort(reason="not_ninja_device")

        address = discovery_info.address
        name = discovery_info.name or f"Ninja Woodfire ({address})"

        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()

        self._discovered_address = address
        self._discovered_name = name
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask the user to confirm this is their device."""
        if user_input is not None:
            return self._create_entry(
                address=self._discovered_address,  # type: ignore[arg-type]
                name=self._discovered_name or "Ninja Woodfire",
            )

        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={
                "name": self._discovered_name,
                "address": self._discovered_address,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a grill in range, or type any address."""
        errors: dict[str, str] = {}

        # Monitoring only listens, so adapters that cannot connect count too.
        seen = {
            info.address: info
            for info in async_discovered_service_info(self.hass, connectable=False)
        }
        configured = self._async_current_ids()
        discovered = {
            address: f"{info.name} ({address})"
            for address, info in seen.items()
            if _looks_like_grill(info) and address not in configured
        }

        if user_input is not None:
            # A typed address: write it the way Home Assistant does.
            address = user_input[CONF_ADDRESS].strip().upper().replace("-", ":")
            if not _ADDRESS.fullmatch(address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address, raise_on_progress=False)
                self._abort_if_unique_id_configured()
                if address not in seen:
                    warning = "not_found"
                elif not _looks_like_grill(seen[address]):
                    warning = "not_recognized"
                else:
                    warning = None
                # The checkbox only counts for the address it was shown with.
                confirmed = (
                    user_input.get(CONF_ADD_ANYWAY) and address == self._warned_address
                )
                if warning is None or confirmed:
                    return self._create_entry(
                        address=address, name=user_input[CONF_NAME]
                    )
                errors[CONF_ADDRESS] = warning
                self._warned_address = address
            user_input = {
                key: value
                for key, value in user_input.items()
                if key != CONF_ADD_ANYWAY
            }

        fields: dict[Any, Any] = {vol.Required(CONF_ADDRESS): _pick_or_type(discovered)}
        if errors.get(CONF_ADDRESS) in ("not_found", "not_recognized"):
            fields[vol.Optional(CONF_ADD_ANYWAY, default=False)] = bool
        fields[vol.Optional(CONF_NAME, default="Ninja Woodfire")] = str
        schema = vol.Schema(fields)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    def _create_entry(self, address: str, name: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=name,
            data={
                CONF_ADDRESS: address,
                CONF_NAME: name,
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):  # type: ignore[override]
        return NinjaWoodfireOptionsFlow(config_entry)


class NinjaWoodfireOptionsFlow(OptionsFlow):
    """Handle options: rename the device, link it to a dashboard.

    Device management after initial setup:
    - Rename: change the display name.
    - Dashboard: the page that the device page links to.
    - Remove: handled via HA's standard device removal UI.

    Adding a second device is done by running the integration setup again
    (Add Integration), which creates a new config entry.
    """

    def __init__(self, config_entry) -> None:
        self._config_entry = config_entry
        self._warned_page: str | None = None

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the current settings and save changes."""
        errors: dict[str, str] = {}
        current_name = self._config_entry.options.get(
            CONF_NAME, self._config_entry.data.get(CONF_NAME, "Ninja Woodfire")
        )
        address = self._config_entry.data.get(CONF_ADDRESS, "")
        pages = await async_get_pages(self.hass)

        if user_input is not None:
            new_name = user_input.get(CONF_NAME, current_name).strip() or current_name
            typed = user_input.get(CONF_DASHBOARD, "").strip()
            match = _DASHBOARD.fullmatch(typed)
            page = f"/{match[1]}" if match else ""
            if typed and not page:
                errors[CONF_DASHBOARD] = "invalid_dashboard"
            elif (
                page
                and not pages.exists(page)
                # The checkbox only counts for the page it was shown with.
                and not (user_input.get(CONF_USE_ANYWAY) and page == self._warned_page)
            ):
                errors[CONF_DASHBOARD] = "unknown_dashboard"
                self._warned_page = page
            else:
                self.hass.config_entries.async_update_entry(self._config_entry, title=new_name)
                # Keep the other options (such as the Connect switch).
                return self.async_create_entry(
                    title=new_name,
                    data={
                        **self._config_entry.options,
                        CONF_NAME: new_name,
                        CONF_DASHBOARD: page,
                    },
                )
            user_input = {
                key: value
                for key, value in user_input.items()
                if key != CONF_USE_ANYWAY
            }

        fields: dict[Any, Any] = {
            vol.Optional(CONF_NAME, default=current_name): str,
            # No default: that would make it impossible to clear the field.
            vol.Optional(CONF_DASHBOARD): _pick_or_type(pages.labels),
        }
        if errors.get(CONF_DASHBOARD) == "unknown_dashboard":
            fields[vol.Optional(CONF_USE_ANYWAY, default=False)] = bool
        schema = vol.Schema(fields)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or self._config_entry.options
            ),
            errors=errors,
            description_placeholders={
                "address": address,
                "name": current_name,
            },
        )
