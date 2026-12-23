"""Tests for the cook control logic (plan vs. live cook, start, stop).

The Bluetooth command cycle itself is replaced by a recorder; what is checked
here is which command gets sent, and when nothing should be sent at all.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.ninja_woodfire.const import STOP_MODE
from custom_components.ninja_woodfire.control import (
    ControlNotReady,
    NinjaWoodfireControl,
)
from custom_components.ninja_woodfire.protocol import NinjaState

ADDRESS = "00:11:22:33:44:55"


def _make(mode_index: int = 0, temp: int = 0, time_set: int = 0):
    state = NinjaState(
        cook_mode_index=mode_index,
        oven_desired_temp_c=temp,
        oven_time_set_s=time_set,
    )
    coordinator = SimpleNamespace(address=ADDRESS, data=state, is_recently_seen=True)
    control = NinjaWoodfireControl(hass=None, coordinator=coordinator)
    cycle = AsyncMock()
    control._run_command_cycle = cycle
    return control, cycle


def _sent(cycle: AsyncMock) -> list[tuple]:
    """(mode, temp, seconds, woodfire) of every command sent."""
    return [call.args[1:] for call in cycle.await_args_list]


def run(coro):
    return asyncio.run(coro)


def test_idle_changes_only_update_the_plan():
    control, cycle = _make()
    run(control.async_set_mode(7))
    run(control.async_set_temperature(60))
    run(control.async_set_duration(90))
    run(control.async_set_woodfire(True))

    assert cycle.await_count == 0
    assert (control.plan.mode, control.plan.temp_c, control.plan.minutes, control.plan.woodfire) == (
        7, 60, 90, True,
    )


def test_start_sends_the_plan():
    control, cycle = _make()
    run(control.async_set_mode(2))
    run(control.async_set_temperature(120))
    run(control.async_set_duration(45))
    run(control.async_start_cook())

    assert _sent(cycle) == [(2, 120, 45 * 60, False)]


def test_start_with_explicit_values_overrides_the_plan():
    control, cycle = _make()
    run(control.async_start_cook(mode=7, temp_c=50, minutes=55, woodfire=False))

    assert _sent(cycle) == [(7, 50, 3300, False)]
    assert control.plan.mode == 7


def test_start_refused_while_cooking():
    control, cycle = _make(mode_index=1, temp=200, time_set=1800)
    with pytest.raises(ControlNotReady):
        run(control.async_start_cook())
    assert cycle.await_count == 0


def test_cooking_change_keeps_the_other_settings():
    control, cycle = _make(mode_index=7, temp=50, time_set=3300)
    run(control.async_set_temperature(60))
    run(control.async_set_duration(120))
    run(control.async_set_mode(1))

    assert _sent(cycle) == [
        (7, 60, 3300, False),
        (7, 50, 7200, False),
        (1, 50, 3300, False),
    ]
    # The plan is untouched by changes to a running cook.
    assert control.plan.temp_c != 60


def test_woodfire_is_remembered_for_the_running_cook():
    control, cycle = _make()
    run(control.async_start_cook(mode=1, temp_c=200, minutes=30, woodfire=True))
    control._coordinator.data.cook_mode_index = 1
    control._coordinator.data.oven_desired_temp_c = 200
    control._coordinator.data.oven_time_set_s = 1800

    run(control.async_set_temperature(220))

    assert _sent(cycle)[-1] == (1, 220, 1800, True)
    assert control.woodfire is True


def test_stop_sends_the_app_stop_command():
    control, cycle = _make(mode_index=7, temp=50, time_set=3300)
    run(control.async_stop_cook())

    assert _sent(cycle) == [(STOP_MODE, 0, 0, False)]


def test_stop_refused_when_idle():
    control, cycle = _make()
    with pytest.raises(ControlNotReady):
        run(control.async_stop_cook())
    assert cycle.await_count == 0


def test_unknown_mode_rejected():
    control, cycle = _make()
    with pytest.raises(ControlNotReady):
        run(control.async_set_mode(0))
    with pytest.raises(ControlNotReady):
        run(control.async_set_mode(9))
    assert cycle.await_count == 0


def test_plan_changes_notify_listeners():
    control, _ = _make()
    calls = []
    unsubscribe = control.async_add_listener(lambda: calls.append(1))
    run(control.async_set_temperature(150))
    unsubscribe()
    run(control.async_set_temperature(160))

    assert calls == [1]


def test_woodfire_survives_the_broadcast_lag_after_start():
    """Right after a start the broadcast still says idle for a few seconds."""
    control, cycle = _make()
    run(control.async_start_cook(mode=1, temp_c=200, minutes=30, woodfire=True))
    control.plan.woodfire = False  # plan edited meanwhile; must not leak in
    assert control.woodfire is False  # still idle per broadcast: shows the plan

    control._coordinator.data.cook_mode_index = 1  # broadcast catches up
    control._coordinator.data.oven_desired_temp_c = 200
    control._coordinator.data.oven_time_set_s = 1800
    assert control.woodfire is True
    run(control.async_set_duration(40))
    assert _sent(cycle)[-1] == (1, 200, 2400, True)


def test_stop_forgets_woodfire():
    control, cycle = _make()
    run(control.async_start_cook(mode=1, temp_c=200, minutes=30, woodfire=True))
    control._coordinator.data.cook_mode_index = 1
    run(control.async_stop_cook())
    assert control.woodfire is None


def test_change_during_cook_keeps_the_time_left():
    """The grill takes the seconds as a new timer: send the time left."""
    control, cycle = _make(mode_index=1, temp=204, time_set=21600)
    control._coordinator.data.oven_time_left_s = 20990

    run(control.async_set_temperature(230))

    assert _sent(cycle) == [(1, 230, 20990, False)]


def test_cook_time_change_sets_a_new_countdown():
    control, cycle = _make(mode_index=1, temp=204, time_set=21600)
    control._coordinator.data.oven_time_left_s = 20990

    run(control.async_set_duration(90))

    assert _sent(cycle) == [(1, 204, 5400, False)]


def test_woodfire_change_refused_during_cook():
    control, cycle = _make(mode_index=1, temp=204, time_set=21600)
    with pytest.raises(ControlNotReady):
        run(control.async_set_woodfire(True))
    assert _sent(cycle) == []
