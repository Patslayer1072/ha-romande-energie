"""Pure cost estimation from hourly energy data (no Home Assistant imports)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta

from .const import PERIOD_HC, PERIOD_HP
from .tariff import Tariff

DAYS_PER_MONTH = 365.25 / 12

Hourly = Iterable[tuple[datetime, float]]  # (local hour start, kWh during that hour)


@dataclass
class Totals:
    """Energy and money for one window. Money in CHF incl. VAT (import)."""

    import_kwh_hp: float = 0.0
    import_kwh_hc: float = 0.0
    import_cost: float = 0.0
    import_cost_hc: float = 0.0
    export_kwh: float = 0.0
    export_revenue: float = 0.0
    hours: int = field(default=0, repr=False)

    @property
    def import_kwh(self) -> float:
        """Total imported energy."""
        return self.import_kwh_hp + self.import_kwh_hc

    @property
    def import_cost_hp(self) -> float:
        """Import cost during peak hours (or single rate)."""
        return self.import_cost - self.import_cost_hc

    def scaled(self, factor: float) -> Totals:
        """Return a copy multiplied by factor (for projections)."""
        values = {f.name: getattr(self, f.name) * factor for f in fields(self)}
        values["hours"] = round(self.hours * factor)
        return Totals(**values)

    def __add__(self, other: Totals) -> Totals:
        return Totals(
            **{f.name: getattr(self, f.name) + getattr(other, f.name) for f in fields(self)}
        )

    def as_dict(self) -> dict[str, float]:
        """Rounded dict for responses/attributes."""
        data = asdict(self)
        data.pop("hours")
        data["import_kwh"] = self.import_kwh
        data["import_cost_hp"] = self.import_cost_hp
        return {key: round(value, 3) for key, value in data.items()}


def cost_from_hourly(
    tariff: Tariff,
    imports: Hourly,
    exports: Hourly,
    export_base_ct: float,
    hour_shift_days: int = 0,
    imports_hc: Hourly | None = None,
    imports_scheduled: Hourly | None = None,
) -> Totals:
    """Price hourly energy with the current tariff.

    hour_shift_days moves the timestamps before pricing them (used to price
    last year's data as if it happened this year; 364 days keeps weekdays).

    When imports_hc is given, the meter has separate tariff registers:
    `imports` holds peak (HP) energy only and `imports_hc` off-peak energy,
    so the schedule is not used to split them. imports_scheduled is extra
    import energy (e.g. from a backup meter filling history gaps) that is
    always split by the schedule.
    """
    shift = timedelta(days=hour_shift_days)
    totals = Totals()
    hours: set[datetime] = set()
    registers = imports_hc is not None
    tagged = [(start, kwh, PERIOD_HP if registers else None) for start, kwh in imports]
    if registers:
        tagged += [(start, kwh, PERIOD_HC) for start, kwh in imports_hc]
    tagged += [(start, kwh, None) for start, kwh in imports_scheduled or []]
    for start, kwh, forced in tagged:
        if kwh <= 0:
            continue
        when = start + shift
        hours.add(when)
        period = forced or tariff.period(when)
        cost = kwh * tariff.import_price(period)
        totals.import_cost += cost
        if period == PERIOD_HC and tariff.is_double:
            totals.import_kwh_hc += kwh
            totals.import_cost_hc += cost
        else:
            totals.import_kwh_hp += kwh
    for start, kwh in exports:
        if kwh <= 0:
            continue
        when = start + shift
        hours.add(when)
        totals.export_kwh += kwh
        totals.export_revenue += kwh * tariff.export_price(when, export_base_ct)
    totals.hours = len(hours)
    return totals


def fill_gaps(
    covered: set[datetime], backup: Iterable[tuple[datetime, float]]
) -> list[tuple[datetime, float]]:
    """Backup rows for the hours the main meter has no data for."""
    return [(start, kwh) for start, kwh in backup if start not in covered]


def fixed_costs(tariff: Tariff, days: float) -> float:
    """Monthly fixed costs prorated over a number of days, CHF incl. VAT."""
    return tariff.fixed_month() * days / DAYS_PER_MONTH


def build_result(
    tariff: Tariff,
    start: datetime,
    end: datetime,
    split: datetime,
    actual: Totals,
    projected: Totals,
    method: str,
) -> dict:
    """Assemble the response: measured part + projected part + fixed costs."""
    days = (end - start).total_seconds() / 86400
    fixed = fixed_costs(tariff, days)
    total = actual + projected
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "measured_until": split.isoformat(),
        "method": method,
        "days": round(days, 2),
        "measured": actual.as_dict(),
        "projected": projected.as_dict(),
        "total": total.as_dict(),
        "fixed_costs": round(fixed, 2),
        "net_cost": round(total.import_cost + fixed - total.export_revenue, 2),
        "currency": "CHF",
    }


def period_bounds(name: str, now: datetime) -> tuple[datetime, datetime]:
    """Start and end of the current month / quarter / year (local)."""
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if name == "quarter":
        start = start.replace(month=3 * ((now.month - 1) // 3) + 1)
        months = 3
    elif name == "year":
        start = start.replace(month=1)
        months = 12
    else:
        months = 1
    month_index = start.month - 1 + months
    end = start.replace(year=start.year + month_index // 12, month=month_index % 12 + 1)
    return start, end
