"""Constants for the Apple Ads integration."""

from __future__ import annotations

DOMAIN = "apple_ads"
NAME = "Apple Ads"
VERSION = "0.1.1"

API_BASE_URL = "https://api.searchads.apple.com/api/v5"
TOKEN_URL = "https://appleid.apple.com/auth/oauth2/token"
API_TIMEOUT_SECONDS = 30
CLIENT_SECRET_TTL_SECONDS = 20 * 60
TOKEN_EXPIRY_MARGIN_SECONDS = 60

CONF_CLIENT_ID = "client_id"
CONF_TEAM_ID = "team_id"
CONF_KEY_ID = "key_id"
CONF_PRIVATE_KEY = "private_key"
CONF_ORG_ID = "org_id"
CONF_CURRENCY = "currency"
CONF_REPORT_DAYS = "report_days"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_CAMPAIGN_LIMIT = "campaign_limit"

DEFAULT_CURRENCY = "EUR"
DEFAULT_REPORT_DAYS = 7
DEFAULT_UPDATE_INTERVAL_MINUTES = 60
DEFAULT_CAMPAIGN_LIMIT = 100
DEFAULT_AD_REPORT_CAMPAIGN_LIMIT = 20

MIN_REPORT_DAYS = 1
MAX_REPORT_DAYS = 90
MIN_UPDATE_INTERVAL_MINUTES = 15
MIN_CAMPAIGN_LIMIT = 1
MAX_CAMPAIGN_LIMIT = 1000

SUPPORTED_CURRENCIES = (
    "USD",
    "EUR",
    "GBP",
    "AUD",
    "CAD",
    "JPY",
    "BRL",
    "KRW",
    "CNY",
    "MXN",
    "SEK",
    "PLN",
    "NZD",
    "CHF",
)

ATTR_ORG_ID = "org_id"
ATTR_SOURCE = "source"
ATTR_CURRENCY = "currency"
ATTR_PERIOD_START = "period_start"
ATTR_PERIOD_END = "period_end"
ATTR_REPORT_DAYS = "report_days"
ATTR_SUMMARY = "summary"

TO_REDACT = {
    CONF_CLIENT_ID,
    CONF_TEAM_ID,
    CONF_KEY_ID,
    CONF_PRIVATE_KEY,
}
