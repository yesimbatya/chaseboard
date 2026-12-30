"""Regression tests for reply suggestions, with synthetic data and no network."""
from copy import deepcopy
from pathlib import Path
import unittest

import engine
import replies


class GroundingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wb = engine.load_workbook(Path(__file__).parent / "data" / "sample.xlsx")
        cls.one = [r for r in wb["items"] if r["id"] == "OI-002"]
        cls.multiple = [r for r in wb["items"] if r["person"] == "Avery Stone"]

    def check_statement(self, text, expected, target=None, rows=None):
        """Single-statement suggestions must agree in both API result fields."""
        rows = self.one if rows is None else rows
        before = deepcopy(rows)
        direct = replies.analyze(text, rows)
        pieces = replies.analyze_parts(text, rows)
        self.assertEqual(rows, before)
        self.assertEqual(direct["status"], expected, direct)
        self.assertEqual(direct["item_id"], target)
        self.assertEqual(direct["evidence"], text)
        self.assertTrue(direct["reason"])
        self.assertEqual(pieces, [{"quote": text, "intent": expected,
                                  "id": target, "reason": direct["reason"]}])
        return direct["reason"]

    def test_different_object_even_with_an_anchor(self):
        for text in (
            "I've sent the meeting notes you asked for.",
            "I sent our progress photos.",
            "I uploaded the revised grading plan summary.",
            "I attached the north grading plan.",
            "I attached the agenda for the revised grading plan.",
            "OI-002: Invoice attached for the grading plan.",
            "OI-002: I sent the agenda for our call.",
            "OI-002: The meeting notes will be late.",
            "OI-002: I'll share the presentation tomorrow.",
            "I can't send you the meeting notes yet.",
            "I sent the grading plan for Project Birch.",
        ):
            with self.subTest(text=text):
                self.check_statement(text, "review")

    def test_not_a_commitment_to_deliver(self):
        for text in (
            "It's ready on my laptop.",
            "The grading plan is ready for review.",
            "The grading plan is complete.",
            "We expect to finish the grading plan by Friday.",
            "I will have it ready on Monday.",
            "I could submit the grading plan next week.",
            "It should be ready on Thursday.",
            "I will email you later today.",
            "I will forward this email tomorrow.",
            "I will send my status update on Friday.",
            "I will send it if the permit arrives.",
            "You can collect the grading plan on Friday.",
            "The grading plan was approved.",
        ):
            with self.subTest(text=text):
                self.check_statement(text, "review")

    def test_unknown_or_reversed_transfers(self):
        for text in (
            "The engineer says the grading plan has been delivered.",
            "I have the grading plan attached in my drafts.",
            "I forwarded the grading plan to finance.",
            "You just uploaded the grading plan.",
            "We delivered the grading plan to the review board.",
            "I sent it to my office.",
        ):
            with self.subTest(text=text):
                self.check_statement(text, "review")

    def test_reported_transfers_keep_verbatim_evidence(self):
        for text in (
            "I have just uploaded the grading plan.",
            "I sent you OI-002 by email.",
            "OI-002: Sent.",
            "I uploaded OI-002 to your portal this morning.",
            "The revised grading plan, sheet C-201 is attached.",
        ):
            with self.subTest(text=text):
                reason = self.check_statement(text, "reported_received", "OI-002", self.multiple)
                self.assertNotIn("Inferred", reason)
                self.assertIn("Check the file", reason)

    def test_deliveries_and_real_delays(self):
        for text, expected in (
            ("I will email the revised grading plan tomorrow.", "promised"),
            ("We'll forward OI-002 by Tuesday.", "promised"),
            ("I will send the revised grading plan on February 3.", "promised"),
            ("OI-002: We will deliver tomorrow.", "promised"),
            ("The grading plan is blocked pending a permit.", "delayed"),
            ("OI-002 is on hold.", "delayed"),
        ):
            with self.subTest(text=text):
                self.check_statement(text, expected, "OI-002", self.multiple)

    def test_an_implicit_object_requires_one_open_item_and_a_warning(self):
        for text, expected in (
            ("I sent it.", "reported_received"),
            ("I'll send it on Friday.", "promised"),
            ("We are waiting for approval.", "delayed"),
        ):
            with self.subTest(text=text):
                reason = self.check_statement(text, expected, "OI-002")
                self.assertTrue(reason.startswith("Inferred from the only open item. Confirm the match."))
                self.check_statement(text, "review", rows=self.multiple)

    def test_other_items_can_still_be_reviewed_without_promoting_a_claim(self):
        direct, legitimate = "OI-002: I sent the meeting notes.", "I'll forward the servicing brief by Tuesday."
        before = deepcopy(self.multiple)
        parts = replies.analyze_parts(f"{direct} {legitimate}", self.multiple)
        self.assertEqual([(p["quote"], p["id"], p["intent"]) for p in parts],
                         [(direct, None, "review"), (legitimate, "OI-003", "promised")])
        self.assertEqual(self.multiple, before)


if __name__ == "__main__":
    unittest.main()
