"""Apple Ads API client and response parsers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
import logging
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import (
    API_BASE_URL,
    API_TIMEOUT_SECONDS,
    ATTR_CURRENCY,
    ATTR_ORG_ID,
    ATTR_PERIOD_END,
    ATTR_PERIOD_START,
    ATTR_REPORT_DAYS,
    ATTR_SOURCE,
    ATTR_SUMMARY,
    CLIENT_SECRET_TTL_SECONDS,
    DEFAULT_AD_REPORT_CAMPAIGN_LIMIT,
    DEFAULT_CURRENCY,
    TOKEN_EXPIRY_MARGIN_SECONDS,
    TOKEN_URL,
)

_LOGGER = logging.getLogger(__name__)

COUNT_FIELDS = (
    "impressions",
    "taps",
    "totalInstalls",
    "tapInstalls",
    "viewInstalls",
    "totalNewDownloads",
    "totalRedownloads",
)
TOP_LIST_LIMIT = 10


@dataclass(frozen=True, slots=True)
class AppleAdsSensorMetric:
    """A parsed Apple Ads metric ready for a Home Assistant sensor."""

    key: str
    name: str
    value: float | int | None
    metric_kind: str
    org_id: str
    source: str
    period_start: str
    period_end: str
    report_days: int
    currency: str | None = None
    summary: dict[str, Any] = field(default_factory=dict)
    available: bool = True

    @property
    def native_unit(self) -> str | None:
        """Return the Home Assistant native unit for this metric."""
        if self.metric_kind == "monetary":
            return self.currency or DEFAULT_CURRENCY
        if self.metric_kind == "percentage":
            return "%"
        return None

    @property
    def attributes(self) -> dict[str, Any]:
        """Return stable Home Assistant state attributes."""
        attrs: dict[str, Any] = {
            ATTR_ORG_ID: self.org_id,
            ATTR_SOURCE: self.source,
            ATTR_PERIOD_START: self.period_start,
            ATTR_PERIOD_END: self.period_end,
            ATTR_REPORT_DAYS: self.report_days,
        }
        if self.currency is not None:
            attrs[ATTR_CURRENCY] = self.currency
        if self.summary:
            attrs[ATTR_SUMMARY] = self.summary
        return attrs


class AppleAdsError(Exception):
    """Base class for Apple Ads errors."""


class AppleAdsAuthError(AppleAdsError):
    """Authentication or authorization failed."""


class AppleAdsRateLimitError(AppleAdsError):
    """Apple Ads rate limit was reached."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AppleAdsPayloadError(AppleAdsError):
    """Apple Ads returned an unexpected payload shape."""


class AppleAdsTransientError(AppleAdsError):
    """Apple Ads returned a retryable server-side error."""

    def __init__(self, message: str, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class AppleAdsApi:
    """Small async client for Apple Ads Campaign Management API 5."""

    def __init__(
        self,
        session: ClientSession,
        client_id: str,
        team_id: str,
        key_id: str,
        private_key: str,
        org_id: str,
        *,
        base_url: str = API_BASE_URL,
        token_url: str = TOKEN_URL,
    ) -> None:
        self._session = session
        self._client_id = client_id
        self._team_id = team_id
        self._key_id = key_id
        self._private_key = private_key
        self._org_id = str(org_id)
        self._base_url = base_url.rstrip("/")
        self._token_url = token_url
        self._access_token: str | None = None
        self._token_expires_at = 0

    async def async_validate(self) -> None:
        """Validate credentials by fetching one campaign page."""
        await self.async_get_campaigns(limit=1)

    async def async_get_campaigns(
        self,
        *,
        limit: int,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Fetch campaigns visible in the configured organization."""
        return await self._request(
            "GET",
            "/campaigns",
            params={"limit": str(limit), "offset": str(offset)},
        )

    async def async_get_campaign_report(
        self,
        *,
        report_days: int,
        row_limit: int,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Fetch campaign-level reporting totals."""
        return await self._request(
            "POST",
            "/reports/campaigns",
            json_body=_report_request_body(
                report_days=report_days,
                row_limit=row_limit,
                order_field="campaignId",
                today=today,
            ),
        )

    async def async_get_ad_report(
        self,
        campaign_id: int | str,
        *,
        report_days: int,
        row_limit: int,
        today: date | None = None,
    ) -> dict[str, Any]:
        """Fetch ad-level reporting totals within one campaign."""
        return await self._request(
            "POST",
            f"/reports/campaigns/{campaign_id}/ads",
            json_body=_report_request_body(
                report_days=report_days,
                row_limit=row_limit,
                order_field="creativeType",
                today=today,
            ),
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        retry_auth: bool = True,
    ) -> dict[str, Any]:
        """Make an authenticated Apple Ads API request."""
        token = await self._async_get_access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "X-AP-Context": f"orgId={self._org_id}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        timeout = ClientTimeout(total=API_TIMEOUT_SECONDS)
        url = f"{self._base_url}{path}"

        try:
            async with self._session.request(
                method,
                url,
                params=params,
                json=json_body,
                headers=headers,
                timeout=timeout,
            ) as response:
                payload = await response.json(content_type=None)
                if 200 <= response.status < 300:
                    if not isinstance(payload, dict):
                        raise AppleAdsPayloadError("API response is not an object")
                    return payload
                if response.status == 401 and retry_auth:
                    self._access_token = None
                    self._token_expires_at = 0
                    return await self._request(
                        method,
                        path,
                        params=params,
                        json_body=json_body,
                        retry_auth=False,
                    )
                _raise_for_status(response.status, payload, response.headers)
        except ClientError as err:
            raise AppleAdsTransientError(f"Apple Ads request failed: {err}") from err

        raise AppleAdsError("Apple Ads request failed")

    async def _async_get_access_token(self) -> str:
        """Return a cached OAuth access token or request a fresh one."""
        now = int(datetime.now(UTC).timestamp())
        if (
            self._access_token is not None
            and self._token_expires_at - TOKEN_EXPIRY_MARGIN_SECONDS > now
        ):
            return self._access_token

        client_secret = self._client_secret(now)

        timeout = ClientTimeout(total=API_TIMEOUT_SECONDS)
        try:
            async with self._session.post(
                self._token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": client_secret,
                    "scope": "searchadsorg",
                },
                headers={
                    "Host": "appleid.apple.com",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=timeout,
            ) as response:
                payload = await response.json(content_type=None)
                if response.status != 200:
                    _raise_for_status(
                        response.status,
                        payload,
                        response.headers,
                        auth_statuses=(400, 401, 403),
                    )
                if not isinstance(payload, dict):
                    raise AppleAdsPayloadError("Token response is not an object")
        except ClientError as err:
            raise AppleAdsTransientError(f"Apple OAuth request failed: {err}") from err

        access_token = payload.get("access_token")
        expires_in = payload.get("expires_in")
        if not isinstance(access_token, str) or not access_token:
            raise AppleAdsPayloadError("Token response is missing access_token")
        if not isinstance(expires_in, int):
            raise AppleAdsPayloadError("Token response is missing expires_in")

        self._access_token = access_token
        self._token_expires_at = now + expires_in
        return access_token

    def _client_secret(self, issued_at: int) -> str:
        """Create the Apple OAuth client secret JWT."""
        try:
            import jwt
        except ImportError as err:
            raise AppleAdsAuthError(
                "PyJWT is not installed; Home Assistant could not load Apple Ads "
                "requirements"
            ) from err

        payload = {
            "iss": self._team_id,
            "iat": issued_at,
            "exp": issued_at + CLIENT_SECRET_TTL_SECONDS,
            "aud": "https://appleid.apple.com",
            "sub": self._client_id,
        }
        try:
            return jwt.encode(
                payload,
                self._private_key,
                algorithm="ES256",
                headers={"kid": self._key_id},
            )
        except jwt.PyJWTError as err:
            raise AppleAdsAuthError(f"Could not create client secret: {err}") from err


def parse_apple_ads_metrics(
    campaigns_payload: dict[str, Any],
    campaign_report_payload: dict[str, Any],
    ad_report_payloads: list[dict[str, Any]],
    *,
    org_id: str,
    report_days: int,
    fallback_currency: str,
    period_start: str,
    period_end: str,
    ad_report_errors: int = 0,
) -> dict[str, AppleAdsSensorMetric]:
    """Parse Apple Ads payloads into fixed Home Assistant sensor metrics."""
    campaigns = _campaigns(campaigns_payload)
    campaign_total_count = _campaign_total_count(campaigns_payload, campaigns)
    campaign_rows = _report_rows(campaign_report_payload)
    campaign_totals = _report_totals(campaign_report_payload, campaign_rows)
    ad_rows: list[dict[str, Any]] = []
    for payload in ad_report_payloads:
        ad_rows.extend(_report_rows(payload))

    currency = (
        _money_currency(campaign_totals.get("localSpend"))
        or _first_report_currency(campaign_rows)
        or fallback_currency
    )
    spend = _round_money(_money_amount(campaign_totals.get("localSpend")) or 0.0)
    impressions = _int_metric(campaign_totals, "impressions")
    taps = _int_metric(campaign_totals, "taps")
    installs = _int_metric(campaign_totals, "totalInstalls")
    tap_installs = _int_metric(campaign_totals, "tapInstalls")
    view_installs = _int_metric(campaign_totals, "viewInstalls")

    campaign_summaries = _top_summaries(campaign_rows, "campaign")
    ad_summaries = _top_summaries(ad_rows, "ad")

    summary = {
        "campaigns_total": campaign_total_count,
        "reported_campaigns": len(campaign_rows),
        "campaigns_with_spend": _rows_with_spend(campaign_rows),
        "reported_ads": len(ad_rows),
        "ads_with_spend": _rows_with_spend(ad_rows),
        "ad_report_errors": ad_report_errors,
        "top_campaigns": campaign_summaries,
        "top_ads": ad_summaries,
    }

    enabled_campaigns = _campaign_status_count(campaigns, {"ENABLED"})
    running_campaigns = _campaign_running_count(campaigns)

    metric_values: dict[str, tuple[str, float | int | None, str, dict[str, Any]]] = {
        "spend": ("Spend", spend, "monetary", summary),
        "impressions": ("Impressions", impressions, "count", {}),
        "taps": ("Taps", taps, "count", {}),
        "installs": ("Installs", installs, "count", {}),
        "tap_installs": ("Tap Installs", tap_installs, "count", {}),
        "view_installs": ("View Installs", view_installs, "count", {}),
        "ttr": (
            "Tap-Through Rate",
            _rate_metric(campaign_totals, "ttr", taps, impressions),
            "percentage",
            {},
        ),
        "tap_install_rate": (
            "Tap Install Rate",
            _rate_metric(campaign_totals, "tapInstallRate", tap_installs, taps),
            "percentage",
            {},
        ),
        "install_rate": (
            "Install Rate",
            _rate_metric(campaign_totals, "totalInstallRate", installs, taps),
            "percentage",
            {},
        ),
        "average_cpt": (
            "Average CPT",
            _average_money(campaign_totals, "avgCPT", spend, taps),
            "monetary",
            {},
        ),
        "average_cpm": (
            "Average CPM",
            _average_money(campaign_totals, "avgCPM", spend * 1000, impressions),
            "monetary",
            {},
        ),
        "average_cpi": (
            "Average CPI",
            _average_money(campaign_totals, "totalAvgCPI", spend, installs),
            "monetary",
            {},
        ),
        "campaigns_total": (
            "Campaigns Total",
            campaign_total_count,
            "count",
            {
                "returned_campaigns": len(campaigns),
                "enabled_campaigns": enabled_campaigns,
                "running_campaigns": running_campaigns,
            },
        ),
        "enabled_campaigns": ("Enabled Campaigns", enabled_campaigns, "count", {}),
        "running_campaigns": ("Running Campaigns", running_campaigns, "count", {}),
        "reported_campaigns": (
            "Reported Campaigns",
            len(campaign_rows),
            "count",
            {"top_campaigns": campaign_summaries},
        ),
        "campaigns_with_spend": (
            "Campaigns With Spend",
            _rows_with_spend(campaign_rows),
            "count",
            {},
        ),
        "reported_ads": (
            "Reported Ads",
            len(ad_rows),
            "count",
            {"top_ads": ad_summaries, "ad_report_errors": ad_report_errors},
        ),
        "ads_with_spend": ("Ads With Spend", _rows_with_spend(ad_rows), "count", {}),
    }

    return {
        key: AppleAdsSensorMetric(
            key=key,
            name=name,
            value=value,
            metric_kind=kind,
            org_id=org_id,
            source="apple_ads_api_v5",
            period_start=period_start,
            period_end=period_end,
            report_days=report_days,
            currency=currency if kind == "monetary" else None,
            summary=metric_summary,
        )
        for key, (name, value, kind, metric_summary) in metric_values.items()
    }


def campaign_ids_from_report(
    campaign_report_payload: dict[str, Any],
    *,
    limit: int = DEFAULT_AD_REPORT_CAMPAIGN_LIMIT,
) -> list[int | str]:
    """Return campaign IDs from campaign report rows, ordered by spend."""
    rows = _report_rows(campaign_report_payload)
    sorted_rows = sorted(
        rows,
        key=lambda row: _money_amount(_row_total(row).get("localSpend")) or 0.0,
        reverse=True,
    )
    ids: list[int | str] = []
    for row in sorted_rows:
        metadata = row.get("metadata")
        if not isinstance(metadata, dict):
            continue
        campaign_id = metadata.get("campaignId")
        if isinstance(campaign_id, (int, str)) and campaign_id not in ids:
            ids.append(campaign_id)
        if len(ids) >= limit:
            break
    return ids


def report_window(report_days: int, today: date | None = None) -> tuple[str, str]:
    """Return inclusive report window dates."""
    end_date = today or datetime.now(UTC).date()
    start_date = end_date - timedelta(days=report_days - 1)
    return start_date.isoformat(), end_date.isoformat()


def _report_request_body(
    *,
    report_days: int,
    row_limit: int,
    order_field: str,
    today: date | None,
) -> dict[str, Any]:
    start_time, end_time = report_window(report_days, today)
    return {
        "startTime": start_time,
        "endTime": end_time,
        "selector": {
            "orderBy": [{"field": order_field, "sortOrder": "ASCENDING"}],
            "pagination": {"offset": 0, "limit": row_limit},
        },
        "timeZone": "UTC",
        "returnRecordsWithNoMetrics": False,
        "returnRowTotals": True,
        "returnGrandTotals": True,
    }


def _raise_for_status(
    status: int,
    payload: Any,
    headers: Any,
    *,
    auth_statuses: tuple[int, ...] = (401, 403),
) -> None:
    message = _error_message(payload) or f"Apple Ads API returned HTTP {status}"
    retry_after = _retry_after(headers, payload)
    if status in auth_statuses:
        raise AppleAdsAuthError(message)
    if status == 429:
        raise AppleAdsRateLimitError(message, retry_after=retry_after)
    if status >= 500:
        raise AppleAdsTransientError(message, retry_after=retry_after)
    raise AppleAdsError(message)


def _error_message(payload: Any) -> str | None:
    if not isinstance(payload, dict):
        return None
    error = payload.get("error")
    if isinstance(error, dict):
        message = error.get("message") or error.get("error_description")
        if isinstance(message, str):
            return message
    if isinstance(error, str):
        return error
    message = payload.get("message") or payload.get("error_description")
    return message if isinstance(message, str) else None


def _retry_after(headers: Any, payload: Any) -> int | None:
    value = None
    if headers is not None:
        value = headers.get("Retry-After")
    if value is not None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    if isinstance(payload, dict):
        backoff_ms = payload.get("backoff_ms")
        if isinstance(backoff_ms, int):
            return max(1, round(backoff_ms / 1000))
    return None


def _campaigns(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    raise AppleAdsPayloadError("Campaign list response is missing data")


def _campaign_total_count(
    payload: dict[str, Any],
    campaigns: list[dict[str, Any]],
) -> int:
    pagination = payload.get("pagination")
    if isinstance(pagination, dict):
        for key in ("totalResults", "totalResultsCount", "total"):
            value = pagination.get(key)
            if isinstance(value, int):
                return value
    return len(campaigns)


def _report_container(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if isinstance(data, dict):
        nested = data.get("reportingDataResponse")
        if isinstance(nested, dict):
            return nested
        return data
    return payload


def _report_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    container = _report_container(payload)
    rows = container.get("row", [])
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise AppleAdsPayloadError("Report response row is not a list")
    return [row for row in rows if isinstance(row, dict)]


def _report_totals(
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    container = _report_container(payload)
    grand_totals = container.get("grandTotals")
    if isinstance(grand_totals, dict):
        total = grand_totals.get("total")
        if isinstance(total, dict):
            return total
        return grand_totals
    return _sum_rows(rows)


def _sum_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {field: 0 for field in COUNT_FIELDS}
    spend = 0.0
    currency: str | None = None
    for row in rows:
        total = _row_total(row)
        for count_field in COUNT_FIELDS:
            result[count_field] += _int_metric(total, count_field)
        amount = _money_amount(total.get("localSpend"))
        if amount is not None:
            spend += amount
        currency = currency or _money_currency(total.get("localSpend"))
    result["localSpend"] = {"amount": str(spend), "currency": currency}
    return result


def _row_total(row: dict[str, Any]) -> dict[str, Any]:
    total = row.get("total")
    if isinstance(total, dict):
        return total
    granularity = row.get("granularity")
    if isinstance(granularity, list):
        return _sum_granularity(granularity)
    return {}


def _sum_granularity(items: list[Any]) -> dict[str, Any]:
    rows = [{"total": item} for item in items if isinstance(item, dict)]
    return _sum_rows(rows)


def _money_amount(value: Any) -> float | None:
    if isinstance(value, dict):
        value = value.get("amount")
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _money_currency(value: Any) -> str | None:
    if isinstance(value, dict) and isinstance(value.get("currency"), str):
        return value["currency"]
    return None


def _first_report_currency(rows: list[dict[str, Any]]) -> str | None:
    for row in rows:
        currency = _money_currency(_row_total(row).get("localSpend"))
        if currency:
            return currency
    return None


def _int_metric(total: dict[str, Any], field: str) -> int:
    value = total.get(field)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(float(value))
        except ValueError:
            return 0
    return 0


def _rate_metric(
    total: dict[str, Any],
    field: str,
    numerator: int,
    denominator: int,
) -> float | None:
    raw = _numeric_value(total.get(field))
    if raw is not None:
        return _rate_to_percent(raw)
    if denominator <= 0:
        return None
    return round((numerator / denominator) * 100, 4)


def _rate_to_percent(value: float) -> float:
    if 0 <= value <= 1:
        value *= 100
    return round(value, 4)


def _average_money(
    total: dict[str, Any],
    field: str,
    numerator: float,
    denominator: int,
) -> float | None:
    raw = _money_amount(total.get(field))
    if raw is not None:
        return _round_money(raw)
    if denominator <= 0:
        return None
    return _round_money(numerator / denominator)


def _numeric_value(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _round_money(value: float) -> float:
    return round(value, 4)


def _rows_with_spend(rows: list[dict[str, Any]]) -> int:
    return sum(
        1
        for row in rows
        if (_money_amount(_row_total(row).get("localSpend")) or 0.0) > 0
    )


def _top_summaries(rows: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    sorted_rows = sorted(
        rows,
        key=lambda row: _money_amount(_row_total(row).get("localSpend")) or 0.0,
        reverse=True,
    )
    return [
        summary
        for row in sorted_rows[:TOP_LIST_LIMIT]
        if (summary := _row_summary(row, kind)) is not None
    ]


def _row_summary(row: dict[str, Any], kind: str) -> dict[str, Any] | None:
    metadata = row.get("metadata")
    if not isinstance(metadata, dict):
        return None
    total = _row_total(row)
    spend = _money_amount(total.get("localSpend")) or 0.0
    summary = {
        "spend": _round_money(spend),
        "currency": _money_currency(total.get("localSpend")),
        "impressions": _int_metric(total, "impressions"),
        "taps": _int_metric(total, "taps"),
        "installs": _int_metric(total, "totalInstalls"),
    }
    if kind == "campaign":
        summary.update(
            {
                "campaign_id": metadata.get("campaignId"),
                "name": metadata.get("campaignName") or metadata.get("name"),
                "status": metadata.get("campaignStatus") or metadata.get("status"),
                "display_status": metadata.get("displayStatus"),
            }
        )
    else:
        summary.update(
            {
                "campaign_id": metadata.get("campaignId"),
                "ad_group_id": metadata.get("adGroupId"),
                "ad_id": metadata.get("adId"),
                "name": metadata.get("adName") or metadata.get("name"),
                "creative_type": metadata.get("creativeType"),
                "status": metadata.get("status"),
                "display_status": metadata.get("displayStatus"),
            }
        )
    return _compact(summary)


def _campaign_status_count(
    campaigns: list[dict[str, Any]],
    statuses: set[str],
) -> int:
    return sum(
        1
        for campaign in campaigns
        if str(campaign.get("status") or campaign.get("campaignStatus")).upper()
        in statuses
    )


def _campaign_running_count(campaigns: list[dict[str, Any]]) -> int:
    running_values = {"RUNNING", "ACTIVE"}
    return sum(
        1
        for campaign in campaigns
        if (
            str(campaign.get("servingStatus") or "").upper() in running_values
            or str(campaign.get("displayStatus") or "").upper() in running_values
        )
    )


def _compact(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}
