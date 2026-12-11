# Halvorsen Cloud API Reference

Base address: `https://api.halvorsen.example/v2`. All requests and responses use JSON in UTF-8.

## Authentication

Send a token in the `Authorization: Bearer` header. Create tokens in the console under Organisation > API access. A token is shown only once and expires after 180 days. Tokens have one of two scopes: `read` or `manage`.

## Rate limits

Each organisation may send 600 requests per minute. Above that, the API answers with status 429 and a `Retry-After` header. Bulk exports do not count towards the limit.

## GET /devices

Returns the devices of the organisation, 100 per page. Pass the value of `next_cursor` as `cursor` to fetch the next page.

## GET /devices/{id}/measurements

Returns measurements in chronological order. Parameters:

| Name | Required | Meaning |
|------|----------|---------|
| from | yes | Start time in ISO 8601 format |
| to | no | End time, defaults to now |
| resolution | no | `raw`, `5m`, `1h` or `1d`; defaults to `5m` |

Raw data is available for the last 90 days. Older data can be read only at a resolution of one hour or one day.

## POST /webhooks

Registers an address that is called when an alarm starts or ends. Every call carries the header `X-Halvorsen-Signature`, an HMAC-SHA256 of the body computed with the webhook secret. Reject calls whose signature does not match. Failed deliveries are repeated eight times over 24 hours, and the webhook is then disabled.

## Error codes

- `HC-4010`: the token has expired or was revoked.
- `HC-4031`: the token lacks the `manage` scope.
- `HC-4092`: the device is already registered to another organisation.
- `HC-4221`: the requested time range is longer than 31 days at raw resolution.
