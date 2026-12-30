"""Audit the supplied 42-item workbook, offline. Run python tools/qa/register_oracle.py.

The reference calculations below read Excel directly. They deliberately use the
supplied sheet layout and its specific data defects. No engine helpers, draft
validators or model predictions supply the expected results. The reader checks
saved outputs, not whether the model will reproduce them on a later run.
"""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import ai
import engine

SAMPLE = ROOT / "data" / "sample.xlsx"
REGISTER = ("id project item type person organisation party_type email requester requested "
            "due status received reminders last_reminder priority blocking notes").split()
CONTACTS = "person organisation party_type email escalation_contact escalation_email".split()
TONES = ("friendly", "firm", "escalate")
# Expected abbreviated titles for single-item drafts in this particular sample.
SUBJECT_TITLES = {
    "OI-005": "geotechnical report addendum",
    "OI-007": "coordinated floor plans",
    "OI-009": "unit area schedule",
    "OI-015": "landscape plan revisions",
    "OI-021": "mechanical load calculations",
    "OI-031": "offer to connect",
    "OI-033": "updated unit mix and area schedule",
    "OI-035": "cost-to-complete",
    "OI-039": "draft subdivision agreement comments",
}


def check(label, actual, expected):
    if actual != expected:
        raise AssertionError(f"{label}: expected {expected!r}, got {actual!r}")


def subset(label, actual, expected):
    for key, value in expected.items():
        check(f"{label}.{key}", actual[key], value)


def source():
    book = load_workbook(SAMPLE, data_only=True, read_only=True)
    try:
        def rows(sheet, columns):
            for index, cells in enumerate(book[sheet].iter_rows(min_row=2, values_only=True), 2):
                values = [x.date().isoformat() if isinstance(x, datetime) else x for x in cells]
                yield dict(zip(columns, values, strict=True), row=index)

        rows_by_id = {r["id"]: r for r in rows("Register", REGISTER)}
        check("fixture IDs", sorted(rows_by_id), [f"OI-{k:03d}" for k in range(1, 43)])
        contacts = list(rows("Contacts", CONTACTS))
        settings = {k: v for k, v, _ in book["Settings"].values}
        policy = dict(today=settings["Today"].date().isoformat(),
                      days_between_reminders=settings["Days between reminders"],
                      reminders_before_escalation=settings["Reminders before escalation"],
                      heads_up_window=settings["Heads-up window (days)"])
        check("fixture policy", tuple(policy.values()), ("2026-12-29", 7, 2, 3))
        return rows_by_id, contacts, policy
    finally:
        book.close()


def classify(row, policy, contact):
    today = datetime.fromisoformat(policy["today"])
    due = datetime.fromisoformat(row["due"]) if row["due"] else None
    days = (today - due).days if due else None
    late = row["status"] == "Open" and due is not None and due < today
    problems = []
    check(row["id"] + " contact email", row["email"], contact["email"])
    if not row["email"]:
        problems.append("Missing or invalid recipient email")
    if row["status"] != "Open":
        stage = row["status"].lower()
    elif due is None:
        stage = "no_due_date"
        problems.append("Missing due date")
    elif row["requested"] > row["due"]:
        stage = "invalid"
        problems.append("Requested date is after due date")
    elif not late:
        stage = "not_due"
    elif not row["reminders"]:
        stage = "friendly"
    elif datetime.fromisoformat(row["last_reminder"]) + timedelta(days=policy["days_between_reminders"]) > today:
        stage = "wait"
    elif row["reminders"] < policy["reminders_before_escalation"]:
        stage = "firm"
    else:
        stage = "escalate"
        if not (contact["escalation_contact"] and contact["escalation_email"]):
            problems.append("Missing or invalid escalation contact")
    return dict(row, stage=stage, issues=problems, is_overdue=late,
                due_in_days=-days if due else None, days_overdue=max(days, 0) if due else None,
                escalation_email=contact["escalation_email"], escalation_contact=contact["escalation_contact"])


def reference(raw, contacts, policy):
    lookup = {c["person"]: c for c in contacts}
    items = {k: classify(r, policy, lookup[r["person"]]) for k, r in raw.items()}
    by_person = defaultdict(list)
    for row in items.values():
        if row["stage"] in TONES:
            by_person[row["person"]].append(row)
    groups = {}
    for name, rows in by_person.items():
        lead = max(rows, key=lambda r: TONES.index(r["stage"]))
        escalation = lead["stage"] == "escalate"
        requesters = list(dict.fromkeys(r["requester"] for r in rows))
        problems = list(dict.fromkeys(e for r in rows for e in r["issues"]))
        groups[name] = dict(
            key=name, person=name, items=[r["id"] for r in rows], stage=lead["stage"],
            email=lookup[name]["email"], held=bool(problems), issues=problems,
            cc=lookup[name]["escalation_email"] if escalation else None,
            cc_name=lookup[name]["escalation_contact"] if escalation else None,
            suggested_sender=lead["requester"], requesters=requesters,
            needs_sender_confirmation=len(requesters) > 1)
    return items, groups


def audit(state, raw, contacts, policy, skipped=(), approved=()):
    items, groups = reference(raw, contacts, policy)
    check("settings", state["settings"], policy)
    check("as of", state["today"], policy["today"])
    check("contacts", state["contacts"], contacts)
    check("register order", [r["id"] for r in state["items"]], list(items))
    for row in state["items"]:
        subset(row["id"], row, items[row["id"]])
    check("group coverage", sorted(g["key"] for g in state["groups"]), sorted(groups))
    for group in state["groups"]:
        key = group["key"]
        subset(key, group, groups[key])
        check(key + " skipped", group["skipped"], key in skipped)
        check(key + " approved", bool(group["approval"]), key in approved)
    check("skipped keys", sorted(state["skips"]), sorted(skipped))
    check("approved keys", sorted(state["approvals"]), sorted(approved))
    flags = [dict(item_id=k, row=r["row"], issues=r["issues"]) for k, r in items.items() if r["issues"]]
    check("flags", state["issues"], flags)
    held = sum(g["held"] for g in groups.values())
    subset("counts", state["counts"], dict(
        total=len(raw), overdue=sum(r["is_overdue"] for r in items.values()),
        actionable_items=sum(len(g["items"]) for g in groups.values()), issues=len(flags),
        groups=len(groups), held_groups=held, ready_groups=len(groups) - held,
        by_stage=dict(Counter(r["stage"] for r in items.values()))))
    return items, groups


def subject_check(label, subject, rows, stage):
    projects = list(dict.fromkeys(r["project"] for r in rows))
    names = [p.removeprefix("Project ") for p in projects]
    scope = projects[0] if len(names) == 1 else ", ".join(names[:-1]) + " & " + names[-1]
    if len(rows) > 1:
        action = dict(friendly="Updates on", firm="Delivery dates for", escalate="Escalation on")[stage]
        check(label, subject, f"{scope} — {action} {len(rows)} open items")
    else:
        action = dict(friendly="Update on", firm="Delivery date for", escalate="Escalation on")[stage]
        title = SUBJECT_TITLES[rows[0]["id"]]
        check(label + " source title", rows[0]["item"].casefold().startswith(title), True)
        check(label, subject, f"{scope} — {action} {title}")


def draft_check(label, draft, group, items):
    rows = [items[k] for k in group["items"]]
    stage = group["stage"]
    sender = group["requesters"][0]  # explicit choice in evaluate_drafts.py
    for key in ("cc", "cc_name", "email", "stage"):
        if key in draft:
            check(label + " " + key, draft[key], group[key])
    if "sender" in draft:
        check(label + " sender", draft["sender"], sender)
    subject_check(label + " subject", draft["subject"], rows, stage)
    body = draft["body"]
    check(label + " greeting", body.splitlines()[0], f"Hi {group['person'].split()[0]},")
    check(label + " signature", body.splitlines()[-1], sender)
    check(label + " inline addresses", "@" in body, False)
    copied = [group["cc_name"].split()[0]] if group["cc"] else []
    check(label + " copy", re.findall(r"\bcopied (\w+)", body), copied)
    check(label + " IDs", re.findall(r"\bOI-[\w-]+", body), group["items"])
    check(label + " dates", re.findall(r"\d{4}-\d\d-\d\d", body), [r["due"] for r in rows])
    check(label + " focus", draft["focus"], [next(r["id"] for r in rows if r["stage"] == stage)])
    blocks = re.findall(r"^• \[([^\]]+)\] (.+?) — (.+)\n +Due (\S+)(?: +· +Needed for “(.+)”)?$", body, re.M)
    check(label + " source blocks", blocks,
          [(r["id"], r["project"], r["item"], r["due"], r["blocking"] or "") for r in rows])
    check(label + " blocker count", body.count("Needed for"), sum(bool(r["blocking"]) for r in rows))
    if stage != "friendly":
        check(label + " request", "delivery date" in body.casefold(), True)


def evidence(items, groups):
    for filename in ("actual-model-evidence.jsonl", "guided-drafts.jsonl"):
        lines = (ROOT / "docs" / filename).read_text(encoding="utf-8").splitlines()
        docs = [json.loads(line) for line in lines]
        check(filename + " recipients", sorted(d["recipient"] for d in docs),
              sorted(k for k, g in groups.items() if not g["held"]))
        for doc in docs:
            key = doc["recipient"]
            label = f"{filename} {key}"
            check(label + " result", doc.get("checks_ok"), True)
            draft_check(label, doc, groups[key], items)
        print(f"PASS {filename} | {len(docs)} bodies | {sum('subject' in d for d in docs)} saved subjects")


def must_reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} should reject {args[1:]}")


def decisions(state, raw, contacts, policy, drafts):
    person = raw["OI-001"]["person"]
    sender = raw["OI-001"]["requester"]
    must_reject(engine.approve_group, state, person)
    must_reject(engine.approve_group, state, person, sender, "wrong@example.example")
    approved = engine.approve_group(state, person, sender, draft=drafts[person]["body"])
    audit(approved, raw, contacts, policy, approved=[person])
    skipped = engine.skip_group(approved, person)
    audit(skipped, raw, contacts, policy, skipped=[person])
    must_reject(engine.approve_group, skipped, person, sender)
    must_reject(ai.generate, skipped, next(g for g in skipped["groups"] if g["key"] == person), sender)
    # Removing the only escalation leaves a firm group without a CC.
    for start in (approved, skipped):
        changed = engine.mark_received(start, "OI-001")
        received = dict(raw["OI-001"], status="Received", received=policy["today"])
        audit(changed, {**raw, "OI-001": received}, contacts, policy)
        must_reject(engine.mark_received, changed, "OI-001")
    audit(state, raw, contacts, policy)  # transitions must leave their input unchanged


def main():
    raw, contacts, original = source()
    base = engine.load_workbook(SAMPLE)
    for interval, boundary, waiting in [(7, "OI-021", "OI-027"), (10, "OI-015", "OI-033")]:
        policy = dict(original, days_between_reminders=interval)
        state = base if interval == 7 else engine.recalculate({**base, "settings": policy.copy()})
        items, groups = audit(state, raw, contacts, policy)
        check("interval boundary", items[boundary]["stage"], "firm")
        check("one day early", items[waiting]["stage"], "wait")
        check("due today", items["OI-008"]["stage"], "not_due")
        drafts = {}
        with patch.dict(os.environ, PATRY_AI_BACKEND="guided"):
            for group in state["groups"]:
                key = group["key"]
                sender = groups[key]["requesters"][0]
                if groups[key]["held"]:
                    must_reject(engine.approve_group, state, key, sender)
                    must_reject(ai.generate, state, group, sender)
                    continue
                draft = ai.generate(state, group, sender)
                draft_check(key, draft, groups[key], items)
                drafts[key] = draft
            decisions(state, raw, contacts, policy, drafts)
        counts = state["counts"]
        print(f"PASS {interval} days | {len(items)} rows | {counts['overdue']} overdue | "
              f"{counts['actionable_items']} eligible | {len(groups)} groups | "
              f"{len(drafts)} guided bodies and subjects | {counts['held_groups']} held | decisions")
        if interval == 7:
            evidence(items, groups)
            key = raw["OI-007"]["person"]
            approved = engine.approve_group(state, key, draft=drafts[key]["body"])
            received = dict(raw["OI-007"], status="Received", received=policy["today"])
            audit(engine.mark_received(approved, "OI-007"), {**raw, "OI-007": received}, contacts, policy)
    print("PASS approval, skip, stale decisions, mixed-group rerouting and last-item removal")


if __name__ == "__main__":
    main()
