import copy,json,unittest,os
from pathlib import Path
from engine import *
SAMPLE=Path(__file__).parent / "data" / "sample.xlsx"
if not SAMPLE.exists():
    SAMPLE=Path(__file__).parent.parent/"briefs/1/Project 1 sample data.xlsx"

class EngineTests(unittest.TestCase):
    def setUp(self): self.s=load_workbook(SAMPLE)
    def item(self,id,s=None): return next(i for i in (s or self.s)["items"] if i["id"]==id)
    def group(self,name,s=None): return next(g for g in (s or self.s)["groups"] if g["key"]==name)
    def test_official_counts(self):
        self.assertEqual(self.s['counts']['total'],42)
        self.assertEqual(self.s['counts']['overdue'],24)
        self.assertEqual(self.s['counts']['actionable_items'],19)
        self.assertEqual(self.s['counts']['groups'],14)
        self.assertEqual(self.s['counts']['held_groups'],3)
        json.dumps(self.s)
    def test_boundaries(self):
        for id,stage in {"OI-008":"not_due","OI-030":"not_due","OI-006":"wait","OI-021":"firm",
                         "OI-029":"escalate","OI-042":"received","OI-023":"cancelled","OI-020":"no_due_date",
                         "OI-032":"invalid"}.items(): self.assertEqual(self.item(id)["stage"],stage,id)
    def test_mixed_stage_group(self):
        g=self.group("Avery Stone")
        self.assertEqual(g["stage"],"escalate")
        self.assertEqual(g["items"],["OI-001","OI-002","OI-003","OI-004"])
        self.assertEqual(g["cc"],"renee.okafor@corvane.example")
        self.assertTrue(g["needs_sender_confirmation"])
        with self.assertRaises(ValueError): approve_group(self.s,g["key"])
        t=approve_group(self.s,g["key"],"Dana Kessler",draft="Review ready")
        self.assertEqual(self.group(g["key"],t)["approval"]["sender"],"Dana Kessler")
        self.assertEqual(self.item("OI-001",t)["reminders"],2)
        # An edited source fact invalidates approval.
        self.item("OI-001",t)["blocking"]="Another block"
        t=recalculate(t)
        self.assertIsNone(self.group(g["key"],t)["approval"])
    def test_missing_contact_hold(self):
        for name in ["Felix Arsenault","Omar Haddad","Wesley Tan"]:
            self.assertTrue(self.group(name)["held"])
            with self.assertRaises(ValueError): approve_group(self.s,name)
        with self.assertRaises(ValueError): set_escalation_contact(self.s,"Omar Haddad","A Person","a@real.com")
        t=set_escalation_contact(self.s,"Omar Haddad","Synthetic Person","someone@demo.example")
        self.assertFalse(self.group("Omar Haddad",t)["held"])
        self.assertIsNotNone(self.group("Omar Haddad",approve_group(t,"Omar Haddad"))["approval"])
    def test_receive_is_pure_and_clears_old_approval(self):
        name="Avery Stone"
        t=approve_group(self.s,name,"Dana Kessler")
        u=mark_received(t,"OI-001")
        self.assertEqual(self.item("OI-001",t)["status"],"Open")
        self.assertEqual(self.item("OI-001",u)["status"],"Received")
        self.assertEqual(self.item("OI-001",u)["received"],"2026-12-29")
        self.assertEqual(self.group(name,u)["stage"],"firm")
        self.assertIsNone(self.group(name,u)["approval"])
        self.assertEqual(self.s['counts']['overdue']-1,u['counts']['overdue'])
    def test_duplicate_ids_invalid(self):
        t=copy.deepcopy(self.s); t['items'].append(copy.deepcopy(self.item("OI-001")))
        t=recalculate(t)
        self.assertEqual([i['stage'] for i in t['items'] if i['id']=="OI-001"],['invalid','invalid'])
        with self.assertRaises(ValueError): mark_received(t,"OI-001")
    def test_skip_never_approves(self):
        t=skip_group(self.s,"Daniel Cho")
        with self.assertRaises(ValueError): approve_group(t,"Daniel Cho")
    def test_interval_change(self):
        t=copy.deepcopy(self.s); t["settings"]["days_between_reminders"]=10
        t=recalculate(t)
        self.assertEqual(self.item("OI-021",t)["stage"],"wait")
        self.assertEqual(self.item("OI-005",t)["stage"],"wait")
    def test_date_equal_is_not_overdue(self):
        i=self.item("OI-008"); self.assertFalse(i["is_overdue"]); self.assertEqual(i["days_overdue"],0)
    def test_wrong_recipient_holds(self):
        t=copy.deepcopy(self.s); self.item("OI-009",t)["email"]="bad@other.example"
        t=recalculate(t)
        self.assertTrue(self.group("Daniel Cho",t)["held"])
    def test_invalid_history_never_receives_draft(self):
        t=copy.deepcopy(self.s); self.item("OI-009",t)["reminders"]=1
        t=recalculate(t)
        self.assertEqual(self.item("OI-009",t)["stage"],"invalid")
        self.assertTrue("Daniel Cho" not in [g["key"] for g in t["groups"]])

if __name__=="__main__": unittest.main()
