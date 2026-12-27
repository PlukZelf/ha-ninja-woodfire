"""Home Assistant integration tests with a simulated grill.

The grill is simulated by feeding real encrypted broadcasts to the integration
and recording the Bluetooth commands instead of sending them.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ninja_woodfire.const import DOMAIN, STOP_MODE
from custom_components.ninja_woodfire.frontend import WS_GRILLS, grills
from custom_components.ninja_woodfire.diagnostics import async_get_config_entry_diagnostics

from .conftest import ADDRESS, GrillBroadcast

pytestmark = pytest.mark.usefixtures("no_scanner")

IDLE = GrillBroadcast()
PREHEATING = GrillBroadcast(mode=1, phase=3, time_left_s=1800, time_set_s=1800, target_c=204, grill_temp_f=250)
ADD_FOOD = GrillBroadcast(mode=1, phase=4, add_food=True, time_left_s=1800, time_set_s=1800, target_c=204, grill_temp_f=400)
COOKING = GrillBroadcast(mode=1, phase=4, time_left_s=1500, time_set_s=1800, target_c=204, grill_temp_f=400)
ROAST = GrillBroadcast(mode=5, phase=4, time_left_s=1500, time_set_s=1800, target_c=180, grill_temp_f=350)
SMOKE_IGNITING = GrillBroadcast(mode=2, phase=2, progress=37, woodfire=True, time_left_s=3600, time_set_s=3600, target_c=120)
DONE = GrillBroadcast(mode=5, phase=0, message=6, target_c=180, time_set_s=1800)

ENTITY_KEYS = {
    "sensor": [
        "state", "preheat_progress", "oven_current_temp", "time_left",
        "probe1_temp", "probe2_temp",
    ],
    "binary_sensor": ["connected", "lid_open", "probe1_plugged", "probe2_plugged"],
    "number": ["cook_temperature", "cook_time", "probe1_target_temp", "probe2_target_temp"],
    "select": ["cook_mode_select", "grill_level", "probe1_preset", "probe2_preset"],
    "switch": ["woodfire", "connect_enabled"],
    "button": ["start_cook", "stop_cook", "skip_preheat", "power_on"],
}


# --------------------------------------------------------------- helpers


@pytest.fixture(autouse=True)
def bluetooth_loaded(hass: HomeAssistant) -> None:
    """The Bluetooth integration needs real adapters; mark it as loaded instead."""
    hass.config.components.add("bluetooth")


async def setup_grill(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=ADDRESS,
        title="Ninja Woodfire",
        data={"address": ADDRESS, "name": "Ninja Woodfire"},
        options=options or {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def broadcast(hass: HomeAssistant, entry: MockConfigEntry, grill: GrillBroadcast) -> None:
    """Deliver a broadcast through the real advertisement handler."""
    half1, half2 = grill.halves()
    raw = b""
    for half in (half1, half2):
        payload = (0x0C4F).to_bytes(2, "little") + half
        raw += bytes([len(payload) + 1, 0xFF]) + payload
    info = SimpleNamespace(raw=raw, manufacturer_data={})
    entry.runtime_data._scanner._handle_advert(info, None)
    await hass.async_block_till_done()


def eid(hass: HomeAssistant, domain: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{ADDRESS}_{key}")
    assert entity_id, f"{domain} {key} not registered"
    return entity_id


def state(hass: HomeAssistant, domain: str, key: str) -> str:
    return hass.states.get(eid(hass, domain, key)).state


def sent(mock_commands) -> list[tuple]:
    """(mode, temp, seconds, woodfire) of every command sent."""
    return [call.args[1:5] for call in mock_commands.await_args_list]


def sent_probes(mock_commands) -> list[tuple]:
    """Probe targets of every command sent."""
    return [call.args[5] for call in mock_commands.await_args_list]


async def call(hass: HomeAssistant, domain: str, service: str, entity_id: str, **data) -> None:
    await hass.services.async_call(domain, service, {"entity_id": entity_id, **data}, blocking=True)


# --------------------------------------------------------------- config flow


def discovery(name: str = "NCEUaabbccddeeff", uuids: list[str] | None = None):
    return SimpleNamespace(
        address=ADDRESS,
        name=name,
        service_uuids=uuids if uuids is not None else ["0000fcbb-0000-1000-8000-00805f9b34fb"],
        manufacturer_data={},
    )


async def test_bluetooth_discovery_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "bluetooth"}, data=discovery()
    )
    assert result["type"] == "form" and result["step_id"] == "bluetooth_confirm"
    with patch("custom_components.ninja_woodfire.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    assert result["data"]["address"] == ADDRESS


async def test_discovery_of_other_device_is_ignored(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "bluetooth"}, data=discovery(name="SomethingElse", uuids=[])
    )
    assert result["type"] == "abort" and result["reason"] == "not_ninja_device"


async def test_discovery_of_configured_grill_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={"address": ADDRESS}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "bluetooth"}, data=discovery()
    )
    assert result["type"] == "abort" and result["reason"] == "already_configured"


def in_range(*devices):
    """Patch the Bluetooth devices Home Assistant sees during setup."""
    return patch(
        "custom_components.ninja_woodfire.config_flow.async_discovered_service_info",
        return_value=list(devices),
    )


async def start_setup(hass: HomeAssistant, *devices) -> dict:
    with in_range(*devices):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] == "form" and result["step_id"] == "user"
    return result


async def submit(hass: HomeAssistant, result: dict, address: str, *devices, **extra) -> dict:
    with in_range(*devices), patch("custom_components.ninja_woodfire.async_setup_entry", return_value=True):
        return await hass.config_entries.flow.async_configure(result["flow_id"], {"address": address, **extra})


LAMP = SimpleNamespace(address="11:22:33:44:55:66", name="Lamp", manufacturer_data={0x004C: b""})


@pytest.mark.parametrize("typed", [ADDRESS, ADDRESS.lower(), f" {ADDRESS.replace(':', '-')} "])
async def test_manual_address_entry(hass: HomeAssistant, typed: str) -> None:
    """The grill was not seen yet when the form opened."""
    result = await start_setup(hass, LAMP)
    result = await submit(hass, result, typed, LAMP, discovery(), name="Backyard grill")
    assert result["type"] == "create_entry" and result["title"] == "Backyard grill"
    assert result["data"]["address"] == ADDRESS and result["result"].unique_id == ADDRESS


async def test_manual_address_format_is_checked(hass: HomeAssistant) -> None:
    result = await start_setup(hass)
    for wrong in ("", "NCEU", "AA:BB:CC:DD:EE", "AA:BB:CC:DD:EE:FG"):
        result = await submit(hass, result, wrong)
        assert result["type"] == "form" and result["errors"] == {"address": "invalid_address"}
    result = await submit(hass, result, ADDRESS, discovery())
    assert result["type"] == "create_entry" and result["result"].unique_id == ADDRESS


@pytest.mark.parametrize(
    ("address", "warning"), [("11:22:33:44:55:99", "not_found"), (LAMP.address, "not_recognized")]
)
@pytest.mark.parametrize("others", [(), (discovery(),)])
async def test_any_address_can_be_added_after_a_warning(
    hass: HomeAssistant, address: str, warning: str, others: tuple
) -> None:
    """Also when the form shows a list of grills."""
    result = await start_setup(hass, LAMP, *others)
    result = await submit(hass, result, address, LAMP, *others, name="Other model")
    assert result["type"] == "form" and result["errors"] == {"address": warning}
    assert "add_anyway" in result["data_schema"].schema
    # Not ticked: nothing is added.
    result = await submit(hass, result, address, LAMP, *others, name="Other model", add_anyway=False)
    assert result["type"] == "form" and result["errors"] == {"address": warning}
    assert hass.config_entries.async_entries(DOMAIN) == []
    result = await submit(hass, result, address, LAMP, *others, name="Other model", add_anyway=True)
    assert result["type"] == "create_entry" and result["title"] == "Other model"
    assert result["result"].unique_id == address


async def test_address_can_be_corrected_after_the_warning(hass: HomeAssistant) -> None:
    result = await start_setup(hass)
    assert "add_anyway" not in result["data_schema"].schema
    result = await submit(hass, result, "11:22:33:44:55:99", name="Backyard grill")
    typed = {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}
    assert typed == {"address": "11:22:33:44:55:99", "add_anyway": None, "name": "Backyard grill"}
    # A tick does not count for another address: that gives a new warning.
    result = await submit(hass, result, "11:22:33:44:55:98", add_anyway=True)
    assert result["type"] == "form" and result["errors"] == {"address": "not_found"}
    typed = {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}
    assert typed["add_anyway"] is None
    result = await submit(hass, result, ADDRESS, discovery())
    assert result["type"] == "create_entry" and result["result"].unique_id == ADDRESS


async def test_list_shows_only_new_grills(hass: HomeAssistant) -> None:
    second = SimpleNamespace(address="11:22:33:44:55:77", name="Grill 2", manufacturer_data={0x0C4F: b""})
    added = SimpleNamespace(address="11:22:33:44:55:88", name="NCEU112233445588", manufacturer_data={})
    MockConfigEntry(domain=DOMAIN, unique_id=added.address, data={"address": added.address}).add_to_hass(hass)
    devices = (discovery(), second, added, LAMP)
    result = await start_setup(hass, *devices)
    options = result["data_schema"].schema["address"].config["options"]
    assert {option["value"]: option["label"] for option in options} == {
        ADDRESS: f"NCEUaabbccddeeff ({ADDRESS})",
        second.address: f"Grill 2 ({second.address})",
    }
    result = await submit(hass, result, second.address, *devices)
    assert result["type"] == "create_entry" and result["result"].unique_id == second.address


async def test_same_grill_cannot_be_added_twice(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={"address": ADDRESS}).add_to_hass(hass)
    result = await start_setup(hass)
    result = await submit(hass, result, ADDRESS.lower())
    assert result["type"] == "abort" and result["reason"] == "already_configured"


async def test_rename_keeps_connect_setting(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass, options={"connect_enabled": False})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"name": "Backyard grill"})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert entry.options == {"connect_enabled": False, "name": "Backyard grill", "dashboard": ""}
    assert entry.title == "Backyard grill"
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, ADDRESS)})
    assert device.name == "Backyard grill"


async def set_dashboard(hass: HomeAssistant, entry, **data) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], data)
    await hass.async_block_till_done()
    return result


def device_link(hass: HomeAssistant) -> str | None:
    return dr.async_get(hass).async_get_device(identifiers={(DOMAIN, ADDRESS)}).configuration_url


@pytest.mark.parametrize(
    "typed", ["/lovelace/grill", " lovelace/grill/ ", "http://homeassistant.local:8123/lovelace/grill?edit=1"]
)
async def test_link_to_dashboard(hass: HomeAssistant, mock_commands, typed: str) -> None:
    entry = await setup_grill(hass, options={"connect_enabled": False})
    assert device_link(hass) is None
    coordinator = entry.runtime_data
    assert (await set_dashboard(hass, entry, dashboard=typed))["type"] == "create_entry"
    assert device_link(hass) == "homeassistant://lovelace/grill"
    assert entry.options["connect_enabled"] is False
    assert entry.runtime_data is coordinator  # no reload, monitoring goes on

    # It stays after a restart, and is shown again in the form.
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert device_link(hass) == "homeassistant://lovelace/grill"
    result = await hass.config_entries.options.async_init(entry.entry_id)
    shown = {str(k): (k.description or {}).get("suggested_value") for k in result["data_schema"].schema}
    assert shown["dashboard"] == "/lovelace/grill"

    # Together with a new name, and cleared again.
    await set_dashboard(hass, entry, name="Backyard grill", dashboard="/grill-page")
    assert device_link(hass) == "homeassistant://grill-page"
    await set_dashboard(hass, entry)
    assert device_link(hass) is None and entry.title == "Backyard grill"


@pytest.mark.parametrize("typed", ["my grill", "javascript:alert(1)", "//", "ftp://x/y"])
async def test_wrong_dashboard_is_refused(hass: HomeAssistant, mock_commands, typed: str) -> None:
    entry = await setup_grill(hass)
    result = await set_dashboard(hass, entry, dashboard=typed)
    assert result["type"] == "form" and result["errors"] == {"dashboard": "invalid_dashboard"}
    assert device_link(hass) is None


class FakeDashboard:
    def __init__(self, content: dict | None, title: str | None = None) -> None:
        self.content, self.config = content, {"title": title} if title else None

    async def async_load(self, force: bool) -> dict:
        if self.content is None:
            raise HomeAssistantError("no config found")
        return self.content


async def test_pick_a_dashboard_page(hass: HomeAssistant, mock_commands) -> None:
    card = {"type": "custom:ninja-woodfire-card"}
    hass.data["lovelace"] = SimpleNamespace(dashboards={
        None: FakeDashboard({"views": [
            {"title": "Home", "path": "home"},
            {"cards": []},
            {"title": "Grill", "path": "grill", "sections": [{"cards": [card]}]},
        ]}),
        "garden": FakeDashboard({"views": [{"cards": [card]}]}, "Garden"),
        "made-up": FakeDashboard({"strategy": {"type": "map"}}, "Map"),
        "never-edited": FakeDashboard(None, "Energy"),
    })
    entry = await setup_grill(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    options = result["data_schema"].schema["dashboard"].config["options"]
    # Pages with the card first.
    assert [(option["value"], option["label"]) for option in options] == [
        ("/lovelace/grill", "Grill (/lovelace/grill)"),
        ("/garden/0", "Garden (/garden/0)"),
        ("/lovelace/home", "Home (/lovelace/home)"),
        ("/lovelace/1", "lovelace (/lovelace/1)"),
        ("/made-up", "Map (/made-up)"),
    ]
    for wrong in ("ninja", "/grill", "/lovelace/ninja", "/lovelace/3", "/never-edited"):
        result = await hass.config_entries.options.async_configure(result["flow_id"], {"dashboard": wrong})
        assert result["type"] == "form" and result["errors"] == {"dashboard": "unknown_dashboard"}
        assert "use_anyway" in result["data_schema"].schema
    assert device_link(hass) is None
    for good in ("/lovelace/grill", "/lovelace/2", "/lovelace", "/garden/0", "/made-up/anything"):
        assert (await set_dashboard(hass, entry, dashboard=good))["type"] == "create_entry"
        assert device_link(hass) == f"homeassistant:/{good}"
    assert (await set_dashboard(hass, entry))["type"] == "create_entry"
    assert device_link(hass) is None

    # An unknown page can be used after the warning; a tick counts only for that page.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "use_anyway" not in result["data_schema"].schema
    for data in ({"dashboard": "/other/a"}, {"dashboard": "/other/b", "use_anyway": True}):
        result = await hass.config_entries.options.async_configure(result["flow_id"], data)
        assert result["errors"] == {"dashboard": "unknown_dashboard"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"dashboard": "/other/b", "use_anyway": True}
    )
    await hass.async_block_till_done()
    assert result["type"] == "create_entry" and "use_anyway" not in entry.options
    assert device_link(hass) == "homeassistant://other/b"


# --------------------------------------------------------------- setup


async def test_setup_creates_all_entities(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    assert entry.state is ConfigEntryState.LOADED
    for domain, keys in ENTITY_KEYS.items():
        for key in keys:
            assert hass.states.get(eid(hass, domain, key)) is not None
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entities) == sum(len(k) for k in ENTITY_KEYS.values())


async def test_obsolete_entities_are_removed(hass: HomeAssistant, mock_commands) -> None:
    hass.config.components.add("bluetooth")
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, data={"address": ADDRESS, "name": "Ninja Woodfire"})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create("sensor", DOMAIN, f"{ADDRESS}_cook_progress", config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(old.entity_id) is None


async def test_remove_and_add_again(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN) == []
    assert er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id) == []

    again = await setup_grill(hass)
    await broadcast(hass, again, COOKING)
    assert state(hass, "sensor", "state") == "Cooking"
    assert len(er.async_entries_for_config_entry(er.async_get(hass), again.entry_id)) == sum(
        len(k) for k in ENTITY_KEYS.values()
    )


async def test_unload(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


# --------------------------------------------------------------- monitoring


async def test_cook_phases(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)

    await broadcast(hass, entry, IDLE)
    assert state(hass, "sensor", "state") == "Idle"
    assert state(hass, "binary_sensor", "connected") == STATE_ON
    assert state(hass, "sensor", "time_left") == STATE_UNKNOWN

    await broadcast(hass, entry, SMOKE_IGNITING)
    assert state(hass, "sensor", "state") == "Igniting"
    assert float(state(hass, "sensor", "preheat_progress")) == 37
    assert state(hass, "switch", "woodfire") == STATE_ON

    await broadcast(hass, entry, PREHEATING)
    assert state(hass, "sensor", "state") == "Preheating"
    assert float(state(hass, "sensor", "time_left")) == 30  # minutes by default
    assert state(hass, "switch", "woodfire") == STATE_OFF

    await broadcast(hass, entry, ADD_FOOD)
    assert state(hass, "sensor", "state") == "Add food"

    assert state(hass, "sensor", "preheat_progress") == STATE_UNKNOWN

    await broadcast(hass, entry, GrillBroadcast(**{**COOKING.__dict__, "lid_open": True, "phase": 8}))
    assert state(hass, "sensor", "state") == "Cooking"
    assert state(hass, "binary_sensor", "lid_open") == STATE_ON
    await broadcast(hass, entry, COOKING)
    assert state(hass, "sensor", "state") == "Cooking"
    assert state(hass, "binary_sensor", "lid_open") == STATE_OFF
    assert float(state(hass, "sensor", "time_left")) == 25
    assert state(hass, "select", "cook_mode_select") == "Grill"
    assert state(hass, "select", "grill_level") == "LO"
    # Grill has levels, not a free temperature.
    assert state(hass, "number", "cook_temperature") == STATE_UNAVAILABLE
    assert float(state(hass, "number", "cook_time")) == 30

    await broadcast(hass, entry, DONE)
    assert state(hass, "sensor", "state") == "Done"
    await broadcast(hass, entry, GrillBroadcast(mode=5, phase=0, message=7))  # "get food"
    assert state(hass, "sensor", "state") == "Done"


async def test_probe_cook_shows_no_cook_time(hass: HomeAssistant, mock_commands) -> None:
    """Broadcast of a Smoke probe cook, 26-12-2026: 36 is a progress in %."""
    entry = await setup_grill(hass)
    smoke = dict(
        power=7, mode=2, phase=4, progress=87, woodfire=True, probe_cook=True,
        time_left_s=1800, time_set_s=36, target_c=135, probe1_temp=25,
        probe1={"plugged": True, "active": True, "status": 2, "target": 70},
    )
    await broadcast(hass, entry, GrillBroadcast(**smoke))
    assert state(hass, "sensor", "state") == "Cooking"
    assert state(hass, "number", "cook_time") == STATE_UNKNOWN
    assert state(hass, "sensor", "time_left") == STATE_UNKNOWN
    # A change still sends a real time, never the percentage.
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=130)
    assert sent(mock_commands)[-1] == (2, 130, 1800, True)
    await broadcast(hass, entry, GrillBroadcast(**{**smoke, "time_left_s": 0}))
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=130)
    assert sent(mock_commands)[-1] == (2, 130, 1800, True)  # the plan's 30 minutes

    # Lid open while igniting: the cook goes on, so Stop still works.
    await broadcast(hass, entry, GrillBroadcast(**{**smoke, "phase": 8, "message": 3, "lid_open": True}))
    assert state(hass, "sensor", "state") == "Close lid"
    await call(hass, "button", "press", eid(hass, "button", "stop_cook"))
    assert sent(mock_commands)[-1] == (1, 0, 0, False)


async def test_grill_high_level_has_a_nine_bit_target(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(**{**COOKING.__dict__, "target_c": 265}))
    assert state(hass, "select", "grill_level") == "HI"


async def test_number_limits_follow_the_mode(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, ROAST)
    temp = hass.states.get(eid(hass, "number", "cook_temperature"))
    assert (temp.attributes["min"], temp.attributes["max"], temp.attributes["step"]) == (120, 220, 5)
    minutes = hass.states.get(eid(hass, "number", "cook_time"))
    assert (minutes.attributes["min"], minutes.attributes["max"]) == (1, 240)

    await broadcast(hass, entry, IDLE)
    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Dehydrate")
    temp = hass.states.get(eid(hass, "number", "cook_temperature"))
    assert (temp.attributes["min"], temp.attributes["max"]) == (40, 90)
    assert state(hass, "select", "grill_level") == STATE_UNAVAILABLE


async def test_grill_temperature_is_converted_from_fahrenheit(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)  # 400 °F
    temp = hass.states.get(eid(hass, "sensor", "oven_current_temp"))
    assert temp.attributes["unit_of_measurement"] == "°C"
    assert float(temp.state) == pytest.approx(204.4, abs=0.5)


async def test_temperatures_in_fahrenheit(hass: HomeAssistant, mock_commands) -> None:
    from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = await setup_grill(hass)
    await broadcast(hass, entry, ROAST)
    temp = hass.states.get(eid(hass, "number", "cook_temperature"))
    assert temp.attributes["unit_of_measurement"] == "°F"
    assert temp.attributes["min"] == pytest.approx(248) and temp.attributes["max"] == pytest.approx(428)
    # 400 °F = 204.4 °C; Roast goes in steps of 5, so the grill gets 205 °C.
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=400)
    assert sent(mock_commands)[-1][1] == 205
    await broadcast(hass, entry, IDLE)
    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Roast")
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=392)
    assert float(state(hass, "number", "cook_temperature")) == pytest.approx(392)  # 200 °C
    # Probe preset names show their temperature in °F too.
    await broadcast(hass, entry, GrillBroadcast(**{**IDLE.__dict__, "probe1": {"plugged": True}}))
    await call(hass, "select", "select_option", eid(hass, "select", "probe1_preset"), option="Beef Medium (127 °F)")
    assert state(hass, "select", "probe1_preset") == "Beef Medium (127 °F)"


async def test_probes(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(
        **{**COOKING.__dict__, "probe1_temp": 45,
           "probe2_temp": 12,
           "probe1": {"plugged": True, "active": True, "target": 63},
           "probe2": {"plugged": True, "active": True, "preset": True, "food": 1, "doneness": 4}}
    ))
    assert state(hass, "binary_sensor", "probe1_plugged") == STATE_ON
    assert state(hass, "binary_sensor", "probe2_plugged") == STATE_ON
    assert float(state(hass, "sensor", "probe1_temp")) == 45
    assert float(state(hass, "number", "probe1_target_temp")) == 63
    assert state(hass, "select", "probe1_preset") == "Manual"
    assert float(state(hass, "sensor", "probe2_temp")) == 12
    # A food/doneness preset: the target comes from the preset table.
    assert float(state(hass, "number", "probe2_target_temp")) == 53
    assert state(hass, "select", "probe2_preset") == "Beef Medium (53 °C)"


async def test_probe_controls_need_the_probe(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    assert state(hass, "number", "probe1_target_temp") == STATE_UNAVAILABLE
    assert state(hass, "select", "probe1_preset") == STATE_UNAVAILABLE


async def test_unknown_probe_preset(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(
        **{**COOKING.__dict__,
           "probe1": {"plugged": True, "active": True, "preset": True, "food": 7}}
    ))
    assert state(hass, "select", "probe1_preset") == STATE_UNKNOWN


async def test_set_probe_during_cook(hass: HomeAssistant, mock_commands) -> None:
    from custom_components.ninja_woodfire.gatt_crypto import NO_PROBE, ProbeCommand
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(
        **{**ROAST.__dict__, "probe1": {"plugged": True}}
    ))
    await call(hass, "select", "select_option", eid(hass, "select", "probe1_preset"), option="Beef Medium (53 °C)")
    assert sent(mock_commands)[-1] == (5, 180, 1500, False)  # the cook itself is kept
    assert sent_probes(mock_commands)[-1] == (
        ProbeCommand(target_c=53, preset=True, food=1, doneness=4), NO_PROBE,
    )
    await call(hass, "number", "set_value", eid(hass, "number", "probe1_target_temp"), value=60)
    assert sent_probes(mock_commands)[-1] == (ProbeCommand(target_c=60), NO_PROBE)


async def test_probe_target_kept_when_cook_changes(hass: HomeAssistant, mock_commands) -> None:
    from custom_components.ninja_woodfire.gatt_crypto import NO_PROBE, ProbeCommand
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(
        **{**ROAST.__dict__, "probe1": {"plugged": True, "active": True, "target": 60}}
    ))
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=200)
    assert sent_probes(mock_commands)[-1] == (ProbeCommand(target_c=60), NO_PROBE)


async def test_idle_probe_target_goes_with_start(hass: HomeAssistant, mock_commands) -> None:
    from custom_components.ninja_woodfire.gatt_crypto import NO_PROBE, ProbeCommand
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(probe1={"plugged": True}))
    await call(hass, "number", "set_value", eid(hass, "number", "probe1_target_temp"), value=65)
    assert sent(mock_commands) == []
    assert state(hass, "select", "probe1_preset") == "Manual"
    await call(hass, "button", "press", eid(hass, "button", "start_cook"))
    assert sent_probes(mock_commands)[-1] == (ProbeCommand(target_c=65), NO_PROBE)


async def test_manual_probe_target_range(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(probe1={"plugged": True}))
    with pytest.raises(Exception):
        await call(hass, "number", "set_value", eid(hass, "number", "probe1_target_temp"), value=120)


async def out_of_range(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """No broadcasts for a long time."""
    entry.runtime_data._last_seen_monotonic -= 1000
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


READINGS = [
    ("sensor", "oven_current_temp"), ("sensor", "time_left"), ("sensor", "preheat_progress"),
    ("sensor", "probe1_temp"), ("binary_sensor", "lid_open"), ("binary_sensor", "probe1_plugged"),
]


async def test_no_old_values_when_the_grill_is_gone(hass: HomeAssistant, mock_commands, caplog) -> None:
    caplog.set_level("INFO")
    probe = GrillBroadcast(**{**COOKING.__dict__, "probe1": {"plugged": True}, "probe1_temp": 41})
    entry = await setup_grill(hass)
    # Nothing received yet.
    assert all(state(hass, *r) == STATE_UNAVAILABLE for r in READINGS)
    assert "is gone" not in caplog.text

    await broadcast(hass, entry, probe)
    assert not any(state(hass, *r) == STATE_UNAVAILABLE for r in READINGS)
    for _ in range(2):  # logged once
        await out_of_range(hass, entry)
    assert all(state(hass, *r) == STATE_UNAVAILABLE for r in READINGS)
    assert state(hass, "switch", "connect_enabled") == STATE_ON
    assert caplog.text.count("Ninja Woodfire is gone") == 1

    await broadcast(hass, entry, probe)
    assert state(hass, "sensor", "probe1_temp") == "41"
    assert caplog.text.count("Ninja Woodfire is back") == 1

    # Switched off but plugged in: it still broadcasts, so its values are real.
    await broadcast(hass, entry, GrillBroadcast(power=3))
    assert state(hass, "sensor", "state") == "Off"
    assert state(hass, "binary_sensor", "lid_open") == STATE_OFF


async def test_reconnect_with_the_blueprint(hass: HomeAssistant, mock_commands, freezer) -> None:
    """A grill that drops out and comes back does not repeat "food ready"."""
    from .test_blueprint_automations import INPUTS, _phone, automation

    entry = await setup_grill(hass)
    grill = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, ADDRESS)}).id
    ready: list[str] = []

    def on_sent(event) -> None:
        if event.data["msg"] != "clear_notification" and "food_ready" in event.data["tag"]:
            ready.append(event.data["tag"])

    hass.bus.async_listen("fired", on_sent)
    at_target = GrillBroadcast(
        mode=5, phase=5, probe_cook=True, target_c=180, probe1_temp=61,
        probe1={"plugged": True, "active": True, "target": 60},
    )
    await broadcast(hass, entry, GrillBroadcast(**{**at_target.__dict__, "probe1_temp": 50}))
    with patch.dict(INPUTS, {"grill": grill, "notify_device": _phone(hass, "Pixel 7a")}):
        config = automation("all")
    assert await async_setup_component(hass, "automation", {"automation": [config]})
    await hass.async_block_till_done()

    freezer.tick(60)
    await broadcast(hass, entry, at_target)
    assert len(ready) == 1
    freezer.tick(180)
    await out_of_range(hass, entry)
    assert state(hass, "sensor", "probe1_temp") == STATE_UNAVAILABLE
    freezer.tick(180)
    await broadcast(hass, entry, at_target)
    assert state(hass, "sensor", "probe1_temp") == "61"
    assert len(ready) == 1


async def test_halves_that_arrive_apart(hass: HomeAssistant, mock_commands, freezer) -> None:
    entry = await setup_grill(hass)
    coordinator = entry.runtime_data
    half1, half2 = COOKING.halves()
    for first, second in ((half1, half2), (half2, half1)):
        await out_of_range(hass, entry)
        assert state(hass, "sensor", "state") == "Off"
        coordinator._on_single_half(first)
        coordinator._on_single_half(second)
        await hass.async_block_till_done()
        assert state(hass, "sensor", "state") == "Cooking"

    # Too far apart, or not a half at all: not used.
    await out_of_range(hass, entry)
    coordinator._on_single_half(half1)
    freezer.tick(6)
    coordinator._on_single_half(half2)
    coordinator._on_single_half(b"short")
    coordinator._on_halves(b"short", half2)
    await hass.async_block_till_done()
    assert state(hass, "sensor", "state") == "Off"

    # Ignored while Connect is off.
    coordinator.async_set_connect_enabled(False)
    coordinator.async_set_connect_enabled(False)
    coordinator._on_single_half(half1)
    assert not coordinator._half_buffer


async def test_card_is_served(hass: HomeAssistant, mock_commands) -> None:
    from custom_components.ninja_woodfire import frontend

    hass.config.components.add("frontend")
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_js:
        await frontend.async_setup_frontend(hass)
    paths = {p.url_path: p.path for p in hass.http.async_register_static_paths.await_args.args[0]}
    assert Path(paths["/ninja_woodfire/ninja-woodfire-card.js"]).is_file()
    assert Path(paths["/ninja_woodfire/brand"], "icon@2x.png").is_file()
    assert add_js.call_args.args[1].startswith("/ninja_woodfire/ninja-woodfire-card.js?v=")

    connection = MagicMock()
    frontend.ws_grills(hass, connection, {"id": 7, "type": WS_GRILLS})
    connection.send_result.assert_called_once_with(7, [])


async def test_probe_selects_off_manual_and_preset(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(probe1={"plugged": True}))
    select = eid(hass, "select", "probe1_preset")
    for option in ("Beef Medium (53 °C)", "Manual", "Off"):
        await call(hass, "select", "select_option", select, option=option)
        assert hass.states.get(select).state == option


async def test_grill_out_of_range_shows_off(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    await out_of_range(hass, entry)
    assert state(hass, "sensor", "state") == "Off"
    assert state(hass, "binary_sensor", "connected") == STATE_OFF
    assert state(hass, "button", "start_cook") == STATE_UNAVAILABLE


async def test_connect_switch(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    await call(hass, "switch", "turn_off", eid(hass, "switch", "connect_enabled"))
    await hass.async_block_till_done()
    assert entry.options["connect_enabled"] is False
    assert state(hass, "sensor", "state") == "Off"
    assert state(hass, "binary_sensor", "connected") == STATE_OFF
    assert state(hass, "number", "cook_temperature") == STATE_UNAVAILABLE
    # Broadcasts are ignored while off.
    await broadcast(hass, entry, IDLE)
    assert state(hass, "sensor", "state") == "Off"

    await call(hass, "switch", "turn_on", eid(hass, "switch", "connect_enabled"))
    await broadcast(hass, entry, IDLE)
    assert state(hass, "sensor", "state") == "Idle"


async def test_passive_scanning_repair_issue(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    half1, _ = COOKING.halves()
    for _ in range(30):
        entry.runtime_data._half_buffer.clear()
        entry.runtime_data._on_single_half(half1)
    issue_id = f"passive_scanning_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    await broadcast(hass, entry, COOKING)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_diagnostics_hide_the_address(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["parsed"]["state"] == "Cooking"
    text = repr(diag).lower()
    assert "aa bb cc dd ee ff" not in text and "aabbccddeeff" not in text


# --------------------------------------------------------------- control


async def test_idle_settings_only_prepare_the_next_cook(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)

    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Smoke")
    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=120)
    await call(hass, "number", "set_value", eid(hass, "number", "cook_time"), value=240)
    assert sent(mock_commands) == []
    assert state(hass, "select", "cook_mode_select") == "Smoke"
    assert float(state(hass, "number", "cook_temperature")) == 120
    assert state(hass, "switch", "woodfire") == STATE_ON  # Smoke always uses woodfire

    await call(hass, "button", "press", eid(hass, "button", "start_cook"))
    assert sent(mock_commands) == [(2, 120, 240 * 60, True)]


async def test_skip_preheat(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    assert state(hass, "button", "skip_preheat") == STATE_UNAVAILABLE
    await broadcast(hass, entry, COOKING)
    assert state(hass, "button", "skip_preheat") == STATE_UNAVAILABLE
    await broadcast(hass, entry, PREHEATING)
    await call(hass, "button", "press", eid(hass, "button", "skip_preheat"))
    # The running cook is sent again, unchanged, with skip_preheat set.
    assert sent(mock_commands) == [(1, 204, 1800, False)]
    assert mock_commands.await_args_list[-1].args[6] is True


async def test_smoke_gives_back_the_woodfire_choice(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    assert state(hass, "switch", "woodfire") == STATE_OFF  # off by default
    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Smoke")
    assert state(hass, "switch", "woodfire") == STATE_ON
    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Roast")
    assert state(hass, "switch", "woodfire") == STATE_OFF
    # Turned on by hand, it stays on when switching between other modes.
    await call(hass, "switch", "turn_on", eid(hass, "switch", "woodfire"))
    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Bake")
    assert state(hass, "switch", "woodfire") == STATE_ON
    # Also after a visit to Smoke (choosing Smoke twice changes nothing).
    for option in ("Smoke", "Smoke", "Grill"):
        await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option=option)
        assert state(hass, "switch", "woodfire") == STATE_ON


async def test_changes_during_cook_are_sent(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, ROAST)

    await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=200)
    assert sent(mock_commands)[-1] == (5, 200, 1500, False)  # keeps the time left

    await call(hass, "select", "select_option", eid(hass, "select", "cook_mode_select"), option="Bake")
    assert sent(mock_commands)[-1] == (4, 180, 1500, False)

    await call(hass, "number", "set_value", eid(hass, "number", "cook_time"), value=45)
    assert sent(mock_commands)[-1] == (5, 180, 45 * 60, False)

    await broadcast(hass, entry, COOKING)
    await call(hass, "select", "select_option", eid(hass, "select", "grill_level"), option="MED")
    assert sent(mock_commands)[-1] == (1, 235, 1500, False)


async def test_refusals(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    with pytest.raises(HomeAssistantError):
        await call(hass, "button", "press", eid(hass, "button", "stop_cook"))

    await broadcast(hass, entry, COOKING)
    with pytest.raises(HomeAssistantError):
        await call(hass, "button", "press", eid(hass, "button", "start_cook"))
    assert sent(mock_commands) == []


async def test_woodfire_change_refused_during_cook(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    await call(hass, "button", "press", eid(hass, "button", "start_cook"))  # known woodfire: off
    await broadcast(hass, entry, COOKING)
    assert state(hass, "switch", "woodfire") == STATE_OFF
    with pytest.raises(HomeAssistantError):
        await call(hass, "switch", "turn_on", eid(hass, "switch", "woodfire"))
    assert len(sent(mock_commands)) == 1


async def test_stop_cook(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    await call(hass, "button", "press", eid(hass, "button", "stop_cook"))
    assert sent(mock_commands) == [(STOP_MODE, 0, 0, False)]


async def test_power_on_when_off(hass: HomeAssistant, mock_commands) -> None:
    """Off but plugged in: still broadcasting, State Off, Power On wakes it."""
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(power=3))
    assert state(hass, "sensor", "state") == "Off"
    assert state(hass, "binary_sensor", "connected") == STATE_OFF
    await call(hass, "button", "press", eid(hass, "button", "power_on"))
    assert sent(mock_commands) == [(STOP_MODE, 0, 0, False)]

    with pytest.raises(HomeAssistantError):  # starting needs Power On first
        await call(hass, "button", "press", eid(hass, "button", "start_cook"))

    await broadcast(hass, entry, IDLE)
    with pytest.raises(HomeAssistantError):
        await call(hass, "button", "press", eid(hass, "button", "power_on"))
    assert len(sent(mock_commands)) == 1


async def test_woodfire_switch_shows_the_grill(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    assert state(hass, "switch", "woodfire") == STATE_OFF
    await broadcast(hass, entry, GrillBroadcast(**{**COOKING.__dict__, "woodfire": True}))
    assert state(hass, "switch", "woodfire") == STATE_ON


async def test_bluetooth_failure_is_reported(hass: HomeAssistant, mock_commands) -> None:
    from custom_components.ninja_woodfire.control import ControlNotReady

    entry = await setup_grill(hass)
    await broadcast(hass, entry, ROAST)
    mock_commands.side_effect = ControlNotReady("Could not connect to the grill.")
    with pytest.raises(HomeAssistantError):
        await call(hass, "number", "set_value", eid(hass, "number", "cook_temperature"), value=200)


# --------------------------------------------------------------- start_cook action


async def test_start_cook_action(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    await hass.services.async_call(
        DOMAIN, "start_cook",
        {"mode": "dehydrate", "temperature": 50, "duration": 55, "woodfire": False},
        blocking=True,
    )
    assert sent(mock_commands) == [(7, 50, 55 * 60, False)]
    # The values become the settings of the control entities.
    assert state(hass, "select", "cook_mode_select") == "Dehydrate"


async def test_start_cook_action_smoke_uses_woodfire(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    await hass.services.async_call(
        DOMAIN, "start_cook", {"mode": "smoke", "temperature": 55, "duration": 240}, blocking=True
    )
    assert sent(mock_commands) == [(2, 55, 240 * 60, True)]


async def test_start_cook_action_with_device_id(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, ADDRESS)})
    await hass.services.async_call(
        DOMAIN, "start_cook",
        {"device_id": device.id, "mode": "grill", "temperature": 235, "duration": 10},
        blocking=True,
    )
    assert sent(mock_commands) == [(1, 235, 600, False)]

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "start_cook",
            {"device_id": "not-a-grill", "mode": "grill", "temperature": 200, "duration": 10},
            blocking=True,
        )


@pytest.mark.parametrize(
    "data",
    [
        {"mode": "grill", "temperature": 300, "duration": 10},
        {"mode": "grill", "temperature": 200, "duration": 0},
        {"mode": "pizza", "temperature": 200, "duration": 10},
        {"temperature": 200, "duration": 10},
    ],
)
async def test_start_cook_action_rejects_invalid_values(hass: HomeAssistant, mock_commands, data) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(DOMAIN, "start_cook", data, blocking=True)
    assert sent(mock_commands) == []


async def test_start_cook_action_checks_the_mode_limits(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, IDLE)
    for data in (
        {"mode": "grill", "temperature": 200, "duration": 10},  # not LO/MED/HI
        {"mode": "dehydrate", "temperature": 120, "duration": 60},  # max 90 °C
        {"mode": "reheat", "temperature": 150, "duration": 90},  # max 60 min
        {"mode": "smoke", "temperature": 120, "duration": 60, "woodfire": False},
    ):
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(DOMAIN, "start_cook", data, blocking=True)
    assert sent(mock_commands) == []


async def test_start_cook_action_refused_while_cooking(hass: HomeAssistant, mock_commands) -> None:
    entry = await setup_grill(hass)
    await broadcast(hass, entry, COOKING)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            DOMAIN, "start_cook", {"mode": "grill", "temperature": 200, "duration": 10}, blocking=True
        )


async def test_turn_food_state(hass: HomeAssistant, mock_commands) -> None:
    """The grill's "flip" message (code 4) halfway through the cook."""
    entry = await setup_grill(hass)
    await broadcast(hass, entry, GrillBroadcast(**{**COOKING.__dict__, "message": 4}))
    assert state(hass, "sensor", "state") == "Turn food"
    # Still a running cook: changes are sent straight away.
    await call(hass, "number", "set_value", eid(hass, "number", "cook_time"), value=20)
    assert len(sent(mock_commands)) == 1


async def test_card_finds_entities_whatever_their_ids(hass: HomeAssistant, mock_commands) -> None:
    """The dashboard card gets each grill's entities by key, not by entity ID."""
    entry = await setup_grill(hass)
    ent_reg = er.async_get(hass)
    cook_mode = ent_reg.async_get_entity_id("select", DOMAIN, f"{ADDRESS}_cook_mode_select")
    ent_reg.async_update_entity(cook_mode, new_entity_id="select.my_bbq_mode")
    probe2 = ent_reg.async_get_entity_id("number", DOMAIN, f"{ADDRESS}_probe2_target_temp")
    ent_reg.async_update_entity(probe2, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()

    assert WS_GRILLS in hass.data["websocket_api"]
    [grill] = grills(hass)
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, ADDRESS)})
    assert grill["device_id"] == device.id
    assert grill["name"] == "Ninja Woodfire"
    entities = grill["entities"]
    assert entities["cook_mode_select"] == "select.my_bbq_mode"
    assert entities["state"] == ent_reg.async_get_entity_id("sensor", DOMAIN, f"{ADDRESS}_state")
    assert "probe2_target_temp" not in entities  # disabled
    expected = {k for keys in ENTITY_KEYS.values() for k in keys} - {"probe2_target_temp"}
    assert set(entities) == expected
    assert entry.state is ConfigEntryState.LOADED


async def test_old_repair_issues_are_removed(hass: HomeAssistant, mock_commands) -> None:
    """Up to 0.10.0 the id held the address, and showed up in the diagnostics."""
    ir.async_create_issue(
        hass, DOMAIN, f"passive_scanning_{ADDRESS}", is_fixable=False,
        severity=ir.IssueSeverity.WARNING, translation_key="passive_scanning",
    )
    await setup_grill(hass)
    assert not [key for key in ir.async_get(hass).issues if key[0] == DOMAIN]
