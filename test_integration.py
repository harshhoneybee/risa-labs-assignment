import unittest, os, tempfile, threading, urllib.request, json, pathlib, gzip
from http.server import ThreadingHTTPServer
import app
class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();app.DB=pathlib.Path(cls.temp.name)/'test.sqlite'
  cls.server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler);threading.Thread(target=cls.server.serve_forever,daemon=True).start();cls.url='http://127.0.0.1:'+str(cls.server.server_port)
  os.environ.pop('GEMINI_API_KEY',None)
 @classmethod
 def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.temp.cleanup()
 def request(self,path,data=None):
  req=urllib.request.Request(self.url+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'});return json.load(urllib.request.urlopen(req))
 def test_health(self):self.assertEqual(self.request('/health')['status'],'ok')
 def test_snapshots(self):
  d=json.loads(gzip.decompress((app.ROOT/'data/snapshots.json.gz').read_bytes()));self.assertEqual(len(d),96);self.assertEqual(d['2025-04-20']['attendees'],2050);self.assertEqual(d['2025-04-11']['attendees'],0)
  if app.DATA is not None:
   for date in ['2025-01-15','2025-03-14','2025-03-15','2025-04-11','2025-04-13','2025-04-20']:self.assertEqual(d[date],app.historical(date))
 def test_workflow(self):
  start=self.request('/api');self.assertEqual(start['metrics']['attendees'],2050);self.assertEqual(start['metrics']['plan']['attendees'],3652)
  msg=self.request('/chat',{'question':'Which campaign is worst?'});self.assertIn('Creator Partners: ₹337.14',msg['answer']);self.assertEqual(msg['mode'],'deterministic')
  follow=self.request('/chat',{'question':'Create a task for that campaign','history':[{'question':'Which campaign is worst?','answer':msg['answer']}]});self.assertIn('Creator Partners',follow['task']['title']);self.assertFalse(self.request('/api')['state']['tasks']);task=follow['task'];task['deadline']='2026-12-05'
  self.request('/task',{'task':task});self.request('/status',{'index':0,'status':'Done'});self.assertEqual(self.request('/api')['state']['tasks'][0]['status'],'Done')
  plan=start['state']['plans'][0];plan['reach']=0;self.request('/plan',{'index':0,**plan});self.assertLess(self.request('/api')['metrics']['plan']['attendees'],3652)
  self.assertIn('does not contain',self.request('/chat',{'question':'What is attendee income?'})['answer'])
if __name__=='__main__':unittest.main()
