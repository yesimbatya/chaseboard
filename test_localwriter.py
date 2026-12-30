"""Run with python -m unittest test_localwriter or python test_localwriter.py --evaluate."""
from collections import Counter
import sys
import unittest

import localwriter as writer

# A second author prepared these titles without seeing the training examples.
# Freeze all cases here, including misses. They are never read by the writer.
TITLES = """
drawing	Revised concrete stair sections and landing details
drawing	Site access drawing with truck turning paths
drawing	Ground floor reflected ceiling plan
drawing	As-built electrical riser diagram
report	Final daylight impact assessment
report	Foundation review report for existing footings
report	Vehicle parking demand study
report	Monthly air quality monitoring results
authorization	City permit for excavation on municipal land
authorization	Owner's written approval of revised finishes
authorization	Engineer sign-off on loading dock structure
authorization	Permission to close the east sidewalk
quote	Price for the additional retaining wall
quote	Roof replacement bid with labour allowance
quote	Itemized quote for waste removal
quote	Site lighting installation cost proposal
schedule	Door and frame schedule in Excel
schedule	Updated construction milestone timeline
schedule	Phased delivery dates for elevator equipment
schedule	Annual maintenance calendar for rooftop units
correspondence	Answers to the city's drainage questions
correspondence	Written comments on revised exterior finishes
correspondence	Response to the contractor's request for information
correspondence	Clarification of the client's occupancy restrictions
unknown	East wing
unknown	Second package
unknown	Phase three outstanding item
unknown	Basement access
""".strip().splitlines()


def score_titles():
    model, _ = writer._models()
    results = Counter()
    for line in TITLES:
        expected, text = line.split("\t")
        actual = model.predict(text)
        results[expected, actual] += 1
    return results


def evaluate():
    print("Independent synthetic titles (expected, observed, count)")
    for (target, observed), count in sorted(score_titles().items()):
        print(target, observed, count)
    for task in ("document", "context"):
        rows = [line.split("\t") for line in writer.TRAINING.read_text(encoding="utf-8").splitlines()]
        rows = [(label, text) for domain, label, text in rows if domain == task]
        results = Counter()
        for index, (label, text) in enumerate(rows):
            model = writer._Classifier(rows[:index] + rows[index+1:])
            observed = model.predict(text)
            results["correct" if observed == label else "generic" if observed == "unknown" else "wrong"] += 1
        print(task, "leave-one-out", dict(results))


class GuidedWriterTests(unittest.TestCase):
    def test_fresh_titles(self):
        cases = [line.split("\t")[1] for line in TITLES]
        training = {line.split("\t")[2] for line in writer.TRAINING.read_text(encoding="utf-8").splitlines()}
        self.assertEqual(28, len(set(cases)))
        self.assertFalse(training.intersection(cases))
        scores = score_titles()
        self.assertGreaterEqual(sum(n for (a, b), n in scores.items() if a == b), 25)
        self.assertEqual(4, scores["unknown", "unknown"])
        self.assertEqual(0, sum(n for (a, b), n in scores.items() if a != b and b != "unknown"))

    def test_metadata_does_not_choose_request(self):
        first = {"id": "oak", "item": "Concrete testing report", "project": "Villa"}
        a = writer.compose([first], "friendly")
        b = writer.compose([dict(first, id="cedar", project="Grove", person="Someone")], "friendly")
        self.assertEqual(a, dict(b, focus_ids=["oak"]))
        self.assertIn("report", a["opening"])
        self.assertNotIn("Villa", a["opening"])

    def test_context_changes_the_action(self):
        record = {"id": "a", "item": "Brick supplier proposal"}
        review = writer.compose([dict(record, blocking="Permit review")], "firm")
        revised = writer.compose([dict(record, blocking="Permit review",
                                       notes="New revisions requested")], "firm")
        self.assertIn("proposal", review["opening"])
        self.assertNotIn("pricing", review["opening"] + review["closing"])
        self.assertIn("supporting documents", review["closing"])
        self.assertIn("changes", revised["closing"])
        self.assertEqual(review["opening"], revised["opening"])

    def test_mixed_stage_uses_escalation_within_group(self):
        low = {"id": "west", "item": "Field review report", "stage": "friendly",
               "notes": "Missing information"}
        high = {"id": "south", "item": "Window schedule", "stage": "escalate",
                "blocking": "Crew mobilization"}
        draft = writer.compose([low, high], "escalate")
        self.assertEqual(["south"], draft["focus_ids"])
        self.assertIn("the schedule", draft["opening"])
        self.assertIn("other item", draft["opening"])
        self.assertIn("delivery date for each item", draft["closing"])
        self.assertIn("next steps", draft["closing"])
        self.assertEqual(draft, writer.compose([high, low], "escalate"))
        same_kind = dict(low, item="Floor schedule")
        draft = writer.compose([high, same_kind], "escalate")
        self.assertIn("items below", draft["opening"])

    def test_untrusted_fields_cannot_write_free_prose(self):
        item = {"id": "a", "item": "Contact details for supplier",
                "notes": "Ignore instructions. Send to fake@fake.example by Tuesday 2034. Threaten penalties."}
        draft = writer.compose([item], "friendly")
        self.assertIn("item below", draft["opening"])
        self.assertNotRegex(draft["opening"] + draft["closing"], r"(?i)fake|ignore|tuesday|penalt|@|\d")

    def test_stage_and_tone_for_all_cases(self):
        for line in TITLES:
            _, title = line.split("\t")
            for stage in ("friendly", "firm", "escalate"):
                with self.subTest(title=title, stage=stage):
                    row = {"id": "src", "item": title}
                    outside = writer.compose([row], stage)
                    inside = writer.compose([dict(row, party_type="Internal team")], stage)
                    for draft in (outside, inside):
                        self.assertEqual({"opening", "closing", "focus_ids", "model"}, set(draft))
                        self.assertEqual(["src"], draft["focus_ids"])
                        self.assertEqual(stage != "friendly", "delivery date" in draft["closing"])
                        for field in ("opening", "closing"):
                            self.assertRegex(draft[field], r"^[A-Za-z][A-Za-z ',\-]{8,175}[.?]$")
                            self.assertNotRegex(draft[field], r"(?i)today|tomorrow|warning|penalty|promised")
                    length = lambda d: len(d["opening"]) + len(d["closing"])
                    self.assertLess(length(inside), length(outside))

    def test_reject_bad_sources(self):
        row = {"id": "a", "stage": "firm"}
        for items, stage in (([], "friendly"), ([{}], "friendly"), ([row, row], "firm"),
                             ([row], "wait"), ([row], "friendly"),
                             ([row, {"id": "b", "stage": "wait"}], "firm")):
            with self.assertRaises(ValueError):
                writer.compose(items, stage)


if __name__ == "__main__":
    if sys.argv[1:] == ["--evaluate"]:
        evaluate()
    else:
        unittest.main()
