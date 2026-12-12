"""Versioned scenario operations. All mutations operate on a draft, never live HR data."""
from copy import deepcopy
from redesign import Proposal, apply_patch, compare

EDIT_FIELDS=('job_title','department','sub_department','reports_to','secondary_reports_to','business_priority')

def composed(baseline,target,metadata,prior=None):
    """Rebuild a patch relative to the immutable original baseline."""
    baseline_ids={r['role_id']:r for r in baseline}; target_ids={r['role_id']:r for r in target}
    removals=sorted(baseline_ids.keys()-target_ids.keys())
    if any(baseline_ids[r]['status']!='vacant' for r in removals):raise ValueError('Occupied positions cannot be removed.')
    changes=[]; additions=[]
    for rid,r in target_ids.items():
        old=baseline_ids.get(rid)
        if old is None:
            if r['status']!='vacant':raise ValueError('New roles must be vacant.')
            additions.append({'role_id':rid,**{k:r.get(k,'') for k in EDIT_FIELDS}})
        else:
            if r['status']!=old['status']:raise ValueError('Occupancy cannot be changed.')
            delta={k:r.get(k,'') for k in EDIT_FIELDS if old.get(k,'')!=r.get(k,'')}
            if delta:changes.append({'role_id':rid,**delta})
    ids={r['role_id'] for r in changes+additions}|set(removals)
    reasons={r['role_id']:r for r in (prior or {}).get('change_reasons',[])}
    reasons.update({r['role_id']:r for r in metadata.get('change_reasons',[])})
    constraints=deepcopy((prior or {}).get('constraints',{}))
    if constraints.pop('preserve_position_count',False):constraints['exact_positions']=len(baseline)
    incoming=deepcopy(metadata.get('constraints',{}))
    # A revision's preserve-count rule is relative to its input draft, not the original baseline.
    if prior is not None and incoming.pop('preserve_position_count',False):incoming['exact_positions']=len(target)
    constraints.update({k:v for k,v in incoming.items() if v is not None and v is not False})
    return Proposal.model_validate({**metadata,'constraints':constraints,'changes':changes,'additions':additions,'removals':removals,'change_reasons':[v for k,v in reasons.items() if k in ids]})

def snapshot(p):
    return {k:deepcopy(p.get(k)) for k in ('proposal','proposed_roles','reviewed_roles','revision_note','design_principles','constraint_policy_version')}

def commit(p,proposal,note,reviewed=None):
    proposed=apply_patch(p['baseline_roles'],proposal,p['low'],p['high'])
    p['undo']=(p.get('undo',[])+[snapshot(p)])[-20:];p['redo']=[]
    p['proposal']=proposal.model_dump();p['proposed_roles']=proposed;p['revision']=p.get('revision',1)+1
    p['revision_note']=note;p['reviewed_roles']=reviewed or []
    p['revision_log']=(p.get('revision_log',[])+[{'revision':p['revision'],'note':note}])[-100:]
    return p

def travel(p,direction):
    other='redo' if direction=='undo' else 'undo';stack=p.get(direction,[])
    if not stack:raise ValueError('No revision available.')
    p[other]=(p.get(other,[])+[snapshot(p)])[-20:];state=stack.pop();p.update(state)
    p['revision']=p.get('revision',1)+1;p['revision_note']=direction.title()+' to saved draft state'
    p['revision_log']=(p.get('revision_log',[])+[{'revision':p['revision'],'note':p['revision_note']}])[-100:]
    return p

def role_action(p,kind,rid,manager=''):
    target=deepcopy(p['proposed_roles']);idx={r['role_id']:r for r in target};base={r['role_id']:r for r in p['baseline_roles']}
    if rid not in idx and not (kind in ('accept','reject') and rid in base):raise ValueError('Unknown proposed role.')
    metadata=deepcopy(p['proposal']);reviewed=list(p.get('reviewed_roles') or [])
    if kind=='accept':
        if rid not in {x['role_id'] for x in compare(p['baseline_roles'],target,p['low'],p['high'])['changes']}:raise ValueError('Role has no proposed change.')
        reviewed=list(dict.fromkeys(reviewed+[rid]));note='Accepted role changes: '+rid
    elif kind=='reject':
        if rid in base:
            if rid not in idx:target.append(deepcopy(base[rid]))
            else:target=[deepcopy(base[rid]) if r['role_id']==rid else r for r in target]
        else:target=[r for r in target if r['role_id']!=rid]
        reviewed=[];note='Reverted role changes: '+rid
    elif kind=='remove':
        if idx[rid]['status']!='vacant' or not idx[rid]['reports_to']:raise ValueError('Only vacant non-root positions can be removed.')
        if any(r['reports_to']==rid or r.get('secondary_reports_to')==rid for r in target):raise ValueError('Reassign direct reports before removing this position.')
        target=[r for r in target if r['role_id']!=rid];reviewed=[];note='Removed vacant position: '+rid
        metadata['change_reasons']=[r for r in metadata.get('change_reasons',[]) if r['role_id']!=rid]+[{'role_id':rid,'reason':'User-requested vacancy abolition in draft.','implementation':'Review vacancy budget before implementation.'}]
    elif kind=='move':
        if not manager or manager not in idx or manager==rid:raise ValueError('Select a different valid reporting manager.')
        if not idx[rid]['reports_to']:raise ValueError('The top role must remain the top role.')
        idx[rid]['reports_to']=manager;reviewed=[];note='Manual reporting change: '+rid+' → '+manager
        metadata['change_reasons']=[r for r in metadata.get('change_reasons',[]) if r['role_id']!=rid]+[{'role_id':rid,'reason':'Manager-requested manual reporting change; review strategic fit.','implementation':'Confirm accountability and update reporting records after approval.'}]
    else:raise ValueError('Unsupported operation.')
    proposal=composed(p['baseline_roles'],target,metadata)
    if kind!='accept':
        # Earlier AI conclusions may no longer apply. Preserve as historical context, not current verified evidence.
        proposal.limitations=(proposal.limitations+['Manual revision: prior AI rationale and criteria require management re-review.'])[-20:]
    return commit(p,proposal,note,reviewed)
