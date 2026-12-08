"""Constants for the Romande Energie cost tracking integration."""

from __future__ import annotations

DOMAIN = "romande_energie_costs"

# Config entry data (set in the config flow)
CONF_TARIFF_TYPE = "tariff_type"
CONF_IMPORT_ENTITY = "import_entity"
CONF_EXPORT_ENTITY = "export_entity"
CONF_IMPORT_HC_ENTITY = "import_hc_entity"
CONF_EXPORT_ENTITY_2 = "export_entity_2"

TARIFF_SIMPLE = "simple"
TARIFF_DOUBLE = "double"

# Options: per-kWh positions, in ct/kWh excluding VAT
CONF_ENERGY_HP = "energy_hp"
CONF_ENERGY_HC = "energy_hc"
CONF_GRID_HP = "grid_hp"
CONF_GRID_HC = "grid_hc"
CONF_TAX_FEDERAL_SUPPLEMENT = "tax_federal_supplement"
CONF_TAX_WINTER_RESERVE = "tax_winter_reserve"
CONF_TAX_FEDERAL_OTHER = "tax_federal_other"
CONF_TAX_CANTONAL = "tax_cantonal"
CONF_FEE_CANTONAL = "fee_cantonal"
CONF_FEE_COMMUNAL = "fee_communal"
CONF_TAX_COMMUNAL_SPECIFIC = "tax_communal_specific"
CONF_TAX_OTHER = "tax_other"

# Options: monthly fixed amounts, in CHF/month excluding VAT
CONF_SUBSCRIPTION = "subscription_month"
CONF_METERING = "metering_month"
CONF_FIXED_TAXES = "fixed_taxes_month"

# Options: VAT
CONF_VAT_RATE = "vat_rate"
CONF_VAT_EXEMPT = "vat_exempt_items"

# Options: feed-in (reprise)
CONF_EXPORT_PRICE = "export_price"
CONF_GO_BONUS_WINTER = "go_bonus_winter"
CONF_GO_BONUS_SUMMER = "go_bonus_summer"
CONF_EXPORT_VAT = "export_vat"
CONF_EXPORT_PRICE_ENTITY = "export_price_entity"
CONF_EUR_CHF_RATE = "eur_chf_rate"
CONF_MIN_REMUNERATION = "min_remuneration"

# Options: external import price (dynamic tariff)
CONF_IMPORT_PRICE_ENTITY = "import_price_entity"

# Options: forecast
CONF_FORECAST_PERIOD = "forecast_period"
CONF_FORECAST_METHOD = "forecast_method"
CONF_FORECAST_DAYS = "forecast_days"
CONF_HISTORY_IMPORT_ENTITY = "history_import_entity"
CONF_HISTORY_EXPORT_ENTITY = "history_export_entity"
METHOD_LAST_YEAR = "last_year"
METHOD_RECENT = "recent"
FORECAST_PERIODS = ["month", "quarter", "year"]

# Options: HP/HC schedule
CONF_HP_DAYS = "hp_days"
CONF_HP_START = "hp_start"
CONF_HP_END = "hp_end"
CONF_WORKDAY_ENTITY = "workday_entity"

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

PER_KWH_TAX_KEYS: tuple[str, ...] = (
    CONF_TAX_FEDERAL_SUPPLEMENT,
    CONF_TAX_WINTER_RESERVE,
    CONF_TAX_FEDERAL_OTHER,
    CONF_TAX_CANTONAL,
    CONF_FEE_CANTONAL,
    CONF_FEE_COMMUNAL,
    CONF_TAX_COMMUNAL_SPECIFIC,
    CONF_TAX_OTHER,
)

# Items that may be exempt from VAT (e.g. the Vaud cantonal tax).
VAT_EXEMPTABLE_KEYS = (*PER_KWH_TAX_KEYS, "fixed_taxes_month")

# Defaults. Prices are left at 0 on purpose: they must be copied from the
# invoice / the official tariff sheet of the commune. The schedule follows the
# Romande Energie "tarif double" in force since 2025 (HP Mon-Fri 17h-22h).
# GO bonuses: 1.5 ct winter quarters / 0.5 ct summer quarters (RE 2026-2027).
DEFAULT_OPTIONS: dict = {
    CONF_ENERGY_HP: 0.0,
    CONF_ENERGY_HC: 0.0,
    CONF_GRID_HP: 0.0,
    CONF_GRID_HC: 0.0,
    CONF_TAX_FEDERAL_SUPPLEMENT: 0.0,
    CONF_TAX_WINTER_RESERVE: 0.0,
    CONF_TAX_FEDERAL_OTHER: 0.0,
    CONF_TAX_CANTONAL: 0.0,
    CONF_FEE_CANTONAL: 0.0,
    CONF_FEE_COMMUNAL: 0.0,
    CONF_TAX_COMMUNAL_SPECIFIC: 0.0,
    CONF_TAX_OTHER: 0.0,
    CONF_SUBSCRIPTION: 0.0,
    CONF_METERING: 0.0,
    CONF_FIXED_TAXES: 0.0,
    CONF_VAT_RATE: 8.1,
    CONF_VAT_EXEMPT: ["tax_cantonal"],
    CONF_EXPORT_PRICE: 0.0,
    CONF_GO_BONUS_WINTER: 1.5,
    CONF_GO_BONUS_SUMMER: 0.5,
    CONF_EXPORT_VAT: False,
    CONF_EUR_CHF_RATE: 0.93,
    CONF_MIN_REMUNERATION: 0.0,
    CONF_FORECAST_PERIOD: "quarter",
    CONF_FORECAST_METHOD: METHOD_LAST_YEAR,
    CONF_FORECAST_DAYS: 28,
    CONF_HP_DAYS: ["mon", "tue", "wed", "thu", "fri"],
    CONF_HP_START: "17:00:00",
    CONF_HP_END: "22:00:00",
}

PERIOD_HP = "hp"
PERIOD_HC = "hc"

STORAGE_VERSION = 1
SAVE_DELAY = 30
