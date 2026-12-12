import unittest
from engine import structure
from diagnostics import retention_detail,unit_profile
from hris import design_analysis
from redesign import Proposal,NewRole,apply_patch,compare

class DeepHierarchy(unittest.TestCase):
    def chain(self,n):
        return [{'role_id':f'R{i}','reports_to':f'R{i-1}' if i else '', 'job_title':f'Role {i}','department':'Operations','sub_department':'Team A','status':'occupied'} for i in range(n)]
    def test_depth_65(self):
        s=structure(self.chain(65));self.assertTrue(s['valid']);self.assertEqual(s['metrics']['levels'],65);self.assertEqual(len(design_analysis(s)['layers']),65);self.assertEqual(unit_profile(s)[0]['max_level'],65)
    def test_deeper_proposed_structure(self):
        r=self.chain(40);p=Proposal(additions=[NewRole(role_id='R40',job_title='New role',department='Operations',reports_to='R39',sub_department='Team A')],rationale='Test');c=compare(r,apply_patch(r,p));self.assertEqual(c['proposed']['metrics']['levels'],41);self.assertEqual(c['current']['metrics']['levels'],40)
    def test_retention_reconciliation(self):
        def row(sub,a,b,l):return {'department':'Operations','sub_department':sub,'opening_headcount':a,'closing_headcount':b,'leavers':l,'feedback_themes':''}
        d=retention_detail([row('',20,20,4),row('A',10,10,4),row('B',10,10,0)],85,self.chain(3));self.assertEqual(d['summary']['weighted_retention'],80);self.assertEqual(d['summary']['assessed_leavers'],4);self.assertEqual(d['reconciliation'][0]['status'],'Reconciles');self.assertEqual(d['subdepartments'][0]['retention'],60)
    def test_missing_retention(self):
        d=retention_detail([{'department':'Operations','opening_headcount':None,'closing_headcount':10,'leavers':2,'feedback_themes':''}],85,self.chain(2));self.assertIsNone(d['summary']['weighted_retention']);self.assertFalse(d['departments'][0]['alert'])
