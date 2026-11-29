import unittest
from pathlib import Path
from engine import read_xlsx,snapshot
@unittest.skipUnless((Path(__file__).parent/'data/Attendee Dataset.xlsx').exists(),'Original workbook retained in local submission')
class Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.data=read_xlsx(Path(__file__).parent/'data/Attendee Dataset.xlsx')
 def test_final(self):
  m=snapshot(self.data);self.assertEqual((m['identified'],m['registrations'],m['confirmed'],m['attendees'],m['registered_attendees'],m['spend']),(3625,2800,2500,2050,1925,274000));self.assertEqual(sum(c['attendees'] for c in m['campaigns']),2050)
 def test_asof(self):
  self.assertEqual(snapshot(self.data,'2025-04-11')['attendees'],0);self.assertEqual(snapshot(self.data,'2025-03-14')['target']['marketing_budget_inr'],240000);self.assertEqual(snapshot(self.data,'2025-03-15')['target']['marketing_budget_inr'],300000)
 def test_duplicate(self):
  d=dict(self.data);d['Check-ins']=self.data['Check-ins']+[self.data['Check-ins'][0]];self.assertEqual(snapshot(d)['attendees'],2050)
if __name__=='__main__':unittest.main()
