"""Base entity for Romande Energie costs."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN
from .tracker import CostTracker


class RomandeEnergieEntity(Entity):
    """Common entity attributes."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _listen_tracker = True

    def __init__(
        self, tracker: CostTracker, entry_id: str, description: EntityDescription
    ) -> None:
        """Initialise the entity."""
        self.tracker = tracker
        self.entity_description = description
        self._attr_unique_id = f"{entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Romande Energie",
            manufacturer="Romande Energie",
            model="Cost tracking",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to tracker updates."""
        await super().async_added_to_hass()
        if self._listen_tracker:
            self.async_on_remove(
                self.tracker.async_add_listener(self.async_write_ha_state)
            )
