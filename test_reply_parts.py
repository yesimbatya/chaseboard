"""Synthetic reply safety, grounding, abstention and attribution."""
from copy import deepcopy
from pathlib import Path
import unittest

import engine
import replies


class ReplyEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state = engine.load_workbook(Path(__file__).parent / 'data' / 'sample.xlsx')
        cls.avery = [r for r in cls.state["items"] if r["person"] == "Avery Stone"]
        cls.floor = [r for r in cls.state["items"] if r["id"] == "OI-007"]

    def assert_manual(self, text, rows):
        result = replies.analyze_parts(text, rows)
        self.assertTrue(result)
        for part in result:
            self.assertIn(part['quote'], text)
            self.assertIsNone(part['id'], part)
            self.assertEqual(part['intent'], 'review', part)
            self.assertTrue(part['reason'])

    def test_title_match_with_multiple_intents_preserves_source(self):
        statements = [
            "I’ve attached the revised grading plan.",
            "The servicing brief is delayed.",
            "I'll send the fee proposal on Thursday.",
        ]
        before = deepcopy(self.state)
        answer = replies.analyze_parts('  '.join(statements), self.avery)
        self.assertEqual([r["quote"] for r in answer], statements)
        self.assertEqual([r["id"] for r in answer], ['OI-002','OI-003','OI-004'])
        self.assertEqual([r["intent"] for r in answer], ['reported_received','delayed','promised'])
        self.assertEqual(before, self.state)
        self.assertTrue(all(set(r) == {'quote', 'id', 'intent', 'reason'} for r in answer))

    def test_four_independent_ids_in_order(self):
        answer = replies.analyze_parts(
            'OI-003 delayed.\nOI-001 — Attached.\nOI-004 — I will deliver tomorrow.\nOI-002: Sent.',
            self.avery)
        self.assertEqual([(r['id'], r['intent']) for r in answer], [
            ('OI-003','delayed'), ('OI-001','reported_received'),
            ('OI-004','promised'), ('OI-002','reported_received')])

    def test_mixed_delivery_and_delay_in_one_statement(self):
        for text in [
            "I sent the grading plan and the servicing brief is delayed.",
            "OI-002 and OI-003 have been sent.",
            "OI-002: I attached the fee proposal.",
            "I have attached the grading plan and the brief.",
            "OI-002 was sent but it is still on hold.",
            "I have attached the plan.",
        ]:
            with self.subTest(text=text):
                self.assert_manual(text,self.avery)

    def test_retraction_and_repeat_claims(self):
        for text in [
            "I attached the revised grading plan. That was the wrong one.",
            "I sent the grading plan. The grading plan is delayed.",
            "OI-002 attached. OI-002 delayed.",
            "OI-002 attached. Sorry, not yet.",
            "OI-002 attached. Everything else later.",
        ]:
            with self.subTest(text=text):
                self.assert_manual(text,self.avery)

    def test_bad_files(self):
        for text in [
            'I attached nothing.', 'Attached the previous version.', 'I have attached the first draft.',
            'I attached an old version.', 'I have attached just the cover sheet.',
            'I emailed you the screenshot.', 'The file is attached. It is corrupted.',
            'I sent a blank file.', 'I attached a scanned receipt for the plans.',
            'Your colleague says he sent the plans.', 'I hope it is attached.',
            'I have attached only the title page.', 'I sent the wrong revision.',
            'I have uploaded an incomplete set.', 'Please disregard the attached plans.',
            'I sent it as a test file.', 'I sent the invalid version.', 'I just sent the cancelled plan.',
        ]:
            with self.subTest(text=text):
                claim = 'OI-007 ' + text
                self.assert_manual(claim, self.floor)
                self.assertEqual(replies.analyze(claim, self.floor)['status'], 'review')

    def test_same_generic_noun_different_discipline(self):
        for text in ['I sent the electrical plan.', 'I attached the grading plans.',
                     'OI-007: I attached the roof plan.']:
            self.assert_manual(text, self.floor)

    def test_wrong_sheet_or_project_despite_correct_id(self):
        for text in ["OI-002: Revised grading plan, sheet C-302 attached.",
                     "OI-002: Project Birch grading plan attached."]:
            self.assert_manual(text, self.avery)
        good = "OI-002: Project Alder grading plan, sheet C-201 attached."
        self.assertEqual(replies.analyze_parts(good, self.avery)[0]['id'], "OI-002")

    def test_disputed_delay_and_reversed_direction(self):
        for text in ["We are not delayed.", "The floor plan is no longer on hold.",
                     "You attached the floor plan.", "I sent it to another consultant.",
                     "Please check whether I sent the plans."]:
            with self.subTest(text=text):
                self.assert_manual(text, self.floor)

    def test_courtesy_does_not_erase_grounded_evidence(self):
        answer = replies.analyze_parts("Hi! The grading plan is attached. Thanks.", self.avery)
        self.assertEqual(len(answer), 1)
        self.assertEqual(answer[0]['quote'], "The grading plan is attached.")
        self.assertEqual(answer[0]['id'], 'OI-002')

    def test_ambiguous_title_collision(self):
        items = [dict(id='X-101', item='Grading plan north'),
                 dict(id='X-102', item='Grading plan south')]
        self.assert_manual('The grading plan is attached.', items)
        self.assertEqual(replies.analyze_parts('X-102: Attached the grading plan.', items)[0]['id'], 'X-102')

    def test_no_claim_for_unknown_item_or_quoted_thread(self):
        for text in ['OI-042 attached.', 'OI-999 — Sent.', 'OI 003: Attached.',
                     'OI-001 attached.\n> OI-002 sent.', 'OI-003 attached.\nFrom: sample@example.com',
                     'OI-002 attached. ' * 5, 'OI-002 attached' + ('!' * 500), '']:
            with self.subTest(text=text):
                self.assert_manual(text, self.avery)

    def test_human_check_for_unrelated_or_conditional_promises(self):
        for text in ["I'll send an update tomorrow on when to expect the plans.",
                     'We will have lunch at noon.', 'The plans are ready for pickup.',
                     'I might send this today.', 'I will send it if the permit arrives.',
                     'You should already have it.']:
            with self.subTest(text=text):
                self.assert_manual(text, self.floor)

    def test_ambiguous_message_does_not_swallow_separate_identifiable_updates(self):
        results = replies.analyze_parts('Have you got the servicing brief? The grading plan is attached.', self.avery)
        self.assertEqual([(r["id"],r["intent"]) for r in results],
                         [(None,"review"),("OI-002","reported_received")])


if __name__ == "__main__":
    unittest.main()
