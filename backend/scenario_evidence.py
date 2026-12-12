"""Canonical, locally computed scenario evidence for chart, impact and report."""
from collections import Counter

def verified_impact(d):
    b,a=d['current'],d['proposed']; old={r['role_id']:r for r in b['roles']}; new={r['role_id']:r for r in a['roles']}
    count=Counter(x['field'] for x in d['changes']); common=old.keys() & new.keys()
    def units(rs):return {(r['department'],r.get('sub_department','')) for r in rs if r.get('sub_department')}
    metrics={k:{'before':v,'after':a['metrics'][k],'delta':round(a['metrics'][k]-v,2)} for k,v in b['metrics'].items()}
    for k,x,y in [('vacancies',b['metrics']['positions']-b['metrics']['headcount'],a['metrics']['positions']-a['metrics']['headcount']),('subdepartments',len(units(old.values())),len(units(new.values()))),('functional_reporting_lines',sum(bool(r.get('secondary_reports_to')) for r in old.values()),sum(bool(r.get('secondary_reports_to')) for r in new.values()))]:metrics[k]={'before':x,'after':y,'delta':y-x}
    return {'metrics':metrics,'added_positions':len(new.keys()-old.keys()),'removed_positions':len(old.keys()-new.keys()),'affected_positions':len({x['role_id'] for x in d['changes']}),'primary_reporting_changes':count['reports_to'],'functional_reporting_changes':count['secondary_reports_to'],'reassigned_positions':sum((old[k]['department'],old[k].get('sub_department',''))!=(new[k]['department'],new[k].get('sub_department','')) for k in common),'payroll':{'status':'not_estimated','reason':'Compensation and approved cost assumptions are required.'}}
