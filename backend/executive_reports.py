"""Offline executive reports using saved snapshots. No LLM, external services or HTML execution."""
from io import BytesIO
from collections import defaultdict
from functools import lru_cache
from html import escape
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as PDFImage, PageBreak, Table, TableStyle, KeepTogether
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from retention_reports import sections as retention_sections

NAVY='#17243B'; TEAL='#4263EB'; GRAY='#647884'; LIGHT='#E7EEF1'; RED='#B8604A'; BLUE='#D8E7FA'

def fmt(v):return 'N/A' if v is None else f'{v:,.2f}'.rstrip('0').rstrip('.') if isinstance(v,float) else str(v)
@lru_cache(maxsize=128)
def font(size,bold=False):
    for name in (('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'),('arialbd.ttf' if bold else 'arial.ttf')):
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default(size=size)
def png(img):
    b=BytesIO();img.save(b,format='PNG');return b.getvalue()
def fit(draw,t,f,width):
    t=str(t)
    if draw.textlength(t,font=f)<=width:return t
    while t and draw.textlength(t+'…',font=f)>width:t=t[:-1]
    return t+'…' if t else ''

def chart(title,rows,maximum=None,threshold=None):
    """Two-series or one-series horizontal bars. Missing values are labelled, not zero-filled."""
    rows=list(rows); h=112+max(1,len(rows))*74;im=Image.new('RGB',(1400,h),'white');d=ImageDraw.Draw(im);f=font(27);small=font(22);bold=font(32,True)
    d.text((24,12),title,font=bold,fill=NAVY);values=[abs(v) for _,a,b in rows for v in (a,b) if v is not None];mx=maximum or max([1]+values);x0=405;w=820
    for i,(label,a,b) in enumerate(rows):
        y=75+i*74;d.text((24,y+13),fit(d,label,f,365),font=f,fill=NAVY)
        for j,v in enumerate((a,b)):
            if j==1 and b is None:continue
            yy=y+j*29
            if v is not None:
                d.rounded_rectangle((x0,yy,x0+w,yy+21),radius=5,fill=LIGHT);length=max(0,min(w,w*v/mx));
                if length:d.rounded_rectangle((x0,yy,x0+length,yy+21),radius=5,fill=(GRAY if b is not None and j==0 else RED if threshold is not None and v<threshold else TEAL))
            d.text((x0+w+14,yy-3),fmt(v),font=small,fill=NAVY)
        if threshold is not None:d.line((x0+w*threshold/mx,y-4,x0+w*threshold/mx,y+25),fill=NAVY,width=2)
    return png(im)

def hierarchy(s,root=None,changed=None,only=False,limit=None,context=None):
    """Top-down chart. Per-branch pages keep large structures inspectable. Full graph on overview."""
    ids={r['role_id']:r for r in s['roles']};children=defaultdict(list)
    for r in s['roles']:children[r['reports_to']].append(r['role_id'])
    root=root or s['root'];changed=changed or set();allowed=set(ids)
    if only:
        allowed={root}
        for k in changed|set(context or []):
            while k in ids and k not in allowed:allowed.add(k);k=ids[k]['reports_to']
    nodes={};edges=[];stack=[(root,0,False)];cursor=0
    while stack:
        k,l,done=stack.pop();kids=[x for x in children[k] if x in allowed and (limit is None or l<limit)]
        if done:
            if kids:x=(nodes[kids[0]][0]+nodes[kids[-1]][0])/2
            else:x=cursor;cursor+=1
            nodes[k]=(x,l)
            edges.extend((k,c) for c in kids)
        else:
            stack.append((k,l,True));stack.extend((c,l+1,False) for c in reversed(kids))
    if not nodes:return None
    cols=max(1,cursor);levels=max(l for x,l in nodes.values())+1
    # Left-to-right reporting paths are more compact on an A4 comparison page.
    sx,sy=258,120;raw_w=levels*sx+36;raw_h=cols*sy+36
    scale=min(1,10000/raw_w,8500/raw_h,(30_000_000/(raw_w*raw_h))**.5)
    ww,hh=max(1,int(raw_w*scale)),max(1,int(raw_h*scale));im=Image.new('RGB',(ww,hh),'white');d=ImageDraw.Draw(im)
    def pos(k):x,l=nodes[k];return ((18+l*sx)*scale,(18+(x+.5)*sy)*scale)
    nw,nh=236*scale,96*scale
    for p,c in edges:
        x,y=pos(p);xx,yy=pos(c);mid=(x+nw+xx)/2;d.line([(x+nw,y),(mid,y),(mid,yy),(xx,yy)],fill='#9AADB5',width=max(1,int(2*scale)))
    for k in nodes:
        r=ids[k];x,y=pos(k);color='#D8E7FA' if k in changed else LIGHT
        d.rounded_rectangle((x,y-nh/2,x+nw,y+nh/2),radius=max(1,int(7*scale)),fill=color,outline='#91A7B0',width=max(1,int(scale)))
        f=font(max(5,int(18*scale)),True);sm=font(max(5,int(15*scale)))
        title=str(r['job_title']);width=nw-12*scale;lines=[];line=''
        for word in title.split():
            trial=(line+' '+word).strip()
            if line and d.textlength(trial,font=f)>width:lines.append(line);line=word
            else:line=trial
        if line:lines.append(line)
        if len(lines)>2:lines=lines[:1]+[' '.join(lines[1:])]
        labels=[(fit(d,t,f,width),f) for t in lines]+[(fit(d,r['role_id']+' | '+r['department'],sm,width),sm),(f"Level {r['depth']} | {r['span']} reports",sm)]
        for j,(t,ff) in enumerate(labels):d.text((x+nw/2,y+(j-(len(labels)-1)/2)*21*scale),t,font=ff,anchor='mm',fill=NAVY)
    return png(im)

def heatmap(rows):
    quarters=sorted({r['quarter'] for r in rows});units=sorted({r['department']+(' / '+r.get('sub_department','') if r.get('sub_department') else '') for r in rows});idx={(r['department']+(' / '+r.get('sub_department','') if r.get('sub_department') else ''),r['quarter']):r for r in rows}
    if not quarters or not units:return None
    # Keep individual images bounded; caller splits long histories into blocks.
    w=420+len(quarters)*150;h=80+len(units)*55;im=Image.new('RGB',(w,h),'white');d=ImageDraw.Draw(im);f=font(23);b=font(24,True)
    for j,q in enumerate(quarters):d.text((420+j*150+75,22),q,font=b,anchor='mt',fill=NAVY)
    for i,u in enumerate(units):
        y=65+i*55;d.text((12,y+11),fit(d,u,f,395),font=f,fill=NAVY)
        for j,q in enumerate(quarters):
            r=idx.get((u,q),{});v=r.get('retention') if r.get('complete') else None;x=420+j*150;d.rounded_rectangle((x+3,y,x+146,y+46),radius=5,fill=LIGHT if v is None else '#CDE9DF' if v>=90 else '#F1E0B7' if v>=85 else '#EED0C9');d.text((x+75,y+11),fmt(v)+('%' if v is not None else ''),font=f,anchor='mt',fill=NAVY)
    return png(im)

def chart_pair(original,proposed):
    """Stack aligned charts at the same scale and keep the pair on one page."""
    images=[Image.open(BytesIO(x)).convert('RGB') for x in (original,proposed)]
    width=max(im.width for im in images);height=sum(im.height for im in images)+100
    out=Image.new('RGB',(width,height),'white');draw=ImageDraw.Draw(out);y=0
    for title,im in zip(('ORIGINAL','PROPOSED'),images):
        draw.text((12,y+4),title,font=font(24,True),fill=TEAL);y+=45
        out.paste(im,((width-im.width)//2,y));y+=im.height+5
    return png(out)

def od_content(p):
    """Concise proposal for management review; charts and metrics use saved snapshots."""
    before,after=p['current'],p['proposed'];proposal=p['proposal'];impact=p['advanced_impact'];status=p['status']
    structural={'new vacant position','removed vacant position','job_title','department','sub_department','reports_to','secondary_reports_to'}
    from focused_reports import differences,structural_summary
    changed=sorted(differences(before,after)[2])
    bi={r['role_id']:r for r in before['roles']};ai={r['role_id']:r for r in after['roles']}
    b,a=before['metrics'],after['metrics']
    decision=p.get('decision') or {}
    yield ('meta','',f"{status} | Scenario {p['id'][:8]} | Revision {p.get('revision',1)} | {p.get('created','')[:10]} | {p.get('source','Source not recorded')}")
    yield ('text','Executive summary',[structural_summary(before,after),f"The proposal directly affects {len(changed)} roles across {len(impact['affected_units'])} organisational units. Existing reporting lines changed: {impact['reporting_changes']}. Occupied headcount: {fmt(b['headcount'])} to {fmt(a['headcount'])}; span review flags: {fmt(b['span_flags'])} to {fmt(a['span_flags'])}.", 'Live HR records remain unchanged.'])
    yield ('text','Decision for management',[('Recorded decision: '+ '; '.join(f'{k.replace("_"," ").title()}: {fmt(v)}' for k,v in decision.items())) if decision else 'Review the proposed design, confirm the intended mandate and approve or request revisions before implementation.'])
    yield ('text','Purpose',[p['question']])
    yield ('text','Expected benefits and design rationale',[proposal.get('rationale') or 'No rationale recorded. Confirm the intended benefit with management.','Expected benefits are design objectives, not measured outcomes.'])
    from focused_reports import differences,focused_blocks
    bi,ai,actual_changed=differences(before,after)
    changed=sorted(actual_changed)
    for kind,heading,content,caption in focused_blocks(before,after):
        yield (kind,'Before and after | '+heading,content,caption)
    role_summaries=[]
    for rid in changed:
        old,new=bi.get(rid),ai.get(rid)
        def describe(r,index):
            if not r:return 'Not present'
            manager=index.get(r.get('reports_to'),{})
            secondary=index.get(r.get('secondary_reports_to'),{}).get('job_title','')
            return f"{r['job_title']} in {r['department']} | Reports to {manager.get('job_title','Top role')}"+(f' | Functional reporting to {secondary}' if secondary else '')
        role_summaries.append(f"Current: {describe(old,bi)}. Proposed: {describe(new,ai)}.")
    if not role_summaries:role_summaries=['No structural differences recorded.']
    metrics=before['metrics'],after['metrics'];b,a=metrics
    labels=[('Total positions','positions'),('Occupied headcount','headcount'),('Departments','departments'),('Hierarchy levels','levels'),('Average span','average_span'),('Span review flags','span_flags')]
    yield ('table','Structural impact - whole organisation',[(label,fmt(b[k]),fmt(a[k]),('+' if a[k]>b[k] else '')+fmt(round(a[k]-b[k],2))) for label,k in labels])
    from scenario_evidence import verified_impact
    vi=p.get('verified_impact') or verified_impact(p)
    yield ('table','Verified change register',[(k.replace('_',' ').capitalize(),str(vi[k])) for k in ('added_positions','removed_positions','affected_positions','primary_reporting_changes','functional_reporting_changes','reassigned_positions')],['Change','Count'])
    yield ('text','Financial impact',[vi['payroll']['reason']])
    moves=impact['reporting_changes'];vac=(a['positions']-a['headcount'])-(b['positions']-b['headcount']);notes=[]
    notes.append(f"{len(changed)} directly affected roles; reporting lines changed: {moves}. Confirm revised responsibilities with affected teams.")
    if vac>0:notes.append(f"{vac} additional vacant position(s); appointment or recruitment approval is required. Costs are not estimated.")
    elif vac<0:notes.append(f"Vacancies decrease by {-vac}; verify the proposed assignments.")
    if a['headcount']==b['headcount']:notes.append('Occupied headcount remains unchanged.')
    if a['levels']!=b['levels']:notes.append(f"Hierarchy depth changes from {b['levels']} to {a['levels']}. Review decision-making and accountability.")
    if impact['new_flags'] or impact['resolved_flags']:notes.append(f"{impact['new_flags']} new and {impact['resolved_flags']} resolved span review flags. Review affected managers.")
    else:notes.append('No new or resolved span review flags.')
    notes.append(f"Span review range: {p['low']}–{p['high']} direct reports. Flags are review prompts, not performance assessments.")
    yield ('text','Analysis and implications for HR',notes)
    yield ('text','Implementation and review',list(dict.fromkeys([r['required_action'] for r in p['implementation']]+[r['agent_implementation'] for r in p['implementation'] if r.get('agent_implementation')])) or ['Confirm accountability and reporting records before implementation.'])
    yield ('text','Risks and evidence limitations',list(dict.fromkeys(p['system_risks']+proposal.get('risks',[])+proposal.get('limitations',[])+['No cost savings, workload or performance improvement has been established.'])))
    yield ('text','Supporting detail | Role changes',role_summaries)
    if proposal.get('criteria'):yield ('text','Supporting detail | Design criteria',proposal['criteria'])

def retention_content(p):
    a=p['snapshot'];sections=list(retention_sections(p));by_title=dict(sections)
    yield ('meta','',f"Review {p['id'][:8]} | Revision {p['revision']} | {p['created'][:10]} | {a.get('source','Source not recorded')}")
    yield ('text','Executive summary',[f"Scope: {' / '.join(filter(None,a['scope'])) or 'All departments'}."]+sections[0][1][1:])
    flagged=sorted((r for r in a['current'] if r.get('alert')),key=lambda r:r['retention'])
    yield ('text','Priority areas for management attention',[f"{r['department']}{' / '+r['sub_department'] if r.get('sub_department') else ''}: {fmt(r['retention'])}% retention ({fmt(abs(r['gap_pp']))} percentage points below target); {fmt(r['leavers'])} recorded departures. {'Reported feedback: '+r['feedback_themes']+'.' if not r.get('small_group') and r.get('feedback_themes') else 'No publishable feedback.'} Cause not established." for r in flagged] or ['No assessed units below the configured target. Check evidence coverage before drawing conclusions.'])
    if flagged:yield ('image','Priority retention gaps',chart('Retention (%)',[(r.get('sub_department') or r['department'],r['retention'],None) for r in flagged[:5]],100,a['threshold']),f"Target: {a['threshold']}%. {'Five lowest assessed units shown; see supporting evidence for all units.' if len(flagged)>5 else 'All below-target units in the selected scope.'}")
    yield ('text','Recommended interventions',by_title['AI-recommended retention strategies and interventions'] if p['analysis'].get('recommendations') else ['No AI recommendations saved. Request an AI diagnosis and review proposed interventions before approving actions.'])
    yield ('text','Management actions and follow-up',by_title['Confirmed management records']+by_title['Draft management actions'])
    yield ('text','Decision and evidence limitations',['Confirm which priority areas to investigate and agree owners, review dates and measures before implementing interventions. Retention alerts are not predictions or evidence of individual performance.']+(p['analysis'].get('limitations') or []))
    yield ('break','Supporting evidence',None)
    yield ('text',sections[1][0],sections[1][1])
    rows=[(r.get('sub_department') or r['department'],r['retention'],None) for r in a['current']]
    for i in range(0,len(rows),12):yield ('image','Retention against target',chart('Retention (%)',rows[i:i+12],100,a['threshold']),f"Threshold: {a['threshold']}%. N/A indicates unassessable records.")
    rows=[(r.get('sub_department') or r['department'],r['leavers'],None) for r in a['current']]
    for i in range(0,len(rows),12):yield ('image','Departure volume',chart('Recorded departures',rows[i:i+12]),'Counts are not rates.')
    rows=[(r['period_start']+(' (partial)' if not r['complete'] else ''),r['retention'],None) for r in a['trends']]
    for i in range(0,len(rows),12):yield ('image','Historical retention',chart('Period retention (%)',rows[i:i+12],100),'Partial coverage labelled. Periods are not annualised.')
    quarters=sorted({r['quarter'] for r in a['heatmap']});units=sorted({(r['department'],r.get('sub_department','')) for r in a['heatmap']})
    for i in range(0,len(quarters),6):
        for j in range(0,len(units),14):
            block=[r for r in a['heatmap'] if r['quarter'] in quarters[i:i+6] and (r['department'],r.get('sub_department','')) in units[j:j+14]];img=heatmap(block)
            if img:yield ('image','Quarterly retention heatmap',img,'Illustrative colour bands: below 85%, 85–<90%, 90% and above. N/A = incomplete. Bands are display categories, not the configured alert threshold.')
    for key,rs in a['breakdowns'].items():
        if rs:yield ('image',key.replace('_',' ').title(),chart(key.replace('_',' ').title(),[(r['label'],r['count'],None) for r in rs[:15]]),'Counts of publishable categories; suppressed groups remain protected. Up to 15 displayed; full publishable counts in evidence section.')
    for title,items in sections[2:]:
        if title not in ('AI-recommended retention strategies and interventions','AI limitations','Confirmed management records','Draft management actions'):yield ('text',title,items)

def clean(t):return ''.join(c for c in str(t) if ord(c)>=32 or c in '\n\t')
def pdf(title,blocks):
    out=BytesIO();size=A4;styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='WWTitle',fontName='Helvetica-Bold',fontSize=25,leading=29,textColor=colors.HexColor(NAVY),spaceAfter=16));styles.add(ParagraphStyle(name='WWHead',fontName='Helvetica-Bold',fontSize=12.5,leading=15,textColor=colors.HexColor(TEAL),spaceBefore=10,spaceAfter=6,keepWithNext=True));styles.add(ParagraphStyle(name='WWBody',fontName='Helvetica',fontSize=10,leading=13.5,textColor=colors.HexColor(NAVY),spaceAfter=5,allowWidows=0,allowOrphans=0));styles.add(ParagraphStyle(name='WWCaption',fontName='Helvetica',fontSize=9,leading=12,textColor=colors.HexColor(GRAY),spaceAfter=8));story=[Paragraph('WORKWEAVE / STRATEGIC HR',styles['WWCaption']),Paragraph(escape(title),styles['WWTitle']),Paragraph('EXECUTIVE BRIEF | Confidential | Management review',styles['WWCaption'])]
    for block in blocks:
        kind,heading,content,*rest=block
        if kind=='meta':
            story.append(Paragraph(escape(clean(content)),styles['WWCaption']));continue
        if kind=='break':
            story.extend([PageBreak(),Paragraph(escape(clean(heading)),styles['WWTitle'])]);continue
        if kind=='image':
            if not content:continue
            im=Image.open(BytesIO(content));ratio=min(500/im.width,(430 if "reporting paths" in heading else 530)/im.height);img=PDFImage(BytesIO(content),width=im.width*ratio,height=im.height*ratio);story.append(KeepTogether([Paragraph(escape(clean(heading)),styles['WWHead']),img,Paragraph(escape(clean(rest[0])),styles['WWCaption'])]))
        elif kind=='table':
            story.append(Paragraph(escape(clean(heading)),styles['WWHead']))
            rows=[rest[0] if rest else ['Indicator','Original','Proposed','Change']]+[list(r) for r in content];t=Table([[Paragraph(('<b>'+escape(clean(v))+'</b>') if i==0 else escape(clean(v)),styles['WWBody'] if i else ParagraphStyle('TableHead',parent=styles['WWBody'],textColor=colors.white)) for v in row] for i,row in enumerate(rows)],colWidths=[200,100,100,100],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(NAVY)),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor(TEAL)),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F5F8F9')])])) ;story.append(t)
        else:
            story.append(Paragraph(escape(clean(heading)),styles['WWHead']));story.extend(Paragraph(escape(clean(x)).replace('\n','<br/>'),styles['WWBody']) for x in content)
    def footer(c,d):
        c.setStrokeColor(colors.HexColor(LIGHT));c.line(45,34,size[0]-45,34);c.setFillColor(colors.HexColor(GRAY));c.setFont('Helvetica',9);c.drawString(45,20,'WorkWeave | Confidential | Advisory, not an employment decision');c.drawRightString(size[0]-45,20,str(d.page))
    SimpleDocTemplate(out,pagesize=size,rightMargin=42,leftMargin=42,topMargin=42,bottomMargin=48,title=title,author='WorkWeave').build(story,onFirstPage=footer,onLaterPages=footer);return out.getvalue()

def word(title,blocks):
    doc=Document();sec=doc.sections[0];sec.orientation=WD_ORIENT.PORTRAIT;sec.page_width=Inches(210/25.4);sec.page_height=Inches(297/25.4);sec.top_margin=sec.bottom_margin=Inches(.65);sec.left_margin=sec.right_margin=Inches(.7);normal=doc.styles['Normal'];normal.font.name='Calibri';normal.font.size=Pt(11);normal.font.color.rgb=RGBColor.from_string(NAVY[1:]);normal.paragraph_format.space_after=Pt(4);normal.paragraph_format.line_spacing=1.05;doc.styles['Caption'].font.color.rgb=RGBColor.from_string(GRAY[1:]);doc.styles['Caption'].font.size=Pt(9);doc.styles['Heading 1'].font.size=Pt(13);doc.styles['Title'].font.size=Pt(25)
    for n in ('Title','Heading 1','Heading 2'):
        doc.styles[n].font.color.rgb=RGBColor.from_string((NAVY if n=='Title' else TEAL)[1:]);doc.styles[n].paragraph_format.space_before=Pt(9);doc.styles[n].paragraph_format.space_after=Pt(5)
    sec.header.paragraphs[0].text='WORKWEAVE  /  STRATEGIC HR';sec.header.paragraphs[0].runs[0].font.size=Pt(9);sec.header.paragraphs[0].runs[0].font.color.rgb=RGBColor.from_string(GRAY[1:]);footer=sec.footer.paragraphs[0];footer.text='Confidential | Management review | Page ';field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field);footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT;footer.runs[0].font.size=Pt(9);doc.add_heading(title,0);doc.add_paragraph('EXECUTIVE BRIEF | Confidential | Management review',style='Caption')
    for kind,heading,content,*rest in blocks:
        if kind=='meta':doc.add_paragraph(clean(content),style='Caption');continue
        if kind=='break':doc.add_page_break();doc.add_heading(clean(heading),0);continue
        if kind=='image' and not content:continue
        doc.add_heading(clean(heading),1)
        if kind=='image':
            im=Image.open(BytesIO(content));ratio=min(6.85/im.width,(5.9 if "reporting paths" in heading else 7.0)/im.height);doc.add_picture(BytesIO(content),width=Inches(im.width*ratio),height=Inches(im.height*ratio));doc.paragraphs[-1].paragraph_format.keep_with_next=True;doc.add_paragraph(clean(rest[0]),style='Caption')
        elif kind=='table':
            t=doc.add_table(rows=0,cols=4);t.style='Light Shading Accent 1'
            for i,row in enumerate([rest[0] if rest else ['Indicator','Original','Proposed','Change']]+[list(r) for r in content]):
                rr=t.add_row()
                if i==0:
                    repeat=OxmlElement('w:tblHeader');rr._tr.get_or_add_trPr().append(repeat)
                for cell,val in zip(rr.cells,row):
                    cell.text=clean(val)
                    if i==0:
                        sh=OxmlElement('w:shd');sh.set(qn('w:fill'),NAVY[1:]);cell._tc.get_or_add_tcPr().append(sh)
                        for run in cell.paragraphs[0].runs:run.font.color.rgb=RGBColor(255,255,255);run.bold=True

        else:
            for x in content:doc.add_paragraph(clean(x))
    out=BytesIO();doc.save(out);return out.getvalue()
