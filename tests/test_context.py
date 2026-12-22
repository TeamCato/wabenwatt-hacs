"""Wabe, region, country and platform figures (wabenwatt docs/10-integrations.md,
"Wabendaten in Home Assistant")."""

from __future__ import annotations

from collections.abc import Generator
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
)
from homeassistant.const import CONF_API_TOKEN, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.wabenwatt.api import (
    CannotConnectError,
    CellFigures,
    InvalidTokenError,
    Neighbourhood,
    SiteContext,
    Totals,
    WabenwattClient,
    parse_context,
)
from custom_components.wabenwatt.config_flow import token_unique_id
from custom_components.wabenwatt.const import (
    CONF_HEX,
    CONF_PLANT_ID,
    CONF_PV_SENSORS,
    CONF_SITE_ID,
    CONF_SOURCE_TYPE,
    CONTEXT_INTERVAL,
    DOMAIN,
    SOURCE_TYPE_HEX,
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


H3 = "861f154a7ffffff"


def _hub(hass: HomeAssistant) -> ConfigEntry | None:
    return next(
        (
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.data.get(CONF_SOURCE_TYPE) == SOURCE_TYPE_HEX
        ),
        None,
    )


def _hex_entities(hass: HomeAssistant) -> list[er.RegistryEntry]:
    registry = er.async_get(hass)
    return [
        e
        for e in registry.entities.values()
        if e.unique_id.startswith(("site_", "hex_"))
    ]


def _hex_devices(hass: HomeAssistant) -> list[dr.DeviceEntry]:
    registry = dr.async_get(hass)
    return [
        d
        for entry in hass.config_entries.async_entries(DOMAIN)
        for d in dr.async_entries_for_config_entry(registry, entry.entry_id)
        if d.model == "Wabe"
    ]


async def _start(hass: HomeAssistant) -> None:
    """Load the integration with every entry added so far."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()


@pytest.fixture
def context_by_token() -> Generator[None]:
    """Every token's site lies in a hex of its own."""

    async def by_token(self: WabenwattClient) -> SiteContext:
        return replace(CONTEXT, hex=replace(CONTEXT.hex, h3=f"hex-{self._token}"))

    with patch("custom_components.wabenwatt.api.WabenwattClient.context", by_token):
        yield


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_hex_figures_get_an_entry_of_their_own(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    await _start(hass)

    hub = _hub(hass)
    assert hub is not None
    assert hub.state is ConfigEntryState.LOADED
    assert CONF_API_TOKEN not in hub.data
    assert not hub.supports_options
    by_key = {
        e.unique_id.removeprefix(f"hex_{H3}_"): e.entity_id for e in _hex_entities(hass)
    }
    assert set(by_key) == {
        "hex_power",
        "hex_plants",
        "hex_energy_today",
        "region_power",
        "country_power",
        "country_energy_today",
        "platform_power",
        "platform_plants",
        "platform_energy_today",
        "neighbourhood_rank",
    }
    assert hass.states.get(by_key["hex_power"]).state == "5200.0"
    assert hass.states.get(by_key["hex_power"]).attributes["name"] == "Burghorst"
    assert hass.states.get(by_key["hex_plants"]).state == "11"
    assert hass.states.get(by_key["country_power"]).attributes["country"] == "DE"
    assert hass.states.get(by_key["neighbourhood_rank"]).state == "2"
    # A range on the website is no value here: unavailable, never 0.
    assert hass.states.get(by_key["region_power"]).state == STATE_UNAVAILABLE
    assert {e.config_entry_id for e in _hex_entities(hass)} == {hub.entry_id}
    assert [d.name for d in _hex_devices(hass)] == ["Wabe Burghorst"]
    # The plant keeps only its own device.
    assert (
        len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)) == 1
    )


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_devices_of_0_7_1_are_replaced_by_one(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    """Four devices on four sites in one hex, each with its own Wabe."""
    entries = [_plant_entry(hass, f"t{n}", site_id=f"site-{n}") for n in range(4)]
    for entry in entries:
        site_id = entry.data[CONF_SITE_ID]
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"site_{site_id}")},
            model="Wabe",
        )
        er.async_get(hass).async_get_or_create(
            "sensor",
            DOMAIN,
            f"site_{site_id}_hex_power",
            config_entry=entry,
            device_id=device.id,
        )
    assert len(_hex_devices(hass)) == 4

    await _start(hass)

    assert len(_hex_devices(hass)) == 1
    assert len(_hex_entities(hass)) == 10
    assert {e.config_entry_id for e in _hex_entities(hass)} == {_hub(hass).entry_id}
    # One hub besides the four, and the reporting devices stay.
    assert len(hass.config_entries.async_entries(DOMAIN)) == 5
    for entry in entries:
        assert (
            len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id))
            == 1
        )


@pytest.mark.usefixtures("pv_states", "mock_report", "context_by_token")
async def test_different_hexes_share_the_entry_not_the_device(
    hass: HomeAssistant,
) -> None:
    _plant_entry(hass, "a", site_id="site-a")
    _plant_entry(hass, "b", site_id="site-b")
    await _start(hass)
    assert len(_hex_devices(hass)) == 2
    assert len(_hex_entities(hass)) == 20
    assert {e.config_entry_id for e in _hex_entities(hass)} == {_hub(hass).entry_id}


@pytest.mark.usefixtures("pv_states", "mock_report", "context_by_token")
async def test_removing_a_device_drops_only_its_hex(hass: HomeAssistant) -> None:
    first = _plant_entry(hass, "a", site_id="site-a")
    second = _plant_entry(hass, "b", site_id="site-b")
    await _start(hass)

    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    assert len(_hex_devices(hass)) == 1
    assert all(
        e.unique_id.startswith("hex_hex-b_") and hass.states.get(e.entity_id)
        for e in _hex_entities(hass)
    )

    # With the last device the hub goes too, and a new device brings it back.
    await hass.config_entries.async_remove(second.entry_id)
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(DOMAIN) == []
    third = _plant_entry(hass, "c", site_id="site-c")
    assert await hass.config_entries.async_setup(third.entry_id)
    await hass.async_block_till_done()
    assert _hub(hass) is not None


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_hex_survives_the_device_it_was_found_through(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    first = _plant_entry(hass, "a", site_id="site-a")
    _plant_entry(hass, "b", site_id="site-b")
    await _start(hass)
    before = {e.entity_id for e in _hex_entities(hass)}

    await hass.config_entries.async_remove(first.entry_id)
    await hass.async_block_till_done()
    assert {e.entity_id for e in _hex_entities(hass)} == before
    await _hub(hass).runtime_data[H3].async_refresh()
    assert _hub(hass).runtime_data[H3].last_update_success


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_revoked_token_falls_back_to_another_device(hass: HomeAssistant) -> None:
    async def only_b(self: WabenwattClient) -> SiteContext:
        if self._token == "a":
            raise InvalidTokenError
        return CONTEXT

    with patch("custom_components.wabenwatt.api.WabenwattClient.context", only_b):
        _plant_entry(hass, "a")
        _plant_entry(hass, "b")
        await _start(hass)
        assert _hub(hass).runtime_data[H3].last_update_success


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_deleted_hub_stays_deleted_until_added_again(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    await _start(hass)
    await hass.config_entries.async_remove(_hub(hass).entry_id)
    await hass.async_block_till_done()
    assert _hex_entities(hass) == []

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert _hub(hass) is None

    menu = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert SOURCE_TYPE_HEX in menu["menu_options"]
    result = await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": SOURCE_TYPE_HEX}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert len(_hex_entities(hass)) == 10


@pytest.mark.usefixtures("pv_states")
async def test_storing_the_place_does_not_reload_the_device(
    hass: HomeAssistant,
    mock_report: AsyncMock,
    mock_context: AsyncMock,
    mock_whoami: AsyncMock,
) -> None:
    """A reload would report twice within the server's minimum interval."""
    mock_whoami.return_value = replace(PLANT, site_id=SITE_ID)
    entry = _plant_entry(hass, TOKEN, site_id=None)
    await _start(hass)
    assert entry.data[CONF_SITE_ID] == SITE_ID
    assert entry.data[CONF_HEX] == H3
    mock_report.assert_awaited_once()


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_offline_start_keeps_the_known_hexes(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    for token in ("a", "b"):
        entry = _plant_entry(hass, token, site_id=f"site-{token}")
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HEX: H3})
    mock_context.side_effect = CannotConnectError("down")
    await _start(hass)
    assert len(_hex_devices(hass)) == 1
    states = [hass.states.get(e.entity_id) for e in _hex_entities(hass)]
    assert len(states) == 10
    assert all(s.state == STATE_UNAVAILABLE for s in states)


@pytest.mark.usefixtures("pv_states")
async def test_first_start_offline_reports_and_asks_again(
    hass: HomeAssistant,
    mock_report: AsyncMock,
    mock_context: AsyncMock,
    mock_whoami: AsyncMock,
) -> None:
    mock_whoami.side_effect = CannotConnectError("down")
    entry = _plant_entry(hass, TOKEN, site_id=None)
    await _start(hass)
    assert entry.state is ConfigEntryState.LOADED
    mock_report.assert_called()
    assert _hub(hass) is None

    mock_whoami.side_effect = None
    mock_whoami.return_value = replace(PLANT, site_id=SITE_ID)
    async_fire_time_changed(
        hass, dt_util.utcnow() + CONTEXT_INTERVAL + timedelta(seconds=5)
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_hex_entities(hass)) == 10


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_disabled_device_keeps_its_hex(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    await _start(hass)
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    assert await hass.config_entries.async_reload(_hub(hass).entry_id)
    await hass.async_block_till_done()
    assert len(_hex_entities(hass)) == 10


@pytest.mark.usefixtures("pv_states", "mock_report")
async def test_diagnostics_leave_out_the_cells(
    hass: HomeAssistant, mock_context: AsyncMock
) -> None:
    entry = _plant_entry(hass, TOKEN)
    await _start(hass)
    hub = await async_get_config_entry_diagnostics(hass, _hub(hass))
    assert hub["hexes"][0]["hex"]["plants"] == 11
    device = await async_get_config_entry_diagnostics(hass, entry)
    assert device["entry"]["data"][CONF_HEX] == "**REDACTED**"
    assert device["state"]["status"] == "ok"
    assert H3 not in str(hub) + str(device)
