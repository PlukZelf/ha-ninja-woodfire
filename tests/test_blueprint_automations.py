"""The notification blueprints fire at the right moments.

Each blueprint runs as a real automation against entities of a simulated grill
device; the phone notification is replaced by an event so it can be counted.
"""
from pathlib import Path

import pytest
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml
from homeassistant.util.yaml.objects import Input

BP = Path(__file__).parent.parent / "blueprints" / "automation" / "ninja_woodfire"

INPUTS = {"turn_at_percent": 50, "ready_on": "timer", "notify_device": "x", "title": "t", "message": "m"}

MSGS = []

ATTRS = {
    "sensor.g_state": {"device_class": "enum", "friendly_name": "Grill State"},
    "sensor.g_left": {"device_class": "duration", "unit_of_measurement": "s", "friendly_name": "Grill Time Remaining"},
    "number.g_cook_time": {"unit_of_measurement": "min", "friendly_name": "Grill Cook Time"},
    "number.g_target": {"unit_of_measurement": "°C", "device_class": "temperature", "friendly_name": "Grill Target Temperature"},
    "sensor.g_p1": {"device_class": "temperature", "friendly_name": "Grill Probe 1 Temperature"},
    "sensor.g_p1_target": {"device_class": "temperature", "friendly_name": "Grill Probe 1 Target"},
    "sensor.g_grill_temp": {"device_class": "temperature", "friendly_name": "Grill Grill Temperature"},
    "binary_sensor.g_lid": {"device_class": "opening", "friendly_name": "Grill Lid"},
}


def subst(obj):
    if isinstance(obj, Input):
        return INPUTS[obj.name]
    if isinstance(obj, dict):
        return {k: subst(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [subst(v) for v in obj]
    return obj


def automation(name, alias, **override):
    data = load_yaml(BP / name)
    data.pop("blueprint")
    saved = dict(INPUTS); INPUTS.update(override)
    cfg = subst(data)
    INPUTS.clear(); INPUTS.update(saved)
    cfg["alias"] = alias
    msg = "{{ full_message }}" if "variables" in cfg else "m"
    def swap(node):
        if isinstance(node, dict):
            if node.get("domain") == "mobile_app":
                return {"event": "fired", "event_data": {"which": alias, "msg": node["message"] if node["message"] == "clear_notification" else msg}}
            return {k: swap(v) for k, v in node.items()}
        if isinstance(node, list):
            return [swap(v) for v in node]
        return node
    cfg["actions"] = swap(cfg["actions"])
    return cfg


@pytest.fixture
async def setup(hass):
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    entry = MockConfigEntry(domain="ninja_woodfire")
    entry.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("ninja_woodfire", "AA")})
    INPUTS["grill"] = dev.id
    reg = er.async_get(hass)
    for eid in ATTRS:
        domain, obj = eid.split(".")
        reg.async_get_or_create(domain, "ninja_woodfire", obj, device_id=dev.id, suggested_object_id=obj, config_entry=entry)
    events = []
    MSGS.clear()
    hass.bus.async_listen("fired", lambda e: events.append(e.data["which"]))
    hass.bus.async_listen("fired", lambda e: MSGS.append(e.data["msg"]))
    for eid, st in {"sensor.g_state": "Idle", "sensor.g_left": "unknown", "number.g_cook_time": "10",
                    "number.g_target": "200", "sensor.g_p1": "20", "sensor.g_p1_target": "60",
                    "sensor.g_grill_temp": "300", "binary_sensor.g_lid": "off"}.items():
        hass.states.async_set(eid, st, ATTRS[eid])
    assert await async_setup_component(hass, "automation", {"automation": [
        automation("add_food.yaml", "add_food"),
        automation("turn_food.yaml", "turn"),
        automation("food_ready.yaml", "ready"),
        automation("food_ready.yaml", "ready_probe", ready_on="probe"),
    ]})
    await hass.async_block_till_done()
    return events


async def step(hass, **states):
    for k, v in states.items():
        eid = k.replace("__", ".")
        hass.states.async_set(eid, v, ATTRS[eid])
    await hass.async_block_till_done()


async def test_full_cook(hass, setup):
    ev = setup
    await step(hass, sensor__g_state="Preheating", sensor__g_left="600")
    assert ev == []
    await step(hass, sensor__g_state="Add food")
    assert ev == ["add_food"] and MSGS[-1] == "m"
    await step(hass, sensor__g_state="Cooking", sensor__g_left="599")
    assert ev == ["add_food", "add_food"] and MSGS[-1] == "clear_notification"
    await step(hass, sensor__g_left="301")
    assert ev == ["add_food", "add_food"]
    await step(hass, sensor__g_left="300")
    assert ev[-1] == "turn" and ev.count("turn") == 1
    await step(hass, sensor__g_left="200")
    assert ev.count("turn") == 1
    await step(hass, sensor__g_left="60")
    assert ev[-1] == "turn"
    await step(hass, sensor__g_left="0")
    assert "ready" not in ev
    await step(hass, sensor__g_state="Done")
    assert ev[-1] == "ready"
    await step(hass, sensor__g_left="unknown")
    assert ev.count("ready") == 1


async def test_grill_temperature_not_mistaken_for_probe(hass, setup):
    ev = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_grill_temp="999")
    assert "ready" not in ev


async def test_manual_stop_is_silent(hass, setup):
    ev = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000")
    await step(hass, sensor__g_state="Idle", sensor__g_left="unknown")
    assert ev == []


async def test_probe_reaches_target(hass, setup):
    ev = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_p1="59")
    assert ev == []
    await step(hass, sensor__g_p1="60")
    assert ev == ["ready_probe"]
    assert MSGS[-1] == "m (probe 1)"


async def test_food_ready_cleared_when_lid_opens(hass, setup):
    ev = setup
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert ev.count("ready") == 1 and MSGS[-1] == "m"
    await step(hass, binary_sensor__g_lid="on")
    # Both food-ready automations remove their notifications (timer, probe 1, probe 2).
    assert ev.count("ready") == 4 and ev.count("ready_probe") == 3
    assert MSGS[-1] == "clear_notification"
    await step(hass, binary_sensor__g_lid="off")
    assert ev.count("ready") == 4
