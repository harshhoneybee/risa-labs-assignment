"""Deterministic, data-grounded fallback; not a generative AI model."""
import re

def offline_answer(question, m, s, history=()):
    q=question.lower().strip()
    campaigns=[c for c in m['campaigns'] if c['id']!='unattributed']
    def money(v): return f'₹{v:,.2f}'
    def ratio(a,b): return f'{a/b:.1%}' if b else 'undefined (zero denominator)'
    def result(msg,task=None): return {'answer':f'Local analyst · {m["date"]}\n{msg}', 'task':task, 'mode':'deterministic'}
    aliases={'paid social':['paid social','paid ads'],'creator partners':['creator','influencer'],'campus ambassadors':['ambassador'],'college partnerships':['college partner'],'student referrals':['referral'],'organic search':['organic'],'community groups':['community']}
    selected=[c for c in campaigns if c['name'].lower() in q or c['id'].lower() in q or any(a in q for a in aliases.get(c['name'].lower(),[]))]
    if not selected and history and re.search(r'\b(it|that|them|this|their)\b',q):
        previous=(history[-1].get('question','')+' '+history[-1].get('answer','')).lower()
        selected=sorted([c for c in campaigns if c['name'].lower() in previous],key=lambda c:previous.find(c['name'].lower()))[:1]
    if re.search(r'\b(income|salary|age|gender|phone|email|weather|profit|revenue|ticket price|causal|why exactly)\b',q):
        return result('The current snapshot does not contain the requested evidence. I cannot infer that from campaign attribution or attendance aggregates.')
    if re.search(r'\b(create|propose|add|assign)\b',q) and 'task' in q:
        if not selected:
            selected=sorted([c for c in campaigns if c['attendees'] and c['marketing_spend_inr']>0],key=lambda c:c['marketing_spend_inr']/c['attendees'],reverse=True)[:1]
        if not selected:return result('There is no campaign with nonzero attributed attendance in this snapshot. Select a campaign to investigate.')
        c=selected[0];title='Investigate acquisition efficiency: '+c['name']
        return result('Proposed task; no change has been saved. Check spend, attributed registrations and attendance; validate a test before reallocating budget.',{'title':title,'owner':c['owner'],'deadline':'','status':'To do'})
    if re.search(r'\b(move|shift|reallocat\w*|transfer)\b',q) and len(selected)==2:
        match=re.search(r'(?:₹|inr|rs\.?|rupees)?\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lac)?',q)
        if not match:return result('Specify the amount and two campaigns in the order from source to destination.')
        amount=float(match[1].replace(',',''))*({'k':1000,'lakh':100000,'lac':100000}.get(match[2],1)); ordered=sorted(selected,key=lambda c:min([q.find(a) for a in [c['name'].lower(),*aliases.get(c['name'].lower(),[])] if a in q] or [9999])); a,b=ordered
        if not all(c['marketing_spend_inr']>0 for c in (a,b)):return result('Historical spend is zero for one campaign; the efficiency estimate is unavailable.')
        if amount>a['scenario_spend']:return result('The transfer exceeds the source campaign scenario spend.')
        delta=amount*(b['attendees']/b['marketing_spend_inr']-a['attendees']/a['marketing_spend_inr'])
        return result(f'{money(amount)} from {a["name"]} to {b["name"]}: modeled net {delta:+,.0f} attendees using historical average attributed attendees per rupee. Assumes constant marginal efficiency, no overlap or saturation. Not a causal estimate; nothing has been changed.')
    if re.search(r'forecast|project|stretch|base case|scenario|plan budget|capacity|overlap',q):
        p=m['plan'];return result(f'Forward plan: {p["registrations"]:,} modeled registrations and {p["attendees"]:,} projected attendees; budget {money(p["budget"])}; capacity {p["capacity"]:,}; overlap assumption {s["overlap"]:.0%}. Historical scenario-adjusted spend {money(m["scenario_spend"])}. These are assumptions, not measured outcomes.')
    if 'task' in q:
        return result(f'{len(s["tasks"])} saved tasks: '+('; '.join(f'{t["title"]} ({t["status"]})' for t in s['tasks']) or 'none'))
    if selected or re.search(r'campaign|best|worst|rank|efficient|cpa|cpr|ctr|cost per|compare',q):
        use=selected or campaigns
        if 'cpr' in q or 'cost per registration' in q: num,den,label='marketing_spend_inr','registrations','cost per registration';descending=False
        elif 'ctr' in q or 'click-through' in q: num,den,label='clicks','impressions','CTR';descending=True
        elif 'show-up' in q or 'show up' in q: num,den,label='registered_attendees','registrations','show-up rate';descending=True
        else:num,den,label='marketing_spend_inr','attendees','cost per attributed attendee';descending=False
        ranked=sorted([c for c in use if c[den]],key=lambda c:c[num]/c[den],reverse=descending)
        if not ranked:return result('No eligible denominator for that comparison at this date.')
        if 'worst' in q or 'least efficient' in q:ranked=ranked[::-1]
        lines=[]
        for c in ranked:
            val=ratio(c[num],c[den]) if descending else money(c[num]/c[den]); lines.append(f'{c["name"]}: {val} ({c[num]:,.0f} / {c[den]:,}); spend {money(c["marketing_spend_inr"])}; registrations {c["registrations"]:,}; attendees {c["attendees"]:,}.')
        return result(label+' ranking (historical actuals):\n'+'\n'.join(lines)+'\nAttribution is descriptive; test incrementality before scaling.')
    if re.search(r'\b(target|goal|budget|spend|funnel|drop.off|attend\w*|registr\w*|conversion|walk.in|overview|summary|performance|show.up)\b',q):
        t=m['target'];return result(f'Identified {m["identified"]:,} / goal {t.get("identified_external_people_goal","unknown")}; registrations {m["registrations"]:,} / goal {t.get("registration_goal","unknown")}; verified external attendees {m["attendees"]:,} / goal {t.get("unique_external_visitors_goal","unknown")}. Registered show-up {ratio(m["registered_attendees"],m["registrations"])}; walk-ins {m["attendees"]-m["registered_attendees"]:,}. Actual spend {money(m["spend"])} / budget {money(t.get("marketing_budget_inr",0))}; overall attendance cost {money(m["spend"]/m["attendees"]) if m["attendees"] else "undefined"}.')
    return result('I cannot reliably interpret that question in local mode. Try a campaign name, CPA/CPR/CTR ranking, show-up, funnel, target, forecast, a two-campaign budget transfer, or a task proposal. Gemini enables broader language understanding when configured.')
