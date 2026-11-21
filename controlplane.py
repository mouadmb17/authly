"""Tenant-scoped RBAC/ABAC workspace; standard library only."""
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
KINDS = {'people', 'resources', 'roles', 'grants', 'rules', 'requests'}
ENVIRONMENTS = {'development', 'staging', 'production'}
class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
def fail(status, message):
    raise Problem(status, message)
def now():
    return datetime.now(timezone.utc).isoformat()
def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
def text(data, key, default=None):
    value = data.get(key, default)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 160:
        fail(400, 'Invalid field: ' + key)
    return value.strip()
def expiry(value):
    if value in (None, ''):
        return None
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            raise ValueError()
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, AttributeError):
        fail(400, 'expires_at requires an ISO timestamp with timezone')
def identity(user):
    return user.get('id') or hashlib.sha256((user['tenant'] + ':' + user['name']).encode()).hexdigest()
class Store:
    def __init__(self, path):
        self.path = str(path)
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn
    def init(self):
        with self.connect() as conn:
            conn.executescript("""CREATE TABLE IF NOT EXISTS cp_objects(
              tenant TEXT NOT NULL, app TEXT NOT NULL, environment TEXT NOT NULL,
              kind TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL,
              document TEXT NOT NULL, PRIMARY KEY(tenant,app,environment,kind,id));
              CREATE TABLE IF NOT EXISTS cp_events(
              seq INTEGER PRIMARY KEY, tenant TEXT NOT NULL, app TEXT NOT NULL,
              environment TEXT NOT NULL, document TEXT NOT NULL);
              CREATE INDEX IF NOT EXISTS cp_events_scope ON cp_events(tenant,app,environment,seq);
              CREATE TRIGGER IF NOT EXISTS cp_events_no_update BEFORE UPDATE ON cp_events
              BEGIN SELECT RAISE(ABORT,'append only'); END;
              CREATE TRIGGER IF NOT EXISTS cp_events_no_delete BEFORE DELETE ON cp_events
              BEGIN SELECT RAISE(ABORT,'append only'); END;""")
    def scope(self, user, app, environment):
        if user.get('role') not in ('admin', 'analyst', 'viewer'):
            fail(403, 'Unsupported console role')
        if environment not in ENVIRONMENTS:
            fail(400, 'Invalid environment')
        if not isinstance(app, str) or not app or len(app) > 80 or not app.replace('-', '').replace('_', '').isalnum():
            fail(400, 'Invalid application key')
        return (user['tenant'], app, environment)
    def listing(self, conn, scope, kind):
        return [json.loads(row[0]) for row in conn.execute(
            'SELECT document FROM cp_objects WHERE tenant=? AND app=? AND environment=? AND kind=? ORDER BY id', (*scope, kind))]
    def get(self, conn, scope, kind, key):
        row = conn.execute('SELECT document FROM cp_objects WHERE tenant=? AND app=? AND environment=? AND kind=? AND id=?', (*scope, kind, key)).fetchone()
        if not row:
            fail(404, kind + ': record not found in this application and environment')
        return json.loads(row[0])
    def event(self, conn, scope, user, kind, data):
        event = {'id': str(uuid.uuid4()), 'at': now(), 'actor': user['name'],
                 'actor_id': identity(user), 'kind': kind, 'data': data}
        conn.execute('INSERT INTO cp_events(tenant,app,environment,document) VALUES(?,?,?,?)', (*scope, encode(event)))
        return event['id']
    def put(self, conn, scope, kind, doc):
        conn.execute('INSERT OR REPLACE INTO cp_objects VALUES(?,?,?,?,?,?,?)',
                     (*scope, kind, doc['id'], doc['version'], encode(doc)))
    def snapshot(self, user, app, environment):
        scope = self.scope(user, app, environment)
        with self.connect() as conn:
            conn.execute('BEGIN')
            result = {kind: self.listing(conn, scope, kind) for kind in sorted(KINDS)}
            result['activity'] = [json.loads(row[0]) for row in conn.execute(
                'SELECT document FROM cp_events WHERE tenant=? AND app=? AND environment=? ORDER BY seq DESC LIMIT 100', scope)]
        result['scope'] = {'application': app, 'environment': environment}
        return result
    def save(self, user, app, environment, kind, data, key=None):
        scope = self.scope(user, app, environment)
        if kind not in KINDS - {'requests'}:
            fail(404, 'Unknown collection')
        if user['role'] != 'admin':
            fail(403, 'Administrator required')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            old = self.get(conn, scope, kind, key) if key else None
            if old and (type(data.get('version')) is not int or data['version'] != old['version']):
                fail(409, 'Record changed. Refresh before saving.')
            doc = self.validate(conn, scope, kind, data)
            doc.update(id=key or str(uuid.uuid4()), version=old['version'] + 1 if old else 1)
            self.put(conn, scope, kind, doc)
            self.event(conn, scope, user, kind + ('.updated' if old else '.created'), {'before': old, 'after': doc})
            return doc
    def validate(self, conn, scope, kind, data):
        enabled = data.get('enabled', True)
        if type(enabled) is not bool:
            fail(400, 'enabled must be boolean')
        out = {'enabled': enabled}
        if kind in ('people', 'resources', 'roles', 'rules'):
            out['name'] = text(data, 'name')
        if kind == 'people':
            out.update(department=text(data, 'department'), email=text(data, 'email'))
        elif kind == 'resources':
            classification = data.get('classification', 'internal')
            if classification not in ('internal', 'confidential', 'restricted'):
                fail(400, 'Invalid classification')
            amount = data.get('amount_minor', 0)
            if type(amount) is not int or not 0 <= amount <= 10**14:
                fail(400, 'Amount must be a nonnegative integer in minor units')
            out.update(resource_type=text(data, 'resource_type'), department=text(data, 'department'),
                       classification=classification, amount_minor=amount, currency=text(data, 'currency', 'EUR'))
        elif kind == 'roles':
            actions = data.get('actions')
            if not isinstance(actions, list) or not 1 <= len(actions) <= 30 or any(not isinstance(a, str) or not a or len(a) > 80 for a in actions):
                fail(400, 'Provide 1-30 action names')
            out['actions'] = sorted(set(actions))
        elif kind == 'grants':
            for field, collection in [('person_id', 'people'), ('role_id', 'roles'), ('resource_id', 'resources')]:
                value = text(data, field)
                self.get(conn, scope, collection, value)
                out[field] = value
            out.update(reason=text(data, 'reason'), expires_at=expiry(data.get('expires_at')))
        elif kind == 'rules':
            path = data.get('path')
            schema = {'subject.department': str, 'resource.department': str, 'resource.classification': str,
                      'resource.amount_minor': int, 'resource.currency': str, 'action': str}
            if path not in schema or data.get('op') not in ('eq', 'neq', 'lte', 'gte'):
                fail(400, 'Unsupported attribute or operator')
            value = data.get('value')
            if type(value) is not schema[path] or (data['op'] in ('lte', 'gte') and schema[path] is not int):
                fail(400, 'Attribute value has the wrong type')
            effect = data.get('effect')
            if effect not in ('require', 'deny'):
                fail(400, 'Rule effect must be require or deny')
            out.update(path=path, op=data['op'], value=value, effect=effect,
                       action=text(data, 'action', '*'), resource_type=text(data, 'resource_type', '*'))
        return out
    def request(self, user, app, environment, data):
        scope = self.scope(user, app, environment)
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Administrator or analyst required')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            grant = self.validate(conn, scope, 'grants', data)
            doc = {**grant, 'id': str(uuid.uuid4()), 'version': 1, 'status': 'pending',
                   'requested_by': identity(user), 'requested_by_name': user['name'], 'created_at': now()}
            self.put(conn, scope, 'requests', doc)
            self.event(conn, scope, user, 'request.created', {'request': doc})
            return doc
    def review(self, user, app, environment, key, data):
        scope = self.scope(user, app, environment)
        if user['role'] != 'admin':
            fail(403, 'Administrator required')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            doc = self.get(conn, scope, 'requests', key)
            if doc['requested_by'] == identity(user):
                fail(403, 'You cannot review your own request')
            if doc['status'] != 'pending' or type(data.get('version')) is not int or data['version'] != doc['version']:
                fail(409, 'Request is no longer pending or has changed')
            if data.get('outcome') not in ('approved', 'rejected'):
                fail(400, 'Choose approved or rejected')
            reason = text(data, 'reason')
            if data['outcome'] == 'approved':
                grant = self.validate(conn, scope, 'grants', doc)
                if grant['expires_at'] and grant['expires_at'] <= now():
                    fail(400, 'Requested access has already expired')
                for field, collection in [('person_id', 'people'), ('role_id', 'roles'), ('resource_id', 'resources')]:
                    if not self.get(conn, scope, collection, doc[field])['enabled']:
                        fail(409, 'Requested person, role or resource is disabled')
                grant.update(id=str(uuid.uuid4()), version=1, request_id=key)
                self.put(conn, scope, 'grants', grant)
                doc['grant_id'] = grant['id']
            doc.update(status=data['outcome'], reviewed_by=user['name'], review_reason=reason, reviewed_at=now(), version=doc['version']+1)
            self.put(conn, scope, 'requests', doc)
            self.event(conn, scope, user, 'request.' + data['outcome'], {'request': doc})
            return doc
    def decision(self, conn, scope, data):
        person = self.get(conn, scope, 'people', text(data, 'person_id'))
        resource = self.get(conn, scope, 'resources', text(data, 'resource_id'))
        action = text(data, 'action')
        roles = {r['id']: r for r in self.listing(conn, scope, 'roles')}
        grants = self.listing(conn, scope, 'grants')
        rules = self.listing(conn, scope, 'rules')
        revision_data = {k: self.listing(conn, scope, k) for k in ('people', 'resources', 'roles', 'grants', 'rules')}
        revision = hashlib.sha256(encode(revision_data).encode()).hexdigest()
        matched = []
        for grant in grants:
            role = roles.get(grant['role_id'], {})
            if (grant['enabled'] and grant['person_id'] == person['id'] and grant['resource_id'] == resource['id']
                and (not grant['expires_at'] or grant['expires_at'] > now()) and role.get('enabled') and action in role['actions']):
                matched.append({'grant_id': grant['id'], 'role': role['name'], 'role_version': role['version']})
        trace, blocked = [], False
        context = {'subject': person, 'resource': resource, 'action': action}
        for rule in rules:
            if not rule['enabled'] or rule['action'] not in ('*', action) or rule['resource_type'] not in ('*', resource['resource_type']):
                continue
            value = context
            missing = False
            for segment in rule['path'].split('.'):
                if not isinstance(value, dict) or segment not in value:
                    missing = True
                    break
                value = value[segment]
            comparison = False
            if not missing and type(value) is type(rule['value']):
                comparison = {'eq': lambda: value == rule['value'], 'neq': lambda: value != rule['value'],
                              'lte': lambda: value <= rule['value'], 'gte': lambda: value >= rule['value']}[rule['op']]()
            rejects = missing or (rule['effect'] == 'deny' and comparison) or (rule['effect'] == 'require' and not comparison)
            blocked = blocked or rejects
            trace.append({'rule_id': rule['id'], 'version': rule['version'], 'name': rule['name'], 'effect': rule['effect'],
                          'path': rule['path'], 'actual': None if missing else value, 'expected': rule['value'],
                          'comparison': comparison, 'blocked': rejects, 'missing': missing})
        active = person['enabled'] and resource['enabled']
        reason = 'IDENTITY_OR_RESOURCE_DISABLED' if not active else 'NO_ROLE_GRANT' if not matched else 'ATTRIBUTE_RESTRICTION' if blocked else 'ROLE_AND_CONDITIONS_SATISFIED'
        return {'decision': 'allow' if active and matched and not blocked else 'deny', 'reason': reason,
                'revision': revision, 'person_id': person['id'], 'resource_id': resource['id'],
                'resource_version': resource['version'], 'action': action, 'roles': matched, 'trace': trace}
    def evaluate(self, user, app, environment, data, simulate=False):
        scope = self.scope(user, app, environment)
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Administrator or analyst required')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            result = self.decision(conn, scope, data)
            result['simulation'] = simulate
            result['decision_id'] = self.event(conn, scope, user, 'access.simulated' if simulate else 'access.evaluated', {'result': result})
            return result
