"""Cost estimates and forecasts from recorder long-term statistics."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HISTORY_EXPORT_ENTITY,
    CONF_HISTORY_IMPORT_ENTITY,
    METHOD_LAST_YEAR,
    METHOD_RECENT,
)
from .estimate import (  # noqa: F401
    Totals,
    build_result,
    cost_from_hourly,
    fill_gaps,
    period_bounds,
)
from .tracker import CostTracker

SHIFT_DAYS = 364  # one year back, same weekday
MIN_COVERAGE = 0.8  # share of hours that must exist one year back


def _fetch(
    hass: HomeAssistant, start: datetime, end: datetime, ids: set[str]
) -> dict[str, list[dict[str, Any]]]:
    return statistics_during_period(
        hass,
        start,
        end,
        ids,
        "hour",
        {"energy": UnitOfEnergy.KILO_WATT_HOUR},
        {"change"},
    )


def _rows(stats: dict[str, list[dict[str, Any]]], entity_id: str | None) -> list[tuple[datetime, float]]:
    if not entity_id:
        return []
    rows: list[tuple[datetime, float]] = []
    for row in stats.get(entity_id, []):
        start = row["start"]
        if isinstance(start, (int, float)):
            start = dt_util.utc_from_timestamp(start)
        rows.append((dt_util.as_local(start), float(row.get("change") or 0.0)))
    return rows


Rows = list[tuple[datetime, float]]


async def _hourly(
    hass: HomeAssistant, tracker: CostTracker, start: datetime, end: datetime
) -> dict[str, Any]:
    """Hourly energy for the window, as keyword arguments for cost_from_hourly.

    The two feed-in registers are merged. When backup ("history") meters are
    configured, they fill the hours the main meter has no statistics for
    (e.g. before the P1 reader was installed); that energy is split HP/HC
    by the schedule.
    """
    registers = tracker.uses_meter_registers
    empty: dict[str, Any] = {
        "imports": [],
        "exports": [],
        "imports_hc": [] if registers else None,
        "imports_scheduled": [],
    }
    if end <= start:
        return empty
    backup_import = tracker.tariff.opts.get(CONF_HISTORY_IMPORT_ENTITY)
    backup_export = tracker.tariff.opts.get(CONF_HISTORY_EXPORT_ENTITY)
    ids = set(tracker.roles) | {e for e in (backup_import, backup_export) if e}
    stats = await get_instance(hass).async_add_executor_job(_fetch, hass, start, end, ids)

    imports = _rows(stats, tracker.import_entity)
    imports_hc = _rows(stats, tracker.import_hc_entity) if registers else None
    exports = _rows(stats, tracker.export_entity) + _rows(stats, tracker.export_entity_2)

    imports_scheduled: Rows = []
    if backup_import:
        covered = {t for t, _ in imports} | {t for t, _ in imports_hc or []}
        imports_scheduled = fill_gaps(covered, _rows(stats, backup_import))
    if backup_export and tracker.export_entity:
        covered = {t for t, _ in exports}
        exports += fill_gaps(covered, _rows(stats, backup_export))
    return {
        "imports": imports,
        "exports": exports,
        "imports_hc": imports_hc,
        "imports_scheduled": imports_scheduled,
    }


def _export_base_ct(tracker: CostTracker) -> float:
    """Feed-in base price used for estimates, ct/kWh."""
    if tracker.export_dynamic:
        avg = tracker.quarter_avg_market_price()
        if avg is not None:
            return avg * 100
    return tracker.export_base_ct() or 0.0


async def async_estimate(
    hass: HomeAssistant,
    tracker: CostTracker,
    start: datetime,
    end: datetime,
    method: str = METHOD_LAST_YEAR,
    reference_days: int = 28,
) -> dict[str, Any]:
    """Estimate costs between start and end with the current tariff.

    The part already elapsed is priced from measured hourly statistics; the
    remaining part is projected either from the last `reference_days` days
    (scaled to the remaining duration) or from the same period one year ago.
    """
    tariff = tracker.tariff
    base_ct = _export_base_ct(tracker)
    now_hour = dt_util.now().replace(minute=0, second=0, microsecond=0)
    split = min(max(now_hour, start), end)

    data = await _hourly(hass, tracker, start, split)
    measured = cost_from_hourly(tariff, export_base_ct=base_ct, **data)

    projected = Totals()
    fallback = False
    if split < end:
        remaining_hours = (end - split).total_seconds() / 3600
        if method == METHOD_LAST_YEAR:
            shift = timedelta(days=SHIFT_DAYS)
            data = await _hourly(hass, tracker, split - shift, end - shift)
            projected = cost_from_hourly(
                tariff, export_base_ct=base_ct, hour_shift_days=SHIFT_DAYS, **data
            )
            # Not enough history one year back (new meter): fall back.
            if projected.hours < MIN_COVERAGE * remaining_hours:
                fallback = True
                method = METHOD_RECENT
        if method == METHOD_RECENT:
            ref_start = split - timedelta(days=reference_days)
            data = await _hourly(hass, tracker, ref_start, split)
            reference = cost_from_hourly(tariff, export_base_ct=base_ct, **data)
            factor = (end - split).total_seconds() / (reference_days * 86400)
            projected = reference.scaled(factor)

    result = build_result(tariff, start, end, split, measured, projected, method)
    result["fallback"] = fallback
    if method == METHOD_RECENT:
        result["reference_days"] = reference_days
    return result
