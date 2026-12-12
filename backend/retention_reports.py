"""Offline retention management deliverables from a saved review."""
from html import escape
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import get_column_letter
from xml.sax.saxutils import escape as xml_escape

def fmt(v):return 'Not available' if v is None else str(round(v,2)) if isinstance(v,float) else str(v)
def sections(p):
    a=p['snapshot'];s=a['summary'];analysis=p['analysis'];scope=' / '.join(filter(None,a['scope'])) or 'All departments'
    yield 'Executive summary',[f'Review scope: {scope}. Recorded {p["created"]}. Revision {p["revision"]}.',f'Weighted retention: {fmt(s["retention"])}%. Assessed leavers: {fmt(s["leavers"])}. Below threshold: {a["alerts"]}. Assessed units: {s["assessed"]}/{s["reported"]}. Threshold: {a["threshold"]}%.',analysis.get('summary','No AI analysis saved; this is a locally calculated review.')]
    yield 'Business context for strategy',[p.get('business_context') or 'No business context recorded for this review.']
    yield 'Current-state diagnosis',[f'{r["department"]} {r.get("sub_department","")} — {r["status"]}: retention {fmt(r["retention"])}%; average headcount {fmt(r["average_headcount"])}; leavers {fmt(r["leavers"])}; gap {fmt(r["gap_pp"])} pp. {r["reason"] or r["investigate"]} Reported feedback: {"Suppressed" if r.get("small_group") else r.get("feedback_themes") or "Not supplied"}.' for r in a['current']]
    yield 'Subdepartment evidence',[f'{r["department"]} / {r["sub_department"]}: retention {fmt(r["retention"])}%; leavers {fmt(r["leavers"])}; {r["status"]}.' for r in a['subdepartments']] or ['No team-level records.']
    yield 'Historical trends',[f'{r["period_start"]} to {r["period_end"]}: retention {fmt(r["retention"])}%; assessed departures {fmt(r["leavers"])}; coverage {r["assessed"]}/{r["reported"]}; {"complete" if r["complete"] else "partial"}.' for r in a['trends']] or ['No dated historical headcount data.']
    yield 'Separation evidence',[f'{k.replace("_"," ").title()}: '+', '.join(f'{r["label"]} ({r["count"]})' for r in v) for k,v in a['breakdowns'].items() if v] or ['No publishable breakdown.']
    for title,k in [('AI findings','findings'),('AI-recommended retention strategies and interventions','recommendations'),('AI limitations','limitations')]:yield title,analysis.get(k) or ['No saved AI output.']
    yield 'Confirmed management records',[f'{r["status"]} | {r["department"] or scope} | {r["action"]} | Owner: {r["owner"] or "Unassigned"} | Review: {r["review_date"] or "Not set"} | Measure: {r["success_measure"] or "Not set"} | Notes: {r["notes"] or "None"}' for r in p['actions'] if r['status']!='Draft'] or ['No approved or rejected actions recorded yet.']
    yield 'Draft management actions',[r['action'] for r in p['actions'] if r['status']=='Draft'] or ['No outstanding draft actions. Evidence-only reviews do not generate strategies.']
    yield 'Monitoring and calculation rules',a['notes']+['Review the agreed success measure at the assigned review date. Repeat the same-period analysis using updated evidence. An alert is an investigation prompt, not a prediction.','Missing departments: '+(', '.join(a['coverage']['missing_departments']) or 'None')]+a['history_issues']+(['Historical figures are fictional illustrative data.'] if a['synthetic'] else [])

def html_report(p):
    a=p['snapshot'];e=lambda v:escape(str(v),quote=True)
    def bars(items,maxval=100):
        items=[(label,v) for label,v in items if v is not None]
        if not items:return '<p>No publishable data.</p>'
        return ''.join(f'<div class="bar"><span>{e(label)}</span><i style="width:{max(0,min(100,100*(v or 0)/maxval)):.2f}%"></i><b>{e(fmt(v))}</b></div>' for label,v in items)
    chart=bars([(r.get('sub_department') or r['department'],r['retention']) for r in a['current']]);trends=bars([(r['period_start']+(' (partial)' if not r['complete'] else ''),r['retention']) for r in a['trends']]);departures=bars([(r.get('sub_department') or r['department'],r['leavers']) for r in a['current']],max(1,*[r['leavers'] or 0 for r in a['current']]))
    blocks=''.join(f'<section><h2>{e(t)}</h2>'+''.join(f'<p>{e(x)}</p>' for x in items)+'</section>' for t,items in sections(p))
    return f'''<!doctype html><html><head><meta charset="utf-8"><title>WorkWeave retention review</title><style>body{{font:14px/1.6 Arial,sans-serif;color:#17243b;max-width:900px;margin:40px auto;padding:20px}}h1{{font-size:30px}}h2{{border-bottom:1px solid #cfdee2;padding-bottom:6px;font-size:19px}}section{{margin:24px 0}}.bar{{display:grid;grid-template-columns:190px minmax(0,1fr) 80px;align-items:center;gap:8px;margin:8px 0;font-size:12px}}.bar i{{height:13px;background:#4263eb;border-radius:3px}}.bar b{{text-align:right}}@page{{size:A4;margin:12mm}}@media print{{button{{display:none}}body{{margin:0}}h2{{break-after:avoid}}.bar{{break-inside:avoid}}}}</style></head><body><small>WORKWEAVE | RETENTION DIAGNOSIS CENTRE</small><h1>Retention Diagnosis and Intervention Report</h1><button onclick="window.print()">Print / Save as PDF</button><p>Saved evidence snapshot · advisory report · {e(p['created'])}</p><h2>Retention against target ({e(a['threshold'])}%)</h2>{chart}<h2>Recorded departure volume</h2>{departures}<h2>Historical period retention (%)</h2>{trends}{blocks}</body></html>'''

def word_report(p):
    # Small standards-based OOXML document, no additional runtime dependencies.
    def para(t,heading=False):
        t=''.join(c for c in str(t) if ord(c)>=32 or c in '\n\t')
        return '<w:p>'+('<w:pPr><w:keepNext/></w:pPr>' if heading else '')+'<w:r>'+('<w:rPr><w:b/><w:sz w:val="32"/><w:color w:val="17243B"/></w:rPr>' if heading else '')+'<w:t xml:space="preserve">'+xml_escape(t)+'</w:t></w:r></w:p>'
    content=para('WORKWEAVE | RETENTION DIAGNOSIS CENTRE',True)+para('Retention Diagnosis and Intervention Report',True)
    for t,items in sections(p):content+=para(t,True)+''.join(para(x) for x in items)
    doc='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+content+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000"/></w:sectPr></w:body></w:document>'
    out=BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>');z.writestr('word/document.xml',doc)
    return out.getvalue()

def excel_evidence(p):
    a=p['snapshot'];wb=Workbook();wb.remove(wb.active)
    def sheet(name,fields,rows):
        ws=wb.create_sheet(name);ws.append(fields)
        for r in rows:
            vals=[r.get(k) for k in fields];ws.append(vals)
            # Prevent formula injection from user/model text.
            for cell,v in zip(ws[ws.max_row],vals):
                if isinstance(v,str):cell.data_type='s'
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for c in ws[1]:c.fill=PatternFill('solid',fgColor='17243B');c.font=Font(color='FFFFFF',bold=True);ws.column_dimensions[c.column_letter].width=min(55,max(18,len(c.value)+3))
        return ws
    fields=['department','sub_department','opening_headcount','closing_headcount','leavers','average_headcount','retention','turnover','status','reason']
    sheet('Current evidence',fields,a['current']);sheet('Subdepartments',fields,a['subdepartments']);sheet('Historical periods',['period_start','period_end','retention','leavers','average_headcount','assessed','reported','complete'],a['trends']);sheet('Quarterly heatmap',['department','sub_department','quarter','retention','complete','reason'],a['heatmap']);sheet('Departure breakdowns',['dimension','label','count'],[dict(dimension=k,**r) for k,v in a['breakdowns'].items() for r in v]);sheet('Action records',['department','action','owner','review_date','success_measure','status','notes'],p['actions']);sheet('Method and limitations',['note'],[{'note':x} for x in a['notes']+a['history_issues']]);out=BytesIO();wb.save(out);return out.getvalue()
