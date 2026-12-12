"""Editable executive narrative, with independently generated evidence appendix."""
import base64
from executive_reports import fmt,chart


def current_od_blocks(s,source):
    m=s['metrics']
    yield ('meta','',f'Current organisation | {source} | No proposed changes')
    yield ('text','Executive summary',[f"The current organisation has {m['positions']} positions, {m['headcount']} occupied positions and {m['levels']} hierarchy levels. Average management span is {fmt(m['average_span'])}; {m['span_flags']} managers are flagged for review."])
    from focused_reports import branch_image
    roles=s['roles']; index={r['role_id']:r for r in roles}; flags=[r for r in roles if r['span_flag'] in ('High','Low')]
    high=sum(r['span_flag']=='High' for r in flags); low=len(flags)-high
    yield ('text','Structural health assessment',[f'{high} managers exceed the configured span range and {low} fall below it. There are {m["positions"]-m["headcount"]} vacant positions. These are screening indicators, not proof of excess staffing or poor performance. Review workload, decision rights and functional complexity before changing reporting lines.'])
    yield ('text','Management decisions and next steps',['Ask department leads to validate flagged reporting relationships and functional mandates. HR should review workload and vacancies, then agree prioritised investigations with leadership. No redesign has been approved or implied.'])
    if flags:
        yield ('table','Span review priorities',[[r['job_title'],r['department'],r['span'],r['span_flag']] for r in flags],['Role','Department','Direct reports','Flag'])
    for r in flags[:6]:
        k=r['role_id']; reports=[x['role_id'] for x in roles if x.get('reports_to')==k]
        focus={k,*reports[:4]}; parent=r.get('reports_to')
        if parent:focus.add(parent)
        yield ('image','Reporting context | '+r['job_title'],branch_image(index,focus,{k},index,'Current'),f'{r["span"]} direct reports; up to four shown for readability. Review indicator only.')
    yield ('image','Current structure indicators',chart('Positions and occupied headcount',[('Positions',m['positions'],None),('Occupied',m['headcount'],None)]),'Current organisation; not a forecast.')


def split_blocks(blocks):
    narrative=[]; appendix=[]; meta=''
    for kind,heading,content,*rest in blocks:
        if kind=='meta':meta=content
        elif kind=='text':narrative.append('## '+heading+'\n'+'\n\n'.join(str(x) for x in content))
        elif kind=='image':appendix.append([kind,heading,base64.b64encode(content).decode(),*rest])
        elif kind=='table':appendix.append([kind,heading,content,*rest])
    return {'meta':meta,'text':'\n\n'.join(narrative),'appendix':appendix}


def export_blocks(draft,text):
    yield ('meta','',draft['meta'])
    heading='Executive report';lines=[]
    for line in text.splitlines():
        if line.startswith('# ' ) or line.startswith('## ') or line.startswith('### '):
            if any(x.strip() for x in lines):yield ('text',heading,[x.strip() for x in '\n'.join(lines).split('\n\n') if x.strip()])
            lines=[]
            heading=line.lstrip('#').strip() or 'Executive report'
        else:lines.append(line)
    if lines and any(x.strip() for x in lines):yield ('text',heading,[x.strip() for x in '\n'.join(lines).split('\n\n') if x.strip()])
    if draft['appendix']:
        yield ('break','Supporting evidence',None)
        for kind,heading,content,*rest in draft['appendix']:
            yield (kind,heading,base64.b64decode(content) if kind=='image' else content,*rest)
