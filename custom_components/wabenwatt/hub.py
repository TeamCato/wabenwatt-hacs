"""The hub entry: the hexes of all configured devices, independent of each.

It is created by itself as soon as the first device knows its hex and goes
away with the last device. Whoever deletes it keeps it deleted; the add dialog
brings it back.
"""

from __future__ import annotations

from datetime import datetime

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import (
    CONF_HEX,
    CONF_SOURCE_TYPE,
    CONTEXT_INTERVAL,
    DOMAIN,
    SOURCE_TYPE_HEX,
)
from .context import WabenwattContextCoordinator
from .places import async_ensure_places, device_entries, known_places

_HEX_PREFIX = "hex_"
# Devices of 0.7.0 and 0.7.1, one per site below a reporting device's entry.
_OLD_SITE_PREFIX = "site_"

type HubRuntime = dict[str, WabenwattContextCoordinator]


def hex_identifier(place: str) -> tuple[str, str]:
    """Registry identifier of the device of one hex."""
    return (DOMAIN, f"{_HEX_PREFIX}{place}")


def is_hub(entry: ConfigEntry) -> bool:
    return entry.data.get(CONF_SOURCE_TYPE) == SOURCE_TYPE_HEX


def hub_entry(hass: HomeAssistant) -> ConfigEntry | None:
    return next(filter(is_hub, hass.config_entries.async_entries(DOMAIN)), None)


async def async_setup_hub(hass: HomeAssistant, entry: ConfigEntry) -> HubRuntime:
    """One coordinator per hex; hexes no device lies in any more are dropped."""
    await async_ensure_places(hass)
    places = known_places(hass)
    _remove_devices(
        hass, entry, _HEX_PREFIX, keep={hex_identifier(place) for place in places}
    )
    runtime = {
        place: WabenwattContextCoordinator(hass, entry, place)
        for place in sorted(places)
    }
    for coordinator in runtime.values():
        # Not first_refresh: an outage only leaves the entities unavailable
        # until the next poll.
        await coordinator.async_refresh()
    return runtime


async def async_track_place(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Bring the hub in line with a device entry that was just set up."""
    _remove_devices(hass, entry, _OLD_SITE_PREFIX, keep=set())
    await async_ensure_places(hass)
    await async_sync_hub(hass)

    async def _retry(_now: datetime) -> None:
        # First start without internet: ask until the hex is known once.
        if CONF_HEX not in entry.data:
            await async_ensure_places(hass)
            await async_sync_hub(hass)

    entry.async_on_unload(async_track_time_interval(hass, _retry, CONTEXT_INTERVAL))


async def async_sync_hub(hass: HomeAssistant) -> None:
    """Create, reload or remove the hub so it shows exactly the known hexes."""
    hub = hub_entry(hass)
    if hub is None:
        if known_places(hass) and not await _dismissed_store(hass).async_load():
            # A second flow for the same unique id aborts by itself.
            hass.async_create_task(
                hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": SOURCE_IMPORT}, data={}
                )
            )
    elif not device_entries(hass):
        await hass.config_entries.async_remove(hub.entry_id)
    elif hub.state is ConfigEntryState.LOADED and set(hub.runtime_data) != known_places(
        hass
    ):
        hass.config_entries.async_schedule_reload(hub.entry_id)


async def async_entry_removed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """React to a deleted entry, whichever kind it was."""
    if not is_hub(entry):
        await async_sync_hub(hass)
    elif device_entries(hass):
        # Deleted by hand: do not bring it back at the next start.
        await _dismissed_store(hass).async_save(True)


async def async_allow_hub(hass: HomeAssistant) -> None:
    """The user added the hexes again after deleting them."""
    await _dismissed_store(hass).async_remove()


def _dismissed_store(hass: HomeAssistant) -> Store[bool]:
    return Store(hass, 1, f"{DOMAIN}.hex_dismissed")


@callback
def _remove_devices(
    hass: HomeAssistant, entry: ConfigEntry, prefix: str, keep: set[tuple[str, str]]
) -> None:
    """Drop an entry's devices with this identifier prefix, entities included."""
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if any(
            i[0] == DOMAIN and i[1].startswith(prefix) and i not in keep
            for i in device.identifiers
        ):
            registry.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )
