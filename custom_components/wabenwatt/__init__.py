"""The Wabenwatt integration: reports devices to wabenwatt.de and shows the
hexes they lie in."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import CONF_HEX, CONF_SITE_ID, DOMAIN
from .coordinator import (
    STATUS_OK,
    ReporterState,
    WabenwattCoordinator,
    pop_pending_report,
)
from .hub import (
    HubRuntime,
    async_entry_removed,
    async_setup_hub,
    async_track_place,
    is_hub,
)

PLATFORMS: list[Platform] = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# A device entry runs a reporter, the hub entry one coordinator per hex.
type WabenwattConfigEntry = ConfigEntry[WabenwattCoordinator | HubRuntime]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the dashboard cards once, if this installation has a UI."""
    if "frontend" in hass.config.components:
        # Imported here: the module needs the frontend's own packages.
        from .cards import async_register_cards

        await async_register_cards(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WabenwattConfigEntry) -> bool:
    """Start reporting for one device, or showing the hexes."""
    if is_hub(entry):
        entry.runtime_data = await async_setup_hub(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True

    coordinator = WabenwattCoordinator(hass, entry)
    # The config/options flow just validated the token and sensors with a
    # real report of its own; reuse it instead of sending a second one
    # (coordinator.stash_first_report/pop_pending_report — avoids tripping
    # the server's 25s minimum report interval right after setup).
    pending = pop_pending_report(hass, entry.unique_id)
    if pending is not None:
        reading, at = pending
        coordinator.async_set_updated_data(
            ReporterState(status=STATUS_OK, last_report_at=at, last_reading=reading)
        )
    else:
        await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _reload_on_changes(entry)
    await async_track_place(hass, entry)
    return True


def _reload_on_changes(entry: WabenwattConfigEntry) -> None:
    """Reload when the user changed something. The place is looked up by the
    integration itself; a reload for it would only cost an extra report."""

    def relevant() -> tuple[str, dict[str, Any], dict[str, Any]]:
        data = {
            k: v for k, v in entry.data.items() if k not in (CONF_SITE_ID, CONF_HEX)
        }
        return entry.title, data, dict(entry.options)

    loaded_with = relevant()

    async def updated(hass: HomeAssistant, _entry: ConfigEntry) -> None:
        if relevant() != loaded_with:
            await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(updated))


async def async_unload_entry(hass: HomeAssistant, entry: WabenwattConfigEntry) -> bool:
    """Stop one entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: WabenwattConfigEntry) -> None:
    """Keep the hexes in line with the devices that are left."""
    await async_entry_removed(hass, entry)
