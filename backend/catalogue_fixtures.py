"""Illustrative operation-specific patches from the prior catalogue; no live model output."""

def build_fixtures(roles):
    idx={r["role_id"]:r for r in roles}
    def new(id,title,dep,parent='R001',sub=''):return dict(role_id=id,job_title=title,department=dep,reports_to=parent,sub_department=sub)
    def ch(id,**kw):return dict(role_id=id,**kw)
    def dep(old,n):return [ch(r['role_id'],department=n) for r in roles if r['department']==old]
    def unit(d,s,n):
     ids={r['role_id'] for r in roles if r['department']==d and r['sub_department']==s}
     return [ch(r['role_id'],department=n,**({'reports_to':'R001'} if r['reports_to'] not in ids else {})) for r in roles if r['role_id'] in ids]
    F={}
    def f(i,changes=(),adds=(),note=''):F[i]=(list(changes),list(adds),note)
    f(1,adds=[new('DT','Head of Digital Transformation','Digital Transformation')],note='Role-backed department; head assumed.')
    f(3,adds=[new('COMP','Head of Compliance','Compliance')],note='Peer of Finance; role-backed department.')
    f(4,adds=[new('RD','Head of Research and Development','Research and Development')],note='Division represented as department label.')
    f(5,adds=[new('BE','Head of Business Excellence','Business Excellence')],note='Vacant role proxy; empty entity unavailable.')
    f(7,adds=[new('RISK','Head of Risk Management','Risk Management')]);f(9,adds=[new('HR_'+str(j),'Unit Head','Human Resources','R017',s) for j,s in enumerate(['Talent Acquisition','Learning and Development','HR Operations'])],note='Vacant unit heads used as proxy.')
    f(10,[ch(r['role_id'],sub_department='Corporate Communications') for r in roles if r['department']=='Marketing' and r['sub_department']=='Communications'],note='Reuses existing unit; not a new parallel unit.')
    f(12,adds=[new('FIN_'+str(j),'Unit Head','Finance','R002',s) for j,s in enumerate(['Treasury','Taxation','Financial Planning','Accounts'])],note='Existing Financial Planning label reused; role proxy.')
    f(17,adds=[new('SMCC','Senior Manager Corporate Communications','Marketing','R027','Communications')]);f(18,adds=[new('DS','Deputy Head','Sales','R045')]);f(20,adds=[new('EA','Executive Assistant','Executive Office')]);f(22,adds=[new('CTO','Chief Technology Officer','Executive Office')]);f(33,dep('Marketing','Marketing and Communications'),note='Communications already a Marketing subunit; relabelling only.')
    f(41,unit('Marketing','Brand Management','Brand Management')+unit('Marketing','Communications','Corporate Communications'),note='Head of Marketing and Digital Marketing retained; incomplete allocation.')
    f(42,unit('Finance','Accounting','Financial Operations')+unit('Finance','Financial Planning','Financial Strategy'),note='Head of Finance retained; partial split.')
    f(44,sum([unit('Sales',s,d) for s,d in [('Enterprise Sales','Islamic Business'),('SME Sales','Digital Business'),('Channel Sales','Conventional Business')]],[]),note='Illustrative allocation; suitability unverified.')
    f(59,[ch(r['role_id'],reports_to='DIR') for r in roles if r['reports_to']=='R001'],[new('DIR','Director','Executive Office')]);f(60,[ch(r['role_id'],reports_to='SUP_'+r['reports_to']) for r in roles if r['reports_to'] in ('R071','R072','R073')],[new('SUP_'+r,'Supervisor','Operations',r,idx[r]['sub_department']) for r in ('R071','R072','R073')]);f(61,[ch(r['role_id'],reports_to='R045') for r in roles if r['department']=='Sales' and r['reports_to'] in ('R046','R047','R048')],note='Three levels including CEO; increases span.')
    f(65,dep('Human Resources','People and Culture'));f(70,unit('Marketing','Communications','Corporate Communications'),note='Standalone department not distinct division type.');f(74,[ch('R003',sub_department='Financial Planning')],note='Assumes Accounting manager.');f(77,[ch('R029',reports_to='R001')],note='Example reporting adjustment.');f(80,adds=[new('NEW','Proposed Role','Sales','R045')],note='Vacancy invariant only.');f(81,[ch('R029',reports_to='R001')],note='Headcount invariant only.');f(83,adds=[new('SALES_'+str(j),'Sales Officer','Sales','R045') for j in range(5)]);f(89,[ch(r['role_id'],department='Sales',sub_department='Enterprise Sales',reports_to='R046') for r in roles if r['department'] in ('Finance','Human Resources') and 'Specialist' in r['job_title']][:15],note='Role transfers; skills suitability not tested.');f(94,[ch('R098',reports_to='R073'),ch('R099',reports_to='R073')],note='Example redistribution, not optimality proof.');f(96,[ch('R098',reports_to='R073')],note='No new roles; not optimisation proof.');f(103,sum([unit('Sales',s,d) for s,d in [('Enterprise Sales','Enterprise'),('SME Sales','SME'),('Channel Sales','Retail')]],[]),note='Illustrative mapping.');f(105,[ch(r,reports_to='SS') for r in ['R002','R017','R100','R124']],[new('SS','Head of Shared Services','Shared Services')],note='Selected support functions only.');f(109,[ch('R029',reports_to='R001')],note='One branch shortened.');f(125,[ch('R029',reports_to='R001')]);f(126,[ch('R029',reports_to='R001')]);f(161,adds=[new('AI_HEAD','Head of AI Enablement','AI Enablement')],note='Illustrative strategic option only.');f(162,adds=[new('RISK_HEAD','Head of Risk Governance','Risk Governance')],note='Illustrative strategic option only.')
    f(19,adds=[new('ANA_'+str(j),'Analyst','Finance','R003') for j in range(2)],note='Assumes Accounting manager as Finance Manager.')
    f(21,adds=[new('COMP_M','Manager','Compliance'),*[new('COMP_'+str(j),'Officer','Compliance','COMP_M') for j in range(4)]],note='Compliance absent from sample; creates role-backed department.')
    f(53,[ch('R018',secondary_reports_to='R001')],note='Functional link tested; regional HR managers absent from sample.')
    f(54,[ch('R029',secondary_reports_to='R001')],note='Functional CEO link; existing Communications Manager title used.')
    f(86,adds=[new('EXP_'+str(j),'Expansion Officer','Expansion') for j in range(100)],note='100-slot capacity only; phased plan not implemented.')
    f(101,[ch('R029',secondary_reports_to='R001')],note='Single secondary line, not full matrix transformation.')
    f(92,[ch('R098',reports_to='R070'),ch('R099',reports_to='R070')],note='Both nine-report managers reduced to eight; global limit verified.')
    return F
