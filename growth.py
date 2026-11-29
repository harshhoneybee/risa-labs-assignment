"""Pure metrics and decision rules for CampusPulse v2."""
import math,re
from pilot import validate as validate_pilot,evidence
def experiments():
 specs=[
 ('Campus squads','Cost per registration (INR)','lower',45,75,'Recruit 10 campuses; compare matched reps','Coach or replace inactive reps'),
 ('Bring your circle','Invite conversion (%)','higher',15,8,'Randomize invitation reward; deduplicate','Change reward or stop abuse'),
 ('Club-to-club exchange','Registrations per club','higher',100,50,'Compare matched partner clubs','Shift to active clubs'),
 ('Intent retargeting','Cost per registration (INR)','lower',60,100,'Randomized holdout; cap frequency','Refresh creative or cap spend'),
 ('Creator pilot','Cost per registration (INR)','lower',50,100,'Unique codes and matched audience','Stop weak creators')]
 return [dict(name=n,metric=m,direction=d,scale=a,stop=b,hypothesis=h,action=act,status='Planned',observations=0,value=None,notes='',pilot={}) for n,m,d,a,b,h,act in specs]
def decision(e):
 if e['value'] is None or e['observations']<100:return 'Collect evidence'
 v=e['value']
 if e['direction']=='lower':return 'Scale candidate' if v<=e['scale'] else 'Stop' if v>e['stop'] else 'Change'
 return 'Scale candidate' if v>=e['scale'] else 'Stop' if v<e['stop'] else 'Change'
def transfer(m,source,destination,amount):
 rows={c['id']:c for c in m['campaigns'] if c['id']!='unattributed'}
 def fail(reason):return {'valid':False,'reason':reason}
 if source==destination or source not in rows or destination not in rows:return fail('Choose two different attributed campaigns.')
 a,b=rows[source],rows[destination]
 if not math.isfinite(amount) or amount<=0 or amount>a['scenario_spend']:return fail('Amount must be positive and within source scenario spend.')
 if m['date']<'2025-04-13' or a['marketing_spend_inr']<=0 or b['marketing_spend_inr']<=0:return fail('Complete event attendance and positive spend are required for historical efficiency.')
 lost=amount*a['attendees']/a['marketing_spend_inr'];gained=amount*b['attendees']/b['marketing_spend_inr']
 return {'valid':True,'source':source,'destination':destination,'amount':amount,'source_name':a['name'],'destination_name':b['name'],'lost':lost,'gained':gained,'net':gained-lost,'source_actual_spend':a['marketing_spend_inr'],'destination_actual_spend':b['marketing_spend_inr'],'source_new_spend':a['scenario_spend']-amount,'destination_new_spend':b['scenario_spend']+amount,'assumption':'Constant historical average attributed visitors per rupee; no saturation, overlap or causal lift. Does not alter the next-edition plan.'}
def derived(m,s):
 def ratio(a,b):return a/b if b else None
 rows=[]
 for c in m['campaigns']:
  cpa=ratio(c['marketing_spend_inr'],c['attendees']) if c['id']!='unattributed' and c['marketing_spend_inr']>0 else None
  show=ratio(c['registered_attendees'],c['registrations'])
  rows.append({'id':c['id'],'name':c['name'],'cpa':cpa,'cpr':ratio(c['marketing_spend_inr'],c['registrations']),'show_up':show,'attendees_per_rupee':ratio(c['attendees'],c['marketing_spend_inr']),'ctr':ratio(c['clicks'],c['impressions'])})
 return {'campaigns':rows,'registered_show_up':ratio(m['registered_attendees'],m['registrations']),'overall_cpa':ratio(m['spend'],m['attendees']),'plan_overlap':s['overlap'],'formula':'min(capacity, round(sum(reach × rate × show) × (1 − overlap)))','experiments':[{'name':e['name'],'decision':decision(e),'pilot':evidence(e,decision(e))} for e in s['experiments']]}
def restore_state(raw,base):
 """Validate a browser-owned recovery copy; reject unexpected structures."""
 if not isinstance(raw,dict):raise ValueError('Invalid backup')
 def num(v,lo,hi):
  x=float(v)
  if not math.isfinite(x) or not lo<=x<=hi:raise ValueError('Invalid backup number')
  return x
 if len(raw['plans'])!=len(base['plans']):raise ValueError('Invalid plans')
 for p,r in zip(base['plans'],raw['plans']):
  for k in ('budget','reach','rate','show'):p[k]=num(r[k],0,1 if k in ('rate','show') else 10000000)
 base['overlap']=num(raw['overlap'],0,.95);base['capacity']=int(num(raw['capacity'],1,100000))
 base['adjustments']={k:num(v,-10000000,10000000) for k,v in raw.get('adjustments',{}).items() if re.fullmatch(r'[A-Za-z0-9_-]{1,40}',str(k))}
 for t in raw.get('tasks',[])[:200]:
  if not str(t.get('title','')).strip():continue
  base['tasks'].append({**{k:str(t.get(k,''))[:500] for k in ('title','owner','deadline')},'priority':t.get('priority') if t.get('priority') in ('High','Medium','Low') else 'Medium','status':t.get('status') if t.get('status') in ('To do','In progress','Done') else 'To do'})
 for e,r in zip(base['experiments'],raw.get('experiments',[])):
  e['value']=None if r.get('value') is None else num(r['value'],0,10000000);e['observations']=int(num(r.get('observations',0),0,10000000));e['status']=r['status'] if r.get('status') in ('Planned','Running','Complete') else 'Planned';e['notes']=str(r.get('notes',''))[:500];e['pilot']=validate_pilot(r.get('pilot',{}))
 return base
