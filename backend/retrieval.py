"""Local retrieval for governed generation. No external embedding service or model calls."""
import re
from collections import Counter

# Small authored reference library, not third-party documents or invented company policy.
NOTES=[
 ('OD-01','Centre of excellence','centre center excellence coe expertise standards capability governance shared services','A centre of excellence may set standards, build capability, provide specialist advice or deliver shared services. Clarify its mandate, service catalogue, funding, decision rights and interfaces with operating teams before choosing its reporting line.'),
 ('OD-02','Spans and layers','span layers flatten delayer rightsize rightsizing reporting hierarchy','Review spans against work complexity, autonomy and managerial remit. Narrow or wide spans are investigation signals, not proof of inefficiency. Compare levels and reporting lines with the current baseline.'),
 ('OD-03','Strategic alignment','strategy structure expansion regional centralisation decentralisation consolidate restructure','Use strategy and structure as the starting design lens. Compare centralised, decentralised or hybrid arrangements against stated objectives. Processes, rewards, people, workload and costs require additional evidence.'),
 ('OD-04','Implementation','change implementation redesign transition accountability governance department','Specify mandate, job descriptions, decision rights, cross-functional interfaces, stakeholder consultation, transition risks and review measures. New positions need budget and authorisation.'),
 ('RET-01','Retention diagnosis','retention turnover attrition exits departure leavers','Separate measured rates from reported exit reasons and hypotheses. Compare comparable periods, departure volumes and available denominators. Do not infer causal drivers from descriptive data.'),
 ('RET-02','Retention strategy','retention strategy intervention career compensation workload business','Tie proposed actions to business priorities and diagnostic evidence. Specify owner, timing, success measures and evidence gaps. Investigate before committing to interventions where evidence is weak.'),
 ('HR-01','Workforce planning','workforce planning succession talent skill capacity job architecture','Assess demand, existing capacity and capability gaps against the business plan. Validate assumptions and distinguish planning scenarios from employment decisions.')]
def words(s):return set(re.findall(r'[a-z0-9]+',str(s).casefold()))
def reference_notes(question,context):
    q=words(question); ranked=[]
    for i,(id,title,tags,body) in enumerate(NOTES):
        score=len(q & words(tags+' '+title))
        if score:ranked.append((score,i,{'id':id,'title':title,'text':body,'source':'WorkWeave local design guidance (not company evidence)'}))
    if context=='retention':
        # Retention methodology is always relevant, even for short contextual follow-ups.
        ranked=[(score+20 if v['id'].startswith('RET-') else score,i,v) for score,i,v in ranked]
        present={v['id'] for _,_,v in ranked}
        for i,(id,title,tags,body) in enumerate(NOTES):
            if id.startswith('RET-') and id not in present:ranked.append((20,i,{'id':id,'title':title,'text':body,'source':'WorkWeave local design guidance (not company evidence)'}))
    return [v for _,_,v in sorted(ranked,key=lambda x:(-x[0],x[1]))[:4]]

def role_evidence(roles,question,department='',sub_department='',full=False):
    """Retrieve matched departments plus reporting ancestors and direct reports; full graph for redesign."""
    from masking import role_aliases
    ids={r['role_id']:r for r in roles}; aliases=role_aliases(roles)
    def matches(s):return bool(s and re.search(r'(?<!\w)'+re.escape(str(s).casefold())+r'(?!\w)',question.casefold()))
    chosen={rid for rid,r in ids.items() if (department and r['department']==department and (not sub_department or r.get('sub_department')==sub_department)) or any(matches(r.get(k)) for k in ('department','sub_department','job_title'))}
    if full or not chosen:chosen=set(ids)
    else:
        initial=set(chosen);chosen.update(rid for rid,r in ids.items() if r.get('reports_to') in initial)
        for rid in list(chosen):
            parent=ids[rid].get('reports_to');seen=set()
            while parent in ids and parent not in seen:
                seen.add(parent);chosen.add(parent);parent=ids[parent].get('reports_to')
    fields=('job_title','department','sub_department','status','depth','span','span_flag')
    return {'source':'Current validated position hierarchy','scope':'Full graph' if len(chosen)==len(ids) else 'Matched roles, direct reports and reporting ancestors','included_positions':len(chosen),'total_positions':len(ids),'roles':[{**{k:r.get(k) for k in fields},'role_id':aliases[rid],'reports_to':aliases.get(r.get('reports_to'),'')} for rid,r in ids.items() if rid in chosen]}


def check_private_text(roles,*values):
    """Block known direct identifiers in free-text requests before external calls."""
    from governance import Blocked,event
    import json
    text=json.dumps(values,ensure_ascii=False).casefold()
    if any(re.search(r'(?<!\w)'+re.escape(str(r.get(k)).casefold())+r'(?!\w)',text) for r in roles for k in ('employee_name','work_email') if r.get(k) and len(str(r[k]))>=5):
        event('guardrail','context','employee identifier blocked')
        raise Blocked('Remove employee names and work emails from AI requests or shared context. Use position titles or departments instead.')


def retention_focus(roles,question,department='',sub_department=''):
    """Respect explicit filters; otherwise use a uniquely named department, never guess."""
    if department:return department,sub_department
    departments={r['department'] for r in roles if r.get('department')}
    matches=[d for d in departments if re.search(r'(?<!\w)'+re.escape(d.casefold())+r'(?!\w)',question.casefold())]
    if len(matches)!=1:return '', ''
    d=matches[0]
    subs={r.get('sub_department') for r in roles if r['department']==d and r.get('sub_department')}
    hits=[u for u in subs if re.search(r'(?<!\w)'+re.escape(u.casefold())+r'(?!\w)',question.casefold())]
    return d,hits[0] if len(hits)==1 else ''
