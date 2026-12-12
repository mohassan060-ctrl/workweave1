from retention_insights import insights

def test_no_evidence():
    assert insights({'trends':[], 'breakdowns':{}})[0]['kind']=='gap'

def test_publishable_evidence_only():
    a={'trends':[{'complete':True,'retention':90,'average_headcount':20},{'complete':False,'retention':0,'average_headcount':20},{'complete':True,'retention':85,'average_headcount':20}], 'breakdowns':{'separation_reason':[{'label':'Other / suppressed groups','count':20},{'label':'Workload','count':5}]}}
    r=insights(a)
    assert '-5.0 percentage points' in r[0]['detail']
    assert 'Workload (5 recorded departures)' in r[1]['detail']

def test_unequal_intervals_not_compared():
    a={'trends':[{'period_start':'2025-01-01','period_end':'2025-01-31','complete':True,'retention':90,'average_headcount':20},{'period_start':'2025-02-01','period_end':'2025-04-30','complete':True,'retention':85,'average_headcount':20}], 'breakdowns':{}}
    assert insights(a)[0]['title']=='Historical comparability'
    assert insights(a)[0]['kind']=='gap'
