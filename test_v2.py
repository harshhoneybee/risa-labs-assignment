import unittest,tempfile,pathlib,threading,json,urllib.request
from http.server import ThreadingHTTPServer
import app
from growth import experiments,decision,transfer
class TestGrowth(unittest.TestCase):
 def test_gates(self):
  e=experiments()[0];e['value']=40;e['observations']=99
  self.assertEqual(decision(e),'Collect evidence')
  e['observations']=100;self.assertEqual(decision(e),'Scale candidate')
  e['value']=60;self.assertEqual(decision(e),'Change')
  e['value']=76;self.assertEqual(decision(e),'Stop')
  e=experiments()[1];e['observations']=100;e['value']=15;self.assertEqual(decision(e),'Scale candidate')
 def test_transfer(self):
  m=app.metrics('2025-04-20',app.default_state());v=transfer(m,'C02','C05',20000)
  self.assertTrue(v['valid']);self.assertAlmostEqual(v['net'],(20000*(275/19000-340/93000)),places=2)
  self.assertEqual((v['source_new_spend'],v['destination_new_spend']),(73000,39000))
  self.assertFalse(transfer(m,'C02','C05',1000000)['valid'])
 def test_revision_and_forecast(self):
  self.assertEqual(app.historical('2025-03-14')['target']['marketing_budget_inr'],240000)
  self.assertEqual(app.historical('2025-03-15')['target']['marketing_budget_inr'],300000)
  s=app.default_state();self.assertEqual(app.metrics('2025-04-20',s)['plan']['attendees'],3652)
  s['plans'][0]['reach']=25000;self.assertEqual(app.metrics('2025-04-20',s)['plan']['attendees'],4007)
class TestWorkspace(unittest.TestCase):
 def test_isolation_and_restore(self):
  old=app.DB
  with tempfile.TemporaryDirectory() as tmp:
   app.DB=pathlib.Path(tmp)/'test.sqlite'
   server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
   threading.Thread(target=server.serve_forever,daemon=True).start()
   url='http://127.0.0.1:'+str(server.server_port)
   def req(path,data=None,wid='alpha'):
    r=urllib.request.Request(url+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json','X-Workspace-ID':wid})
    return json.load(urllib.request.urlopen(r))
   try:
    self.assertFalse(req('/api')['workspace_exists'])
    req('/task',{'task':{'title':'Investigate','owner':'Growth','priority':'High','deadline':'2026-12-05'}})
    req('/status',{'index':0,'status':'In progress'})
    a=req('/api');self.assertEqual(a['state']['tasks'][0]['priority'],'High')
    self.assertEqual(a['state']['tasks'][0]['status'],'In progress')
    self.assertFalse(req('/api',wid='beta')['state']['tasks'])
    req('/restore',{'state':a['state']},wid='beta')
    self.assertEqual(req('/api',wid='beta')['state']['tasks'][0]['status'],'In progress')
    req('/experiment',{'index':0,'status':'Running','observations':100,'value':40,'notes':'pilot'},wid='alpha')
    self.assertEqual(req('/api')['metrics']['derived']['experiments'][0]['decision'],'Scale candidate')
    self.assertEqual(len(req('/trend'))>=16,True)
   finally:
    server.shutdown();server.server_close();app.DB=old
if __name__=='__main__':unittest.main()
