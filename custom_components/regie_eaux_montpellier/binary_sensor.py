"""Portal reachability and high-consumption alerts."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.dt import utcnow

from .const import (
    CONF_ALERT_PER_DAY,
    CONF_ALERT_THRESHOLD,
    DEFAULT_ALERT_THRESHOLD,
    STALE_AFTER_HOURS,
)
from .coordinator import WaterConfigEntry
from .entity import WaterEntity
from .intervals import high_consumption, inconsistent_count, last_hours


async def async_setup_entry(
    hass: HomeAssistant, entry: WaterConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add portal status and consumption warning."""
    coordinator = entry.runtime_data
    async_add_entities(
        (
            PortalStatus(coordinator, "portal_status"),
            ConsumptionAlert(coordinator, "consumption_alert"),
            StaleReading(coordinator, "stale_reading"),
        )
    )


    added = False

    def add_service():
        nonlocal added
        if not added and coordinator.summary.active("alerts"):
            added = True
            async_add_entities([ProviderAlert(coordinator, "provider_alert")])

    add_service()
    entry.async_on_unload(coordinator.async_add_listener(add_service))


class ProviderAlert(WaterEntity, BinarySensorEntity):
    """Subscription to the supplier alert service, independent of local alarms."""

    @property
    def available(self):
        return self.coordinator.summary.active("alerts")

    @property
    def is_on(self):
        return self.coordinator.summary.value("alerts", "provider_alert")

    @property
    def extra_state_attributes(self):
        record = self.coordinator.summary.cache.get("alerts", {})
        if self.available and record.get("ok"):
            return {"last_success": record["fetched"]}
        return None


class PortalStatus(WaterEntity, BinarySensorEntity):
    """Report result of the last request, independently of reading age."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.portal_connected

    @property
    def extra_state_attributes(self) -> dict:
        latest = self.coordinator.latest
        age = (
            max(0.0, (utcnow() - latest.measured_at).total_seconds() / 3600)
            if latest is not None
            else None
        )
        return {
            "last_reading": latest.measured_at.isoformat() if latest is not None else None,
            "reading_age_hours": round(age, 1) if age is not None else None,
            "reading_stale": age > STALE_AFTER_HOURS if age is not None else None,
            "freshness_limit_hours": STALE_AFTER_HOURS,
            "inconsistent_intervals": inconsistent_count(self.coordinator.data or ()),
            "energy_statistic_id": self.coordinator.statistic_id,
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track_hourly_state()


class StaleReading(WaterEntity, BinarySensorEntity):
    """Report a stale measurement even if the latest portal request failed."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool | None:
        latest = self.coordinator.latest
        if latest is None:
            return None
        return (utcnow() - latest.measured_at).total_seconds() > STALE_AFTER_HOURS * 3600

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._track_hourly_state()


class ConsumptionAlert(WaterEntity, BinarySensorEntity):
    """Signal when the last reported interval exceeds the user threshold."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        return high_consumption(self.coordinator.data or (), self._threshold, self._per_day)

    @property
    def _per_day(self) -> bool:
        return self.coordinator.config_entry.options.get(CONF_ALERT_PER_DAY, False)

    @property
    def _threshold(self) -> int:
        return self.coordinator.config_entry.options.get(
            CONF_ALERT_THRESHOLD, DEFAULT_ALERT_THRESHOLD
        )

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "threshold_litres": self._threshold,
            "per_day": self._per_day,
            "interval_hours": last_hours(self.coordinator.data or ()),
        }
