import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error
import socket
from pathlib import Path
from demo_data import SUBJECTS, OPERATORS, SCENARIOS

class FixtureTests(unittest.TestCase):
    def test_subjects(self):
        self.assertEqual(len(SUBJECTS), 6)
        self.assertEqual(len({u['id'] for u in SUBJECTS}), 6)
        self.assertTrue(all(u['email'].endswith('@example.com') for u in SUBJECTS))
    def test_operators(self):
        self.assertEqual({u['role'] for u in OPERATORS}, {'admin','analyst','viewer'})
        self.assertFalse(any('token' in u or 'password' in u for u in OPERATORS))
    def test_scenarios(self):
        self.assertEqual(len(SCENARIOS), 6)
        self.assertTrue(all(set(s['context']) == {'subject','resource','action','environment'} for s in SCENARIOS))

class DemoApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sock = socket.socket(); sock.bind(('127.0.0.1',0)); cls.port = sock.getsockname()[1]; sock.close()
        cls.base = 'http://127.0.0.1:' + str(cls.port)
        env = {**os.environ, 'AUTHLY_DEMO':'1', 'HOST':'127.0.0.1', 'PORT':str(cls.port), 'AUTHLY_DB':str(Path(cls.tmp.name)/'test.db'), 'AUTHLY_TOKENS':'{}'}
        cls.proc = subprocess.Popen([sys.executable,'main.py'],cwd=Path(__file__).parent,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                with urllib.request.urlopen(cls.base+'/api/health', timeout=1): break
            except OSError: time.sleep(.05)
        else:
            cls.proc.terminate(); cls.proc.wait(); cls.tmp.cleanup()
            raise RuntimeError('Demo server did not start')
    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate(); cls.proc.wait(timeout=5); cls.tmp.cleanup()
    def request(self,path,token=None,body=None):
        headers = {'Content-Type':'application/json'}
        if token: headers['Authorization']='Bearer '+token
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        with urllib.request.urlopen(req,timeout=3) as response: return json.load(response)
    def login(self,operator): return self.request('/api/demo-login',body={'id':operator})['token']
    def test_directory_requires_auth(self):
        with self.assertRaises(urllib.error.HTTPError) as error: self.request('/api/demo-data')
        self.assertEqual(error.exception.code,401)
    def test_directory_and_no_secrets(self):
        d=self.request('/api/demo-data',self.login('demo_viewer'))
        self.assertEqual(len(d['subjects']),6)
        self.assertNotIn('token',json.dumps(d['operators']))
    def test_viewer_cannot_decide(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request('/api/decide',self.login('demo_viewer'),{'context':SCENARIOS[0]['context']})
        self.assertEqual(error.exception.code,403)
    def test_seeded_scenarios(self):
        token=self.login('demo_analyst')
        for scenario,expected in zip(SCENARIOS,['allow','deny','allow','deny','deny','deny']):
            result=self.request('/api/decide',token,{'context':scenario['context']})
            self.assertEqual(result['decision'],expected,scenario['name'])
        self.assertTrue(self.request('/api/audit/verify',token)['valid'])
    def test_loopback_host_guard(self):
        req=urllib.request.Request(self.base+'/api/demo-login',data=b'{"id":"demo_admin"}',headers={'Content-Type':'application/json','Host':'attacker.example'})
        with self.assertRaises(urllib.error.HTTPError) as error: urllib.request.urlopen(req,timeout=3)
        self.assertEqual(error.exception.code,404)

if __name__ == '__main__': unittest.main()
