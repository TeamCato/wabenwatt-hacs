"""Entities showing what was reported and whether reporting works."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import WabenwattConfigEntry
from .api import SiteContext
from .const import (
    APP_URL,
    BATTERY_PAGE_URL,
    CONF_SOURCE_TYPE,
    DEVICE_ID_CONF_BY_TYPE,
    DOMAIN,
    HEX_PAGE_URL,
    METER_PAGE_URL,
    PLANT_PAGE_URL,
    SOURCE_TYPE_BATTERY,
    SOURCE_TYPE_METER,
    SOURCE_TYPE_PV,
)
from .context import WabenwattContextCoordinator
from .coordinator import STATUSES, ReporterState, WabenwattCoordinator
from .hub import hex_identifier
from .readings import BatteryReading, MeterReading, PlantReading

_PAGE_URL_BY_TYPE: dict[str, str] = {
    SOURCE_TYPE_PV: PLANT_PAGE_URL,
    SOURCE_TYPE_BATTERY: BATTERY_PAGE_URL,
    SOURCE_TYPE_METER: METER_PAGE_URL,
}


@dataclass(frozen=True, kw_only=True)
class WabenwattSensorDescription(SensorEntityDescription):
    """Describes one entity derived from the reporter state."""

    value_fn: Callable[[ReporterState], StateType | datetime]
    attributes_fn: Callable[[ReporterState], dict[str, Any]] | None = None
    # Which device types show this entity; None = all of them.
    source_types: tuple[str, ...] | None = None


def _error_attributes(state: ReporterState) -> dict[str, Any]:
    if state.last_error is None:
        return {}
    return {
        "message": state.last_error.message,
        "at": state.last_error.at.isoformat(),
    }


SENSORS: tuple[WabenwattSensorDescription, ...] = (
    WabenwattSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUSES,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.status,
        attributes_fn=lambda state: {"blocking_entity": state.blocking_entity},
    ),
    WabenwattSensorDescription(
        key="last_report",
        translation_key="last_report",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.last_report_at,
    ),
    WabenwattSensorDescription(
        key="last_error",
        translation_key="last_error",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda state: state.last_error.code if state.last_error else None,
        attributes_fn=_error_attributes,
    ),
    WabenwattSensorDescription(
        key="reported_power",
        translation_key="reported_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        source_types=(SOURCE_TYPE_PV,),
        value_fn=lambda state: (
            state.last_reading.pv_power_w
            if isinstance(state.last_reading, PlantReading)
            else None
        ),
    ),
    WabenwattSensorDescription(
        key="reported_battery_power",
        translation_key="reported_battery_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        source_types=(SOURCE_TYPE_BATTERY,),
        value_fn=lambda state: (
            state.last_reading.battery_power_w
            if isinstance(state.last_reading, BatteryReading)
            else None
        ),
    ),
    WabenwattSensorDescription(
        key="reported_soc",
        translation_key="reported_soc",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        source_types=(SOURCE_TYPE_BATTERY,),
        value_fn=lambda state: (
            state.last_reading.soc_percent
            if isinstance(state.last_reading, BatteryReading)
            else None
        ),
    ),
    WabenwattSensorDescription(
        key="reported_grid_power",
        translation_key="reported_grid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        source_types=(SOURCE_TYPE_METER,),
        value_fn=lambda state: (
            state.last_reading.grid_power_w
            if isinstance(state.last_reading, MeterReading)
            else None
        ),
    ),
)


@dataclass(frozen=True, kw_only=True)
class WabenwattContextSensorDescription(SensorEntityDescription):
    """Describes one figure of the site context (Wabe, region, country ...).

    None from value_fn means "not published" (below a threshold, no national
    view) and shows as unavailable, never as 0.
    """

    value_fn: Callable[[SiteContext], StateType]
    attributes_fn: Callable[[SiteContext], dict[str, Any]] | None = None


def _hex_attributes(ctx: SiteContext) -> dict[str, Any]:
    return {"name": ctx.hex.name} if ctx.hex else {}


def _region_attributes(ctx: SiteContext) -> dict[str, Any]:
    return {"name": ctx.region.name} if ctx.region else {}


def _country_attributes(ctx: SiteContext) -> dict[str, Any]:
    return {"country": ctx.country.code} if ctx.country else {}


def _neighbourhood_attributes(ctx: SiteContext) -> dict[str, Any]:
    hood = ctx.neighbourhood
    if hood is None:
        return {}
    return {
        "participants": hood.participants,
        "min_participants": hood.min_participants,
    }


_POWER = {
    "device_class": SensorDeviceClass.POWER,
    "native_unit_of_measurement": UnitOfPower.WATT,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 0,
}
# Today's energy restarts at midnight: TOTAL_INCREASING handles the reset.
_ENERGY_TODAY = {
    "device_class": SensorDeviceClass.ENERGY,
    "native_unit_of_measurement": UnitOfEnergy.WATT_HOUR,
    "suggested_unit_of_measurement": UnitOfEnergy.KILO_WATT_HOUR,
    "state_class": SensorStateClass.TOTAL_INCREASING,
    "suggested_display_precision": 1,
}

CONTEXT_SENSORS: tuple[WabenwattContextSensorDescription, ...] = (
    WabenwattContextSensorDescription(
        key="hex_power",
        translation_key="hex_power",
        value_fn=lambda c: c.hex.power_w if c.hex else None,
        attributes_fn=_hex_attributes,
        **_POWER,
    ),
    WabenwattContextSensorDescription(
        key="hex_plants",
        translation_key="hex_plants",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.hex.plants if c.hex else None,
        attributes_fn=_hex_attributes,
    ),
    WabenwattContextSensorDescription(
        key="hex_energy_today",
        translation_key="hex_energy_today",
        value_fn=lambda c: c.hex.energy_today_wh if c.hex else None,
        **_ENERGY_TODAY,
    ),
    WabenwattContextSensorDescription(
        key="region_power",
        translation_key="region_power",
        value_fn=lambda c: c.region.power_w if c.region else None,
        attributes_fn=_region_attributes,
        **_POWER,
    ),
    WabenwattContextSensorDescription(
        key="country_power",
        translation_key="country_power",
        value_fn=lambda c: c.country.power_w if c.country else None,
        attributes_fn=_country_attributes,
        **_POWER,
    ),
    WabenwattContextSensorDescription(
        key="country_energy_today",
        translation_key="country_energy_today",
        value_fn=lambda c: c.country.energy_today_wh if c.country else None,
        attributes_fn=_country_attributes,
        **_ENERGY_TODAY,
    ),
    WabenwattContextSensorDescription(
        key="platform_power",
        translation_key="platform_power",
        value_fn=lambda c: c.platform.power_w,
        **_POWER,
    ),
    WabenwattContextSensorDescription(
        key="platform_plants",
        translation_key="platform_plants",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda c: c.platform.active_plants,
    ),
    WabenwattContextSensorDescription(
        key="platform_energy_today",
        translation_key="platform_energy_today",
        value_fn=lambda c: c.platform.energy_today_wh,
        **_ENERGY_TODAY,
    ),
    WabenwattContextSensorDescription(
        key="neighbourhood_rank",
        translation_key="neighbourhood_rank",
        value_fn=lambda c: c.neighbourhood.rank if c.neighbourhood else None,
        attributes_fn=_neighbourhood_attributes,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WabenwattConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the entities for one device, or for the hexes."""
    coordinator = entry.runtime_data
    if not isinstance(coordinator, WabenwattCoordinator):
        async_add_entities(
            WabenwattContextSensor(context, description)
            for context in coordinator.values()
            for description in CONTEXT_SENSORS
        )
        return
    async_add_entities(
        WabenwattSensor(coordinator, description)
        for description in SENSORS
        if _applies(description, coordinator)
    )


def _applies(
    description: WabenwattSensorDescription, coordinator: WabenwattCoordinator
) -> bool:
    """Whether this entity exists for the entry's device type and options."""
    if (
        description.source_types is not None
        and coordinator.source_type not in description.source_types
    ):
        return False
    # State of charge is optional even on a battery; without a sensor the
    # entity would sit at "unknown" forever.
    return description.key != "reported_soc" or coordinator.soc_sensor is not None


class WabenwattSensor(CoordinatorEntity[WabenwattCoordinator], SensorEntity):
    """One value of the reporter state."""

    entity_description: WabenwattSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: WabenwattCoordinator,
        description: WabenwattSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        source_type = entry.data.get(CONF_SOURCE_TYPE, SOURCE_TYPE_PV)
        device_id = entry.data.get(DEVICE_ID_CONF_BY_TYPE[source_type])
        page = _PAGE_URL_BY_TYPE[source_type]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Wabenwatt",
            model=source_type.upper(),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=(
                page.format(
                    plant_id=device_id, battery_id=device_id, meter_id=device_id
                )
                if device_id
                else APP_URL
            ),
        )

    @property
    def native_value(self) -> StateType | datetime:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)


class WabenwattContextSensor(
    CoordinatorEntity[WabenwattContextCoordinator], SensorEntity
):
    """One figure of a Wabe, its region, country or the platform.

    Lives on its own device per hex in the hub entry, not on a reporting
    device: it describes the neighbourhood, not the plant, battery or meter.
    """

    entity_description: WabenwattContextSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: WabenwattContextCoordinator,
        description: WabenwattContextSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        identifier = hex_identifier(coordinator.place)
        self._attr_unique_id = f"{identifier[1]}_{description.key}"
        data = coordinator.data
        hex_cell = data.hex if data else None
        self._attr_device_info = DeviceInfo(
            identifiers={identifier},
            name=f"Wabe {hex_cell.name}"
            if hex_cell and hex_cell.name
            else "Wabenwatt Wabe",
            manufacturer="Wabenwatt",
            model="Wabe",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=HEX_PAGE_URL.format(h3=hex_cell.h3)
            if hex_cell
            else APP_URL,
        )

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> StateType:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (
            self.entity_description.attributes_fn is None
            or self.coordinator.data is None
        ):
            return None
        return self.entity_description.attributes_fn(self.coordinator.data)
