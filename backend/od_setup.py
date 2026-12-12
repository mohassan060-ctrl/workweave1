"""Guided, local-only completion of a confirmed redesign draft."""
from copy import deepcopy
from pydantic import BaseModel, ConfigDict, Field
from redesign import Change, NewRole, Proposal, apply_patch, compare, fingerprint
import design_session as ds

class SetupRequest(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    revision:int=Field(ge=1)
    confirm:bool
    changes:list[Change]=Field(default_factory=list,max_length=200)
    additions:list[NewRole]=Field(default_factory=list,max_length=50)


def mark_setup(p,previous):
    """Ask about the latest applied revision, not every historical change."""
    current=p['proposed_roles']
    diff=compare(previous,current,p['low'],p['high'])['changes']
    fields={'new vacant position','job_title','department','sub_department','reports_to'}
    diff=[d for d in diff if d['field'] in fields]
    if not diff:
        p.pop('setup',None);return
    idx={r['role_id']:r for r in current}
    old={r['role_id']:r for r in previous}
    previous_units={(r['department'],r.get('sub_department','')) for r in previous}
    previous_departments={r['department'] for r in previous}
    changed_ids=list(dict.fromkeys(d['role_id'] for d in diff))
    units={}
    for rid in changed_ids:
        r=idx[rid];key=(r['department'],r.get('sub_department',''))
        units[key]={'department':key[0],'sub_department':key[1],'is_new':key[0] not in previous_departments or bool(key[1] and key not in previous_units)}
    for key,u in units.items():
        matching=[r for r in current if (r['department'],r.get('sub_department',''))==key]
        # A department without subdepartments is a single exact group, not a duplicated total.
        u.update(positions=len(matching),occupied=sum(r['status']=='occupied' for r in matching),vacant=sum(r['status']=='vacant' for r in matching))
    p['setup']={'status':'pending','revision':p.get('revision',1),'changes':diff,'role_ids':changed_ids,'units':sorted(units.values(),key=lambda u:(not u['is_new'],u['department'],u['sub_department']))}


def complete_setup(p,q):
    setup=p.get('setup') or {}
    if setup.get('status')!='pending' or setup.get('revision')!=p.get('revision',1):raise ValueError('There is no pending setup for this revision. Reopen the latest draft.')
    if not q.confirm:raise ValueError('Confirm the setup review before completing it.')
    metadata=deepcopy(p['proposal'])
    patch=Proposal(rationale='User-confirmed guided setup',changes=q.changes,additions=q.additions)
    target=apply_patch(p['proposed_roles'],patch,p['low'],p['high'])
    if fingerprint(target)!=fingerprint(p['proposed_roles']):
        reasons=[{'role_id':r.role_id,'reason':'HR-confirmed guided setup of staffing, role details or reporting.','implementation':'Confirm responsibilities and any appointments before implementing in the live organisation.'} for r in q.changes+q.additions]
        metadata['change_reasons']=[r for r in metadata.get('change_reasons',[]) if r['role_id'] not in {x['role_id'] for x in reasons}]+reasons
        metadata['limitations']=(metadata.get('limitations',[])+['Guided setup updated the draft. Earlier AI benefits and assumptions require review against the completed structure.'])[-20:]
        proposal=ds.composed(p['baseline_roles'],target,metadata,p['proposal'])
        ds.commit(p,proposal,'HR completed guided redesign setup')
    p['setup']={**setup,'status':'complete','revision':p.get('revision',1),'added_positions':len(q.additions),'edited_positions':len(q.changes)}
    return p

class ConversationStep(BaseModel):
    revision:int=Field(ge=1)
    message:str=Field(min_length=1,max_length=500)


def start_chat(p):
    # Always use the cumulative baseline diff, even after several exploratory revisions.
    mark_setup(p,p['baseline_roles'])
    plan=p.get('setup')
    if not plan:raise ValueError('Apply a structural change before implementing the redesign.')
    plan['chat']={'stage':'review','unit':0,'remaining':0,'additions':[],'changes':[],'units':[u for u in plan['units'] if u['is_new'] or any(d['field']=='new vacant position' and any(r['role_id']==d['role_id'] and r['department']==u['department'] and r.get('sub_department','')==u['sub_department'] for r in p['proposed_roles']) for d in plan['changes'])]}
    return chat_question(p)


def chat_question(p):
    plan=p['setup']; c=plan['chat']; stage=c['stage']; units=c['units']; u=units[c['unit']] if c['unit']<len(units) else None
    label=(u['department']+(' / '+u['sub_department'] if u['sub_department'] else '')) if u else ''
    roles=p['proposed_roles']+c['additions']; options=[]
    if stage=='review':
        fields={d['field'] for d in plan['changes']}; labels=[label for key,label in [('job_title','role titles'),('department','department assignments'),('sub_department','subdepartment assignments'),('reports_to','reporting relationships'),('new vacant position','new vacant roles')] if key in fields]; text=f"Let's finalise the proposed redesign. There are {len(plan['role_ids'])} affected roles. Please review the chart: are the proposed {', '.join(labels)} correct? Return to exploration if any details need changing."
        options=['Yes, review staffing','Continue exploring']
    elif stage=='count':
        text=f"{label} currently has {u['positions']} proposed positions ({u['occupied']} occupied, {u['vacant']} vacant). How many additional vacant positions should be created? Enter a number from 0 to 50."
        options=['0','1','2','3','5']
    elif stage=='title':
        text=f"What is the job title for the next new position in {label}? ({c['remaining']} remaining in this unit.)"
    elif stage=='manager':
        text=f"Who should {c['title']} report to? Select a suggested reporting role or enter any existing or newly added role ID."
        same=[r for r in roles if r['department']==u['department'] and (not u['sub_department'] or r.get('sub_department','')==u['sub_department'])]
        choices=(same+[r for r in roles if r['department']==u['department']]+[r for r in roles if not r['reports_to']]);seen=set()
        options=[r['role_id']+' — '+r['job_title'] for r in choices if not (r['role_id'] in seen or seen.add(r['role_id']))][:12]
    elif stage=='transfer':
        text=f"Should any existing positions move into {label}? Enter a role ID to transfer, or choose No more transfers. Occupancy is preserved."
        options=['No more transfers']
    elif stage=='transfer_manager':
        text=f"Who should the transferred role {c['transfer_id']} report to? Enter a role ID or keep its existing reporting line."
        options=['Keep existing reporting line']+[r['role_id']+' — '+r['job_title'] for r in roles if r['department']==u['department'] and r['role_id']!=c['transfer_id']][:10]
    else:
        text=f"The setup is ready: {len(c['additions'])} additional vacant positions and {len(c['changes'])} transfers, on top of your applied draft. Confirm to validate and incorporate these details into the proposed structure. The live organisation will not change."
        options=['Confirm implementation','Continue exploring']
    if stage not in ('review','confirm'):options.append('Continue exploring')
    return {'answer':text,'options':options,'stage':stage}


def chat_step(p,message):
    msg=message.strip(); cmd=msg.casefold().rstrip('.!')
    import re
    cmd=re.sub(r"^(?:please |i want to |we want to |let's |let us )(?=(?:implement|continue exploring|keep exploring|finalise|finalize))",'',cmd)
    plan=p.get('setup',{}); c=plan.get('chat')
    if cmd in ('continue exploring','keep exploring','explore more','cancel setup'):
        if c:plan.pop('chat',None)
        return {'answer':'We can continue exploring. Your applied draft is unchanged; tell me what you would like to revise or investigate next.','options':[],'stage':'explore'}
    if cmd in ('implement changes','implement change','implement the changes','implement this','finalise changes','finalize changes'):
        return start_chat(p) if not c else chat_question(p)
    if not c:raise ValueError('Choose Implement changes to begin the guided conversation.')
    if plan['revision']!=p.get('revision',1):raise ValueError('The draft changed. Choose Implement changes again.')
    stage=c['stage']; units=c['units']; u=units[c['unit']] if c['unit']<len(units) else None
    roles={r['role_id']:r for r in p['proposed_roles']+c['additions']}
    def role_id():
        rid=msg.split(' — ')[0].strip(); match=[k for k in roles if k.casefold()==rid.casefold()]
        if not match:raise ValueError('Choose a valid role ID from the proposed organisation.')
        return match[0]
    def next_unit():
        c['unit']+=1;c['stage']='count' if c['unit']<len(units) else 'confirm'
    if stage=='review':
        if cmd not in ('yes, review staffing','yes','yes please','correct','continue'):raise ValueError('Confirm the existing draft details or choose Continue exploring to revise them.')
        c['stage']='count' if units else 'confirm'
    elif stage=='count':
        import re
        match=re.fullmatch(r'(\d+)\s*(?:positions?|people|roles?)?',cmd)
        if not match or int(match[1])>50-len(c['additions']):raise ValueError('Enter a whole number between 0 and '+str(50-len(c['additions']))+'.')
        c['remaining']=int(match[1]);c['stage']='title' if c['remaining'] else 'transfer'
    elif stage=='title':
        if len(msg)>180:raise ValueError('Enter a role title of 180 characters or fewer.')
        c['title']=msg;c['stage']='manager'
    elif stage=='manager':
        rid=role_id();n=1
        while f'SETUP_{n}' in roles:n+=1
        c['additions'].append({'role_id':f'SETUP_{n}','job_title':c.pop('title'),'department':u['department'],'sub_department':u['sub_department'],'reports_to':rid,'status':'vacant'})
        c['remaining']-=1;c['stage']='title' if c['remaining'] else 'transfer'
    elif stage=='transfer':
        if cmd in ('no more transfers','no','none','skip'):next_unit()
        else:
            rid=role_id()
            if not roles[rid]['reports_to'] or rid in {r['role_id'] for r in c['additions']} or rid in {r['role_id'] for r in c['changes']}:raise ValueError('Choose an existing non-top role not already transferred in this setup.')
            c['transfer_id']=rid;c['stage']='transfer_manager'
    elif stage=='transfer_manager':
        rid=c['transfer_id'];manager=roles[rid]['reports_to'] if cmd=='keep existing reporting line' else role_id()
        if rid==manager:raise ValueError('A role cannot report to itself.')
        change={'role_id':rid,'department':u['department'],'sub_department':u['sub_department'],'reports_to':manager}
        # Validate each transfer before advancing the conversational setup.
        patch=Proposal(rationale='Validate staged staffing',changes=[Change.model_validate(r) for r in c['changes']+[change]],additions=[NewRole.model_validate({k:v for k,v in r.items() if k!='status'}) for r in c['additions']])
        apply_patch(p['proposed_roles'],patch,p['low'],p['high'])
        c['changes'].append(change);c.pop('transfer_id');c['stage']='transfer'
    elif stage=='confirm':
        if cmd not in ('confirm implementation','confirm','yes','yes, implement'):raise ValueError('Confirm implementation or continue exploring.')
        q=SetupRequest(revision=p.get('revision',1),confirm=True,changes=[Change.model_validate(r) for r in c['changes']],additions=[NewRole.model_validate({k:v for k,v in r.items() if k!='status'}) for r in c['additions']])
        complete_setup(p,q);p['setup'].pop('chat',None)
        return {'answer':'Changes successfully incorporated into the proposed structure. The current organisation remains unchanged. You can review Structural Impact or download the executive report.','options':[],'stage':'complete'}
    return chat_question(p)
