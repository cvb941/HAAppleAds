"""Config flow for Apple Ads."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import selector

from .api import AppleAdsApi, AppleAdsAuthError, AppleAdsError
from .const import (
    CONF_CAMPAIGN_LIMIT,
    CONF_CLIENT_ID,
    CONF_CURRENCY,
    CONF_KEY_ID,
    CONF_ORG_ID,
    CONF_PRIVATE_KEY,
    CONF_REPORT_DAYS,
    CONF_TEAM_ID,
    CONF_UPDATE_INTERVAL,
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
    SUPPORTED_CURRENCIES,
)

_LOGGER = logging.getLogger(__name__)


class AppleAdsConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle an Apple Ads config flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry: config_entries.ConfigEntry | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AppleAdsOptionsFlow:
        """Create the options flow."""
        return AppleAdsOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            _normalize_user_input(user_input)
            errors = await _async_validate_input(self.hass, user_input)
            if not errors:
                await self.async_set_unique_id(str(user_input[CONF_ORG_ID]))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Apple Ads {user_input[CONF_ORG_ID]}",
                    data=dict(user_input),
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(),
            errors=errors,
        )

    async def async_step_reauth(
        self,
        entry_data: dict[str, Any],
    ) -> FlowResult:
        """Handle reauthentication."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> FlowResult:
        """Confirm reauthentication with new Apple Ads credentials."""
        errors: dict[str, str] = {}
        if user_input is not None and self._reauth_entry is not None:
            data = dict(self._reauth_entry.data)
            data.update(user_input)
            _normalize_user_input(data)
            errors = await _async_validate_input(self.hass, data)
            if not errors:
                self.hass.config_entries.async_update_entry(
                    self._reauth_entry,
                    data=data,
                )
                await self.hass.config_entries.async_reload(self._reauth_entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=_reauth_schema(),
            errors=errors,
        )


class AppleAdsOptionsFlow(config_entries.OptionsFlow):
    """Handle Apple Ads options."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> FlowResult:
        """Manage options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            _normalize_options_input(user_input)
            errors = _validate_options(user_input)
            if not errors:
                return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(self.config_entry),
            errors=errors,
        )


async def _async_validate_input(
    hass: HomeAssistant,
    user_input: dict[str, Any],
) -> dict[str, str]:
    """Validate Apple Ads credentials and organization."""
    api = AppleAdsApi(
        async_get_clientsession(hass),
        user_input[CONF_CLIENT_ID],
        user_input[CONF_TEAM_ID],
        user_input[CONF_KEY_ID],
        user_input[CONF_PRIVATE_KEY],
        user_input[CONF_ORG_ID],
    )
    try:
        await api.async_validate()
    except AppleAdsAuthError:
        return {"base": "invalid_auth"}
    except AppleAdsError as err:
        _LOGGER.debug("Apple Ads validation failed: %s", err)
        return {"base": "cannot_connect"}
    return {}


def _normalize_user_input(user_input: dict[str, Any]) -> None:
    user_input[CONF_ORG_ID] = str(user_input[CONF_ORG_ID]).strip()
    user_input[CONF_CLIENT_ID] = str(user_input[CONF_CLIENT_ID]).strip()
    user_input[CONF_TEAM_ID] = str(user_input[CONF_TEAM_ID]).strip()
    user_input[CONF_KEY_ID] = str(user_input[CONF_KEY_ID]).strip()
    user_input[CONF_PRIVATE_KEY] = str(user_input[CONF_PRIVATE_KEY]).strip()
    _normalize_options_input(user_input)


def _normalize_options_input(user_input: dict[str, Any]) -> None:
    user_input[CONF_CURRENCY] = str(user_input[CONF_CURRENCY]).upper()
    user_input[CONF_REPORT_DAYS] = int(user_input[CONF_REPORT_DAYS])
    user_input[CONF_UPDATE_INTERVAL] = int(user_input[CONF_UPDATE_INTERVAL])
    user_input[CONF_CAMPAIGN_LIMIT] = int(user_input[CONF_CAMPAIGN_LIMIT])


def _validate_options(user_input: dict[str, Any]) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not MIN_REPORT_DAYS <= user_input[CONF_REPORT_DAYS] <= MAX_REPORT_DAYS:
        errors[CONF_REPORT_DAYS] = "report_days_out_of_range"
    if user_input[CONF_UPDATE_INTERVAL] < MIN_UPDATE_INTERVAL_MINUTES:
        errors[CONF_UPDATE_INTERVAL] = "interval_too_low"
    if not MIN_CAMPAIGN_LIMIT <= user_input[CONF_CAMPAIGN_LIMIT] <= MAX_CAMPAIGN_LIMIT:
        errors[CONF_CAMPAIGN_LIMIT] = "campaign_limit_out_of_range"
    return errors


def _user_schema() -> vol.Schema:
    """Return initial config flow schema."""
    return vol.Schema(
        {
            vol.Required(CONF_CLIENT_ID): str,
            vol.Required(CONF_TEAM_ID): str,
            vol.Required(CONF_KEY_ID): str,
            vol.Required(CONF_PRIVATE_KEY): selector(
                {"text": {"multiline": True}}
            ),
            vol.Required(CONF_ORG_ID): str,
            **_options_schema_fields({}),
        }
    )


def _reauth_schema() -> vol.Schema:
    """Return reauth schema."""
    return vol.Schema(
        {
            vol.Required(CONF_CLIENT_ID): str,
            vol.Required(CONF_TEAM_ID): str,
            vol.Required(CONF_KEY_ID): str,
            vol.Required(CONF_PRIVATE_KEY): selector(
                {"text": {"multiline": True}}
            ),
        }
    )


def _options_schema(config_entry: config_entries.ConfigEntry) -> vol.Schema:
    """Return options flow schema."""
    options = config_entry.options
    data = config_entry.data
    defaults = {
        CONF_CURRENCY: options.get(
            CONF_CURRENCY,
            data.get(CONF_CURRENCY, DEFAULT_CURRENCY),
        ),
        CONF_REPORT_DAYS: options.get(
            CONF_REPORT_DAYS,
            data.get(CONF_REPORT_DAYS, DEFAULT_REPORT_DAYS),
        ),
        CONF_UPDATE_INTERVAL: options.get(
            CONF_UPDATE_INTERVAL,
            data.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_MINUTES),
        ),
        CONF_CAMPAIGN_LIMIT: options.get(
            CONF_CAMPAIGN_LIMIT,
            data.get(CONF_CAMPAIGN_LIMIT, DEFAULT_CAMPAIGN_LIMIT),
        ),
    }
    return vol.Schema(_options_schema_fields(defaults))


def _options_schema_fields(defaults: dict[str, Any]) -> dict[vol.Marker, Any]:
    """Return shared option schema fields."""
    return {
        vol.Required(
            CONF_CURRENCY,
            default=defaults.get(CONF_CURRENCY, DEFAULT_CURRENCY),
        ): selector(
            {"select": {"mode": "dropdown", "options": list(SUPPORTED_CURRENCIES)}}
        ),
        vol.Required(
            CONF_REPORT_DAYS,
            default=defaults.get(CONF_REPORT_DAYS, DEFAULT_REPORT_DAYS),
        ): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_REPORT_DAYS, max=MAX_REPORT_DAYS),
        ),
        vol.Required(
            CONF_UPDATE_INTERVAL,
            default=defaults.get(
                CONF_UPDATE_INTERVAL,
                DEFAULT_UPDATE_INTERVAL_MINUTES,
            ),
        ): vol.All(vol.Coerce(int), vol.Range(min=MIN_UPDATE_INTERVAL_MINUTES)),
        vol.Required(
            CONF_CAMPAIGN_LIMIT,
            default=defaults.get(CONF_CAMPAIGN_LIMIT, DEFAULT_CAMPAIGN_LIMIT),
        ): vol.All(
            vol.Coerce(int),
            vol.Range(min=MIN_CAMPAIGN_LIMIT, max=MAX_CAMPAIGN_LIMIT),
        ),
    }
