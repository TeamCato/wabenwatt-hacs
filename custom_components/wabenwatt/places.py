"""Which hexes the configured devices lie in.

Every device is its own config entry, and several devices or sites can share a
hex. The hub entry (hub.py) shows each hex once.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import WabenwattClient, WabenwattError
from .const import CONF_HEX, CONF_SITE_ID, CONF_SOURCE_TYPE, DOMAIN, SOURCE_TYPE_HEX

_LOGGER = logging.getLogger(__name__)

_PLACES = "wabenwatt_places"


@dataclass
class _Places:
    """Serialises the lookups and remembers the hex of every site asked since
    Home Assistant started (None = not published)."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    hex_by_site: dict[str, str | None] = field(default_factory=dict)


async def async_ensure_places(hass: HomeAssistant) -> None:
    """Make every device entry know its site and the hex that site lies in.

    Entries set up before 0.5.0 were stored without a site id, those from
    before 0.7.2 without a hex. The hex is asked once per start because a
    site can move. A failed lookup keeps what is stored and never blocks
    reporting; the device entry asks again later (hub.async_track_place).
    """
    places: _Places = hass.data.setdefault(_PLACES, _Places())
    async with places.lock:
        await asyncio.gather(
            *(
                _async_store_site_id(hass, entry)
                for entry in _enabled_entries(hass)
                if not entry.data.get(CONF_SITE_ID)
            )
        )
        by_site: dict[str, list[ConfigEntry]] = {}
        for entry in _enabled_entries(hass):
            if site_id := entry.data.get(CONF_SITE_ID):
                by_site.setdefault(site_id, []).append(entry)
        await asyncio.gather(
            *(
                _async_ask_hex(hass, site_id, entries, places)
                for site_id, entries in by_site.items()
                if site_id not in places.hex_by_site
            )
        )
        for site_id, entries in by_site.items():
            if site_id in places.hex_by_site:
                _store_hex(hass, entries, places.hex_by_site[site_id])


def device_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """The reporting devices, without the hub entry of the hexes."""
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.data.get(CONF_SOURCE_TYPE) != SOURCE_TYPE_HEX
    ]


def _enabled_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    return [entry for entry in device_entries(hass) if entry.disabled_by is None]


def _client(hass: HomeAssistant, entry: ConfigEntry) -> WabenwattClient:
    return WabenwattClient(async_get_clientsession(hass), entry.data[CONF_API_TOKEN])


async def _async_store_site_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    try:
        device = await _client(hass, entry).whoami()
    except WabenwattError as err:
        _LOGGER.debug("%s: site lookup failed: %s", entry.title, type(err).__name__)
        return
    if device.site_id is not None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_SITE_ID: device.site_id}
        )


async def _async_ask_hex(
    hass: HomeAssistant, site_id: str, entries: list[ConfigEntry], places: _Places
) -> None:
    for entry in entries:
        try:
            context = await _client(hass, entry).context()
        except WabenwattError as err:
            # Another device of the site may still have a valid token.
            _LOGGER.debug("%s: hex lookup failed: %s", entry.title, type(err).__name__)
            continue
        places.hex_by_site[site_id] = context.hex.h3 if context.hex else None
        return


def _store_hex(hass: HomeAssistant, entries: list[ConfigEntry], h3: str | None) -> None:
    for entry in entries:
        if CONF_HEX not in entry.data or entry.data[CONF_HEX] != h3:
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_HEX: h3}
            )


def place_of(entry: ConfigEntry) -> str | None:
    """What the hex figures are shown once for: the hex, or the site where its
    hex is not published. None until the first lookup has succeeded."""
    if CONF_HEX not in entry.data:
        return None
    return entry.data[CONF_HEX] or entry.data.get(CONF_SITE_ID)


def known_places(hass: HomeAssistant) -> set[str]:
    """Every place a device lies in. Disabled devices count: switching one off
    must not delete the entities of its hex."""
    return {place for entry in device_entries(hass) if (place := place_of(entry))}


def tokens_for(hass: HomeAssistant, place: str) -> list[str]:
    """Tokens that can read the figures of a place."""
    return [
        entry.data[CONF_API_TOKEN]
        for entry in _enabled_entries(hass)
        if place_of(entry) == place
    ]
