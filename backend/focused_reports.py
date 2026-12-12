"""Local report graphics and explicitly allowlisted external drafting evidence."""
from collections import defaultdict
import re
from PIL import Image, ImageDraw
from executive_reports import font, png, fit, NAVY, TEAL, GRAY, LIGHT

FIELDS=('job_title','department','sub_department','reports_to','secondary_reports_to')

def differences(before,after):
    b={r['role_id']:r for r in before['roles']}; a={r['role_id']:r for r in after['roles']}
    return b,a,{k for k in b.keys()|a.keys() if k not in b or k not in a or any(b[k].get(f,'')!=a[k].get(f,'') for f in FIELDS)}

def structural_summary(before, after):
    """Describe verified changes, not the requested (possibly unfulfilled) intent."""
    b,a,changed=differences(before,after)
    def unit(r):return ' / '.join(dict.fromkeys(filter(None,(r.get('department'),r.get('sub_department'))))) or 'Unassigned'
    def join(xs):
        xs=sorted(xs);return ', '.join(xs[:-1])+' and '+xs[-1] if len(xs)>1 else (xs[0] if xs else '')
    moves=defaultdict(set); sources=defaultdict(set)
    for k in b.keys() & a.keys():
        moves[unit(b[k])].add(unit(a[k]));sources[unit(a[k])].add(unit(b[k]))
    lines=[]
    department_moves=defaultdict(set);department_sources=defaultdict(set)
    for k in b.keys() & a.keys():
        old=b[k].get('department');new=a[k].get('department')
        if old and new:department_moves[old].add(new);department_sources[new].add(old)
    for old,targets in sorted(department_moves.items()):
        if len(targets)>1:lines.append(f'The proposal would restructure {old} into {join(targets)}, with distinct departmental responsibilities to be confirmed.')
    for new,origins in sorted(department_sources.items()):
        if len(origins)>1:lines.append(f'The proposal would consolidate roles from {join(origins)} into {new}.')
    for old,targets in sorted(moves.items()):
        if len(targets)>1 and '/' in old:lines.append(f'The proposed design splits roles from {old} across {join(targets)}.')
    for new,origins in sorted(sources.items()):
        if len(origins)>1:lines.append(f'The proposed design consolidates roles from {join(origins)} within {new}.')
    for old,targets in sorted(moves.items()):
        if len(targets)==1 and old not in targets:
            new=next(iter(targets))
            if len(sources[new])==1:lines.append(f'Roles currently assigned to {old} are proposed to move to {new}.')
    added=defaultdict(list);removed=defaultdict(list)
    for k in a.keys()-b.keys():added[unit(a[k])].append(a[k]['job_title'])
    for k in b.keys()-a.keys():removed[unit(b[k])].append(b[k]['job_title'])
    for label,items,verb in [('addition',added,'introduces'),('removal',removed,'removes')]:
        for u,titles in sorted(items.items()):
            lines.append(f'The proposal {verb} {len(titles)} position'+('s' if len(titles)!=1 else '')+f' in {u}, covering {join(set(titles))}.')
    def manager(index,k):return index.get(k,{}).get('job_title','no assigned manager')
    for k in sorted(b.keys() & a.keys()):
        old,new=b[k],a[k]
        if old['job_title']!=new['job_title']:lines.append(f"The {old['job_title']} position in {unit(old)} is proposed to become {new['job_title']}.")
        for field,label in [('reports_to','primary'),('secondary_reports_to','functional')]:
            if (old.get(field) or '')!=(new.get(field) or ''):
                lines.append(f"The {new['job_title']} position in {unit(new)} would change its {label} reporting from {manager(b,old.get(field))} to {manager(a,new.get(field))}.")
    return ' '.join(lines) if lines else 'No structural changes are recorded in this scenario.'

def groups(b,a,changed):
    # Group connected changed roles or roles sharing a changed reporting destination.
    remaining=set(changed)
    def links(k):return {x[k].get('reports_to') for x in (b,a) if k in x}-{None,''}
    while remaining:
        group={min(remaining)}; remaining-=group
        while True:
            parents=set().union(*(links(k) for k in group))
            added={k for k in remaining if k in parents or links(k)&(group|parents)}
            if not added:break
            group|=added;remaining-=added
        # Keep individual figures readable even for large changes.
        ordered=sorted(group,key=lambda k:(min((x[k].get('depth',0) for x in (b,a) if k in x),default=0),k))
        for i in range(0,len(ordered),4):yield set(ordered[i:i+4])

def focus_ids(b,a,group):
    # Same comparison context on both sides. No unrelated siblings or full ancestor paths.
    ids=set(group)
    for k in group:
        for index in (b,a):
            if k in index:
                for field in ('reports_to','secondary_reports_to'):
                    if index[k].get(field):ids.add(index[k][field])
    return ids

def branch_image(index,focus,changed,other,stage):
    ids=focus&index.keys();kids=defaultdict(list)
    for k in sorted(ids):
        if index[k].get('reports_to') in ids:kids[index[k]['reports_to']].append(k)
    roots=sorted(k for k in ids if index[k].get('reports_to') not in ids)
    nodes={};cursor=0
    def walk(k,level):
        nonlocal cursor
        for c in kids[k]:walk(c,level+1)
        if kids[k]:x=(nodes[kids[k][0]][0]+nodes[kids[k][-1]][0])/2
        else:x=cursor;cursor+=1
        nodes[k]=(x,level)
    for k in roots:walk(k,0)
    if not nodes:
        im=Image.new('RGB',(920,200),'white');d=ImageDraw.Draw(im);d.text((460,100),'No corresponding position in this structure',font=font(28),fill=GRAY,anchor='mm');return png(im)
    sx,sy=400,180; cols=max(1,cursor);levels=max(l for _,l in nodes.values())+1
    im=Image.new('RGB',(max(900,cols*sx+40),levels*sy+35),'white');d=ImageDraw.Draw(im); offset=(im.width-cols*sx)/2
    def pos(k):x,l=nodes[k];return offset+(x+.5)*sx,20+l*sy
    for k in nodes:
        x,y=pos(k)
        for c in kids[k]:
            xx,yy=pos(c);d.line([(x,y+125),(x,(y+125+yy)/2),(xx,(y+125+yy)/2),(xx,yy)],fill='#A4B1C3',width=4)
    for k in nodes:
        secondary=index[k].get('secondary_reports_to')
        if secondary in nodes:
            x,y=pos(k);xx,yy=pos(secondary)
            # Dashed functional link; offset from primary centreline.
            from math import hypot
            x+=100;xx+=100;y+=60;yy+=60;distance=hypot(xx-x,yy-y)
            if distance:
                for t in range(0,int(distance),20):
                    a=t/distance;b=min(t+10,distance)/distance
                    d.line([(x+(xx-x)*a,y+(yy-y)*a),(x+(xx-x)*b,y+(yy-y)*b)],fill='#4263EB',width=4)
    for k in nodes:
        x,y=pos(k);r=index[k];active=k in changed;new=k not in other
        stroke=('#B91C1C' if stage=='Current' and new else TEAL) if active else '#CBD5E1'
        bg=('#FDECEC' if stage=='Current' and new else '#E8EDFF') if active else '#F8FAFC'
        d.rounded_rectangle((x-184,y,x+184,y+125),radius=12,fill=bg,outline=stroke,width=3)
        title=str(r.get('job_title','')); words=title.split();lines=[];line='';f=font(25,True)
        for word in words:
            trial=(line+' '+word).strip()
            if line and d.textlength(trial,font=f)>340:lines.append(line);line=word
            else:line=trial
        if line:lines.append(line)
        lines=lines[:1]+[' '.join(lines[1:])] if len(lines)>2 else lines
        for j,t in enumerate(lines):d.text((x,y+24+j*29),fit(d,t,f,340),font=f,anchor='mm',fill=NAVY)
        d.text((x,y+84),fit(d,r.get('department',''),font(22),340),font=font(22),anchor='mm',fill=GRAY)
        label=('Removed' if stage=='Current' else 'Added') if new else 'Affected role' if active else 'Reporting context'
        d.text((x,y+108),label,font=font(18),anchor='mm',fill=stroke if active else GRAY)
    return png(im)

def focused_blocks(before,after):
    b,a,changed=differences(before,after)
    for i,g in enumerate(groups(b,a,changed),1):
        focus=focus_ids(b,a,g)
        yield ('image',f'Change {i} | Current structure',branch_image(b,focus,g,a,'Current'),'Affected reporting branch only. Highlighted roles are directly changed or removed.')
        yield ('image',f'Change {i} | Proposed structure',branch_image(a,focus,g,b,'Proposed'),'Affected reporting branch only. Blue identifies changed or added positions; grey is immediate reporting context; dashed blue lines are functional reporting.')

def ai_evidence(module,p):
    """No raw labels, free text, employee data, compensation or organisation name leaves here."""
    aliases={}; reverse={}
    def alias(kind,label):
        if not label:return None
        key=(kind,str(label))
        if key not in aliases:
            token=f'{kind}_{len(aliases)+1:04d}';aliases[key]=token;reverse[token]=str(label)
        return aliases[key]
    def numbers(r,keys):return {k:r.get(k) for k in keys if type(r.get(k)) in (int,float,bool) or r.get(k) is None}
    metric_keys=('positions','headcount','departments','levels','average_span','span_flags')
    if module=='od':
        if 'current' not in p:
            flags=[{'title':alias('Title',r.get('job_title')),'unit':alias('Unit',r.get('department')),'span':r.get('span'),'depth':r.get('depth'),'flag':r['span_flag']} for r in p['roles'] if r.get('span_flag') in ('High','Low')]
            return {'module':'od','current':numbers(p['metrics'],metric_keys),'span_review':flags,'proposed':None,'limits':'Current health only; span flags are screening indicators, not evidence of inefficiency.'},reverse
        b,a,changed=differences(p['current'],p['proposed'])
        def role(k):
            r=a.get(k) or b.get(k) or {};return alias('Position',k) if k else None
        def state(r):
            if not r:return None
            return {'unit':alias('Unit',r.get('department')),'subunit':alias('Unit',r.get('sub_department')),'manager':role(r.get('reports_to')),'secondary_manager':role(r.get('secondary_reports_to')),'title':alias('Title',r.get('job_title')),**numbers(r,('depth','span'))}
        changes=[{'position':role(k),'current':state(b.get(k)),'proposed':state(a.get(k))} for k in sorted(changed)]
        managers={x[k].get(field) for x in (b,a) for k in changed if k in x for field in ('reports_to','secondary_reports_to')}-{None,''}
        context=[{'position':role(k),'current':state(b.get(k)),'proposed':state(a.get(k))} for k in sorted(managers-changed)]
        # Role IDs are never reconstructed in generated narrative; locally restore job/unit titles only.
        reverse={k:v for k,v in reverse.items() if not k.startswith('Position_')}
        return {'module':'od','current_metrics':numbers(p['current']['metrics'],metric_keys),'proposed_metrics':numbers(p['proposed']['metrics'],metric_keys),'verified_impact':p.get('verified_impact',{}),'changes':changes,'reporting_context':context,'reporting_changes':p['advanced_impact']['reporting_changes'],'limits':'No cost, workload, performance or causal evidence provided. Proposed design is not live.'},reverse
    a=p['snapshot'];keys=('retention','leavers','average_headcount','gap_pp','turnover')
    rows=[]
    for r in a['current']:
        if r.get('small_group') or (r.get('average_headcount') or 0)<10 or r.get('retention') is None:continue
        rows.append({'unit':alias('Unit',r.get('department')),'subunit':alias('Unit',r.get('sub_department')),**numbers(r,keys)})
    trends=[{**numbers(r,('retention','leavers','complete')),'period':i+1} for i,r in enumerate(a['trends']) if (r.get('average_headcount') or 0)>=10]
    return {'module':'retention','threshold':a['threshold'],'units':rows,'historical_periods':trends,'limits':'Small groups suppressed; current period unspecified; historical periods not annualised; rates are turnover-derived, not survival. No causal evidence or individual targeting.'},reverse

def restore_labels(text,labels):
    return re.sub(r'\b(?:Unit|Title)_\d{4,}\b',lambda m:labels.get(m.group(),'[unrecognised reference]'),text)
