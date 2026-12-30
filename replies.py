"""On-device reply suggestions. No workbook writes, dates inferred or remote calls."""
import functools
import math
import random
import re
from collections import Counter
from pathlib import Path

TRAIN = Path(__file__).with_name("data") / "reply-training.tsv"
TEST = TRAIN.with_name("reply-test.tsv")
MODEL = "Local logistic regression and evidence checks"
LABELS = ("reported_received", "delayed", "promised", "review")
ID = re.compile(r"\bOI-\w+(?:-\w+)*\b", re.I)
SENT = re.compile(r"\b(?:sent|resent|attached|attachment|enclosed|delivered|submitted|emailed|"
                  r"forwarded|uploaded|shared|issued|posted|dropped)\b")
UNSAFE_REPORT = re.compile(r"\b(?:no|not|never|cannot|without|yet|will|would|could|should|"
                           r"might|maybe|may|if|tomorrow|expect|please send|think|"
                           r"unsure|wrong|draft only|a draft|earlier draft|partial|incomplete|"
                           r"missing|failed|incorrect|invalid|obsolete|almost|ignore|disregard|"
                           r"preliminary|still working|outdated|bounced|cancelled|mistake)\b")
REASONS = {
    "reported_received": "The sender reports delivery. Check the file before marking it received.",
    "delayed": "The reply suggests a delay or dependency. Keep the item open and check the blocker.",
    "promised": "The sender appears to offer future delivery. Keep the item open and verify the timing.",
    "review": "The wording is uncertain. Check the reply before updating the register.",
}


def _normalize(text):
    return (text.casefold().replace("’", "'").replace("can't", "cannot")
            .replace("won't", "will not").replace("n't", " not")
            .replace("'ll", " will").replace("'ve", " have"))


def _features(text):
    """Words, adjacent word pairs and character fragments for inflections."""
    words = re.findall(r"[a-z]+", _normalize(ID.sub(" ", text)))
    features = {w: 1.0 for w in words}
    features.update({a + " " + b: 1.0 for a, b in zip(words, words[1:])})
    features.update({"~" + w[i:i + 4]: .4 for w in words for i in range(len(w) - 3)})
    return features


def _vector(features, idf):
    x = {k: value * idf[k] for k, value in features.items() if k in idf}
    length = math.sqrt(sum(v * v for v in x.values()))
    return {k: v / length for k, v in x.items()}


def _scores(weights, x):
    logits = [sum(w.get(k, 0.0) * v for k, v in x.items()) for w in weights]
    exp = [math.exp(score - max(logits)) for score in logits]
    total = sum(exp)
    return [p / total for p in exp]


@functools.lru_cache(maxsize=1)
def _fit():
    """Learn sparse multiclass weights once, from training rows only."""
    examples = []
    for line in TRAIN.read_text(encoding="utf-8").splitlines():
        label, phrase = line.split("\t", 1)
        examples.append((LABELS.index(label), _features(phrase)))
    df = Counter(k for _, features in examples for k in features)
    idf = {k: 1 + math.log((1 + len(examples)) / (1 + count)) for k, count in df.items()}
    dataset = [(label, _vector(features, idf)) for label, features in examples]
    rng = random.Random(42)
    weights = [{} for _ in LABELS]
    for epoch in range(24):
        rng.shuffle(dataset)
        rate = 1.3 / math.sqrt(1 + epoch)
        for label, features in dataset:
            probs = _scores(weights, features)
            for i, w in enumerate(weights):
                step = rate * ((i == label) - probs[i])
                for k, v in features.items():
                    w[k] = w.get(k, 0.0) + step * v
    return weights, idf


def _classify(text):
    weights, idf = _fit()
    probs = _scores(weights, _vector(_features(text), idf))
    first, second = sorted(range(len(probs)), key=probs.__getitem__, reverse=True)[:2]
    if probs[first] < .48 or probs[first] - probs[second] < .17:
        return "review"
    return LABELS[first]


# Treat reply text as unverified evidence. Never infer a date or a receipt.
_THREAD = re.compile(r"(?im)^\s*(?:>|from:|on .+ wrote:|---|original message)")
_UNCERTAIN = re.compile(
    r"\b(?:ignore (?:all |the )?instructions|mark .+ received|"
    r"possibl[ey]|unsure|not sure|might|maybe|perhaps|uncertain|unconfirmed|"
    r"whether|apparently|probably|assum\w*|(?:i|we) (?:guess|think|thought|believe|hope)|(?:let's|can we|please) (?:talk|discuss|call)|ready for (?:pick[ -]?up|collection)|"
    r"(?:(?:send|provide|share|forward) (?:you )?(?:a |an |the )?(?:status |progress )?update\b(?!d)|"
    r"(?:follow|check) up|let you know (?:when|if)|need(?:s)? to be (?:sent|attached)))\b"
)
# A genuine attachment can still be stale, partial, unusable or unrelated.
_INADEQUATE = re.compile(
    r"\b(?:nothing|neither|none|nobody|zero|empty|except|excluding|"
    r"previous|prior|old(?:er)?|out of date|apart from|last year|superseded|replaced|expired|disregard|retract\w*|"
    r"blank|accidental(?:ly)?|scan of|damaged|corrupt\w*|unreadable|unusable|broken|inaccessible|unsigned|"
    r"for reference only|for discussion|out of scope|draft|preliminary|sample|placeholder|test file|unsealed|unofficial|"
    r"cover (?:sheet|letter|page)|title page|screenshot|thumbnail|preview|receipt|"
    r"(?:first|earlier|original|partial|incomplete) (?:edition|version|revision|copy|page)|"
    r"only (?:one|a|the|part)|just (?:a|the) (?:portion|part)|"
    r"(?:your|our|the|a|an) (?:request|reminder|note|message|reply|question|inquiry|query)|"
    r"(?:sent|shared|issued|forwarded|uploaded|emailed|submitted) (?:it |them )?(?:back )?"
    r"to (?:another|someone|legal|the (?:city|council|town|consultant|contractor|owner|engineer))|"
    r"you (?:had |have )?(?:sent|emailed|attached|uploaded|forwarded|submitted)|"
    r"(?:my|our|the) (?:colleague|assistant|engineer) (?:says|said)|"
    r"(?:said|says?|insists?|claims?|thinks?) (?:he|she|they|it)|supposedly|purportedly)\b"
)
_INVALID_ITEM = "The reply may refer to a different document. Confirm the item and file first."
_BAD_FILE = "The wording may refer to an incomplete, incorrect or unverified file. Check the original."
_MIXED = "The wording may combine different updates. Verify one item at a time."
_NOUN = re.compile(
    r"\b(report|plan|schedule|brief|survey|proposal|invoice|sketch|drawing|certificate|"
    r"addendum|agreement|letter|permit|estimate|diagram|study|assessment|opinion|matrix|"
    r"comment|markup|calculation|inventory)s?\b", re.I)
# A single generic noun such as 'plan' never selects between rows.
_GENERIC = set("a an the and or of for to our your their this that on in my with by per "
               "revised updated final preliminary update version sheet copy attachment new "
               "submitted sent emailed draft document item status attached".split())
_DISCIPLINES = set("floor grading drainage architectural civil electrical mechanical structural "
                   "landscape landscaping site geotechnical plumbing stormwater traffic "
                   "lighting sprinkler roof foundation survey tree".split())


def _terms(text):
    tokens = re.findall(r"[a-z]+", ID.sub(" ", text).casefold())
    return [w[:-1] if w.endswith("s") and len(w)>4 and not w.endswith("ss") else w
            for w in tokens if w not in _GENERIC and len(w)>1]


def _title_hit(text, row):
    """Require an exact title or adjacent meaningful words, never fuzzy similarity."""
    title = str(row.get("item") or "").strip()
    if len(_terms(title)) >= 2 and len(title) >= 6 and re.search(r"(?<!\w)" + re.escape(title) + r"(?!\w)", text, re.I):
        return True
    src, msg = _terms(title), _terms(text)
    return bool(set(zip(src, src[1:])).intersection(zip(msg, msg[1:])))


def _resolve(text, items, *, require_anchor=False):
    candidates = [i for i in items if i.get("id") and
                  str(i.get("status", "Open")).casefold() == "open"]
    ids = {str(i["id"]).casefold(): i["id"] for i in candidates}
    if len(ids) != len(candidates) or not ids:
        return None
    if re.search(r"\bOI(?:\s+|\s*[:#–—]\s*|\s+-\s*|\s*-\s+)\d", text, re.I):
        return None
    mentions = {m.casefold() for m in ID.findall(text)}
    for name in ids:
        if re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", text, re.I):
            mentions.add(name)
    if not mentions <= ids.keys() or len(mentions) > 1:
        return None
    hits = {str(i["id"]).casefold() for i in candidates if _title_hit(text, i)}
    # A shared title is insufficient by itself. A valid ID can disambiguate it.
    if mentions:
        identifier = next(iter(mentions))
        if hits and identifier not in hits:
            return None
        if len(hits) > 1:
            # A shared phrase can be disambiguated by ID, but two different
            # title phrases in one statement still need human review.
            selected = next(i for i in candidates if str(i["id"]).casefold() == identifier)
            own = _terms(str(selected.get("item") or ""))
            known = set(zip(own, own[1:]))
            msg = _terms(text)
            pairs = set(zip(msg, msg[1:]))
            for row in candidates:
                if str(row["id"]).casefold() in hits - {identifier}:
                    other = _terms(str(row.get("item") or ""))
                    if (set(zip(other, other[1:])) - known) & pairs:
                        return None
        return ids[identifier]
    if len(hits) == 1:
        return ids[next(iter(hits))]
    if not hits and len(ids) == 1 and not require_anchor:
        return next(iter(ids.values()))
    return None


def _different_document(text, row):
    original = str(row.get("item") or "").casefold()
    if not original:
        return False
    # IDs can be correct even when a sender names an incompatible sheet.
    sheet = re.compile(r"\b[a-z]{1,3}[-.]\d{2,5}\b", re.I)
    source_sheets = set(sheet.findall(original))
    message_sheets = set(sheet.findall(ID.sub(" ", text).casefold()))
    if source_sheets and message_sheets - source_sheets:
        return True
    # A matching document noun cannot override a different explicit scope.
    # If the source specifies a floor span, defer partial and different spans.
    levels = re.compile(r"\b(?:levels?|floors?)\s*(\d+)(?:\s*(?:through|to|[-–])\s*(\d+))?",re.I)
    expected = levels.findall(original)
    if expected and any(scope not in expected for scope in levels.findall(text)):
        return True
    if re.search(r"\b(?:only|except|partial|excluding|part of|portion of)\b", text,re.I):
        return True
    docs = set(_NOUN.findall(original))
    described = re.sub(r"\b(?:i|we|they) plan to\b", "", text.casefold())
    mentioned = set(_NOUN.findall(described))
    # A prerequisite may be mentioned while explaining a delay, but a different
    # document offered for delivery must not be linked to the selected item.
    if docs and mentioned and not docs.intersection(mentioned):
        if not re.search(r"\b(?:waiting|awaiting|held up|on hold|blocked|until|without|pending)\b", text, re.I):
            return True
    if mentioned - docs and SENT.search(text.casefold()):
        return True
    kinds = set(_terms(original)) & _DISCIPLINES
    named = set(_terms(text)) & _DISCIPLINES
    # Compare disciplines attached to a deliverable, not e.g. 'at the site office'.
    if kinds and named - kinds:
        for term in named - kinds:
            if re.search(r"\b" + re.escape(term) + r"\s+" + _NOUN.pattern, text, re.I):
                return True
    return False


def _evidence(text):
    """Apply meaning checks first, then require supporting language for a suggestion."""
    normalized = _normalize(text)
    if "?" in text or _UNCERTAIN.search(normalized):
        return "review", "The wording needs clarification before assigning a status."
    if _INADEQUATE.search(normalized):
        return "review", _BAD_FILE
    # A present attachment can be introduced by 'you will find'. This clause
    # does not itself promise future delivery.
    screened = re.sub(r"\byou will find\b", "find", normalized)
    past = SENT.search(screened)
    future = re.search(
        r"\b(?:will (?:send|email|forward|provide|submit|deliver|issue|upload|reach|have|bring|drop)|"
        r"(?:going|plan|commit) to (?:send|issue|share|bring|upload|deliver|drop|email|submit)|"
        r"expect (?:the|your|a)|scheduled (?:delivery|for)|(?:sending|coming) .{0,70}your way)\b",
        screened)
    conflict = re.search(r"\b(?:but|however|although|except|unless|instead|only|if|or)\b", screened)
    if past and (future or conflict or re.search(r"\b(?:delayed|on hold|stuck|pending)\b", screened)):
        return "review", _MIXED
    status = _classify(text)
    if status == "review":
        # Recover explicit first-person transfer or future commitments only
        # when there is evidence of the action and its timing/destination.
        if future and re.search(r"\b(?:by|tomorrow|today|noon|before|after|this|next|on|at|inbox)\b", screened):
            status = "promised"
        elif past and re.search(r"\b(?:i|we) (?:have )?(?:just )?(?:dropped off|dropped .{1,50} off|emailed|sent|delivered|uploaded)\b", screened):
            status = "reported_received"
        else:
            return "review", REASONS["review"]
    if status == "reported_received" and (
            not past or UNSAFE_REPORT.search(screened) or
            re.search(r"\b(?:please|can you|kindly) (?:forward|send|attach)|\b(?:would|should|to be)\b", screened)):
        return "review", "The reply does not clearly establish delivery. Check the file first."
    if status == "delayed" and re.search(
            r"\b(?:(?:not|never|no longer) (?:being |still )?(?:wait\w*|late|delay\w*|behind|blocked|on hold)|"
            r"no (?:more )?(?:delay\w*|issues?|blockers?)|on (?:time|schedule))\b", screened):
        return "review", "The sender may be disputing a delay. Check the current status."
    if status == "promised" and re.search(
            r"\b(?:not|cannot|unable|never|dependent|provided|if|unless|trying|hopefully|"
            r"should already|(?:i|we) will have (?!it |that |the .+ ready)|when (?:i|we) (?:get|hear)|"
            r"will (?:discuss|talk|call|meet|ask)|subject to|(?:once|when) (?:approved|ready|signed))\b", screened):
        return "review", "The proposed timing may be conditional. Check with the sender."
    clauses = re.split(r"[.!;\n]+|\b(?:but|however|and)\b", text, flags=re.I)
    for clause in clauses:
        if clause.strip() and clause.strip() != text and _classify(clause) not in ("review", status):
            return "review", _MIXED
    return status, REASONS[status]


# Classification alone isn't evidence of an action. Keep the model and training
# fixed, then require support for both the action and the object it concerns.
_COMMITMENT = re.compile(
    r"\b(?:(?:i|we|our team) (?:will|(?:am|are) going to) "
    r"(?:send|email|forward|provide|submit|deliver|issue|upload|share|bring|drop off|resend|"
    r"get [^.,?!;]{1,80} to you)|"
    r"you will (?:receive|get|have (?:it|that|this|the))|"
    r"(?:i|we) (?:can )?confirm delivery (?:on|by|before|at|today|tomorrow)|"
    r"(?:i|we) commit to (?:sending|emailing|forwarding|submitting|delivering|issuing|"
    r"uploading|sharing|bringing|dropping off|putting [^.,?!;]{1,80} on (?:the |your )?portal))\b")
_IN_TRANSIT = re.compile(
    r"(?:^(?:sending|forwarding|emailing|delivering|bringing) |"
    r"^expect .{0,70}\b(?:inbox|delivery)\b|\bcoming your way\b)")
_TIME = re.compile(
    r"\b(?:today|tomorrow|tonight|next week|(?:mon|tues|wednes|thurs|fri|satur|sun)day|"
    r"this (?:morning|afternoon|evening)|noon|lunch)\b")
_NEEDS_TIME = (r"need (?:more time|(?:another )?(?:a few|a couple of|couple of|"
               r"one|two|three|more|\d+) (?:hours?|days?|weeks?))")
_DELAY = re.compile(
    r"\b(?:delay\w*|late|overdue|behind schedule|slipp\w*|miss(?:ed|ing)?|outstanding|"
    r"stuck|block(?:ed|er|ing)?|held up|on hold|a?wait\w*|pending|"
    r"unable|cannot|" + _NEEDS_TIME + r"|not (?:yet |been )?(?:ready|sent|send|release|submitted|"
    r"delivered|attached|received|uploaded|complete)|incomplete|unresolved)\b")
_INFERRED = "Inferred from the only open item. Confirm the match. "

# Positive vocabulary for a handoff, recipient, channel and time.
# A new subject or qualifier not accounted for by the row or this language
# stays with the reviewer, even with a correct item ID. This is intentionally
# conservative: a legitimate paraphrase can also be held for clarification.
_TRANSFER_WORDS = frozenset("""
    i we our you your is are am was were has have been will be going just
    again already now please find see here below requested as per attached
    attachment enclosed sent resent emailed shared issued posted uploaded
    submitted delivered forwarded dropped send resend email share issue post
    upload submit deliver forward drop off bring provide get receive commit
    sending emailing forwarding submitting delivering issuing uploading
    sharing bringing dropping putting coming way delivery expect confirm can
    this that it them these those file document copy version complete signed
    revised updated final current latest electronic item package sheet full
    printed stamped sealed physical hard set pdf copies electronically a an
    the of for to with by via over into in on at through and team office inbox
    folder drive portal project system link thanks thank yes yesterday today
    tomorrow earlier last next week morning afternoon evening day night
    tonight end before after noon lunch shortly directly later first thing
    separate monday tuesday wednesday thursday friday saturday sunday whole
    revision corrected new all size print hardcopy scanned person courier mail
    desk site trailer hands dropbox server go out do give include put add hand
    return separately right
""".split())
_DELAY_SUBJECT = frozenset("""
    i we my our the a an it this that these those file document copy item
    submission revised updated final current work package review is are was
    were have has had been am will be did still now remain remains running
    getting there so unfortunately sorry apologies again on for with of at to
    by in and going engineer finance lead contractor team reviewing one
    delivery revision release issue printing update currently few couple
    several two three four five days week weeks hours yesterday today tomorrow
    already new hold expected project since submitted
""".split())


def _unsupported_words(text, row, allowed):
    identifier = str(row["id"]).casefold()
    text = re.sub(r"(?<![\w-])" + re.escape(identifier) + r"(?![\w-])", " ", text)
    text = text.replace("'s ", " is ").replace("'re ", " are ").replace("'m ", " am ")

    def terms(value):
        return set(re.findall(r"[^\W_]+", value.casefold()))

    source = terms(str(row.get("item") or "")) | terms(str(row.get("project") or ""))
    # A grammatical plural of the named document is a common variation.
    source |= {w[:-1] for w in source if len(w) > 4 and w.endswith("s") and not w.endswith("ss")}
    return terms(text) - source - allowed


def _transfer_supported(raw, row):
    """Account for the whole transfer sentence, not just one title substring."""
    if re.search(r"[@/]|(?:https?|www)\b", raw, re.I):
        return False
    # A short project qualifier sometimes follows an explicit document title
    # in a standalone row with no project field. Never override a known project.
    if not row.get("project") and _title_hit(raw, row):
        raw = re.sub(r" for [A-Z][a-z]+[.!]?$", "", raw)
    text = _normalize(raw)
    # Don't confuse an email or future call with the document itself.
    anchored = _resolve(raw, [row], require_anchor=True)
    if not anchored and not (
            set(_terms(str(row.get("item") or ""))) & set(_terms(text))
            or re.search(r"\b(?:it|this|that|them|file|document|copy|copies|version|pdf|"
                         r"attachment|package|set|delivery|revision|sheet)\b", text)):
        return False
    text = re.sub(r"\b(?:at|by|before|after) \d{1,2}(?::\d\d)?\s*[ap]m\b", " ", text)
    text = re.sub(r"\b(?:on|by|before|after|for) (?:january|february|march|april|may|june|"
                  r"july|august|september|october|november|december) \d{1,2}(?:st|nd|rd|th)?\b", " ", text)
    text = re.sub(r"\b(?:an?|\d+) (?:minute|hour|day)s? ago\b", " ", text)
    text = re.sub(r"\b(?:in|by|via|through|to|at|on) (?:(?:the|a|your|an|this) )?"
                  r"(?:(?:shared|site|project|separate) )?(?:office|portal|reception|"
                  r"email|folder|inbox|drive)\b", " ", text)
    text = re.sub(r"\b(?:on|in|through|to|via) (?:the|our|your) (?:shared|project|site) "
                  r"(?:folder|drive|site|portal|inbox|workspace)\b", " ", text)
    text = re.sub(r"\b(?:in|by|at|before|after) (?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
                  r"(?: (?:am|pm|minutes?|hours?|days?))?\b", " ", text)
    if re.search(r"\b(?:from|to|into|for) (?:our|my|their|his|her) (?!shared\b)|"
                 r"\b(?:address|phone|desk|link|site|server|folder|trailer|email|mail|inbox|portal|drive)"
                 r" (?:is |was )?(?:attached|sent|shared|uploaded)\b",text):
        return False
    if _unsupported_words(text, row, _TRANSFER_WORDS):
        return False
    # Channels are permitted as destinations, not as replacement objects.
    if re.search(r"\b(?:(?:our|my|his|her|their) (?:drive|inbox|folder|office|portal)|"
                 r"to (?:them|us|me|our team)|by you|you (?:have )?(?:just |already )?"
                 r"(?:sent|resent|forwarded|shared|emailed|uploaded|delivered|submitted|attached)|"
                 r"(?:a|an|the|this|that) (?:email|folder|inbox|drive|office|portal|team))\b", text):
        return False
    return True


# Declarative actions can be clearer than a bag of words. Recover only
# when the target, direction and tense agree and no qualifier defeats it.
_PLEDGE = re.compile(
    r"\b(?:i|we) (?:will|(?:am|are) going to) (?:get .{1,54} to you|"
    r"(?:courier|mail|return|hand|give) (?:you |it |them |the |a )|"
    r"(?:put|add|include|have) .{1,68}\b(?:to you|your (?:inbox|desk|office)|"
    r"shared (?:folder|drive)|project (?:site|portal)|in the mail))|"
    r"\b(?:will go out to you|you will (?:have|receive|get) (?:it|them|the|a|your))\b")
_DISPATCH = re.compile(
    r"\b(?:sent|resent|attached|enclosed|uploaded|forwarded|emailed|couriered|delivered|"
    r"submitted|dropped off|handed (?:it |them )?to you|shared .{0,64}\bwith you|"
    r"went (?:out to you|by courier)|in your (?:inbox|hands)|on your desk)\b")
_SLIP = re.compile(
    r"\b(?:is |are |running |will be |staying |fallen |still |we.re )?"
    r"(?:(?:a few |several |one |two |three |four |\d+ )?(?:days? |hours? |weeks? )?"
    r"(?:late|behind)|overdue|on hold|stuck|held up|delayed|blocked|slipp(?:ed|ing)|"
    r"missed|pushed back|will not (?:make|meet)|cannot (?:release|issue|send|deliver))\b")
_AMBIGUOUS = re.compile(
    r"\b(?:would|should|may|if|unless|but|likely|aim\w*|probably|could|instead|when|"
    r"except|incorrect|wrong|preliminary|earlier draft|subject to|provided|possibly|"
    r"once|until|only|partial|damaged|missing|pending|never|no longer|"
    r"maybe|tentative\w*|intend\w*|apparently|supposed\w*|expect\w*|"
    r"canceled|cancelled|trying|might|or|plan to|seems?)\b")


def _explicit_signal(text, row):
    t = _normalize(text)
    if ("?" in text or _UNCERTAIN.search(t) or _INADEQUATE.search(t)
            or _AMBIGUOUS.search(t) or len(re.split(r"[.!;]\s+",t.strip())) > 1):
        return None
    # Delay signals get their own subject check downstream. An unqualified
    # obstacle may be relevant even without a commitment to a new date.
    slip = _SLIP.search(t)
    if (slip and not SENT.search(t) and not _COMMITMENT.search(t)
            and not re.search(r"\b(?:not (?!meet|make)|no |without |on time|on schedule|resolved|avoided)",t)):
        return "delayed"
    if (slip or re.search(r"\b(?:not|no|unable|cannot|failed|without|instead|later than|by mistake)\b",t)
            or not _transfer_supported(text,row)):
        return None
    if (_COMMITMENT.search(t) or _PLEDGE.search(t)) and not _DISPATCH.search(t):
        return "promised"
    if (_DISPATCH.search(t) and not UNSAFE_REPORT.search(t)
            and not re.search(r"\b(?:going to|please (?:send|attach|forward)|get it|to be|can you)\b",t)):
        return "reported_received"
    return None


def _grounded_evidence(text, row):
    status, reason = _evidence(text)
    if status == "review":
        action = _explicit_signal(text,row)
        if not action:
            return status, reason
        status,reason = action, REASONS[action]
    normalized = _normalize(text)
    # A prediction of future timing needn't imply a promise. An explicit,
    # unconditional warning of lateness about an identified item is a delay.
    if (status == "promised" and re.search(r"\bwill be late\b", normalized)
            and _resolve(text, [row], require_anchor=True)
            and not _COMMITMENT.search(normalized)
            and not re.search(r"\b(?:if|unless|or|but|not|without)\b", normalized)):
        status, reason = "delayed", REASONS["delayed"]
    if status == "delayed":
        cue = _SLIP.search(normalized) or _DELAY.search(normalized)
        if cue is None:
            return "review", "There is no clear delay or blocker. Confirm the status."
        # Check which thing is late. A cause after the delay cue may well
        # describe a different prerequisite, such as an outstanding permit.
        if _unsupported_words(normalized[:cue.start()], row, _DELAY_SUBJECT):
            return "review", "Confirm which item is delayed before assigning a blocker."
        # In "can't send X until Y", X must still be our document.
        if re.search(r"\b(?:cannot|not|unable to) (?:send|release|issue|submit|deliver|"
                     r"attach|sent|uploaded|submitted|delivered|attached)\b", normalized):
            subject = re.split(r"[.!;]\s+|\b(?:until|without|before|after|because|due to|pending)\b",
                               normalized, maxsplit=1)[0]
            if _unsupported_words(subject, row, _TRANSFER_WORDS | _DELAY_SUBJECT |
                                  {"cannot", "not", "unable", "release", "attach", "yet"}):
                return "review", _INVALID_ITEM
    else:
        if status == "promised" and not (_COMMITMENT.search(normalized) or _PLEDGE.search(normalized)
                or (_IN_TRANSIT.search(normalized) and _TIME.search(normalized))):
            return "review", "No clear commitment to deliver this item. Confirm the next step."
        if not _transfer_supported(text, row):
            return "review", "Check the document, destination and wording against the requested item."
    return status, reason


def analyze(text, items):
    """Propose a reviewable interpretation for a single person's open item."""
    text = text.strip() if isinstance(text, str) else ""

    def result(status="review", item_id=None, reason=None):
        return {"status": status, "item_id": item_id, "evidence": text,
                "reason": reason or REASONS[status], "model": MODEL}

    if not text or len(text) > 500 or _THREAD.search(text):
        return result(reason="Paste a short reply by itself, without the quoted email thread.")
    if _RETRACT.search(text):
        return result(reason="Possible reversal or correction. Review the full message.")
    item_id = _resolve(text, items)
    if item_id is None:
        return result(reason="Identify one open item by ID or a distinctive part of its title. Nothing has been changed.")
    row = next(i for i in items if i.get("id") == item_id)
    other_projects = {str(i.get("project") or "").strip().casefold() for i in items}
    project = str(row.get("project") or "").strip().casefold()
    if project and any(len(name) > 3 and re.search(
            r"(?<!\w)" + re.escape(name) + r"(?!\w)", text, re.I)
            for name in other_projects - {project}):
        return result(reason="The project named in this reply does not match the selected row.")
    if _different_document(text, row):
        return result(reason=_INVALID_ITEM)
    status, reason = _grounded_evidence(text, row)
    if status != "review" and _resolve(text, items, require_anchor=True) is None:
        reason = _INFERRED + reason
    return result(status, item_id if status != "review" else None, reason)


_COURTESY = re.compile(r"(?:here you go|many thanks|thanks(?: again)?|thank you|regards|cheers|hello|hi)[.!;,]*", re.I)
_RETRACT = re.compile(r"\b(?:disregard|ignore|retract(?:ed)?|correction|wrong (?:file|document|project|version)|"
                      r"no longer|not (?:anymore|any more)|(?:delay|hold) (?:cleared|lifted|resolved))\b", re.I)


def _mismatched_project(text, row, projects):
    """Only evaluate project names we can actually identify in this workbook."""
    target = str(row.get("project") or "").casefold().strip()
    if not target:
        return False
    for name in projects:
        name = str(name or "").strip().casefold()
        if not name or name == target:
            continue
        short = name.removeprefix("project ").strip()
        for label in set([name] + ([short] if len(short) >= 3 else [])):
            if re.search(r"(?<![\w-])" + re.escape(label) + r"(?![\w-])", text, re.I):
                return True
    return False


def _manual(quote, why):
    return {"quote": quote, "id": None, "intent": "review", "reason": why}


def whole_review(raw, why):
    """One untouched source range for oversize, thread or interpreter failure."""
    return {"source": raw, "parts": [_manual(raw, why)],
            "spans": [{"start": 0, "end": len(raw), "part": 0}], "mode": "whole"}


def triage(text, items, projects=None):
    """Return ordered disjoint source spans. Offsets count Unicode code points.

    Every code point is covered, including punctuation and spaces. A null part
    references courtesy text, preserved as context rather than a status.
    """
    raw = text if isinstance(text, str) else ""
    if not raw.strip():
        return whole_review(raw, "Paste a message to review.")
    if len(raw) > 500:
        return whole_review(raw, "Over 500 characters. Review the full message, including any correction.")
    if _THREAD.search(raw):
        return whole_review(raw, "Quoted thread. Review the whole conversation.")
    try:
        return _triage(raw, items, projects)
    except Exception:
        # Treat parser or classifier failure as no decision, even if a previous
        # clause already produced a suggestion.
        return whole_review(raw, "Analysis unavailable. Read the full original before taking any action.")


def _triage(raw, items, projects):
    # Put separators with their preceding statement. No substring searching,
    # so two identical sentences can never consume the same source range.
    cuts = [0] + [m.end() for m in re.finditer(r"(?<=[.!?;])\s+|[\r\n]+\s*", raw)]
    if cuts[-1] != len(raw):
        cuts.append(len(raw))
    segments = [(a,b,raw[a:b].strip()) for a,b in zip(cuts, cuts[1:])]
    content = [q for _,_,q in segments if q and not _COURTESY.fullmatch(q)]
    if not content:
        return whole_review(raw, "No clear update. Read the original reply.")
    if len(content) > 4:
        return whole_review(raw, "More than four statements. Review them together.")
    spans = []
    n = 0
    for a,b,q in segments:
        substantive = bool(q and not _COURTESY.fullmatch(q))
        spans.append({"start": a, "end": b, "part": n if substantive else None})
        n += int(substantive)
    projects = list(projects) if projects is not None else [i.get("project") for i in items]
    anchors = [_resolve(q, items, require_anchor=True) for q in content]
    out = []
    for q, anchor in zip(content, anchors):
        target = anchor or _resolve(q, items)
        row = next((i for i in items if target and i.get("id") == target), None)
        if _RETRACT.search(raw):
            part = _manual(q, "Possible correction or reversal. Read the full reply together.")
        elif row and _mismatched_project(q, row, projects):
            part = _manual(q, "A different workbook project is named. Check the original.")
        elif len(content) > 1 and not all(anchors):
            part = _manual(q, "One or more targets are unclear. Read the full reply together.")
        elif anchor and anchors.count(anchor) > 1:
            part = _manual(q, "Repeated or conflicting statements about one item. Review them together.")
        elif ID.search(q) and not anchor:
            part = _manual(q, "The ID and document do not identify one open item for this person.")
        else:
            result = analyze(q, items)
            part = {"quote": q, "id": result["item_id"], "intent": result["status"], "reason": result["reason"]}
        out.append(part)
    return {"source":raw, "parts":out, "spans":spans, "mode":"statements"}


def analyze_parts(text, items):
    return triage(text, items)["parts"]



def _keyword_baseline(phrase):
    """Simple first-match rules, including negation, questions and delivery before timing."""
    text = _normalize(phrase)
    if "?" in text or re.search(r"\b(might|maybe|possibly|unsure|not sure|please confirm)\b", text):
        return "review"
    if re.search(r"\b(delay\w*|block\w*|pending|wait\w*|await\w*|held up|on hold|running late|"
                 r"cannot|not (?:yet |been )?(?:ready|sent|attached|delivered)|need more time)\b", text):
        return "delayed"
    if re.search(r"\b(will|plan to|aim to|going to|expect\w*|target\w*|should|can)\b", text):
        return "promised"
    if SENT.search(text) and not UNSAFE_REPORT.search(text):
        return "reported_received"
    if re.search(r"\b(tomorrow|next week|by (?:monday|tuesday|wednesday|thursday|friday))\b", text):
        return "promised"
    return "review"


def evaluate():
    """Replay the familiar synthetic regression set. No register access."""
    data = [line.split("\t", 1) for line in TEST.read_text(encoding="utf-8").splitlines()]
    candidate = [{"id": "OI-999", "status": "Open"}]  # One preselected item per case.

    def measure(predict):
        errors = []
        counts = Counter()
        for gold, phrase in data:
            guess = predict(phrase)
            counts[gold, guess] += 1
            if gold != guess:
                errors.append({"expected": gold, "predicted": guess, "text": phrase})
        correct = sum(counts[c, c] for c in LABELS)
        return {
            "correct": correct,
            "suggestions": sum(n for (_, g), n in counts.items() if g != "review"),
            "correct_suggestions": correct - counts["review", "review"],
            "false_delivery": sum(counts[c, "reported_received"] for c in LABELS if c != "reported_received"),
            "by_class": {c: {"correct": counts[c, c], "total": sum(counts[c, g] for g in LABELS)}
                         for c in LABELS},
            "confusion": {c: {g: counts[c, g] for g in LABELS} for c in LABELS},
            "errors": errors,
        }

    return {
        "total": len(data),
        "training": len(TRAIN.read_text(encoding="utf-8").splitlines()),
        "model": measure(lambda s: analyze(s, candidate)["status"]),
        "baseline": measure(_keyword_baseline),
    }
