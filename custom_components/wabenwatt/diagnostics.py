"""Diagnostics download with the token redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant

from . import WabenwattConfigEntry
from .const import CONF_HEX
from .coordinator import WabenwattCoordinator

# The site's cells locate the household to a few km; diagnostics get posted
# in public issues.
TO_REDACT = {CONF_API_TOKEN, CONF_HEX}
CONTEXT_REDACT = {"h3"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WabenwattConfigEntry
) -> dict[str, Any]:
    """Return the entry configuration and what it currently shows."""
    runtime = entry.runtime_data
    result: dict[str, Any] = {
        "entry": {
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        }
    }
    if isinstance(runtime, WabenwattCoordinator):
        result["state"] = asdict(runtime.data) if runtime.data else None
    else:
        # A list: the keys would be the cells themselves.
        result["hexes"] = [
            async_redact_data(asdict(context.data), CONTEXT_REDACT)
            if context.data
            else None
            for context in runtime.values()
        ]
    return result
