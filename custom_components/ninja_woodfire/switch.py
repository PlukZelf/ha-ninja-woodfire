"""Switch entities: woodfire, and the connection-tracking toggle."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import NinjaWoodfireConfigEntry
from .const import CONF_CONNECT_ENABLED, DOMAIN
from .coordinator import NinjaWoodfireCoordinator
from .entity import NinjaControlEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NinjaWoodfireCoordinator = entry.runtime_data
    async_add_entities(
        [
            NinjaConnectSwitch(coordinator, entry),
            NinjaWoodfireSwitch(coordinator),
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
    _attr_entity_category = EntityCategory.CONFIG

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


class NinjaWoodfireSwitch(NinjaControlEntity, SwitchEntity):
    """Woodfire (smoke flavour) for the running cook, or for the cook plan.

    The grill does not report this flag in its broadcasts, so during a cook
    started on the grill itself the state is unknown until Home Assistant sends
    a command.
    """

    _attr_name = "Woodfire"
    _attr_icon = "mdi:fire"

    def __init__(self, coordinator: NinjaWoodfireCoordinator) -> None:
        super().__init__(coordinator, "woodfire")

    @property
    def available(self) -> bool:
        # During a cook started on the grill itself the woodfire setting is
        # unknown (not in the broadcast) and cannot be changed (the grill
        # refuses it). An unknown switch renders as two lightning buttons in
        # Home Assistant, so show it as unavailable instead.
        return super().available and self.control.woodfire is not None

    @property
    def is_on(self) -> bool | None:
        return self.control.woodfire

    async def async_turn_on(self, **kwargs: object) -> None:
        await self.control.async_set_woodfire(True)

    async def async_turn_off(self, **kwargs: object) -> None:
        await self.control.async_set_woodfire(False)
