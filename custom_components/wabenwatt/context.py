"""Wabe, region, country and platform figures for a site, every 5 minutes.

Separate from the 60 s reporter on purpose: the figures change slowly, and a
failing lookup must never touch reporting. A revoked token is the reporter's
business (it starts the reauth); here every failure only makes the hex
entities unavailable.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SiteContext, WabenwattClient, WabenwattError
from .const import CONF_SITE_ID, CONTEXT_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)


def owns_site_context(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Whether this entry carries the hex entities of its site.

    PV, battery and meter of one household are separate entries with the same
    site; only one of them shows the site's Wabe, or every widget would show
    it two or three times. The lowest entry id wins: stable across restarts
    and independent of load order. Entries from before sites carry no site id
    and get no hex entities.
    """
    site_id = entry.data.get(CONF_SITE_ID)
    if not site_id:
        return False
    siblings = [
        other.entry_id
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.data.get(CONF_SITE_ID) == site_id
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
