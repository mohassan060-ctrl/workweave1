"""Descriptive evidence only: no employee-level prediction or causal inference."""
from datetime import date

def period_days(r):
    try:return (date.fromisoformat(r['period_end'])-date.fromisoformat(r['period_start'])).days+1
    except (KeyError,TypeError,ValueError):return None

def insights(a):
    result=[]
    periods=[r for r in a['trends'] if r['complete'] and r['retention'] is not None and (r.get('average_headcount') or 0)>=10]
    if len(periods)>=2:
        periods.sort(key=lambda r:r.get('period_start',''))
        first,last=periods[0],periods[-1]
        durations=[period_days(r) for r in periods]
        if all(d is not None for d in durations) and max(durations)-min(durations)>3:
            result.append({'title':'Historical comparability','detail':'Complete historical periods have different lengths. Compare like-for-like reporting intervals before interpreting changes in retention.','kind':'gap'})
        else:result.append({'title':'Historical change','detail':f"Retention moved from {first['retention']:.1f}% to {last['retention']:.1f}% across {len(periods)} complete assessed periods ({last['retention']-first['retention']:+.1f} percentage points). Compare period lengths before interpreting.",'kind':'observation'})
    for key,title in [('separation_reason','Reported exit reasons'),('tenure','Tenure at departure')]:
        rows=[r for r in a['breakdowns'].get(key,[]) if r['label'] not in ('Other / suppressed groups','Unknown','Not supplied','Other / unknown')]
        if rows:
            top=max(rows,key=lambda r:r['count']); result.append({'title':title,'detail':f"Largest publishable category: {top['label']} ({top['count']} recorded departures). This is a count, not a risk rate or verified cause.",'kind':'observation'})
    if not result:result.append({'title':'Evidence gap','detail':'Insufficient publishable historical or separation evidence. Investigate with validated HR records and employee feedback before attributing causes.','kind':'gap'})
    return result
