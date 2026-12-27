"""The dashboard pages of this Home Assistant, to pick one in the options."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

_CARD = "custom:ninja-woodfire-card"
_DEFAULT = "lovelace"


class DashboardPages:
    """Pages of all dashboards, as paths such as /lovelace/grill."""

    def __init__(self, dashboards: dict[str, tuple[str, list[dict[str, Any]]]]) -> None:
        self._known: set[str] = set()
        # Dashboards that build their pages themselves; those are not known here.
        self._generated: set[str] = set()
        with_card: dict[str, str] = {}
        others: dict[str, str] = {}
        for url, (title, views) in dashboards.items():
            self._known.add(f"/{url}")
            if not views:
                self._generated.add(url)
                others[f"/{url}"] = f"{title} (/{url})"
            for index, view in enumerate(views):
                # Home Assistant uses the position of a page without a name.
                path = f"/{url}/{view.get('path') or index}"
                self._known |= {path, f"/{url}/{index}"}
                group = with_card if _CARD in str(view) else others
                group[path] = f"{view.get('title') or title} ({path})"
        self.labels = {**with_card, **others}

    def exists(self, path: str) -> bool:
        """Whether the page exists; True when no dashboard is known at all."""
        return (
            not self._known
            or path in self._known
            or path.split("/")[1] in self._generated
        )


async def async_get_pages(hass: HomeAssistant) -> DashboardPages:
    """Read the dashboards; those that cannot be read are left out."""
    found: dict[str, tuple[str, list[dict[str, Any]]]] = {}
    dashboards = getattr(hass.data.get("lovelace"), "dashboards", {})
    for url_path, dashboard in dashboards.items():
        try:
            config = await dashboard.async_load(False)
        except HomeAssistantError:
            continue  # never edited, so without a card
        url = url_path or _DEFAULT
        title = (dashboard.config or {}).get("title") or config.get("title") or url
        views = [view for view in config.get("views") or [] if isinstance(view, dict)]
        found[url] = (title, views)
    return DashboardPages(found)
