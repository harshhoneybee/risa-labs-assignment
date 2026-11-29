from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from contextlib import closing
from urllib.parse import urlparse,parse_qs
import json,sqlite3,os,urllib.request,threading,math,copy,gzip
from engine import read_xlsx,snapshot
from analyst import offline_answer
ROOT=Path(__file__).parent; SOURCE=ROOT/'data/Attendee Dataset.xlsx'; DATA=read_xlsx(SOURCE) if SOURCE.exists() else None; SNAPSHOTS=json.loads(gzip.decompress((ROOT/'data/snapshots.json.gz').read_bytes())) if DATA is None else {}; LOCK=threading.RLock(); DB=Path(os.getenv('WORKSPACE_DB',str(ROOT/'workspace.sqlite'))); DB.parent.mkdir(parents=True,exist_ok=True)
PLANS=[{'name':'Campus squads','budget':90000,'reach':20000,'rate':.14,'show':.78,'owner':'Partnership lead'},{'name':'Bring your circle','budget':65000,'reach':14000,'rate':.12,'show':.78,'owner':'Growth lead'},{'name':'Club-to-club exchange','budget':65000,'reach':16000,'rate':.10,'show':.82,'owner':'Campus lead'},{'name':'Intent retargeting','budget':55000,'reach':15000,'rate':.075,'show':.60,'owner':'Digital lead'},{'name':'Creator pilot','budget':25000,'reach':5000,'rate':.05,'show':.55,'owner':'Content lead'}]
# Reach is gross campaign opportunity; discount overlapping registrations by 35%.
def getstate():
 with closing(sqlite3.connect(DB)) as c, c:
  c.execute('create table if not exists state (id integer primary key, payload text)'); r=c.execute('select payload from state where id=1').fetchone()
  return json.loads(r[0]) if r else {'plans':copy.deepcopy(PLANS),'tasks':[],'adjustments':{},'overlap':.35,'capacity':5000}
def save(s):
 with closing(sqlite3.connect(DB)) as c, c: c.execute('insert or replace into state values (1,?)',(json.dumps(s),))
def historical(date):
 if DATA is not None:return snapshot(DATA,date)
 if date not in SNAPSHOTS:raise ValueError('Date outside source coverage')
 return copy.deepcopy(SNAPSHOTS[date])
def metrics(date,s):
 m=historical(date)
 # Sandbox adjustments are explicit scenario overlays, never edits to source records.
 for c in m['campaigns']:
  delta=s['adjustments'].get(c['id'],0); c['scenario_spend']=max(0,c['marketing_spend_inr']+delta)
 m['scenario_spend']=sum(c['scenario_spend'] for c in m['campaigns']); p=s['plans']; gross=sum(x['reach']*x['rate']*x['show'] for x in p); m['plan']={'budget':sum(x['budget'] for x in p),'registrations':round(sum(x['reach']*x['rate'] for x in p)*(1-s['overlap'])),'attendees':min(s['capacity'],round(gross*(1-s['overlap']))),'gross_attendees':round(gross),'capacity':s['capacity']};return m
def answer(q,m,s,history):
 key=os.getenv('GEMINI_API_KEY'); model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
 if not key: return offline_answer(q,m,s,history)
 context={'snapshot':m,'workspace':s,'conversation':history[-8:],'question':q}
 prompt='You are CampusPulse growth analyst. Use only JSON data. Distinguish historical actuals, scenario spend, forward plan and assumptions. Calculate from supplied numbers, cite metric/date and denominator; do not infer causal lift. If unavailable say so. Return JSON object with answer (plain text) and task (null or object with title, owner, deadline YYYY-MM-DD, status To do). Propose task only if requested; never claim it is saved. Context: '+json.dumps(context)
 url=f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'; req=urllib.request.Request(url,data=json.dumps({'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json'}}).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key})
 try:
  with urllib.request.urlopen(req,timeout=30) as r: body=json.load(r)
  return json.loads(body['candidates'][0]['content']['parts'][0]['text'])
 except Exception: return offline_answer(q,m,s,history)
class Handler(BaseHTTPRequestHandler):
 def send(self,obj,status=200):
  b=json.dumps(obj).encode(); self.send_response(status);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b)
 def do_GET(self):
  u=urlparse(self.path)
  if u.path=='/api':
   date=parse_qs(u.query).get('date',['2025-04-20'])[0]
   if not '2025-01-15'<=date<='2025-04-20':return self.send({'error':'Date outside source coverage'},400)
   with LOCK: s=getstate();self.send({'state':s,'metrics':metrics(date,s)})
  elif u.path=='/health':self.send({'status':'ok','source':'workbook' if DATA is not None else 'derived daily snapshots','ai_configured':bool(os.getenv('GEMINI_API_KEY'))})
  elif u.path=='/':
   b=(ROOT/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
  else:self.send({},404)
 def do_POST(self):
  try:
   x=json.loads(self.rfile.read(int(self.headers['Content-Length']))); date=x.get('date','2025-04-20')
   if not '2025-01-15'<=date<='2025-04-20':raise ValueError('Invalid snapshot')
   with LOCK:
    s=getstate()
    if self.path=='/chat':return self.send(answer(x['question'],metrics(date,s),s,x.get('history',[])))
    if self.path=='/plan':
     i=int(x['index']); assert 0<=i<len(s['plans']); p=s['plans'][i]
     for k in ['budget','reach','rate','show']:
      v=float(x[k]); assert 0<=v<=(1 if k in ['rate','show'] else 10000000);p[k]=v
    elif self.path=='/task':
     t=x['task'];assert str(t.get('title','')).strip();s['tasks'].append({**{k:str(t.get(k,''))[:500] for k in ('title','owner','deadline')},'status':'To do'})
    elif self.path=='/status':
     assert x['status'] in ['To do','In progress','Done'] and 0<=int(x['index'])<len(s['tasks']);s['tasks'][int(x['index'])]['status']=x['status']
    elif self.path=='/adjust':
     cid=x['id'];c=next(c for c in historical(date)['campaigns'] if c['id']==cid);v=float(x['delta']);assert -c['marketing_spend_inr']<=v<=10000000;s['adjustments'][cid]=v
    elif self.path=='/reset':s={'plans':copy.deepcopy(PLANS),'tasks':[],'adjustments':{},'overlap':.35,'capacity':5000}
    else:return self.send({},404)
    save(s);self.send({'state':s,'metrics':metrics(date,s)})
  except Exception as e:self.send({'error':str(e) or 'Invalid input'},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
