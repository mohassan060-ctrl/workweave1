"""Generate an auditable Excel formula workbook; never execute user-supplied formula text."""
from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.utils import get_column_letter
from openpyxl.workbook.properties import CalcProperties


def workbook(structures=(), retention_sets=(), source='',low=3,high=10,threshold=85):
    wb=Workbook(); info=wb.active;info.title='Read me'; summary=wb.create_sheet('Reconciliation')
    def textrow(ws, vals):
        ws.append(vals)
        for c,v in zip(ws[ws.max_row],vals):
            if isinstance(v,str):c.data_type='s'
    for row in [('WorkWeave | Calculation verification','Independent Excel formulas'),('Source',source),('Minimum manager span',low),('Maximum manager span',high),('Retention threshold (%)',threshold),('How to use','Open in Excel or a compatible spreadsheet application with automatic recalculation. Save after recalculation. Review every CHECK row.'),('Important','Formula values are not cached by WorkWeave; no claim of Excel agreement is made until recalculated.'),('Structure','One row per position. Exact-case reporting ID mapping is built from raw relationships; depth formulas reference parent depth directly. Span uses EXACT on all reporting IDs. IDs and input data are frozen snapshots, not a live editable template.'),('Retention','Turnover = leavers / average headcount × 100; retention proxy = 100 − turnover. Rates are period-specific, not cohort survival. Threshold tolerance: 1E-10 percentage points.'),('Missing data','Blank or invalid inputs remain unassessed. N/A comparisons match only when both sides are unavailable.'),('Coverage','Checks current/scenario role-level depth, span and flags, organisation-level counts and current retention rows. Historical trend and weighted summary reconciliation are outside this workbook.'),('Privacy','Contains local role IDs and organisational labels. Handle as confidential. No API used.')]:textrow(info,row)
    textrow(summary,['Scope','Metric','Excel result','Application result','Check'])
    def reconcile(scope, metric, formula, expected):
        textrow(summary,[scope,metric,None,expected if expected is not None else 'N/A',None]);i=summary.max_row;summary.cell(i,3,formula);summary.cell(i,5,f'=IF(AND(ISNUMBER(C{i}),ISNUMBER(D{i})),IF(ABS(C{i}-D{i})<0.000001,"PASS","CHECK"),IF(C{i}=D{i},"PASS","CHECK"))')
    for name,s in structures:
        ws=wb.create_sheet(name);textrow(ws,['Role ID','Manager ID','Department','Status','Excel level','Excel span','Excel flag','App level','App span','App flag','Check','Job title'])
        rows=s['roles']; end=len(rows)+1; idx={r['role_id']:i for i,r in enumerate(rows,2)}
        if not rows:continue
        for i,r in enumerate(rows,2):
            textrow(ws,[r['role_id'],r['reports_to'],r['department'],r['status'],None,None,None,r['depth'],r['span'],r['span_flag'],None,r['job_title']]);parent=idx.get(r['reports_to']);ws.cell(i,5,f'=E{parent}+1' if parent else '=1');ws.cell(i,6,f'=SUMPRODUCT(--EXACT($B$2:$B${end},A{i}))');ws.cell(i,7,f'=IF(F{i}=0,"Not a manager",IF(F{i}>\'Read me\'!$B$4,"High",IF(F{i}<\'Read me\'!$B$3,"Low","Within range")))');ws.cell(i,11,f'=IF(AND(E{i}=H{i},F{i}=I{i},G{i}=J{i}),"PASS","CHECK")')
        q=f"'{name}'!"; m=s['metrics']; formulas={'positions':f'COUNTA({q}A2:A{end})','headcount':f'COUNTIF({q}D2:D{end},"occupied")','levels':f'MAX({q}E2:E{end})','managers':f'COUNTIF({q}F2:F{end},">0")','span_flags':f'COUNTIF({q}G2:G{end},"High")+COUNTIF({q}G2:G{end},"Low")','average_span':f'IFERROR(ROUND(AVERAGEIF({q}F2:F{end},">0"),2),0)','vacancies':f'COUNTIF({q}D2:D{end},"vacant")'}
        for metric,f in formulas.items():reconcile(name,metric,'='+f,m['positions']-m['headcount'] if metric=='vacancies' else m[metric])
        reconcile(name,'manager share (%)',f'=ROUND(COUNTIF({q}F2:F{end},">0")/COUNTA({q}A2:A{end})*100,2)',round(m['managers']/m['positions']*100,2))
        reconcile(name,'role-level mismatches',f'=COUNTIF({q}K2:K{end},"CHECK")',0)
    for name,rows in retention_sets:
        ws=wb.create_sheet(name);textrow(ws,['Department','Subdepartment','Opening HC','Closing HC','Leavers','Excel average HC','Excel turnover %','Excel retention %','Excel status','App turnover %','App retention %','App status','Check']);end=len(rows)+1
        for i,r in enumerate(rows,2):
            textrow(ws,[r['department'],r.get('sub_department',''),r.get('opening_headcount'),r.get('closing_headcount'),r.get('leavers'),None,None,None,None,r['turnover'] if r['turnover'] is not None else 'N/A',r['retention'] if r['retention'] is not None else 'N/A',r['status'],None]);ws.cell(i,6,f'=IF(COUNT(C{i}:D{i})=2,AVERAGE(C{i}:D{i}),"N/A")');duplicate=(f'SUMPRODUCT(--EXACT($A$2:$A${end},A{i}),--(LOWER($B$2:$B${end})=LOWER(B{i})))>1' if r.get('sub_department') else f'SUMPRODUCT(--(LOWER($A$2:$A${end})=LOWER(A{i})),--($B$2:$B${end}=""))>1');ws.cell(i,7,f'=IF(OR(A{i}="",{duplicate},COUNT(C{i}:E{i})<>3),"N/A",IF(OR(F{i}<=0,E{i}>F{i}),"N/A",E{i}/F{i}*100))');ws.cell(i,8,f'=IF(ISNUMBER(G{i}),100-G{i},"N/A")');ws.cell(i,9,f'=IF(ISNUMBER(H{i}),IF(H{i}<\'Read me\'!$B$5-1E-10,"Review required","Within threshold"),"Cannot assess")');ws.cell(i,13,f'=IF(AND(IF(AND(ISNUMBER(G{i}),ISNUMBER(J{i})),ABS(G{i}-J{i})<0.000001,G{i}=J{i}),IF(AND(ISNUMBER(H{i}),ISNUMBER(K{i})),ABS(H{i}-K{i})<0.000001,H{i}=K{i}),I{i}=L{i}),"PASS","CHECK")')
            for c in ws[i][5:8]+ws[i][9:11]:c.number_format='0.00'
        if rows:
            q=f"'{name}'!";reconcile(name,'alert count',f'=COUNTIF({q}I2:I{end},"Review required")',sum(r['status']=='Review required' for r in rows));reconcile(name,'cannot assess count',f'=COUNTIF({q}I2:I{end},"Cannot assess")',sum(r['status']=='Cannot assess' for r in rows));reconcile(name,'row mismatches',f'=COUNTIF({q}M2:M{end},"CHECK")',0)
    for ws in wb:
        ws.freeze_panes='A2';ws.sheet_view.showGridLines=False
        for c in ws[1]:c.fill=PatternFill('solid',fgColor='183543');c.font=Font(color='FFFFFF',bold=True);c.alignment=Alignment(wrap_text=True,vertical='center');ws.column_dimensions[c.column_letter].width=23 if ws!=info else (35 if c.column==1 else 105)
        ws.row_dimensions[1].height=32
        if ws!=info:ws.auto_filter.ref=ws.dimensions
        else:
            for row in ws.iter_rows(min_row=2):
                for c in row:c.alignment=Alignment(wrap_text=True,vertical='top')
                ws.row_dimensions[row[0].row].height=44
        if ws!=info:
            letter='K' if ws.title in [n for n,_ in structures] else get_column_letter(ws.max_column);ws.conditional_formatting.add(f'{letter}2:{letter}{max(2,ws.max_row)}',CellIsRule(operator='equal',formula=['"CHECK"'],fill=PatternFill('solid',fgColor='F5C9BD')))
    wb.calculation=CalcProperties(calcMode='auto',fullCalcOnLoad=True,forceFullCalc=True);out=BytesIO();wb.save(out);return out.getvalue()
