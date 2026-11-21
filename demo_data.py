"""Synthetic people and requests. No real accounts or personal data."""
OPERATORS = [
    {"id": "demo_admin", "name": "Lucia Vega", "role": "admin"},
    {"id": "demo_analyst", "name": "Diego Torres", "role": "analyst"},
    {"id": "demo_viewer", "name": "Nora Campos", "role": "viewer"},
]
SUBJECTS = [
    {"id": "usr_alex", "name": "Alex Morgan", "email": "alex.morgan@example.com", "department": "engineering", "role": "developer", "type": "employee"},
    {"id": "usr_sara", "name": "Sara Vidal", "email": "sara.vidal@example.com", "department": "finance", "role": "approver", "type": "employee"},
    {"id": "usr_omar", "name": "Omar Ruiz", "email": "omar.ruiz@example.com", "department": "engineering", "role": "developer", "type": "contractor"},
    {"id": "usr_elena", "name": "Elena Soto", "email": "elena.soto@example.com", "department": "operations", "role": "platform-admin", "type": "employee"},
    {"id": "usr_ines", "name": "Ines Costa", "email": "ines.costa@example.com", "department": "support", "role": "agent", "type": "employee"},
    {"id": "usr_bruno", "name": "Bruno Gil", "email": "bruno.gil@example.com", "department": "sales", "role": "account-manager", "type": "employee"},
]

def context(index, action="read", **resource):
    return {"subject": dict(SUBJECTS[index]), "action": action,
            "resource": {"id": "project_atlas", "classification": "internal", **resource},
            "environment": {"device_trusted": True, "region": "eu-west-1"}}

SCENARIOS = [
    {"name": "Engineering read / allow", "context": context(0)},
    {"name": "Restricted document / deny", "context": context(0, classification="restricted")},
    {"name": "Finance invoice 8400 / allow", "context": context(1, "approve", id="invoice_2048", amount=8400)},
    {"name": "Finance invoice 15000 / deny", "context": context(1, "approve", id="invoice_2049", amount=15000)},
    {"name": "Contractor production / deny", "context": context(2, id="production_db", stage="production")},
    {"name": "Support without allow policy / deny", "context": context(4)},
]
EXTRA_POLICIES = [
    {"name": "Finance approval limit", "effect": "allow", "status": "active", "match": "all", "conditions": [
        {"path": "subject.department", "op": "eq", "value": "finance"},
        {"path": "action", "op": "eq", "value": "approve"},
        {"path": "resource.amount", "op": "lte", "value": 10000}]},
    {"name": "Contractors cannot access production", "effect": "deny", "status": "active", "match": "all", "conditions": [
        {"path": "subject.type", "op": "eq", "value": "contractor"},
        {"path": "resource.stage", "op": "eq", "value": "production"}]},
    {"name": "Production deployment approval", "effect": "allow", "status": "draft", "match": "all", "conditions": [
        {"path": "subject.role", "op": "eq", "value": "platform-admin"},
        {"path": "action", "op": "eq", "value": "deploy"},
        {"path": "environment.change_approved", "op": "eq", "value": True}]},
]
