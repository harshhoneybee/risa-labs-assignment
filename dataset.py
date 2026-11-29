"""Validated workbook imports and date-scoped campaign test edits. No raw rows are retained."""
import base64,gzip,io,json,math,re,datetime as dt,zipfile,copy
from functools import lru_cache
from engine import read_xlsx,snapshot
DATES=tuple((dt.date(2025,1,15)+dt.timedelta(days=i)).isoformat() for i in range(96))
COUNTS=('identified','registrations','confirmed','attendees','registered_attendees','impressions','clicks','reported_reach','landing_page_sessions','registration_starts')
TOTALS=('identified','registrations','confirmed','attendees','registered_attendees')
GOALS=('identified_external_people_goal','registration_goal','unique_external_visitors_goal','marketing_budget_inr')
FIELDS=COUNTS+('marketing_spend_inr',)
def num(v,lo=0,hi=100000000,integer=False):
 if isinstance(v,bool):raise ValueError('Expected a number')
 try:n=float(v)
 except (TypeError,ValueError):raise ValueError('Expected a number')
 if not math.isfinite(n) or not lo<=n<=hi or (integer and n!=int(n)):raise ValueError('Value outside allowed range')
 return int(n) if integer else n
def row(raw,allow_negative_spend=False):
 cid=str(raw['id'])
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',cid):raise ValueError('Invalid campaign identifier')
 r={'id':cid,'name':str(raw['name']).strip()[:100],'owner':str(raw.get('owner','')).strip()[:100],'channel':str(raw.get('channel','test'))[:80]}
 if not r['name'] or not r['owner']:raise ValueError('Campaign name and owner required')
 for k in COUNTS:r[k]=num(raw.get(k,0),integer=True)
 r['marketing_spend_inr']=num(raw['marketing_spend_inr'],-100000000 if allow_negative_spend else 0)
 if r['confirmed']>r['registrations'] or r['registered_attendees']>min(r['registrations'],r['attendees']):raise ValueError('Campaign confirmed or registered-attendee count exceeds its denominator')
 if cid=='unattributed' and r['registrations']:raise ValueError('Unattributed row is reserved for unknown attribution')
 return r
def check_totals(m):
 if not (0<=m['engaged']<=m['identified'] and 0<=m['registrations']<=m['identified'] and 0<=m['attendees']<=m['identified'] and 0<=m['confirmed']<=m['registrations'] and 0<=m['registered_attendees']<=min(m['registrations'],m['attendees'])):
  raise ValueError('Inconsistent person totals; identified must cover registrations, engagement and visitors')
 if m['registrations']+m['attendees']-m['registered_attendees']>m['identified']:raise ValueError('Registered and walk-in visitors exceed identified people')
 return m
def validated_snapshot(m,date):
 if m['date']!=date:raise ValueError('Snapshot date mismatch')
 rs=[row(r,True) for r in m['campaigns']]
 if not 1<=len(rs)<=100 or len({r['id'] for r in rs})!=len(rs):raise ValueError('Invalid campaign set')
 if not any(r['id']=='unattributed' for r in rs):raise ValueError('Missing unattributed row')
 out={'date':date,'campaigns':rs,'engaged':num(m['engaged'],integer=True)}
 for k in TOTALS:
  out[k]=num(m[k],integer=True)
  if out[k]!=sum(r[k] for r in rs):raise ValueError('Campaign totals do not reconcile: '+k)
 out['spend']=num(m['spend'],-100000000)
 if abs(out['spend']-sum(r['marketing_spend_inr'] for r in rs))>.01:raise ValueError('Campaign spend does not reconcile')
 t=m['target'];out['target']={k:num(t[k],integer=k!='marketing_budget_inr') for k in GOALS}
 out['target'].update({k:str(t.get(k,''))[:100] for k in ('effective_at','target_version')})
 return check_totals(out)
def encode_bundle(s):
 return base64.b64encode(gzip.compress(json.dumps(s,separators=(',',':'),allow_nan=False).encode())).decode()
@lru_cache(maxsize=4)
def decode_bundle(blob):
 if not isinstance(blob,str) or len(blob)>1000000:raise ValueError('Dataset bundle too large')
 with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(blob,validate=True))) as f:b=f.read(6000001)
 if len(b)>6000000:raise ValueError('Dataset exceeds aggregate size limit')
 data=json.loads(b)
 if set(data)!=set(DATES):raise ValueError('Workbook must cover the supplied historical date range')
 return {d:validated_snapshot(data[d],d) for d in DATES}
def import_workbook(encoded):
 if not isinstance(encoded,str) or len(encoded)>5500000:raise ValueError('Workbook must be at most 4 MB')
 raw=base64.b64decode(encoded,validate=True)
 if len(raw)>4000000:raise ValueError('Workbook must be at most 4 MB')
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  infos=z.infolist()
  if len(infos)>100 or sum(x.file_size for x in infos)>40000000:raise ValueError('Workbook expanded size exceeds limit')
  if any(x.file_size>16000000 for x in infos):raise ValueError('Workbook sheet exceeds limit')
 data=read_xlsx(io.BytesIO(raw))
 required={'Targets','Campaigns','Daily Marketing','People','Interest and Engagement','Registrations','Registration History','Check-ins'}
 if not required.issubset(data):raise ValueError('Use the original attendee workbook structure and sheet names')
 # Source engine deduplicates stable IDs and computes as-of targets and registration histories.
 snapshots={d:validated_snapshot(snapshot(data,d),d) for d in DATES}
 return encode_bundle(snapshots)
def init_fields(s):
 s.setdefault('dataset','');s.setdefault('edits',{});return s
def apply_edits(m,s):
 m=copy.deepcopy(m)
 edit=s.get('edits',{}).get(m['date'],{})
 rows={r['id']:r for r in m['campaigns']}
 rows.update(edit.get('rows',{}))
 m['campaigns']=list(rows.values())
 for k in TOTALS:m[k]=sum(r[k] for r in rows.values())
 m['spend']=sum(r['marketing_spend_inr'] for r in rows.values())
 if 'engaged' in edit:m['engaged']=edit['engaged']
 if 'target' in edit:m['target'].update(edit['target'])
 m['data_source']='Edited test snapshot' if edit else 'Imported test workbook' if s.get('dataset') else 'Original historical actuals'
 m['data_note']='Campaign test edits apply only to the selected date; engagement remains the source value unless edited explicitly. Edited aggregates are assumptions/test inputs, not new verified person records.' if edit else 'Imported workbook test data, distinct from the supplied baseline.' if s.get('dataset') else 'Supplied historical baseline.'
 return check_totals(m)
def put_edit(s,date,raw):
 ed=s['edits'].setdefault(date,{'rows':{}})
 if 'campaign' in raw:
  r=row(raw['campaign'])
  if len(ed['rows'])>=100 and r['id'] not in ed['rows']:raise ValueError('Too many edited campaigns')
  ed['rows'][r['id']]=r
 if 'engaged' in raw:ed['engaged']=num(raw['engaged'],integer=True)
 if 'target' in raw:ed['target']={k:num(raw['target'][k],integer=k!='marketing_budget_inr') for k in GOALS}
def restore_data(raw,s):
 blob=raw.get('dataset','')
 if blob:decode_bundle(blob);s['dataset']=blob
 for d,e in raw.get('edits',{}).items():
  if d not in DATES:raise ValueError('Invalid edited date')
  for r in e.get('rows',{}).values():put_edit(s,d,{'campaign':r})
  put_edit(s,d,{k:e[k] for k in ('engaged','target') if k in e})
 return s
