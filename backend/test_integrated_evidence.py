from integrated_evidence import joined
from engine import structure

def test_join_scope_and_draft():
    def role(i,d):return dict(role_id=str(i),department=d,sub_department='',job_title='Role',status='occupied',reports_to='',business_priority='')
    # Use a precomputed validated graph to isolate the evidence join.
    def graph(n):return {'roles':[dict(role(i,'Sales'),depth=1,span=0,span_flag='') for i in range(n)]}
    snap={'current':[dict(department='Sales',retention=76,average_headcount=25,leavers=6),dict(department='Small',retention=50,average_headcount=4),dict(department='Unmatched',retention=90,average_headcount=20)],'threshold':85,'scope':{}}
    out=joined(graph(25),snap,graph(26));r=out['matched_units']
    assert len(r)==1 and r[0]['live_structure']['positions']==25 and r[0]['draft_structure']['positions']==26
    assert r[0]['retention']['retention']==76 and 'retention' not in r[0]['draft_structure']
    assert 'draft_structure' not in joined(graph(25),snap)['matched_units'][0]
