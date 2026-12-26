"""Diagnostics support for Ninja Woodfire (passive advert mode)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant

from .advert_decode import decode as decode_fields

if TYPE_CHECKING:
    from . import NinjaWoodfireConfigEntry
    from .coordinator import NinjaWoodfireCoordinator

# The decoded broadcast carries the grill's MAC address in bytes 20-25
# (header 160 bits, then 6 MAC bytes). Diagnostics are shared publicly in bug
# reports, so the MAC is masked and the raw encrypted broadcast (decryptable
# with the static key) is left out.
_MAC_START = 20
_MAC_END = 26


def _masked_plaintext(plaintext: bytes) -> str:
    parts = plaintext.hex(" ").split(" ")
    for i in range(_MAC_START, min(_MAC_END, len(parts))):
        parts[i] = "**"
    return " ".join(parts)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: "NinjaWoodfireConfigEntry",
) -> dict[str, Any]:
    coordinator: "NinjaWoodfireCoordinator" = entry.runtime_data
    state = coordinator.data

    if state is None:
        return {"error": "No data available yet"}

    # state.raw_indicate holds the decoded 43-byte plaintext; raw_notify holds
    # the raw encrypted halves (half1 || half2), see advert.build_state_from_halves.
    decoded_fields: dict[str, Any] | None = None
    if state.raw_indicate and len(state.raw_indicate) == 43:
        decoded_fields = decode_fields(state.raw_indicate)
        decoded_fields["mac_bytes"] = "**REDACTED**"

    return {
        "connect_enabled": coordinator.connect_enabled,
        "recently_seen": coordinator.is_recently_seen,
        "connected": state.connected,
        "raw_encrypted_len": len(state.raw_notify),
        "decoded_plaintext_hex": _masked_plaintext(state.raw_indicate) if state.raw_indicate else None,
        "decoded_plaintext_len": len(state.raw_indicate),
        "decoded_fields": decoded_fields,
        "parsed": {
            "state": state.state,
            "lid_open": state.lid_open,
            "cook_mode": state.cook_mode,
            "oven_current_temp_c": state.oven_current_temp_c,
            "oven_desired_temp_c": state.oven_desired_temp_c,
            "probe_cook": state.probe_cook,
            "oven_time_left_s": state.oven_time_left_s,
            "oven_time_set_s": state.oven_time_set_s,
            "probe1": vars(state.probe1),
            "probe2": vars(state.probe2),
            "probe_temp_c": state.probe_temp_c,
        },
    }
