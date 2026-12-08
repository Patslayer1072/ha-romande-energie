"""Cost accumulation for the Romande Energie integration."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
from typing import Any

from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfEnergy
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter

from .const import (
    CONF_EXPORT_PRICE_ENTITY,
    CONF_IMPORT_PRICE_ENTITY,
    CONF_WORKDAY_ENTITY,
    DOMAIN,
    PERIOD_HC,
    PERIOD_HP,
    SAVE_DELAY,
    STORAGE_VERSION,
)
from .tariff import Tariff, price_to_ct_per_kwh

_LOGGER = logging.getLogger(__name__)

PERIODS = ("day", "month", "quarter", "year")
# A single reading jump above this is treated as a glitch, not consumption.
MAX_DELTA_KWH = 500.0


def _period_key(name: str, now: datetime) -> str:
    if name == "day":
        return now.strftime("%Y-%m-%d")
    if name == "month":
        return now.strftime("%Y-%m")
    if name == "quarter":
        return f"{now.year}-Q{(now.month - 1) // 3 + 1}"
    return now.strftime("%Y")


def _period_start(name: str, now: datetime) -> datetime:
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if name in ("month", "quarter", "year"):
        start = start.replace(day=1)
    if name == "quarter":
        start = start.replace(month=3 * ((now.month - 1) // 3) + 1)
    if name == "year":
        start = start.replace(month=1)
    return start


def _empty_period(name: str, now: datetime) -> dict[str, Any]:
    return {
        "key": _period_key(name, now),
        "start": _period_start(name, now).isoformat(),
        "import_cost": 0.0,
        "export_revenue": 0.0,
        "import_kwh": 0.0,
        "export_kwh": 0.0,
        "export_market_value": 0.0,
    }


def _to_kwh(state: State | None) -> float | None:
    """Return an energy state in kWh, or None if not usable."""
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN, ""):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    unit = state.attributes.get("unit_of_measurement") or UnitOfEnergy.KILO_WATT_HOUR
    try:
        return EnergyConverter.convert(value, unit, UnitOfEnergy.KILO_WATT_HOUR)
    except Exception:  # noqa: BLE001 - unknown unit
        _LOGGER.warning("Unknown energy unit for %s: %s", state.entity_id, unit)
        return None


class CostTracker:
    """Track import cost / export revenue from cumulative energy sensors."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        tariff: Tariff,
        import_entity: str,
        export_entity: str | None,
        import_hc_entity: str | None = None,
        export_entity_2: str | None = None,
    ) -> None:
        """Initialise the tracker.

        With import_hc_entity set, the meter provides separate tariff
        registers: import_entity counts peak (HP) energy only and
        import_hc_entity off-peak (HC) energy, so the period comes from the
        meter itself instead of the schedule. export_entity_2 is a second
        feed-in register added to the first.
        """
        self.hass = hass
        self.tariff = tariff
        self.import_entity = import_entity
        self.export_entity = export_entity
        self.import_hc_entity = import_hc_entity
        self.export_entity_2 = export_entity_2
        # entity_id -> (kind, forced period or None)
        self.roles: dict[str, tuple[str, str | None]] = {}
        if import_hc_entity:
            self.roles[import_entity] = ("import", PERIOD_HP)
            self.roles[import_hc_entity] = ("import", PERIOD_HC)
        else:
            self.roles[import_entity] = ("import", None)
        for entity in (export_entity, export_entity_2):
            if entity:
                self.roles[entity] = ("export", None)
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}"
        )
        self.data: dict[str, Any] = {}
        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self.period: str = tariff.period(dt_util.now())

    # ------------------------------------------------------------------ setup
    async def async_setup(self) -> None:
        """Load stored data and start listening."""
        stored = await self._store.async_load() or {}
        now = dt_util.now()
        last: dict[str, float | None] = dict(stored.get("last", {}))
        # Migrate v1.0-1.3 storage (one import / one export reading).
        if "last" not in stored:
            if stored.get("last_import") is not None:
                last[self.import_entity] = stored["last_import"]
            if self.export_entity and stored.get("last_export") is not None:
                last[self.export_entity] = stored["last_export"]
        self.data = {
            "last": {entity: last.get(entity) for entity in self.roles},
            "totals": {
                "import_cost": 0.0,
                "export_revenue": 0.0,
                "import_hp_kwh": 0.0,
                "import_hc_kwh": 0.0,
                "import_cost_hp": 0.0,
                "import_cost_hc": 0.0,
                "export_kwh": 0.0,
                **stored.get("totals", {}),
            },
            "periods": {
                name: {
                    **_empty_period(name, now),
                    **(stored.get("periods", {}).get(name) or {}),
                }
                for name in PERIODS
            },
        }
        self._rollover(now)
        self.period = self._current_period(now)

        self._unsubs.append(
            async_track_state_change_event(
                self.hass, list(self.roles), self._on_energy_change
            )
        )
        self._unsubs.append(
            async_track_time_change(self.hass, self._on_minute, second=0)
        )
        # Price inputs: refresh price sensors when they change.
        price_entities = [
            e
            for e in (
                self.tariff.opts.get(CONF_IMPORT_PRICE_ENTITY),
                self.tariff.opts.get(CONF_EXPORT_PRICE_ENTITY),
                self.tariff.opts.get(CONF_WORKDAY_ENTITY),
            )
            if e
        ]
        if price_entities:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, price_entities, self._on_price_input_change
                )
            )

        # Initialise last readings if none were stored (first start).
        for entity, value in self.data["last"].items():
            if value is None:
                self.data["last"][entity] = _to_kwh(self.hass.states.get(entity))
        self._save()

    async def async_unload(self) -> None:
        """Stop listening and flush data."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        await self._store.async_save(self.data)

    async def async_remove(self) -> None:
        """Delete stored data."""
        await self._store.async_remove()

    # -------------------------------------------------------------- listeners
    @callback
    def async_add_listener(self, update_callback: CALLBACK_TYPE) -> Callable[[], None]:
        """Register an entity update callback."""
        self._listeners.append(update_callback)

        @callback
        def remove() -> None:
            self._listeners.remove(update_callback)

        return remove

    @callback
    def _notify(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()

    @callback
    def _save(self) -> None:
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)

    # ----------------------------------------------------------------- prices
    def _is_workday(self) -> bool | None:
        entity = self.tariff.opts.get(CONF_WORKDAY_ENTITY)
        if not entity:
            return None
        state = self.hass.states.get(entity)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        return state.state == STATE_ON

    def _current_period(self, now: datetime) -> str:
        return self.tariff.period(now, self._is_workday())

    def _entity_price_ct(self, entity: str | None) -> float | None:
        if not entity:
            return None
        state = self.hass.states.get(entity)
        if state is None:
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        return price_to_ct_per_kwh(
            value, state.attributes.get("unit_of_measurement"), self.tariff.eur_chf
        )

    @property
    def import_price_override(self) -> bool:
        """True when an external entity provides the import price."""
        return bool(self.tariff.opts.get(CONF_IMPORT_PRICE_ENTITY))

    @property
    def uses_meter_registers(self) -> bool:
        """True when HP/HC come from separate meter registers."""
        return self.import_hc_entity is not None

    def import_price(self, period: str | None = None) -> float | None:
        """Import price incl. VAT, CHF/kWh (current period by default)."""
        if self.import_price_override:
            ct = self._entity_price_ct(self.tariff.opts[CONF_IMPORT_PRICE_ENTITY])
            return None if ct is None else ct / 100
        return self.tariff.import_price(period or self.period)

    @property
    def export_dynamic(self) -> bool:
        """True when the feed-in base price comes from an entity."""
        return bool(self.tariff.opts.get(CONF_EXPORT_PRICE_ENTITY))

    def export_base_ct(self) -> float | None:
        """Feed-in base (market) price without GO bonus/VAT, ct/kWh."""
        if self.export_dynamic:
            return self._entity_price_ct(self.tariff.opts[CONF_EXPORT_PRICE_ENTITY])
        return self.tariff.export_base_fixed

    def export_price(self, now: datetime | None = None) -> float | None:
        """Current feed-in price, CHF/kWh."""
        now = now or dt_util.now()
        base = self.export_base_ct()
        if base is None:
            return None
        return self.tariff.export_price(now, base)

    # ---------------------------------------------------------------- updates
    def _rollover(self, now: datetime) -> bool:
        changed = False
        for name in PERIODS:
            if self.data["periods"][name]["key"] != _period_key(name, now):
                self.data["periods"][name] = _empty_period(name, now)
                changed = True
        return changed

    @callback
    def _on_minute(self, now: datetime) -> None:
        now = dt_util.as_local(now)
        changed = self._rollover(now)
        period = self._current_period(now)
        if period != self.period:
            self.period = period
            changed = True
        if changed:
            self._save()
            self._notify()

    @callback
    def _on_price_input_change(self, event: Event[EventStateChangedData]) -> None:
        self.period = self._current_period(dt_util.now())
        self._notify()

    @callback
    def _on_energy_change(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        new_kwh = _to_kwh(event.data["new_state"])
        if new_kwh is None:
            return
        kind, forced_period = self.roles[entity_id]
        is_import = kind == "import"
        last = self.data["last"].get(entity_id)
        self.data["last"][entity_id] = new_kwh
        if last is None:
            self._save()
            return
        delta = new_kwh - last
        if delta <= 0:
            if delta < 0:
                _LOGGER.debug("%s: meter reset or decreasing, ignored", entity_id)
            self._save()
            return
        if delta > MAX_DELTA_KWH:
            _LOGGER.warning(
                "%s: jump of %.1f kWh ignored (outlier)", entity_id, delta
            )
            self._save()
            return

        now = dt_util.now()
        self._rollover(now)
        self.period = self._current_period(now)
        totals = self.data["totals"]
        if is_import:
            period = forced_period or self.period
            price = self.import_price(period)
            if price is None:
                _LOGGER.debug("Import price unavailable, %.4f kWh not valued", delta)
                price = 0.0
            amount = delta * price
            totals["import_cost"] += amount
            hc = period == PERIOD_HC
            totals["import_hc_kwh" if hc else "import_hp_kwh"] += delta
            totals["import_cost_hc" if hc else "import_cost_hp"] += amount
            for name in PERIODS:
                self.data["periods"][name]["import_cost"] += amount
                self.data["periods"][name]["import_kwh"] += delta
        else:
            base = self.export_base_ct()
            if base is None:
                _LOGGER.debug("Export price unavailable, %.4f kWh not valued", delta)
                base = 0.0
            amount = delta * self.tariff.export_price(now, base)
            market_value = delta * base / 100
            totals["export_revenue"] += amount
            totals["export_kwh"] += delta
            for name in PERIODS:
                self.data["periods"][name]["export_revenue"] += amount
                self.data["periods"][name]["export_kwh"] += delta
                self.data["periods"][name]["export_market_value"] += market_value
        self._save()
        self._notify()

    # ------------------------------------------------------------ accessors
    def period_value(self, name: str, field: str) -> float:
        """Return an accumulated value for day/month/year."""
        return self.data["periods"][name][field]

    def period_start(self, name: str) -> datetime:
        """Return the start of the current day/month/year period."""
        parsed = dt_util.parse_datetime(self.data["periods"][name]["start"])
        return parsed or _period_start(name, dt_util.now())

    def total(self, field: str) -> float:
        """Return a lifetime total."""
        return self.data["totals"][field]

    def quarter_avg_market_price(self) -> float | None:
        """Average feed-in market price this quarter (weighted by own injection), CHF/kWh."""
        quarter = self.data["periods"]["quarter"]
        if quarter["export_kwh"] <= 0:
            return None
        return quarter["export_market_value"] / quarter["export_kwh"]

    def min_remuneration_topup(self) -> float:
        """Estimated quarterly top-up up to the minimum remuneration, CHF."""
        minimum = self.tariff.min_remuneration
        avg = self.quarter_avg_market_price()
        if minimum <= 0 or avg is None:
            return 0.0
        gap = max(0.0, minimum / 100 - avg)
        return gap * self.data["periods"]["quarter"]["export_kwh"]

    def bill_estimate_month(self) -> float:
        """Estimated net bill for the current month, CHF incl. VAT."""
        month = self.data["periods"]["month"]
        return month["import_cost"] + self.tariff.fixed_month() - month["export_revenue"]

    @callback
    def async_reset(self) -> None:
        """Reset all accumulated values (keeps the last meter readings)."""
        now = dt_util.now()
        for key in self.data["totals"]:
            self.data["totals"][key] = 0.0
        for name in PERIODS:
            self.data["periods"][name] = _empty_period(name, now)
        self._save()
        self._notify()
