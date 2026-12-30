"""Deterministic register and reminder policy for the Outstanding Items Chaser.

No email delivery code. All operations return copies of state and all dates are
ISO dates, suitable for JSON storage. Decisions derive from the workbook's
Settings sheet, not the system clock.
"""
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from pathlib import Path
from xml.etree.ElementTree import ParseError
import re
from collections import Counter, defaultdict
import hashlib, json
from openpyxl import load_workbook as excel_load

LEVEL = {"friendly": 1, "firm": 2, "escalate": 3}
FIELDS = {"Item ID":"id", "Project":"project", "Item":"item", "Type":"type",
"Owed by":"person", "Organisation":"organisation", "Party type":"party_type",
"Email":"email", "Requested by":"requester", "Date requested":"requested",
"Date due":"due", "Status":"status", "Date received":"received",
"Reminders sent":"reminders", "Last reminder":"last_reminder", "Priority":"priority",
"Blocking":"blocking", "Notes":"notes"}
CONTACT_FIELDS = {"Name":"person", "Organisation":"organisation","Party type":"party_type",
"Email":"email","Escalation contact":"escalation_contact","Escalation email":"escalation_email"}
def clean(v):
    if v is None: return None
    if isinstance(v, str): return v.strip() or None
    return v

def as_date(v):
    if not v: return None
    if isinstance(v, datetime): return v.date().isoformat()
    if isinstance(v, date): return v.isoformat()
    if isinstance(v,str):
        try: return date.fromisoformat(v).isoformat()
        except ValueError: return None
    return None

def valid_email(v):
    # The register expects one plain mailbox, never a display name or address list.
    if not isinstance(v,str) or len(v)>254 or v.count("@")!=1: return False
    local,domain=v.split("@")
    if not (1<=len(local)<=64 and re.fullmatch(r"[A-Za-z0-9_+'%-]+(?:\.[A-Za-z0-9_+'%-]+)*",local)):
        return False
    labels=domain.split(".")
    return (len(labels)>=2 and bool(re.fullmatch(r"[a-zA-Z]{2,63}",labels[-1]))
            and all(re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?",x) for x in labels))

def norm(v): return str(v or "").strip().casefold()

EMAIL_ERRORS = {"Missing or invalid recipient email", "Contact email missing or invalid",
                "Register and Contacts email differ", "Recipient address shared by different contacts"}
DATE_ORDER = "Requested date is after due date"

def correctable_fields(row):
    """Offer only source fields the reviewer can safely repair in place."""
    errors = set(row["issues"])
    if not errors or errors & {"Missing Item ID", "Duplicate Item ID"}:
        return []
    fields = []
    if errors & EMAIL_ERRORS and not errors & {"Missing owed by", "Duplicate contact name",
                                            "No matching contact", "Register and Contacts organisations differ"}:
        fields.append("email")
    if errors & {"Invalid due date", "Missing due date", DATE_ORDER}:
        fields.append("due")
    if errors & {"Invalid requested date", "Missing requested date", DATE_ORDER,
                 "Last reminder predates request", "Received date predates request"}:
        fields.append("requested")
    return fields

def safe_cell(v):
    if isinstance(v,(date,datetime)): return as_date(v)
    # Keep malformed Excel time/duration cells visible and JSON-serializable.
    if isinstance(v,(time,timedelta)): return str(v)
    return clean(v)

def worksheet_rows(ws, mapping):
    vals=iter(ws.values)
    header=next(vals,())
    labels=[str(x).strip() for x in header if x is not None]
    duplicates=[x for x,n in Counter(labels).items() if n>1 and x in mapping]
    if duplicates: raise ValueError(f"{ws.title}: duplicate columns: {', '.join(duplicates)}")
    pos={str(x).strip():i for i,x in enumerate(header) if x is not None}
    absent=set(mapping)-set(pos)
    if absent: raise ValueError(f"{ws.title}: missing columns: {', '.join(sorted(absent))}")
    out=[]
    for n,row in enumerate(vals,2):
        if not any(x is not None for x in row): continue
        obj={target:safe_cell(row[pos[src]]) if pos[src]<len(row) else None
             for src,target in mapping.items()}
        obj["row"]=n
        out.append(obj)
    return out

def parse_int(v,name,minimum=0):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or int(v)!=v or v<minimum:
        raise ValueError(f"Invalid Settings value: {name}")
    return int(v)

def load_workbook(path):
    """Load an Excel workbook path, byte string, or readable file object."""
    if isinstance(path, (bytes,bytearray)): data=path
    elif hasattr(path,"read"):
        if hasattr(path,"seek"): path.seek(0)
        data=path.read()
    else: data=Path(path).read_bytes()
    try:
        with ZipFile(BytesIO(data)) as archive:
            if sum(f.file_size for f in archive.infolist())>64*1024*1024:
                raise ValueError("Workbook is too large after unpacking. Choose a small .xlsx file.")
        return _parse_workbook(data)
    except (BadZipFile,KeyError,OSError,ParseError,IndexError,TypeError,EOFError,SyntaxError,RuntimeError) as e:
        raise ValueError("Cannot read this Excel file. Choose an intact, unencrypted .xlsx workbook.") from e

def _parse_workbook(data):
    w=excel_load(BytesIO(data),data_only=True,read_only=True)
    try:
        missing={"Register","Contacts","Settings"}-set(w.sheetnames)
        if missing: raise ValueError("Missing required worksheet(s): "+", ".join(sorted(missing)))
        for name in ("Register","Contacts","Settings"):
            ws=w[name]
            if (ws.max_row or 0)>10000 or (ws.max_column or 0)>256:
                raise ValueError(f"{name} is too large for the local review console.")
        raw={}
        for r in w["Settings"].iter_rows(min_row=2,values_only=True):
            if len(r)<2 or r[0] is None: continue
            label=str(r[0]).strip()
            if label in raw: raise ValueError(f"Settings: duplicate setting: {label}")
            raw[label]=r[1]
        today=as_date(raw.get("Today"))
        if not today: raise ValueError("Settings: Today must contain a valid date")
        settings={"today":today,
          "days_between_reminders":parse_int(raw.get("Days between reminders"),"Days between reminders",1),
          "reminders_before_escalation":parse_int(raw.get("Reminders before escalation"),"Reminders before escalation",1),
          "heads_up_window":parse_int(raw.get("Heads-up window (days)"),"Heads-up window (days)")}
        items=worksheet_rows(w["Register"],FIELDS)
        if not items: raise ValueError("Register contains no items. Choose a workbook with at least one item.")
        contacts=worksheet_rows(w["Contacts"],CONTACT_FIELDS)
        return recalculate({"today":today,"settings":settings,"items":items,"contacts":contacts,
                            "approvals":{},"skips":{},"escalation_overrides":{}})
    finally: w.close()

def _routing_index(state, omit_cc=None):
    by_name, by_address = defaultdict(set), defaultdict(set)
    def add(person, email):
        if norm(person) and valid_email(email):
            by_name[norm(person)].add(norm(email))
            by_address[norm(email)].add(norm(person))
    for row in state["items"]:
        add(row.get("person"), row.get("email"))
    for contact in state["contacts"]:
        add(contact.get("person"), contact.get("email"))
        if contact is not omit_cc:
            add(contact.get("escalation_contact"), contact.get("escalation_email"))
    return by_name, by_address


def _routing_conflict(index, name, email):
    by_name, by_address = index
    return bool((by_name.get(norm(name), set()) - {norm(email)}) or
                (by_address.get(norm(email), set()) - {norm(name)}))


def recalculate(state):
    s=deepcopy(state)
    for k in ("approvals","skips","escalation_overrides"): s.setdefault(k,{})
    p=s["settings"]
    today=date.fromisoformat(as_date(s.get("today") or p.get("today")))
    interval=parse_int(p["days_between_reminders"],"Days between reminders",1)
    threshold=parse_int(p["reminders_before_escalation"],"Reminders before escalation",1)
    routing = _routing_index(s)
    state_issues=[]
    ids=Counter(norm(x.get("id")) for x in s["items"])
    contacts=defaultdict(list)
    owners=defaultdict(set)
    for c in s["contacts"]:
        contacts[norm(c.get("person"))].append(c)
        if valid_email(c.get("email")): owners[norm(c["email"])].add(norm(c.get("person")))
    # Keep malformed rows visible in the register rather than inventing fields.
    for i in s["items"]:
        issues=[]
        id=i.get("id")
        if not id: issues.append("Missing Item ID")
        elif ids[norm(id)]>1: issues.append("Duplicate Item ID")
        for k,label in [("project","project"),("item","item description"),("person","owed by"),("requester","requested by")]:
            if not isinstance(i.get(k),str) or not i[k].strip(): issues.append(f"Missing {label}")
        person=norm(i.get("person"))
        matched=contacts.get(person,[])
        contact=matched[0] if len(matched)==1 else None
        if len(matched)>1: issues.append("Duplicate contact name")
        elif not contact: issues.append("No matching contact")
        email=i.get("email")
        if not valid_email(email): issues.append("Missing or invalid recipient email")
        elif contact and not valid_email(contact.get("email")): issues.append("Contact email missing or invalid")
        elif contact and norm(email)!=norm(contact.get("email")): issues.append("Register and Contacts email differ")
        if valid_email(email) and len(owners[norm(email)])>1: issues.append("Recipient address shared by different contacts")
        if valid_email(email) and _routing_conflict(routing,person,email):
            issues.append("Conflicting owner in register or contact routing")
        if contact and norm(i.get("organisation"))!=norm(contact.get("organisation")):
            issues.append("Register and Contacts organisations differ")
        due=as_date(i.get("due"))
        if i.get("due") and not due: issues.append("Invalid due date")
        elif not due: issues.append("Missing due date")
        requested=as_date(i.get("requested"))
        if i.get("requested") and not requested: issues.append("Invalid requested date")
        elif not requested: issues.append("Missing requested date")
        if requested and due and requested>due: issues.append(DATE_ORDER)
        n=i.get("reminders")
        n_ok=isinstance(n,(int,float)) and not isinstance(n,bool) and n>=0 and int(n)==n
        if not n_ok: issues.append("Missing or invalid reminder count")
        elif int(n)!=n: issues.append("Invalid reminder count")
        last=as_date(i.get("last_reminder"))
        if i.get("last_reminder") and not last: issues.append("Invalid last reminder date")
        if last and date.fromisoformat(last)>today: issues.append("Last reminder date is in the future")
        if last and requested and last<requested: issues.append("Last reminder predates request")
        if n_ok and n>0 and not last: issues.append("Reminder history has no last reminder date")
        if n_ok and n==0 and last: issues.append("Last reminder set but reminder count is zero")
        status=norm(i.get("status"))
        received=as_date(i.get("received"))
        if i.get("received") and not received: issues.append("Invalid received date")
        if status not in {"open","received","cancelled"}: issues.append("Invalid status")
        if status=="received" and not received: issues.append("Received item has no received date")
        if status=="open" and received: issues.append("Open item has a received date")
        if received and date.fromisoformat(received)>today: issues.append("Received date is in the future")
        if received and requested and received<requested: issues.append("Received date predates request")
        days=(today-date.fromisoformat(due)).days if due else None
        i["days_overdue"]=max(days,0) if days is not None else None
        i["is_overdue"]=status=="open" and days is not None and days>0
        i["due_in_days"]=-days if days is not None else None
        structural=any(x not in {"Missing or invalid recipient email","Contact email missing or invalid","Register and Contacts email differ","No matching contact","Duplicate contact name","Missing due date","Conflicting owner in register or contact routing","Recipient address shared by different contacts","Register and Contacts organisations differ"} for x in issues)
        if status=="received": stage="received"
        elif status=="cancelled": stage="cancelled"
        elif structural: stage="invalid"
        elif not due: stage="no_due_date"
        elif days<=0: stage="not_due"
        elif last and (today-date.fromisoformat(last)).days<interval: stage="wait"
        elif n==0: stage="friendly"
        elif n<threshold: stage="firm"
        else: stage="escalate"
        cc=contact.get("escalation_email") if contact else None
        ccname=contact.get("escalation_contact") if contact else None
        if stage=="escalate":
            if not valid_email(cc) or not isinstance(ccname,str) or not ccname.strip():
                issues.append("Missing or invalid escalation contact")
            elif norm(cc)==norm(email) or norm(ccname)==person:
                issues.append("Escalation contact must differ from recipient")
            elif _routing_conflict(routing,ccname,cc):
                issues.append("Escalation contact conflicts with a recorded name or email")
            if not i.get("blocking"): issues.append("Missing blocker for escalation")
        i.update(stage=stage,issues=issues,escalation_email=cc if valid_email(cc) else None,
                 escalation_contact=ccname)
        i["correctable"]=correctable_fields(i)
        if issues: state_issues.append({"item_id":id,"row":i.get("row"),"issues":issues[:]})
    candidate=defaultdict(list)
    for i in s["items"]:
        if i["stage"] in LEVEL: candidate[norm(i["person"])].append(i)
    groups=[]
    for _,items in sorted(candidate.items()):
        person=items[0]["person"]
        highest=max(LEVEL[i["stage"]] for i in items)
        stage=next(k for k,v in LEVEL.items() if v==highest)
        standout=[i for i in items if i["stage"]==stage]
        requesters=list(dict.fromkeys(i["requester"] for i in items))
        emails=list({norm(i.get("email")):i.get("email") for i in items}.values())
        issue=list(dict.fromkeys(v for i in items for v in i["issues"]))
        if len(emails)!=1: issue.append("Conflicting recipient emails")
        ccs=list(dict.fromkeys(i["escalation_email"] for i in standout))
        cc=ccs[0] if stage=="escalate" and len(ccs)==1 else None
        if stage=="escalate" and len(ccs)>1: issue.append("Conflicting escalation contacts")
        g={"key":person,"person":person,"email":emails[0] if len(emails)==1 else None,
           "stage":stage,"cc":cc,"cc_name":standout[0].get("escalation_contact") if cc else None,
           "requesters":requesters,"suggested_sender":standout[0]["requester"],
           "needs_sender_confirmation":len(requesters)>1,
           "items":[i["id"] for i in items],"issues":issue,"held":bool(issue)}
        g["approval"]=None
        prior=s.get("approvals",{}).get(person)
        g["fingerprint"]=hashlib.sha256(json.dumps({"items":items,"today":s["today"],"settings":p,"cc":g["cc"],"cc_name":g["cc_name"]},sort_keys=True,default=str).encode()).hexdigest()
        signature={k:g[k] for k in ("items","stage","email","cc","requesters","fingerprint")}
        if prior and prior.get("signature")==signature and not g["held"]: g["approval"]=prior
        g["skipped"]=bool(s.get("skips",{}).get(person))
        groups.append(g)
    s["groups"]=groups
    # Discard stale decisions for good, even if later changes restore the old values.
    s["approvals"]={g["key"]:g["approval"] for g in groups if g["approval"]}
    s["skips"]={g["key"]:True for g in groups if g["skipped"]}
    s["issues"]=state_issues
    s["counts"]={"total":len(s["items"]),"overdue":sum(i["is_overdue"] for i in s["items"]),
        "actionable_items":sum(len(g["items"]) for g in groups),
        "ready_groups":sum(not g["held"] for g in groups),"held_groups":sum(g["held"] for g in groups),
        "groups":len(groups),"issues":len(state_issues),"by_stage":dict(Counter(i["stage"] for i in s["items"]))}
    return s

def correct_source(state, item_id, changes):
    """Apply an explicit, atomic correction to flagged facts only.

    A recipient address belongs to the matching contact and all that person's
    rows. A date belongs only to the identified row. Keep edited cells separate
    so export never rewrites an unrelated formula or an untouched bad value.
    """
    s = deepcopy(state)
    rows = [i for i in s["items"] if norm(item_id) and norm(i["id"]) == norm(item_id)]
    if len(rows) != 1:
        raise ValueError("Item ID must identify exactly one row.")
    item = rows[0]
    if not changes or not set(changes) <= set(correctable_fields(item)):
        raise ValueError("Change a flagged recipient email, due date or requested date only.")
    edits = s.setdefault("source_edits", {})
    affected, notes = [], []

    def put(sheet, row, field, value):
        if row[field] == value:
            return
        row[field] = value
        edits.setdefault(sheet, {}).setdefault(str(row["row"]), {})[field] = value
        if sheet == "Register":
            affected.append(row["id"])

    if "email" in changes:
        email = clean(changes["email"])
        if not valid_email(email) or not email.lower().endswith(".example"):
            raise ValueError("Enter one fictional .example address.")
        person = norm(item["person"])
        contacts = [c for c in s["contacts"] if norm(c["person"]) == person]
        related = [i for i in s["items"] if norm(i["person"]) == person]
        if len(contacts) != 1 or not person or any(norm(i["organisation"]) != norm(contacts[0]["organisation"]) for i in related):
            raise ValueError("Resolve the recipient identity and organisation in the workbook first.")
        contact = contacts[0]
        if norm(email) == norm(contact["escalation_email"]):
            raise ValueError("The recipient and escalation addresses must differ.")
        if any(norm(c["person"]) != person and norm(c["email"]) == norm(email)
               for c in s["contacts"] + s["items"]):
            raise ValueError("This address belongs to another person. Verify the contact.")
        for other in s["contacts"]:
            name, address = other.get("escalation_contact"), other.get("escalation_email")
            if valid_email(address) and norm(name) and ((norm(name)==person) != (norm(address)==norm(email))):
                raise ValueError("Address conflicts with an escalation contact. Verify the contact.")
        put("Contacts", contact, "email", email)
        for other in related:
            put("Register", other, "email", email)
        notes.append(f"Email {email} · Contacts and {len(related)} register row(s)")

    for field, title in [("requested", "Date requested"), ("due", "Date due")]:
        if field not in changes:
            continue
        value = changes[field]
        if not isinstance(value, str) or as_date(value) != value or value < "1900-01-01":
            raise ValueError(f"{title} must be a valid date in YYYY-MM-DD format.")
        if field == "requested" and value > s["today"]:
            raise ValueError("The request date cannot be after the workbook's current date.")
        if item[field] != value:
            notes.append(f"{item['id']} · {title} {item[field] or 'missing'} → {value}")
            put("Register", item, field, value)
    if not notes:
        raise ValueError("Enter a correction before saving.")
    updated = recalculate(s)
    current = next(i for i in updated["items"] if i["row"] == item["row"])
    if set(changes) & {"requested", "due"} and DATE_ORDER in current["issues"]:
        raise ValueError("The requested date must be on or before the due date.")
    if "requested" in changes and "requested" in current["correctable"]:
        raise ValueError("The request date cannot follow a recorded reminder or receipt.")
    # A previously skipped email must be reviewed again if its contents changed.
    previous = {g["key"]:g["fingerprint"] for g in state["groups"] if g["skipped"]}
    for group in updated["groups"]:
        if group["skipped"] and group["fingerprint"] != previous.get(group["key"]):
            group["skipped"] = False
            updated["skips"].pop(group["key"], None)
    return updated, item["person"], list(dict.fromkeys(affected or [item["id"]])), " · ".join(notes)

def mark_received(state,id):
    s=deepcopy(state)
    rows=[i for i in s["items"] if norm(id) and norm(i.get("id"))==norm(id)]
    if len(rows)!=1: raise ValueError("Item ID must identify exactly one row")
    i=rows[0]
    if norm(i.get("status"))!="open": raise ValueError("Only open items can be marked received")
    i["status"]="Received"; i["received"]=s["today"]
    # Any previous approval with this item is stale.
    s["approvals"]={k:v for k,v in s.get("approvals",{}).items() if id not in v.get("signature",{}).get("items",[])}
    s.setdefault("skips",{}).pop(i["person"],None)
    return recalculate(s)

def set_escalation_contact(state,key,name,email):
    s=deepcopy(state)
    if not isinstance(name,str) or not name.strip() or len(name)>120 or not name.isprintable() or not valid_email(email):
        raise ValueError("A named valid escalation email must be entered")
    if not email.lower().endswith(".example"):
        raise ValueError("Use made-up .example addresses only")
    g=next((g for g in s["groups"] if g["key"]==key),None)
    if not g or g["stage"]!="escalate" or not any("escalation contact" in x.lower() for x in g["issues"]):
        raise ValueError("No missing or invalid escalation contact for this group")
    matches=[c for c in s["contacts"] if norm(c["person"])==norm(key)]
    if len(matches)!=1: raise ValueError("Resolve the missing or ambiguous person in Contacts first")
    if norm(name)==norm(key) or norm(email)==norm(g["email"]):
        raise ValueError("Escalation contact must differ from recipient")
    if _routing_conflict(_routing_index(s, omit_cc=matches[0]), name, email):
        raise ValueError("Escalation contact conflicts with a recorded name or email. Check Contacts.")
    matches[0].update(escalation_contact=name.strip(),escalation_email=email)
    s.setdefault("escalation_overrides",{})[key]={"name":name.strip(),"email":email}
    s.setdefault("approvals",{}).pop(key,None)
    return recalculate(s)

def approve_group(state,key,sender=None,cc=None,draft=None):
    s=recalculate(state)
    g=next((g for g in s["groups"] if g["key"]==key),None)
    if not g: raise ValueError("No such draft group")
    if g["held"]: raise ValueError("Held group: "+"; ".join(g["issues"]))
    if g["skipped"]: raise ValueError("Skipped group")
    if g["needs_sender_confirmation"] and sender is None:
        raise ValueError("Choose and confirm sender for this multi-requester draft")
    sender=sender or g["suggested_sender"]
    if sender not in g["requesters"]: raise ValueError("Sender must be one of the recorded requesters")
    if cc is not None and cc!=g["cc"]: raise ValueError("Use the recorded escalation contact")
    if draft is not None and (not isinstance(draft,str) or not draft.strip()):
        raise ValueError("Draft must be nonempty")
    signature={k:g[k] for k in ("items","stage","email","cc","requesters","fingerprint")}
    s.setdefault("approvals",{})[key]={"signature":signature,"sender":sender,"draft":draft,"status":"approved"}
    # No send, so reminder history stays untouched.
    return recalculate(s)

def skip_group(state,key):
    s=deepcopy(state)
    if key not in [g["key"] for g in s["groups"]]: raise ValueError("Unknown group")
    s.setdefault("skips",{})[key]=True; s.setdefault("approvals",{}).pop(key,None)
    return recalculate(s)
