"""Workbook and localhost regression tests. The race tests use a controlled stub,
not a language model. Run test_e2e.py separately to exercise genuine inference.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time
from http.client import HTTPConnection
from io import BytesIO
import json
import threading
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

import ai
from ai import generate as generate_for_race
import engine
import server


def workbook_with(changes):
    wb = load_workbook(server.SAMPLE)
    for (sheet, address), value in changes.items():
        wb[sheet][address] = value
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


class RegisterReliability(unittest.TestCase):
    def test_all_overdue_stages_and_groups(self):
        state = engine.load_workbook(server.SAMPLE)
        expected = {
            "escalate": [1, 5, 11, 29],
            "firm": [2, 7, 15, 21, 24, 33, 39],
            "friendly": [3, 4, 9, 12, 19, 25, 31, 35],
            "wait": [6, 17, 27, 37],
            "invalid": [32],
        }
        for stage, ids in expected.items():
            self.assertEqual([x['id'] for x in state['items'] if x['stage'] == stage],
                             [f'OI-{i:03}' for i in ids])
        ready = [g for g in state['groups'] if not g['held']]
        self.assertEqual(len(ready), 11)
        self.assertEqual(sum(len(g['items']) for g in ready), 15)
        self.assertEqual({g['person'] for g in state['groups'] if g['held']},
                         {'Felix Arsenault', 'Omar Haddad', 'Wesley Tan'})

    def test_ambiguous_headers_or_settings_and_empty_register_rejected(self):
        for edits in [
            {('Register', 'S1'): 'Item ID'},
            {('Contacts', 'G1'): 'Name'},
            {('Settings', 'A14'): 'Days between reminders', ('Settings', 'B14'): 11},
        ]:
            with self.subTest(edits=edits), self.assertRaisesRegex(ValueError, "duplicate"):
                engine.load_workbook(workbook_with(edits))
        wb = load_workbook(server.SAMPLE)
        wb['Register'].delete_rows(2, 42)
        buf = BytesIO()
        wb.save(buf)
        with self.assertRaisesRegex(ValueError, "no items"):
            engine.load_workbook(buf)

    def test_bad_cells_visible_without_aborting_other_rows(self):
        state = engine.load_workbook(workbook_with({
            ('Register', 'O2'): datetime(2026, 9, 8),
            ('Register', 'K10'): time(13, 45),
            ('Register', 'J8'): None,
        }))
        json.dumps(state)
        for row in [0, 8, 6]:
            self.assertEqual(state['items'][row]['stage'], 'invalid')
        self.assertEqual(len(state['items']), 42)
        self.assertEqual(server.group_for(state, "Avery Stone")['items'], ['OI-002', 'OI-003', 'OI-004'])

    def test_ambiguous_mailbox_and_self_escalation_held(self):
        state = engine.load_workbook(workbook_with({
            ('Contacts', 'D5'): 'avery.stone@corvane.example',
            ('Register', 'H10'): 'avery.stone@corvane.example',
            ('Contacts', 'F2'): 'avery.stone@corvane.example',
        }))
        self.assertTrue(server.group_for(state, "Daniel Cho")['held'])
        self.assertTrue(server.group_for(state, "Avery Stone")['held'])
        with self.assertRaisesRegex(ValueError, 'differ'):
            engine.set_escalation_contact(state, "Omar Haddad", "Test Lead", "omar.haddad@velloway.example")
        self.assertFalse(engine.valid_email('test@demo.example;extra'))
        self.assertFalse(engine.valid_email('test@demo..example'))

    def test_address_case_does_not_create_false_hold(self):
        state = engine.load_workbook(workbook_with({('Register', 'H3'): 'AVERY.STONE@CORVANE.EXAMPLE'}))
        self.assertFalse(server.group_for(state, "Avery Stone")['held'])

    def test_no_receipt_for_missing_or_ambiguous_id(self):
        state = engine.load_workbook(workbook_with({
            ('Register', 'A3'): 'oi-001',
            ('Register', 'A4'): None,
        }))
        for bad_id in ['OI-001', 'oi-001', None]:
            with self.subTest(item=bad_id), self.assertRaises(ValueError):
                engine.mark_received(state, bad_id)

    def test_approval_cannot_reappear_when_old_value_is_restored(self):
        state = engine.approve_group(engine.load_workbook(server.SAMPLE), "Daniel Cho", draft="Fixture")
        for days in [10, 7]:
            state['settings']['days_between_reminders'] = days
            state = engine.recalculate(state)
            self.assertIsNone(server.group_for(state, "Daniel Cho")['approval'])
            self.assertNotIn("Daniel Cho", state['approvals'])


class LocalHandler(server.Handler):
    def log_message(self, fmt, *args):
        pass


class ServerReliability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.ThreadingHTTPServer(('127.0.0.1', 0), LocalHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join()

    def call(self, endpoint, params=None, status=200):
        con = HTTPConnection('127.0.0.1', self.httpd.server_port, timeout=10)
        try:
            if params is None:
                con.request('GET', '/api/' + endpoint)
            elif isinstance(params, bytes):
                con.request('POST', '/api/' + endpoint, params, {'Content-Type': 'application/octet-stream'})
            else:
                con.request('POST', '/api/' + endpoint, json.dumps(params), {'Content-Type': 'application/json'})
            response = con.getresponse()
            body = response.read()
            self.assertEqual(response.status, status, body[:400])
            return body if endpoint == 'export' else json.loads(body)
        finally:
            con.close()

    def setUp(self):
        self.state = self.call('load', server.SAMPLE.read_bytes())

    def test_corrupt_workbook_leaves_previous_session_intact(self):
        error = self.call('load', b'not an Excel file', 400)
        self.assertIn('.xlsx', error['error'])
        self.assertEqual(self.call('state'), self.state)

    def test_escalation_fix_round_trip_and_literal_text_in_excel(self):
        # Even an Excel-like name must stay a literal, never a formula.
        params = {'key': 'Omar Haddad', 'name': '=TEST', 'email': 'test@fake.example'}
        state = self.call('escalation', params)['state']
        self.assertEqual(state['counts']['issues'], 4)
        self.assertEqual(state['counts']['held_groups'], 2)
        self.assertFalse(state['items'][10]['issues'])
        result = self.call('export')
        wb = load_workbook(BytesIO(result))
        self.assertEqual(wb['Contacts']['E6'].data_type, 's')
        self.assertEqual(wb['Contacts']['E6'].value, '=TEST')
        self.assertEqual(wb['Contacts']['F6'].value, 'test@fake.example')
        self.assertIn('Chaseboard review', wb.sheetnames)
        restored = self.call('load', result)
        self.assertEqual(restored['counts'], state['counts'])
        self.assertEqual(server.group_for(restored, 'Omar Haddad')['cc'], params['email'])

    def test_revision_and_sender_checks_precede_model_call(self):
        with patch.object(ai, 'generate') as generate:
            self.call('generate', {'key': 'Avery Stone'}, 400)
            self.call('generate', {'key': 'Wesley Tan'}, 400)
            self.call('settings', {'days_between': 10})
            self.call('generate', {'key': 'Daniel Cho', 'revision': self.state['revision']}, 400)
            self.call('receive', {'id': 'OI-009', 'revision': self.state['revision']}, 400)
            generate.assert_not_called()
        self.assertEqual(self.call('state')['counts']['overdue'], 24)

    def _draft_stub(self, state, group, sender):
        # Exercise real guided assembly so a delayed result also carries
        # the exact original wording required by the review service.
        with patch.object(ai, 'selected_backend', return_value='guided'):
            return generate_for_race(state, group, sender)

    def run_during_generation(self, action):
        started = threading.Event()
        resume = threading.Event()

        def delayed(*args):
            started.set()
            if not resume.wait(5):
                raise RuntimeError("Test timed out waiting for concurrent action")
            return self._draft_stub(*args)

        with patch.object(ai, 'generate', delayed), ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(self.call, 'generate', {'key': 'Daniel Cho'}, 400)
            try:
                self.assertTrue(started.wait(5))
                action()
            finally:
                resume.set()
            self.assertIn("changed", waiting.result(timeout=5)['error'])
        return server.group_for(self.call('state'), 'Daniel Cho')

    def test_skip_cannot_be_undone_by_late_generation(self):
        group = self.run_during_generation(lambda: self.call('skip', {'key': 'Daniel Cho'}))
        self.assertTrue(group['skipped'])
        self.assertIsNone(group['draft'])

    def test_reimport_discards_work_even_when_the_workbook_is_identical(self):
        group = self.run_during_generation(lambda: self.call('load', server.SAMPLE.read_bytes()))
        self.assertIsNone(group['draft'])

    def test_approval_survives_late_generation_and_export_records_receipt(self):
        params = {'key': 'Daniel Cho'}
        with patch.object(ai, 'generate', self._draft_stub):
            generated = self.call('generate', params)
            draft = generated['draft']
        proposal = dict(params, sender=server.group_for(generated['state'], params['key'])['draft']['sender'], body=draft['body'], revision=generated['state']['revision'])
        group = self.run_during_generation(lambda: self.call('approve', proposal))
        self.assertEqual(group['approval']['draft'], draft['body'])
        self.call('skip', params, 400)
        self.call('generate', params, 400)
        self.call('receive', {'id': 'OI-009'})
        self.call('settings', {'days_between': 10})
        exported = self.call('export')
        wb = load_workbook(BytesIO(exported))
        rows = list(wb['Chaseboard review'].values)
        self.assertIn('No email sent', rows[0][0])
        self.assertTrue(any(r[0] == 'Approved locally' and r[10] == draft['body'] for r in rows))
        self.assertTrue(any(r[0] == 'Received' and r[3] == 'OI-009' for r in rows))
        self.assertEqual(wb['Register']['N10'].value, 0)
        reloaded = self.call('load', exported)
        self.assertEqual(reloaded['counts']['overdue'], 23)
        self.assertEqual(reloaded['settings']['days_between_reminders'], 10)
        self.assertEqual(reloaded['items'][8]['received'], '2026-12-29')
        self.assertFalse(reloaded['approvals'])


if __name__ == '__main__':
    unittest.main()
