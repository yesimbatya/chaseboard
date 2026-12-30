"""Run synthetic multi-item replies through the production statement matcher."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import engine
import replies


def evaluate():
    data = Path(__file__).with_suffix(".json").read_bytes()
    cases = json.loads(data)
    state = engine.load_workbook((ROOT / "data" / "sample.xlsx").read_bytes())
    rows = [i for i in state["items"] if i["person"] == "Avery Stone" and i["status"].lower() == "open"]
    if len(rows) != 4:
        raise ValueError("Use the unmodified supplied register for this diagnostic.")
    summary = Counter(matched=0, wrong_id=0, unsafe_id=0, deferred=0, correctly_deferred=0)
    exact = 0
    lines = []
    for case in cases:
        source = case["statements"]
        text = " ".join(phrase for _, phrase in source)
        parts = replies.analyze_parts(text, rows)
        if [q["quote"] for q in parts] != [phrase for _, phrase in source]:
            raise ValueError(f"Case {case['case']} changed segmentation. Recheck the alignment manually.")
        results = []
        for (expected, _), part in zip(source, parts):
            predicted = part["id"]
            if expected is None:
                key = "correctly_deferred" if predicted is None else "unsafe_id"
            elif predicted is None:
                key = "deferred"
            else:
                key = "matched" if predicted == expected else "wrong_id"
            summary[key] += 1
            results.append(key)
        exact += int(all(result in ("matched", "correctly_deferred") for result in results))
        lines.append({"case": case["case"], "expected": [x for x, _ in source],
                      "predicted": [q["id"] for q in parts], "results": results})
    return {"replies": len(cases), "all_statements_correct": exact,
            "statements": sum(summary.values()), "counts": dict(summary),
            "input_sha256": sha256(data).hexdigest(), "details": lines}


if __name__ == "__main__":
    result = evaluate()
    print("Inputs", result["input_sha256"])
    for row in result["details"]:
        print(row["case"], row["expected"], "->", row["predicted"])
    print("All statements correct", result["all_statements_correct"], "/", result["replies"])
    print("Total statements", result["statements"], result["counts"])
