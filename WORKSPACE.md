# AUTHLY workspace

Python 3.10+, standard library. Run `python workspace_server.py`, open http://127.0.0.1:8000. Stop the old server first. Keep all repository files together. Do not delete authly.db. main.py still starts the old interface.

## Workflow

Create a person, a resource and a role with exact action names (read, approve). Assign the role to the person on that resource. Use Comprobar acceso. Add attribute rules to restrict access. Disable a record or assignment to revoke it. Resource amounts are integer minor units: 840000 means EUR 8,400.00. Scope amount restrictions by currency when required; there is no exchange conversion.

Admin manages records/reviews; analyst reads, submits requests on behalf of people and evaluates; viewer reads only. A different administrator must review a request. Approval creates an assignment transactionally. Console accounts and target people are different. Application key and environment select isolated namespaces, initially empty; they do not create deployed integrations. Console roles currently span the whole tenant.

## Security and persistence

AUTHLY_DEMO=1 is local identity mode, with loopback-only account switching. Do not expose it publicly. For configured credentials set AUTHLY_DEMO=0 and AUTHLY_TOKENS to a JSON object mapping strong random secrets to {id,tenant,name,role}. The legacy principal loader currently retains tenant/name/role for local operators, with name-based identity fallback. Configure unique names until stable corporate identities are implemented. HOST, PORT and AUTHLY_DB configure execution. TLS and real identity integration are required before deployment; token entry is not SSO.

New cp_objects/cp_events tables are added idempotently. Existing policies, audit and subjects remain unchanged. Legacy /api/decide and /api/policies remain separate compatibility APIs: they do not evaluate the new workspace configuration. Never mix these paths in an integration.

## API and tests

Bearer auth; JSON writes; same-origin guard. Scope query: app=workspace&env=production.

GET /api/cp/snapshot; POST /api/cp/{people,resources,roles,grants,rules}; PUT /api/cp/{collection}/{id} with current version; POST /api/cp/requests; POST /api/cp/requests/{id}/review with version/outcome/reason; POST /api/cp/{simulate,authorize} with person_id/resource_id/action.

Attributes come from stored records, not caller claims. Both evaluation endpoints use the same engine; neither performs business operations. Integrating servers must enforce results and handle resource version changes. Activity displays 100 events; collections are not paginated yet.

Run `python -m unittest -v test_controlplane`. The 16 domain tests and Python/JavaScript syntax checks passed during preparation. HTTP, browser, legacy test suites, Docker and load tests were not executed. See WORKSPACE_ARCHITECTURE.md for the substantial work still required.
