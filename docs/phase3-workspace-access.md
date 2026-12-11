# Phase 3 workspace access and verification

Production Compose requires a unique workspace password and a distinct service administrator token, each at least 32 characters. Browser operators use the username operator. The password protects API reads, writes, interactive API docs and the website. Reviewer and administrator endpoints retain their own credentials and checks. The health and readiness probes are public so a supervisor can monitor the service. Normal local development remains open if the workspace password is unset.

For separate organizations, deploy separate FastAPI instances, databases, knowledge volumes and credentials. This change establishes an instance boundary. Shared-database multi-tenant isolation and individual operator sign-in remain open. Put TLS in front of any network-exposed deployment. Browser writes reject cross-site requests. When using a TLS proxy, forward the original Host and scheme so same-origin form submissions continue to work.

The local n8n exports attach the configured service token to requests targeting AUTORAX_API. Set that value and AUTORAX_ADMIN_TOKEN in the n8n runtime before using the protected deployment. Rotation requires updating both FastAPI and n8n. The cloud gateway continues using its existing credential binding. Update any other authorized API clients before enabling the perimeter.

The Phase 3 backend suite passed 166 tests, including a protected shipment read, an unauthenticated write rejection, a cross-origin write rejection and preservation of administrator authorization. All local HTTP nodes targeting AUTORAX_API were checked for the configured service credential reference. The workflow archive contains the individual JSON exports. Live execution still requires separate runtime evidence.
