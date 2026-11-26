import os, tempfile, unittest
from authly.store import Store, Problem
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
