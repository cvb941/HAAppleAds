"""Apple Ads sensors."""

from __future__ import annotations

from collections.abc import Sequence

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import AppleAdsSensorMetric
from .const import DOMAIN
from .coordinator import AppleAdsCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Apple Ads sensors."""
    coordinator: AppleAdsCoordinator = entry.runtime_data
    entities: Sequence[AppleAdsMetricSensor] = [
        AppleAdsMetricSensor(coordinator, key) for key in sorted(coordinator.data or {})
    ]
    async_add_entities(entities)


class AppleAdsMetricSensor(
    CoordinatorEntity[AppleAdsCoordinator],
    SensorEntity,
):
    """Representation of one Apple Ads metric."""

    _attr_has_entity_name = True
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: AppleAdsCoordinator, key: str) -> None:
        super().__init__(coordinator, context=key)
        self._key = key
        metric = self._metric
        self._attr_unique_id = f"{coordinator.org_id}_{key}"
        self.entity_description = SensorEntityDescription(
            key=key,
            name=metric.name,
            device_class=SensorDeviceClass.MONETARY
            if metric.metric_kind == "monetary"
            else None,
            native_unit_of_measurement=metric.native_unit,
        )

    @property
    def _metric(self) -> AppleAdsSensorMetric:
        return self.coordinator.data[self._key]

    @property
    def device_info(self) -> DeviceInfo:
        """Return the Apple Ads organization device."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.org_id)},
            manufacturer="Apple",
            name=f"Apple Ads {self.coordinator.org_id}",
            configuration_url="https://ads.apple.com",
        )

    @property
    def native_value(self) -> float | int | None:
        """Return native sensor value."""
        return self._metric.value

    @property
    def available(self) -> bool:
        """Return whether this specific metric is available."""
        return super().available and self._metric.available

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        """Return compact state attributes."""
        return self._metric.attributes
