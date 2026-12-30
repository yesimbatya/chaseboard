"""Approval and routing regressions using the synthetic workbook.

The injected openings exercise the validator only. No inference or mail here.
"""
from collections import deque
from io import BytesIO
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

import ai
import engine
import server


class ApprovalBoundary(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(
            server, STATE=None, WORKBOOK=None, SOURCE='', DRAFTS={}, UNDO=None,
            HISTORY=deque(maxlen=100), REVIEW_EVENTS=[], REVISION=0,
        )
        isolated.start()
        self.addCleanup(isolated.stop)
        guided = patch.object(ai, 'selected_backend', return_value='guided')
        guided.start()
        self.addCleanup(guided.stop)
        server.load_bytes(server.SAMPLE.read_bytes(), 'sample.xlsx')

    def issue(self, key):
        g = server.group_for(server.STATE, key)
        sender = g['requesters'][0]
        d = ai.generate(server.STATE, g, sender)
        server.DRAFTS[key] = dict(d, sender=sender,
                                  fingerprint=server.fingerprint(server.STATE, g))
        return {'key': key, 'sender': sender, 'body': d['body']}

    def assert_rejected(self, proposal):
        before = server.REVISION
        with self.assertRaises(ValueError):
            server._decision('/api/approve', proposal)
        self.assertEqual(server.REVISION, before)
        self.assertFalse(server.STATE['approvals'])
        self.assertFalse(server.REVIEW_EVENTS)
        self.assertIsNone(server.UNDO)

    def test_model_cannot_add_status_using_allowed_vocabulary(self):
        for recipient, opening in (
            ("Tomas Lindqvist", "I’m following up on the geotechnical report addendum that is ready."),
            ("Daniel Cho", "How is the unit area schedule that is ready?"),
            ("Sofia Marchetti", "I’m following up on the floor plans that are ready."),
        ):
            group = server.group_for(server.STATE,recipient)
            with self.subTest(recipient=recipient), \
                 patch.object(ai, "selected_backend", return_value="llama"), \
                 patch.object(ai, "_backend", return_value=(opening, "injected")) as provider:
                with self.assertRaisesRegex(RuntimeError, "No draft created"):
                    ai.generate(server.STATE, group, group["requesters"][0])
                self.assertEqual(provider.call_count, 2)

    def test_title_article_is_optional_but_the_target_is_not(self):
        item = next(x for x in server.STATE['items'] if x['id'] == 'OI-029')
        good = "Could you clarify what is holding up the permit decision on the wetland setback?"
        ai._validate_sentence(good, item)
        ai._validate_sentence(good.replace("on the", "on"), item)
        for wrong in ("permit decision on the wetland setback that is ready",
                      "wetland setback on the permit decision",
                      "permit decision on the draft plan submission"):
            with self.assertRaises(ValueError):
                ai._validate_sentence("Could you clarify what is holding up the " + wrong + "?", item)

    def test_friendly_greeting_and_facts_without_an_ask(self):
        p = self.issue('Daniel Cho')
        greeting, _, facts, _, signature = p['body'].split('\n\n')
        p['body'] = '\n\n'.join((greeting, 'Hope you are well.', facts, signature))
        result = server._review_input(p)[2]
        checks = {x['name']: x['passed'] for x in result['checks']}
        self.assertTrue(checks['Exact source facts'])
        self.assertFalse(checks['Stage-specific request'])
        self.assertFalse(result['ok'])
        self.assert_rejected(p)

    def test_successful_preview_cannot_authorize_different_text(self):
        for key in ('Daniel Cho', 'Sofia Marchetti', 'Avery Stone'):
            p = self.issue(key)
            self.assertTrue(server._review_input(p)[2]['ok'])
            for addition in ('The client has signed off on the changes.',
                             'Our team has everything else it needs.',
                             'Many thanks for taking a look.', '\u200b'):
                with self.subTest(key=key, addition=addition):
                    edited = p['body'].replace('Thanks,', addition + '\nThanks,')
                    self.assertNotEqual(p['body'], edited)
                    proposal = dict(p, body=edited)
                    result = server._review_input(proposal)[2]
                    self.assertIsNone(result['review'])
                    self.assertFalse(result['ok'])
                    self.assert_rejected(proposal)

    def test_forged_client_metadata_cannot_create_an_authority(self):
        p = self.issue('Sofia Marchetti')
        public = server.group_for(server.public_state(), p['key'])['draft']
        self.assertNotIn('raw', public)
        for field, value in (
            ('raw', {'opening': 'The client has signed off.'}),
            ('validation', {'ok': True}), ('wording', public['wording']),
            ('cc', 'extra@site.example'), ('subject', 'New subject'),
            ('review', {'opening_source': 'Generated'}), ('approved', True),
        ):
            with self.subTest(field=field):
                self.assert_rejected(dict(p, **{field: value}))
        del server.DRAFTS[p['key']]['raw']
        self.assert_rejected(p)

    def test_changed_source_requires_a_new_generation(self):
        p = self.issue('Daniel Cho')
        row = next(i for i in server.STATE['items'] if i['id'] == 'OI-009')
        row['blocking'] = 'Revised dependency'
        self.assert_rejected(p)

    def test_manager_choices_recorded_in_queue_and_history(self):
        p = self.issue('Sofia Marchetti')
        d = server.DRAFTS[p['key']]
        original = d['original_opening']
        sections = p['body'].split('\n\n')
        sections[1] = d['wording']['opening'][1]
        sections[-2] = 'Please share a delivery date.'
        sections[-1] = 'Thank you,\n' + p['sender']
        p['body'] = '\n\n'.join(sections)
        server._decision('/api/approve', p)
        wb = load_workbook(BytesIO(server.export()))
        try:
            records = [r for r in wb['Chaseboard review'].values
                       if r[0] == 'Approved locally' and r[1] == p['key']]
            self.assertEqual(len(records), 2)
            for row in records:
                self.assertEqual(row[8], 'Register matched · wording constrained')
                self.assertEqual(row[10], p['body'])
                self.assertEqual(row[12:15], ('Manager choice', 'opening, request, sign-off', original))
        finally:
            wb.close()
        server._undo()
        self.assertFalse(server.STATE['approvals'])
        self.assertEqual(server.DRAFTS[p['key']]['body'], d['body'])
        self.assertEqual(server.REVIEW_EVENTS[0][10], p['body'])
        self.assertEqual(server.REVIEW_EVENTS[-1][0], 'Undo approval')

    def test_signoff_does_not_reattribute_the_opening(self):
        p = self.issue('Daniel Cho')
        p['body'] = p['body'].replace('Thanks,', 'Kind regards,')
        server._decision('/api/approve', p)
        row = server.REVIEW_EVENTS[-1]
        self.assertEqual(row[12:14], ('Guided wording', 'sign-off'))
        self.assertIn(row[14], p['body'])

    def test_dependency_reversal_retries_and_records_original_failure(self):
        key = 'Tomas Lindqvist'
        bad = 'How is the foundation permit for the geotechnical report addendum coming along?'
        good = 'I’m following up on the geotechnical report addendum for the foundation permit.'
        with patch.object(ai, 'selected_backend', return_value='llama'), \
                patch.object(ai, '_backend', side_effect=[(x, 'fixture') for x in (bad, bad, bad, good)]):
            with self.assertRaises(RuntimeError):
                self.issue(key)
            self.assertNotIn(key, server.DRAFTS)
            p = self.issue(key)
        draft = server.DRAFTS[key]
        self.assertEqual(draft['rejected_attempts'][0]['excerpt'], bad)
        self.assertEqual(draft['retry_count'], 1)
        self.assertIn(good, p['body'])
        self.assert_rejected(dict(p, body=p['body'].replace(good, bad)))
        server._decision('/api/approve', p)
        self.assertEqual(server.REVIEW_EVENTS[-1][12:15], ('AI opening', 'None', good))


class RoutingBoundary(unittest.TestCase):
    def test_cross_role_aliases_rejected_and_same_pair_allowed(self):
        state = engine.load_workbook(server.SAMPLE)
        key = 'Omar Haddad'
        for name, email in (('Other Contact', 'DANIEL.CHO@tessaly.example'),
                            ('Daniel Cho', 'different@site.example'),
                            ('Other Contact', 'claire.dubois@tessaly.example'),
                            ('Claire Dubois', 'different@site.example')):
            with self.subTest(name=name, email=email):
                with self.assertRaises(ValueError):
                    engine.set_escalation_contact(state, key, name, email)
                contact = next(c for c in state['contacts'] if c['person'] == key)
                wb = load_workbook(server.SAMPLE)
                ws = wb['Contacts']
                ws.cell(contact['row'], 5, name)
                ws.cell(contact['row'], 6, email)
                buf = BytesIO()
                wb.save(buf)
                wb.close()
                imported = engine.load_workbook(buf.getvalue())
                self.assertTrue(server.group_for(imported, key)['held'])
        for name, email in (('Claire Dubois', 'claire.dubois@tessaly.example'),
                            ('New Contact', 'unique@site.example')):
            corrected = engine.set_escalation_contact(state, key, name, email)
            group = server.group_for(corrected, key)
            self.assertFalse(group['held'])
            self.assertEqual((group['cc_name'], group['cc']), (name, email))


if __name__ == '__main__':
    unittest.main()
