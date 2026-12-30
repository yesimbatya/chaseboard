"""Offline guided drafting. Learn request types, never generate register facts."""
from collections import Counter, defaultdict
from functools import lru_cache
from math import log, sqrt
from pathlib import Path
import re

TRAINING = Path(__file__).with_name("data") / "writer-training.tsv"
MODEL = "Local TF-IDF classifier · guided drafting"
_STAGES = ("friendly", "firm", "escalate")
_STOP = set("a an and at before by for from in is of on or the to with".split())


def _features(text):
    """Ignore numbers and punctuation. Share evidence across simple plurals."""
    normalized = re.sub(r"\bsign[- ]off\b", "signoff", str(text or "").lower())
    words = re.findall(r"[a-z]+", normalized)
    tokens = []
    for word in words:
        if word in _STOP:
            continue
        if word.endswith("ies"):
            word = word[:-3] + "y"
        elif word.endswith(("ches", "shes")):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "is")):
            word = word[:-1]
        tokens.append(word)
    return set(tokens) | {a + " " + b for a, b in zip(tokens, tokens[1:])}


def _unit(vector):
    length = sqrt(sum(value * value for value in vector.values()))
    return {key: value / length for key, value in vector.items()}


class _Classifier:
    """Nearest class centroid with abstention on weak or conflicting evidence."""

    def __init__(self, examples):
        rows = [(label, _features(text)) for label, text in examples]
        frequency = Counter(term for _, terms in rows for term in terms)
        # Discount terms spread across classes, such as "site". Ignore words
        # seen only once rather than letting an incidental match drive a draft.
        classes = defaultdict(set)
        for label, terms in rows:
            for term in terms:
                classes[term].add(label)
        self.idf = {term: (1 + log(len(rows) / n)) / len(classes[term])
                    for term, n in frequency.items() if n >= 2}
        sums = defaultdict(Counter)
        for label, features in rows:
            sums[label].update(self._vector(features))
        self.centres = {label: _unit(total) for label, total in sums.items()}

    def _vector(self, features):
        return _unit({t: self.idf[t] for t in sorted(features) if t in self.idf})

    def predict(self, text):
        vector = self._vector(_features(text))
        scores = [(sum(v * centre.get(t, 0) for t, v in vector.items()), label)
                  for label, centre in self.centres.items()]
        (best, label), (runner_up, _) = sorted(scores, reverse=True)[:2]
        if best < 0.17 or best - runner_up < 0.12:
            return "unknown"
        return label


@lru_cache(maxsize=1)
def _models():
    rows = defaultdict(list)
    for line in TRAINING.read_text(encoding="utf-8").splitlines():
        task, label, text = line.split("\t")
        rows[task].append((label, text))
    return _Classifier(rows["document"]), _Classifier(rows["context"])


# Constrain output to requests. A model prediction can change the wording but
# cannot add a source claim, quote a note, manufacture a date or choose a CC.
_OBJECTS = {
    "drawing": "drawings drawing plans plan sketch sketches layout elevations sections",
    "report": "report reports study studies assessment assessments analysis findings results",
    "authorization": "sign-off sign-offs approval approvals permit permits certificate consent authorization",
    "quote": "proposal proposals offer offers quote quotation estimate bid pricing price rates",
    "schedule": "schedule schedules timeline programme timetable",
    "correspondence": "response responses comments clarification answers reply feedback",
}


def _subject(kind, row):
    """Only name a document when its class and a source noun agree."""
    for field in ("item", "type"):
        text = re.sub(r"\bsign[- ]?off\b", "sign-off", str(row.get(field) or "").lower())
        words = set(re.findall(r"[a-z-]+", text))
        for noun in _OBJECTS.get(kind, "").split():
            if noun in words:
                return ("your " if kind == "correspondence" else "the ") + noun
    return None


# A specific note or downstream dependency takes precedence over the usual
# next step for the document. All suggestions are conditional or questions.
_REQUESTS = {
    # external, internal
    "input": ("let me know what you still need from us", "flag any missing input"),
    "timing": ("let me know if anything might delay delivery", "flag any possible delays"),
    "revision": ("flag any changes you need us to review", "flag any open revisions"),
    "review": ("let me know if you need any supporting documents", "flag any missing documents"),
    "work": ("flag anything that could delay the next steps", "flag any possible delays"),
    "purchase": ("let me know which decisions you need from us", "flag any pending decisions"),
    "drawing": ("flag any details that need our input", "flag any open details"),
    "report": ("let me know if any checks are still in progress", "flag any pending checks"),
    "authorization": ("let me know if you need anything else for the review", "flag any open issues"),
    "quote": ("highlight any terms you would like to discuss", "flag any open terms"),
    "schedule": ("let me know if any details are still open", "flag any open details"),
    "correspondence": ("let me know if we can clarify anything", "flag any open questions"),
    "unknown": ("let me know if we can help move this along", "flag any issues"),
}


def compose(items, stage):
    """Draft for an eligible group. The caller owns routing, facts and approval."""
    if stage not in _STAGES or not items:
        raise ValueError("Choose an eligible group and reminder stage.")
    ids = [str(item.get("id") or "").strip() for item in items]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("Each source needs a unique ID.")
    focuses = [i for i, item in enumerate(items) if item.get("stage", stage) == stage]
    eligible = _STAGES[:_STAGES.index(stage) + 1]
    if not focuses or any(item.get("stage", stage) not in eligible for item in items):
        raise ValueError("The group must use its highest eligible stage.")

    documents, context = _models()
    kinds = [documents.predict(f"{i.get('type') or ''} {i.get('item') or ''}") for i in items]
    # Start from the highest stage and prefer a source with a meaningful note.
    # The full source list remains in the email, including lower-stage items.
    def need(index):
        row = items[index]
        note = context.predict(row.get("notes"))
        blocker = context.predict(row.get("blocking"))
        if note != "unknown":
            return 3, note
        if blocker != "unknown":
            return 2, blocker
        return int(kinds[index] != "unknown"), kinds[index]

    needs = {i: need(i) for i in focuses}
    focus = max(focuses, key=lambda i: needs[i][0])
    multiple = len(items) > 1
    internal = all(str(i.get("party_type")).strip().lower().startswith("internal") for i in items)
    action = _REQUESTS[needs[focus][1]][internal]
    kind = kinds[focus]
    mixed = len(focuses) < len(items)
    # Name a particular item only when its category identifies it unambiguously.
    name = _subject(kind, items[focus])
    specific = mixed and len(focuses) == 1 and name and kinds.count(kind) == 1
    subject = (name or "the item below") if not multiple or specific else "the items below"

    if stage == "friendly":
        if internal:
            opening = f"Any update on {subject}?"
        elif not multiple and name and kind in {"drawing", "report", "correspondence"}:
            opening = f"Could you let us know when you expect to share {subject}?"
        elif not multiple and name and kind in {"quote", "schedule"}:
            opening = f"Could you share a brief update on {subject}?"
        else:
            opening = f"Could you share a quick update on {subject}?"
        closing = f"Please {action}."
    else:
        # The subject and CC carry the escalation. State the need directly
        # without announcing the escalation to the recipient a second time.
        opening = f"I'm following up on {subject}"
        date = "a firm delivery date" if stage == "escalate" else "a delivery date"
        if specific:
            opening += " and the other " + ("item" if len(items) == 2 else "items") + " below"
        opening += "."
        each = " for each item" if multiple else ""
        closing = f"Please confirm {date}{each} and {action}."
        if internal:
            closing = f"Can you confirm {date}{each} and {action}?"

    return {"opening": opening, "closing": closing, "focus_ids": [ids[focus]], "model": MODEL}
