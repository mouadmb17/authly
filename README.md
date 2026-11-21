# AUTHLY

Reconstructed full-stack source edition: visual ABAC policy builder, server-side PDP simulator, and enterprise-style audit console. The earlier generated ZIP was not available across turns; this is a new source implementation, not a byte-for-byte copy.

## Run

Requires Python 3.10+. No dependencies or build step.

```sh
python server.py
```

Open http://127.0.0.1:8000. Loopback-only demo mode seeds two policies, generates an ephemeral admin token, and persists changes in `authly.db`.

## Features

- Responsive dashboard with actual stored metrics and recent-decision chart.
- Visual policy conditions, typed JSON values, ALL/ANY matching, active/draft/disabled status, search, versioned updates and delete confirmations.
- Subject/resource/action/environment inputs; deny-by-default and deny-overrides. Missing attributes fail comparisons except `exists: false`.
- JSON request editor, sample scenarios, debounced live evaluation and condition-level decision traces. All evaluations are audited.
- Searchable audit events, type/decision filters, pagination, full payload inspection, CSV export and SHA-256 chain verification.
- Server-derived tenants and admin/analyst/viewer roles. Analysts evaluate/export; viewers read; admins also manage policies.
- Serialized SQLite writes; policy mutations and decision audit records commit atomically. Append-only audit triggers.

## Token mode

Disable demo and configure `AUTHLY_TOKENS` as a JSON mapping of random bearer secrets to principals:

```sh
export AUTHLY_DEMO=0
export AUTHLY_TOKENS='{"REPLACE_WITH_RANDOM_SECRET":{"tenant":"acme","name":"Admin","role":"admin"}}'
python server.py
```

Additional settings: `HOST` (default 127.0.0.1), `PORT` (8000), `AUTHLY_DB` (authly.db next to server). Never commit tokens or databases. Browser tokens live in sessionStorage.

## API

Bearer authentication except `/api/health` and loopback `/api/demo`.

- GET /api/me, /api/policies, /api/stats
- POST /api/policies (name, effect, status, match, conditions)
- PUT /api/policies/{id} (same fields plus current version)
- DELETE /api/policies/{id} with JSON {"version":1}
- POST /api/decide with JSON {"context":{"subject":{},"resource":{},"action":"read","environment":{}}}
- GET /api/audit?q=&kind=&decision=&offset=0&limit=20
- POST /api/audit/export with the same filters and JSON {} (all matches)
- GET /api/audit/verify

Mutations require application/json. CSV exports are themselves audited.

## Tests

```sh
python -m unittest -v test_authly
```

## Production boundaries

Functional local application, not a certified or production-hardened SaaS. Python's standard-library HTTP server is for development. Add production hosting/TLS, SSO/OIDC, short-lived credentials, trusted attribute providers, policy enforcement in consuming applications, rate limiting, indexed storage, backups, monitoring, redaction and retention controls before production. Caller-supplied simulator attributes are not verified identity claims.

Audit chains and triggers are not immutable storage: an administrator can rewrite or truncate them. Use external signed checkpoints and WORM storage for stronger evidence. Audit payloads contain raw attributes and traces; use synthetic data. Metrics and audit filtering scan tenant history and are not optimized for large deployments. Live evaluation is debounced HTTP; dashboard/audit refresh uses five-second polling, not WebSockets. No billing, invitations, SSO, nested policy groups, external enforcement, or compliance certification is included. Browser rendering and Docker were not tested.
