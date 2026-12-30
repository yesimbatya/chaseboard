# Matching updates to Avery’s open items

Across 12 fictional replies, the app identified **16 of 26 updates with one clear source item**. It assigned no incorrect item IDs. It deferred 14 of the 30 statements, including all four statements that required review and ten with a clear target. Six replies had every statement handled correctly.

| Replies | Wording | Correct ID | Wrong ID | Correctly deferred | Missed ID |
|---|---|---:|---:|---:|---:|
| A–C | Explicit item IDs | 8 | 0 | 0 | 0 |
| D–F | Item names close to the register | 8 | 0 | 0 | 0 |
| G–H | Short references or paraphrases | 0 | 0 | 0 | 5 |
| I–L | One ambiguous, closed, combined or contradictory reference | 0 | 0 | 4 | 5 |
| **Total** | **30 statements** | **16** | **0** | **4** | **10** |

A reliable way to use the tool is to keep one update per sentence and name the item. In case I, the sender mentioned an unspecified Alder item and then named the servicing brief. The checker deferred both statements. A reviewer could still identify the brief by reading the original reply.

## Scope and method

This is a diagnostic. The AI reviewer had seen the matching code, wrote [12 messages and expected IDs](../tools/qa/attribution.json) using Avery Stone’s supplied register entries, and froze the labels before running the test. No result was used to tune the matcher. Each statement had one target ID or an explicit instruction to defer when there was no safe single choice. A reference to closed item OI-042 was among the four cases requiring review.

The [script](../tools/qa/attribution.py) loads the original workbook, selects Avery’s four open rows and passes a whole message at a time to the application’s `analyze_parts` function. It checks that the returned quotations align exactly with the statements before scoring item IDs. A statement can be deferred because of the wording of another statement or because the status is unclear. This measures which item the interface identifies. The [separate reply test](reply-eval.md) covers the suggested status. Neither test verifies an actual attachment.

To reproduce, run `python tools/qa/attribution.py` from the project folder. The script prints the expected and returned IDs for every reply. The input SHA-256 is `5637d8056e265cfd69dce9dce07f0f6d9909e60fea2e77278ed9e1e95099a33e`.
