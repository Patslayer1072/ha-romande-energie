"""Config flow for Romande Energie cost tracking."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .const import (
    CONF_ENERGY_HC,
    CONF_ENERGY_HP,
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_ENTITY_2,
    CONF_EXPORT_PRICE,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_EXPORT_VAT,
    CONF_EUR_CHF_RATE,
    CONF_MIN_REMUNERATION,
    CONF_FEE_CANTONAL,
    CONF_FEE_COMMUNAL,
    CONF_FORECAST_DAYS,
    CONF_FORECAST_METHOD,
    CONF_FORECAST_PERIOD,
    CONF_FIXED_TAXES,
    CONF_GO_BONUS_SUMMER,
    CONF_GO_BONUS_WINTER,
    CONF_GRID_HC,
    CONF_GRID_HP,
    CONF_HISTORY_EXPORT_ENTITY,
    CONF_HISTORY_IMPORT_ENTITY,
    CONF_HP_DAYS,
    CONF_HP_END,
    CONF_HP_START,
    CONF_IMPORT_ENTITY,
    CONF_IMPORT_HC_ENTITY,
    CONF_IMPORT_PRICE_ENTITY,
    CONF_METERING,
    CONF_SUBSCRIPTION,
    CONF_TARIFF_TYPE,
    CONF_TAX_CANTONAL,
    CONF_TAX_COMMUNAL_SPECIFIC,
    CONF_TAX_FEDERAL_OTHER,
    CONF_TAX_FEDERAL_SUPPLEMENT,
    CONF_TAX_OTHER,
    CONF_TAX_WINTER_RESERVE,
    CONF_VAT_EXEMPT,
    CONF_VAT_RATE,
    CONF_WORKDAY_ENTITY,
    DEFAULT_OPTIONS,
    DOMAIN,
    FORECAST_PERIODS,
    METHOD_LAST_YEAR,
    METHOD_RECENT,
    TARIFF_DOUBLE,
    TARIFF_SIMPLE,
    VAT_EXEMPTABLE_KEYS,
    WEEKDAYS,
)

ENERGY_SENSOR = EntitySelector(
    EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.ENERGY)
)
ANY_SENSOR = EntitySelector(EntitySelectorConfig(domain=["sensor", "input_number", "number"]))
WORKDAY_SENSOR = EntitySelector(EntitySelectorConfig(domain="binary_sensor"))
TARIFF_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[TARIFF_SIMPLE, TARIFF_DOUBLE],
        mode=SelectSelectorMode.LIST,
        translation_key=CONF_TARIFF_TYPE,
    )
)


def _num(unit: str, maximum: float = 1000) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(
            min=0, max=maximum, step="any", mode=NumberSelectorMode.BOX, unit_of_measurement=unit
        )
    )


CT_KWH = _num("ct/kWh")
CHF_MONTH = _num("CHF/mois")
PERCENT = _num("%", 100)

SECTION_KEYS: dict[str, tuple[str, ...]] = {
    "energy": (CONF_ENERGY_HP, CONF_ENERGY_HC),
    "grid": (CONF_GRID_HP, CONF_GRID_HC),
    "taxes": (
        CONF_TAX_FEDERAL_SUPPLEMENT,
        CONF_TAX_WINTER_RESERVE,
        CONF_TAX_FEDERAL_OTHER,
        CONF_TAX_CANTONAL,
        CONF_FEE_CANTONAL,
        CONF_FEE_COMMUNAL,
        CONF_TAX_COMMUNAL_SPECIFIC,
        CONF_TAX_OTHER,
    ),
    "fixed": (CONF_SUBSCRIPTION, CONF_METERING, CONF_FIXED_TAXES),
    "vat": (CONF_VAT_RATE, CONF_VAT_EXEMPT),
    "feed_in": (
        CONF_EXPORT_PRICE,
        CONF_GO_BONUS_WINTER,
        CONF_GO_BONUS_SUMMER,
        CONF_EXPORT_VAT,
        CONF_EXPORT_PRICE_ENTITY,
        CONF_EUR_CHF_RATE,
        CONF_MIN_REMUNERATION,
    ),
    "schedule": (CONF_HP_DAYS, CONF_HP_START, CONF_HP_END, CONF_WORKDAY_ENTITY),
    "forecast": (
        CONF_FORECAST_PERIOD,
        CONF_FORECAST_METHOD,
        CONF_FORECAST_DAYS,
        CONF_HISTORY_IMPORT_ENTITY,
        CONF_HISTORY_EXPORT_ENTITY,
    ),
    "advanced": (CONF_IMPORT_PRICE_ENTITY,),
}
OPTIONAL_ENTITY_KEYS = (
    CONF_EXPORT_PRICE_ENTITY,
    CONF_WORKDAY_ENTITY,
    CONF_IMPORT_PRICE_ENTITY,
    CONF_HISTORY_IMPORT_ENTITY,
    CONF_HISTORY_EXPORT_ENTITY,
)


def _user_schema(defaults: dict[str, Any]) -> vol.Schema:
    schema: dict[Any, Any] = {
        vol.Required(
            CONF_TARIFF_TYPE, default=defaults.get(CONF_TARIFF_TYPE, TARIFF_DOUBLE)
        ): TARIFF_SELECTOR,
        vol.Required(
            CONF_IMPORT_ENTITY, default=defaults.get(CONF_IMPORT_ENTITY, vol.UNDEFINED)
        ): ENERGY_SENSOR,
        vol.Optional(
            CONF_IMPORT_HC_ENTITY,
            description={"suggested_value": defaults.get(CONF_IMPORT_HC_ENTITY)},
        ): ENERGY_SENSOR,
        vol.Optional(
            CONF_EXPORT_ENTITY,
            description={"suggested_value": defaults.get(CONF_EXPORT_ENTITY)},
        ): ENERGY_SENSOR,
        vol.Optional(
            CONF_EXPORT_ENTITY_2,
            description={"suggested_value": defaults.get(CONF_EXPORT_ENTITY_2)},
        ): ENERGY_SENSOR,
    }
    return vol.Schema(schema)


def _validate(user_input: dict[str, Any]) -> dict[str, str]:
    """Check the meters chosen in the user / reconfigure step."""
    errors: dict[str, str] = {}
    chosen = [
        user_input.get(key)
        for key in (CONF_IMPORT_ENTITY, CONF_IMPORT_HC_ENTITY, CONF_EXPORT_ENTITY, CONF_EXPORT_ENTITY_2)
        if user_input.get(key)
    ]
    if len(chosen) != len(set(chosen)):
        errors["base"] = "same_entity"
    elif user_input.get(CONF_IMPORT_HC_ENTITY) and user_input[CONF_TARIFF_TYPE] != TARIFF_DOUBLE:
        errors[CONF_IMPORT_HC_ENTITY] = "hc_needs_double"
    elif user_input.get(CONF_EXPORT_ENTITY_2) and not user_input.get(CONF_EXPORT_ENTITY):
        errors[CONF_EXPORT_ENTITY_2] = "export_2_needs_export"
    return errors


class RomandeEnergieConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the tariff type and the grid energy meters."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match(
                {CONF_IMPORT_ENTITY: user_input[CONF_IMPORT_ENTITY]}
            )
            errors = _validate(user_input)
            if not errors:
                return self.async_create_entry(
                    title="Romande Energie", data=user_input, options={}
                )
        return self.async_show_form(
            step_id="user", data_schema=_user_schema(user_input or {}), errors=errors
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the meters or tariff type."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate(user_input)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_user_schema(user_input or dict(entry.data)),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return RomandeEnergieOptionsFlow()


class RomandeEnergieOptionsFlow(OptionsFlowWithReload):
    """Edit all tariff positions."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the tariff form, grouped in sections."""
        double = self.config_entry.data[CONF_TARIFF_TYPE] == TARIFF_DOUBLE
        if user_input is not None:
            options: dict[str, Any] = {}
            for value in user_input.values():
                if isinstance(value, dict):
                    options.update(value)
            for key in OPTIONAL_ENTITY_KEYS:
                if not options.get(key):
                    options.pop(key, None)
            return self.async_create_entry(data=options)

        current = {**DEFAULT_OPTIONS, **self.config_entry.options}

        def req(key: str, selector: Any) -> tuple[Any, Any]:
            return vol.Required(key, default=current[key]), selector

        def opt_entity(key: str, selector: Any) -> tuple[Any, Any]:
            return vol.Optional(key, description={"suggested_value": current.get(key)}), selector

        energy = dict([req(CONF_ENERGY_HP, CT_KWH)])
        grid = dict([req(CONF_GRID_HP, CT_KWH)])
        if double:
            energy.update([req(CONF_ENERGY_HC, CT_KWH)])
            grid.update([req(CONF_GRID_HC, CT_KWH)])

        sections: dict[str, dict[Any, Any]] = {
            "energy": energy,
            "grid": grid,
            "taxes": dict(req(k, CT_KWH) for k in SECTION_KEYS["taxes"]),
            "fixed": dict(req(k, CHF_MONTH) for k in SECTION_KEYS["fixed"]),
            "vat": dict(
                [
                    req(CONF_VAT_RATE, PERCENT),
                    req(
                        CONF_VAT_EXEMPT,
                        SelectSelector(
                            SelectSelectorConfig(
                                options=list(VAT_EXEMPTABLE_KEYS),
                                multiple=True,
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_VAT_EXEMPT,
                            )
                        ),
                    ),
                ]
            ),
            "feed_in": dict(
                [
                    req(CONF_EXPORT_PRICE, CT_KWH),
                    req(CONF_GO_BONUS_WINTER, CT_KWH),
                    req(CONF_GO_BONUS_SUMMER, CT_KWH),
                    req(CONF_EXPORT_VAT, BooleanSelector()),
                    opt_entity(CONF_EXPORT_PRICE_ENTITY, ANY_SENSOR),
                    req(CONF_EUR_CHF_RATE, _num("CHF/EUR", 10)),
                    req(CONF_MIN_REMUNERATION, CT_KWH),
                ]
            ),
        }
        if double:
            sections["schedule"] = dict(
                [
                    req(
                        CONF_HP_DAYS,
                        SelectSelector(
                            SelectSelectorConfig(
                                options=WEEKDAYS,
                                multiple=True,
                                mode=SelectSelectorMode.LIST,
                                translation_key=CONF_HP_DAYS,
                            )
                        ),
                    ),
                    req(CONF_HP_START, TimeSelector()),
                    req(CONF_HP_END, TimeSelector()),
                    opt_entity(CONF_WORKDAY_ENTITY, WORKDAY_SENSOR),
                ]
            )
        sections["forecast"] = dict(
            [
                req(
                    CONF_FORECAST_PERIOD,
                    SelectSelector(
                        SelectSelectorConfig(
                            options=FORECAST_PERIODS,
                            mode=SelectSelectorMode.DROPDOWN,
                            translation_key=CONF_FORECAST_PERIOD,
                        )
                    ),
                ),
                req(
                    CONF_FORECAST_METHOD,
                    SelectSelector(
                        SelectSelectorConfig(
                            options=[METHOD_LAST_YEAR, METHOD_RECENT],
                            mode=SelectSelectorMode.LIST,
                            translation_key=CONF_FORECAST_METHOD,
                        )
                    ),
                ),
                req(CONF_FORECAST_DAYS, _num("jours", 365)),
                opt_entity(CONF_HISTORY_IMPORT_ENTITY, ENERGY_SENSOR),
                opt_entity(CONF_HISTORY_EXPORT_ENTITY, ENERGY_SENSOR),
            ]
        )
        sections["advanced"] = dict([opt_entity(CONF_IMPORT_PRICE_ENTITY, ANY_SENSOR)])

        collapsed = {"schedule", "forecast", "advanced"}
        schema = vol.Schema(
            {
                vol.Required(name): section(
                    vol.Schema(fields), {"collapsed": name in collapsed}
                )
                for name, fields in sections.items()
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
