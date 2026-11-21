# AUTHLY

Local full-stack ABAC prototype with policy builder, PDP simulator, audit console and user directory. Python 3.10+, no dependencies.

## Run

```sh
python main.py
```

Open http://127.0.0.1:8000. Use main.py rather than the legacy server.py entrypoint. Keep server.py, app.html, main.py, demo.js and demo_data.py together. Text files are explicitly read as UTF-8 by the extended entrypoint.

## Interface

Workspace: AUTHLY. Navigation: Usuarios. Switch accounts using Cambiar usuario in the sidebar or the workspace-user table. Solicitudes guardadas loads request attributes into the simulator; it does not change the signed-in user. The evaluate button is above the editor.

| Local operator | Permission |
|---|---|
| Lucia Vega | Administrador |
| Diego Torres | Analista |
| Nora Campos | Solo lectura |

The subject directory contains six separate fictional identities with example.com addresses. They are not login accounts. Account permissions and subject attributes are distinct.

## Local identity mode and data

AUTHLY_DEMO=1 is the default local testing mode. The uncluttered interface does not repeat demo banners, but the underlying mechanism is unchanged: operator switching is an unauthenticated local testing facility, NOT a production login system. It requires loopback, local Host/Origin checks and is disabled when AUTHLY_DEMO=0. Tokens are random per server startup. No passwords or secrets are committed. Do not expose this identity selector publicly.

SQLite authly.db stores policies, audit records and subject fixtures. Initial data includes five policies (one draft), six subjects and six recorded requests. Seeding preserves existing records and policy edits. Seed history remains labeled in the audit trail; removing UI banners does not alter audit evidence. No real personal data is imported. Do not commit databases or secrets.

## Non-demo mode

```sh
export AUTHLY_DEMO=0
export AUTHLY_TOKENS='{"REPLACE_WITH_RANDOM_SECRET":{"tenant":"your-workspace","name":"Admin","role":"admin"}}'
python main.py
```

Configured principals require tenant, name and admin/analyst/viewer role. HOST defaults to 127.0.0.1; PORT to 8000. AUTHLY_DB selects the SQLite file. No fixture directory or local account switching is enabled in non-demo mode.

## API and validation

Core API: /api/me, /api/policies, /api/policies/{id}, /api/decide, /api/stats, /api/audit, /api/audit/export, /api/audit/verify. Bearer auth; mutations use application/json. Policy writes require current versions. Audit supports q/kind/decision/offset/limit. Local extension routes remain /api/demo-data and /api/demo-login; internal names do not affect interface labels.

```sh
python -m unittest -v test_authly test_demo
docker build -t authly .
```

Docker uses non-demo mode: configure AUTHLY_TOKENS, publish port 8000, mount /data. This UI revision passed node --check; browser rendering and end-to-end flows have not been tested.

## Production boundaries

Presentation polish does not make this a production SaaS. There is no registration, password authentication, SSO, invitations, billing or production user directory. Add production hosting/TLS, trusted attribute sources, enforcement in consuming apps, rate limiting, scalable indexed storage, backups, monitoring and redaction/retention controls. Caller-supplied simulator attributes are not verified identity. SQLite audit hashes/triggers are not immutable storage; administrators can rewrite/truncate chains. Use external signed checkpoints and WORM storage for stronger evidence. Audit payloads contain raw attributes: use synthetic data. Live evaluation uses debounced HTTP; overview/audit refresh uses polling. No compliance or production-readiness claim.
