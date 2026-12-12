"""Local descriptive OD diagnostics. No scores, causal claims or individual assessment."""
from collections import Counter, defaultdict
from statistics import median


def profile(s, department='', sub_department=''):
    all_roles=s['roles']; ids={r['role_id']:r for r in all_roles}
    rows=[r for r in all_roles if (not department or r['department']==department) and (not sub_department or r.get('sub_department','')==sub_department)]
    managers=[r for r in rows if r['span']>0]; spans=[r['span'] for r in managers]
    occupied=sum(r['status']=='occupied' for r in rows)
    # Span is the full manager's span, even when the manager has reports outside the selected unit.
    counts=Counter(r['span_flag'] for r in managers)
    priority=[r for r in rows if str(r.get('business_priority') or '').strip()]
    groups=defaultdict(list)
    for r in rows:groups[r['department']].append(r)
    units=[]
    for name,rs in sorted(groups.items()):
        ms=[r for r in rs if r['span']>0]
        units.append({'department':name,'positions':len(rs),'occupied':sum(r['status']=='occupied' for r in rs),'managers':len(ms),'flags':sum(r['span_flag'] in ('High','Low') for r in ms),'max_level':max(r['depth'] for r in rs),'priority_documented':sum(bool(str(r.get('business_priority') or '').strip()) for r in rs)})
    layer_counts=Counter(r['depth'] for r in rows); layer_mgr=Counter(r['depth'] for r in managers)
    boundaries=[r for r in rows if r.get('reports_to') in ids and ids[r['reports_to']]['department']!=r['department']]
    review=[]
    for key,n,why in [('High span',counts['High'],'Check workload, decision authority and support; the threshold is not a universal standard.'),('Low span',counts['Low'],'Review specialised work, coordination needs and managerial remit.'),('Single-report managers',sum(x==1 for x in spans),'Check whether the layer is justified by accountability or specialist requirements.'),('Cross-department reporting',len(boundaries),'Clarify functional accountability and interfaces; these links may be intentional.'),('Missing stated priority',len(rows)-len(priority),'Document business priorities before judging strategic alignment.')]:
        if n:review.append({'indicator':key,'count':n,'review':why})
    return {'scope':{'department':department,'sub_department':sub_department},'positions':len(rows),'occupied':occupied,'vacancies':len(rows)-occupied,'managers':len(managers),'manager_share':round(100*len(managers)/len(rows),2) if rows else None,'median_span':median(spans) if spans else None,'max_span':max(spans) if spans else None,'average_span':round(sum(spans)/len(spans),2) if spans else None,'min_level':min(layer_counts) if rows else None,'max_level':max(layer_counts) if rows else None,'span_bands':{'below':counts['Low'],'within':len(managers)-counts['Low']-counts['High'],'above':counts['High']},'layers':[{'level':l,'positions':n,'managers':layer_mgr[l]} for l,n in sorted(layer_counts.items())],'single_report_managers':sum(x==1 for x in spans),'cross_department_lines':len(boundaries),'priority_coverage':{'documented':len(priority),'missing':len(rows)-len(priority),'percent':round(100*len(priority)/len(rows),2) if rows else None},'units':units,'review':review,'limitations':['Structure and strategy lens (Galbraith Star Model); processes, rewards and people are not assessed.','Priority coverage measures documentation only, not strategic fit.','No workload, cost, decision latency or individual performance conclusions can be drawn.','Levels are absolute within the full organisation; spans include all direct reports.']}


def impact(before,after):
    b=profile(before); a=profile(after); bi={r['role_id']:r for r in before['roles']}; ai={r['role_id']:r for r in after['roles']}
    keys=('manager_share','median_span','max_span','single_report_managers','cross_department_lines','vacancies')
    metrics=[{'indicator':k,'current':b[k],'proposed':a[k],'change':round(a[k]-b[k],2) if a[k] is not None and b[k] is not None else None} for k in keys]
    bu={r['department']:r for r in b['units']}; au={r['department']:r for r in a['units']}; units=[]
    for name in sorted(bu.keys()|au.keys()):
        current=bu.get(name,{}); proposed=au.get(name,{})
        fields=('positions','occupied','managers','flags','max_level','priority_documented')
        if any(current.get(k,0)!=proposed.get(k,0) for k in fields):units.append({'department':name,'current':{k:current.get(k,0) for k in fields},'proposed':{k:proposed.get(k,0) for k in fields}})
    common=bi.keys()&ai.keys(); changed_spans=sum(bi[k]['span']!=ai[k]['span'] for k in common)
    new_flags=sum(ai[k]['span_flag'] in ('High','Low') and bi[k]['span_flag'] not in ('High','Low') for k in common)+sum(ai[k]['span_flag'] in ('High','Low') for k in ai.keys()-bi.keys())
    resolved=sum(bi[k]['span_flag'] in ('High','Low') and ai[k]['span_flag'] not in ('High','Low') for k in common)
    return {'metrics':metrics,'before_span_bands':b['span_bands'],'after_span_bands':a['span_bands'],'before_layers':b['layers'],'after_layers':a['layers'],'priority_coverage':{'current':b['priority_coverage'],'proposed':a['priority_coverage']},'affected_units':units,'reporting_changes':sum(bi[k]['reports_to']!=ai[k]['reports_to'] for k in common),'level_changes':sum(bi[k]['depth']!=ai[k]['depth'] for k in common),'changed_spans':changed_spans,'new_flags':new_flags,'resolved_flags':resolved,'limitations':a['limitations']}
