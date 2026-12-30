"""Regression tests for provenance, source accounting and manual receipt."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from openpyxl import load_workbook

import engine, replies, server
from test_decisions import DecisionTests as _DecisionTests


class SpanTests(unittest.TestCase):
    def setUp(self):
        sample = engine.load_workbook(Path(__file__).parent / "data/sample.xlsx")
        self.rows = [i for i in sample["items"] if i["person"] == "Avery Stone" and i["status"]=="Open"]
        self.projects = {i["project"] for i in sample["items"]}

    def analyze(self,text):
        before = deepcopy(self.rows)
        result = replies.triage(text,self.rows,self.projects)
        self.assertEqual(self.rows,before)
        self.assertEqual(result["source"], text)
        cursor,refs=0,[]
        for span in result["spans"]:
            start,end,idx=span["start"],span["end"],span["part"]
            self.assertEqual(start,cursor)
            self.assertGreater(end,start)
            if idx is not None:
                refs.append(idx)
                excerpt=text[start:end]
                expected=excerpt if result["mode"]=="whole" else excerpt.strip()
                self.assertEqual(result["parts"][idx]["quote"],expected)
            cursor=end
        self.assertEqual(cursor,len(text))
        self.assertEqual(refs,list(range(len(result['parts']))))
        return result

    def manual(self,text):
        result = self.analyze(text)
        self.assertTrue(result["parts"])
        self.assertTrue(all(p["intent"]=="review" and p["id"] is None for p in result["parts"]))
        return result

    def test_oversize_and_quoted_reply_keep_full_text(self):
        for t in ["  OI-002 sent. " + "Details. "*60 + "Wrong file!  ",
                  "OI-002 attached.\n> But not the right file.",
                  "OI-002 attached. "*5, "  🧱 "+("x"*497)]:
            with self.subTest(size=len(t)):
                result=self.manual(t)
                self.assertEqual(result["mode"],"whole")
                self.assertEqual(result["parts"][0]["quote"],t)

    def test_multiple_occurrences_are_not_lost(self):
        for t in ["OI-002 attached. OI-002 attached.", "OI-002 attached. Uploaded the revised grading plan.",
                  "OI-002 attached. OI-002 delayed.", "OI-002 attached. Actually disregard, wrong file."]:
            result=self.manual(t)
            self.assertEqual(len(result["parts"]),2)

    def test_reversal_wrong_project_and_closed_id(self):
        for t in ["The revised grading plan is delayed no longer.", "The Elm grading plan is attached.",
                  "OI-002 for Project Birch attached.", "Re-sent OI-042 for your records.",
                  "I've sent the meeting notes you asked for.", "It's ready on my laptop."]:
            with self.subTest(text=t):
                self.manual(t)

    def test_partial_result_and_courtesy_source(self):
        result=self.analyze(" Hi! \n  I've attached the revised grading plan. OI-003 is ready on my laptop. Thanks. ")
        self.assertEqual([p["intent"] for p in result["parts"]],["reported_received","review"])
        self.assertEqual([v["part"] for v in result["spans"]],[None,0,1,None])

    def test_failed_parser_preserves_all_occurrences(self):
        with patch.object(replies,"_resolve",side_effect=RuntimeError("synthetic failure")):
            text="  I sent OI-002.\n🗂 Correction pending.  "
            result=self.manual(text)
            self.assertIn('unavailable',result['parts'][0]['reason'])
            self.assertEqual(result['parts'][0]['quote'],text)


class ReplyLifecycle(unittest.TestCase):
    setUpClass = classmethod(_DecisionTests.setUpClass.__func__)
    tearDownClass = classmethod(_DecisionTests.tearDownClass.__func__)
    setUp = _DecisionTests.setUp
    call = _DecisionTests.call
    generate = _DecisionTests.generate

    def book(self):
        wb = load_workbook(BytesIO(self.call('export')))
        return {s.title:list(s.values) for s in wb}

    def test_manual_review_does_not_bypass_an_approval(self):
        draft = self.generate("Avery Stone")
        before=self.call("approve",draft)["state"]
        original=self.book()
        for t in ["The revised grading plan is delayed no longer.", "OI-002 attached. OI-002 delayed.",
                  "The Elm grading plan is attached.", "OI-002 attached. "*40, "Unrelated note."]:
            answer=self.call("reply",dict(key=draft['key'],revision=before['revision'],text=t))
            self.assertEqual(answer['status'],'review')
            self.assertIsNone(answer['item_id'])
            self.assertEqual(answer['source'],t)
            self.assertEqual(self.call("state"),before)
            self.assertEqual(self.book(),original)
        claim=self.call("reply",dict(key=draft["key"],text="I have attached the revised grading plan."))
        self.assertEqual((claim["item_id"],claim["status"]),("OI-002","reported_received"))
        self.assertEqual(self.call("state"),before)
        payload=dict(via='reply',id="OI-002",revision=before["revision"])
        for invalid in [payload,dict(payload,attested=False),dict(payload,attested=1),
                        dict(payload,attested=True,revision=before["revision"]-1)]:
            self.call('receive',invalid,400)
        self.assertEqual(self.book(),original)
        after=self.call("receive",dict(payload,attested=True))['state']
        self.assertNotIn("Avery Stone",after["approvals"])
        self.assertIsNone(server.group_for(after,"Avery Stone")["draft"])
        self.assertEqual(after["counts"]["overdue"],23)
        self.call("approve",dict(draft,revision=after["revision"]),400)
        self.assertIn("Reply · operator attested",self.book()["Chaseboard review"][-1][8])

    def test_direct_receipt_distinct(self):
        self.call("receive",dict(id="OI-007",revision=self.initial["revision"]))
        self.assertIn("Manual entry",self.book()["Chaseboard review"][-1][8])


# Avoid unittest discovering the imported helper class as another suite.
del _DecisionTests
