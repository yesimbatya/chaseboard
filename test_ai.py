import unittest
from unittest.mock import patch
import ai

class DraftTests(unittest.TestCase):
    def setUp(self):
        override=patch("ai.selected_backend",return_value="llama")
        override.start()
        self.addCleanup(override.stop)
        self.state={"items":[
          {"id":"OI-101","project":"Project Pine","item":"Technical report","due":"2026-12-05","blocking":"Permit review","notes":"Waiting on test results","stage":"firm","party_type":"Consultant"},
          {"id":"OI-102","project":"Project Spruce","item":"Design sketch","due":"2026-12-15","blocking":None,"notes":None,"stage":"friendly","party_type":"Consultant"}]}
        self.group={"person":"Jamie Reed","stage":"firm","items":["OI-101","OI-102"],"requesters":["Jordan Field"],"held":False}
        self.raw="I'm following up on the technical report for permit review."
    def test_weekday_and_timing(self):
        d=self._draft()
        for phrase in ('Please submit by Tuesday.','I need it by noon.','Send it within a week.','By EOD please.'):
            self.assertFalse(ai.verify_draft(self.state,self.group,d["body"].replace("Thanks,",phrase+"\nThanks,"))["ok"])
    def test_unrelated_request_rejected(self):
        with self.assertRaises(ValueError): ai._validate_sentence('How is the site visit coming along?',self.state['items'][0])
    def _draft(self):
        with patch("ai._backend",return_value=(self.raw,"TEST STUB — no model")):
            return ai.generate(self.state,self.group)
    def test_exact_facts(self):
        d=self._draft()
        self.assertTrue(d["validation"]["ok"])
        self.assertIn("OI-101",d["body"])
        self.assertIn("Permit review",d["body"])
        self.assertIn("2026-12-15",d["body"])
        self.assertNotIn("Waiting on test results",d["body"])
    def test_edited_deadline_rejected(self):
        d=self._draft()
        self.assertFalse(ai.verify_draft(self.state,self.group,d["body"].replace("2026-12-15","2026-12-19"))["ok"])
    def test_omitted_item_rejected(self):
        d=self._draft()
        self.assertFalse(ai.verify_draft(self.state,self.group,"\n".join(l for l in d["body"].splitlines() if "OI-102" not in l))["ok"])
    def test_extra_id_rejected(self):
        self.assertFalse(ai.verify_draft(self.state,self.group,self._draft()["body"]+"\n• [OI-999] invented")["ok"])
    def test_invented_email_rejected(self):
        self.assertFalse(ai.verify_draft(self.state,self.group,self._draft()["body"]+"\nCC: madeup@company.example")["ok"])
    def test_duplicate_rejected(self):
        d=self._draft()
        self.assertFalse(ai.verify_draft(self.state,self.group,d["body"]+"\n"+ai._fact_line(self.state["items"][0]))["ok"])
    def test_bad_model_caught_and_retry(self):
        bad="How is the technical report for 2031-01-02?"
        with patch("ai._backend",side_effect=[(bad,"TEST STUB"),(self.raw,"TEST STUB")]):
            d=ai.generate(self.state,self.group)
        self.assertTrue(d["validation"]["ok"])
        self.assertEqual(d["retry_count"],1)
        self.assertEqual(len(d["rejected_attempts"]),1)
    def test_twice_bad_no_fake_draft(self):
        bad="How is the technical report for 2031-01-02?"
        with patch("ai._backend",return_value=(bad,"TEST STUB")):
            with self.assertRaises(RuntimeError):
                ai.generate(self.state,self.group)
    def test_unfounded_compliance_rejected(self):
        bad="Could you ensure compliance with technical report regulations?"
        with patch("ai._backend", side_effect=[(bad,"TEST STUB"),(self.raw,"TEST STUB")]):
            d=ai.generate(self.state,self.group)
        self.assertEqual(d["retry_count"],1)
    def test_changed_sender_rejected(self):
        body=self._draft()["body"].replace("Jordan Field","Other Sender")
        self.assertFalse(ai.verify_draft(self.state,self.group,body)["ok"])
    def test_changed_subject_rejected(self):
        body=self._draft()["body"]
        self.assertFalse(ai.verify_draft(self.state,self.group,body,subject="Friendly reminder")["ok"])
    def test_held_no_model_call(self):
        with patch("ai._backend") as backend:
            with self.assertRaises(ValueError):
                ai.generate(self.state,dict(self.group,held=True))
            backend.assert_not_called()

if __name__=="__main__":
    unittest.main()
