"""Number entities: target temperature and cook time.

While the grill cooks they show and change the running cook. While it is idle
they show and change the cook plan used by "Start cook".
"""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import GRILL_MODE
from .entity import NinjaControlEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([NinjaTargetTemperature(coordinator), NinjaCookTime(coordinator)])


class NinjaTargetTemperature(NinjaControlEntity, NumberEntity):
    _attr_name = "Target Temperature"
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:thermometer"

    def __init__(self, coordinator) -> None:
        # Same unique_id as earlier versions, so the entity keeps its history.
        super().__init__(coordinator, "set_target_temp")

    @property
    def available(self) -> bool:
        # Grill uses LO/MED/HI (the Grill Level select) instead.
        return super().available and self.control.mode != GRILL_MODE

    @property
    def native_min_value(self) -> float:
        return self.control.limits.temp_min

    @property
    def native_max_value(self) -> float:
        return self.control.limits.temp_max

    @property
    def native_step(self) -> float:
        return self.control.limits.temp_step

    @property
    def native_value(self) -> float | None:
        if self.control.is_cooking:
            return self.coordinator.data.oven_desired_temp_c or None
        return self.control.plan.temp_c

    async def async_set_native_value(self, value: float) -> None:
        await self.control.async_set_temperature(int(value))


class NinjaCookTime(NinjaControlEntity, NumberEntity):
    _attr_name = "Cook Time"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cook_time")

    @property
    def native_min_value(self) -> float:
        return self.control.limits.minutes_min

    @property
    def native_max_value(self) -> float:
        return self.control.limits.minutes_max

    @property
    def native_value(self) -> float | None:
        if self.control.is_cooking:
            seconds = self.coordinator.data.oven_time_set_s
            return round(seconds / 60) if seconds else None
        return self.control.plan.minutes

    async def async_set_native_value(self, value: float) -> None:
        await self.control.async_set_duration(int(value))
