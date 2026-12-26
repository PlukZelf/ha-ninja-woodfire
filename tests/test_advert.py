"""Tests for the passive advertisement decode pipeline."""

from __future__ import annotations

import pytest

from custom_components.ninja_woodfire.advert import build_state_from_halves
from custom_components.ninja_woodfire.advert_decode import decode as decode_fields
from custom_components.ninja_woodfire.crypto import decode_advert_half

# Verified oracle vectors copied from tools/advert_crypto_port.py __main__.
# (raw_encrypted_hex, expected_plaintext_hex)
VEC_20 = (
    "000102030405060708090a0b0c0d0e0f10111213",
    "f5e3cbd0c4d9c29617e1b0ff2c3a5d3a1d5bf7b1",
)
VEC_23 = (
    "000102030405060708090a0b0c0d0e0f10111213141516",
    "f5e3cbd0c2ff0f07cabf4e8b3b26fb7af697ffcec8affc",
)
VEC_ZERO_20 = (
    "0000000000000000000000000000000000000000",
    "63a5e1ff5983da560a1190ac1f6a4516a64f2829",
)
VEC_ZERO_23 = (
    "0000000000000000000000000000000000000000000000",
    "63a5e1ff5ed5e0f70050a2da3eb607313d554ed73ca732",
)


@pytest.mark.parametrize(
    "raw_hex,expected_hex",
    [VEC_20, VEC_23, VEC_ZERO_20, VEC_ZERO_23],
)
def test_decode_advert_half_matches_oracle(raw_hex: str, expected_hex: str) -> None:
    raw = bytes.fromhex(raw_hex)
    assert decode_advert_half(raw).hex() == expected_hex


def test_decode_advert_half_rejects_bad_length() -> None:
    with pytest.raises(ValueError):
        decode_advert_half(b"\x00" * 16)  # too short
    with pytest.raises(ValueError):
        decode_advert_half(b"\x00" * 32)  # too long


def test_build_state_from_halves_rejects_wrong_lengths() -> None:
    with pytest.raises(ValueError):
        build_state_from_halves(b"\x00" * 19, b"\x00" * 23)
    with pytest.raises(ValueError):
        build_state_from_halves(b"\x00" * 20, b"\x00" * 22)


def test_build_state_from_halves_populates_state() -> None:
    """Feed the two verified zero-vectors; assert the pipeline runs end to end
    and produces a NinjaState with the expected structure and raw buffers."""
    half1 = bytes.fromhex(VEC_ZERO_20[0])  # 20 bytes
    half2 = bytes.fromhex(VEC_ZERO_23[0])  # 23 bytes
    state = build_state_from_halves(half1, half2)

    # Combined decoded plaintext stored in raw_indicate, encrypted in raw_notify.
    assert len(state.raw_indicate) == 43
    assert state.raw_notify == half1 + half2

    # Field decode is deterministic; assert it matches the standalone decoder.
    expected = bytes.fromhex(VEC_ZERO_20[1]) + bytes.fromhex(VEC_ZERO_23[1])
    assert state.raw_indicate == expected
    fields = decode_fields(expected)
    assert state.oven_time_left_s == fields["header"][13]
    assert state.oven_current_temp_c == fields["header"][14]
    h = fields["header"]
    probe1 = fields["probes"][0]
    assert state.oven_desired_temp_c == h[19] | (h[9] << 8)
    assert state.probe1.current_temp_c == h[15]
    assert state.probe2.current_temp_c == h[16]
    assert state.probe1.desired_temp_c == (None if probe1[3] else probe1[7])
    assert state.lid_open == bool(h[10])
    assert state.woodfire == bool(h[11])


@pytest.mark.parametrize(
    ("food", "doneness", "target", "name"),
    [
        (1, 0, 42, "Beef Rare (42 °C)"),      # all live confirmed 24-12-2026
        (1, 4, 53, "Beef Medium (53 °C)"),
        (2, 0, 74, "Chicken Well (74 °C)"),
        (3, 2, 75, "Pork Well (75 °C)"),
        (4, 1, 50, "Fish Medium (50 °C)"),
        (5, 0, 55, "Lamb Rare (55 °C)"),
    ],
)
def test_probe_preset_lookup(food, doneness, target, name):
    from custom_components.ninja_woodfire.const import PROBE_PRESETS, probe_preset_name
    assert PROBE_PRESETS[food][1][doneness][1] == target
    assert probe_preset_name(food, doneness) == name


@pytest.mark.parametrize(("power", "expected"), [(4, "Idle"), (7, "Idle"), (3, "Off"), (9, "Off")])
def test_power_state_in_header(power: int, expected: str) -> None:
    """Switched off, the grill keeps broadcasting with header[2] 3 (or 9 for "bye")."""
    from custom_components.ninja_woodfire.advert import build_state_from_halves

    from .conftest import GrillBroadcast

    assert build_state_from_halves(*GrillBroadcast(power=power).halves()).state == expected


@pytest.mark.parametrize(
    ("phase", "message", "status", "lid", "expected"),
    [
        # Probe cook, as seen live 24-12-2026 (probe already at its target).
        (5, 1, 1, False, "Add food"),
        (5, 15, 4, False, "Add food"),
        (5, 0, 5, True, "Resting"),
        (5, 0, 5, False, "Resting"),
        (5, 13, 6, False, "Done"),
        (5, 13, 6, True, "Done"),
        (5, 0, 1, False, "Cooking"),
        # Timed cook.
        (4, 0, 0, False, "Cooking"),
        (0, 6, 0, False, "Done"),
        (0, 7, 0, False, "Done"),
        (0, 0, 0, False, "Idle"),
    ],
)
def test_probe_cook_states(phase, message, status, lid, expected) -> None:
    """Phase 5, messages 15/13 and probe status 5 (rest) of a probe cook."""
    from .conftest import GrillBroadcast

    probe = {"plugged": True, "active": True, "target": 8, "status": status, "rest": 42}
    state = build_state_from_halves(
        *GrillBroadcast(mode=5, phase=phase, message=message, lid_open=lid, probe2=probe).halves()
    )
    assert state.state == expected
    assert state.probe2.status == status
    assert state.probe2.rest_s == (42 if status == 5 else 0)


def test_lid_or_grill_message() -> None:
    """A start refused because the lid is open or the plate is out (h2 10, h17 2)."""
    from .conftest import GrillBroadcast

    state = build_state_from_halves(*GrillBroadcast(power=10, message=2, lid_open=True).halves())
    assert state.state == "Lid or grill"
    assert state.lid_open


def test_close_lid_message() -> None:
    """Lid open while igniting (h4 8, h17 3), as seen live 26-12-2026."""
    from .conftest import GrillBroadcast

    state = build_state_from_halves(
        *GrillBroadcast(power=7, mode=2, phase=8, message=3, lid_open=True, woodfire=True).halves()
    )
    assert state.state == "Close lid"
