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

A command cycle: connect -> enable notify/indicate -> the grill broadcasts a
message whose header carries a fresh per-connection counter -> write1 (auth)
-> write2 (cook command echoing that counter) -> disconnect. All key material
is derived from the device MAC (``gatt_crypto``).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from . import gatt_crypto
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
    STOP_MODE,
)

if TYPE_CHECKING:
    from .coordinator import NinjaWoodfireCoordinator

_LOGGER = logging.getLogger(__name__)


class ControlNotReady(HomeAssistantError):
    """Raised when a command cannot be sent (idle, out of range, BLE error)."""


# UI bounds for the number entities. The grill applies its own per-mode limits.
TEMP_MIN_C = 40
TEMP_MAX_C = 260
TEMP_STEP_C = 5
DURATION_MIN_MIN = 1
DURATION_MAX_MIN = 1440

_WOODFIRE_MEMORY_GRACE_S = 60.0


@dataclass
class CookPlan:
    """Settings used by the next "Start cook" while the grill is idle."""

    mode: int = DEFAULT_PLAN_MODE
    temp_c: int = DEFAULT_PLAN_TEMP_C
    minutes: int = DEFAULT_PLAN_MINUTES
    woodfire: bool = False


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
        # The grill does not report the woodfire flag in its broadcasts, so
        # remember what Home Assistant last sent for the running cook.
        self._sent_woodfire: bool | None = None
        self._sent_at = 0.0
        self._listeners: list[Callable[[], None]] = []

    # ------------------------------------------------------------------ state

    @property
    def available(self) -> bool:
        """The grill is on and in range (recent broadcasts)."""
        return self._coordinator.is_recently_seen

    @property
    def is_cooking(self) -> bool:
        state = self._coordinator.data
        return bool(state is not None and state.cook_mode_index != 0)

    def _remembered_woodfire(self) -> bool | None:
        """Woodfire last sent for the running cook; None if unknown.

        Forgotten once the grill has been idle for a while, so a later cook
        started on the grill itself does not inherit it. The grace period
        covers the few seconds before the broadcast shows a just-started cook.
        """
        if (
            self._sent_woodfire is not None
            and not self.is_cooking
            and time.monotonic() - self._sent_at > _WOODFIRE_MEMORY_GRACE_S
        ):
            self._sent_woodfire = None
        return self._sent_woodfire

    @property
    def woodfire(self) -> bool | None:
        """Woodfire for display: last sent value while cooking, else the plan."""
        if self.is_cooking:
            return self._remembered_woodfire()
        return self.plan.woodfire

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
        if mode not in COOK_MODES:
            raise ControlNotReady(f"Unknown cook mode {mode}.")
        if self.is_cooking:
            await self._send_adjusted(mode=mode)
        else:
            self.plan.mode = mode
            self._notify()

    async def async_set_temperature(self, celsius: int) -> None:
        if self.is_cooking:
            await self._send_adjusted(temp_c=int(celsius))
        else:
            self.plan.temp_c = int(celsius)
            self._notify()

    async def async_set_duration(self, minutes: int) -> None:
        if self.is_cooking:
            await self._send_adjusted(seconds=int(minutes) * 60)
        else:
            self.plan.minutes = int(minutes)
            self._notify()

    async def async_set_woodfire(self, enabled: bool) -> None:
        if self.is_cooking:
            # The grill itself refuses a woodfire change during a cook (error
            # beep on the button), so HA does not try either.
            raise ControlNotReady(
                "Woodfire can only be chosen before a cook starts. Stop the cook "
                "and start a new one to change it."
            )
        else:
            self.plan.woodfire = enabled
            self._notify()

    async def _send_adjusted(
        self,
        *,
        mode: int | None = None,
        temp_c: int | None = None,
        seconds: int | None = None,
        woodfire: bool | None = None,
    ) -> None:
        """Re-send the running cook with one setting changed."""
        state = self._coordinator.data
        assert state is not None
        if seconds is None:
            # The grill takes the seconds as a new timer, so send what is left;
            # sending the set time would restart the countdown.
            seconds = state.oven_time_left_s or state.oven_time_set_s or self.plan.minutes * 60
        if woodfire is None:
            woodfire = bool(self._remembered_woodfire())
        await self._send(
            mode=mode if mode is not None else state.cook_mode_index,
            temp_c=temp_c if temp_c is not None else state.oven_desired_temp_c,
            seconds=seconds,
            woodfire=woodfire,
        )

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
        if self.is_cooking:
            raise ControlNotReady(
                "The grill is already cooking. Change mode, temperature or time "
                "directly, or stop the cook first."
            )
        if mode is not None:
            self.plan.mode = mode
        if temp_c is not None:
            self.plan.temp_c = int(temp_c)
        if minutes is not None:
            self.plan.minutes = int(minutes)
        if woodfire is not None:
            self.plan.woodfire = woodfire
        if self.plan.mode not in COOK_MODES:
            raise ControlNotReady(f"Unknown cook mode {self.plan.mode}.")
        self._notify()
        await self._send(
            mode=self.plan.mode,
            temp_c=self.plan.temp_c,
            seconds=self.plan.minutes * 60,
            woodfire=self.plan.woodfire,
        )

    async def async_stop_cook(self) -> None:
        if not self.is_cooking:
            raise ControlNotReady("The grill is not cooking.")
        await self._send(mode=STOP_MODE, temp_c=0, seconds=0, woodfire=False, stop=True)

    # ------------------------------------------------------------ transport

    async def _send(
        self, *, mode: int, temp_c: int, seconds: int, woodfire: bool, stop: bool = False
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
                    await self._run_command_cycle(mac, mode, temp_c, seconds, woodfire)
            except ControlNotReady:
                raise
            except (TimeoutError, asyncio.TimeoutError) as err:
                raise ControlNotReady(
                    "Timed out talking to the grill over Bluetooth. It may be out "
                    "of range, or the Ninja app may be connected to it."
                ) from err
            except Exception as err:  # noqa: BLE001 — surface any BLE stack error cleanly
                raise ControlNotReady(f"Bluetooth command failed: {err}") from err

        # The stop command reuses mode 1 (Grill), so tell it apart explicitly.
        self._sent_woodfire = None if stop else woodfire
        self._sent_at = time.monotonic()
        self._notify()

    async def _run_command_cycle(
        self, mac: bytes, mode: int, temp_c: int, seconds: int, woodfire: bool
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
                mac, counter, mode=mode, temp_c=temp_c, seconds=seconds, woodfire=woodfire
            )
            _LOGGER.debug(
                "Sending cook command mode=%s temp=%s secs=%s woodfire=%s",
                mode, temp_c, seconds, woodfire,
            )
            await client.write_gatt_char(GATT_WRITE_UUID, write2, response=True)
            await asyncio.sleep(0.5)  # let the grill apply before disconnecting
        finally:
            try:
                await client.disconnect()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Disconnect error (ignored): %s", err)
