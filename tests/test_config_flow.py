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


def test_options_flow_can_be_constructed():
    """Options flow construction must not assign the read-only config_entry property."""
    entry = MockConfigEntry(domain=DOMAIN, entry_id="test")

    flow = AppleAdsConfigFlow.async_get_options_flow(entry)

    assert isinstance(flow, AppleAdsOptionsFlow)
