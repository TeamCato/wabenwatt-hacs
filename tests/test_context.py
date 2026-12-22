"""Wabe, region, country and platform figures (wabenwatt docs/10-integrations.md,
"Wabendaten in Home Assistant")."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_API_TOKEN, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wabenwatt.api import (
    CannotConnectError,
    CellFigures,
    Neighbourhood,
    SiteContext,
    Totals,
    parse_context,
)
from custom_components.wabenwatt.config_flow import token_unique_id
from custom_components.wabenwatt.const import (
    CONF_PLANT_ID,
    CONF_PV_SENSORS,
    CONF_SITE_ID,
    CONF_SOURCE_TYPE,
    DOMAIN,
    SOURCE_TYPE_PV,
)
from custom_components.wabenwatt.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import PLANT, PLANT_ID, SITE_ID, TOKEN

CONTEXT = SiteContext(
    hex=CellFigures(
        h3="861f154a7ffffff",
        name="Burghorst",
        plants=11,
        power_w=5200.0,
        energy_today_wh=18000.0,
    ),
    region=CellFigures(h3="851f154bfffffff", name="Bremen", plants=27, power_w=None),
    country=Totals(
        power_w=80000.0, active_plants=23, energy_today_wh=230000.0, code="DE"
    ),
    platform=Totals(power_w=90000.0, active_plants=25, energy_today_wh=300000.0),
    neighbourhood=Neighbourhood(rank=2, participants=5, min_participants=4),
)

BODY = {
    "generatedAt": "2026-11-27T12:00:00.000Z",
    "hex": {
        "h3": "861f154a7ffffff",
        "name": "Burghorst",
        "plants": 11,
        "powerW": 5200,
        "energyTodayWh": 18000,
    },
    "region": {"h3": "851f154bfffffff", "name": "Bremen", "plants": 27, "powerW": None},
    "country": {
        "code": "DE",
        "powerW": 80000,
        "activePlants": 23,
        "energyTodayWh": 230000,
    },
    "platform": {"powerW": 90000, "activePlants": 25, "energyTodayWh": 300000},
    "neighbourhood": {"rank": 2, "participants": 5, "minParticipants": 4},
}


def test_parse_context_reads_the_wire_format() -> None:
    assert parse_context(BODY) == CONTEXT


def test_parse_context_keeps_null_as_none() -> None:
    body = {**BODY, "hex": None, "country": None, "neighbourhood": None}
    ctx = parse_context(body)
    assert ctx.hex is None
    assert ctx.country is None
    assert ctx.neighbourhood is None


@pytest.mark.parametrize(
    "body",
    [None, [], {"hex": None}, {**BODY, "platform": None}, {**BODY, "hex": {"h3": "x"}}],
)
def test_parse_context_refuses_other_shapes(body: object) -> None:
    with pytest.raises(CannotConnectError):
        parse_context(body)


@pytest.fixture
def mock_context() -> Generator[AsyncMock]:
    with patch(
        "custom_components.wabenwatt.api.WabenwattClient.context",
        new_callable=AsyncMock,
        return_value=CONTEXT,
    ) as context:
        yield context


def _plant_entry(
    hass: HomeAssistant, token: str, site_id: str | None = SITE_ID
) -> MockConfigEntry:
    data = {
        CONF_SOURCE_TYPE: SOURCE_TYPE_PV,
        CONF_API_TOKEN: token,
        CONF_PLANT_ID: PLANT_ID,
    }
    if site_id:
        data[CONF_SITE_ID] = site_id
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"Plant {token}",
        unique_id=token_unique_id(token),
        data=data,
        options={CONF_PV_SENSORS: ["sensor.pv_string_1", "sensor.pv_string_2"]},
    )
    entry.add_to_hass(hass)
    return entry


def _hex_entities(hass: HomeAssistant) -> list[er.RegistryEntry]:
    registry = er.async_get(hass)
    return [e for e in registry.entities.values() if e.unique_id.startswith("site_")]


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_site_figures_become_sensors(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    by_key = {
        e.unique_id.removeprefix(f"site_{SITE_ID}_"): e.entity_id
        for e in _hex_entities(hass)
    }
    assert set(by_key) == {
        "hex_power",
        "hex_plants",
        "hex_energy_today",
        "region_power",
        "country_power",
        "country_energy_today",
        "platform_power",
        "neighbourhood_rank",
    }
    assert hass.states.get(by_key["hex_power"]).state == "5200.0"
    assert hass.states.get(by_key["hex_power"]).attributes["name"] == "Burghorst"
    assert hass.states.get(by_key["hex_plants"]).state == "11"
    assert hass.states.get(by_key["country_power"]).attributes["country"] == "DE"
    assert hass.states.get(by_key["neighbourhood_rank"]).state == "2"
    # A range on the website is no value here: unavailable, never 0.
    assert hass.states.get(by_key["region_power"]).state == STATE_UNAVAILABLE
    assert registry.async_get(by_key["hex_power"]).config_entry_id == entry.entry_id


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_one_set_of_hex_sensors_per_site(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    first = _plant_entry(hass, TOKEN)
    second = _plant_entry(hass, "other-token")
    # Setting up the integration sets up both entries.
    assert await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert first.state is ConfigEntryState.LOADED

    owners = {e.config_entry_id for e in _hex_entities(hass)}
    assert owners == {min(first.entry_id, second.entry_id)}
    assert len(_hex_entities(hass)) == 8


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_entries_from_before_sites_learn_their_site(
    hass: HomeAssistant, mock_context: AsyncMock, mock_whoami: AsyncMock
) -> None:
    mock_whoami.return_value = replace(PLANT, site_id=SITE_ID)
    entries = [_plant_entry(hass, token, site_id=None) for token in (TOKEN, "b", "c")]
    assert await hass.config_entries.async_setup(entries[-1].entry_id)
    await hass.async_block_till_done()

    assert all(e.data[CONF_SITE_ID] == SITE_ID for e in entries)
    assert all(e.state is ConfigEntryState.LOADED for e in entries)
    assert mock_whoami.await_count == len(entries)
    assert len(_hex_entities(hass)) == 8
    assert {e.config_entry_id for e in _hex_entities(hass)} == {
        min(e.entry_id for e in entries)
    }


@pytest.mark.usefixtures("pv_states")
async def test_failed_site_lookup_leaves_reporting_alone(
    hass: HomeAssistant,
    mock_report: AsyncMock,
    mock_context: AsyncMock,
    mock_whoami: AsyncMock,
) -> None:
    mock_whoami.side_effect = CannotConnectError("down")
    entry = _plant_entry(hass, TOKEN, site_id=None)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    mock_report.assert_called()
    assert _hex_entities(hass) == []

    # The next setup asks again.
    mock_whoami.side_effect = None
    mock_whoami.return_value = replace(PLANT, site_id=SITE_ID)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(_hex_entities(hass)) == 8


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_disabled_entry_does_not_own_the_hex_sensors(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entries = sorted(
        (_plant_entry(hass, TOKEN), _plant_entry(hass, "other-token")),
        key=lambda e: e.entry_id,
    )
    await hass.config_entries.async_set_disabled_by(
        entries[0].entry_id, ConfigEntryDisabler.USER
    )
    # Disabling one entry already loads the integration with the other.
    await hass.async_block_till_done()
    assert entries[1].state is ConfigEntryState.LOADED
    assert {e.config_entry_id for e in _hex_entities(hass)} == {entries[1].entry_id}


@pytest.mark.usefixtures("pv_states", "mock_report", "mock_whoami")
async def test_entry_without_site_gets_no_hex_sensors(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN, site_id=None)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _hex_entities(hass) == []
    mock_context.assert_not_called()


@pytest.mark.usefixtures("pv_states")
async def test_failed_lookup_leaves_reporting_alone(
    hass: HomeAssistant, mock_report: AsyncMock
) -> None:
    with patch(
        "custom_components.wabenwatt.api.WabenwattClient.context",
        new_callable=AsyncMock,
        side_effect=CannotConnectError("down"),
    ):
        entry = _plant_entry(hass, TOKEN)
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    mock_report.assert_called()
    states = [hass.states.get(e.entity_id) for e in _hex_entities(hass)]
    assert states
    assert all(s.state == STATE_UNAVAILABLE for s in states)


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_diagnostics_leave_out_the_site_cells(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["context"]["hex"]["h3"] == "**REDACTED**"
    assert diagnostics["context"]["hex"]["plants"] == 11
    assert "861f154a7ffffff" not in str(diagnostics)
