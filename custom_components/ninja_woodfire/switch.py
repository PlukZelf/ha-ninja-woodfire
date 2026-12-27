"""Switch entities: woodfire, and the connection-tracking toggle."""

from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import CONF_CONNECT_ENABLED
from .coordinator import NinjaWoodfireCoordinator
from .entity import NinjaControlEntity, NinjaEntity


# The grill takes one command at a time.
PARALLEL_UPDATES = 1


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


class NinjaConnectSwitch(NinjaEntity, SwitchEntity):
    """Enable or disable connect attempts for this grill."""

    _attr_name = "Connect"
    _attr_icon = "mdi:bluetooth-connect"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        entry: NinjaWoodfireConfigEntry,
    ) -> None:
        super().__init__(coordinator, "connect_enabled")
        self._entry = entry

    @property
    def available(self) -> bool:
        # Also usable without a grill in range: it starts and stops listening.
        return True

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
    """Woodfire (smoke flavour) of the running cook, or of the cook plan.

    During a cook it shows what the grill reports; it can only be changed
    before a cook starts. Smoke always uses woodfire.
    """

    _attr_name = "Woodfire"
    _attr_icon = "mdi:fire"

    def __init__(self, coordinator: NinjaWoodfireCoordinator) -> None:
        super().__init__(coordinator, "woodfire")

    @property
    def is_on(self) -> bool:
        return self.control.woodfire

    async def async_turn_on(self, **kwargs: object) -> None:
        await self.control.async_set_woodfire(True)

    async def async_turn_off(self, **kwargs: object) -> None:
        await self.control.async_set_woodfire(False)
