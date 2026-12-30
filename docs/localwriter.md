# Offline guided drafting

The guided writer runs with Python’s standard library. It fits two small text classifiers in memory on first use. The only training input is `data/writer-training.tsv`, with 156 synthetic document titles and 120 synthetic notes or dependencies. No model download, API key or workbook training is needed.

The first classifier reads the document type and title. The second reads each note and blocker separately. For example, a proposal blocking a permit review prompts a request about supporting documents. If the note says “New revisions requested”, the writer asks about changes still needing review instead. The wording comes from a limited set of sentence forms. The classifiers choose the topic and next step. This mode does not generate unrestricted prose.

## How a draft is built

1. Each classifier learns a normalized average vector for each of its six categories. The features are words and adjacent word pairs, with simple plural normalization. TF-IDF weighting discounts words common to several categories and ignores features that occur only once.
2. A prediction needs cosine similarity of at least 0.17 and a lead of at least 0.12 over the runner-up. These are similarity cutoffs, not probabilities. Weak evidence produces a general request. A document noun must also appear in the source title or type.
3. The register engine determines the group and highest eligible stage. Among items at that stage, the writer prefers a recognized note, then a recognized dependency, then the document type. Ties use register order. A mixed group can name a particular document when its type identifies the sole highest-stage item. The closing asks for a delivery date for each item on firm follow-ups and escalations. Internal requests are shorter.
4. The writer returns an opening, a closing, a source ID for review and a model label. The surrounding app supplies the greeting, exact source lines for **all** eligible items, signature, subject and recipients. A project manager must check the wording before approval.

## Reproduce the evaluation

Run from the repository root.

```sh
python -m unittest test_localwriter -v
python test_localwriter.py --evaluate
```

A separate assistant wrote 28 synthetic test titles without seeing the training examples. The test titles were held out of training and threshold selection. The expected labels and all three misses are preserved in `test_localwriter.py`.

| Independent titles | Expected label | General wording instead | Wrong specific label |
|---|---:|---:|---:|
| Drawings | 3 | 1 | 0 |
| Reports | 4 | 0 | 0 |
| Authorizations | 3 | 1 | 0 |
| Quotes and proposals | 4 | 0 | 0 |
| Schedules | 3 | 1 | 0 |
| Correspondence | 4 | 0 | 0 |
| Ambiguous, expected general | 4 | 0 | 0 |
| **Total** | **25** | **3** | **0** |

The title classifier matched 25 of 28 labels, including all four ambiguous examples. It chose general wording for a riser diagram, a sidewalk closure permission and a maintenance calendar. This test measures title classification. It cannot establish the quality of complete emails or performance on real correspondence.

During development, leave-one-out checks on the training examples guided the thresholds. For each row the check rebuilds the vocabulary and centroids without that row. Results were 139 correct, 15 general and 2 wrong for titles, and 101 correct, 18 general and 1 wrong for context. These are development results. For example, “Submission delayed” was mistaken for review context when held out. The writer can miss a nuance or ask an irrelevant question even when every register fact is preserved.

The unit tests also exercise all 28 independent titles across three reminder stages and both recipient styles. They check stage wording, source IDs, length, punctuation and shorter internal drafts. Separate cases cover mixed stages, conflicting evidence, unsupported source text and malformed groups.
