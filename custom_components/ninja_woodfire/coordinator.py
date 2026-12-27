"""Data update coordinator for the Ninja Woodfire integration.

Passive advertisement scanning only: no GATT connection. The coordinator
registers a passive BLE callback, decodes each advertisement into a
NinjaState, and tracks device presence by advertisement recency.
"""

from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .advert import build_state_from_halves
from .bluetooth import HALF1_LEN, NinjaWoodfireScanner
from .const import DOMAIN, UPDATE_INTERVAL
from .crypto import decode_advert_half
from .advert_decode import decode
from .protocol import NinjaState

if TYPE_CHECKING:
    from .control import NinjaWoodfireControl

_LOGGER = logging.getLogger(__name__)

# If no advertisement is decoded within this window, the device is treated as
# gone. The grill advertises every few seconds, so 25s tolerates a handful of
# missed adverts (no flicker) while still dropping Connected promptly.
_SEEN_STALE_AFTER = 25.0
_BUFFER_TIMEOUT = 5.0  # seconds: wait this long for second half to arrive


class NinjaWoodfireCoordinator(DataUpdateCoordinator[NinjaState]):
    """Owns the passive scanner and holds the current decoded device state."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        name: str,
        connect_enabled: bool,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{address}",
            update_interval=timedelta(seconds=UPDATE_INTERVAL),
        )
        self._address = address
        self._device_name = name
        self._state = NinjaState()
        self._scanner = NinjaWoodfireScanner(
            hass=hass,
            address=address,
            on_halves=self._on_halves,
            on_single_half=self._on_single_half,
        )
        self._last_seen_monotonic: float = 0.0
        self._half_buffer: dict[int, tuple[float, bytes]] = {}
        self._single_half_streak = 0
        self._issue_active = False
        self._logged_gone = False
        self._connect_enabled = connect_enabled
        # Set by __init__.async_setup_entry; shared by all control entities.
        self.control: NinjaWoodfireControl

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def address(self) -> str:
        return self._address

    @property
    def is_recently_seen(self) -> bool:
        """True iff an advertisement was decoded recently."""
        if not self._connect_enabled:
            return False
        if not self._last_seen_monotonic:
            return False
        return (time.monotonic() - self._last_seen_monotonic) <= _SEEN_STALE_AFTER

    @property
    def is_connected(self) -> bool:
        """Whether the grill is currently considered connected.

        Connected means the Connect switch is on and a complete broadcast
        was received recently and it does not say the grill is off (a
        switched-off grill that is plugged in keeps broadcasting).
        """
        if not self._connect_enabled:
            return False
        if not self.is_recently_seen:
            return False
        return self._state.state != "Off"

    @property
    def connect_enabled(self) -> bool:
        """Whether scanner-based connection tracking is enabled."""
        return self._connect_enabled

    async def async_start(self) -> None:
        """Register the passive scanner. Called from __init__.py setup."""
        if self._connect_enabled:
            self._scanner.start()
        # Home Assistant keeps old issues after a restart; up to 0.10.0 their id
        # contained the grill's address.
        ir.async_delete_issue(self.hass, DOMAIN, f"passive_scanning_{self._address}")
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        self._state = NinjaState(connected=False)
        self.async_set_updated_data(self._state)
        _LOGGER.debug(
            "Passive scanner %s for %s",
            "started" if self._connect_enabled else "disabled",
            self._address,
        )

    async def async_stop(self) -> None:
        """Unregister the scanner. Called from __init__.py unload."""
        self._scanner.stop()
        self._clear_passive_scanning_issue()

    @callback
    def async_set_connect_enabled(self, enabled: bool) -> None:
        """Enable/disable scanner-based connection attempts."""
        if self._connect_enabled == enabled:
            return

        self._connect_enabled = enabled
        if enabled:
            self._scanner.start()
            _LOGGER.debug("Passive scanner enabled for %s", self._address)
        else:
            self._scanner.stop()
            self._last_seen_monotonic = 0.0
            self._logged_gone = False
            self._half_buffer.clear()
            self._single_half_streak = 0
            self._clear_passive_scanning_issue()
            _LOGGER.debug("Passive scanner disabled for %s", self._address)

        self._state.connected = (
            self._connect_enabled
            and self.is_recently_seen
            and self._state.state != "Off"
        )
        self.async_set_updated_data(self._state)

    @property
    def _issue_id(self) -> str:
        # Not the address: Home Assistant puts issue ids in the diagnostics.
        assert self.config_entry
        return f"passive_scanning_{self.config_entry.entry_id}"

    @callback
    def _clear_passive_scanning_issue(self) -> None:
        if self._issue_active:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
            self._issue_active = False

    @callback
    def _on_halves(self, half1: bytes, half2: bytes) -> None:
        """Handle a decoded advertisement (two raw encrypted halves)."""
        if not self._connect_enabled:
            return
        try:
            new_state = build_state_from_halves(half1, half2)
        except ValueError as err:
            _LOGGER.debug("Advert decode failed for %s: %s", self._address, err)
            return
        self._last_seen_monotonic = time.monotonic()
        if self._logged_gone:
            _LOGGER.info("%s is back: receiving its broadcasts again", self._device_name)
            self._logged_gone = False
        new_state.connected = new_state.state != "Off"
        self._state = new_state
        self.async_set_updated_data(self._state)
        # Clear buffer on successful decode
        self._half_buffer.clear()
        self._single_half_streak = 0
        self._clear_passive_scanning_issue()

    @callback
    def _on_single_half(self, half: bytes) -> None:
        """
        Handle a single encrypted half (20 or 23 bytes).
        Buffer it and wait for the complementary half within _BUFFER_TIMEOUT.
        """
        if not self._connect_enabled:
            return
        now_monotonic = time.monotonic()
        half_len = len(half)

        # Clean up stale buffered halves
        stale_keys = [
            k for k, (ts, _) in self._half_buffer.items()
            if (now_monotonic - ts) > _BUFFER_TIMEOUT
        ]
        for k in stale_keys:
            _LOGGER.debug(
                "Discarding stale buffered half for %s (len=%d)",
                self._address, k
            )
            del self._half_buffer[k]

        # Determine complement: 20 <-> 23
        complement_len = 23 if half_len == 20 else 20 if half_len == 23 else None
        if complement_len is None:
            _LOGGER.warning(
                "Unexpected half length for %s: %d (expected 20 or 23)",
                self._address, half_len
            )
            return

        if complement_len in self._half_buffer:
            # Found complement! Process together.
            complement_ts, complement_half = self._half_buffer.pop(complement_len)
            age = now_monotonic - complement_ts
            _LOGGER.debug(
                "Found buffered complement half for %s (len=%d, age=%.2fs)",
                self._address, complement_len, age
            )

            # Reconstruct in canonical order: 20-byte first, then 23-byte
            if half_len == 20:
                self._on_halves(half, complement_half)
            else:
                self._on_halves(complement_half, half)
        else:
            # Buffer this half and wait for complement.
            _LOGGER.debug(
                "Buffering incomplete half for %s (len=%d, waiting for len=%d)",
                self._address, half_len, complement_len
            )
            self._half_buffer[half_len] = (now_monotonic, half)

            if half_len == HALF1_LEN:
                self._single_half_streak += 1
                if self._single_half_streak >= 30 and not self._issue_active:
                    self._issue_active = True
                    _LOGGER.warning(
                        "Only partial advertisements received from %s — the Bluetooth "
                        "adapter is likely in passive scanning mode; active scanning is "
                        "required. Set Settings -> Devices & Services -> Bluetooth -> "
                        "Configure -> Scanning mode to Active. See the Repair issue for details.",
                        self._device_name,
                    )
                    ir.async_create_issue(
                        self.hass,
                        DOMAIN,
                        self._issue_id,
                        is_fixable=False,
                        severity=ir.IssueSeverity.WARNING,
                        translation_key="passive_scanning",
                        translation_placeholders={"name": self._device_name},
                        learn_more_url="https://github.com/PlukZelf/ha-ninja-woodfire#active-scanning-required",
                    )

    async def _async_update_data(self) -> NinjaState:
        """Heartbeat: refresh the 'recently seen' flag; never fails."""
        if self._last_seen_monotonic and not self.is_recently_seen and not self._logged_gone:
            _LOGGER.info(
                "%s is gone: no broadcasts received for %d seconds (unplugged or out of range)",
                self._device_name, _SEEN_STALE_AFTER,
            )
            self._logged_gone = True
        self._state.connected = self.is_connected
        return self._state
