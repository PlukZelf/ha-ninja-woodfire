"""Sensor entities for Ninja Woodfire."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import NinjaWoodfireConfigEntry
from .coordinator import NinjaWoodfireCoordinator
from .entity import NinjaEntity
from .protocol import NinjaState



STATE_OPTIONS = ["Off", "Idle", "Igniting", "Preheating", "Add food", "Cooking", "Turn food", "Resting", "Done", "Lid or grill", "Close lid"]

# Read only; the coordinator receives the data.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class NinjaSensorDescription(SensorEntityDescription):
    value_fn: Callable[[NinjaState], float | int | str | None]


SENSOR_DESCRIPTIONS: tuple[NinjaSensorDescription, ...] = (
    NinjaSensorDescription(
        key="state",
        name="State",
        device_class=SensorDeviceClass.ENUM,
        options=STATE_OPTIONS,
        value_fn=lambda s: s.state if s.state in STATE_OPTIONS else None,
        icon="mdi:grill",
    ),
    NinjaSensorDescription(
        key="preheat_progress",
        name="Preheat Progress",
        # Igniting the woodfire and preheating: the 8 dots on the display.
        native_unit_of_measurement=PERCENTAGE,
        icon="mdi:progress-clock",
        value_fn=lambda s: s.progress,
    ),
    NinjaSensorDescription(
        key="oven_current_temp",
        name="Grill Temperature",
        # The grill reports its measured temperature in °F (its targets are °C);
        # Home Assistant converts it to the user's unit.
        native_unit_of_measurement=UnitOfTemperature.FAHRENHEIT,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.oven_current_temp_c or None,
    ),
    NinjaSensorDescription(
        key="time_left",
        name="Time Remaining",
        # The grill reports seconds; shown in whole minutes by default (the
        # user can pick another unit in the entity settings).
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        device_class=SensorDeviceClass.DURATION,
        value_fn=lambda s: s.oven_time_left_s if s.cook_mode_index and not s.probe_cook else None,
    ),
    NinjaSensorDescription(
        key="probe1_temp",
        name="Probe 1 Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.probe1.current_temp_c if s.probe1.plugged_in else None,
    ),
    NinjaSensorDescription(
        key="probe2_temp",
        name="Probe 2 Temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.probe2.current_temp_c if s.probe2.plugged_in else None,
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: NinjaWoodfireConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: NinjaWoodfireCoordinator = entry.runtime_data
    async_add_entities(
        NinjaWoodfireSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
    )


class NinjaWoodfireSensor(NinjaEntity, SensorEntity):
    entity_description: NinjaSensorDescription

    def __init__(
        self,
        coordinator: NinjaWoodfireCoordinator,
        description: NinjaSensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        # State says "Off" when the grill is gone, so it is always readable.
        return self.entity_description.key == "state" or super().available

    @property
    def native_value(self) -> float | int | str | None:
        if self.entity_description.key == "state" and not self.coordinator.is_recently_seen:
            return "Off"
        return self.entity_description.value_fn(self.coordinator.data)
