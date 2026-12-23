"""Switch entities for Ninja Woodfire connection control."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NinjaWoodfireConfigEntry
from .const import CONF_CONNECT_ENABLED, CONF_CONTROL_ENABLED, DOMAIN
from .coordinator import NinjaWoodfireCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NinjaWoodfireCoordinator = entry.runtime_data
    async_add_entities(
        [
            NinjaConnectSwitch(coordinator, entry),
            NinjaControlSwitch(coordinator, entry),
        ]
    )


class NinjaConnectSwitch(
    CoordinatorEntity[NinjaWoodfireCoordinator],
    SwitchEntity,
):
    """Enable or disable connect attempts for this grill."""

    _attr_has_entity_name = True
    _attr_name = "Connect"
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        entry: NinjaWoodfireConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{coordinator.address}_connect_enabled"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.address)},
            "name": coordinator.device_name,
            "manufacturer": "Ninja",
            "model": "Woodfire Pro",
        }

    @property
    def is_on(self) -> bool:
        return self.coordinator.connect_enabled

    async def async_turn_on(self, **kwargs: object) -> None:
        self.coordinator.async_set_connect_enabled(True)
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_CONNECT_ENABLED: True},
        )

    async def async_turn_off(self, **kwargs: object) -> None:
        self.coordinator.async_set_connect_enabled(False)
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_CONNECT_ENABLED: False},
        )


class NinjaControlSwitch(
    CoordinatorEntity[NinjaWoodfireCoordinator],
    SwitchEntity,
):
    """Enable the experimental local-BLE command path (set target temp, etc).

    Defaults OFF. The counter-echo command mechanism is confirmed live (Mac and
    HA/BlueZ, 2026-12-23), but control is still limited (target temperature
    only), so this stays a deliberate opt-in. While off, commands raise
    ControlNotReady. Turning it on lets Home Assistant send real cook commands
    over BLE.
    """

    _attr_has_entity_name = True
    _attr_name = "Local control (experimental)"
    _attr_icon = "mdi:bluetooth-settings"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        entry: NinjaWoodfireConfigEntry,
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{coordinator.address}_control_enabled"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.address)},
            "name": coordinator.device_name,
            "manufacturer": "Ninja",
            "model": "Woodfire Pro",
        }

    @property
    def is_on(self) -> bool:
        return bool(self._entry.options.get(CONF_CONTROL_ENABLED, False))

    async def async_turn_on(self, **kwargs: object) -> None:
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_CONTROL_ENABLED: True},
        )
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: object) -> None:
        self.hass.config_entries.async_update_entry(
            self._entry,
            options={**self._entry.options, CONF_CONTROL_ENABLED: False},
        )
        self.async_write_ha_state()
