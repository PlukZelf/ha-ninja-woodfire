"""Number entities: cook temperature, cook time and the probe targets.

While the grill cooks they show and change the running cook. While it is idle
they show and change the cook plan used by "Start cook".
"""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .const import GRILL_MODE, PROBE_TARGET_MAX, PROBE_TARGET_MIN
from .entity import NinjaControlEntity
from .gatt_crypto import ProbeCommand


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([
        NinjaCookTemperature(coordinator),
        NinjaCookTime(coordinator),
        NinjaProbeTarget(coordinator, 1),
        NinjaProbeTarget(coordinator, 2),
    ])


class NinjaCookTemperature(NinjaControlEntity, NumberEntity):
    """The grill's target temperature (not the probe target)."""

    _attr_name = "Cook Temperature"
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:thermometer"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cook_temperature")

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


class NinjaProbeTarget(NinjaControlEntity, NumberEntity):
    """Target temperature of probe 1 or 2.

    Shows the manual target or the temperature of the chosen preset. Setting a
    value makes it a manual target. Only available while the probe is plugged in.
    """

    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = PROBE_TARGET_MIN
    _attr_native_max_value = PROBE_TARGET_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:thermometer-probe"

    def __init__(self, coordinator, index: int) -> None:
        super().__init__(coordinator, f"probe{index}_target_temp")
        self._index = index
        self._attr_name = f"Probe {index} Target"

    @property
    def available(self) -> bool:
        state = self.coordinator.data
        return (
            super().available
            and state is not None
            and getattr(state, f"probe{self._index}").plugged_in
        )

    @property
    def native_value(self) -> float | None:
        target = self.control.probe(self._index)
        return target.target_c if target.configured else None

    async def async_set_native_value(self, value: float) -> None:
        await self.control.async_set_probe(self._index, ProbeCommand(target_c=int(value)))
