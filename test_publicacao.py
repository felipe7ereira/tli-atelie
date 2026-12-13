import unittest, tempfile, shutil, json, os, datetime as dt
from pathlib import Path
from unittest.mock import patch
import atualizar as a
from validar_publicacao import validar
from test_atualizar import fixture, CAT, TODAY
class Publicacao(unittest.TestCase):
 def test_ausencia(self):
  with self.assertRaises(ValueError): validar({'status':'sem_dados'},CAT)
 def test_ativacao_no_mesmo_dia(self):
  with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'SERPAPI_KEY':''}):
   p=Path(d); (p/'site').mkdir(); shutil.copy(a.ROOT/'catalogo.json',p); (p/'dados.json').write_text('{"updated":null,"attempt":null,"groups":{}}')
   self.assertEqual(a.run(p,today=TODAY),'sem_dados');self.assertIsNone(a.read(p/'dados.json')['attempt'])
   self.assertEqual(a.run(p,fixture,TODAY),'ok');self.assertTrue(validar(a.read(p/'dados.json'),CAT))
 def test_sem_interesse(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);(p/'site').mkdir();shutil.copy(a.ROOT/'catalogo.json',p);(p/'dados.json').write_text('{"updated":null,"attempt":null,"groups":{}}')
   def zero(t,s,e):
    x=fixture(t,s,e)
    for point in x['interest_over_time']['timeline_data']:
     for v in point['values'][1:]:v['extracted_value']=0
    return x
   self.assertEqual(a.run(p,zero,TODAY),'sem_dados');self.assertIsNone(a.read(p/'dados.json')['updated'])
 def test_rejeita_duplicata(self):
  snap=dict(status='ok',source='Google Trends via SerpApi',updated=str(TODAY),start=str(TODAY-dt.timedelta(days=31)),end=str(TODAY-dt.timedelta(days=2)),groups=a.rank(CAT,fixture,TODAY-dt.timedelta(days=31),TODAY-dt.timedelta(days=2)))
  self.assertTrue(validar(snap,CAT));snap['groups']['infantil'].append(snap['groups']['infantil'][0]);
  with self.assertRaises(ValueError):validar(snap,CAT)
if __name__=='__main__':unittest.main()
