"""Tests for the Apple Ads config flow."""

from __future__ import annotations

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.apple_ads.config_flow import (
    AppleAdsConfigFlow,
    AppleAdsOptionsFlow,
)
from custom_components.apple_ads.const import DOMAIN


@pytest.mark.asyncio
async def test_config_flow_loads_initial_form(hass, enable_custom_integrations):
    """The integration must load through Home Assistant's flow manager."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})

    assert result["type"] == "form"
    assert result["step_id"] == "user"
    assert result["errors"] == {}


def test_options_flow_can_be_constructed():
    """Options flow construction must not assign the read-only config_entry property."""
    entry = MockConfigEntry(domain=DOMAIN, entry_id="test")

    flow = AppleAdsConfigFlow.async_get_options_flow(entry)

    assert isinstance(flow, AppleAdsOptionsFlow)
