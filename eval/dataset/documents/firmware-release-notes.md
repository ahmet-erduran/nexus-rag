# Firmware Release Notes

## Version 5.3.0 (2026-09-14)

- New: night mode dims the light ring of the AQ-200 between 22:00 and 06:00.
- Changed: devices now check for updates once per day instead of once per hour.
- Fixed: the humidity reading of the AQ-200 was up to 4 percentage points too low below 10 degrees Celsius.

## Version 5.2.1 (2026-07-02)

- Security: closes a flaw that let anyone on the local network read the status page of the AQ-350 without a PIN (HSA-2026-03). Please install this version immediately.

## Version 5.2.0 (2026-05-20)

- New: the AQ-350 can send its measurements to a building management system over Modbus TCP on port 502.
- Changed: the minimum version of the Halvorsen Home app is now 7.1.
- Known problem: after the update, the AQ-350 may show a relay fault until it is restarted once.

## Version 5.1.0 (2026-02-11)

- New: offline storage of the AQ-200 was extended from 3 to 14 days.
- Removed: support for the old cloud interface v1. Integrations must use v2.
- Fixed: daylight saving time shifted the daily summary by one hour.

## Version 5.0.0 (2025-11-03)

- New: encrypted firmware images. After installing 5.0.0 it is not possible to go back to any 4.x version.
- Changed: telemetry is now sent in batches of 20 readings, which cuts mobile data use by about 60 percent.
