import unittest
from authly import odrl

def ws(rules=()):
    return {'people': [{'id': 'ana', 'name': 'Ana', 'enabled': True}],
            'resources': [{'id': 'r1', 'name': 'R1', 'resource_type': 'invoice', 'enabled': True}],
            'roles': [{'id': 'viewer', 'name': 'Lector', 'actions': ['read'], 'enabled': True}],
            'grants': [{'id': 'g1', 'person_id': 'ana', 'resource_id': 'r1', 'role_id': 'viewer', 'enabled': True,
                        'expires_at': '2030-01-01T00:00:00+00:00'}],
            'rules': list(rules)}

class CompilerTests(unittest.TestCase):
    def test_permission_per_grant_action(self):
        ttl, rmap = odrl.compile_policy(ws(), 'urn:authly:policy:x')
        self.assertIn('a odrl:Set', ttl)
        self.assertIn('odrl:conflict odrl:prohibit', ttl)
        self.assertIn('urn:authly:permission:g1.read', rmap)
        self.assertIn('odrl:leftOperand odrl:dateTime', ttl)  # caducidad

    def test_prohibition_rule(self):
        rule = {'id': 'p1', 'name': 'x', 'kind': 'prohibition', 'enabled': True, 'action': '*', 'resource_type': 'invoice',
                'left_operand': 'device', 'operator': 'eq', 'value': 'unmanaged'}
        ttl, rmap = odrl.compile_policy(ws([rule]), 'urn:authly:policy:x')
        self.assertIn('urn:authly:prohibition:p1.r1', rmap)
        self.assertIn('<urn:authly:device:unmanaged>', ttl)

    def test_resource_filter(self):
        _, rmap = odrl.compile_policy(ws(), 'urn:authly:policy:x', resource_ids={'other'})
        self.assertEqual(rmap, {})

    def test_literal_escaping(self):
        self.assertEqual(odrl.literal('a"b'), '"a\\"b"')

class InterpretTests(unittest.TestCase):
    def rep(self, *rules):
        return {'rules': [{'rule': r, 'type': t, 'activation': a} for r, t, a in rules]}

    def test_deny_by_default(self):
        self.assertEqual(odrl.interpret(self.rep(), {})['reason'], 'NO_ACTIVE_PERMISSION')

    def test_permission(self):
        self.assertEqual(odrl.interpret(self.rep(('p', 'PermissionReport', 'Active')), {})['decision'], 'allow')

    def test_prohibition_overrides(self):
        r = odrl.interpret(self.rep(('p', 'PermissionReport', 'Active'), ('x', 'ProhibitionReport', 'Active')), {})
        self.assertEqual((r['decision'], r['reason']), ('deny', 'PROHIBITION_ACTIVE'))
