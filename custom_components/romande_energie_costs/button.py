"""Reset button for Romande Energie cost tracking."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import RomandeEnergieConfigEntry
from .entity import RomandeEnergieEntity

RESET = ButtonEntityDescription(
    key="reset_counters",
    translation_key="reset_counters",
    entity_category=EntityCategory.CONFIG,
    entity_registry_enabled_default=False,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: RomandeEnergieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the reset button (disabled by default)."""
    async_add_entities([ResetButton(entry.runtime_data, entry.entry_id, RESET)])


class ResetButton(RomandeEnergieEntity, ButtonEntity):
    """Reset every accumulated cost and energy value."""

    async def async_press(self) -> None:
        """Reset the counters."""
        self.tracker.async_reset()
