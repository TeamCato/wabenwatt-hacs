"""Wabe, region, country and platform figures for a site, every 5 minutes.

Separate from the 60 s reporter on purpose: the figures change slowly, and a
failing lookup must never touch reporting. A revoked token is the reporter's
business (it starts the reauth); here every failure only makes the hex
entities unavailable.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SiteContext, WabenwattClient, WabenwattError
from .const import CONF_SITE_ID, CONTEXT_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

_SITE_ID_LOCK = "wabenwatt_site_id_lock"


async def async_ensure_site_ids(hass: HomeAssistant) -> None:
    """Look up the site of every entry that does not know it yet.

    Entries set up before 0.5.0 were stored without a site id. All of them are
    done in one go under a lock, before any entry decides on ownership: with
    entries learning their site one after the other, two of one household could
    both see themselves as the lowest. A failed lookup is retried at the next
    setup and never blocks reporting.
    """
    lock: asyncio.Lock = hass.data.setdefault(_SITE_ID_LOCK, asyncio.Lock())
    async with lock:
        await asyncio.gather(
            *(
                _async_store_site_id(hass, entry)
                for entry in hass.config_entries.async_entries(DOMAIN)
                if not entry.data.get(CONF_SITE_ID) and entry.disabled_by is None
            )
        )


async def _async_store_site_id(hass: HomeAssistant, entry: ConfigEntry) -> None:
    client = WabenwattClient(async_get_clientsession(hass), entry.data[CONF_API_TOKEN])
    try:
        device = await client.whoami()
    except WabenwattError as err:
        _LOGGER.debug("%s: site lookup failed: %s", entry.title, type(err).__name__)
        return
    if device.site_id is not None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_SITE_ID: device.site_id}
        )


def owns_site_context(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Whether this entry carries the hex entities of its site.

    PV, battery and meter of one household are separate entries with the same
    site; only one of them shows the site's Wabe, or every widget would show
    it two or three times. The lowest entry id wins: stable across restarts
    and independent of load order. A disabled entry never loads, so it must
    not win. Entries without a site id (see async_ensure_site_ids) get no hex
    entities.
    """
    site_id = entry.data.get(CONF_SITE_ID)
    if not site_id:
        return False
    siblings = [
        other.entry_id
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.data.get(CONF_SITE_ID) == site_id and other.disabled_by is None
    ]
    return min(siblings) == entry.entry_id


class WabenwattContextCoordinator(DataUpdateCoordinator[SiteContext]):
    """Polls GET /report/context for the entry's site."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title} context",
            update_interval=CONTEXT_INTERVAL,
        )
        self.client = WabenwattClient(
            async_get_clientsession(hass), entry.data[CONF_API_TOKEN]
        )

    @property
    def site_id(self) -> str:
        return str(self.config_entry.data[CONF_SITE_ID])

    async def _async_update_data(self) -> SiteContext:
        try:
            return await self.client.context()
        except WabenwattError as err:
            raise UpdateFailed(f"context lookup failed: {type(err).__name__}") from err
