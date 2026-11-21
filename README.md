# AUTHLY

Local full-stack ABAC prototype with policy builder, live PDP simulator, audit console and fictional users. Python 3.10+, no dependencies.

## Run the complete app

```sh
python main.py
```

Open http://127.0.0.1:8000. **Use main.py**, not the legacy server.py entrypoint. Keep server.py, app.html, main.py, demo.js and demo_data.py together. The extended handler reads HTML explicitly as UTF-8 for Windows.

## Fictional identities

Navigation: **Fictional users**.

| Local demo operator | Workspace role |
|---|---|
| Lucia Vega | admin: policies, evaluations, audit, export |
| Diego Torres | analyst: evaluations, audit, export |
| Nora Campos | viewer: read only |

Use **Use demo session** to switch locally. Tokens are random per server startup; no credentials are committed. Demo login requires loopback and is disabled in non-demo mode.

Six separate subjects (not login accounts): Alex Morgan, Sara Vidal, Omar Ruiz, Elena Soto, Ines Costa and Bruno Gil. All addresses use example.com. Selecting a subject copies attributes into the simulator and never changes your signed-in operator.

Six scenarios cover engineering allow, restricted deny, finance below/above 10000, contractor production deny and default deny. Expected results assume unmodified initial policies. The evaluate button is above the editor.

## Data

SQLite authly.db stores policies, audit and demo subjects. First demo startup creates two base policies plus three extension policies (one draft), six subjects and six labeled sample decisions. Extension seeding runs once transactionally and preserves existing records and policy edits. Metrics include labeled seed events. No real personal data is imported. Do not commit databases or secrets.

## Non-demo configuration

```sh
export AUTHLY_DEMO=0
export AUTHLY_TOKENS='{"REPLACE_WITH_RANDOM_SECRET":{"tenant":"your-workspace","name":"Admin","role":"admin"}}'
python main.py
```

HOST defaults to 127.0.0.1, PORT to 8000, AUTHLY_DB to authly.db beside the server. Demo mode must bind to loopback. Configured principals need tenant, name and role (admin/analyst/viewer). No demo directory, login or seed is enabled in non-demo mode.

## API

Bearer auth; writes require application/json. Core: /api/me, /api/policies, /api/policies/{id}, /api/decide, /api/stats, /api/audit, /api/audit/export and /api/audit/verify. Updates/deletes require the current policy version. Audit supports q/kind/decision/offset/limit. CSV exports are audited. Decisions accept {"context":{"subject":{},"resource":{},"action":"read","environment":{}}}.

Extended demo: GET /api/demo-data (authenticated acme workspace; no tokens in directory), POST /api/demo-login with {"id":"demo_analyst"} (loopback only). Health and loopback demo bootstrap are unauthenticated.

## Tests and Docker

```sh
python -m unittest -v test_authly test_demo
docker build -t authly .
```

Docker uses non-demo mode: supply AUTHLY_TOKENS, publish port 8000 and mount persistent storage at /data. The patch was checked with three fixture tests, Python compilation and node --check. HTTP integration tests are included but were not executed for this update; browser rendering and Docker were not tested.

## Limits

This is a reconstructed functional prototype, not a certified enterprise SaaS. No registration, passwords, invitations, SSO, billing or production user directory. Static tokens and caller-supplied simulator attributes are not production identity verification. Add TLS/production hosting, trusted attribute sources, enforcement in consuming apps, rate limits, scalable indexed storage, backups, monitoring, redaction and retention controls. Local audit chains are not immutable: database administrators can rewrite/truncate them. Use external signed checkpoints and WORM storage for stronger evidence. Audit contains raw attributes; use synthetic data. Live evaluation uses debounced HTTP; dashboard/audit refresh polls every five seconds. No claim of compliance or production readiness.
