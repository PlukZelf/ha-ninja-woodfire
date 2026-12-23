"""Shared base for the Ninja Woodfire control entities."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .control import NinjaWoodfireControl
from .coordinator import NinjaWoodfireCoordinator


class NinjaControlEntity(CoordinatorEntity[NinjaWoodfireCoordinator]):
    """Entity backed by the grill's live state plus the shared cook plan."""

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
    def control(self) -> NinjaWoodfireControl:
        return self.coordinator.control

    @property
    def available(self) -> bool:
        return super().available and self.control.available

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.control.async_add_listener(self.async_write_ha_state))
