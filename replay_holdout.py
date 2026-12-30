"""Replay a post-freeze synthetic study. Never used for training or inference."""
from hashlib import sha256
from pathlib import Path
import json
import benchmark
import replies

CASES = replies.TRAIN.with_name("reply-comments.tsv")
PRIOR = replies.TRAIN.with_name("reply-floor-plans.tsv")
# Separate fictional test fixture. Its ID is not a lookup into sample.xlsx.
ITEM = {"id":"OI-015", "item":"Consolidated submission comments", "project":"Project Alder", "status":"Open"}
FLOOR = {"id": "OI-007", "item": "Coordinated floor plans, levels 2 to 6",
        "project": "Project Alder", "status": "Open"}
FROZEN = {
    "reply-comments.tsv": "5c69205012463bf71d7b7a3c507407c55b2c5e075bbf7422473cefc75c87c709",
    "reply-floor-plans.tsv": "d228deec963c85df938576f78293c867fd0a0790c77042a362109b4c1c41b235",
    "reply-training.tsv": "4446d21553ff07a410eab2d8d856d0d3d682eff31f074ad527342f6834090de7",
    "replies.py": "412d518fb9fc8ce16b744e3c73ae01e94fb8f6b7d1870c3d087d0447622781b0",
    "benchmark.py": "ca9c081523325f6b4e862195594fa69aa7e12264714834e99a3a661338e62b16",
}


def evaluate(prior=False):
    cases, item = (PRIOR, FLOOR) if prior else (CASES, ITEM)
    rows = benchmark._read(cases)
    benchmark._validate(rows, (replies.TRAIN, replies.TEST, benchmark.DEVELOPMENT, benchmark.BLIND, CASES if prior else PRIOR))
    hashes = {p.name: sha256(p.read_bytes()).hexdigest()
              for p in (cases, replies.TRAIN, Path(replies.__file__), Path(benchmark.__file__))}

    def primary(text):
        parts = replies.analyze_parts(text, [item.copy()])
        return parts[0]["intent"] if len(parts) == 1 else "review"

    return {"total": len(rows), "preselected": item, "exposed_regression": prior, "sha256": hashes,
            "matches_frozen": all(FROZEN.get(k) == v for k,v in hashes.items()),
            "model": benchmark._score(rows, primary),
            "baseline": benchmark._score(rows, replies._keyword_baseline),
            "whole_message": benchmark._score(rows, lambda t: replies.analyze(t, [item.copy()])["status"])}


if __name__ == "__main__":
    import sys
    print(json.dumps(evaluate(prior="--prior" in sys.argv), ensure_ascii=False, indent=2))

