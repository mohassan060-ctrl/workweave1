"""Retention diagnostics: descriptive evidence, never inferred causes."""
from collections import defaultdict, Counter
from engine import retention

def retention_detail(rows, threshold, roles):
    parent=retention(rows,threshold); groups=defaultdict(list)
    for r in rows:
        if r.get('sub_department'):groups[r['department']].append(r)
    children=[]
    for dept,rs in sorted(groups.items()):
        for r in retention([{**r,'department':r['sub_department'],'sub_department':''} for r in rs],threshold):
            children.append({**r,'sub_department':r['department'],'department':dept})
    valid=[r for r in parent if r['retention'] is not None]; total=sum(r['leavers'] for r in valid); avg=sum(r['average_headcount'] for r in valid)
    for r in parent+children:
        rate=r['retention']; r['gap_pp']=None if rate is None else round(rate-threshold,2)
        r['net_headcount_change']=None if r['opening_headcount'] is None or r['closing_headcount'] is None else r['closing_headcount']-r['opening_headcount']
        r['small_group']=r['average_headcount'] is not None and r['average_headcount']<10
        r['investigate']=('Missing or invalid inputs; rate not assessable.' if rate is None else 'Below the configured threshold; cause not established.' if r['alert'] else 'At or above the configured threshold; cause not assessed.')
    for r in parent:r['leaver_share']=round(100*r['leavers']/total,2) if total and r['retention'] is not None else None
    reconciliation=[]
    for r in parent:
        sub=[x for x in children if x['department']==r['department']];
        if not sub:continue
        fields=('opening_headcount','closing_headcount','leavers'); complete=all(r.get(k) is not None and all(x.get(k) is not None for x in sub) for k in fields)
        reconciliation.append({'department':r['department'],'status':'Not assessable' if not complete else 'Reconciles' if all(sum(x[k] for x in sub)==r[k] for k in fields) else 'Does not reconcile — check coverage'})
    expected={r['department'] for r in roles}; provided={r['department'] for r in parent}
    return {'summary':{'assessed':len(valid),'reported':len(parent),'weighted_retention':round(100*(1-total/avg),2) if avg else None,'assessed_leavers':total,'assessed_average_headcount':avg,'alerts':sum(r['alert'] for r in parent),'missing_departments':sorted(expected-provided),'unknown_departments':sorted(provided-expected)},'departments':parent,'subdepartments':children,'reconciliation':reconciliation}

def unit_profile(s):
    groups=defaultdict(list)
    for r in s['roles']:groups[(r['department'],r.get('sub_department') or 'Not supplied')].append(r)
    return [{'department':d,'sub_department':u,'positions':len(rs),'headcount':sum(r['status']=='occupied' for r in rs),'vacancies':sum(r['status']=='vacant' for r in rs),'managers':sum(r['span']>0 for r in rs),'span_flags':sum(r['span_flag'] in ('High','Low') for r in rs),'max_level':max(r['depth'] for r in rs)} for (d,u),rs in sorted(groups.items())]
