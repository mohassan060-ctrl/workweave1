"""Only user-authorised global limits can constrain AI structural drafts.

The model may suggest local role counts and design criteria, but it cannot
create a binding organisation-wide count/cap from those or baseline metrics.
Scope-specific and unsupported limits remain in the natural-language brief;
never convert them into an unrelated global cap.
"""
import re
from redesign import Constraints

_WORDS={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20}
_NUM=r'(?:\d[\d,]*|'+ '|'.join(_WORDS)+r')'
def _num(s):
    return _WORDS[s] if s in _WORDS else int(s.replace(',',''))

def explicit_limits(text, baseline_count):
    """Extract common unambiguous organisation-wide numerical instructions.

    This is deliberately conservative. A local count (two heads per unit, for
    example) is not a global constraint. Headcount means occupied employees;
    occupied IDs are already protected separately by the structural validator.
    """
    out={}
    text=text.casefold().replace('’',"'")
    # Process independent clauses in order, so a later explicit limit wins.
    for clause in re.split(r'[;\n.!?]+',text):
        clause=' '.join(clause.split())
        if not clause:continue
        globally_scoped=bool(re.search(r'\b(?:organisation(?:al)?|organization(?:al)?|company|enterprise)[ -]wide\b|\b(?:whole|entire|overall|total)\s+(?:organisation|organization|company|workforce|structure|positions?|number of positions)|\b(?:organisation|organization|company)(?:\'s)?\s+(?:total|hierarchy|position count)|\bacross (?:the organisation|the organization|all departments)\b',clause))
        local=bool(re.search(r'\b(?:departments?|subdepartments?|units?|teams?|divisions?|branches?|sales|marketing|finance|operations|hr)\b',clause)) and not globally_scoped
        if re.search(r'\b(?:any|every|each|all|no)\s+managers?\b',clause) and not re.search(r'\b(?:in|within|of) (?:the )?(?:sales|marketing|finance|operations|hr|\w+ department|\w+ unit)\b',clause):local=False
        if local:continue
        pos=r'(?:total\s+)?(?:number of\s+)?positions?'
        if re.search(r'\b(?:preserve|maintain|keep|retain)\s+(?:the\s+)?(?:current\s+|existing\s+|same\s+|original\s+|total\s+)*(?:position count|number of positions)\b|\b(?:without (?:changing|altering)|do not change|don\'t change)\s+(?:the\s+)?(?:current\s+|existing\s+|total\s+)*(?:position count|number of positions)\b|\b(?:position count|number of positions)\s+(?:must |should )?(?:remain|stay)\s+(?:the same|unchanged|constant)\b',clause):
            out['exact_positions']=baseline_count
        if re.search(r'\b(?:without increasing|do not increase|don\'t increase)\s+(?:the\s+)?(?:current\s+|existing\s+|total\s+)*(?:position count|number of positions|total positions)\b|\bno (?:new|additional) positions\b',clause):
            out['max_positions']=baseline_count
        patterns={
          'exact_positions':[rf'\b(?:exactly|precisely)\s+({_NUM})\s+{pos}\b',rf'\b(?:total (?:number of )?positions|position count)\s+(?:must |should )?(?:be|equal|remain|at|to|of)\s+({_NUM})\b',rf'\b(?:limit|set|reduce|increase|bring|cap)\s+(?:the\s+)?(?:overall\s+|total\s+)*(?:position count|number of positions)\s+to\s+({_NUM})\b'],
          'max_positions':[rf'\b(?:at most|no more than|not exceed|maximum(?: of)?|up to|cap(?:ped)? at)\s+({_NUM})\s+{pos}\b',rf'\b(?:total (?:number of )?positions|position count)\s+(?:must |should )?(?:not exceed|be no more than|be at most)\s+({_NUM})\b'],
          'max_span':[rf'\bno manager (?:has|should have|may have|can have) more than\s+({_NUM})\s+(?:direct reports|subordinates)\b',rf'\b(?:at most|no more than|not exceed|maximum(?: of)?|up to|cap(?:ped)? at)\s+({_NUM})\s+(?:direct reports|subordinates)\b',rf'\b(?:maximum span(?: of control)?|span(?: of control)? limit)\s+(?:of|is|to|at)\s+({_NUM})\b'],
          'max_levels':[rf'\b(?:at most|no more than|not exceed|maximum(?: of)?|up to|cap(?:ped)? at)\s+({_NUM})\s+(?:(?:reporting|hierarchical|management|hierarchy)\s+)?(?:levels|layers)\b',rf'\b(?:hierarchy|number of (?:levels|layers))\s+from\s+{_NUM}\s+to\s+({_NUM})\b'],
        }
        for field,rs in patterns.items():
            for pattern in rs:
                m=re.search(pattern,clause)
                if m:
                    n=_num(m.group(1))
                    if not 1<=n<=5000:raise ValueError('Requested global structural limit must be between 1 and 5,000.')
                    out[field]=n
                    break
    return out

def user_constraints(text, baseline_count, prior=None):
    out={k:v for k,v in (prior or {}).items() if k in ('exact_positions','max_positions','max_span','max_levels') and v is not None}
    if (prior or {}).get('preserve_position_count'):out['exact_positions']=baseline_count
    latest=explicit_limits(text,baseline_count)
    for clause in re.split(r'[;\n.!?]+',text.casefold()):
        if not re.search(r'\b(?:remove|lift|drop|relax|clear|ignore)\b',clause):continue
        if re.search(r'\b(?:global |overall |total )?(?:position count|position limit|position cap|number of positions)\s*(?:constraint|restriction|limit|cap|target)?\b',clause) and not re.search(r'\b(?:sales|marketing|finance|operations|departments?|units?|teams?)\b',clause):
            out.pop('exact_positions',None);out.pop('max_positions',None)
        if re.search(r'\b(?:global |overall )?(?:span|span of control|direct.report) (?:constraint|limit|cap|restriction)\b',clause):out.pop('max_span',None)
        if re.search(r'\b(?:global |overall )?(?:hierarchy|level|layer) (?:constraint|limit|cap|restriction)\b',clause):out.pop('max_levels',None)
    # Changing an explicitly fixed global count also supersedes its old cap.
    if 'exact_positions' in latest and 'max_positions' not in latest:out.pop('max_positions',None)
    if 'max_positions' in latest and 'exact_positions' not in latest:out.pop('exact_positions',None)
    out.update(latest)
    return Constraints(**out)
