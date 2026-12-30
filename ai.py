"""Constrained local language-model drafting. No network API or sending."""
import datetime as dt
import json
import os
import pathlib
import re
import threading
import urllib.request

MODEL_LOCK = threading.Lock()
_MODEL = None
STAGES = {"friendly", "firm", "escalate"}
EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]+\b")
NUMBER = re.compile(r"\d")
DANGEROUS = re.compile(r"\b(?:immediately|midweek|weekend|midnight|today|tomorrow|yesterday|tonight|(?:this|next|in a|within a|last|by) (?:\w+ )?(?:week|month|day|morning|evening|afternoon|year|quarter)|(?:mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?|jan(?:uary)?|feb(?:ruary)?|march|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|eod|cob|asap|by noon|end of|in (?:one|two|three|four|five|six|seven|eight|nine|ten)|within|deadline|due (?:on|by)|overdue by|final warning|terminate|penalt\w*|legal action|breach|guarantee\w*|ensure compliance|finalize|approved|received|completed|already sent|you promised)\b", re.I)
ASK = re.compile(r"\b(?:delivery date|expected date|target date|date (?:you|we) can|date for delivery)\b", re.I)

def _items(state, group):
    ids = group["items"]
    lookup = {str(x["id"]): x for x in state["items"]}
    if not ids or len(set(ids)) != len(ids) or any(str(i) not in lookup for i in ids):
        raise ValueError("Draft sources missing or duplicated; reload the register.")
    return [lookup[str(i)] for i in ids]

def _clean(x):
    return str(x or "").replace("\r", " ").replace("\n", " ").strip()

def _fact_line(item):
    """One compact, indivisible source block. Preserve the register's wording."""
    header = f"• [{_clean(item['id'])}] {_clean(item['project'])} — {_clean(item['item'])}"
    detail = f"   Due {_clean(item['due'])}"
    if blocker := _clean(item.get("blocking")):
        detail += f"   ·   Needed for “{blocker}”"
    return f"{header}\n{detail}"

def _source_ids(body):
    return re.findall(r"\[(OI-[\w-]+)\]", body, flags=re.I)

def _fact_text(state, group):
    return "\n\n".join(_fact_line(x) for x in _items(state, group))

def _copy_note(group):
    """Name the recorded contact only after routing, outside model-written text."""
    if group.get("stage") != "escalate" or not group.get("cc"):
        return ""
    name = _clean(group.get("cc_name")).split()
    if name and re.fullmatch(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*",name[0]) and len(name[0]) <= 40:
        return f"I’ve copied {name[0]} to help resolve any remaining issues."
    return "I’ve included the project contact to help resolve any remaining issues."

def _check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": detail}

def _result(checks):
    return {"ok": all(c["passed"] for c in checks), "checks": checks,
            "errors": [c["detail"] for c in checks if not c["passed"]]}

def _text_checks(text):
    return (not NUMBER.search(text) and not re.search(r"@|https?://|www\.",text,re.I) and not DANGEROUS.search(text))

def _request_ok(prose):
    """A mention of a date does not by itself make a request."""
    found=False
    for line in re.split(r'[.!?\n;]+', prose):
        target=ASK.search(line)
        if not target:
            continue
        if re.search(r"\b(?:not|never|no|without|needn.t|don.t|won.t|cannot|ignore|disregard|cancel|unnecessary)\b",line,re.I):
            return False
        if re.search(r"\b(?:confirm|share|provide|advise|give|propose|send|specify|let (?:me|us) know|what.s|what is|when is)\b",line[:target.start()],re.I):
            found=True
    return found

def _new_document(prose,items):
    """Flag concrete extra deliverables in free text, including dependencies requested as items."""
    nouns=re.compile(r'\b(plan|proposal|report|survey|invoice|drawing|certificate|diagram|permit|brief|approval|contract|quote|estimate|form|design|sketch|letter|schedule|agreement|checklist|budget|rendering|specification|addendum|addenda|calculation|sample|document|photo|picture|waiver)s?\b',re.I)
    titles=" ".join(str(i.get('item') or '') for i in items).lower()
    facts=titles+" "+" ".join(str(i.get('blocking') or '') for i in items).lower()
    for line in re.split(r'[.!?;\n]+',prose):
        request=re.search(r'\b(?:send|share|submit|provide|attach|include|forward|supply|upload|need|deliver)\b',line,re.I)
        for m in nouns.finditer(line):
            if m[1].lower()=="plan" and re.match(r"\s+(?:to|around|ahead|on|accordingly)\b",line[m.end():],re.I):continue
            if m[1].lower()=="brief" and re.match(r"\s+(?:update|summary|note|reply)\b",line[m.end():],re.I):continue
            # A contextual 'for the permit' is different from 'please send the permit'.
            direct=request and request.start()<m.start() and not re.search(r'\b(?:for|needed by|blocking|regarding)\b',line[request.end():m.start()],re.I)
            if m[1].casefold() not in (titles if direct else facts):
                # Courtesy about help does not add a deliverable.
                if m[1].lower()=='document' and re.search(r'\b(?:you need|if you|supporting documents)\b',line,re.I):continue
                return True
    return False


SIGNOFFS = ("Thanks,", "Thank you,", "Many thanks,", "Kind regards,", "Best regards,",
            "Regards,", "Best,", "Thanks for your help,", "Thank you for your help,",
            "With appreciation,", "Warm regards,", "Best wishes,")


def _friendly_question(sentence):
    """Require a positive request, not just a question mark or the word 'update'."""
    return bool(sentence.endswith("?") and re.match(
        r"^(?:(?:How (?:is|are|has|have)|Any update on)\b|"
        r"(?:Could|Would|Can) you (?:please )?(?:send|give|share|confirm|advise|provide|let (?:me|us) know)\b|"
        r"(?:What is|What's|What’s) the (?:status|progress)\b)", sentence, re.I))


def wording_choices(group, raw):
    """These choices are derived from server-owned generation, never from submitted text."""
    multiple = len(group["items"]) > 1
    stage = group["stage"]
    intro = raw["opening"].strip()
    closing = raw["closing"].strip()
    if stage == "friendly":
        target = "each item below" if multiple else "the item below"
        intros = [intro, f"Could you share a brief update on {target}?",
                  f"How are things progressing with {target}?"]
        requests = [closing, "Please let us know where things stand.",
                    "Could you let me know where things stand?"]
    else:
        target = "the items below" if multiple else "the item below"
        date = "a firm delivery date" if stage == "escalate" else "a delivery date"
        if multiple:
            date += " for each item"
        intros = [intro, f"I’m following up on {target}.", f"I’m checking in about {target}."]
        requests = [closing, closing.replace("Please confirm ", "Please share ", 1),
                    f"Please confirm {date}.", f"Please share {date}.",
                    f"Could you confirm {date}?", f"Please provide {date}."]
    def unique(seq):
        return list(dict.fromkeys(seq))
    return {"opening": unique(intros), "request": unique(requests), "signoff": list(SIGNOFFS)}


def _compose_body(state, group, sender, opening, request, signoff):
    intro = " ".join(filter(None, (opening, _copy_note(group))))
    return "\n\n".join(p for p in (
        f"Hi {_clean(group['person']).split()[0]},", intro, _fact_text(state,group),
        request, f"{signoff}\n{_clean(sender)}") if p)


def _review_wording(state, group, sender, body, issued):
    """Accept only exact assemblies. No fuzzy matching or inference of new facts.

    Standalone callers without a saved generation can reconstruct guided wording
    only. The HTTP layer always supplies the actual, server-held generation.
    """
    if issued is None:
        import localwriter
        issued = localwriter.compose(_items(state, group), group['stage'])
    options = wording_choices(group, issued)
    parts = body.split("\n\n")
    if len(parts) < 4:
        return None
    # Pick from the finite phrase set, then rebuild *everything* from scratch.
    # A pasted suffix, extra line, invisible character, reordered item, or second
    # document cannot survive equality with the server-derived complete body.
    choices = {
        "opening": parts[1].removesuffix(" " + _copy_note(group)) if _copy_note(group) else parts[1],
        "request": parts[-2] if len(parts) == len(group["items"]) + 4 else "",
        "signoff": parts[-1].partition("\n")[0],
    }
    if not all(v in options[k] for k,v in choices.items()):
        return None
    if body != _compose_body(state, group, sender, **choices):
        return None
    changed = [k for k,v in choices.items() if v != options[k][0]]
    return {"selected": choices, "changed": changed,
            "opening_source": "Manager choice" if "opening" in changed else "Generated",
            "source_ids": list(group["items"])}



def verify_draft(state, group, body, sender=None, subject=None, *, issued=None):
    """Validate exact register facts in an edited body; no semantic truth guarantee."""
    items = _items(state, group)
    facts = [_fact_line(x) for x in items]
    body = str(body or "")
    # Check adjacent lines as a pair. Dates shared by different items are valid.
    lines = body.splitlines()
    pairs = [a+"\n"+b for a,b in zip(lines,lines[1:])]
    correct_lines = all(pairs.count(f) == 1 for f in facts)
    expected_ids = [str(x["id"]) for x in items]
    actual_ids = re.findall(r"^• \[([^\]]+)\]", body, flags=re.M)
    exact_ids = sorted(actual_ids) == sorted(expected_ids)
    # Exclude only matched pairs. An extra due line cannot borrow an exemption.
    protected = {j for i, pair in enumerate(pairs) if pair in facts for j in (i,i+1)}
    outside = "\n".join(l for i,l in enumerate(lines) if i not in protected)
    copy_note = _copy_note(group)
    copy_ok = not copy_note or outside.count(copy_note) == 1
    expected_name = _clean(group.get("person")).split()[0]
    greeting_ok = bool(lines) and lines[0] == f"Hi {expected_name},"
    signature_ok = bool(lines) and lines[-1] in group.get("requesters", [])
    if sender is not None:
        signature_ok = signature_ok and lines[-1] == sender
    # People can be named May or June. Exempt only the exact, verified name
    # fields. The same names in arbitrary date promises remain screened.
    free = outside.splitlines()
    if greeting_ok and free:
        free.pop(0)
    if signature_ok and free:
        free.pop()
    prose = "\n".join(free)
    if copy_note:
        prose = prose.replace(copy_note,"",1)
    new_doc = _new_document(prose,items)
    implied_deadline = re.search(
        r"\b(?:close of (?:business|play|work)|closing time|midday|noon|lunchtime|daybreak|sundown|"
        r"first thing|before lunch|after lunch|by lunch|before the meeting|end[- ]of[- ]day|"
        r"start of business|as (?:agreed|promised)|we agreed|you agreed|we discussed|per our (?:call|meeting|agreement))\b",
        prose,re.I)
    prose_ok = not implied_deadline and not new_doc and _text_checks(prose) and not re.search(r"\[[^\]]+\]",prose)
    review = _review_wording(state, group, sender or (lines[-1] if lines else ""), body, issued)
    if group["stage"] == "friendly":
        # For diagnostics, identify an absent request even if wording also fails.
        opening = lines[2] if len(lines) > 2 else ""
        ask_ok = _friendly_question(opening) or any(x in free for x in (
            "Please let us know where things stand.", "Could you let me know where things stand?"))
    else:
        ask_ok = _request_ok(prose)
    if review is None:
        policy_detail = "Unrecognized edits. Use Edit wording or Reset edits. New claims, deadlines and changes to the source cannot be approved."
    else:
        policy_detail = ("Wording matches the generated draft and permitted edits. Review meaning and tone."
                         if prose_ok else "Remove extra requests, dates, addresses or unsupported claims.")
    subject_ok = subject is None or subject == _subject(items,group["stage"])
    result = _result([
        _check("Recipient and sender greeting", greeting_ok and signature_ok and copy_ok, "Keep the recorded greeting, requester signature and any copied contact unchanged."),
        _check("Subject stage", subject_ok, "The subject must match the stage and source items."),
        _check("Exact source facts", correct_lines, "Keep every original item, project, due date and blocker line unchanged."),
        _check("Source coverage", exact_ids, "Include each expected item ID exactly once."),
        _check("Wording and timing", prose_ok and review is not None, policy_detail),
        _check("Stage-specific request", ask_ok,
               "Ask for an update on the requested item." if group["stage"] == "friendly"
               else "Ask for a delivery date for the requested work."),
    ])
    result["review"] = review
    return result

def _backend(messages):
    global _MODEL
    backend = os.getenv("PATRY_AI_BACKEND","").lower()
    path = os.getenv("PATRY_MODEL_PATH") or str(pathlib.Path(__file__).resolve().parent.parent / "runtime" / "qwen.gguf")
    if backend in ("", "auto"):
        backend = "llama" if pathlib.Path(path).is_file() else "ollama"
    with MODEL_LOCK:
        if backend in ("llama","llama_cpp","gguf"):
            try:
                from llama_cpp import Llama
            except ImportError as e:
                raise RuntimeError("Local GGUF runtime missing. Install llama-cpp-python or use Ollama.") from e
            if not pathlib.Path(path).is_file():
                raise RuntimeError("Local GGUF model not found. Set PATRY_MODEL_PATH.")
            if _MODEL is None:
                _MODEL = Llama(model_path=path, n_ctx=3072, n_threads=min(4,os.cpu_count() or 2),
                               n_gpu_layers=int(os.getenv("PATRY_GPU_LAYERS","0")), verbose=False)
            res = _MODEL.create_chat_completion(
                messages=messages,
                temperature=0.1, max_tokens=62, seed=42)
            return res["choices"][0]["message"]["content"], "Qwen2.5-1.5B Instruct (local GGUF)"
        if backend == "ollama":
            model = os.getenv("PATRY_OLLAMA_MODEL", "qwen2.5:1.5b")
            # Deliberately loopback-only to avoid transmitting even synthetic data elsewhere.
            req = urllib.request.Request("http://127.0.0.1:11434/api/chat",
                json.dumps({"model":model,"messages":messages,"stream":False,
                            "options":{"temperature":0.1,"seed":42,"num_predict":62}}).encode(),
                headers={"Content-Type":"application/json"},method="POST")
            try:
                with urllib.request.urlopen(req,timeout=180) as resp:
                    data=json.load(resp)
                return data["message"]["content"], f"{model} (local Ollama)"
            except Exception as e:
                raise RuntimeError(f"Ollama is unavailable or model {model} is not installed. Start Ollama and run ollama pull {model}.") from e
        raise RuntimeError(f"Unsupported local AI backend: {backend}")

def _subject(items,stage):
    """Lead with the project, then the decision needed from the recipient."""
    projects = list(dict.fromkeys(_clean(i["project"]) for i in items))
    if len(projects) == 1:
        scope = projects[0]
    else:
        labels = [p.removeprefix("Project ") or p for p in projects]
        scope = ", ".join(labels[:-1]) + " & " + labels[-1]
        if len(scope) > 35 or len(projects) > 3 or len(set(labels)) != len(labels):
            scope = f"{len(projects)} projects"
    if len(items) == 1:
        # Keep the full wording in the body. Trim drawing numbers or parenthetical
        # details for a subject that can be scanned in a narrow inbox.
        title = _clean(items[0]["item"])
        short = re.split(r",\s+|\s+\(|\s+per\s+|\s+in \w+ format$|\s+for\s+",title,maxsplit=1,flags=re.I)[0]
        if len(short) >= 12:
            title = short
        if len(title) > 54:
            title = title[:53].rsplit(" ",1)[0].rstrip("-,") + "…"
        if title[:1].isupper() and title[1:2].islower():
            title = title[0].lower()+title[1:]
        action = {"friendly":"Update on", "firm":"Delivery date for", "escalate":"Escalation on"}[stage]
        return f"{scope} — {action} {title}"
    action = {"friendly":"Updates on", "firm":"Delivery dates for", "escalate":"Escalation on"}[stage]
    return f"{scope} — {action} {len(items)} open items"

def selected_backend():
    return os.getenv('PATRY_AI_BACKEND','guided').lower() or 'guided'

def _focus(items,stage):
    return next((i for i in items if i.get('stage')==stage),items[0])

def _context(item):
    # Minimize model exposure. Do not expose internal notes in the outgoing email.
    def strip(text):
        return re.sub(r"\s+"," ",re.sub(r"\b\d+(?:nd|rd|th|st)?\b|[,;].*", "",_clean(text),flags=re.I)).strip().lower()
    return {'item':strip(item['item']),'blocking':strip(item.get('blocking'))}

def _prompt(item,stage,retry=False):
    task={"friendly":"Ask a friendly question like 'How is the survey for the permit coming along?'",
          "firm":"Start with 'I’m following up on' and connect the missing item to the work it holds up, e.g. 'I’m following up on the soil samples for the inspection.'",
          "escalate":"Start with 'Could you clarify what is holding up' and name the item."}[stage]
    if retry:
        task="Write a single statement starting with 'I’m following up on the' followed by the name of the item. No question."
    instructions=("Write the first sentence of an email to a person who owes us an item. "+task+
        " Mention the item by name. Keep it short. No dates, numbers, names, claims or greeting. Use only facts given as data. Respond with just the sentence in English.")
    return [{"role":"system","content":instructions},{"role":"user","content":json.dumps({'item':_context(item)['item']} if retry else _context(item))}]

def _validate_sentence(sentence,item):
    if not isinstance(sentence,str) or not re.fullmatch(r"[A-Za-z][A-Za-z ’'(),&/–-]{8,175}[.?]",sentence) or not _text_checks(sentence):
        raise ValueError("The model included a date, number, unsafe wording or extra text.")
    if not re.match(r"^(?:how (?:is|are|has|have)|I[’']m following up on|I am following up on|could you|can you|would you|what is|what[’']s|is there|are there)\b",sentence,re.I):
        raise ValueError("The generated opening was not a neutral follow-up.")
    def words(t):return re.findall(r"[a-z]+",t.casefold())
    ctx=_context(item)
    item_words=set(words(ctx["item"]))-set("to for in and of by per the with on".split())
    actual=set(words(sentence))
    if not item_words or len(actual & item_words)<min(2,len(item_words)):
        raise ValueError("The question did not identify the actual deliverable.")
    glue=set(words("How is are has have coming going along progressing progress I'm am following up on the for a an to of with by and in this that these from about your our us you can could would please share provide give send update let know where things stand status what holding it held back delaying delayed there any issues affecting clarify as regards regarding work getting ready doing at we still waiting thanks"))
    if re.search(r"\band (?:the |our )?"+re.escape(ctx['blocking'])+r"\b",sentence.lower()) and ctx["blocking"]:
        raise ValueError("The opening may have mistaken a dependency for a second item.")
    # Dependency-specific words can only occur as a trailing purpose after
    # the requested document. Asking for the dependency first reverses causality.
    dependency = set(words(ctx["blocking"])) - item_words - glue
    if actual & dependency:
        suffix = re.search(r"\bfor (?:the |our )?" + re.escape(ctx["blocking"]) +
                           r"(?: coming along| progressing)?[.?]$", sentence, re.I)
        prefix_words = set(words(sentence[:suffix.start()])) if suffix else set()
        if (not suffix or prefix_words & dependency or
                len(prefix_words & item_words) < min(2, len(item_words))):
            raise ValueError("The dependency must follow the requested item as its purpose.")
    if actual-set(words(ctx['blocking']))-set(words(ctx['item']))-glue:
        raise ValueError("Wording went beyond the source item and its recorded dependency.")
    # A vocabulary check alone lets the writer turn "getting ready" into
    # "that is ready". Constrain the entire statement, including word order.
    # A neutral reference can omit a trailing parenthetical detail. A
    # purpose can be replaced only with the recorded dependency.
    title = ctx["item"]
    titles = {title, re.sub(r"\s*\([^()]+\)$", "", title).strip()}
    dep = ctx["blocking"]
    targets = set(titles)
    if dep:
        for name in titles:
            short = name.partition(" for ")[0]
            for stem in (name, short):
                if stem:
                    targets.update({f"{stem} for {dep}", f"{stem} for the {dep}"})
    def normalize(s):
        # Excel headings omit articles ("decision on wetland setback").
        # Keep the same preposition and all substantive words in order.
        return re.sub(r"\b(for|on) the ", r"\1 ", s.casefold().replace("’", "'"))
    framing = (
        r"(?:i'm|i am) following up on (?:the )?(.+)\.",
        r"how (?:is|are) (?:the )?(.+?) (?:coming along|progressing|going)\?",
        r"(?:could|would|can) you (?:please )?clarify what is holding up (?:the )?(.+)\?",
        r"(?:could|would|can) you (?:please )?(?:provide|share|send|give us) "
        r"(?:a brief|an) update on (?:the )?(.+)\?",
        r"what(?:'s| is) the status of (?:the )?(.+)\?",
    )
    allowed = {normalize(t) for t in targets if t}
    if not any((m := re.fullmatch(pattern, normalize(sentence))) and m.group(1) in allowed
               for pattern in framing):
        raise ValueError("Use a neutral follow-up with the source title and optional recorded purpose only.")

def _llm_write(items,stage):
    focus=_focus(items,stage)
    errors=[]
    for retry in range(2):
        content,model=_backend(_prompt(focus,stage,retry))
        opening=content.strip().strip('"')
        try:
            _validate_sentence(opening,focus)
            break
        except ValueError as e:
            errors.append({"reason":str(e),"excerpt":opening[:180]})
    else:
        raise RuntimeError("No draft created. Both generated openings failed the source check. Try guided drafting. "+errors[-1]["reason"])
    internal=all(str(i.get('party_type')).strip().lower().startswith('internal') for i in items)
    closing=""
    if stage=="friendly" and not _friendly_question(opening):
        closing="Could you let me know where things stand?"
    elif stage!="friendly":
        target = "a firm delivery date" if stage == "escalate" else "a delivery date"
        if len(items)>1:
            target += " for each item"
        closing = f"Can you confirm {target}?" if internal else f"Please confirm {target}."
    return dict(opening=opening,closing=closing,focus_ids=[focus['id']],model=model), errors

def generate(state,group,sender=None):
    if group.get('held') or group.get('skipped') or group.get('stage') not in STAGES:
        raise ValueError("Group is on hold or skipped. Check the source before drafting.")
    items=_items(state,group)
    requesters=group.get("requesters",[])
    if not sender and len(requesters)==1: sender=requesters[0]
    if not sender or sender not in requesters:
        raise ValueError("Select a recorded requester for this draft.")
    stage=group['stage']
    guided=selected_backend()=="guided"
    if guided:
        from localwriter import compose
        raw,failures=compose(items,stage),[]
    else:
        raw,failures=_llm_write(items,stage)
    if not raw["focus_ids"] or not set(raw["focus_ids"]) <= set(group["items"]):
        raise ValueError("Missing source for generated request.")
    body = _compose_body(state,group,sender,raw["opening"].strip(),raw["closing"].strip(),SIGNOFFS[0])
    subject=_subject(items,stage)
    checked=verify_draft(state,group,body,sender=sender,subject=subject,issued=raw)
    if not checked["ok"]: raise ValueError("Draft failed checks. "+" ".join(checked["errors"]))
    return dict(subject=subject,body=body,model=raw['model'],validation=checked,approved=False,
                generated_at=dt.datetime.now(dt.timezone.utc).isoformat(),raw=raw,original_opening=raw["opening"],wording=wording_choices(group,raw),
                copy_note=_copy_note(group),retry_count=len(failures),
                rejected_attempts=failures,focus=raw["focus_ids"],draft_mode="guided" if guided else "generative")
