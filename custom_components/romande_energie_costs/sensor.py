"""Sensors for Romande Energie cost tracking."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import RomandeEnergieConfigEntry
from .const import (
    CONF_FORECAST_DAYS,
    CONF_FORECAST_METHOD,
    CONF_FORECAST_PERIOD,
    PERIOD_HC,
    PERIOD_HP,
)
from .entity import RomandeEnergieEntity
from .forecast import async_estimate, period_bounds
from .tracker import CostTracker

_LOGGER = logging.getLogger(__name__)

# Only the forecast sensor polls; everything else is pushed by the tracker.
SCAN_INTERVAL = timedelta(minutes=30)
PARALLEL_UPDATES = 1

CHF = "CHF"
CHF_KWH = "CHF/kWh"


@dataclass(frozen=True, kw_only=True)
class RESensorDescription(SensorEntityDescription):
    """Sensor description with a value function."""

    value_fn: Callable[[CostTracker], float | str | None]
    last_reset_period: str | None = None
    attrs_fn: Callable[[CostTracker], dict[str, Any]] | None = None
    double_only: bool = False
    needs_export: bool = False


def _import_price_attrs(tracker: CostTracker) -> dict[str, Any]:
    if tracker.import_price_override:
        return {"source": "external_entity"}
    b = tracker.tariff.breakdown(tracker.period)
    return {
        "source": "tariff",
        "period": tracker.period,
        "energy_ct_kwh": round(b.energy, 4),
        "grid_ct_kwh": round(b.grid, 4),
        "taxes_ct_kwh": round(b.taxes, 4),
        "total_excl_vat_ct_kwh": round(b.total_excl_vat, 4),
        "vat_ct_kwh": round(b.vat, 4),
        "total_ct_kwh": round(b.total, 4),
    }


def _export_price_attrs(tracker: CostTracker) -> dict[str, Any]:
    base = tracker.export_base_ct()
    return {
        "source": "dynamic" if tracker.export_dynamic else "fixed",
        "market_price_ct_kwh": None if base is None else round(base, 4),
        "go_bonus_ct_kwh": tracker.tariff.go_bonus(dt_util.now()),
    }


def _money(key: str, value_fn: Callable[[CostTracker], float], **kw: Any) -> RESensorDescription:
    return RESensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        native_unit_of_measurement=CHF,
        suggested_display_precision=2,
        value_fn=value_fn,
        **kw,
    )


def _period_money(field: str, name: str, **kw: Any) -> RESensorDescription:
    key = f"{'import_cost' if field == 'import_cost' else 'export_revenue'}_{name}"
    return _money(
        key, lambda t, f=field, n=name: t.period_value(n, f), last_reset_period=name, **kw
    )


SENSORS: tuple[RESensorDescription, ...] = (
    RESensorDescription(
        key="current_import_price",
        translation_key="current_import_price",
        native_unit_of_measurement=CHF_KWH,
        suggested_display_precision=4,
        value_fn=lambda t: t.import_price(),
        attrs_fn=_import_price_attrs,
    ),
    RESensorDescription(
        key="current_export_price",
        translation_key="current_export_price",
        native_unit_of_measurement=CHF_KWH,
        suggested_display_precision=4,
        value_fn=lambda t: t.export_price(),
        attrs_fn=_export_price_attrs,
        needs_export=True,
    ),
    RESensorDescription(
        key="export_avg_market_price_quarter",
        translation_key="export_avg_market_price_quarter",
        native_unit_of_measurement=CHF_KWH,
        suggested_display_precision=4,
        value_fn=lambda t: t.quarter_avg_market_price(),
        needs_export=True,
    ),
    RESensorDescription(
        key="min_remuneration_topup_quarter",
        translation_key="min_remuneration_topup_quarter",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CHF,
        suggested_display_precision=2,
        value_fn=lambda t: t.min_remuneration_topup(),
        needs_export=True,
    ),
    RESensorDescription(
        key="tariff_period",
        translation_key="tariff_period",
        device_class=SensorDeviceClass.ENUM,
        options=[PERIOD_HP, PERIOD_HC],
        value_fn=lambda t: t.period,
        double_only=True,
    ),
    _money("import_cost_total", lambda t: t.total("import_cost")),
    _money("import_cost_hp_total", lambda t: t.total("import_cost_hp"), double_only=True),
    _money("import_cost_hc_total", lambda t: t.total("import_cost_hc"), double_only=True),
    _money("export_revenue_total", lambda t: t.total("export_revenue"), needs_export=True),
    _period_money("import_cost", "day"),
    _period_money("import_cost", "month"),
    _period_money("import_cost", "year"),
    _period_money("export_revenue", "day", needs_export=True),
    _period_money("export_revenue", "month", needs_export=True),
    _period_money("export_revenue", "quarter", needs_export=True),
    _period_money("export_revenue", "year", needs_export=True),
    RESensorDescription(
        key="fixed_costs_month",
        translation_key="fixed_costs_month",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CHF,
        suggested_display_precision=2,
        value_fn=lambda t: t.tariff.fixed_month(),
    ),
    RESensorDescription(
        key="bill_estimate_month",
        translation_key="bill_estimate_month",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CHF,
        suggested_display_precision=2,
        value_fn=lambda t: t.bill_estimate_month(),
    ),
    RESensorDescription(
        key="import_energy_hp",
        translation_key="import_energy_hp",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda t: t.total("import_hp_kwh"),
        double_only=True,
    ),
    RESensorDescription(
        key="import_energy_hc",
        translation_key="import_energy_hc",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda t: t.total("import_hc_kwh"),
        double_only=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RomandeEnergieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    tracker = entry.runtime_data
    entities: list[SensorEntity] = [
        RomandeEnergieSensor(tracker, entry.entry_id, description)
        for description in SENSORS
        if (not description.double_only or tracker.tariff.is_double)
        and (not description.needs_export or tracker.export_entity)
    ]
    entities.append(ForecastSensor(tracker, entry.entry_id, FORECAST))
    async_add_entities(entities, update_before_add=False)


class RomandeEnergieSensor(RomandeEnergieEntity, SensorEntity):
    """A cost / price sensor."""

    entity_description: RESensorDescription

    @property
    def native_value(self) -> float | str | None:
        """Return the sensor value."""
        value = self.entity_description.value_fn(self.tracker)
        if isinstance(value, float):
            return round(value, 6)
        return value

    @property
    def last_reset(self) -> datetime | None:
        """Return the start of the current period for resetting totals."""
        if self.entity_description.last_reset_period:
            return self.tracker.period_start(self.entity_description.last_reset_period)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the price breakdown."""
        if self.entity_description.attrs_fn:
            return self.entity_description.attrs_fn(self.tracker)
        return None


FORECAST = SensorEntityDescription(
    key="bill_forecast",
    translation_key="bill_forecast",
    device_class=SensorDeviceClass.MONETARY,
    native_unit_of_measurement=CHF,
    suggested_display_precision=2,
)


class ForecastSensor(RomandeEnergieEntity, SensorEntity):
    """Forecast of the net bill for the current month/quarter/year."""

    _attr_should_poll = True
    _listen_tracker = False

    async def async_added_to_hass(self) -> None:
        """Compute a first value once added."""
        await super().async_added_to_hass()
        self.async_schedule_update_ha_state(force_refresh=True)

    async def async_update(self) -> None:
        """Recompute the forecast from recorder statistics."""
        opts = self.tracker.tariff.opts
        start, end = period_bounds(opts[CONF_FORECAST_PERIOD], dt_util.now())
        try:
            result = await async_estimate(
                self.hass,
                self.tracker,
                start,
                end,
                opts[CONF_FORECAST_METHOD],
                int(opts[CONF_FORECAST_DAYS]),
            )
        except Exception:  # noqa: BLE001 - keep the last value on recorder errors
            _LOGGER.exception("Could not compute the bill forecast")
            return
        self._attr_native_value = result["net_cost"]
        self._attr_extra_state_attributes = {
            "period": opts[CONF_FORECAST_PERIOD],
            "method": result["method"],
            "fallback": result["fallback"],
            "start": result["start"],
            "end": result["end"],
            "measured_until": result["measured_until"],
            "import_kwh_hp": result["total"]["import_kwh_hp"],
            "import_kwh_hc": result["total"]["import_kwh_hc"],
            "import_cost": round(result["total"]["import_cost"], 2),
            "import_cost_hp": round(result["total"]["import_cost_hp"], 2),
            "import_cost_hc": round(result["total"]["import_cost_hc"], 2),
            "export_kwh": result["total"]["export_kwh"],
            "export_revenue": round(result["total"]["export_revenue"], 2),
            "fixed_costs": result["fixed_costs"],
            "measured_import_cost": round(result["measured"]["import_cost"], 2),
            "measured_export_revenue": round(result["measured"]["export_revenue"], 2),
        }
