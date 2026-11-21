import unittest
from server import evaluate,validate,check,MISSING

def policy(**kw):
 p=dict(id='p',name='Engineering',effect='allow',status='active',match='all',version=1,conditions=[dict(path='subject.department',op='eq',value='engineering')]);p.update(kw);return p

class EngineTests(unittest.TestCase):
 def test_default_deny(self):self.assertEqual(evaluate([],{})['decision'],'deny')
 def test_allow(self):self.assertEqual(evaluate([policy()],{'subject':{'department':'engineering'}})['decision'],'allow')
 def test_override(self):self.assertEqual(evaluate([policy(),policy(effect='deny')],{'subject':{'department':'engineering'}})['decision'],'deny')
 def test_draft(self):self.assertEqual(evaluate([policy(status='draft')],{})['trace'],[])
 def test_missing_inequality(self):self.assertFalse(check(MISSING,'neq','admin'))
 def test_exists(self):self.assertTrue(check(MISSING,'exists',False))
 def test_boolean_not_number(self):self.assertFalse(check(True,'eq',1));self.assertFalse(check(True,'gt',0))
 def test_membership(self):self.assertTrue(check('read','in',['read','list']))
 def test_numeric(self):self.assertTrue(check(9,'lt',10))
 def test_validation(self):validate(policy())
 def test_empty_rejected(self):
  with self.assertRaises(ValueError):validate(policy(conditions=[]))
 def test_missing_trace(self):self.assertTrue(evaluate([policy()],{})['trace'][0]['conditions'][0]['missing'])

if __name__=='__main__':unittest.main()
