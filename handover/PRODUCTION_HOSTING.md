# AutoraX production deployment and hosting decision

## Recommended topology

Expose HTTPS through the host reverse proxy. Forward the website and FastAPI to 127.0.0.1:8000. Allow only authenticated integration webhook routes on a separate hostname. Keep the n8n editor, PostgreSQL, and Qdrant on private interfaces. Leave the existing Compose port mappings on loopback. Use TLS, request body limits, and ingress rate limits for sign-in and source webhooks. Store secrets in the deployment secret store. Configure separate provider credentials for the staging and production instances.

Use PostgreSQL backups, n8n data and encryption-key backups, and Qdrant snapshots. Rehearse restoration on staging with external sends paused. Publish the workflow exports, bind their credentials and workflow IDs, and verify each timer in the n8n execution history. Keep WF-13 at 08:00 Africa/Cairo and include the actual Gmail provider receipt in acceptance evidence.

## Hosting options reviewed

| Option | Use and limits |
|---|---|
| Existing team machine or institutional VM | A reasonable zero-incremental-hosting-cost option when the organization already provides the hardware, storage and internet access. Availability depends on power, uptime, network access, backups, and an owner who can operate it. |
| Render free services | Suitable for a disposable web preview. Web services sleep after 15 minutes, local files are ephemeral, and free Postgres expires after 30 days. Schedule-dependent n8n and durable storage require another deployment design. [Render free-service documentation](https://render.com/docs/free) |
| Oracle Cloud Always Free | A potential demonstration host if a compatible instance and regional capacity are available. Idle instances may be reclaimed. Confirm image architecture support, storage, backup and runtime memory before committing to the stack. [Oracle Always Free resource documentation](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) |

This review establishes provider limits. It does not establish the availability of a deployed AutoraX instance. Use a team-managed host or budget for persistent compute and database capacity if the 08:00 service schedule is an operational commitment.

## Verification

Docker Compose configuration with the n8n profile passed using placeholder credentials. The Docker Desktop Linux engine did not answer. A PostgreSQL and Qdrant multi-container runtime, hosted scheduling, and TLS cutover remain pending. Existing verified SQLite and isolated n8n evidence is preserved.

## Native process option

Run FastAPI on Windows using the project's Python virtual environment and run n8n with its supported Node.js version on the same private host. Start both as dedicated-user services using a supervised startup mechanism that records logs and restarts on failure. Use SQLite for a single-machine rehearsal. For production, point FastAPI and n8n to a separately provisioned PostgreSQL service with distinct databases and least-privilege users. Terminate TLS at the host proxy, throttle customer sign-in and limit webhook upload sizes. Publish only the website and authorized webhook routes.

Qdrant Cloud offers a prototype cluster without a local container runtime. Its free cluster has 1 GB RAM and 4 GB disk and is subject to inactivity suspension after one week and deletion after four weeks. It has no uptime SLA. Use approved staging data and keep an independent snapshot or source copy. [Qdrant cluster limits](https://qdrant.tech/documentation/cloud/create-cluster/)

The native tests used Windows Python, SQLite, Node and locally installed n8n. Docker runtime verification is explicitly excluded.
