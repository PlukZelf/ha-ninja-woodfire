"""Ninja Woodfire Home Assistant integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ADDRESS,
    CONF_CONNECT_ENABLED,
    CONF_DASHBOARD,
    COOK_MODE_SLUGS,
    DOMAIN,
    MODE_LIMITS,
)
from .frontend import async_setup_frontend

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.BUTTON,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_START_COOK = "start_cook"
START_COOK_SCHEMA = vol.Schema(
    {
        vol.Optional("device_id"): cv.string,
        vol.Required("mode"): vol.In(list(COOK_MODE_SLUGS)),
        # Checked against the limits of the chosen mode when the cook starts.
        vol.Required("temperature"): vol.All(vol.Coerce(int), vol.Range(min=40, max=265)),
        vol.Required("duration"): vol.All(vol.Coerce(int), vol.Range(min=1, max=720)),
        # Default: off, except Smoke (always on).
        vol.Optional("woodfire"): cv.boolean,
    }
)

# unique_id suffixes of entities removed in this version.
_REMOVED_ENTITY_KEYS = (
    # sensors whose data the broadcast does not carry, or duplicates of controls
    "cook_mode",
    "oven_target_temp",
    "time_set",
    "cook_progress",
    "error_code",
    # binary sensors that were always off
    "wood_fire",
    "cooking",
    "preheating",
    # the former "Local control (experimental)" switch
    "control_enabled",
    # renamed in 0.7.0: Target Temperature is now Cook Temperature, and the
    # probe target sensors are now settable numbers plus preset selects
    "set_target_temp",
    "probe1_target",
    "probe2_target",
)

if TYPE_CHECKING:
    from .coordinator import NinjaWoodfireCoordinator

NinjaWoodfireConfigEntry = ConfigEntry["NinjaWoodfireCoordinator"]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def _start_cook(call: ServiceCall) -> None:
        coordinator = _coordinator_for_call(hass, call)
        mode = COOK_MODE_SLUGS[call.data["mode"]]
        await coordinator.control.async_start_cook(
            mode=mode,
            temp_c=call.data["temperature"],
            minutes=call.data["duration"],
            woodfire=call.data.get("woodfire", MODE_LIMITS[mode].woodfire_always),
        )

    hass.services.async_register(DOMAIN, SERVICE_START_COOK, _start_cook, START_COOK_SCHEMA)
    await async_setup_frontend(hass)
    return True


def _coordinator_for_call(hass: HomeAssistant, call: ServiceCall) -> NinjaWoodfireCoordinator:
    entries = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED
    ]
    if device_id := call.data.get("device_id"):
        device = dr.async_get(hass).async_get(device_id)
        entries = [e for e in entries if device and e.entry_id in device.config_entries]
        if not entries:
            raise ServiceValidationError("That device is not a loaded Ninja Woodfire grill.")
    elif len(entries) != 1:
        raise ServiceValidationError(
            "Choose a grill (device_id): none or more than one is set up."
        )
    return entries[0].runtime_data


async def async_setup_entry(hass: HomeAssistant, entry: NinjaWoodfireConfigEntry) -> bool:
    from .control import NinjaWoodfireControl
    from .coordinator import NinjaWoodfireCoordinator

    address: str = entry.data[CONF_ADDRESS]
    name: str = entry.options.get(CONF_NAME, entry.data.get(CONF_NAME, "Ninja Woodfire"))
    connect_enabled: bool = entry.options.get(CONF_CONNECT_ENABLED, True)

    coordinator = NinjaWoodfireCoordinator(
        hass,
        address=address,
        name=name,
        connect_enabled=connect_enabled,
    )
    coordinator.control = NinjaWoodfireControl(hass, coordinator)
    entry.runtime_data = coordinator

    _remove_obsolete_entities(hass, entry, address)

    await coordinator.async_start()
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _link_dashboard(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: NinjaWoodfireConfigEntry) -> None:
    """Reload after a rename; the Connect switch also stores an option but needs no reload."""
    new_name = entry.options.get(CONF_NAME, entry.data.get(CONF_NAME, "Ninja Woodfire"))
    if new_name != entry.runtime_data.device_name:
        await hass.config_entries.async_reload(entry.entry_id)
    else:
        _link_dashboard(hass, entry)


def _link_dashboard(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Link the device page to the dashboard from the options, if any."""
    registry = dr.async_get(hass)
    path: str = entry.options.get(CONF_DASHBOARD, "")
    if device := registry.async_get_device(identifiers={(DOMAIN, entry.data[CONF_ADDRESS])}):
        registry.async_update_device(
            device.id, configuration_url=f"homeassistant:/{path}" if path else None
        )


def _remove_obsolete_entities(hass: HomeAssistant, entry: ConfigEntry, address: str) -> None:
    registry = er.async_get(hass)
    obsolete = {f"{address}_{key}" for key in _REMOVED_ENTITY_KEYS}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id in obsolete:
            _LOGGER.debug("Removing obsolete entity %s", entity.entity_id)
            registry.async_remove(entity.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: NinjaWoodfireConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
