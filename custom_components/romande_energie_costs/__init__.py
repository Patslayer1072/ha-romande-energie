"""Romande Energie cost tracking integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_EXPORT_ENTITY,
    CONF_EXPORT_ENTITY_2,
    CONF_IMPORT_ENTITY,
    CONF_IMPORT_HC_ENTITY,
    CONF_TARIFF_TYPE,
    DOMAIN,
)
from .services import async_setup_services
from .tariff import Tariff
from .tracker import CostTracker

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type RomandeEnergieConfigEntry = ConfigEntry[CostTracker]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: RomandeEnergieConfigEntry) -> bool:
    """Set up Romande Energie costs from a config entry."""
    tariff = Tariff(entry.data[CONF_TARIFF_TYPE], entry.options)
    tracker = CostTracker(
        hass,
        entry.entry_id,
        tariff,
        entry.data[CONF_IMPORT_ENTITY],
        entry.data.get(CONF_EXPORT_ENTITY),
        entry.data.get(CONF_IMPORT_HC_ENTITY),
        entry.data.get(CONF_EXPORT_ENTITY_2),
    )
    await tracker.async_setup()
    entry.runtime_data = tracker
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: RomandeEnergieConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_unload()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: RomandeEnergieConfigEntry) -> None:
    """Delete stored data when the entry is removed."""
    tariff = Tariff(entry.data[CONF_TARIFF_TYPE], entry.options)
    tracker = CostTracker(
        hass, entry.entry_id, tariff, entry.data[CONF_IMPORT_ENTITY], None
    )
    await tracker.async_remove()
