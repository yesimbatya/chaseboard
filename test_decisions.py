"""Exercise review decisions through the real HTTP handler and guided writer."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
import json
import os
import threading
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

import ai
import server


class ReviewHandler(server.Handler):
    def log_message(self, fmt, *args):
        pass


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), ReviewHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()

    def call(self, path, data=None, status=200):
        connection = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=10)
        try:
            if data is None:
                connection.request('GET', '/api/' + path)
            else:
                connection.request('POST', '/api/' + path, json.dumps(data), {'Content-Type': 'application/json'})
            response = connection.getresponse()
            content = response.read()
            self.assertEqual(response.status, status, content[:200])
            return content if path == 'export' else json.loads(content)
        finally:
            connection.close()

    def setUp(self):
        env = patch.dict(os.environ, PATRY_AI_BACKEND='guided')
        env.start()
        self.addCleanup(env.stop)
        self.initial = self.call('load', {'sample': True})

    def generate(self, name='Sofia Marchetti', sender='Dana Kessler'):
        r = self.call('generate', {'key': name, 'sender': sender})
        return {'key': name, 'sender': sender, 'body': r['draft']['body'], 'revision': r['state']['revision']}

    def test_http_review_requires_an_explicit_complete_proposal(self):
        draft = self.generate()
        initial = self.call('state')
        for missing in ('key', 'sender', 'body', 'revision'):
            for bad in ({k:v for k,v in draft.items() if k != missing}, dict(draft, **{missing: None})):
                for endpoint in ('check', 'approve'):
                    self.call(endpoint, bad, 400)
        for rev in (True, float(draft['revision']), str(draft['revision'])):
            for endpoint in ('check','approve'):
                self.call(endpoint,dict(draft,revision=rev),400)
        self.assertEqual(initial, self.call('state'))
        self.assertTrue(self.call('check', draft)['validation']['ok'])
        self.assertIn(draft['key'],self.call('approve', draft)['state']['approvals'])

    def undo(self, expected):
        state = self.call('state')
        self.assertEqual(state['undo'], {'label': expected})
        result = self.call('undo', {'revision': state['revision']})['state']
        self.assertIsNone(result['undo'])
        self.assertEqual(result['revision'], state['revision'] + 1)
        self.assertEqual(result['history'][-1]['label'], expected)
        return result

    def test_live_validation_is_nonmutating_and_rechecked_on_approve(self):
        draft = self.generate()
        before = self.call('state')
        for bad in [
            draft['body'].replace('2026-12-18', '2026-12-19'),
            draft['body'].replace('delivery date', 'time'),
            draft['body'].replace('Thanks,', 'Please reply by Thursday.'),
            draft['body'].replace('Dana Kessler', 'Other Requester'),
            '',  # an empty text area is an invalid draft, not a server failure
        ]:
            with self.subTest(edited=bad):
                payload = dict(draft, body=bad)
                validation = self.call('check', payload)['validation']
                self.assertFalse(validation['ok'])
                self.assertTrue(validation['errors'])
                error = self.call('approve', payload, 400)['error']
                self.assertIn(validation['errors'][0], error)
                self.assertEqual(self.call('state'), before)
        payload = dict(draft, body=draft['body'].replace('Thanks,', 'Thank you,'))
        check = self.call('check', payload)['validation']
        self.assertTrue(check['ok'])
        self.assertEqual(len(check['checks']), 6)
        self.assertEqual(self.call('state'), before)
        approved = self.call('approve', payload)['state']
        self.assertEqual(approved['approvals'][draft['key']]['draft'], payload['body'])
        self.assertEqual(server.group_for(approved, draft['key'])['draft']['validation'], check)
        for sender in ['Dana Kessler', 'Other Requester']:
            self.call('check', dict(payload, sender=sender), 400)
        reverted = self.undo('Undo approval')
        self.assertEqual(reverted['groups'], before['groups'])
        self.assertNotIn(draft['key'], reverted['approvals'])

    def test_explicit_sender_required_and_stale_check_blocked(self):
        self.call('check', {'key': 'Avery Stone'}, 400)
        draft = self.generate('Avery Stone')
        self.assertTrue(self.call('check', draft)['validation']['ok'])
        for sender in ['', 'Reid Calloway', 'Unknown']:
            self.call('check', dict(draft, sender=sender), 400)
            self.call('approve', dict(draft, sender=sender), 400)
        self.call('check', dict(draft, revision=self.initial['revision']), 400)
        self.call('check', dict(draft, body=23), 400)
        self.call('check', dict(draft, body='a' * 32768), 400)

    def test_mixed_receipt_undo_restores_approval_and_records_both_in_export(self):
        draft = self.generate('Avery Stone')
        approved = self.call('approve', draft)['state']
        receipt = self.call('receive', {'id': 'OI-001'})['state']
        self.assertEqual(receipt['counts']['overdue'], 23)
        self.assertNotIn('Avery Stone', receipt['approvals'])
        self.assertEqual(server.group_for(receipt, 'Avery Stone')['stage'], 'firm')
        self.assertEqual(receipt['history'][-1]['ids'], ['OI-001'])
        self.assertEqual(receipt['history'][-1]['person'], 'Avery Stone')
        restored = self.undo('Undo receipt')
        for key in ['groups', 'approvals', 'items', 'counts']:
            self.assertEqual(restored[key], approved[key])
        self.assertEqual([e['label'] for e in restored['history']],
                         ['Drafted', 'Approved locally', 'Received', 'Undo receipt'])
        wb = load_workbook(BytesIO(self.call('export')))
        self.assertEqual(wb['Register']['L2'].value, 'Open')
        self.assertIsNone(wb['Register']['M2'].value)
        self.assertEqual(wb['Register']['N2'].value, 2)
        audited = list(wb['Chaseboard review'].values)
        self.assertEqual([r[0] for r in audited[-2:]], ['Received', 'Undo receipt'])
        self.assertEqual(audited[-1][3], 'OI-001')
        self.assertTrue(any(r[0]=='Approved locally' and r[10]==draft['body'] for r in audited))
        self.call('undo', {}, 400)

    def test_skip_and_restore_individually_reversible(self):
        draft = self.generate('Daniel Cho', 'Reid Calloway')
        before = self.call('state')
        key = {'key': draft['key']}
        self.call('skip', key)
        restored = self.undo('Undo skip')
        self.assertEqual(restored['groups'], before['groups'])
        skipped = self.call('skip', key)['state']
        self.assertEqual(self.call('skip', key)['state'], skipped)
        self.call('restore', key)
        result = self.undo('Undo restore')
        self.assertEqual(result['skips'], skipped['skips'])
        self.assertEqual(result['groups'], skipped['groups'])

    def test_undo_contact_restores_hold_in_export(self):
        contact = {'key': 'Omar Haddad', 'name': 'Riley Lee', 'email': 'riley@demo.example'}
        updated = self.call('escalation', contact)['state']
        self.assertEqual(updated['counts']['held_groups'], 2)
        self.assertEqual(updated['history'][-1]['ids'], ['OI-011','OI-012'])
        reverted = self.undo('Undo contact change')
        self.assertEqual(reverted['contacts'], self.initial['contacts'])
        self.assertEqual(reverted['groups'], self.initial['groups'])
        self.assertEqual(reverted['escalation_overrides'], {})
        wb = load_workbook(BytesIO(self.call('export')))
        self.assertIsNone(wb['Contacts']['F6'].value)
        self.assertEqual(list(wb['Chaseboard review'].values)[-1][0], 'Undo contact change')

    def test_interval_preview_equals_commit_and_undo_recovers_review(self):
        self.call('skip', {'key':'Avery Stone'})
        self.call('approve', self.generate())
        before = self.call('state')
        result = self.call('preview-interval', {'days_between':10})
        self.assertEqual(self.call('state'), before)
        self.assertEqual([row['id'] for row in result['changes']], ['OI-005','OI-007','OI-021','OI-033'])
        self.assertEqual(result['changes'][1],
                         {'id':'OI-007','person':'Sofia Marchetti','before':'firm','after':'wait'})
        self.assertEqual(result['counts']['actionable_items'], 15)
        self.assertEqual(result['counts']['overdue'], 24)
        self.assertEqual(result['counts']['ready_groups'], 7)
        committed = self.call('settings', {'days_between':10})['state']
        self.assertEqual(committed['counts'], result['counts'])
        self.assertFalse(committed['approvals'])
        self.assertFalse(committed['skips'])
        result = self.undo('Undo interval change')
        for key in ['counts', 'approvals', 'skips', 'groups', 'settings']:
            self.assertEqual(result[key], before[key])

    def test_bad_interval_and_noop_preserve_previous_undo(self):
        before = self.call('receive', {'id':'OI-007'})['state']
        for val in [True, False, 0, -2, 366, '10', 10.5, None]:
            with self.subTest(val=val):
                for action in ['settings', 'preview-interval']:
                    self.call(action, {'days_between':val}, 400)
        self.assertEqual(self.call('preview-interval', {'days_between':7})['changes'], [])
        self.assertEqual(self.call('settings', {'days_between':7})['state'], before)
        self.undo('Undo receipt')

    def test_reimport_and_generation_clear_undo_only_on_success(self):
        self.assertIsNone(self.initial['undo'])
        self.assertEqual(self.initial['history'], [])
        before = self.call('skip', {'key':'Daniel Cho'})['state']
        self.call('load', {}, 400)
        self.call('generate', {'key':'Omar Haddad'}, 400)
        self.assertEqual(self.call('state'), before)
        self.generate()
        after = self.call('state')
        self.assertIsNone(after['undo'])
        self.assertEqual([e['label'] for e in after['history']], ['Skipped','Drafted'])
        self.call('undo', {}, 400)
        self.call('restore', {'key':'Daniel Cho'})
        reloaded = self.call('load', {'sample':True})
        self.assertIsNone(reloaded['undo'])
        self.assertEqual(reloaded['history'], [])
        self.call('undo', {}, 400)

    def test_stale_undo_and_interval_preview_rejected(self):
        before = self.call('skip', {'key':'Avery Stone'})['state']
        current = self.call('receive', {'id':'OI-007'})['state']
        stale = {'revision':before['revision']}
        self.call('undo', stale, 400)
        self.call('preview-interval', dict(stale, days_between=10), 400)
        self.assertEqual(self.call('state'), current)
        after = self.undo('Undo receipt')
        self.assertEqual(after['skips'], before['skips'])

    def test_undo_while_model_running_invalidates_pending_result(self):
        before = self.call('receive', {'id':'OI-007'})['state']
        ready = threading.Event()
        proceed = threading.Event()
        real_generate = ai.generate

        def paused(*args):
            ready.set()
            if not proceed.wait(5):
                raise RuntimeError("No response during concurrent test")
            return real_generate(*args)

        with patch.object(ai,'generate',paused), ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.call, 'generate', {'key':'Daniel Cho', 'revision':before['revision']}, 400)
            try:
                self.assertTrue(ready.wait(3))
                self.undo('Undo receipt')
            finally:
                proceed.set()
            self.assertIn('changed',future.result(timeout=6)['error'])
        after = self.call('state')
        self.assertEqual(after['groups'], self.initial['groups'])
        self.assertIsNone(server.group_for(after,'Daniel Cho')['draft'])

    def test_activity_feed_bounded_without_truncating_excel_history(self):
        for i in range(101):
            self.call('restore' if i%2 else 'skip', {'key':'Daniel Cho'})
        history = self.call('state')['history']
        self.assertEqual(len(history),100)
        self.assertEqual(history[0]['label'],'Restored')
        self.assertEqual(history[-1]['label'],'Skipped')
        self.assertEqual(set(history[-1]), {'person','label','ids','detail'})
        wb = load_workbook(BytesIO(self.call('export')))
        audit = list(wb['Chaseboard review'].values)
        index = next(i for i,row in enumerate(audit) if str(row[0]).startswith('Session history'))
        self.assertEqual(len(audit[index+2:]),101)


if __name__ == '__main__':
    unittest.main()
