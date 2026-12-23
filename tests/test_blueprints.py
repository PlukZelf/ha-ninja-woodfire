"""The notification blueprints load and validate as Home Assistant blueprints."""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
from homeassistant.util.yaml import load_yaml

BLUEPRINT_DIR = Path(__file__).parent.parent / "blueprints" / "automation" / "ninja_woodfire"
BLUEPRINTS = sorted(BLUEPRINT_DIR.glob("*.yaml"))


def test_blueprints_present() -> None:
    assert {p.name for p in BLUEPRINTS} == {"add_food.yaml", "turn_food.yaml", "food_ready.yaml"}


@pytest.mark.parametrize("path", BLUEPRINTS, ids=lambda p: p.name)
def test_blueprint_is_valid(path: Path) -> None:
    blueprint = Blueprint(
        load_yaml(path), expected_domain="automation", schema=BLUEPRINT_SCHEMA
    )
    # Every !input used in the automation body is declared.
    assert blueprint.validate() is None
    assert blueprint.metadata["source_url"].endswith(f"/blueprints/automation/ninja_woodfire/{path.name}")
    assert "notify_device" in blueprint.inputs
