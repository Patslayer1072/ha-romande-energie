"""Pure tariff logic (no Home Assistant imports, unit-testable)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

from .const import (
    CONF_ENERGY_HC,
    CONF_ENERGY_HP,
    CONF_EUR_CHF_RATE,
    CONF_MIN_REMUNERATION,
    CONF_EXPORT_PRICE,
    CONF_EXPORT_VAT,
    CONF_FIXED_TAXES,
    CONF_GO_BONUS_SUMMER,
    CONF_GO_BONUS_WINTER,
    CONF_GRID_HC,
    CONF_GRID_HP,
    CONF_HP_DAYS,
    CONF_HP_END,
    CONF_HP_START,
    CONF_METERING,
    CONF_SUBSCRIPTION,
    CONF_VAT_EXEMPT,
    CONF_VAT_RATE,
    DEFAULT_OPTIONS,
    PER_KWH_TAX_KEYS,
    PERIOD_HC,
    PERIOD_HP,
    TARIFF_DOUBLE,
    WEEKDAYS,
)

WINTER_MONTHS = frozenset({1, 2, 3, 10, 11, 12})  # quarters Q1 and Q4


def parse_time(value: str | time) -> time:
    """Parse 'HH:MM' or 'HH:MM:SS' into a time."""
    if isinstance(value, time):
        return value
    parts = [int(p) for p in str(value).split(":")]
    while len(parts) < 3:
        parts.append(0)
    return time(parts[0], parts[1], parts[2])


@dataclass(frozen=True)
class PriceBreakdown:
    """Per-kWh breakdown for one tariff period, in ct/kWh excluding VAT."""

    energy: float
    grid: float
    taxes: float
    taxes_vat_exempt: float
    vat_rate: float

    @property
    def total_excl_vat(self) -> float:
        """Total excluding VAT, ct/kWh."""
        return self.energy + self.grid + self.taxes

    @property
    def vat(self) -> float:
        """VAT amount, ct/kWh."""
        base = self.energy + self.grid + self.taxes - self.taxes_vat_exempt
        return base * self.vat_rate / 100

    @property
    def total(self) -> float:
        """Total including VAT, ct/kWh."""
        return self.total_excl_vat + self.vat


class Tariff:
    """Romande Energie style tariff built from user options."""

    def __init__(self, tariff_type: str, options: Mapping[str, Any]) -> None:
        """Initialise from config entry options (missing keys use defaults)."""
        self.tariff_type = tariff_type
        self.opts: dict[str, Any] = {**DEFAULT_OPTIONS, **options}
        self.hp_days = {
            WEEKDAYS.index(d) for d in self.opts[CONF_HP_DAYS] if d in WEEKDAYS
        }
        self.vat_exempt = set(self.opts[CONF_VAT_EXEMPT] or [])
        self.hp_start = parse_time(self.opts[CONF_HP_START])
        self.hp_end = parse_time(self.opts[CONF_HP_END])

    @property
    def is_double(self) -> bool:
        """Return True for the HP/HC tariff."""
        return self.tariff_type == TARIFF_DOUBLE

    def _f(self, key: str) -> float:
        return float(self.opts.get(key) or 0.0)

    @property
    def vat_rate(self) -> float:
        """VAT rate in percent."""
        return self._f(CONF_VAT_RATE)

    def period(self, now: datetime, is_workday: bool | None = None) -> str:
        """Return the tariff period (hp/hc) for a local datetime."""
        if not self.is_double:
            return PERIOD_HP
        if is_workday is False:
            return PERIOD_HC
        if now.weekday() not in self.hp_days:
            return PERIOD_HC
        current = now.time()
        if self.hp_start == self.hp_end:
            in_hp = True
        elif self.hp_start < self.hp_end:
            in_hp = self.hp_start <= current < self.hp_end
        else:  # window crosses midnight
            in_hp = current >= self.hp_start or current < self.hp_end
        return PERIOD_HP if in_hp else PERIOD_HC

    def taxes_per_kwh(self) -> float:
        """Sum of per-kWh public taxes and fees, ct/kWh excluding VAT."""
        return sum(self._f(key) for key in PER_KWH_TAX_KEYS)

    def breakdown(self, period: str) -> PriceBreakdown:
        """Return the price breakdown for a period."""
        hc = period == PERIOD_HC and self.is_double
        return PriceBreakdown(
            energy=self._f(CONF_ENERGY_HC if hc else CONF_ENERGY_HP),
            grid=self._f(CONF_GRID_HC if hc else CONF_GRID_HP),
            taxes=self.taxes_per_kwh(),
            taxes_vat_exempt=sum(
                self._f(key) for key in PER_KWH_TAX_KEYS if key in self.vat_exempt
            ),
            vat_rate=self.vat_rate,
        )

    def import_price(self, period: str) -> float:
        """Import price including VAT, CHF/kWh."""
        return self.breakdown(period).total / 100

    def go_bonus(self, now: datetime) -> float:
        """Guarantee-of-origin bonus for the quarter, ct/kWh."""
        if now.month in WINTER_MONTHS:
            return self._f(CONF_GO_BONUS_WINTER)
        return self._f(CONF_GO_BONUS_SUMMER)

    @property
    def eur_chf(self) -> float:
        """Exchange rate used for prices published in EUR."""
        return self._f(CONF_EUR_CHF_RATE) or 1.0

    @property
    def export_base_fixed(self) -> float:
        """Configured fixed feed-in base price, ct/kWh."""
        return self._f(CONF_EXPORT_PRICE)

    @property
    def min_remuneration(self) -> float:
        """Quarterly minimum remuneration, ct/kWh (0 = disabled)."""
        return self._f(CONF_MIN_REMUNERATION)

    def export_price(self, now: datetime, base_override_ct: float | None = None) -> float:
        """Feed-in price, CHF/kWh.

        base_override_ct replaces the configured base feed-in price (for a
        quarterly / dynamic price coming from another entity); the GO bonus
        is always added on top.
        """
        base = self._f(CONF_EXPORT_PRICE) if base_override_ct is None else base_override_ct
        price = base + self.go_bonus(now)
        if self.opts[CONF_EXPORT_VAT]:
            price *= 1 + self.vat_rate / 100
        return price / 100

    def fixed_month(self) -> float:
        """Monthly fixed costs including VAT, CHF/month."""
        vat = 1 + self.vat_rate / 100
        subscription = (self._f(CONF_SUBSCRIPTION) + self._f(CONF_METERING)) * vat
        taxes = self._f(CONF_FIXED_TAXES)
        if CONF_FIXED_TAXES not in self.vat_exempt:
            taxes *= vat
        return subscription + taxes


def price_to_ct_per_kwh(value: float, unit: str | None, eur_chf: float = 1.0) -> float:
    """Convert a price state to ct/kWh (CHF) based on its unit of measurement."""
    unit_l = (unit or "").lower().replace(" ", "")
    if "eur" in unit_l or "€" in unit_l:
        value *= eur_chf
    if unit_l.startswith(("ct", "rp", "cts", "centime")):
        return value
    if "/mwh" in unit_l:
        return value / 10  # CHF/MWh -> ct/kWh
    return value * 100  # CHF/kWh (default)
