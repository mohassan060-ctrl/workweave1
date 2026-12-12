"""Join publishable retention evidence to live structure; never estimate causal effects."""
from advanced_od import profile
from retention_centre import MIN_GROUP

FIELDS=('positions','occupied','vacancies','managers','average_span','max_level','single_report_managers','cross_department_lines','span_bands')

def joined(structure, snapshot, proposed=None):
    rows=[]
    for r in snapshot['current']:
        if r.get('small_group') or r.get('retention') is None or (r.get('average_headcount') or 0)<MIN_GROUP:continue
        d,u=r['department'],r.get('sub_department') or ''
        p=profile(structure,d,u)
        if not p['positions']:continue
        row={'department':d,'sub_department':u,'retention':{k:r.get(k) for k in ('retention','leavers','average_headcount','gap_pp','status')},'live_structure':{k:p[k] for k in FIELDS}}
        if proposed is not None:
            a=profile(proposed,d,u)
            row['draft_structure']={k:a[k] for k in FIELDS}
        rows.append(row)
    return {'matched_units':rows,'threshold':snapshot['threshold'],'scope':snapshot['scope'],'notes':['Exact department and subdepartment match only; renamed or newly created units have no inferred retention history.','Current retention snapshot and live structure may refer to different periods; positions are not historical headcount.','Draft metrics are hypothetical; no future retention rate or causal effect is estimated.','Small or invalid retention groups and unmatched units are omitted. Span flags are review signals, not proof of a problem.']}
