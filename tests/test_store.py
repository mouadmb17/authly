import os, sqlite3, tempfile, unittest
from authly.store import Store, Problem, missing_context
from authly.engine import EngineUnavailable

ADMIN = {'name': 'Lucía Vega', 'role': 'admin'}
ANALYST = {'name': 'Diego Torres', 'role': 'analyst'}
VIEWER = {'name': 'Nora Campos', 'role': 'viewer'}

class DownEngine:
    def evaluate(self, *a):
        raise EngineUnavailable('Motor ODRL no disponible')
    def health(self):
        raise EngineUnavailable('Motor ODRL no disponible')

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.dir.name, 't.db'), engine=DownEngine())
        self.store.init()
    def tearDown(self):
        self.dir.cleanup()

    def code(self, fn, *a):
        with self.assertRaises(Problem) as ctx:
            fn(*a)
        return ctx.exception.status

    def test_seed(self):
        snap = self.store.snapshot(VIEWER, 'production')
        self.assertEqual(len(snap['tests']), 20)

    def test_only_admin_edits(self):
        self.assertEqual(self.code(self.store.save, ANALYST, 'production', 'people', {'name': 'X'}), 403)

    def test_version_conflict(self):
        p = self.store.snapshot(ADMIN, 'production')['people'][0]
        self.assertEqual(self.code(self.store.save, ADMIN, 'production', 'people', {**p, 'version': p['version'] - 1}, p['id']), 409)

    def test_no_self_approval(self):
        req = {'version': 1, 'outcome': 'approved'}
        self.assertEqual(self.code(self.store.review, {'name': 'Diego Torres', 'role': 'admin'}, 'production', 'req-omar-db', req), 403)

    def test_viewer_cannot_evaluate(self):
        self.assertEqual(self.code(self.store.evaluate, VIEWER, 'production', {}), 403)

    def test_engine_down_gives_503_and_no_decision(self):
        data = {'person_id': 'sara', 'resource_id': 'inv-3100', 'action': 'read', 'context': {}}
        self.assertEqual(self.code(self.store.evaluate, ANALYST, 'production', data), 503)
        kinds = [e['kind'] for e in self.store.snapshot(ADMIN, 'production')['activity']]
        self.assertIn('access.engine_error', kinds)
        self.assertNotIn('access.evaluated', kinds)

    def test_missing_context_denies_without_engine(self):
        data = {'person_id': 'alex', 'resource_id': 'prod-db', 'action': 'read', 'context': {'spatial': 'eu'}}
        result = self.store.evaluate(ANALYST, 'production', data)
        self.assertEqual((result['decision'], result['reason']), ('deny', 'MISSING_CONTEXT'))
        self.assertEqual(result['missing_context'], ['device'])
        kinds = [e['kind'] for e in self.store.snapshot(ADMIN, 'production')['activity']]
        self.assertIn('access.evaluated', kinds)

    def test_complete_context_still_reaches_engine(self):
        data = {'person_id': 'alex', 'resource_id': 'prod-db', 'action': 'read', 'context': {'spatial': 'eu', 'device': 'managed'}}
        self.assertEqual(self.code(self.store.evaluate, ANALYST, 'production', data), 503)

    def test_missing_context_helper(self):
        with self.store.connect() as conn:
            ws = self.store.workspace(conn, ('northwind', 'production'))
        resources = {r['id']: r for r in ws['resources']}
        self.assertEqual(missing_context(ws, resources['inv-3100'], 'approve', {}), [])
        self.assertEqual(missing_context(ws, resources['payroll-2026'], 'read', {}), ['purpose'])
        self.assertEqual(missing_context(ws, resources['crm'], 'read', {'spatial': 'eu'}), [])
        self.assertEqual(missing_context(ws, resources['handbook'], 'read', {}), [])
        no_amount = {**resources['inv-3100'], 'amount': None}
        self.assertEqual(missing_context(ws, no_amount, 'approve', {}), ['payAmount'])

    def test_self_approval_compares_ids_when_available(self):
        req = self.store.request({'id': 'diego', 'name': 'Diego Torres', 'role': 'analyst'}, 'production',
                                 {'person_id': 'omar', 'role_id': 'employee', 'resource_id': 'handbook', 'reason': 'Prueba'})
        body = {'version': 1, 'outcome': 'approved', 'comment': 'ok'}
        same_id = {'id': 'diego', 'name': 'Otro nombre', 'role': 'admin'}
        self.assertEqual(self.code(self.store.review, same_id, 'production', req['id'], body), 403)
        other_id = {'id': 'lucia', 'name': 'Diego Torres', 'role': 'admin'}
        self.assertEqual(self.store.review(other_id, 'production', req['id'], body)['status'], 'approved')

    def test_delete_blocked_by_pending_request(self):
        person = self.store.save(ADMIN, 'production', 'people', {'name': 'Zed', 'email': 'zed@example.com', 'department': 'Ventas'})
        self.store.request(ANALYST, 'production', {'person_id': person['id'], 'role_id': 'employee', 'resource_id': 'handbook', 'reason': 'Prueba'})
        self.assertEqual(self.code(self.store.remove, ADMIN, 'production', 'people', person['id']), 409)

    def test_connection_closes_on_exit(self):
        with self.store.connect() as conn:
            conn.execute('SELECT 1')
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute('SELECT 1')
