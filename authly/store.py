"""SQLite persistence, validation, workflows and ODRL evaluation orchestration."""
import hashlib
import json
import re
import sqlite3
import time
import uuid
from datetime import datetime, timezone

from . import odrl
from .engine import EngineClient, EngineError, EngineUnavailable

KINDS = ('people', 'resources', 'roles', 'grants', 'rules', 'requests', 'tests')
EDITABLE = {'people', 'resources', 'roles', 'grants', 'rules', 'tests'}
ENVIRONMENTS = ('production', 'staging')
DECISIONS = ('allow', 'deny')
SLUG = re.compile(r'^[a-z0-9][a-z0-9-]{0,59}$')
CONTEXT_OPERANDS = ('purpose', 'spatial', 'device', 'payAmount')


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def fail(status, message):
    raise Problem(status, message)


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def text(data, key, default=None, limit=160):
    value = data.get(key, default)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        fail(400, f'Campo no válido: {key}')
    return value.strip()


def slug(data, key, allow_any=False):
    value = data.get(key, '*' if allow_any else None)
    if allow_any and value == '*':
        return value
    if not isinstance(value, str) or not SLUG.match(value):
        fail(400, f'{key}: usa minúsculas, números y guiones')
    return value


def timestamp(value, field):
    if value in (None, ''):
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        fail(400, f'{field}: fecha no válida')
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def missing_context(ws, resource, action, context):
    """Context operands required by enabled rules that apply to this access but are absent.

    The ODRL engine treats an absent value as an unsatisfied constraint. For a prohibition
    that would leave it inactive and could let the access through, so AUTHLY denies first.
    """
    present = {key for key in ('purpose', 'spatial', 'device') if context.get(key)}
    if resource.get('amount') is not None:
        present.add('payAmount')
    missing = set()
    for rule in ws['rules']:
        operand = rule['left_operand']
        if rule['enabled'] and operand in CONTEXT_OPERANDS and operand not in present and odrl.applies(rule, action, resource):
            missing.add(operand)
    return sorted(missing)


def same_requester(doc, user):
    """True when the reviewer is the person who filed the request (by id when both have one)."""
    if doc.get('requested_by_id') and user.get('id'):
        return doc['requested_by_id'] == user['id']
    return doc['requested_by'] == user['name']


class _Connection(sqlite3.Connection):
    """`with conn:` in sqlite3 only commits or rolls back. This also closes the connection,
    so the database file is released (an open handle blocks deleting it on Windows)."""

    def __exit__(self, *exc):
        try:
            return super().__exit__(*exc)
        finally:
            self.close()


class Store:
    def __init__(self, path, engine=None, tenant='northwind'):
        self.path, self.tenant = str(path), tenant
        self.engine = engine or EngineClient()

    # ---------- storage ----------
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15, factory=_Connection)
        conn.row_factory = sqlite3.Row
        return conn

    def init(self, seed=True):
        with self.connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS objects(
              tenant TEXT NOT NULL, environment TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL,
              version INTEGER NOT NULL, document TEXT NOT NULL, PRIMARY KEY(tenant, environment, kind, id));
            CREATE TABLE IF NOT EXISTS events(
              seq INTEGER PRIMARY KEY, tenant TEXT NOT NULL, environment TEXT NOT NULL,
              at TEXT NOT NULL, kind TEXT NOT NULL, document TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS events_scope ON events(tenant, environment, seq);
            CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'append only'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'append only'); END;
            """)
        if seed:
            from .seed import seed_workspace
            seed_workspace(self)

    def scope(self, user, environment):
        if user.get('role') not in ('admin', 'analyst', 'viewer'):
            fail(403, 'Rol no soportado')
        if environment not in ENVIRONMENTS:
            fail(400, 'Entorno no válido')
        return (self.tenant, environment)

    def listing(self, conn, scope, kind):
        return [json.loads(r[0]) for r in conn.execute(
            'SELECT document FROM objects WHERE tenant=? AND environment=? AND kind=? ORDER BY id', (*scope, kind))]

    def get(self, conn, scope, kind, key):
        row = conn.execute('SELECT document FROM objects WHERE tenant=? AND environment=? AND kind=? AND id=?',
                           (*scope, kind, key)).fetchone()
        if not row:
            fail(404, f'No existe el registro {key}')
        return json.loads(row[0])

    def put(self, conn, scope, kind, doc):
        conn.execute('INSERT OR REPLACE INTO objects VALUES(?,?,?,?,?,?)', (*scope, kind, doc['id'], doc['version'], encode(doc)))

    def event(self, conn, scope, user, kind, data, outcome='ok'):
        doc = {'id': uuid.uuid4().hex, 'at': now().isoformat(), 'actor': user['name'], 'actor_role': user['role'],
               'kind': kind, 'outcome': outcome, 'data': data}
        conn.execute('INSERT INTO events(tenant, environment, at, kind, document) VALUES(?,?,?,?,?)',
                     (*scope, doc['at'], kind, encode(doc)))
        return doc['id']

    def workspace(self, conn, scope):
        return {k: self.listing(conn, scope, k) for k in KINDS}

    def snapshot(self, user, environment):
        scope = self.scope(user, environment)
        with self.connect() as conn:
            data = self.workspace(conn, scope)
            data['activity'] = [json.loads(r[0]) for r in conn.execute(
                'SELECT document FROM events WHERE tenant=? AND environment=? ORDER BY seq DESC LIMIT 300', scope)]
        data['environment'] = environment
        data['vocabulary'] = {'actions': odrl.ACTIONS, 'profile_actions': sorted(odrl.PROFILE_ACTIONS),
                              'left_operands': odrl.LEFT_OPERANDS, 'operators': sorted(odrl.OPERATORS)}
        return data

    # ---------- validation ----------
    def validate(self, conn, scope, kind, data):
        enabled = data.get('enabled', True)
        if type(enabled) is not bool:
            fail(400, 'enabled debe ser verdadero o falso')
        out = {'enabled': enabled}
        if kind in ('people', 'resources', 'roles', 'rules', 'tests'):
            out['name'] = text(data, 'name')
        if kind == 'people':
            email = text(data, 'email')
            if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
                fail(400, 'Correo no válido')
            out.update(email=email.lower(), department=text(data, 'department'), title=text(data, 'title', 'Empleado'))
        elif kind == 'resources':
            classification = data.get('classification', 'internal')
            if classification not in ('public', 'internal', 'confidential', 'restricted'):
                fail(400, 'Clasificación no válida')
            amount = data.get('amount')
            if amount in ('', None):
                amount = None
            elif type(amount) not in (int, float) or not 0 <= amount <= 10**12:
                fail(400, 'El importe debe ser un número positivo')
            out.update(resource_type=slug(data, 'resource_type'), department=text(data, 'department'),
                       classification=classification, amount=amount, currency=text(data, 'currency', 'EUR', 3),
                       owner=text(data, 'owner', 'Sin responsable'))
        elif kind == 'roles':
            actions = data.get('actions')
            if not isinstance(actions, list) or not actions or any(a not in odrl.ACTIONS for a in actions):
                fail(400, 'Selecciona acciones del vocabulario ODRL')
            out.update(actions=sorted(set(actions)), description=str(data.get('description') or '')[:300])
        elif kind == 'grants':
            for field, collection in (('person_id', 'people'), ('role_id', 'roles'), ('resource_id', 'resources')):
                out[field] = text(data, field)
                self.get(conn, scope, collection, out[field])
            out.update(reason=text(data, 'reason', limit=300), expires_at=timestamp(data.get('expires_at'), 'Caducidad'))
        elif kind == 'rules':
            if data.get('kind') not in ('constraint', 'prohibition'):
                fail(400, 'Tipo de regla: restricción o prohibición')
            operand, operator, value = data.get('left_operand'), data.get('operator'), data.get('value')
            if operand not in odrl.LEFT_OPERANDS or operator not in odrl.OPERATORS:
                fail(400, 'Operando u operador no soportado por el motor ODRL')
            kind_of = odrl.LEFT_OPERANDS[operand]
            if operator in ('isAnyOf', 'isNoneOf'):
                if kind_of != 'iri' or not isinstance(value, list) or not value:
                    fail(400, 'isAnyOf / isNoneOf requieren una lista de valores')
                value = [slug({'v': v}, 'v') for v in value]
            elif kind_of == 'iri':
                if operator in odrl.ORDERED:
                    fail(400, 'Este operando no admite comparaciones de orden')
                value = slug({'v': value}, 'v')
            elif kind_of == 'number':
                if type(value) not in (int, float):
                    fail(400, 'El valor debe ser numérico')
            else:
                value = timestamp(value, 'Fecha') or fail(400, 'Fecha obligatoria')
            action = data.get('action', '*')
            if action != '*' and action not in odrl.ACTIONS:
                fail(400, 'Acción no válida')
            out.update(kind=data['kind'], left_operand=operand, operator=operator, value=value, action=action,
                       resource_type=slug(data, 'resource_type', allow_any=True), description=str(data.get('description') or '')[:300])
        elif kind == 'tests':
            out.update(self.access_input(conn, scope, data))
            if data.get('expected') not in DECISIONS:
                fail(400, 'Resultado esperado: allow o deny')
            out.update(expected=data['expected'], description=str(data.get('description') or '')[:300])
        return out

    def access_input(self, conn, scope, data):
        person = self.get(conn, scope, 'people', text(data, 'person_id'))
        resource = self.get(conn, scope, 'resources', text(data, 'resource_id'))
        action = data.get('action')
        if action not in odrl.ACTIONS:
            fail(400, 'Acción no válida')
        raw = data.get('context') or {}
        if not isinstance(raw, dict):
            fail(400, 'Contexto no válido')
        context = {}
        for key in ('purpose', 'spatial', 'device'):
            if raw.get(key):
                context[key] = slug(raw, key)
        if raw.get('at'):
            context['at'] = timestamp(raw['at'], 'Fecha de evaluación')
        return {'person_id': person['id'], 'resource_id': resource['id'], 'action': action, 'context': context}

    # ---------- CRUD ----------
    def save(self, user, environment, kind, data, key=None):
        scope = self.scope(user, environment)
        if kind not in EDITABLE:
            fail(404, 'Colección desconocida')
        if user['role'] != 'admin':
            fail(403, 'Solo un administrador puede modificar datos')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            old = self.get(conn, scope, kind, key) if key else None
            if old and data.get('version') != old['version']:
                fail(409, 'Otro usuario ha modificado este registro. Recarga antes de guardar.')
            doc = self.validate(conn, scope, kind, data)
            if old and kind == 'tests' and 'last_run' in old:
                doc['last_run'] = old['last_run']
            doc.update(id=key or uuid.uuid4().hex[:12], version=old['version'] + 1 if old else 1,
                       updated_at=now().isoformat(), updated_by=user['name'])
            self.put(conn, scope, kind, doc)
            self.event(conn, scope, user, f'{kind}.{"updated" if old else "created"}', {'id': doc['id'], 'before': old, 'after': doc})
            return doc

    def remove(self, user, environment, kind, key):
        scope = self.scope(user, environment)
        if kind not in EDITABLE or user['role'] != 'admin':
            fail(403, 'Solo un administrador puede eliminar datos')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            old = self.get(conn, scope, kind, key)
            if kind in ('people', 'resources', 'roles'):
                field = {'people': 'person_id', 'resources': 'resource_id', 'roles': 'role_id'}[kind]
                if any(g[field] == key for g in self.listing(conn, scope, 'grants')):
                    fail(409, 'Tiene asignaciones. Retíralas o desactiva el registro.')
                if any(r[field] == key and r['status'] == 'pending' for r in self.listing(conn, scope, 'requests')):
                    fail(409, 'Tiene solicitudes pendientes. Resuélvelas antes de eliminarlo.')
            conn.execute('DELETE FROM objects WHERE tenant=? AND environment=? AND kind=? AND id=?', (*scope, kind, key))
            self.event(conn, scope, user, f'{kind}.deleted', {'id': key, 'before': old})
            return {'deleted': key}

    # ---------- requests ----------
    def request(self, user, environment, data):
        scope = self.scope(user, environment)
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Tu rol no permite solicitar accesos')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            grant = self.validate(conn, scope, 'grants', data)
            doc = {**grant, 'id': uuid.uuid4().hex[:12], 'version': 1, 'status': 'pending',
                   'requested_by': user['name'], 'requested_by_id': user.get('id'), 'created_at': now().isoformat()}
            self.put(conn, scope, 'requests', doc)
            self.event(conn, scope, user, 'request.created', {'request': doc})
            return doc

    def review(self, user, environment, key, data):
        scope = self.scope(user, environment)
        if user['role'] != 'admin':
            fail(403, 'Solo un administrador puede revisar solicitudes')
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            doc = self.get(conn, scope, 'requests', key)
            if same_requester(doc, user):
                fail(403, 'No puedes aprobar tu propia solicitud')
            if doc['status'] != 'pending' or data.get('version') != doc['version']:
                fail(409, 'La solicitud ya no está pendiente')
            if data.get('outcome') not in ('approved', 'rejected'):
                fail(400, 'Elige aprobar o rechazar')
            comment = text(data, 'comment', limit=300)
            if data['outcome'] == 'approved':
                grant = self.validate(conn, scope, 'grants', doc)
                if grant['expires_at'] and grant['expires_at'] <= now().isoformat():
                    fail(400, 'El acceso solicitado ya ha caducado')
                grant.update(id=uuid.uuid4().hex[:12], version=1, request_id=key, updated_at=now().isoformat(), updated_by=user['name'])
                self.put(conn, scope, 'grants', grant)
                doc['grant_id'] = grant['id']
            doc.update(status=data['outcome'], reviewed_by=user['name'], comment=comment, reviewed_at=now().isoformat(), version=doc['version'] + 1)
            self.put(conn, scope, 'requests', doc)
            self.event(conn, scope, user, f'request.{data["outcome"]}', {'request': doc})
            return doc

    # ---------- ODRL ----------
    def policy_iri(self, environment):
        return odrl.iri('policy', f'{self.tenant}.{environment}')

    def export(self, user, environment):
        scope = self.scope(user, environment)
        with self.connect() as conn:
            ws = self.workspace(conn, scope)
        turtle, rule_map = odrl.compile_policy(ws, self.policy_iri(environment))
        return {'policy_turtle': turtle, 'rules': len(rule_map),
                'sha256': hashlib.sha256(turtle.encode()).hexdigest()}

    def _decide(self, ws, environment, access):
        people = {p['id']: p for p in ws['people']}
        resources = {r['id']: r for r in ws['resources']}
        person, resource = people[access['person_id']], resources[access['resource_id']]
        at = datetime.fromisoformat(access['context']['at']) if access['context'].get('at') else now()
        missing = missing_context(ws, resource, access['action'], access['context'])
        if missing:
            return {'decision': 'deny', 'reason': 'MISSING_CONTEXT', 'rules': [], 'active_permissions': [],
                    'active_prohibitions': [], 'missing_context': missing,
                    'interpretation': 'Comprobación previa de AUTHLY: falta un dato de contexto que exigen las reglas aplicables ('
                                      + ', '.join(missing) + '). No se consulta al motor ODRL y se deniega.',
                    'person': person['name'], 'person_id': person['id'], 'resource': resource['name'],
                    'resource_id': resource['id'], 'action': access['action'], 'context': access['context'],
                    'evaluated_at': at.isoformat(),
                    'engine': {'name': None, 'version': None, 'duration_ms': 0, 'roundtrip_ms': 0},
                    'odrl': {'policy': '', 'request': '', 'state_of_the_world': '', 'report': ''},
                    'policy_sha256': None}
        policy, rule_map = odrl.compile_policy(ws, self.policy_iri(environment), resource_ids={resource['id']}, at=at)
        request_id = uuid.uuid4().hex[:12]
        request = odrl.build_request(request_id, person, resource, access['action'], access['context'])
        state = odrl.build_state(at)
        started = time.perf_counter()
        try:
            response = self.engine.evaluate(policy, request, state)
        except EngineUnavailable as error:
            fail(503, str(error))
        except EngineError as error:
            fail(502, 'El motor ODRL rechazó la evaluación: ' + str(error))
        result = odrl.interpret(response['report'], rule_map)
        result.update(person=person['name'], person_id=person['id'], resource=resource['name'], resource_id=resource['id'],
                      action=access['action'], context=access['context'], evaluated_at=at.isoformat(),
                      engine={'name': response.get('engine'), 'version': response.get('version'),
                              'duration_ms': round(response.get('duration_ms', 0), 1),
                              'roundtrip_ms': round((time.perf_counter() - started) * 1000, 1)},
                      odrl={'policy': policy, 'request': request, 'state_of_the_world': state,
                            'report': response.get('report_turtle')},
                      policy_sha256=hashlib.sha256(policy.encode()).hexdigest())
        return result

    def evaluate(self, user, environment, data):
        scope = self.scope(user, environment)
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Tu rol no permite ejecutar evaluaciones')
        with self.connect() as conn:
            access = self.access_input(conn, scope, data)
            ws = self.workspace(conn, scope)
        try:
            result = self._decide(ws, environment, access)
        except Problem as error:
            with self.connect() as conn:
                self.event(conn, scope, user, 'access.engine_error', {'input': access, 'error': error.message}, outcome='error')
            raise
        with self.connect() as conn:
            summary = {k: result[k] for k in ('decision', 'reason', 'person', 'resource', 'action', 'context',
                                               'active_permissions', 'active_prohibitions', 'engine', 'policy_sha256')}
            result['decision_id'] = self.event(conn, scope, user, 'access.evaluated', summary, outcome=result['decision'])
        return result

    def run_tests(self, user, environment, ids=None):
        scope = self.scope(user, environment)
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Tu rol no permite ejecutar pruebas')
        with self.connect() as conn:
            ws = self.workspace(conn, scope)
        tests = [t for t in ws['tests'] if t['enabled'] and (ids is None or t['id'] in ids)]
        if not tests:
            fail(404, 'No hay pruebas que ejecutar')
        results, run_id = [], uuid.uuid4().hex[:12]
        for test in tests:
            try:
                r = self._decide(ws, environment, test)
                actual, error = r['decision'], None
                detail = {'reason': r['reason'], 'active_permissions': r['active_permissions'],
                          'active_prohibitions': r['active_prohibitions'], 'duration_ms': r['engine']['duration_ms']}
            except Problem as problem:
                if problem.status == 503:
                    with self.connect() as conn:
                        self.event(conn, scope, user, 'tests.engine_error', {'run_id': run_id, 'error': problem.message}, outcome='error')
                    raise
                actual, error, detail = None, problem.message, {}
            last = {'run_id': run_id, 'at': now().isoformat(), 'actual': actual, 'passed': actual == test['expected'],
                    'error': error, **detail}
            results.append({'id': test['id'], 'name': test['name'], 'expected': test['expected'], **last})
        with self.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            for res in results:
                doc = self.get(conn, scope, 'tests', res['id'])
                doc['last_run'] = {k: res[k] for k in res if k not in ('id', 'name', 'expected')}
                self.put(conn, scope, 'tests', doc)
            passed = sum(r['passed'] for r in results)
            summary = {'run_id': run_id, 'total': len(results), 'passed': passed, 'failed': len(results) - passed,
                       'results': [{k: r[k] for k in ('id', 'name', 'expected', 'actual', 'passed')} for r in results]}
            self.event(conn, scope, user, 'tests.run', summary, outcome='passed' if passed == len(results) else 'failed')
        return summary

    def lab(self, user, data):
        if user['role'] not in ('admin', 'analyst'):
            fail(403, 'Tu rol no permite usar el laboratorio')
        try:
            response = self.engine.evaluate(text(data, 'policy', limit=200000), text(data, 'request', limit=50000),
                                            text(data, 'state_of_the_world', limit=50000))
        except EngineUnavailable as error:
            fail(503, str(error))
        except EngineError as error:
            fail(400, str(error))
        result = odrl.interpret(response['report'], {})
        result.update(engine={'name': response.get('engine'), 'version': response.get('version'),
                              'duration_ms': round(response.get('duration_ms', 0), 1)}, report_turtle=response.get('report_turtle'))
        return result
