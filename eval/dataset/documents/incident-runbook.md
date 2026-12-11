# Incident Response Runbook: Halvorsen Cloud

This runbook is for the engineer on call. It covers the data platform that receives measurements from sensors in the field.

## Severity levels

- SEV1: measurements are being lost, or customers cannot see any data. Acknowledge within 5 minutes and open a bridge call.
- SEV2: a major function is degraded but no measurements are lost. Acknowledge within 15 minutes.
- SEV3: a minor fault with a workaround. Handle it during the next working day.

If the first responder does not acknowledge in time, the pager escalates to the secondary engineer and, after a further 10 minutes, to the engineering manager.

## Ingestion backlog

Symptom: the alert `IngestLagHigh` fires, which means that the oldest unprocessed message in the `telemetry-raw` topic is more than 300 seconds old.

1. Check whether the consumers are running. If pods are restarting, read their logs for out-of-memory kills.
2. Scale the `telemetry-writer` deployment from 4 to 12 replicas.
3. If the lag does not fall within ten minutes, check the database for long-running locks.

Messages are retained in the topic for 72 hours, so nothing is lost as long as the backlog is cleared within that time.

## Expired certificates

Symptom: gateways report `TLS_HANDSHAKE_FAILED`. Renew the certificate with `hcloud cert rotate --edge`, then restart the edge proxies one region at a time. Gateways reconnect on their own within 15 minutes.

## Database failover

The primary database fails over automatically when it is unreachable for 30 seconds. After a failover, confirm that the new primary accepts writes, and rebuild the old primary as a replica. Never start the old primary as a writable node, because both nodes would then accept different data.

## Communication

Update the public status page within 20 minutes of declaring a SEV1, and then every 30 minutes until it is resolved. The communications lead writes these updates, so that the responders can concentrate on the repair.

## Afterwards

Write a blameless review within five working days for every SEV1 and SEV2. List contributing factors, and give each follow-up action an owner and a due date.
