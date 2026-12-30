"""Operator-facing golden checks for draft layout, attribution and requests."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import ai
import engine


class WritingChecks(TestCase):
    def setUp(self):
        self.state = engine.load_workbook(Path(__file__).parent / "data" / "sample.xlsx")
        self.groups = {g["key"]: g for g in self.state["groups"]}

    def write(self, group):
        with patch("ai.selected_backend", return_value="guided"):
            return ai.generate(self.state, group, group["requesters"][0])

    def test_every_routable_group_has_a_project_subject_and_one_block_per_item(self):
        for group in self.groups.values():
            if group["held"]:
                continue
            draft = self.write(group)
            body = draft["body"]
            self.assertEqual(group["items"], ai._source_ids(body))
            self.assertEqual(len(group["items"]), body.count("\n   Due "))
            self.assertIn(" — ", draft["subject"])
            for item in ai._items(self.state,group):
                self.assertIn(item["project"].removeprefix("Project "), draft["subject"])
                self.assertIn(item["item"], body)
                self.assertIn(item["due"], body)
                if item["blocking"]:
                    self.assertIn(item["blocking"], body)
                if item["notes"]:
                    self.assertNotIn(item["notes"], body)

    def test_mixed_stage_keeps_contact_and_asks_for_each_date(self):
        group = self.groups["Avery Stone"]
        draft = self.write(group)
        self.assertIn("I’ve copied Renee ", draft["body"])
        self.assertIn("delivery date for each item", draft["body"])
        self.assertNotIn("escalation contact", draft["body"])
        self.assertFalse(ai.verify_draft(self.state,group,draft["body"].replace("Renee","Taylor"))["ok"])

    def test_do_not_swap_or_duplicate_dates(self):
        group = self.groups["Avery Stone"]
        items = ai._items(self.state,group)
        a,b = [ai._fact_line(i).splitlines()[1] for i in items[:2]]
        body = self.write(group)["body"]
        swap = body.replace(a,"TEMP").replace(b,a).replace("TEMP",b)
        duplicate = body.replace(a, a+"\n"+a)
        for modified in (swap, duplicate):
            self.assertFalse(ai.verify_draft(self.state,group,modified)["ok"])

    def test_multiple_items_can_share_a_date_and_dependency(self):
        group = self.groups["Avery Stone"]
        a,b = ai._items(self.state,group)[:2]
        b["due"] = a["due"]
        self.assertTrue(self.write(group)["validation"]["ok"])

    def test_real_names_do_not_mask_invented_calendar_claims(self):
        group = dict(self.groups["Tomas Lindqvist"], person="May Chan",
                     cc_name="June Yang", requesters=["Jan Case"])
        draft = self.write(group)
        self.assertTrue(draft["validation"]["ok"])
        edited = draft["body"].replace("Thanks,", "Please send by June.\nThanks,")
        self.assertFalse(ai.verify_draft(self.state,group,edited)["ok"])

    def test_exact_greeting_and_source_checks_still_allow_signoff_edit(self):
        group = self.groups["Sofia Marchetti"]
        draft = self.write(group)
        body = draft["body"].replace("Thanks,", "Thank you,")
        self.assertTrue(ai.verify_draft(self.state,group,body)["ok"])
        self.assertFalse(ai.verify_draft(self.state,group,body.replace("Sofia","Cara"))["ok"])
        self.assertFalse(ai.verify_draft(self.state,group,body.replace("levels 2","levels 3"))["ok"])
