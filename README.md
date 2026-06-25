# Apple Ads

Home Assistant custom integration for Apple Ads campaign and ad reporting.

`apple_ads` uses Apple Ads Campaign Management API 5 and exposes aggregate
campaign/ad metrics as Home Assistant sensor entities. It is designed for HACS
style installation and follows the same coordinator/config-flow shape as HARC.

## Status

This is an early custom integration. Apple documents the current Campaign
Management API as API 5 and says a new Apple Ads Platform API is coming in
Summer 2026, with Campaign Management API sunset on January 26, 2027. This
integration deliberately keeps API parsing conservative so future API changes do
not publish invented values.

## Features

- UI config flow. No YAML setup.
- One Home Assistant device per Apple Ads organization.
- Uses OAuth 2 client credentials with an ES256 client secret generated locally.
- Uses Home Assistant's async HTTP session and `DataUpdateCoordinator`.
- Polls campaign catalog, campaign-level reports, and ad-level reports.
- Handles Apple Ads authentication failures with Home Assistant reauth.
- Handles rate limiting without logging or exposing secrets.
- Redacts the private key and OAuth identifiers from diagnostics.

## Apple Ads requirements

In Apple Ads Advanced, create API credentials:

1. Generate an EC private key:

   ```bash
   openssl ecparam -genkey -name prime256v1 -noout -out private-key.pem
   ```

2. Extract and upload the public key:

   ```bash
   openssl ec -in private-key.pem -pubout -out public-key.pem
   ```

3. Copy the generated `clientId`, `teamId`, and `keyId`.
4. Find the `orgId` for the Apple Ads organization/campaign group.

Do not put the private key in source files, README examples, dashboards, or
browser-side code.

## Installation

### HACS custom repository

1. Add `cvb941/HAAppleAds` in HACS as a custom repository.
2. Select category `Integration`.
3. Install `Apple Ads`.
4. Restart Home Assistant.
5. Go to Settings > Devices & services > Add integration.
6. Search for `Apple Ads`.

### Manual

Copy the integration directory into Home Assistant:

```text
/config/custom_components/apple_ads
```

The source path in this repository is:

```text
custom_components/apple_ads
```

Restart Home Assistant, then add the integration from Settings > Devices &
services.

## Configuration

The config flow asks for:

- Apple Ads `clientId`
- Apple Ads `teamId`
- Apple Ads `keyId`
- EC private key PEM
- Organization ID (`orgId`)
- Fallback currency, used when report rows do not contain a currency
- Report window in days, default 7
- Update interval, default 60 minutes, minimum 15 minutes
- Campaign row limit, default 100

Options can later change the fallback currency, report window, update interval,
and campaign row limit.

## Example sensors

Entity IDs depend on Home Assistant's entity registry, but the default names
produce sensors such as:

- `sensor.apple_ads_spend`
- `sensor.apple_ads_impressions`
- `sensor.apple_ads_taps`
- `sensor.apple_ads_installs`
- `sensor.apple_ads_ttr`
- `sensor.apple_ads_average_cpt`
- `sensor.apple_ads_average_cpm`
- `sensor.apple_ads_average_cpi`
- `sensor.apple_ads_campaigns_total`
- `sensor.apple_ads_running_campaigns`
- `sensor.apple_ads_reported_ads`
- `sensor.apple_ads_ads_with_spend`

The spend sensor includes compact `top_campaigns` and `top_ads` attributes.
Attributes are capped to avoid bloating the Home Assistant recorder.

## Development

Install test dependencies and run tests:

```bash
python3 -m pip install -e ".[test]"
python3 -m pytest
```

Run a basic syntax check:

```bash
python3 -m compileall custom_components tests
```
