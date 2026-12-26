"""Local BLE control for the Ninja Woodfire (start, stop, adjust a cook).

Every action is the same over-the-air message: one cook command carrying mode,
target temperature, duration and the woodfire flag. What differs is when it is
sent:

* **While the grill is cooking**, changing mode, temperature, duration or
  woodfire is sent straight away. The other settings are taken from the live
  state, so only the changed setting moves.
* **While the grill is idle**, those changes only update a *cook plan* kept
  here. Nothing is sent until "Start cook" (or the ``start_cook`` action), so
  touching a slider can never light the grill by accident.
* **Stop** sends the command the official app uses to end a cook
  (mode 1, temperature 0, duration 0).

Temperatures and times are checked against the limits of the grill's own panel
for the mode (``const.MODE_LIMITS``). When the mode changes, the temperature
and time are moved into the new mode's range.

A command cycle: connect -> enable notify/indicate -> the grill broadcasts a
message whose header carries a fresh per-connection counter -> write1 (auth)
-> write2 (cook command echoing that counter) -> disconnect. All key material
is derived from the device MAC (``gatt_crypto``).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from . import gatt_crypto
from .gatt_crypto import NO_PROBE, ProbeCommand
from .const import (
    CONTROL_CONNECT_TIMEOUT,
    CONTROL_COUNTER_TIMEOUT,
    COOK_MODES,
    DEFAULT_PLAN_MINUTES,
    DEFAULT_PLAN_MODE,
    DEFAULT_PLAN_TEMP_C,
    GATT_INDICATE_UUID,
    GATT_NOTIFY_UUID,
    GATT_WRITE_UUID,
    GRILL_LEVELS,
    GRILL_MODE,
    MODE_LIMITS,
    PROBE_PRESETS,
    PROBE_TARGET_MAX,
    PROBE_TARGET_MIN,
    STOP_MODE,
    ModeLimits,
)

if TYPE_CHECKING:
    from .coordinator import NinjaWoodfireCoordinator

_LOGGER = logging.getLogger(__name__)


class ControlNotReady(HomeAssistantError):
    """Raised when a command cannot be sent (idle, out of range, BLE error)."""


# States in which a cook is running (the grill accepts adjustments).
COOKING_STATES = ("Igniting", "Preheating", "Add food", "Cooking", "Turn food", "Resting", "Close lid")


@dataclass
class CookPlan:
    """Settings used by the next "Start cook" while the grill is idle."""

    mode: int = DEFAULT_PLAN_MODE
    temp_c: int = DEFAULT_PLAN_TEMP_C
    minutes: int = DEFAULT_PLAN_MINUTES
    woodfire: bool = False
    probes: list[ProbeCommand] = field(default_factory=lambda: [NO_PROBE, NO_PROBE])


class NinjaWoodfireControl:
    """Owns the cook plan and the transient GATT command connection."""

    def __init__(
        self, hass: HomeAssistant, coordinator: NinjaWoodfireCoordinator
    ) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._address = coordinator.address
        self._lock = asyncio.Lock()
        self.plan = CookPlan()
        self._woodfire_before_smoke = False
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------------ state

    @property
    def available(self) -> bool:
        """The grill is on and in range (recent broadcasts)."""
        return self._coordinator.is_recently_seen

    @property
    def is_cooking(self) -> bool:
        state = self._coordinator.data
        return bool(
            state is not None
            and state.cook_mode_index in MODE_LIMITS
            and state.state in COOKING_STATES
        )

    @property
    def mode(self) -> int:
        """Mode shown by the controls: the running cook's, else the plan's."""
        if self.is_cooking:
            return self._coordinator.data.cook_mode_index
        return self.plan.mode

    @property
    def limits(self) -> ModeLimits:
        return MODE_LIMITS[self.mode]

    @property
    def woodfire(self) -> bool:
        """Woodfire of the running cook (from the broadcast), else the plan's."""
        if self.is_cooking:
            return self._coordinator.data.woodfire
        return self.plan.woodfire

    def probe(self, index: int) -> ProbeCommand:
        """Target of probe 1 or 2: the running cook's, else the plan's."""
        if self.is_cooking:
            return self._live_probes()[index - 1]
        return self.plan.probes[index - 1]

    def _live_probes(self) -> tuple[ProbeCommand, ProbeCommand]:
        """Probe targets of the running cook, so a re-send keeps them."""
        state = self._coordinator.data
        result = []
        for probe in (state.probe1, state.probe2):
            if not probe.active:
                result.append(NO_PROBE)
            elif probe.preset_food:
                result.append(ProbeCommand(
                    target_c=probe.desired_temp_c or 0, preset=True,
                    food=probe.preset_food, doneness=probe.preset_doneness,
                ))
            else:
                result.append(ProbeCommand(target_c=probe.desired_temp_c or 0))
        return result[0], result[1]

    @staticmethod
    def _check(mode: int, temp_c: int | None, minutes: int | None) -> None:
        """Refuse values the grill's panel does not allow in this mode."""
        limits = MODE_LIMITS[mode]
        name = COOK_MODES[mode]
        if temp_c is not None and not limits.temp_allowed(temp_c):
            if limits.levels:
                allowed = ", ".join(f"{k} {v} °C" for k, v in limits.levels.items())
            else:
                allowed = (
                    f"{limits.temp_min}–{limits.temp_max} °C in steps of "
                    f"{limits.temp_step}"
                )
            raise ControlNotReady(f"{name} allows {allowed}, not {temp_c} °C.")
        if minutes is not None and limits.fit_minutes(minutes) != minutes:
            raise ControlNotReady(
                f"{name} allows {limits.minutes_min}–{limits.minutes_max} minutes, "
                f"not {minutes}."
            )

    @callback
    def async_add_listener(self, update: Callable[[], None]) -> Callable[[], None]:
        """Get notified when the plan changes (entities refresh their state)."""
        self._listeners.append(update)
        return lambda: self._listeners.remove(update)

    @callback
    def _notify(self) -> None:
        for update in list(self._listeners):
            update()

    # ------------------------------------------------------------- adjusting

    async def async_set_mode(self, mode: int) -> None:
        if mode not in MODE_LIMITS:
            raise ControlNotReady(f"Unknown cook mode {mode}.")
        limits = MODE_LIMITS[mode]
        if self.is_cooking:
            state = self._coordinator.data
            seconds = self._remaining_seconds()
            minutes = limits.fit_minutes(max(1, round(seconds / 60)))
            await self._send(
                mode=mode,
                temp_c=limits.fit_temp(state.oven_desired_temp_c),
                seconds=min(seconds, minutes * 60) if seconds else minutes * 60,
                woodfire=limits.woodfire_always or state.woodfire,
                probes=self._live_probes(),
            )
        else:
            was_always = self.limits.woodfire_always
            self.plan.mode = mode
            self.plan.temp_c = limits.fit_temp(self.plan.temp_c)
            self.plan.minutes = limits.fit_minutes(self.plan.minutes)
            if limits.woodfire_always:
                if not was_always:
                    self._woodfire_before_smoke = self.plan.woodfire
                self.plan.woodfire = True
            elif was_always:
                # Leaving Smoke, which forced woodfire on: back to the user's choice.
                self.plan.woodfire = self._woodfire_before_smoke
            self._notify()

    async def async_set_temperature(self, celsius: int) -> None:
        celsius = int(celsius)
        self._check(self.mode, celsius, None)
        if self.is_cooking:
            await self._send_adjusted(temp_c=celsius)
        else:
            self.plan.temp_c = celsius
            self._notify()

    async def async_set_grill_level(self, level: str) -> None:
        if self.mode != GRILL_MODE:
            raise ControlNotReady("The grill level only applies to the Grill mode.")
        await self.async_set_temperature(GRILL_LEVELS[level])

    async def async_set_duration(self, minutes: int) -> None:
        minutes = int(minutes)
        self._check(self.mode, None, minutes)
        if self.is_cooking:
            await self._send_adjusted(seconds=minutes * 60)
        else:
            self.plan.minutes = minutes
            self._notify()

    async def async_set_woodfire(self, enabled: bool) -> None:
        if self.is_cooking:
            # The grill itself refuses a woodfire change during a cook (error
            # beep on the button), so HA does not try either.
            raise ControlNotReady(
                "Woodfire can only be chosen before a cook starts. Stop the cook "
                "and start a new one to change it."
            )
        if not enabled and self.limits.woodfire_always:
            raise ControlNotReady("Smoke always uses woodfire.")
        self.plan.woodfire = enabled
        self._notify()

    async def async_set_probe(self, index: int, target: ProbeCommand) -> None:
        """Set the target of probe 1 or 2 (NO_PROBE clears it)."""
        if index not in (1, 2):
            raise ControlNotReady(f"Unknown probe {index}.")
        if target.preset:
            food = PROBE_PRESETS.get(target.food)
            if food is None or not 0 <= target.doneness < len(food[1]):
                raise ControlNotReady("Unknown probe preset.")
            target = ProbeCommand(
                target_c=food[1][target.doneness][1], preset=True,
                food=target.food, doneness=target.doneness,
            )
        elif target.configured and not PROBE_TARGET_MIN <= target.target_c <= PROBE_TARGET_MAX:
            raise ControlNotReady(
                f"A manual probe target must be {PROBE_TARGET_MIN}–{PROBE_TARGET_MAX} °C, "
                f"not {target.target_c} °C."
            )
        if self.is_cooking:
            probe = getattr(self._coordinator.data, f"probe{index}")
            if target.configured and not probe.plugged_in:
                raise ControlNotReady(f"Probe {index} is not plugged in.")
            probes = list(self._live_probes())
            probes[index - 1] = target
            await self._send_adjusted(probes=(probes[0], probes[1]))
        else:
            self.plan.probes[index - 1] = target
            self._notify()

    def _remaining_seconds(self) -> int:
        """Time to send along with a change (0 if the grill reports none)."""
        state = self._coordinator.data
        if state.probe_cook:
            return state.oven_time_left_s  # the set time is a progress in %
        return state.oven_time_left_s or state.oven_time_set_s

    async def _send_adjusted(
        self,
        *,
        temp_c: int | None = None,
        seconds: int | None = None,
        probes: tuple[ProbeCommand, ProbeCommand] | None = None,
        skip_preheat: bool = False,
    ) -> None:
        """Re-send the running cook with one setting changed."""
        state = self._coordinator.data
        assert state is not None
        if seconds is None:
            # The grill takes the seconds as a new timer, so send what is left;
            # sending the set time would restart the countdown.
            seconds = self._remaining_seconds() or self.plan.minutes * 60
        await self._send(
            mode=state.cook_mode_index,
            temp_c=temp_c if temp_c is not None else state.oven_desired_temp_c,
            seconds=seconds,
            woodfire=state.woodfire,
            probes=probes if probes is not None else self._live_probes(),
            skip_preheat=skip_preheat,
        )

    @property
    def is_preheating(self) -> bool:
        state = self._coordinator.data
        return state is not None and state.state == "Preheating"

    async def async_skip_preheat(self) -> None:
        """End the preheat now: the grill goes to "add food" (like the app)."""
        if not self.is_preheating:
            raise ControlNotReady("Preheat can only be skipped while the grill is preheating.")
        await self._send_adjusted(skip_preheat=True)

    # --------------------------------------------------------- start / stop

    async def async_start_cook(
        self,
        *,
        mode: int | None = None,
        temp_c: int | None = None,
        minutes: int | None = None,
        woodfire: bool | None = None,
    ) -> None:
        """Start a cook. Missing values come from the cook plan."""
        if self.is_off:
            raise ControlNotReady("The grill is off. Press Power On first.")
        if self.is_cooking:
            raise ControlNotReady(
                "The grill is already cooking. Change mode, temperature or time "
                "directly, or stop the cook first."
            )
        new_mode = self.plan.mode if mode is None else mode
        if new_mode not in MODE_LIMITS:
            raise ControlNotReady(f"Unknown cook mode {new_mode}.")
        limits = MODE_LIMITS[new_mode]
        if mode is not None and mode != self.plan.mode:
            # Carry the plan's values into the new mode's range, as when the
            # mode is changed on the Cook Mode select.
            await self.async_set_mode(mode)
        new_temp = self.plan.temp_c if temp_c is None else int(temp_c)
        new_minutes = self.plan.minutes if minutes is None else int(minutes)
        self._check(new_mode, new_temp, new_minutes)
        if woodfire is False and limits.woodfire_always:
            raise ControlNotReady("Smoke always uses woodfire.")
        self.plan.temp_c = new_temp
        self.plan.minutes = new_minutes
        if woodfire is not None:
            self.plan.woodfire = woodfire
        if limits.woodfire_always:
            self.plan.woodfire = True
        self._notify()
        await self._send(
            mode=self.plan.mode,
            temp_c=self.plan.temp_c,
            seconds=self.plan.minutes * 60,
            woodfire=self.plan.woodfire,
            probes=self._plan_probes_for_start(),
        )

    def _plan_probes_for_start(self) -> tuple[ProbeCommand, ProbeCommand]:
        """The plan's probe targets, only for probes that are plugged in."""
        state = self._coordinator.data
        plugged = (
            state is not None and state.probe1.plugged_in,
            state is not None and state.probe2.plugged_in,
        )
        p1, p2 = (
            target if is_in else NO_PROBE
            for target, is_in in zip(self.plan.probes, plugged)
        )
        return p1, p2

    @property
    def is_off(self) -> bool:
        """Switched off but plugged in: it still broadcasts and takes commands."""
        state = self._coordinator.data
        return state is not None and state.state == "Off"

    async def async_stop_cook(self) -> None:
        if not self.is_cooking:
            raise ControlNotReady("The grill is not cooking.")
        await self._send(mode=STOP_MODE, temp_c=0, seconds=0, woodfire=False)

    async def async_power_on(self) -> None:
        """Switch the grill on from standby.

        The stop command wakes it without starting anything (live confirmed
        24-12-2026): the display turns on and the grill is idle.
        """
        if not self.is_off:
            raise ControlNotReady("The grill is already on.")
        await self._send(mode=STOP_MODE, temp_c=0, seconds=0, woodfire=False)

    # ------------------------------------------------------------ transport

    async def _send(
        self,
        *,
        mode: int,
        temp_c: int,
        seconds: int,
        woodfire: bool,
        probes: tuple[ProbeCommand, ProbeCommand] = (NO_PROBE, NO_PROBE),
        skip_preheat: bool = False,
    ) -> None:
        try:
            mac = gatt_crypto.mac_bytes_from_address(self._address)
        except ValueError as err:
            raise ControlNotReady(
                f"Cannot derive the device key: {self._address} is not a MAC "
                "address."
            ) from err

        # One transient connection at a time: concurrent cycles would race on
        # the grill's challenge counter.
        async with self._lock:
            try:
                async with asyncio.timeout(CONTROL_CONNECT_TIMEOUT):
                    await self._run_command_cycle(mac, mode, temp_c, seconds, woodfire, probes, skip_preheat)
            except ControlNotReady:
                raise
            except (TimeoutError, asyncio.TimeoutError) as err:
                raise ControlNotReady(
                    "Timed out talking to the grill over Bluetooth. It may be out "
                    "of range, or the Ninja app may be connected to it."
                ) from err
            except Exception as err:  # noqa: BLE001 — surface any BLE stack error cleanly
                raise ControlNotReady(f"Bluetooth command failed: {err}") from err

        self._notify()

    async def _run_command_cycle(
        self,
        mac: bytes,
        mode: int,
        temp_c: int,
        seconds: int,
        woodfire: bool,
        probes: tuple[ProbeCommand, ProbeCommand] = (NO_PROBE, NO_PROBE),
        skip_preheat: bool = False,
    ) -> None:
        # Imported here so the module loads without the Bluetooth stack (tests).
        from bleak_retry_connector import (
            BleakClientWithServiceCache,
            establish_connection,
        )
        from homeassistant.components import bluetooth

        device = bluetooth.async_ble_device_from_address(
            self._hass, self._address, connectable=True
        )
        if device is None:
            raise ControlNotReady(
                "No Bluetooth adapter that can make connections is in range of "
                "the grill."
            )

        counter_event = asyncio.Event()
        counter_box: dict[str, bytes] = {}

        def _on_notify(_char, data: bytearray) -> None:
            header = gatt_crypto.decode_broadcast(bytes(data), mac)
            if header is not None:
                counter_box["counter"] = header["counter"]
                counter_event.set()

        _LOGGER.debug("Connecting to %s for a cook command", self._address)
        client = await establish_connection(
            BleakClientWithServiceCache, device, self._address
        )
        try:
            await client.start_notify(GATT_INDICATE_UUID, _on_notify)
            try:
                await client.start_notify(GATT_NOTIFY_UUID, _on_notify)
            except Exception as err:  # noqa: BLE001 — notify is optional
                _LOGGER.debug("Notify on b003 unavailable (%s); continuing", err)

            await client.write_gatt_char(
                GATT_WRITE_UUID, gatt_crypto.build_auth_write(mac), response=True
            )

            try:
                async with asyncio.timeout(CONTROL_COUNTER_TIMEOUT):
                    await counter_event.wait()
            except (TimeoutError, asyncio.TimeoutError) as err:
                raise ControlNotReady(
                    "The grill did not answer the connection with its challenge, "
                    "so the command could not be sent."
                ) from err

            counter = counter_box["counter"]
            await asyncio.sleep(0.2)  # spacing like the official app

            write2 = gatt_crypto.build_cook_command(
                mac, counter, mode=mode, temp_c=temp_c, seconds=seconds,
                woodfire=woodfire, probes=probes, skip_preheat=skip_preheat,
            )
            _LOGGER.debug(
                "Sending cook command mode=%s temp=%s secs=%s woodfire=%s probes=%s skip_preheat=%s",
                mode, temp_c, seconds, woodfire, probes, skip_preheat,
            )
            await client.write_gatt_char(GATT_WRITE_UUID, write2, response=True)
            await asyncio.sleep(0.5)  # let the grill apply before disconnecting
        finally:
            try:
                await client.disconnect()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Disconnect error (ignored): %s", err)

