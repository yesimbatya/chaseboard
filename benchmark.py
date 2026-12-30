"""Reproduce the frozen synthetic reply benchmark without accessing any workbook."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re

import replies


BLIND = replies.TRAIN.with_name("reply-blind.tsv")
DEVELOPMENT = replies.TRAIN.with_name("reply-development.tsv")
LABELS = replies.LABELS


def _read(path):
    pairs = [line.split("\t", 1) for line in path.read_text(encoding="utf-8").splitlines()]
    if any(label not in LABELS or not text.strip() for label, text in pairs):
        raise ValueError(f"Invalid test input in {path.name}")
    return pairs


def _validate(rows, files):
    """Ignore case, contractions, spacing and punctuation in the overlap check."""
    def key(text):
        return " ".join(re.findall(r"\w+", replies._normalize(text)))
    messages = [key(text) for _, text in rows]
    if len(set(messages)) != len(messages):
        raise ValueError("Duplicate benchmark messages")
    if len(set(Counter(label for label, _ in rows).values())) != 1 or set(label for label, _ in rows) != set(LABELS):
        raise ValueError("Unbalanced benchmark")
    for path in files:
        if set(messages).intersection(key(text) for _, text in _read(path)):
            raise ValueError(f"Message overlap with {path.name}")


def _score(data, classify):
    counts = Counter()
    errors = []
    for label, text in data:
        predicted = classify(text)
        if predicted not in LABELS:
            raise ValueError("Unknown prediction")
        counts[label, predicted] += 1
        if predicted != label:
            errors.append({"expected": label, "predicted": predicted, "text": text})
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


def evaluate(path=BLIND):
    """Score one preselected open item. No examples are used to fit the classifier."""
    path = Path(path)
    rows = _read(path)
    _validate(rows, (replies.TRAIN, replies.TEST, DEVELOPMENT) if path == BLIND else (replies.TRAIN, replies.TEST))
    item = {"id": "OI-002" if path == BLIND else "OI-999", "item": "Revised grading plan", "status": "Open"}

    def live(text):
        parts = replies.analyze_parts(text, [item])
        return parts[0]["intent"] if len(parts) == 1 else "review"

    return {
        "total": len(rows),
        "training": len(_read(replies.TRAIN)),
        "model": _score(rows, live),
        "baseline": _score(rows, replies._keyword_baseline),
        "raw_classifier": _score(rows, replies._classify),
        "whole_message": _score(rows, lambda text: replies.analyze(text, [item])["status"]),
        "preselected": item,
        "sha256": {f.name: sha256(f.read_bytes()).hexdigest() for f in
                   (path, replies.TRAIN, Path(replies.__file__))},
    }


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true", help="Use the earlier 36-case development set")
    args = parser.parse_args()
    report = evaluate(DEVELOPMENT if args.development else BLIND)
    print(json.dumps(report, ensure_ascii=False, indent=2))
