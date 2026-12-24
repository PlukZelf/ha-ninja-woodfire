"""The notification blueprint loads and validates as a Home Assistant blueprint."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.util.yaml import load_yaml

BLUEPRINT_DIR = Path(__file__).parent.parent / "blueprints" / "automation" / "ninja_woodfire"
PATH = BLUEPRINT_DIR / "grill_notifications.yaml"


def test_only_the_general_blueprint_is_present() -> None:
    assert {p.name for p in BLUEPRINT_DIR.glob("*.yaml")} == {"grill_notifications.yaml"}


def test_blueprint_is_valid() -> None:
    blueprint = Blueprint(load_yaml(PATH), expected_domain="automation", schema=BLUEPRINT_SCHEMA)
    # Every !input used in the automation body is declared (also inside sections).
    assert blueprint.validate() is None
    assert blueprint.metadata["source_url"].endswith(
        "/blueprints/automation/ninja_woodfire/grill_notifications.yaml"
    )
    inputs = blueprint.inputs
    for name in ("grill", "notify_device", "notifications", "turn_at_percent", "ready_on"):
        assert name in inputs


def test_all_notifications_on_by_default() -> None:
    notifications = load_yaml(PATH)["blueprint"]["input"]["notifications"]
    options = [o["value"] for o in notifications["selector"]["select"]["options"]]
    assert notifications["selector"]["select"]["multiple"] is True
    assert options == ["connected", "add_food", "turn_food", "food_ready"]
    assert notifications["default"] == options

