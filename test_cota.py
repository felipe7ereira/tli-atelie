import datetime as dt, tempfile, shutil, unittest, os
from pathlib import Path
from unittest.mock import patch
import atualizar as a
from test_atualizar import fixture,TODAY
class Cota(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name);(self.p/'site').mkdir();shutil.copy(a.ROOT/'catalogo.json',self.p);(self.p/'dados.json').write_text('{"updated":null,"attempt":null,"groups":{}}');self.calls=0
 def fetch(self,t,s,e):
  self.calls+=1;return fixture(t,s,e)
 def snap(self):return a.read(self.p/'dados.json')
 def test_month(self):
  for i in range(31):
   day=TODAY+dt.timedelta(days=i);self.assertEqual(a.run(self.p,self.fetch,day),'ok');self.assertEqual(self.snap()['quota']['attempted'],6);a.run(self.p,self.fetch,day)
  self.assertEqual(self.calls,186)
 def test_reservation_survives_restart(self):
  self.assertTrue(a.reserve(self.p,TODAY,'run-1'));self.assertFalse(a.reserve(self.p,TODAY,'run-2'));a.run(self.p,self.fetch,TODAY,token='run-2');self.assertEqual(self.calls,0);self.assertEqual(a.run(self.p,self.fetch,TODAY,token='run-1'),'ok');a.run(self.p,self.fetch,TODAY,token='run-1');self.assertEqual(self.calls,6)
 def test_failure_consumes_day(self):
  def fail(*args):self.calls+=1;raise TimeoutError()
  a.run(self.p,fail,TODAY);self.assertEqual(self.snap()['quota']['attempted'],1);a.run(self.p,self.fetch,TODAY);self.assertEqual(self.calls,1)
 def test_budget_hard_limit(self):
  def excessive(cat,fetch,start,end):
   for i in range(7):fetch(['a','b'],start,end)
  with patch.object(a,'rank',excessive):self.assertEqual(a.run(self.p,self.fetch,TODAY),'sem_dados')
  self.assertEqual(self.calls,6)
 def test_account(self):
  valid=dict(account_status='Active',plan_monthly_price=0,searches_per_month=250,plan_searches_left=6)
  self.assertTrue(a.check_account(valid))
  for change in ({'plan_searches_left':5},{'plan_monthly_price':1},{'account_status':'Inactive'},{'plan_searches_left':True},{'plan_searches_left':251},{'searches_per_month':1000}):
   with self.assertRaises(ValueError):a.check_account(dict(valid,**change))
 def test_low_balance_no_searches(self):
  a.run(self.p,self.fetch,TODAY,account_fetch=lambda key:{'plan_searches_left':5});self.assertEqual(self.calls,0);self.assertEqual(self.snap()['quota']['attempted'],0)
 def test_key_without_reservation(self):
  with patch.dict(os.environ,{'SERPAPI_KEY':'test-only'}),patch.object(a,'query') as query:
   a.run(self.p,today=TODAY);query.assert_not_called()
 def test_workflow_order(self):
  s=(a.ROOT/'.github/workflows/diario.yml').read_text();self.assertLess(s.index('git push'),s.index('python atualizar.py --reserva "$'));self.assertLess(s.rindex('git push'),s.index('python validar_publicacao.py'));self.assertIn('cancel-in-progress: false',s)
 def test_older_date(self):
  a.reserve(self.p,TODAY,'run-1');self.assertFalse(a.reserve(self.p,TODAY-dt.timedelta(days=1),'run-2'))
if __name__=='__main__':unittest.main()
