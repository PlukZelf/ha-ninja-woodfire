"""Dashboard card that ships with the integration.

The card asks Home Assistant which entities belong to each grill (by their
fixed unique IDs), so it works whatever the entity IDs are called.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration

from .const import CONF_ADDRESS, DOMAIN

CARD_FILE = Path(__file__).parent / "frontend" / "ninja-woodfire-card.js"
CARD_URL = f"/{DOMAIN}/ninja-woodfire-card.js"
BRAND_DIR = Path(__file__).parent / "brand"
BRAND_URL = f"/{DOMAIN}/brand"
WS_GRILLS = f"{DOMAIN}/grills"


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve the card, load it on every dashboard and register its API."""
    websocket_api.async_register_command(hass, ws_grills)

    if hass.http is None or "frontend" not in hass.config.components:
        return
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    integration = await async_get_integration(hass, DOMAIN)
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(CARD_URL, str(CARD_FILE), False),
            # The card shows the integration's icon next to its title.
            StaticPathConfig(BRAND_URL, str(BRAND_DIR), True),
        ]
    )
    # The version in the URL makes browsers fetch the new card after an update.
    add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")


def grills(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Each grill with its entities, keyed by the entity's fixed key."""
    ent_reg = er.async_get(hass)
    dev_reg = dr.async_get(hass)
    result = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        address = entry.data.get(CONF_ADDRESS) or entry.unique_id
        prefix = f"{address}_"
        entities: dict[str, str] = {}
        device_id = None
        for entity in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            if entity.disabled_by or not entity.unique_id.startswith(prefix):
                continue
            entities[entity.unique_id.removeprefix(prefix)] = entity.entity_id
            device_id = device_id or entity.device_id
        device = dev_reg.async_get(device_id) if device_id else None
        result.append(
            {
                "device_id": device_id,
                "name": (device.name_by_user or device.name) if device else entry.title,
                "entities": entities,
            }
        )
    return result


@websocket_api.websocket_command({vol.Required("type"): WS_GRILLS})
@callback
def ws_grills(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    connection.send_result(msg["id"], grills(hass))
