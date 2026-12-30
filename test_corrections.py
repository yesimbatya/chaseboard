"""Source correction checks against the supplied workbook and synthetic edits."""
from io import BytesIO
import unittest

from openpyxl import load_workbook

import engine
import server
import test_decisions as decisions
from test_reliability import workbook_with


class CorrectionTests(unittest.TestCase):
    # Reuse the same disposable HTTP fixture and guided generation as decision tests.
    setUpClass = classmethod(decisions.DecisionTests.setUpClass.__func__)
    tearDownClass = classmethod(decisions.DecisionTests.tearDownClass.__func__)
    setUp = decisions.DecisionTests.setUp
    call = decisions.DecisionTests.call
    generate = decisions.DecisionTests.generate
    undo = decisions.DecisionTests.undo

    def correct(self, item_id, **fields):
        before = self.call('state')
        return self.call('correct', dict(id=item_id, revision=before['revision'], **fields))['state']

    def test_only_flagged_fields_and_rows_are_available(self):
        options = {i['id']: i['correctable'] for i in self.initial['items'] if i['correctable']}
        self.assertEqual(options, {'OI-019':['email'], 'OI-020':['email','due'], 'OI-032':['due','requested']})
        for fields in [
            dict(id='OI-001',due='2026-12-20'), dict(id='OI-019',requested='2026-12-01'),
            dict(id='OI-020',status='Received'), dict(id='OI-032'), dict(due='2026-12-21'),
            dict(id='OI-020',due=None), dict(id='OI-020',due='2026-12-10'),
            dict(id='OI-020',email='felix@survey.invalid'), dict(id='OI-019',email='bad@@test.example'),
            dict(id='OI-020',email='daniel.cho@tessaly.example'), dict(id='OI-020',email=''),
            dict(id='OI-032',due='2026-12-05'), dict(id='OI-032',requested='2026-12-30'),
            dict(id='OI-032',requested='2026-11-31'), dict(id='OI-020',due='20261224'),
            dict(id='OI-020',due='2026-12-24T12:00:00'),
        ]:
            with self.subTest(fields=fields):
                self.call('correct', fields, 400)
                self.assertEqual(self.call('state'), self.initial)

    def test_atomic_email_and_date_with_export_roundtrip(self):
        address='felix@survey.example'
        s=self.correct('OI-020', email=address, due='2026-12-28')
        self.assertEqual([s['counts'][k] for k in ['overdue','ready_groups','issues']], [25,12,3])
        self.assertEqual(s['history'][-1]['ids'], ['OI-019','OI-020'])
        self.assertEqual(s['history'][-1]['label'], 'Corrected')
        g=server.group_for(s,'Felix Arsenault')
        self.assertFalse(g['held'])
        self.assertEqual(g['items'], ['OI-019','OI-020'])
        self.assertEqual(g['email'], address)
        data=self.call('export')
        wb=load_workbook(BytesIO(data))
        self.assertEqual(wb['Register']['K21'].value.date().isoformat(), '2026-12-28')
        self.assertEqual(wb['Register']['K20'].value.date().isoformat(), '2026-12-15')
        self.assertEqual(wb['Register']['H20'].value, address)
        self.assertEqual(wb['Register']['H21'].value, address)
        self.assertEqual(wb['Contacts']['D10'].value, address)
        self.assertIn('OI-020', list(wb['Chaseboard review'].values)[-1][8])
        reopened=engine.load_workbook(data)
        self.assertEqual(reopened['items'],s['items'])
        self.assertEqual(reopened['contacts'],s['contacts'])
        restored=self.undo('Undo correction')
        for k in ['contacts','items','groups','counts']:
            self.assertEqual(restored[k],self.initial[k])
        reverted=load_workbook(BytesIO(self.call('export')))
        for sheet,cell in [('Register','K21'),('Register','H20'),('Register','H21'),('Contacts','D10')]:
            self.assertIsNone(reverted[sheet][cell].value)
        self.assertEqual(list(reverted['Chaseboard review'].values)[-1][0],'Undo correction')

    def test_partial_correction_never_invents_a_second_field(self):
        s=self.correct('OI-019',email='felix@survey.example')
        self.assertEqual(s['items'][19]['issues'], ['Missing due date'])
        self.assertEqual(s['items'][19]['stage'],'no_due_date')
        self.assertEqual(server.group_for(s,'Felix Arsenault')['items'],['OI-019'])
        draft=self.generate('Felix Arsenault')
        self.call('approve',draft)
        s=self.correct('OI-020',due='2026-12-29')
        self.assertEqual(s['items'][19]['stage'],'not_due')
        self.assertEqual(server.group_for(s,'Felix Arsenault')['approval']['draft'],draft['body'])
        self.assertEqual(s['history'][-1]['ids'],['OI-020'])

    def test_repair_can_use_request_date_instead_of_due_date(self):
        s=self.correct('OI-032',requested='2026-11-30')
        self.assertEqual(s['items'][31]['due'],'2026-12-01')
        self.assertEqual(s['items'][31]['stage'],'friendly')
        self.assertEqual(s['counts']['overdue'],24)
        self.assertEqual(s['counts']['actionable_items'],20)
        wb=load_workbook(BytesIO(self.call('export')))
        self.assertEqual(wb['Register']['J33'].value.date().isoformat(),'2026-11-30')
        self.assertEqual(wb['Register']['K33'].value.date().isoformat(),'2026-12-01')
        self.assertEqual(self.call('preview-interval',{'days_between':10})['counts']['actionable_items'],16)

    def test_only_changed_group_approval_and_draft_revoked_then_restored(self):
        self.call('approve',self.generate())
        draft=self.generate('Bianca Rossi','Reid Calloway')
        before=self.call('approve',draft)['state']
        s=self.correct('OI-032',due='2026-12-24')
        self.assertEqual(server.group_for(before,'Sofia Marchetti'),server.group_for(s,'Sofia Marchetti'))
        self.assertEqual(server.group_for(s,'Bianca Rossi')['items'],['OI-031','OI-032'])
        self.assertIsNone(server.group_for(s,'Bianca Rossi')['draft'])
        self.assertNotIn('Bianca Rossi',s['approvals'])
        self.call('approve',draft,400)
        restored=self.undo('Undo correction')
        self.assertEqual(restored['approvals'],before['approvals'])
        self.assertEqual(restored['groups'],before['groups'])

    def test_skip_reset_when_chase_list_changes_and_receipt_preserves_fixes(self):
        self.call('skip',{'key':'Daniel Cho'})
        self.call('skip',{'key':'Bianca Rossi'})
        s=self.correct('OI-032',due='2026-12-21')
        self.assertEqual(s['skips'],{'Daniel Cho':True})
        self.call('receive',{'id':'OI-031'})
        reopened=engine.load_workbook(self.call('export'))
        self.assertEqual(reopened['items'][30]['received'],self.initial['today'])
        self.assertEqual(server.group_for(reopened,'Bianca Rossi')['items'],['OI-032'])
        self.assertEqual(reopened['items'][31]['due'],'2026-12-21')

    def test_invalid_partial_payload_and_stale_revision_leave_no_trace(self):
        last=self.call('receive',{'id':'OI-007'})['state']
        self.call('correct',dict(id='OI-020',email='test@demo.example',due='2026-12-09'),400)
        self.call('correct',dict(id='OI-020',email='test@demo.example',revision=self.initial['revision']),400)
        self.assertEqual(last,self.call('state'))
        self.undo('Undo receipt')

    def test_ambiguous_contact_and_item_id_rejected(self):
        for cell,value in [('A20','OI-020'),('F20','Other surveyor')]:
            s=engine.load_workbook(workbook_with({('Register',cell):value}))
            with self.assertRaises(ValueError):
                engine.correct_source(s,'OI-020',{'email':'felix@survey.example'})

    def test_all_five_flagged_rows_repaired_with_fictional_inputs(self):
        self.call('escalation',dict(key='Omar Haddad',name='Morgan Shi',email='morgan@demo.example'))
        self.call('escalation',dict(key='Wesley Tan',name='Rita Hall',email='rita@demo.example'))
        self.correct('OI-020',email='felix@demo.example',due='2026-12-23')
        s=self.correct('OI-032',requested='2026-11-22')
        self.assertEqual(s['issues'],[])
        self.assertEqual(s['counts']['ready_groups'],14)
        self.assertEqual(s['counts']['overdue'],25)
        self.assertEqual(s['counts']['actionable_items'],21)
        reopened=engine.load_workbook(self.call('export'))
        self.assertEqual(reopened['items'],s['items'])
        self.assertEqual(reopened['contacts'],s['contacts'])
        for g in reopened['groups']:
            self.generate(g['key'],g['suggested_sender'])
