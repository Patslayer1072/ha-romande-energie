"""Actions for Romande Energie cost tracking."""

from __future__ import annotations

from datetime import datetime

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import (
    CONF_FORECAST_DAYS,
    CONF_FORECAST_METHOD,
    DEFAULT_OPTIONS,
    DOMAIN,
    METHOD_LAST_YEAR,
    METHOD_RECENT,
)
from .forecast import async_estimate

SERVICE_ESTIMATE = "estimate_costs"
ATTR_CONFIG_ENTRY = "config_entry_id"
ATTR_START = "start"
ATTR_END = "end"
ATTR_METHOD = "method"
ATTR_REFERENCE_DAYS = "reference_days"

ESTIMATE_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY): cv.string,
        vol.Required(ATTR_START): cv.datetime,
        vol.Required(ATTR_END): cv.datetime,
        vol.Optional(ATTR_METHOD): vol.In([METHOD_LAST_YEAR, METHOD_RECENT]),
        vol.Optional(ATTR_REFERENCE_DAYS): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
    }
)


def _local(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt_util.get_default_time_zone())
    return dt_util.as_local(value)


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration actions."""

    async def estimate(call: ServiceCall) -> ServiceResponse:
        entry = hass.config_entries.async_get_entry(call.data[ATTR_CONFIG_ENTRY])
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_entry"
            )
        if entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="entry_not_loaded"
            )
        start = _local(call.data[ATTR_START])
        end = _local(call.data[ATTR_END])
        if end <= start:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="end_before_start"
            )
        options = {**DEFAULT_OPTIONS, **entry.options}
        return await async_estimate(
            hass,
            entry.runtime_data,
            start,
            end,
            call.data.get(ATTR_METHOD, options[CONF_FORECAST_METHOD]),
            int(call.data.get(ATTR_REFERENCE_DAYS, options[CONF_FORECAST_DAYS])),
        )

    hass.services.async_register(
        DOMAIN,
        SERVICE_ESTIMATE,
        estimate,
        schema=ESTIMATE_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
