"""Partial roster changes: stable IDs, explicit deletion, full graph validation."""
from copy import deepcopy
from io import BytesIO
from openpyxl import load_workbook
from hris import ALIASES, norm, parse_hris
from engine import clean, structure
from custom_fields import export, definitions, key

def merge(raw, roles, ret):
    if not roles: raise ValueError('Load a complete dataset before using Update dataset.')
    incoming=load_workbook(BytesIO(raw),read_only=True,data_only=True)
    base=load_workbook(BytesIO(export(roles,ret,{})))
    try:
        sheets={norm(n):n for n in incoming.sheetnames}
        name=next((sheets[k] for k in ('employees','employee master','employee data','employee master data','job information','workforce') if k in sheets),None)
        if not name: raise ValueError('Updates require an Employees sheet. Download the HR Excel export for the template.')
        if any(k in sheets for k in ('structure','vacant positions','retention','subdepartment retention','retention history','separations')):
            # Full exports may contain supplementary sheets; do not silently ignore their data.
            if any(any(any(v is not None for v in row) for row in incoming[sheets[k]].iter_rows(min_row=2,values_only=True)) for k in ('structure','vacant positions','retention','subdepartment retention','retention history','separations') if k in sheets):
                raise ValueError('For incremental updates, include only Employees and optional Custom Fields sheets. Existing vacancies and retention history are preserved.')
        ws=base['Employees']; hdr=[c.value for c in ws[1]]; lookup={norm(h):h for h in hdr}
        for k,aliases in ALIASES.items():
            for a in aliases:lookup[norm(a)]=k
        rows=incoming[name].iter_rows(values_only=True); headings=list(next(rows,()))
        cols=[]
        for h in headings:
            if not clean(h):cols.append(None);continue
            n=norm(h); col='action' if n in ('action','operation') else lookup.get(n,clean(h))
            if col in cols:raise ValueError('Duplicate update column: '+col)
            cols.append(col)
            if col!='action' and col not in hdr:hdr.append(col)
        if 'employee_id' not in cols:raise ValueError('Employee ID is required for an update.')
        current={clean(row[0]):dict(zip([c.value for c in ws[1]],row)) for row in ws.iter_rows(min_row=2,values_only=True)}
        seen=set()
        for row in rows:
            if not any(v is not None and v!='' for v in row):continue
            d={k:v for k,v in zip(cols,row) if k};eid=clean(d.get('employee_id')); act=norm(d.pop('action',''))
            if not eid or eid in seen:raise ValueError('Missing or duplicate employee ID in update.')
            seen.add(eid)
            if act not in ('','add','update','upsert','remove','delete'):raise ValueError('Action must be Add, Update or Remove.')
            if act in ('remove','delete') or norm(d.get('employment_status')) in ('terminated','inactive','separated','retired','resigned','former','exited'):
                if eid not in current:raise ValueError('Removal refers to an unknown employee ID.')
                current.pop(eid);continue
            if act=='add' and eid in current or act=='update' and eid not in current:raise ValueError('Action conflicts with existing employee ID.')
            old=current.get(eid,{})
            if old and clean(d.get('position_id')) and clean(d['position_id'])!=clean(old.get('position_id')):raise ValueError('Changing an existing Position ID is not supported in partial updates.')
            current[eid]={**old,**{k:v for k,v in d.items() if v is not None and v!=''},'employee_id':eid}
        if not seen:raise ValueError('No update records found.')
        ws.delete_rows(1,ws.max_row);ws.append(hdr)
        for d in current.values():
            ws.append([d.get(k) for k in hdr])
            for cell in ws[ws.max_row]:
                if cell.data_type=='f':cell.data_type='s'
        if 'custom fields' in sheets:
            meta=base['Custom Fields']; existing={clean(r[0]) for r in meta.iter_rows(min_row=2,values_only=True)}
            for row in incoming[sheets['custom fields']].iter_rows(min_row=2,values_only=True):
                if row and row[0] and clean(row[0]) not in existing:meta.append(list(row));existing.add(clean(row[0]))
        buf=BytesIO();base.save(buf); result,_=parse_hris(buf.getvalue()); old_by={r['role_id']:r for r in roles}; schema=definitions(result);schema.update(definitions(roles))
        # Preserve local metadata without reattaching the personal data of a previous occupant.
        for r in result:
            old=old_by.get(r['role_id'],{})
            if (old.get('employee_id') or old.get('role_id'))==r.get('employee_id') or old.get('status')==r.get('status')=='vacant':
                r.update({k:v for k,v in old.items() if k not in r})
            r['_custom_schema']=deepcopy(schema)
        v=structure(result)
        if not v['valid']:raise ValueError('; '.join(v['errors'][:12]))
        return result,deepcopy(ret)
    finally:incoming.close();base.close()
