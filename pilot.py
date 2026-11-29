"""Optional controlled-test evidence, separate from provisional KPI thresholds."""
import math
from dataset import num
def validate(raw):
 if not isinstance(raw,dict):raise ValueError('Invalid pilot')
 if not raw or all(raw.get(k) in (None,'') for k in ('control_n','treatment_n','control_success','treatment_success','spend','visitors','cpa_cap')):return {}
 p={k:num(raw[k],integer=True) for k in ('control_n','treatment_n','control_success','treatment_success','visitors')}
 if p['control_success']>p['control_n'] or p['treatment_success']>p['treatment_n']:raise ValueError('Successes cannot exceed observations')
 p['spend']=num(raw['spend']);p['cpa_cap']=num(raw['cpa_cap'],.01)
 p['outcome']=raw.get('outcome','Attendance conversion')
 if p['outcome'] not in ('Registration conversion','Attendance conversion'):raise ValueError('Invalid test outcome')
 p['guardrails_ok']=raw.get('guardrails_ok') is True
 return p
def wilson(k,n):
 if not n:return (0,1)
 z=1.96;p=k/n;den=1+z*z/n;center=(p+z*z/(2*n))/den
 half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
 return max(0,center-half),min(1,center+half)
def evidence(e,kpi_decision):
 p=e.get('pilot') or {}
 if not p:return {'assessment':'No controlled-test evidence'}
 cn,tn=p['control_n'],p['treatment_n'];cs,ts=p['control_success'],p['treatment_success']
 c=cs/cn if cn else None;t=ts/tn if tn else None
 cpa=p['spend']/p['visitors'] if p['visitors'] else None
 cl,ch=wilson(cs,cn);tl,th=wilson(ts,tn)
 lower=tl-ch if c is not None and t is not None else None
 upper=th-cl if c is not None and t is not None else None
 ready=cn>=100 and tn>=100
 if not ready:assessment='Collect evidence'
 elif kpi_decision=='Stop':assessment='Stop or redesign'
 elif cpa is None or cpa>p['cpa_cap'] or not p['guardrails_ok']:assessment='Change / guardrail review'
 elif kpi_decision=='Scale candidate' and lower is not None and lower>0 and e['status']=='Complete':assessment='Eligible for scale review'
 elif upper is not None and upper<0:assessment='Stop or redesign'
 else:assessment='Continue testing'
 return dict(assessment=assessment,control_rate=c,treatment_rate=t,delta=None if c is None or t is None else t-c,relative_lift=None if c is None or t is None or not c else t/c-1,lower=lower,upper=upper,cpa=cpa,method='Conservative difference of two 95% Wilson intervals; screening evidence, not proof of causality.')
