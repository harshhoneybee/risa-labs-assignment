import unittest,copy,tempfile,pathlib
import app,storage
from dataset import row,put_edit,encode_bundle,decode_bundle,validated_snapshot,DATES
class DataWorkspaceTests(unittest.TestCase):
 def test_edited_snapshot(self):
  s=app.default_state();date='2025-04-20';original=app.historical(date)
  r=copy.deepcopy(next(c for c in original['campaigns'] if c['id']=='C02'))
  r['marketing_spend_inr']=50000
  put_edit(s,date,{'campaign':r})
  m=app.metrics(date,s)
  self.assertEqual(m['spend'],231000)
  self.assertEqual(m['data_source'],'Edited test snapshot')
  self.assertEqual(app.historical(date)['spend'],274000)
  self.assertEqual(app.metrics('2025-03-15',s)['data_source'],'Original historical actuals')
 def test_invalid_edit(self):
  s=app.default_state();r=copy.deepcopy(app.historical('2025-04-20')['campaigns'][0]);r['registered_attendees']=999999
  with self.assertRaises(ValueError):put_edit(s,'2025-04-20',{'campaign':r})
 def test_import_bundle(self):
  # Exercise aggregate bundle schema on real supplied final-day snapshot and date-scoped clones.
  m=app.historical('2025-04-20')
  blob=encode_bundle({d:dict(m,date=d) for d in DATES})
  self.assertEqual(len(decode_bundle(blob)),96)
  s=app.default_state();s['dataset']=blob
  self.assertEqual(app.metrics('2025-04-20',s)['data_source'],'Imported test workbook')
 def test_storage(self):
  if storage.backend()!='sqlite':self.skipTest('SQLite-only test')
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d)/'db.sqlite';storage.save(p,'a',{'test':1});storage.save(p,'a',{'test':2})
   self.assertEqual(storage.load(p,'a'),{'test':2});self.assertIsNone(storage.load(p,'b'))
