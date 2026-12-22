"""Wabe, region, country and platform figures for a hex, every 5 minutes.

Separate from the 60 s reporter on purpose: the figures change slowly, and a
failing lookup must never touch reporting. A revoked token is the reporter's
business (it starts the reauth); here every failure only makes the hex
entities unavailable.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SiteContext, WabenwattClient, WabenwattError
from .const import CONTEXT_INTERVAL, DOMAIN
from .places import tokens_for

_LOGGER = logging.getLogger(__name__)


class WabenwattContextCoordinator(DataUpdateCoordinator[SiteContext]):
    """Polls GET /report/context for one place."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, place: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=CONTEXT_INTERVAL,
        )
        self.place = place

    async def _async_update_data(self) -> SiteContext:
        # The hub has no token of its own. Any device in the hex will do, so
        # removing or revoking one of them does not take the hex down.
        reason = "no enabled device in this hex"
        for token in tokens_for(self.hass, self.place):
            client = WabenwattClient(async_get_clientsession(self.hass), token)
            try:
                return await client.context()
            except WabenwattError as err:
                reason = type(err).__name__
        raise UpdateFailed(f"context lookup failed: {reason}")
