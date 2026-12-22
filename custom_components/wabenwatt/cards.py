"""Serves the dashboard cards (built from frontend/ in the repository)."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN, INTEGRATION_VERSION

_FILE = Path(__file__).parent / "frontend" / "wabenwatt-cards.js"
CARDS_URL = f"/{DOMAIN}/wabenwatt-cards.js"


async def async_register_cards(hass: HomeAssistant) -> None:
    """Make the cards available on every dashboard."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(_FILE), cache_headers=True)]
    )
    # The version busts the browser cache after an update.
    add_extra_js_url(hass, f"{CARDS_URL}?v={INTEGRATION_VERSION}")
