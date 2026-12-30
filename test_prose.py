"""Acceptance cases for free text edited after generation."""
import unittest
from pathlib import Path
from unittest.mock import patch
import ai,engine
class EditAcceptance(unittest.TestCase):
    def setUp(self):
        self.s=engine.load_workbook((Path(__file__).parent/'data'/'sample.xlsx').read_bytes())
        self.g=next(g for g in self.s['groups'] if g['person']=='Sofia Marchetti')
        with patch('ai.selected_backend',return_value='guided'):
            self.d=ai.generate(self.s,self.g)['body']
    def ok(self,body):
        return ai.verify_draft(self.s,self.g,body)['ok']
    def test_real_request(self):
        self.assertTrue(self.ok(self.d.replace('Please confirm','Please share')))
        for phrase in ('Please do not confirm','No need to confirm','We already know','Please disregard'):
            self.assertFalse(self.ok(self.d.replace('Please confirm',phrase)),phrase)
    def test_timing_claims(self):
        for phrase in ('Send by close of business.','Send it by midday.','As agreed, please send it.'):
            self.assertFalse(self.ok(self.d.replace('Thanks,',phrase+'\nThanks,')),phrase)
    def test_new_work_and_misread_dependency(self):
        for phrase in ('Please provide the missing plumbing report.', 'Please attach the building permit.'):
            self.assertFalse(self.ok(self.d.replace('Thanks,',phrase+'\nThanks,')), phrase)
