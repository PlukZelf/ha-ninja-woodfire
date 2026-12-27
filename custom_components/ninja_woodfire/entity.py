"""Shared bases for the Ninja Woodfire entities."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .control import NinjaWoodfireControl
from .coordinator import NinjaWoodfireCoordinator


class NinjaEntity(CoordinatorEntity[NinjaWoodfireCoordinator]):
    """Entity of one grill; unavailable while no broadcasts come in."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: NinjaWoodfireCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_{key}"
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.address)},
            "name": coordinator.device_name,
            "manufacturer": "Ninja",
            "model": "Woodfire Pro",
        }

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.is_recently_seen


class NinjaControlEntity(NinjaEntity):
    """Entity backed by the grill's live state plus the shared cook plan."""

    @property
    def control(self) -> NinjaWoodfireControl:
        return self.coordinator.control

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.control.async_add_listener(self.async_write_ha_state))
