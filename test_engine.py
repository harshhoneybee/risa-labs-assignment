import unittest
from app import historical,default,metrics,DATA
from engine import snapshot
class Test(unittest.TestCase):
 def test_final(self):
  m=historical('2025-04-20')
  self.assertEqual((m['identified'],m['registrations'],m['confirmed'],m['attendees'],m['registered_attendees'],m['spend']),(3625,2800,2500,2050,1925,274000))
  self.assertEqual(sum(c['attendees'] for c in m['campaigns']),2050)
 def test_plan(self):
  s=default();m=metrics('2025-04-20',s);self.assertEqual(m['plan']['budget'],300000)
  s['plans'][0]['reach']=0
  self.assertLess(metrics('2025-04-20',s)['plan']['attendees'],m['plan']['attendees'])
 @unittest.skipIf(DATA is None,'Original workbook not in public repository')
 def test_asof(self):
  self.assertEqual(snapshot(DATA,'2025-04-11')['attendees'],0)
  self.assertEqual(snapshot(DATA,'2025-03-14')['target']['marketing_budget_inr'],240000)
  self.assertEqual(snapshot(DATA,'2025-03-15')['target']['marketing_budget_inr'],300000)
 @unittest.skipIf(DATA is None,'Original workbook not in public repository')
 def test_duplicate(self):
  d=dict(DATA);d['Check-ins']=DATA['Check-ins']+[DATA['Check-ins'][0]]
  self.assertEqual(snapshot(d)['attendees'],2050)
if __name__=='__main__':unittest.main()
