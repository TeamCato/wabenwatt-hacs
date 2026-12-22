"""Diagnostics download with the token redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant

from . import WabenwattConfigEntry

TO_REDACT = {CONF_API_TOKEN}
# The site's cells locate the household to a few km; diagnostics get posted
# in public issues.
CONTEXT_REDACT = {"h3"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WabenwattConfigEntry
) -> dict[str, Any]:
    """Return the entry configuration and the current reporter state."""
    runtime = entry.runtime_data
    coordinator = runtime.reporter
    context = runtime.context
    return {
        "entry": {
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "state": asdict(coordinator.data) if coordinator.data else None,
        "context": async_redact_data(asdict(context.data), CONTEXT_REDACT)
        if context and context.data
        else None,
    }
