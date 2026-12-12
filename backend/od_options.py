"""Local alternative comparison and structural review signals (not causal findings)."""
from collections import defaultdict
from math import isfinite
from engine import structure


def review(s):
    groups=defaultdict(list)
    for r in s['roles']:
        title=' '.join(r['job_title'].casefold().split())
        groups[(r['department'],r.get('sub_department',''),title)].append(r)
    departments={r['role_id']:r['department'] for r in s['roles']}
    repeated=[{'department':k[0],'subdepartment':k[1],'title':rs[0]['job_title'],'positions':len(rs)} for k,rs in groups.items() if len(rs)>1]
    return {'single_report_managers':sum(r['span']==1 for r in s['roles']), 'cross_department_lines':sum(1 for r in s['roles'] if r['reports_to'] and r['department']!=departments.get(r['reports_to'])), 'repeated_titles':sorted(repeated,key=lambda r:(-r['positions'],r['department'],r['title']))[:50], 'note':'Repeated titles may be intentional staffing; responsibilities and workload are needed to assess duplication.'}

def compare_options(a,b):
    if a['baseline_hash']!=b['baseline_hash'] or a['source']!=b['source'] or a['baseline_roles']!=b['baseline_roles']:
        raise ValueError('Options must share the same saved baseline.')
    # Use selected option thresholds consistently for both alternatives.
    low,high=a['low'],a['high']
    def metrics(p):
        s=structure(p['proposed_roles'],low,high)
        m=dict(s['metrics']);m['vacancies']=m['positions']-m['headcount'];m['single_report_managers']=sum(r['span']==1 for r in s['roles']);return m
    baseline=metrics({'proposed_roles':a['baseline_roles']});x,y=metrics(a),metrics(b)
    return {'baseline':baseline,'selected':x,'alternative':y,'thresholds':[low,high],'selected_revision':a.get('revision',1),'alternative_revision':b.get('revision',1),'alternative_title':b['question']}

def estimated_cost(before,after,monthly,one_off):
    if not all(isfinite(v) and 0<=v<=1e12 for v in (monthly,one_off)):raise ValueError('Enter finite, non-negative assumptions.')
    old={r['role_id'] for r in before};n=sum(r['role_id'] not in old and r['status']=='vacant' for r in after)
    return {'new_vacancies':n,'monthly_increment':round(n*monthly,2),'annual_increment':round(12*n*monthly,2),'one_off':round(n*one_off,2),'first_year':round(n*(12*monthly+one_off),2),'note':'Illustrative full-year incremental cost if every new vacancy is filled. Excludes existing vacancies, transfers, salary changes and savings.'}
