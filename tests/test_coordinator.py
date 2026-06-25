"""Tests for the Apple Ads coordinator."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.apple_ads.const import (
    CONF_CAMPAIGN_LIMIT,
    CONF_CLIENT_ID,
    CONF_CURRENCY,
    CONF_KEY_ID,
    CONF_ORG_ID,
    CONF_PRIVATE_KEY,
    CONF_REPORT_DAYS,
    CONF_TEAM_ID,
    DOMAIN,
)
from custom_components.apple_ads.coordinator import AppleAdsCoordinator


@pytest.mark.asyncio
async def test_successful_coordinator_update(hass, load_fixture):
    api = _FakeApi(load_fixture)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "SEARCHADS.client",
            CONF_TEAM_ID: "SEARCHADS.team",
            CONF_KEY_ID: "key-id",
            CONF_PRIVATE_KEY: "private",
            CONF_ORG_ID: "40669820",
            CONF_CURRENCY: "EUR",
            CONF_REPORT_DAYS: 7,
            CONF_CAMPAIGN_LIMIT: 50,
        },
        entry_id="test",
    )
    coordinator = AppleAdsCoordinator(hass, entry, api)

    data = await coordinator._async_update_data()

    assert data["spend"].value == 35.0
    assert data["reported_ads"].value == 4
    assert api.campaign_limit == 50
    assert api.report_days == 7


class _FakeApi:
    def __init__(self, load_fixture) -> None:
        self._load_fixture = load_fixture
        self.campaign_limit = None
        self.report_days = None

    async def async_get_campaigns(self, *, limit):
        self.campaign_limit = limit
        return self._load_fixture("campaigns.json")

    async def async_get_campaign_report(self, *, report_days, row_limit, today):
        self.report_days = report_days
        return self._load_fixture("campaign_report.json")

    async def async_get_ad_report(self, campaign_id, *, report_days, row_limit, today):
        return self._load_fixture("ad_report.json")
