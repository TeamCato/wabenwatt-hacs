"""The dashboard cards are served and announced to the frontend."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock, patch

from homeassistant.core import HomeAssistant

from custom_components.wabenwatt import async_setup
from custom_components.wabenwatt.const import INTEGRATION_VERSION


async def test_registers_the_bundle(hass: HomeAssistant) -> None:
    hass.config.components.add("frontend")
    hass.http = Mock(async_register_static_paths=AsyncMock())

    with patch("custom_components.wabenwatt.cards.add_extra_js_url") as add_url:
        assert await async_setup(hass, {})

    (configs,) = hass.http.async_register_static_paths.await_args.args
    assert configs[0].url_path == "/wabenwatt/wabenwatt-cards.js"
    with open(configs[0].path, encoding="utf-8") as bundle:
        assert "wabenwatt-hex-card" in bundle.read()
    add_url.assert_called_once_with(
        hass, f"/wabenwatt/wabenwatt-cards.js?v={INTEGRATION_VERSION}"
    )


async def test_does_nothing_without_a_frontend(hass: HomeAssistant) -> None:
    with patch("homeassistant.components.frontend.add_extra_js_url") as add_url:
        assert await async_setup(hass, {})
    add_url.assert_not_called()
