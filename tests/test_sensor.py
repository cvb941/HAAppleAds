"""Tests for Apple Ads sensor properties."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.apple_ads.api import AppleAdsSensorMetric
from custom_components.apple_ads.const import (
    CONF_CLIENT_ID,
    CONF_CURRENCY,
    CONF_KEY_ID,
    CONF_ORG_ID,
    CONF_PRIVATE_KEY,
    CONF_TEAM_ID,
    DOMAIN,
)
from custom_components.apple_ads.coordinator import AppleAdsCoordinator
from custom_components.apple_ads.sensor import AppleAdsMetricSensor


def test_sensor_native_value_and_units(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "SEARCHADS.client",
            CONF_TEAM_ID: "SEARCHADS.team",
            CONF_KEY_ID: "key-id",
            CONF_PRIVATE_KEY: "private",
            CONF_ORG_ID: "40669820",
            CONF_CURRENCY: "EUR",
        },
        entry_id="test",
    )
    coordinator = AppleAdsCoordinator(hass, entry, _UnusedApi())
    coordinator.data = {
        "spend": AppleAdsSensorMetric(
            key="spend",
            name="Spend",
            value=35.0,
            metric_kind="monetary",
            org_id="40669820",
            source="apple_ads_api_v5",
            period_start="2026-06-19",
            period_end="2026-06-25",
            report_days=7,
            currency="EUR",
        )
    }

    entity = AppleAdsMetricSensor(coordinator, "spend")

    assert entity.native_value == 35.0
    assert entity.entity_description.native_unit_of_measurement == "EUR"
    assert entity.extra_state_attributes["org_id"] == "40669820"


class _UnusedApi:
    pass
