# Architecture and delivery status

Implemented: persisted tenant/application/environment-scoped people, resources, roles, grants, typed ABAC restrictions, independent request review, simulation, version conflict checks and transactional audit, with an operational web UI. The first delivery retains SQLite and the existing server to preserve local data. The new entrypoint is workspace_server.py; main.py remains unchanged.

Semantics: a live assignment to the exact resource and person must reference an enabled role containing the exact action. Subject/resource must be enabled. Every applicable require rule must pass; matching deny rules override. ABAC never independently grants access. Rule filters support wildcard scope, but role actions do not. Attributes are stored locally; no external authoritative connector exists yet.

Changes take effect immediately. The response fingerprint identifies current configuration but is NOT a published immutable revision. Simulation checks current saved configuration only; no candidate comparison, replay or shadow mode. Data/model isolation is tested; application-scoped administrator delegation is not implemented. Requests are submitted by console operators, not employee accounts. Direct admin grants bypass the request workflow, so four-eyes governance is not universal.

Audit is locally append-only through SQLite triggers, not tamper-proof or WORM. No external checkpoints, archival/retention engine, export pipeline or redaction configuration. Legacy APIs and historical data remain separate from this model.

Target modules NOT delivered:
- OIDC/BFF sessions, SCIM, stable corporate identity lifecycle and scoped service credentials.
- Groups, role inheritance, resource-owner delegation and per-application administrative roles.
- Immutable policy versions, approval-bound publication, signed bundles and agent acknowledgments.
- OPA integration, distributed data plane, revocation channels and freshness guarantees.
- Historical/candidate simulation and impact analysis.
- PostgreSQL migrations/RLS, pagination, durable event transport, protected archive and privacy controls.
- Real application enforcement adapters, TOCTOU protection, rate limits and bounded resource usage.
- Deployment manifests, observability, recovery procedures, penetration/load/browser/integration testing.

Do not label this increment production-ready. Corporate deployment requires these controls and verified enforcement in a real application. No availability, latency or compliance guarantee is claimed.
