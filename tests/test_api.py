"""Tests for Apple Ads API parsing and request construction."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.apple_ads.api import (
    AppleAdsApi,
    AppleAdsAuthError,
    AppleAdsRateLimitError,
    campaign_ids_from_report,
    parse_apple_ads_metrics,
)


def test_parse_metrics(load_fixture):
    metrics = parse_apple_ads_metrics(
        load_fixture("campaigns.json"),
        load_fixture("campaign_report.json"),
        [load_fixture("ad_report.json")],
        org_id="40669820",
        report_days=7,
        fallback_currency="USD",
        period_start="2026-06-19",
        period_end="2026-06-25",
    )

    assert metrics["spend"].value == 35.0
    assert metrics["spend"].native_unit == "EUR"
    assert metrics["impressions"].value == 1500
    assert metrics["taps"].value == 70
    assert metrics["installs"].value == 14
    assert metrics["ttr"].value == 4.67
    assert metrics["tap_install_rate"].value == 15.71
    assert metrics["average_cpt"].value == 0.5
    assert metrics["average_cpm"].value == 23.3333
    assert metrics["average_cpi"].value == 2.5
    assert metrics["campaigns_total"].value == 3
    assert metrics["enabled_campaigns"].value == 2
    assert metrics["running_campaigns"].value == 1
    assert metrics["reported_campaigns"].value == 2
    assert metrics["reported_ads"].value == 2
    assert metrics["ads_with_spend"].value == 2
    summary = metrics["spend"].attributes["summary"]
    assert summary["top_campaigns"][0]["campaign_id"] == 111
    assert summary["top_ads"][0]["ad_id"] == 7001


def test_campaign_ids_from_report_are_ordered_by_spend(load_fixture):
    ids = campaign_ids_from_report(load_fixture("campaign_report.json"))

    assert ids == [111, 222]


@pytest.mark.asyncio
async def test_api_uses_oauth_token_and_org_header(ec_private_key_pem):
    session = _FakeSession(
        [
            _FakeResponse(
                200,
                {
                    "access_token": "access-token",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "searchadsorg",
                },
            ),
            _FakeResponse(200, {"data": [], "pagination": {"totalResults": 0}}),
        ]
    )
    api = AppleAdsApi(
        session,
        "SEARCHADS.client",
        "SEARCHADS.team",
        "key-id",
        ec_private_key_pem,
        "40669820",
    )

    await api.async_get_campaigns(limit=1)

    token_request = session.requests[0]
    assert token_request["method"] == "POST"
    assert token_request["url"] == "https://appleid.apple.com/auth/oauth2/token"
    assert token_request["kwargs"]["data"]["grant_type"] == "client_credentials"
    assert token_request["kwargs"]["data"]["client_id"] == "SEARCHADS.client"
    assert token_request["kwargs"]["data"]["scope"] == "searchadsorg"
    assert isinstance(token_request["kwargs"]["data"]["client_secret"], str)

    api_request = session.requests[1]
    assert api_request["method"] == "GET"
    assert api_request["url"] == "https://api.searchads.apple.com/api/v5/campaigns"
    assert api_request["kwargs"]["params"] == {"limit": "1", "offset": "0"}
    assert api_request["kwargs"]["headers"]["Authorization"] == "Bearer access-token"
    assert api_request["kwargs"]["headers"]["X-AP-Context"] == "orgId=40669820"


@pytest.mark.asyncio
async def test_campaign_report_request_body(ec_private_key_pem):
    session = _FakeSession(
        [
            _FakeResponse(
                200,
                {
                    "access_token": "access-token",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "scope": "searchadsorg",
                },
            ),
            _FakeResponse(200, {"data": {"row": []}}),
        ]
    )
    api = AppleAdsApi(
        session,
        "SEARCHADS.client",
        "SEARCHADS.team",
        "key-id",
        ec_private_key_pem,
        "40669820",
    )

    await api.async_get_campaign_report(
        report_days=7,
        row_limit=100,
        today=date(2026, 6, 25),
    )

    report_request = session.requests[1]
    assert report_request["method"] == "POST"
    assert report_request["url"].endswith("/reports/campaigns")
    body = report_request["kwargs"]["json"]
    assert body["startTime"] == "2026-06-19"
    assert body["endTime"] == "2026-06-25"
    assert body["selector"]["pagination"] == {"offset": 0, "limit": 100}
    assert body["selector"]["orderBy"] == [
        {"field": "campaignId", "sortOrder": "ASCENDING"}
    ]
    assert body["returnRowTotals"] is True
    assert body["returnGrandTotals"] is True


@pytest.mark.asyncio
async def test_auth_failure_raises_auth_error(ec_private_key_pem):
    api = AppleAdsApi(
        _FakeSession([_FakeResponse(401, {"error": "invalid_client"})]),
        "SEARCHADS.client",
        "SEARCHADS.team",
        "key-id",
        ec_private_key_pem,
        "40669820",
    )

    with pytest.raises(AppleAdsAuthError):
        await api.async_get_campaigns(limit=1)


@pytest.mark.asyncio
async def test_rate_limit_includes_retry_after(ec_private_key_pem):
    api = AppleAdsApi(
        _FakeSession(
            [
                _FakeResponse(
                    200,
                    {
                        "access_token": "access-token",
                        "token_type": "Bearer",
                        "expires_in": 3600,
                        "scope": "searchadsorg",
                    },
                ),
                _FakeResponse(
                    429,
                    {"message": "Rate limit exceeded"},
                    headers={"Retry-After": "5"},
                ),
            ]
        ),
        "SEARCHADS.client",
        "SEARCHADS.team",
        "key-id",
        ec_private_key_pem,
        "40669820",
    )

    with pytest.raises(AppleAdsRateLimitError) as err:
        await api.async_get_campaigns(limit=1)
    assert err.value.retry_after == 5


class _FakeSession:
    def __init__(self, responses: list[_FakeResponse]) -> None:
        self._responses = responses
        self.requests = []

    def post(self, url, **kwargs):
        return self._record("POST", url, kwargs)

    def request(self, method, url, **kwargs):
        return self._record(method, url, kwargs)

    def _record(self, method, url, kwargs):
        self.requests.append({"method": method, "url": url, "kwargs": kwargs})
        return self._responses.pop(0)


class _FakeResponse:
    def __init__(
        self,
        status: int,
        payload: dict,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self._payload = payload
        self.headers = headers or {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def json(self, content_type=None):
        return self._payload
