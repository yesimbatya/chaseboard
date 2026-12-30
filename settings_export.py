"""Keep the written reminder rules in sync with the numbers on Settings."""
import re

from openpyxl.comments import Comment


NUMERIC_SETTINGS = {
    "Days between reminders": "days_between_reminders",
    "Reminders before escalation": "reminders_before_escalation",
    "Heads-up window (days)": "heads_up_window",
}


def _repeat_rules(settings):
    """Mirror eligibility in engine.recalculate, including the inclusive boundary."""
    gap = settings["days_between_reminders"]
    threshold = settings["reminders_before_escalation"]
    elapsed = "at least 1 day ago" if gap == 1 else f"{gap} or more days ago"
    interval = "1 day" if gap == 1 else f"{gap} days"
    if threshold == 1:
        firm = "No firm stage. The first eligible follow-up is an escalation."
    else:
        prior = "1 reminder sent" if threshold == 2 else f"1 to {threshold - 1} reminders sent"
        firm = f"Open and overdue, {prior}, {elapsed}. Firm. Asks for a delivery date."
    return {
        "Days between reminders": (
            "Don’t remind someone about an item again until this many days have passed since its last reminder."
        ),
        "Reminders before escalation": (
            "Once this many reminders have been sent, the next message is an escalation."
        ),
        "Reminder 1": "Open and overdue, no reminder sent yet. Friendly. Gives the item and its due date.",
        "Reminder 2": firm,
        "Escalate": (
            f"Open and overdue, {threshold} or more reminders sent, the last one {elapsed}. "
            "Firm. Copies the escalation contact and says what the item is holding up."
        ),
        "Wait": f"Open and overdue, but the last reminder was less than {interval} ago. No email.",
    }


def _set_instruction(cell, instruction):
    if cell.value == instruction:
        return
    # Only the interval varies in standard text. Don't accumulate obsolete versions
    # on reimport. Keep any custom source wording clearly separate from active rules.
    def template(text):
        return re.sub(r"(?:at least )?\d+(?: or more)? days? ago", "<interval>", text)

    if cell.value is not None and template(str(cell.value)) != template(instruction):
        note = f"Original workbook wording (inactive)\n{cell.value}"
        if cell.comment:
            cell.comment.text += "\n\n" + note
        else:
            cell.comment = Comment(note, "Chaseboard")
    cell.value = instruction


def write_settings(sheet, settings):
    """Use the actual configured values even when the source already has stale prose."""
    rules = _repeat_rules(settings)
    # Imported data requires names and values in A and B only. Don't overwrite
    # unrelated columns on a smaller or customized workbook.
    descriptions = [
        c.column for c in sheet[1][2:]
        if str(c.value).strip().casefold() in {"what it means", "description", "instructions"}
    ]
    for row in sheet.iter_rows(min_row=2):
        label = str(row[0].value).strip()
        if label in NUMERIC_SETTINGS:
            row[1].value = settings[NUMERIC_SETTINGS[label]]
        if label in rules:
            for column in descriptions:
                _set_instruction(row[column - 1], rules[label])
