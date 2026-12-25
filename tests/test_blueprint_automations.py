"""The notification blueprint fires at the right moments.

The blueprint runs as a real automation against entities of a simulated grill
device; each phone notification is replaced by an event so it can be checked.
"""
from datetime import timedelta
from pathlib import Path

from homeassistant.util import dt as dt_util

import pytest
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml
from homeassistant.util.yaml.objects import Input

BP = Path(__file__).parent.parent / "blueprints" / "automation" / "ninja_woodfire" / "grill_notifications.yaml"

ALL = ["connected", "add_food", "turn_food", "food_ready"]

INPUTS = {
    "notify_device": "x",
    "notifications": ALL,
    "open_page": "",
    "connected_title": "online", "connected_message": "m_online",
    "add_food_title": "hot", "add_food_message": "m_add",
    "turn_food_title": "flip", "turn_food_message": "m_turn",
    "food_ready_title": "ready", "food_ready_message": "m_ready",
}

ATTRS = {
    "sensor.g_state": {"device_class": "enum", "friendly_name": "Grill State"},
    "sensor.g_left": {"device_class": "duration", "unit_of_measurement": "s", "friendly_name": "Grill Time Remaining"},
    "number.g_cook_time": {"unit_of_measurement": "min", "friendly_name": "Grill Cook Time"},
    "number.g_cook_temp": {"unit_of_measurement": "°C", "device_class": "temperature", "friendly_name": "Grill Cook Temperature"},
    "sensor.g_p1": {"device_class": "temperature", "friendly_name": "Grill Probe 1 Temperature"},
    "number.g_p1_target": {"device_class": "temperature", "friendly_name": "Grill Probe 1 Target"},
    "sensor.g_grill_temp": {"device_class": "temperature", "friendly_name": "Grill Grill Temperature"},
    "binary_sensor.g_lid": {"device_class": "opening", "friendly_name": "Grill Lid"},
    "binary_sensor.g_connected": {"device_class": "connectivity", "friendly_name": "Grill Connected"},
}

INITIAL = {
    "sensor.g_state": "Idle", "sensor.g_left": "unknown", "number.g_cook_time": "10",
    "number.g_cook_temp": "200", "sensor.g_p1": "20", "number.g_p1_target": "60",
    "sensor.g_grill_temp": "300", "binary_sensor.g_lid": "off", "binary_sensor.g_connected": "on",
}


def automation(alias, real_notify=False, **override):
    """The blueprint as a plain automation, with notifications turned into events."""
    inputs = {**INPUTS, **override}

    def build(node):
        if isinstance(node, Input):
            return inputs[node.name]
        if isinstance(node, dict):
            if node.get("action") == "{{ repeat.item }}" and not real_notify:
                node = node["data"]
                data = build(node["data"])
                return {"event": "fired", "event_data": {
                    "which": alias,
                    "title": build(node.get("title", "")),
                    "msg": build(node["message"]),
                    "tag": data["tag"],
                    "url": data.get("url", ""),
                    "click": data.get("clickAction", ""),
                    "action_uri": data.get("actions", [{}])[0].get("uri", ""),
                }}
            return {k: build(v) for k, v in node.items()}
        if isinstance(node, list):
            return [build(v) for v in node]
        return node

    data = load_yaml(BP)
    data.pop("blueprint")
    cfg = build(data)
    cfg["alias"] = alias
    return cfg


class Sent(list):
    """Received notifications (event data dicts)."""

    def tags(self, which=None):
        return [n["tag"] for n in self if which in (None, n["which"]) and n["msg"] != "clear_notification"]

    def clears(self, which=None):
        return [n["tag"] for n in self if which in (None, n["which"]) and n["msg"] == "clear_notification"]


def _phone(hass, name):
    """A phone with the Companion app; returns its device id."""
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    entry = MockConfigEntry(domain="mobile_app")
    entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", name)}, name=name
    ).id


async def _setup(hass, automations):
    from homeassistant.helpers import device_registry as dr, entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry
    entry = MockConfigEntry(domain="ninja_woodfire")
    entry.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("ninja_woodfire", "AA")})
    INPUTS["grill"] = dev.id
    INPUTS["notify_device"] = _phone(hass, "Pixel 7a")
    reg = er.async_get(hass)
    for eid in ATTRS:
        domain, obj = eid.split(".")
        reg.async_get_or_create(domain, "ninja_woodfire", obj, device_id=dev.id, suggested_object_id=obj, config_entry=entry)
    sent = Sent()
    hass.bus.async_listen("fired", lambda e: sent.append(dict(e.data)))
    # The grill has been online for a while (not "just reconnected").
    long_ago = dt_util.utcnow().timestamp() - 3600
    for eid, st in INITIAL.items():
        hass.states.async_set(eid, st, ATTRS[eid], timestamp=long_ago)
    assert await async_setup_component(hass, "automation", {"automation": [
        automation(alias, **override) for alias, override in automations
    ]})
    await hass.async_block_till_done()
    sent.device_id = dev.id
    return sent


@pytest.fixture
async def setup(hass):
    return await _setup(hass, [
        ("all", {}),
        ("probe", {"notifications": ["food_ready"]}),
        ("none", {"notifications": []}),
    ])


async def step(hass, **states):
    for k, v in states.items():
        eid = k.replace("__", ".")
        hass.states.async_set(eid, v, ATTRS[eid])
    await hass.async_block_till_done()


async def test_full_cook(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Preheating", sensor__g_left="600")
    assert sent == []
    await step(hass, sensor__g_state="Add food")
    assert sent.tags() == [f"ninja_woodfire_add_food_{sent.device_id}"]
    assert sent[-1]["title"] == "hot" and sent[-1]["msg"] == "m_add"
    await step(hass, sensor__g_state="Cooking", sensor__g_left="599")
    assert sent.clears() == [f"ninja_woodfire_add_food_{sent.device_id}"]
    await step(hass, sensor__g_left="300")
    assert f"ninja_woodfire_turn_food_{sent.device_id}" not in sent.tags()  # only the grill's own "flip"
    await step(hass, sensor__g_state="Turn food")
    assert sent.tags()[-1] == f"ninja_woodfire_turn_food_{sent.device_id}" and sent[-1]["msg"] == "m_turn"
    await step(hass, sensor__g_state="Cooking", sensor__g_left="200")
    assert sent.tags().count(f"ninja_woodfire_turn_food_{sent.device_id}") == 1
    await step(hass, sensor__g_left="0")
    assert f"ninja_woodfire_food_ready_timer_{sent.device_id}" not in sent.tags()
    await step(hass, sensor__g_state="Done")
    assert sent.tags("all")[-1] == f"ninja_woodfire_food_ready_timer_{sent.device_id}"
    assert sent[-1]["title"] == "ready" and sent[-1]["msg"] == "m_ready"
    await step(hass, sensor__g_left="unknown")
    assert sent.tags("all").count(f"ninja_woodfire_food_ready_timer_{sent.device_id}") == 1
    # The food-ready-only automation sent only "food ready".
    assert sent.tags("probe") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}"]
    assert sent.tags("none") == []


async def test_every_notification_opens_the_grill(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Add food", sensor__g_left="600")
    await step(hass, sensor__g_state="Turn food", sensor__g_left="300")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    url = f"/config/devices/device/{sent.device_id}"
    notes = [n for n in sent if n["msg"] != "clear_notification"]
    assert len(notes) == 4  # 3 from "all", food ready from "probe"
    assert all(n["url"] == url and n["click"] == url for n in notes)


async def test_deselected_notifications_are_not_sent(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Add food", sensor__g_left="600")
    await step(hass, sensor__g_state="Cooking", sensor__g_left="599", binary_sensor__g_lid="on")
    await step(hass, sensor__g_left="100", binary_sensor__g_lid="off")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    await step(hass, binary_sensor__g_lid="on")
    assert sent.tags("all")
    assert sent.tags("none") == [] and sent.clears("none") == []
    # The food-ready-only automation sends no add food or turn food notification.
    assert sent.tags("probe") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}"]
    assert f"ninja_woodfire_add_food_{sent.device_id}" not in sent.clears("probe")


async def test_grill_temperature_not_mistaken_for_probe(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_grill_temp="999")
    assert sent.tags("probe") == []


async def test_manual_stop_is_silent(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000")
    await step(hass, sensor__g_state="Idle", sensor__g_left="unknown")
    # Only the (harmless) clear of a possible flip notification.
    assert sent.tags() == []
    assert sent.clears() == sent.clears("all") == [f"ninja_woodfire_turn_food_{sent.device_id}"]


async def test_probe_reaches_target(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_p1="59")
    assert sent == []
    await step(hass, sensor__g_p1="60")
    assert sent.tags("all") == sent.tags("probe") == [f"ninja_woodfire_food_ready_probe_1_{sent.device_id}"]
    assert sent[-1]["msg"] == "m_ready (probe 1)"


async def test_food_ready_cleared_when_lid_opens(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert sent.tags("all") == sent.tags("probe") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}"]
    await step(hass, binary_sensor__g_lid="on")
    expected = [f"ninja_woodfire_food_ready_timer_{sent.device_id}", f"ninja_woodfire_food_ready_probe_1_{sent.device_id}", f"ninja_woodfire_food_ready_probe_2_{sent.device_id}", f"ninja_woodfire_turn_food_{sent.device_id}"]
    assert sorted(sent.clears("all")) == sorted(expected)
    assert sorted(sent.clears("probe")) == sorted(expected[:3])
    assert sent.clears("none") == []
    await step(hass, binary_sensor__g_lid="off")
    assert len(sent.clears()) == 7


async def test_turn_food_cleared_on_lid_or_end(hass, setup):
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="120")
    await step(hass, sensor__g_state="Turn food")
    assert f"ninja_woodfire_turn_food_{sent.device_id}" in sent.tags("all")
    await step(hass, binary_sensor__g_lid="on")
    assert f"ninja_woodfire_turn_food_{sent.device_id}" in sent.clears("all")
    assert f"ninja_woodfire_turn_food_{sent.device_id}" not in sent.clears("none")
    sent.clear()
    await step(hass, binary_sensor__g_lid="off", sensor__g_state="Cooking")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert f"ninja_woodfire_turn_food_{sent.device_id}" in sent.clears("all")


async def test_connected_after_being_offline(hass, setup, freezer):
    sent = setup
    await step(hass, binary_sensor__g_connected="off")
    # Nothing was shown yet, the clear is harmless.
    assert sent.clears("all") == [f"ninja_woodfire_connected_{sent.device_id}"]
    freezer.tick(timedelta(minutes=5))
    await step(hass, binary_sensor__g_connected="on")
    assert sent.tags() == [f"ninja_woodfire_connected_{sent.device_id}"]
    note = sent[-1]
    url = f"/config/devices/device/{sent.device_id}"
    assert note["which"] == "all" and note["title"] == "online" and note["msg"] == "m_online"
    assert note["url"] == url and note["click"] == url and note["action_uri"] == url
    # Going offline removes the notification again.
    await step(hass, binary_sensor__g_connected="off")
    assert sent.clears("all") == [f"ninja_woodfire_connected_{sent.device_id}"] * 2
    assert sent.clears("none") == [] and sent.clears("probe") == []


async def test_connected_shows_the_grill_name(hass, freezer):
    from homeassistant.helpers import device_registry as dr
    section = load_yaml(BP)["blueprint"]["input"]["connected_section"]["input"]
    sent = await _setup(hass, [("all", {"connected_title": section["connected_title"]["default"]})])
    reg = dr.async_get(hass)
    for change, name in (
        ({"name": "Ninja Woodfire"}, "Ninja Woodfire"),
        ({"name_by_user": "Garden grill"}, "Garden grill"),
    ):
        reg.async_update_device(sent.device_id, **change)
        await step(hass, binary_sensor__g_connected="off")
        freezer.tick(timedelta(minutes=5))
        await step(hass, binary_sensor__g_connected="on")
        assert sent[-1]["title"] == f"🟢 {name} is online"


async def test_every_title_shows_the_grill_name(hass):
    from homeassistant.helpers import device_registry as dr
    inputs = load_yaml(BP)["blueprint"]["input"]
    titles = {
        f"{key}_title": inputs[f"{key}_section"]["input"][f"{key}_title"]["default"]
        for key in ("add_food", "turn_food", "food_ready")
    }
    sent = await _setup(hass, [("all", titles)])
    dr.async_get(hass).async_update_device(sent.device_id, name_by_user="Garden grill")
    for state in ("Add food", "Turn food", "Done"):
        await step(hass, sensor__g_state=state)
    assert [n["title"] for n in sent if n["msg"] != "clear_notification"] == [
        "🔥 Garden grill is hot!",
        "🔄 Garden grill: flip time!",
        "🍽️ Garden grill: food is ready!",
    ]


async def test_no_connected_notification_after_restart(hass, setup, freezer):
    sent = setup
    # After a Home Assistant restart the sensor comes from unavailable ...
    await step(hass, binary_sensor__g_connected="unavailable")
    freezer.tick(timedelta(minutes=5))
    await step(hass, binary_sensor__g_connected="on")
    # ... or the integration starts with "off" and sees the grill seconds later.
    await step(hass, binary_sensor__g_connected="unavailable")
    await step(hass, binary_sensor__g_connected="off")
    freezer.tick(timedelta(seconds=5))
    await step(hass, binary_sensor__g_connected="on")
    assert sent.tags() == []
    assert sent.clears() == []


async def test_done_after_probe_is_not_sent_twice(hass, setup):
    """A probe cook ending in "done" only gives the probe notification."""
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_p1="50", number__g_p1_target="60")
    await step(hass, sensor__g_p1="60")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert sent.tags("probe") == [f"ninja_woodfire_food_ready_probe_1_{sent.device_id}"]


async def test_done_with_probe_preset_is_sent(hass, setup):
    """With no known probe target (e.g. an unknown preset), "done" is sent."""
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="3000", sensor__g_p1="50", number__g_p1_target="unknown")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert sent.tags("probe") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}"]


async def test_automation_is_related_to_the_grill(hass, setup):
    """The automation shows under "Related" on the grill's device page."""
    from homeassistant.components.automation import automations_with_device
    sent = setup
    assert len(automations_with_device(hass, sent.device_id)) == 3


async def test_reconnect_does_not_repeat_notifications(hass, setup, freezer):
    sent = setup
    await step(hass, sensor__g_state="Cooking", sensor__g_left="10")
    await step(hass, sensor__g_state="Done", sensor__g_left="0")
    assert sent.tags("all") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}"]
    # Out of range for a few minutes, then back while still showing "done".
    await step(hass, binary_sensor__g_connected="off", sensor__g_state="Off")
    freezer.tick(timedelta(minutes=3))
    await step(hass, binary_sensor__g_connected="on", sensor__g_state="Done")
    assert sent.tags("all") == [f"ninja_woodfire_food_ready_timer_{sent.device_id}", f"ninja_woodfire_connected_{sent.device_id}"]
    # Same for "add food" and "flip".
    for st in ("Add food", "Turn food"):
        await step(hass, binary_sensor__g_connected="off", sensor__g_state="Off")
        freezer.tick(timedelta(minutes=3))
        await step(hass, binary_sensor__g_connected="on", sensor__g_state=st)
    assert f"ninja_woodfire_add_food_{sent.device_id}" not in sent.tags()
    assert f"ninja_woodfire_turn_food_{sent.device_id}" not in sent.tags()


async def test_open_page_replaces_the_device_page(hass):
    """With "Open on tap" filled in, every notification opens that page."""
    sent = await _setup(hass, [("dash", {"open_page": " /dashboard-grill/0 "})])
    await step(hass, sensor__g_state="Add food", sensor__g_left="600")
    note = sent[-1]
    assert note["url"] == "/dashboard-grill/0" and note["click"] == "/dashboard-grill/0"


async def test_several_phones(hass):
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers import device_registry as dr
    from pytest_homeassistant_custom_component.common import async_mock_service
    first, second = _phone(hass, "Anna's iPhone"), _phone(hass, "Tablet")
    # A phone renamed in Home Assistant keeps its notify action.
    dr.async_get(hass).async_update_device(second, name_by_user="Kitchen")
    # The first phone fails; the second still gets its notification.
    calls = [
        async_mock_service(hass, "notify", "mobile_app_anna_s_iphone", raise_exception=HomeAssistantError("x")),
        async_mock_service(hass, "notify", "mobile_app_tablet"),
    ]
    await _setup(hass, [("all", {"real_notify": True, "notify_device": [first, "removed_phone", second]})])
    await step(hass, sensor__g_state="Add food")
    await step(hass, sensor__g_state="Cooking", binary_sensor__g_lid="on")
    for phone in calls:
        assert phone[0].data["title"] == "hot" and phone[0].data["message"] == "m_add"
        assert phone[0].data["data"]["push"] == {"interruption-level": "time-sensitive"}
        assert phone[1].data["message"] == "clear_notification"
        assert phone[1].data["data"]["tag"] == phone[0].data["data"]["tag"]
    assert len(calls[0]) == len(calls[1])
