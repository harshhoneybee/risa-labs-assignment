import zipfile,xml.etree.ElementTree as ET,datetime as dt,re,collections,json
from pathlib import Path
N={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
SHEETS=['Read me','Field guide','Event','Targets','Campaigns','Daily Marketing','People','Interest and Engagement','Registrations','Registration History','Check-ins']
DATE_FIELDS={'history_start','history_end','activity_date','event_starts_at','event_ends_at','effective_at','created_at','planned_start_at','planned_end_at','first_seen_at','occurred_at','registered_at'}
def read_xlsx(path):
    out={}
    with zipfile.ZipFile(path) as z:
        ss=[''.join(t.itertext()) for t in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si',N)] if 'xl/sharedStrings.xml' in z.namelist() else []
        for i,s in enumerate(ET.fromstring(z.read('xl/workbook.xml')).findall('m:sheets/m:sheet',N),1):
            rows=[]
            for row in ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml')).findall('m:sheetData/m:row',N):
                vals={}
                for c in row:
                    v=c.find('m:v',N); inline=c.find('m:is',N); a=v.text if v is not None else ''.join(inline.itertext()) if inline is not None else ''
                    if c.get('t')=='s' and a: a=ss[int(a)]
                    elif c.get('t') not in ('s','inlineStr','str') and a:
                        try: a=float(a); a=int(a) if a.is_integer() else a
                        except ValueError: pass
                    col=re.match(r'[A-Z]+',c.get('r','')).group(); vals[col]=a
                if any(v!='' for v in vals.values()): rows.append(vals)
            if not rows: continue
            headers=rows[0]; records=[]
            for row in rows[1:]:
                d={str(h):row.get(c,'') for c,h in headers.items() if h!=''}
                for k in DATE_FIELDS&d.keys():
                    if isinstance(d[k],(int,float)):
                        v=dt.datetime(1899,12,30)+dt.timedelta(seconds=round(d[k]*86400)); d[k]=v.isoformat(timespec='seconds')+'+05:30' if k not in ('history_start','history_end','activity_date') else v.date().isoformat()
                records.append(d)
            out[s.attrib['name']]=records
    return out

def uniq(rows,key):
    d={}
    for r in rows:
        k=r[key]
        if k in d and d[k]!=r: raise ValueError(f'Conflicting duplicate {key} {k}')
        d[k]=r
    return list(d.values())
def snapshot(data,date='2025-04-20'):
    def eligible(sheet,key,when): return [r for r in uniq(data[sheet],key) if str(r[when])[:10]<=date]
    p={r['person_id']:r for r in eligible('People','person_id','first_seen_at') if r['person_type']=='external'}
    reg=[r for r in eligible('Registrations','registration_id','registered_at') if r['person_id'] in p]
    latest={}
    for r in sorted(eligible('Registration History','history_id','effective_at'),key=lambda r:(r['effective_at'],r['history_id'])): latest[r['registration_id']]=r
    # Earliest acquisition registration per person; first check-in per person, credit earliest registration source when known.
    first={}
    for r in sorted(reg,key=lambda r:(r['registered_at'],r['registration_id'])): first.setdefault(r['person_id'],r)
    confirmed={r['person_id'] for r in reg if latest.get(r['registration_id'],{}).get('status')=='confirmed'}
    check=[r for r in eligible('Check-ins','event_id','occurred_at') if r['person_id'] in p and r['result']=='admitted' and r['verification']=='verified' and '2025-04-12'<=r['occurred_at'][:10]<='2025-04-13']
    att={}
    for r in sorted(check,key=lambda r:(r['occurred_at'],r['event_id'])): att.setdefault(r['person_id'],r)
    eng={r['person_id'] for r in eligible('Interest and Engagement','interaction_id','occurred_at') if r['person_id'] in p}
    daily=eligible('Daily Marketing','activity_id','activity_date')
    targets=[r for r in data['Targets'] if r['effective_at'][:10]<=date]; target=max(targets,key=lambda r:r['effective_at']) if targets else {}
    cs=eligible('Campaigns','campaign_id','created_at'); ids=[r['campaign_id'] for r in cs]+['unattributed']
    def source(pid): return first.get(pid,{}).get('campaign_id') or att.get(pid,{}).get('campaign_id') or 'unattributed'
    campaigns=[]
    for cid in ids:
        c=next((r for r in cs if r['campaign_id']==cid),{}); ds=[r for r in daily if r['campaign_id']==cid]
        m={k:sum(float(r.get(k,0) or 0) for r in ds) for k in ['impressions','clicks','reported_reach','landing_page_sessions','registration_starts','marketing_spend_inr']}
        m.update(id=cid,name=c.get('campaign_name','Unattributed'),owner=c.get('owner_name','Unassigned'),channel=c.get('channel','unknown'),identified=sum(r['first_campaign_id']==cid for r in p.values()) if cid!='unattributed' else sum(not r['first_campaign_id'] for r in p.values()),registrations=sum(source(pid)==cid for pid in first),confirmed=sum(source(pid)==cid for pid in confirmed),attendees=sum(source(pid)==cid for pid in att),registered_attendees=sum(source(pid)==cid for pid in att if pid in first))
        campaigns.append(m)
    return dict(date=date,identified=len(p),engaged=len(eng),registrations=len(first),confirmed=len(confirmed),attendees=len(att),registered_attendees=len(set(first)&set(att)),spend=sum(r['marketing_spend_inr'] for r in daily),target=target,campaigns=campaigns)
if __name__=='__main__':
 d=read_xlsx(Path(__file__).parent/'data/Attendee Dataset.xlsx'); print({k:len(v) for k,v in d.items()}); print(json.dumps(snapshot(d),indent=2)); print('statuses',collections.Counter(r['status'] for r in d['Registration History']));print('check',collections.Counter((r['result'],r['verification']) for r in d['Check-ins']))
