"""DataUpdateCoordinator for Apple Ads."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AppleAdsApi,
    AppleAdsAuthError,
    AppleAdsError,
    AppleAdsRateLimitError,
    AppleAdsSensorMetric,
    AppleAdsTransientError,
    campaign_ids_from_report,
    parse_apple_ads_metrics,
    report_window,
)
from .const import (
    CONF_CAMPAIGN_LIMIT,
    CONF_CURRENCY,
    CONF_ORG_ID,
    CONF_REPORT_DAYS,
    CONF_UPDATE_INTERVAL,
    DEFAULT_AD_REPORT_CAMPAIGN_LIMIT,
    DEFAULT_CAMPAIGN_LIMIT,
    DEFAULT_CURRENCY,
    DEFAULT_REPORT_DAYS,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DOMAIN,
    MAX_CAMPAIGN_LIMIT,
    MAX_REPORT_DAYS,
    MIN_CAMPAIGN_LIMIT,
    MIN_REPORT_DAYS,
    MIN_UPDATE_INTERVAL_MINUTES,
)

_LOGGER = logging.getLogger(__name__)


class AppleAdsCoordinator(DataUpdateCoordinator[dict[str, AppleAdsSensorMetric]]):
    """Coordinate Apple Ads polling for all sensors in one config entry."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        api: AppleAdsApi,
    ) -> None:
        self.api = api
        self.org_id = str(config_entry.data[CONF_ORG_ID])
        interval_minutes = _entry_int(
            config_entry,
            CONF_UPDATE_INTERVAL,
            DEFAULT_UPDATE_INTERVAL_MINUTES,
            minimum=MIN_UPDATE_INTERVAL_MINUTES,
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=timedelta(minutes=interval_minutes),
            always_update=False,
        )

    @property
    def update_interval_minutes(self) -> int:
        """Return the selected update interval."""
        return _entry_int(
            self.config_entry,
            CONF_UPDATE_INTERVAL,
            DEFAULT_UPDATE_INTERVAL_MINUTES,
            minimum=MIN_UPDATE_INTERVAL_MINUTES,
        )

    @property
    def report_days(self) -> int:
        """Return the selected report window."""
        return _entry_int(
            self.config_entry,
            CONF_REPORT_DAYS,
            DEFAULT_REPORT_DAYS,
            minimum=MIN_REPORT_DAYS,
            maximum=MAX_REPORT_DAYS,
        )

    @property
    def campaign_limit(self) -> int:
        """Return the selected campaign row limit."""
        return _entry_int(
            self.config_entry,
            CONF_CAMPAIGN_LIMIT,
            DEFAULT_CAMPAIGN_LIMIT,
            minimum=MIN_CAMPAIGN_LIMIT,
            maximum=MAX_CAMPAIGN_LIMIT,
        )

    @property
    def fallback_currency(self) -> str:
        """Return the configured fallback currency."""
        return str(
            self.config_entry.options.get(
                CONF_CURRENCY,
                self.config_entry.data.get(CONF_CURRENCY, DEFAULT_CURRENCY),
            )
        ).upper()

    async def _async_update_data(self) -> dict[str, AppleAdsSensorMetric]:
        """Fetch data from Apple Ads."""
        try:
            today = datetime.now(UTC).date()
            campaigns_payload = await self.api.async_get_campaigns(
                limit=self.campaign_limit
            )
            campaign_report_payload = await self.api.async_get_campaign_report(
                report_days=self.report_days,
                row_limit=self.campaign_limit,
                today=today,
            )

            ad_report_payloads: list[dict] = []
            ad_report_errors = 0
            campaign_ids = campaign_ids_from_report(
                campaign_report_payload,
                limit=DEFAULT_AD_REPORT_CAMPAIGN_LIMIT,
            )
            for campaign_id in campaign_ids:
                try:
                    ad_report_payloads.append(
                        await self.api.async_get_ad_report(
                            campaign_id,
                            report_days=self.report_days,
                            row_limit=self.campaign_limit,
                            today=today,
                        )
                    )
                except AppleAdsAuthError:
                    raise
                except AppleAdsRateLimitError:
                    raise
                except AppleAdsError as err:
                    ad_report_errors += 1
                    _LOGGER.warning(
                        "Apple Ads ad-level report failed for campaign %s: %s",
                        campaign_id,
                        err,
                    )

            period_start, period_end = report_window(self.report_days, today=today)
            return parse_apple_ads_metrics(
                campaigns_payload,
                campaign_report_payload,
                ad_report_payloads,
                org_id=self.org_id,
                report_days=self.report_days,
                fallback_currency=self.fallback_currency,
                period_start=period_start,
                period_end=period_end,
                ad_report_errors=ad_report_errors,
            )
        except AppleAdsAuthError as err:
            raise ConfigEntryAuthFailed from err
        except AppleAdsRateLimitError as err:
            message = f"Apple Ads rate limit reached: {err}"
            if err.retry_after is not None:
                raise UpdateFailed(message, retry_after=err.retry_after) from err
            raise UpdateFailed(message) from err
        except AppleAdsTransientError as err:
            message = f"Temporary Apple Ads API error: {err}"
            if err.retry_after is not None:
                raise UpdateFailed(message, retry_after=err.retry_after) from err
            raise UpdateFailed(message) from err
        except AppleAdsError as err:
            raise UpdateFailed(f"Apple Ads API error: {err}") from err


def _entry_int(
    config_entry: ConfigEntry,
    key: str,
    default: int,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    value = config_entry.options.get(key, config_entry.data.get(key, default))
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed
