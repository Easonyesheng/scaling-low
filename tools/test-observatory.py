import json,re,statistics,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text())
class Observations(unittest.TestCase):
 def test_inventory(self):
  db=read('atlas-data/observatory.json')
  charts=db['charts']
  self.assertEqual(140,len({c['id'] for c in charts}))
  self.assertEqual(12,len({c['group'] for c in charts}))
  for c in charts:
   self.assertEqual(2,len(c['title']))
   self.assertTrue(c['source'].startswith('https://'))
   self.assertGreaterEqual(len(c['points']),2)
   days=[p[0] for p in c['points']]
   self.assertEqual(sorted(set(days)),days)
   self.assertTrue(all(re.fullmatch('[0-9]{4}-[0-9]{2}',d) for d in days))
 def test_guards(self):
  charts={v['id']:v for v in read('atlas-data/observatory.json')['charts']}
  self.assertEqual(charts['millennium_solved']['character'],'claims')
  self.assertEqual(charts['spf_rgdp10']['character'],'survey')
  self.assertEqual(charts['pdf74']['points'][-1],['2026-10',105.186,'preliminary'])
  self.assertTrue(any(len(p)==3 and p[2]=='partial' for p in charts['steam']['points']))
  self.assertIn('2015-07',charts['traffic_wikipedia']['breaks'])
 def test_frozen_forecast(self):
  f=read('atlas-data/forecast-2027q3.json')
  s=read('signals.json')['series']
  dc=dict(s['construction']);prod=dict(s['productivity'])
  quarterly={}
  for year in range(2014,2027):
   for m in (1,4,7,10):
    keys=[f'{year:04}-{x:02}' for x in range(m,m+3)]
    if all(k in dc for k in keys):quarterly[keys[0]]=statistics.mean(dc[k] for k in keys)
  for a, target in zip((quarterly,prod),f['targets']):
   def growth(d):
    prev=str(int(d[:4])-1)+d[4:]
    return 100*(a[d]/a[prev]-1)
   valid=sorted(d for d in a if d<='2026-07')[-12:]
   self.assertAlmostEqual(growth('2026-07'),target['latest'])
   self.assertAlmostEqual(statistics.median(map(growth,valid)),target['baseline'])
  self.assertEqual(f['rule'],'all')
  self.assertEqual([(t['compare'],t['percent']) for t in f['targets']],[('>=',30),('<',3)])
if __name__=='__main__':unittest.main()
