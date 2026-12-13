import unittest, tempfile, datetime as dt, shutil, json, os
from pathlib import Path
from unittest.mock import patch
import atualizar as a
CAT=a.read(a.ROOT/'catalogo.json'); TODAY=dt.date(2026,12,13)
def fixture(terms,start,end,anchor=40):
 return {'search_metadata':{'status':'Success'},'interest_over_time':{'timeline_data':[{'timestamp':str(int(dt.datetime.combine(start+dt.timedelta(days=i),dt.time(),dt.timezone.utc).timestamp())),'values':[{'query':t,'extracted_value':anchor if j==0 else 10+j} for j,t in enumerate(terms)]} for i in range(30)]}}
class Tests(unittest.TestCase):
 def test_catalog(self):
  self.assertEqual(len(CAT),24);self.assertEqual(len({x['id'] for x in CAT}),24);self.assertTrue(all(x['url'].startswith('https://') for x in CAT))
 def test_groups(self):
  calls=[]
  def fetch(t,s,e):calls.append(t);return fixture(t,s,e)
  r=a.rank(CAT,fetch,TODAY-dt.timedelta(days=31),TODAY-dt.timedelta(days=2));self.assertEqual(len(calls),6);self.assertTrue(all(len(t)==5 for t in calls));self.assertEqual([len(r[g]) for g in a.GROUPS],[10,10]);self.assertTrue(all(all(x['id'] in {c['id'] for c in CAT if c['group']==g} for x in r[g]) for g in a.GROUPS))
 def test_scale(self):
  t=['ref','x'];s=TODAY-dt.timedelta(days=31);e=TODAY-dt.timedelta(days=2);x=fixture(t,s,e);y=fixture(t,s,e)
  for p in y['interest_over_time']['timeline_data']:
   for v in p['values']:v['extracted_value']*=2
  self.assertEqual(a.scores(x,t),a.scores(y,t))
 def test_low_anchor(self):
  t=['ref','x'];x=fixture(t,TODAY,TODAY,anchor=0)
  with self.assertRaises(ValueError):a.scores(x,t)
 def test_missing(self):
  t=['ref','x'];x=fixture(t,TODAY,TODAY);x['interest_over_time']['timeline_data'][0]['values'].pop()
  with self.assertRaises(ValueError):a.scores(x,t)
 def test_bad_score(self):
  t=['ref','x'];x=fixture(t,TODAY,TODAY);x['interest_over_time']['timeline_data'][0]['values'][1]['extracted_value']=101
  with self.assertRaises(ValueError):a.scores(x,t)
 def test_no_data_zero(self):
  def fetch(t,s,e):
   x=fixture(t,s,e)
   for p in x['interest_over_time']['timeline_data']:
    for v in p['values'][1:]:v['extracted_value']=0
   return x
  self.assertEqual(a.rank(CAT,fetch,TODAY-dt.timedelta(days=31),TODAY-dt.timedelta(days=2)),{'infantil':[],'adulto':[]})
 def test_stale(self):
  with self.assertRaises(ValueError):a.rank(CAT,lambda t,s,e:fixture(t,s-dt.timedelta(days=40),e),TODAY-dt.timedelta(days=31),TODAY-dt.timedelta(days=2))
 def test_daily_and_failure(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'site').mkdir();shutil.copy(a.ROOT/'catalogo.json',p);(p/'dados.json').write_text('{"updated":null,"attempt":null,"groups":{}}')
   self.assertEqual(a.run(p,fixture,TODAY),'ok');snap=a.read(p/'dados.json');self.assertEqual(snap['updated'],str(TODAY));self.assertEqual(a.run(p,lambda *args: self.fail('duplicado'),TODAY),'já consultado hoje')
   self.assertEqual(a.run(p,lambda *args:{'error':'indisponível'},TODAY+dt.timedelta(days=1)),'desatualizado');old=a.read(p/'dados.json');self.assertEqual(old['groups'],snap['groups']);self.assertEqual(old['updated'],snap['updated']);self.assertIn('desatualizado',(p/'site/index.html').read_text())
 def test_missing_key_no_false_ranking(self):
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'SERPAPI_KEY':''}):
   p=Path(d);(p/'site').mkdir();shutil.copy(a.ROOT/'catalogo.json',p);(p/'dados.json').write_text('{"updated":null,"attempt":null,"groups":{}}');self.assertEqual(a.run(p,today=TODAY),'sem_dados');self.assertIsNone(a.read(p/'dados.json')['updated'])
if __name__=='__main__':unittest.main()
