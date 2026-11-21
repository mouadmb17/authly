"""Run: python -m unittest -v test_controlplane"""
import os
import tempfile
import unittest
from controlplane import Store, Problem

class ControlPlaneTests(unittest.TestCase):
    def setUp(self):
        handle, self.path = tempfile.mkstemp()
        os.close(handle)
        self.store = Store(self.path)
        self.store.init()
        self.admin = {'tenant':'one','id':'a','name':'Admin','role':'admin'}
        self.analyst = {'tenant':'one','id':'b','name':'Analyst','role':'analyst'}
        self.viewer = {'tenant':'one','id':'c','name':'Viewer','role':'viewer'}
        self.person = self.save('people', {'name':'Sara','email':'sara@example.com','department':'finance'})
        self.resource = self.save('resources', {'name':'Invoice','resource_type':'invoice','department':'finance','amount_minor':840000,'currency':'EUR'})
        self.role = self.save('roles', {'name':'Approver','actions':['read','approve']})
        self.grant = {'person_id':self.person['id'],'resource_id':self.resource['id'],'role_id':self.role['id'],'reason':'Assigned duties'}
        self.query = {'person_id':self.person['id'],'resource_id':self.resource['id'],'action':'approve'}
    def tearDown(self):
        os.unlink(self.path)
    def save(self, kind, data, key=None):
        return self.store.save(self.admin,'finance','production',kind,data,key)
    def evaluate(self, data=None):
        return self.store.evaluate(self.analyst,'finance','production',data or self.query,simulate=True)
    def error(self, status, fn):
        with self.assertRaises(Problem) as caught:
            fn()
        self.assertEqual(status,caught.exception.status)
    def test_default_deny(self):
        self.assertEqual('deny', self.evaluate()['decision'])
    def test_role_grants_access(self):
        self.save('grants',self.grant)
        self.assertEqual('allow', self.evaluate()['decision'])
    def test_abac_restricts_and_cannot_grant(self):
        self.save('rules',{'name':'Amount limit','path':'resource.amount_minor','op':'lte','value':1000000,'effect':'require','action':'approve','resource_type':'invoice'})
        self.assertEqual('deny',self.evaluate()['decision'])
        self.save('grants',self.grant)
        self.assertEqual('allow',self.evaluate()['decision'])
        self.save('resources',{**self.resource,'amount_minor':1500000},self.resource['id'])
        self.assertEqual('deny',self.evaluate()['decision'])
    def test_explicit_deny(self):
        self.save('grants',self.grant)
        self.save('rules',{'name':'Restricted','path':'resource.classification','op':'eq','value':'internal','effect':'deny'})
        self.assertEqual('deny',self.evaluate()['decision'])
    def test_expired_grant(self):
        self.save('grants',{**self.grant,'expires_at':'2020-01-01T00:00:00Z'})
        self.assertEqual('deny',self.evaluate()['decision'])
    def test_disabled_person(self):
        self.save('grants',self.grant)
        self.save('people',{**self.person,'enabled':False},self.person['id'])
        self.assertEqual('deny',self.evaluate()['decision'])
    def test_cross_tenant(self):
        other={**self.admin,'tenant':'two'}
        self.error(404,lambda:self.store.evaluate(other,'finance','production',self.query))
        self.assertFalse(self.store.snapshot(other,'finance','production')['people'])
    def test_cross_environment_and_app(self):
        self.error(404,lambda:self.store.evaluate(self.admin,'finance','staging',self.query))
        self.error(404,lambda:self.store.evaluate(self.admin,'other','production',self.query))
    def test_server_permissions(self):
        self.error(403,lambda:self.store.save(self.analyst,'finance','production','roles',{'name':'Bad','actions':['approve']}))
        self.error(403,lambda:self.store.evaluate(self.viewer,'finance','production',self.query))
    def test_conflict(self):
        self.error(409,lambda:self.save('people',{**self.person,'version':0},self.person['id']))
    def test_approval_and_no_replay(self):
        req=self.store.request(self.analyst,'finance','production',self.grant)
        self.error(403,lambda:self.store.review(self.analyst,'finance','production',req['id'],{'version':1,'outcome':'approved','reason':'OK'}))
        self.store.review(self.admin,'finance','production',req['id'],{'version':1,'outcome':'approved','reason':'Verified'})
        self.assertEqual('allow',self.evaluate()['decision'])
        self.error(409,lambda:self.store.review(self.admin,'finance','production',req['id'],{'version':1,'outcome':'approved','reason':'Again'}))
    def test_no_self_approval(self):
        req=self.store.request(self.admin,'finance','production',self.grant)
        self.error(403,lambda:self.store.review(self.admin,'finance','production',req['id'],{'version':1,'outcome':'approved','reason':'Self'}))
    def test_atomic_audit(self):
        with self.store.connect() as conn:
            before=conn.execute('SELECT count(*) FROM cp_events').fetchone()[0]
        self.error(404,lambda:self.save('grants',{**self.grant,'person_id':'missing'}))
        with self.store.connect() as conn:
            self.assertEqual(before,conn.execute('SELECT count(*) FROM cp_events').fetchone()[0])
    def test_simulation_and_revision(self):
        before=self.evaluate()
        self.save('grants',self.grant)
        after=self.evaluate()
        self.assertNotEqual(before['revision'],after['revision'])
        self.assertTrue(after['simulation'])
        self.assertEqual('access.simulated',self.store.snapshot(self.admin,'finance','production')['activity'][0]['kind'])
    def test_types_and_timestamp(self):
        self.error(400,lambda:self.save('resources',{**self.resource,'amount_minor':True}))
        self.error(400,lambda:self.save('grants',{**self.grant,'expires_at':'2030-01-01T00:00'}))
        self.error(400,lambda:self.save('rules',{'name':'Bad','path':'resource.amount_minor','op':'lte','effect':'require','value':'100'}))
    def test_migration_preserves_existing_tables(self):
        with self.store.connect() as conn:
            conn.execute('CREATE TABLE legacy_records(value TEXT)')
            conn.execute("INSERT INTO legacy_records VALUES('preserve')")
        self.store.init()
        with self.store.connect() as conn:
            self.assertEqual('preserve',conn.execute('SELECT value FROM legacy_records').fetchone()[0])

if __name__ == '__main__':
    unittest.main()
