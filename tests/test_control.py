"""Tests for the cook control logic (plan vs. live cook, start, stop).

The Bluetooth command cycle itself is replaced by a recorder; what is checked
here is which command gets sent, and when nothing should be sent at all.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.ninja_woodfire.const import MODE_LIMITS, STOP_MODE
from custom_components.ninja_woodfire.control import (
    ControlNotReady,
    NinjaWoodfireControl,
)
from custom_components.ninja_woodfire.protocol import NinjaState

ADDRESS = "00:11:22:33:44:55"


def _make(
    mode_index: int = 0,
    temp: int = 0,
    time_set: int = 0,
    *,
    time_left: int = 0,
    woodfire: bool = False,
    state: str | None = None,
):
    grill = NinjaState(
        cook_mode_index=mode_index,
        oven_desired_temp_c=temp,
        oven_time_set_s=time_set,
        oven_time_left_s=time_left,
        woodfire=woodfire,
        state=state or ("Cooking" if mode_index else "Idle"),
    )
    coordinator = SimpleNamespace(address=ADDRESS, data=grill, is_recently_seen=True)
    control = NinjaWoodfireControl(hass=None, coordinator=coordinator)
    cycle = AsyncMock()
    control._run_command_cycle = cycle
    return control, cycle


def _sent(cycle: AsyncMock) -> list[tuple]:
    """(mode, temp, seconds, woodfire) of every command sent."""
    return [call.args[1:5] for call in cycle.await_args_list]


def run(coro):
    return asyncio.run(coro)


def _plan(control) -> tuple:
    p = control.plan
    return (p.mode, p.temp_c, p.minutes, p.woodfire)


# ------------------------------------------------------------ idle: the plan


def test_idle_changes_only_update_the_plan():
    control, cycle = _make()
    run(control.async_set_mode(7))
    run(control.async_set_temperature(60))
    run(control.async_set_duration(90))
    run(control.async_set_woodfire(True))

    assert cycle.await_count == 0
    assert _plan(control) == (7, 60, 90, True)


def test_start_sends_the_plan():
    control, cycle = _make()
    run(control.async_set_mode(5))
    run(control.async_set_temperature(180))
    run(control.async_set_duration(45))
    run(control.async_start_cook())

    assert _sent(cycle) == [(5, 180, 45 * 60, False)]


def test_start_with_explicit_values_overrides_the_plan():
    control, cycle = _make()
    run(control.async_start_cook(mode=7, temp_c=50, minutes=55, woodfire=False))

    assert _sent(cycle) == [(7, 50, 3300, False)]
    assert control.plan.mode == 7


def test_plan_changes_notify_listeners():
    control, _ = _make()
    calls = []
    unsubscribe = control.async_add_listener(lambda: calls.append(1))
    run(control.async_set_duration(20))
    unsubscribe()
    run(control.async_set_duration(25))

    assert calls == [1]


# ----------------------------------------------------------- mode limits


def test_mode_change_moves_the_plan_into_the_new_range():
    control, _ = _make()
    run(control.async_set_mode(5))  # Roast
    run(control.async_set_temperature(220))
    run(control.async_set_duration(240))
    run(control.async_set_mode(7))  # Dehydrate: 40–90 °C, 10 min – 12 h

    assert _plan(control) == (7, 90, 240, False)

    run(control.async_set_mode(8))  # Reheat: 130–210 °C, 1–60 min
    assert _plan(control) == (8, 130, 60, False)


def test_grill_snaps_to_a_level():
    control, _ = _make()
    run(control.async_set_mode(4))
    run(control.async_set_temperature(200))
    run(control.async_set_mode(1))
    assert control.plan.temp_c == 204  # LO

    run(control.async_set_grill_level("HI"))
    assert control.plan.temp_c == 265


def test_values_outside_the_mode_are_refused():
    control, cycle = _make()
    run(control.async_set_mode(4))  # Bake: 120–210 °C in steps of 10
    with pytest.raises(ControlNotReady, match="Bake allows 120–210 °C in steps of 10"):
        run(control.async_set_temperature(125))
    with pytest.raises(ControlNotReady):
        run(control.async_set_temperature(220))
    with pytest.raises(ControlNotReady, match="1–240 minutes"):
        run(control.async_set_duration(300))

    run(control.async_set_mode(1))  # Grill: levels only
    with pytest.raises(ControlNotReady, match="LO 204 °C"):
        run(control.async_set_temperature(220))
    with pytest.raises(ControlNotReady):
        run(control.async_start_cook(mode=7, temp_c=100, minutes=60))
    assert cycle.await_count == 0


def test_grill_level_only_in_grill_mode():
    control, _ = _make()
    run(control.async_set_mode(5))
    with pytest.raises(ControlNotReady):
        run(control.async_set_grill_level("MED"))


def test_smoke_cold_and_steps():
    limits = MODE_LIMITS[2]
    assert limits.temp_allowed(55)  # "CLD"
    assert limits.temp_allowed(60) and limits.temp_allowed(210)
    assert not limits.temp_allowed(62)


def test_smoke_always_uses_woodfire():
    control, cycle = _make()
    run(control.async_set_mode(2))
    assert control.woodfire is True
    with pytest.raises(ControlNotReady):
        run(control.async_set_woodfire(False))
    with pytest.raises(ControlNotReady):
        run(control.async_start_cook(woodfire=False))

    run(control.async_start_cook(temp_c=120, minutes=60))
    assert _sent(cycle) == [(2, 120, 3600, True)]


def test_unknown_mode_rejected():
    control, cycle = _make()
    for mode in (0, 3, 6, 9):  # 3 Air Crisp and 6 Broil: not on this grill
        with pytest.raises(ControlNotReady):
            run(control.async_set_mode(mode))
    assert cycle.await_count == 0


# ------------------------------------------------------------- cooking


def test_start_refused_while_cooking():
    control, cycle = _make(mode_index=1, temp=204, time_set=1800)
    with pytest.raises(ControlNotReady):
        run(control.async_start_cook())
    assert cycle.await_count == 0


def test_change_during_cook_keeps_the_other_settings():
    control, cycle = _make(mode_index=7, temp=50, time_set=3300, time_left=3000)
    run(control.async_set_temperature(60))
    run(control.async_set_duration(120))

    assert _sent(cycle) == [(7, 60, 3000, False), (7, 50, 7200, False)]
    # The plan is untouched by changes to a running cook.
    assert control.plan.temp_c != 60


def test_mode_change_during_cook_fits_temp_and_time():
    control, cycle = _make(mode_index=5, temp=220, time_set=14400, time_left=14000)
    run(control.async_set_mode(8))  # Reheat: 130–210 °C, max 60 min

    assert _sent(cycle) == [(8, 210, 3600, False)]


def test_mode_change_to_smoke_turns_woodfire_on():
    control, cycle = _make(mode_index=5, temp=150, time_set=3600, time_left=3000)
    run(control.async_set_mode(2))

    assert _sent(cycle) == [(2, 150, 3000, True)]


def test_woodfire_of_the_cook_comes_from_the_grill():
    control, cycle = _make(mode_index=1, temp=204, time_set=1800, time_left=1700, woodfire=True)
    assert control.woodfire is True

    run(control.async_set_grill_level("MED"))
    assert _sent(cycle) == [(1, 235, 1700, True)]


def test_change_during_cook_keeps_the_time_left():
    """The grill takes the seconds as a new timer: send the time left."""
    control, cycle = _make(mode_index=1, temp=204, time_set=3600, time_left=2990)

    run(control.async_set_temperature(235))

    assert _sent(cycle) == [(1, 235, 2990, False)]


def test_cook_time_change_sets_a_new_countdown():
    control, cycle = _make(mode_index=1, temp=204, time_set=3600, time_left=2990)

    run(control.async_set_duration(50))

    assert _sent(cycle) == [(1, 204, 3000, False)]


def test_woodfire_change_refused_during_cook():
    control, cycle = _make(mode_index=1, temp=204, time_set=1800)
    with pytest.raises(ControlNotReady):
        run(control.async_set_woodfire(True))
    assert _sent(cycle) == []


@pytest.mark.parametrize("state", ["Igniting", "Preheating", "Add food", "Cooking"])
def test_all_cook_phases_count_as_cooking(state):
    control, _ = _make(mode_index=2, temp=120, time_set=3600, state=state)
    assert control.is_cooking


def test_done_counts_as_idle():
    """After "done" the mode is still set, but a new cook can be started."""
    control, cycle = _make(mode_index=5, temp=220, time_set=60, state="Done")
    assert not control.is_cooking
    run(control.async_set_mode(4))
    assert cycle.await_count == 0
    run(control.async_start_cook(temp_c=150, minutes=20))
    assert _sent(cycle) == [(4, 150, 1200, False)]


# ----------------------------------------------------------------- stop


def test_stop_sends_the_app_stop_command():
    control, cycle = _make(mode_index=7, temp=50, time_set=3300)
    run(control.async_stop_cook())

    assert _sent(cycle) == [(STOP_MODE, 0, 0, False)]


def test_stop_refused_when_idle():
    control, cycle = _make()
    with pytest.raises(ControlNotReady):
        run(control.async_stop_cook())
    assert cycle.await_count == 0


# --------------------------------------------------------------- refusals


def test_probe_target_is_checked():
    from custom_components.ninja_woodfire.gatt_crypto import ProbeCommand

    control, cycle = _make()
    for index, target in (
        (3, ProbeCommand(target_c=60)),
        (1, ProbeCommand(preset=True, food=99)),
        (1, ProbeCommand(preset=True, food=1, doneness=99)),
        (1, ProbeCommand(target_c=39)),
        (1, ProbeCommand(target_c=100)),
    ):
        with pytest.raises(ControlNotReady):
            run(control.async_set_probe(index, target))
    # During a cook the probe has to be plugged in.
    control, cycle = _make(5, 180, 1800)
    with pytest.raises(ControlNotReady, match="not plugged in"):
        run(control.async_set_probe(1, ProbeCommand(target_c=60)))
    assert not _sent(cycle)


def test_other_refusals():
    control, cycle = _make(5, 180, 1800)
    with pytest.raises(ControlNotReady, match="preheating"):
        run(control.async_skip_preheat())
    control, cycle = _make()
    with pytest.raises(ControlNotReady, match="Unknown cook mode"):
        run(control.async_start_cook(mode=3))
    assert not _sent(cycle)
