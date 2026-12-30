"""Check what a reader sees as well as what reopening the Excel file computes."""
from io import BytesIO
import unittest

from openpyxl import load_workbook
from openpyxl.comments import Comment

import server


class SettingsExportTests(unittest.TestCase):
    def setUp(self):
        self.sample = server.SAMPLE.read_bytes()
        self.book = load_workbook(BytesIO(self.sample))
        self.settings = self.book["Settings"]
        server.load_bytes(self.sample, "sample")

    def load_custom(self):
        binary = BytesIO()
        self.book.save(binary)
        server.load_bytes(binary.getvalue(), "fixture")

    def change(self, days):
        server._decision("/api/settings", {"days_between": days})

    def assert_policy(self, binary, days):
        sheet = load_workbook(BytesIO(binary))["Settings"]
        values = {key.strip(): (value, prose) for key, value, prose in list(sheet.values)[1:]}
        self.assertEqual(values["Days between reminders"][0], days)
        minimum = f"{days} or more days ago" if days > 1 else "at least 1 day ago"
        maximum = f"less than {days} days ago" if days > 1 else "less than 1 day ago"
        self.assertIn(minimum, values["Reminder 2"][1])
        self.assertIn(minimum, values["Escalate"][1])
        self.assertIn(maximum, values["Wait"][1])
        return sheet

    def test_preview_and_undo_preserve_all_original_settings(self):
        source_values = list(self.settings.values)
        server._preview_interval(10)
        self.assertEqual(list(self.assert_policy(server.export(), 7).values), source_values)
        self.change(10)
        sheet = self.assert_policy(server.export(), 10)
        changes = {c.coordinate for row in sheet for c in row if self.settings[c.coordinate].value != c.value}
        self.assertEqual(changes, {"B3", "C7", "C8", "C9"})
        self.assertFalse(any(c.comment for row in sheet for c in row))
        server._undo()
        self.assertEqual(list(self.assert_policy(server.export(), 7).values), source_values)

    def test_ten_days_reopen_restore_seven_and_export_again(self):
        self.change(10)
        binary = server.export()
        for days, eligible, routable in [(10, 15, 7), (7, 19, 11)]:
            server.load_bytes(binary, "reopened")
            self.assertEqual(server.STATE["settings"]["days_between_reminders"], days)
            counts = server.STATE["counts"]
            self.assertEqual((counts["overdue"], counts["actionable_items"], counts["ready_groups"]),
                             (24, eligible, routable))
            stages = {i["id"]: i["stage"] for i in server.STATE["items"]}
            self.assertEqual(stages["OI-015"], "firm")  # Exactly ten days
            self.assertEqual(stages["OI-021"], "wait" if days == 10 else "firm")
            self.assert_policy(server.export(), days)
            self.change(7)
            binary = server.export()
        self.assertEqual(list(self.assert_policy(binary, 7).values), list(self.settings.values))

    def test_repairs_legacy_mismatch_without_an_interval_edit(self):
        self.settings["B3"] = 10  # The older exporter left the seven-day text intact.
        self.load_custom()
        self.assert_policy(server.export(), 10)

    def test_label_lookup_instead_of_fixed_row_addresses(self):
        sheet = self.settings
        for col in "ABC":
            left, right = sheet[col + "7"], sheet[col + "10"]
            left.value, right.value = right.value, left.value
        sheet["A10"] = "  Reminder 2 "
        self.load_custom()
        self.change(10)
        result = self.assert_policy(server.export(), 10)
        self.assertEqual(result["C7"].value, sheet["C7"].value)
        self.assertIn("10 or more days ago", result["C10"].value)

    def test_preserves_custom_source_note_without_displaying_it_as_policy(self):
        custom = "Always wait seven days."
        self.settings["C9"] = custom
        self.settings["C9"].comment = Comment("Original annotation", "Fixture")
        self.settings.append(["Project note", None, "The survey needs 7 days."])
        self.load_custom()
        self.change(10)
        binary = server.export()
        for _ in range(2):
            sheet = self.assert_policy(binary, 10)
            self.assertNotIn(custom, sheet["C9"].value)
            self.assertIn("inactive", sheet["C9"].comment.text)
            self.assertIn("Original annotation", sheet["C9"].comment.text)
            self.assertEqual(sheet["C9"].comment.text.count(custom), 1)
            self.assertEqual(sheet["C14"].value, "The survey needs 7 days.")
            server.load_bytes(binary, "reopened")
            binary = server.export()

    def test_keeps_non_policy_columns_and_accepts_two_column_settings(self):
        self.settings.insert_cols(3)
        self.settings["C1"] = "Reference"
        self.settings["C7"] = "Ref 7"
        self.load_custom()
        self.change(10)
        sheet = load_workbook(BytesIO(server.export()))["Settings"]
        self.assertEqual(sheet["C7"].value, "Ref 7")
        self.assertIn("10 or more days ago", sheet["D7"].value)
        self.settings.delete_cols(3, 2)
        self.load_custom()
        self.change(10)
        sheet = load_workbook(BytesIO(server.export()))["Settings"]
        self.assertEqual(sheet.max_column, 2)
        self.assertEqual(sheet["B3"].value, 10)

    def test_singular_and_largest_intervals(self):
        for days in (1, 365):
            with self.subTest(days=days):
                self.change(days)
                self.assert_policy(server.export(), days)

    def test_escalation_threshold_drives_firm_stage(self):
        for threshold, phrase, expected in [(1, "No firm stage", "escalate"),
                                            (3, "1 to 2 reminders sent", "firm")]:
            with self.subTest(threshold=threshold):
                self.settings["B4"] = threshold
                self.load_custom()
                self.change(10)
                sheet = load_workbook(BytesIO(server.export()))["Settings"]
                self.assertIn(phrase, sheet["C7"].value)
                self.assertIn(f"{threshold} or more reminders sent", sheet["C8"].value)
                self.assertIn("10 or more days ago", sheet["C8"].value)
                self.assertEqual(server.STATE["items"][0]["stage"], expected)


if __name__ == "__main__":
    unittest.main()
