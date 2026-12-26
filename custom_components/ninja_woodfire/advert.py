"""Turn decrypted Ninja Woodfire advertisement halves into NinjaState."""

from __future__ import annotations

import logging

from .advert_decode import decode as decode_fields
from .const import COOK_MODES, PROBE_PRESETS, probe_preset_name
from .crypto import decode_advert_half
from .protocol import NinjaState, ProbeState

_LOGGER = logging.getLogger(__name__)

# Cook mode by the grill's own number (header field 3); 0 = no cook.
COOK_MODE_BY_INDEX = {0: "NotSet", **COOK_MODES}

# Power state in header[2] (confirmed live 24-12-2026): 3 off (standby, the
# grill still broadcasts while it is plugged in), 9 the "bye" shown for a few
# seconds when it is switched off. Seen while on: 4 idle, 5, 6 and 7 (cooking).
POWER_OFF = (3, 9)

# Cook phase values of header[4] (confirmed live).
PHASE_IDLE_OR_DONE = 0
PHASE_IGNITING = 2
PHASE_PREHEATING = 3
PHASE_COOKING = 4
PHASE_PROBE_COOKING = 5  # cooking in a probe cook (live 24-12-2026)
PHASE_LID_OPEN = 8

# Display message codes of header[17] (confirmed live).
# 15 is "add food" in a probe cook, 13 "done" after the rest of a probe cook
# (stays until the cook is stopped). Both live confirmed 24-12-2026.
MESSAGES_ADD_FOOD = (1, 15)
# 2 "lid or grill": a start was refused because the lid is open or the grill
# plate is out (live 24-12-2026; header[2] is then 10). The grill keeps the
# chosen cook and starts it as soon as the lid is closed.
MESSAGE_LID_OR_GRILL = 2
# 3: about "close lid", while the lid is open during igniting (live 26-12-2026).
MESSAGE_CLOSE_LID = 3
MESSAGE_TURN_FOOD = 4  # "flip", ~10 s halfway the cook (live confirmed 24-12-2026)
MESSAGES_DONE = (6, 7, 13)  # "done", then "get food"; 13 after a probe rest

# Probe status in probe block field 4 (live 24-12-2026): 1, 3 and 4 while
# heating / at target, 5 resting (rest seconds count up in field 8, for 5
# minutes), 6 done.
PROBE_STATUS_RESTING = 5

# Expected encrypted half lengths.
HALF1_LEN = 20
HALF2_LEN = 23
COMBINED_LEN = 43


def build_state_from_halves(half1: bytes, half2: bytes) -> NinjaState:
    """Decrypt + decode the two advert halves into a populated NinjaState.

    Args:
        half1: the 20-byte encrypted manufacturer-data payload.
        half2: the 23-byte encrypted manufacturer-data payload.

    Returns:
        A populated NinjaState.

    Raises:
        ValueError: if either half is the wrong length or decoding fails.
    """
    if len(half1) != HALF1_LEN or len(half2) != HALF2_LEN:
        raise ValueError(
            f"unexpected advert half lengths: {len(half1)}, {len(half2)} "
            f"(expected {HALF1_LEN}, {HALF2_LEN})"
        )

    combined = decode_advert_half(half1) + decode_advert_half(half2)
    if len(combined) != COMBINED_LEN:
        raise ValueError(f"decoded advert length {len(combined)} != {COMBINED_LEN}")

    fields = decode_fields(combined)
    header = fields["header"]
    probes = fields["probes"]

    state = NinjaState()

    # Raw buffers for diagnostics.
    state.raw_indicate = combined            # decoded plaintext
    state.raw_notify = bytes(half1) + bytes(half2)  # raw encrypted halves

    # Cook mode (header[3]). Keep both the friendly name and the raw ordinal;
    # the control path reuses the raw ordinal to preserve the current mode.
    state.cook_mode_index = int(header[3])
    state.cook_mode = COOK_MODE_BY_INDEX.get(header[3], "NotSet")
    # Cook phase (header[4]): 2 igniting the woodfire, 3 preheating,
    # 4 at temperature / cooking, 8 lid open during a cook, 0 no cook or done.
    # header[17] is the message on the display: 1 "add food" (timer waits for
    # the lid to open), 6 "done", 7 "get food". header[10] is set while the
    # lid is open, header[11] when woodfire is on. header[5] is the progress
    # of igniting / preheating (8 dots, 12.5 % each).
    phase = int(header[4])
    message = int(header[17])
    state.lid_open = bool(header[10])
    state.woodfire = bool(header[11])
    if int(header[2]) in POWER_OFF:
        state.state = "Off"
    elif message == MESSAGE_LID_OR_GRILL:
        state.state = "Lid or grill"
    elif not state.cook_mode_index:
        state.state = "Idle"
    elif message in MESSAGES_DONE:
        state.state = "Done"
    elif message == MESSAGE_CLOSE_LID:
        state.state = "Close lid"
    elif phase == PHASE_IGNITING:
        state.state = "Igniting"
    elif phase == PHASE_PREHEATING:
        state.state = "Preheating"
    elif phase == PHASE_IDLE_OR_DONE:
        # The few seconds between a stop and the mode going to 0.
        state.state = "Idle"
    elif message in MESSAGES_ADD_FOOD:
        state.state = "Add food"
    elif message == MESSAGE_TURN_FOOD:
        state.state = "Turn food"
    elif PROBE_STATUS_RESTING in (probes[0][4], probes[1][4]):
        state.state = "Resting"
    else:
        state.state = "Cooking"
    state.progress = (
        int(header[5]) if phase in (PHASE_IGNITING, PHASE_PREHEATING) else None
    )

    # Oven / timer / temps. The target temperature has 9 bits: header[9] is
    # the high bit (Grill HI = 265 °C).
    # In a probe cook (header[7]) there is no timer: header[18] is then the
    # progress towards the probe target in %, and header[13] does not count down
    # with the cook (live 26-12-2026).
    state.probe_cook = bool(header[7])
    state.oven_time_left_s = header[13]
    state.oven_current_temp_c = header[14]
    state.oven_time_set_s = header[18]
    state.oven_desired_temp_c = header[19] | (header[9] << 8)

    # Probe temperatures are in the header (°C); the probe blocks carry the
    # plug flag, whether a target is set, and the target. Block field 3 is set
    # for a food/doneness preset: field 7 is then not the target, but fields
    # 5 (food) and 6 (doneness) are, looked up in PROBE_PRESETS.
    def probe(block: list[int], temp: int) -> ProbeState:
        desired: int | None = block[7]
        preset: str | None = None
        if block[3]:
            desired = None
            food = PROBE_PRESETS.get(block[5])
            if food and block[6] < len(food[1]):
                desired = food[1][block[6]][1]
                preset = probe_preset_name(block[5], block[6])
        return ProbeState(
            plugged_in=bool(block[1]),
            active=bool(block[2]),
            desired_temp_c=desired,
            preset=preset,
            preset_food=block[5] if block[3] else 0,
            preset_doneness=block[6] if block[3] else 0,
            current_temp_c=temp,
            status=block[4],
            rest_s=block[8] if block[4] == PROBE_STATUS_RESTING else 0,
        )

    p1 = probe(probes[0], header[15])
    p2 = probe(probes[1], header[16])
    state.probe1 = p1
    state.probe2 = p2

    if p1.plugged_in:
        state.probe_temp_c = p1.current_temp_c
    elif p2.plugged_in:
        state.probe_temp_c = p2.current_temp_c
    else:
        state.probe_temp_c = None

    _LOGGER.debug(
        "Decoded advert: mode=%s oven=%s/%s°C time=%s/%ss p1=%s p2=%s "
        "(unmapped header=%s extra=%s final=%s)",
        state.cook_mode,
        state.oven_current_temp_c,
        state.oven_desired_temp_c,
        state.oven_time_left_s,
        state.oven_time_set_s,
        p1,
        p2,
        header,
        fields["extra_byte"],
        fields["final"],
    )

    return state
