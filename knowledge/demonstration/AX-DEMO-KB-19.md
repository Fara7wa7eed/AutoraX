# Shipment checkpoint and tracking updates
Document ID AX-DEMO-KB-19 · Version 1.0 · Audience operator · Synthetic demonstration policy
Source metadata: AutoraX acceptance fixture, synthetic operations policy pack.

## Purpose and scope
Record append-only shipment evidence with stable identifiers. Applies to the synthetic AutoraX demonstration and its recorded shipment evidence.

## Decision criteria
A factory, warehouse, carrier or market system reports a new shipment event.

## Policy and procedure
Confirm the event ID and source. Record the source event ID, timestamp with timezone, stage and location. Send new observations once and report duplicate or stale rows.

## Exceptions
A corrected observation requires a new source ID and a valid later observation. Conflicting older records remain in the audit trail.

## Approval and evidence
Approved source credentials submit checkpoints; dispatch resolves conflicting observations. Record the order reference, time, decision, and supporting evidence in the applicable workspace record.
