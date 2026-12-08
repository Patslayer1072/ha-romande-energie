"""Diagnostics for Romande Energie cost tracking."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import RomandeEnergieConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: RomandeEnergieConfigEntry
) -> dict[str, Any]:
    """Return diagnostics (no secrets are stored by this integration)."""
    tracker = entry.runtime_data
    return {
        "data": dict(entry.data),
        "options": dict(entry.options),
        "period": tracker.period,
        "import_price": tracker.import_price(),
        "export_price": tracker.export_price(),
        "fixed_month": tracker.tariff.fixed_month(),
        "tracker": tracker.data,
    }
