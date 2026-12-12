"""Local, conservative routing for explicit specialist requests."""
import re

def specialist(question, default):
    q=question.casefold()
    if re.search(r'\b(retention|attrition|turnover|departures|leavers)\b',q):
        return 'retention'
    if re.search(r'\b(?:organi[sz]ational (?:design|structure|health|hierarchy)|(?:current|existing|our|my) (?:management |organisational |organizational )?structure|span of control|management layers|reporting (?:lines|relationships|structure)|hierarchy|redesign|restructure|revamp)\b',q):
        return 'od'
    if re.search(r'\b(?:create|add|merge|split|move|remove|rename|establish|introduce)\b',q) and re.search(r'\b(?:departments?|positions?|units?|roles?|divisions?)\b',q):
        return 'od'
    return default

def health_request(question):
    return bool(re.fullmatch(r'(?:please )?(?:analy[sz]e|assess|review|evaluate|diagnose) (?:my |our |the )?(?:current |existing )?(?:organi[sz]ational |management )?(?:structure|hierarchy|organisation|organization)[?.! ]*',question.casefold().strip()))

def health(s, low, high):
    m=s['metrics']; managers=[r for r in s['roles'] if r['span']]; lo=[r for r in managers if r['span']<low]; hi=[r for r in managers if r['span']>high]; single=[r for r in managers if r['span']==1]
    lines=[f"The current structure has {m['positions']} positions ({m['headcount']} occupied), {m['departments']} departments and {m['levels']} reporting levels.",f"Management: {len(managers)} managers; average direct-report span {m['average_span']}. {len(lo)} below and {len(hi)} above the configured span range ({low}–{high}). {len(single)} managers have one direct report.",f"Vacancies: {m['positions']-m['headcount']} positions."]
    if hi: lines.append('Priority: review workload, delegation and reporting complexity for high-span managers.')
    if lo: lines.append('Review narrow spans for potential consolidation, taking account of specialist and regulatory responsibilities.')
    if not lo and not hi: lines.append('No manager falls outside the configured span range; this alone does not establish structural effectiveness.')
    lines.append('These are structural indicators, not proof of redundancy or inefficiency. Assess role mandates, workload, costs and business priorities before redesigning.')
    return {'route':'local','api_used':False,'context':'od','answer':'\n\n'.join(lines),'rows':[{'department':r['department'],'position':r['job_title'],'direct_reports':r['span'],'review':r['span_flag']} for r in sorted(lo+hi,key=lambda r:(-r['span'],r['job_title']))[:25]]}
