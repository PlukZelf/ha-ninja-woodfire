"""GATT command/control path for the Ninja Woodfire integration.

This is the WRITE side (setting target temperature; later cook mode / timer). It
is deliberately separate from the passive read-only coordinator so monitoring is
never affected by control code.

How a command works (the counter-echo mechanism, see docs/crypto-status.md
"23 dec 2026: DOORBRAAK"):

    connect -> enable notify/indicate -> the grill broadcasts a message whose
    17-byte header carries a fresh per-connection COUNTER -> write1 (auth) ->
    write2 (cook command that ECHOES that live counter) -> disconnect.

All key material is derived purely from the device MAC (``gatt_crypto``), so no
phone / Frida / cloud is involved. The counter echo is the piece every earlier
attempt missed (they replayed a stale counter), which is why this stayed blocked
for so long.

Guard / status: the mechanism is offline-verified but NOT yet confirmed live
against a grill. So the whole path is gated behind the ``control_enabled`` option
(default OFF, exposed as the "Local control (experimental)" switch). While
disabled, every command raises ``ControlNotReady`` exactly as before. Enable it
only to run the first real command (ideally watching the grill).
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from . import gatt_crypto
from .const import (
    CONF_CONTROL_ENABLED,
    CONTROL_CONNECT_TIMEOUT,
    CONTROL_COUNTER_TIMEOUT,
    CONTROL_DEFAULT_COOK_SECONDS,
    GATT_INDICATE_UUID,
    GATT_NOTIFY_UUID,
    GATT_WRITE_UUID,
)

if TYPE_CHECKING:
    from . import NinjaWoodfireConfigEntry
    from .coordinator import NinjaWoodfireCoordinator

_LOGGER = logging.getLogger(__name__)


class ControlNotReady(HomeAssistantError):
    """Raised when a control command cannot be sent.

    Surfaces in the HA UI as a clear error instead of a silent no-op or a
    traceback — e.g. control is disabled, the grill is idle, or no connectable
    adapter is in range.
    """


# Plausible target-temperature bounds for the Woodfire Pro (celsius). UI
# guardrails for the number entity, not protocol-derived limits.
TEMP_MIN_C = 40
TEMP_MAX_C = 260
TEMP_STEP_C = 5


class NinjaWoodfireControl:
    """Owns the transient GATT command connection to the grill."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: NinjaWoodfireCoordinator,
        entry: NinjaWoodfireConfigEntry,
    ) -> None:
        self._hass = hass
        self._coordinator = coordinator
        self._entry = entry
        self._address = coordinator.address
        self._lock = asyncio.Lock()

    @property
    def _enabled(self) -> bool:
        return bool(self._entry.options.get(CONF_CONTROL_ENABLED, False))

    @property
    def available(self) -> bool:
        """Whether local BLE control is currently enabled for this grill."""
        return self._enabled

    async def async_set_target_temperature(self, celsius: int) -> None:
        """Set the grill's target temperature over local BLE.

        Preserves the grill's current cook mode and duration, changing only the
        target temperature. Raises ``ControlNotReady`` if control is disabled,
        the grill is idle (no active cook to retarget), or no connectable adapter
        can reach it.
        """
        if not self._enabled:
            raise ControlNotReady(
                "Local BLE control is disabled. The command mechanism is "
                "offline-verified but not yet confirmed live against a grill. "
                "Enable the 'Local control (experimental)' switch to try it "
                "(ideally while watching the grill). See docs/crypto-status.md."
            )

        state = self._coordinator.data
        if state is None or state.cook_mode_index == 0:
            raise ControlNotReady(
                "The grill is idle, so there is no active cook to retarget. Start "
                "a cook (choose a mode) on the grill first; Home Assistant can "
                "then adjust its target temperature."
            )

        mode = state.cook_mode_index
        seconds = state.oven_time_set_s or state.oven_time_left_s or CONTROL_DEFAULT_COOK_SECONDS
        woodfire = bool(state.wood_fire)

        await self.async_send_cook_command(
            mode=mode, temp_c=int(celsius), seconds=int(seconds), woodfire=woodfire
        )

    async def async_send_cook_command(
        self,
        *,
        mode: int,
        temp_c: int,
        seconds: int,
        woodfire: bool = False,
    ) -> None:
        """Send one cook command (mode/temp/seconds) over a transient GATT cycle.

        Faithful to the reverse-engineered protocol: it reads the grill's live
        challenge counter and echoes it in the command. ``mode`` is the raw
        advert/command mode ordinal.
        """
        if not self._enabled:
            raise ControlNotReady("Local BLE control is disabled.")

        try:
            mac = gatt_crypto.mac_bytes_from_address(self._address)
        except ValueError as err:
            raise ControlNotReady(
                f"Cannot derive the device key: {self._address} is not a MAC "
                "address (local BLE control needs the real MAC, e.g. on a "
                "Linux/BlueZ host, not a macOS per-app UUID)."
            ) from err

        # Serialize command cycles: the grill handles one transient connection at
        # a time, and concurrent cycles would race on the challenge counter.
        async with self._lock:
            try:
                async with asyncio.timeout(CONTROL_CONNECT_TIMEOUT):
                    await self._run_command_cycle(mac, mode, temp_c, seconds, woodfire)
            except ControlNotReady:
                raise
            except (TimeoutError, asyncio.TimeoutError) as err:
                raise ControlNotReady(
                    "Timed out talking to the grill over BLE (connect/challenge/"
                    "write). The grill may be out of range or busy."
                ) from err
            except Exception as err:  # noqa: BLE001 — surface any BLE stack error cleanly
                raise ControlNotReady(f"BLE command failed: {err}") from err

    async def _run_command_cycle(
        self,
        mac: bytes,
        mode: int,
        temp_c: int,
        seconds: int,
        woodfire: bool,
    ) -> None:
        from bleak_retry_connector import (
            BleakClientWithServiceCache,
            establish_connection,
        )

        device = bluetooth.async_ble_device_from_address(
            self._hass, self._address, connectable=True
        )
        if device is None:
            raise ControlNotReady(
                "No connectable Bluetooth adapter is in range of the grill. "
                "Local control needs an adapter that can make connections "
                "(the passive advert scanner alone is not enough)."
            )

        counter_event = asyncio.Event()
        counter_box: dict[str, bytes] = {}

        def _on_notify(_char, data: bytearray) -> None:
            header = gatt_crypto.decode_broadcast(bytes(data), mac)
            if header is not None:
                counter_box["counter"] = header["counter"]
                counter_event.set()

        _LOGGER.debug("Control: connecting to %s for cook command", self._address)
        client = await establish_connection(
            BleakClientWithServiceCache, device, self._address
        )
        try:
            await client.start_notify(GATT_INDICATE_UUID, _on_notify)
            try:
                await client.start_notify(GATT_NOTIFY_UUID, _on_notify)
            except Exception as err:  # noqa: BLE001 — notify is optional
                _LOGGER.debug("Control: notify on b003 unavailable (%s); continuing", err)

            # write1 (auth / fresh session). The challenge broadcast is triggered
            # by enabling notifications and is stable for the connection, so it is
            # safe to send write1 first and read the counter immediately after.
            await client.write_gatt_char(
                GATT_WRITE_UUID, gatt_crypto.build_auth_write(mac), response=True
            )

            try:
                async with asyncio.timeout(CONTROL_COUNTER_TIMEOUT):
                    await counter_event.wait()
            except (TimeoutError, asyncio.TimeoutError) as err:
                raise ControlNotReady(
                    "The grill did not send a challenge broadcast after connect, "
                    "so the command cannot be authenticated."
                ) from err

            counter = counter_box["counter"]
            # Small spacing like the official app (~200ms-1s between writes).
            await asyncio.sleep(0.2)

            write2 = gatt_crypto.build_cook_command(
                mac, counter, mode=mode, temp_c=temp_c, seconds=seconds, woodfire=woodfire
            )
            _LOGGER.debug(
                "Control: sending cook command mode=%s temp=%s secs=%s (echoing counter %s)",
                mode, temp_c, seconds, counter.hex(),
            )
            await client.write_gatt_char(GATT_WRITE_UUID, write2, response=True)
            # Give the grill a moment to apply before we drop the link.
            await asyncio.sleep(0.5)
        finally:
            try:
                await client.disconnect()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Control: disconnect error (ignored): %s", err)
