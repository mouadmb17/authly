"""Ejecuta las 20 pruebas contra el motor ODRL real. Se omite si el motor no está arrancado."""
import os, tempfile, unittest
from authly.engine import EngineClient
from authly.store import Store

def engine_up():
    try:
        EngineClient().health(); return True
    except Exception:
        return False

@unittest.skipUnless(engine_up(), 'Motor ODRL no disponible (cd odrl-engine && npm start)')
class EngineIntegration(unittest.TestCase):
    def test_seed_suite(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(os.path.join(d, 't.db')); store.init()
            r = store.run_tests({'name': 'CI', 'role': 'admin'}, 'production')
            failed = [x for x in r['results'] if not x['passed']]
            self.assertEqual(r['passed'], r['total'], failed)
