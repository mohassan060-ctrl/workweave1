"""Editable executive narrative, with independently generated evidence appendix."""
import base64
from executive_reports import fmt,chart


def current_od_blocks(s,source):
    m=s['metrics']
    yield ('meta','',f'Current organisation | {source} | No proposed changes')
    yield ('text','Executive summary',[f"The current organisation has {m['positions']} positions, {m['headcount']} occupied positions and {m['levels']} hierarchy levels. Average management span is {fmt(m['average_span'])}; {m['span_flags']} managers are flagged for review."])
    yield ('text','Management considerations',['Review reporting accountability, management capacity and functional mandates before proposing changes. Span flags are review indicators, not proof of inefficiency.'])
    yield ('text','Decision and next steps',['Confirm design objectives and investigate flagged areas before creating a restructuring proposal. No organisational changes have been made.'])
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
