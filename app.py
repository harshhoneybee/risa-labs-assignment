from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse,parse_qs
import json,sqlite3,os,urllib.request,threading,copy,math
from engine import read_xlsx,snapshot
ROOT=Path(__file__).parent
SOURCE=ROOT/'data/Attendee Dataset.xlsx'
DATA=read_xlsx(SOURCE) if SOURCE.exists() else None
FALLBACK=json.loads((ROOT/'data/final_snapshot.json').read_text())
LOCK=threading.RLock()
DB=Path(os.getenv('WORKSPACE_DB',str(ROOT/'workspace.sqlite')))
DB.parent.mkdir(parents=True,exist_ok=True)
PLANS=[{'name':'Campus squads','budget':90000,'reach':20000,'rate':.14,'show':.78,'owner':'Partnership lead'},{'name':'Bring your circle','budget':65000,'reach':14000,'rate':.12,'show':.78,'owner':'Growth lead'},{'name':'Club-to-club exchange','budget':65000,'reach':16000,'rate':.10,'show':.82,'owner':'Campus lead'},{'name':'Intent retargeting','budget':55000,'reach':15000,'rate':.075,'show':.60,'owner':'Digital lead'},{'name':'Creator pilot','budget':25000,'reach':5000,'rate':.05,'show':.55,'owner':'Content lead'}]
def default():
 return {'plans':copy.deepcopy(PLANS),'tasks':[],'adjustments':{},'overlap':.35,'capacity':5000}
def getstate():
 with sqlite3.connect(DB) as c:
  c.execute('create table if not exists state (id integer primary key, payload text)')
  r=c.execute('select payload from state where id=1').fetchone()
  return json.loads(r[0]) if r else default()
def save(s):
 with sqlite3.connect(DB) as c: c.execute('insert or replace into state values (1,?)',(json.dumps(s),))
def historical(date):
 if not '2025-01-15'<=date<='2025-04-20':raise ValueError('Date outside source coverage')
 if DATA is None:
  if date!='2025-04-20':raise ValueError('Only the final snapshot is bundled publicly. Add the original workbook to data/ and restart for date filtering.')
  return copy.deepcopy(FALLBACK)
 return snapshot(DATA,date)
def metrics(date,s):
 m=historical(date)
 for c in m['campaigns']:
  c['scenario_spend']=max(0,c['marketing_spend_inr']+s['adjustments'].get(c['id'],0))
 m['scenario_spend']=sum(c['scenario_spend'] for c in m['campaigns'])
 p=s['plans']; gross=sum(x['reach']*x['rate']*x['show'] for x in p)
 m['plan']={'budget':sum(x['budget'] for x in p),'registrations':round(sum(x['reach']*x['rate'] for x in p)*(1-s['overlap'])),'attendees':min(s['capacity'],round(gross*(1-s['overlap']))),'gross_attendees':round(gross),'capacity':s['capacity']}
 return m
def answer(q,m,s,history):
 key=os.getenv('GEMINI_API_KEY'); model=os.getenv('GEMINI_MODEL','gemini-2.5-flash')
 if not key:return {'answer':'Live AI is not configured. Set GEMINI_API_KEY on the server. Dashboard and task workflows remain functional.','task':None}
 context={'snapshot':m,'workspace':s,'conversation':history[-8:],'question':q}
 prompt='You are CampusPulse growth analyst. Use only JSON data. Distinguish historical actuals, scenario spend, forward plan and assumptions. Cite metric/date and denominator; do not infer causal lift. If unavailable say so. Return JSON object with answer (plain text) and task (null or object with title, owner, deadline YYYY-MM-DD, status To do). Propose task only if requested; never claim it is saved. Context: '+json.dumps(context)
 req=urllib.request.Request(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',data=json.dumps({'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json'}}).encode(),headers={'Content-Type':'application/json','x-goog-api-key':key})
 try:
  with urllib.request.urlopen(req,timeout=30) as r: body=json.load(r)
  out=json.loads(body['candidates'][0]['content']['parts'][0]['text'])
  if not isinstance(out.get('answer'),str):raise ValueError('Invalid AI output')
  return out
 except Exception:return {'answer':'AI request failed; check server API key/model/network. No action was saved.','task':None}
class Handler(BaseHTTPRequestHandler):
 def send(self,obj,status=200):
  b=json.dumps(obj).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(b)
 def do_GET(self):
  try:
   u=urlparse(self.path)
   if u.path=='/api':
    date=parse_qs(u.query).get('date',['2025-04-20'])[0]
    with LOCK:s=getstate();self.send({'state':s,'metrics':metrics(date,s)})
   elif u.path=='/health':self.send({'status':'ok','source':'workbook' if DATA else 'final snapshot','ai_configured':bool(os.getenv('GEMINI_API_KEY'))})
   elif u.path=='/':
    b=(ROOT/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(b)
   else:self.send({},404)
  except ValueError as e:self.send({'error':str(e)},400)
 def do_POST(self):
  try:
   size=int(self.headers['Content-Length'])
   if not 0<size<=100000:raise ValueError('Invalid request size')
   x=json.loads(self.rfile.read(size));date=x.get('date','2025-04-20')
   historical(date)
   with LOCK:
    s=getstate()
    if self.path=='/chat':
     return self.send(answer(str(x['question'])[:3000],metrics(date,s),s,x.get('history',[])))
    if self.path=='/plan':
     i=int(x['index'])
     if not 0<=i<len(s['plans']):raise ValueError('Invalid plan')
     p=s['plans'][i]
     for k in ['budget','reach','rate','show']:
      v=float(x[k])
      if not math.isfinite(v) or not 0<=v<=(1 if k in ['rate','show'] else 10000000):raise ValueError('Invalid value')
      p[k]=v
    elif self.path=='/task':
     t=x['task']; title=str(t.get('title','')).strip()
     if not title:raise ValueError('Task title required')
     s['tasks'].append({**{k:str(t.get(k,''))[:500] for k in ('title','owner','deadline')},'status':'To do'})
    elif self.path=='/status':
     i=int(x['index'])
     if x['status'] not in ['To do','In progress','Done'] or not 0<=i<len(s['tasks']):raise ValueError('Invalid task')
     s['tasks'][i]['status']=x['status']
    elif self.path=='/adjust':
     cid=x['id'];c=next(c for c in historical(date)['campaigns'] if c['id']==cid);v=float(x['delta'])
     if not math.isfinite(v) or not -c['marketing_spend_inr']<=v<=10000000:raise ValueError('Invalid adjustment')
     s['adjustments'][cid]=v
    elif self.path=='/reset':s=default()
    else:return self.send({},404)
    save(s);self.send({'state':s,'metrics':metrics(date,s)})
  except Exception as e:self.send({'error':str(e) or 'Invalid input'},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',int(os.getenv('PORT','8000'))),Handler).serve_forever()
