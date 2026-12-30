# What reply suggestions can and cannot do

A suggestion is an interpretation of a message. Even a correctly labeled delivery says nothing about whether the right file arrived. Inspect the file separately. The manual list is a reading aid. A person must decide whether to correct the register.

## Test the tradeoff

Run `python replay_holdout.py` for the new synthetic study or `python replay_holdout.py --prior` for the earlier one. See [comments](comments-results.json) and [floor plans](floor-plan-results.json). The code checks the test, training, scoring and predictor digests. These are three-class suggestions plus a fourth outcome, human review. Each 80-message study has 20 of each intended outcome. The 60 actionable messages contain an asserted delivery, delay or delivery commitment. A wrong suggestion includes asserting an update on a message that needs review.

| Scenario and method | Right labels | Right suggestions / proposed | Right of 60 actionable | Missed by deferral | Wrong proposals |
|---|---:|---:|---:|---:|---:|
| Submission comments, this build | 24/80 | 4/4 | 4/60 | 56/60 | 0/4 |
| Submission comments, preceding Review build | 24/80 | 4/4 | 4/60 | 56/60 | 0/4 |
| Submission comments, ordered keywords | 51/80 | 39/50 | 39/60 | 18/60 | 11/50 |
| Submission comments, raw classifier | 56/80 | 44/54 | 44/60 | 14/60 | 10/54 |
| Floor plans, this and preceding Review builds | 30/80 | 10/10 | 10/60 | 50/60 | 0/10 |
| Floor plans, Impact | 39/80 | 26/33 | 26/60 | 34/60 | 7/33 |
| Floor plans, ordered keywords | 45/80 | 33/45 | 33/60 | 23/60 | 12/45 |
| Either study, always review | 20/80 | None | 0/60 | 60/60 | None |

A separate AI author fixed the new English cases and answers without seeing the code or earlier cases. The implementation was locked before scoring. This is a single synthetic request to a contractor for “Consolidated submission comments” on Project Alder. The fixture uses OI-015 as a separate invented identifier. It does not represent row OI-015 in the supplied register. The preceding test used a single floor-plan target. Neither set estimates performance on real correspondence or routing among several projects. The new set is now exposed. Do not describe a rerun after changes as unseen.

This version correctly labeled 1/20 delivery claims, 3/20 delays, 0/20 promises and 20/20 review cases on the new set. The keyword method made 4 incorrect delivery suggestions out of 19. The app made only one delivery suggestion. Four total suggestions cannot establish reliability. The app leaves most work to a person.

## Development and diagnostics

The previously exposed 40 grading-plan examples in `data/reply-blind.tsv` are regressions despite the historical filename. Run `python benchmark.py`. The different 40 in `data/reply-test.tsv` are familiar examples. The 36 in `data/reply-development.tsv` and a prior 96-case diagnostic also informed development. Training uses only the 176 examples in `data/reply-training.tsv`. The reversal “The revised grading plan is delayed no longer.” is an explicit development case. It now goes to review. Conservative phrasing rules can defer genuine alerts too.

The [multi-item check](attribution.md) tests assigning item IDs, a separate task. `python -m unittest test_reply_review -v` exercises retention. Check the original message in all cases, including where the program suggests an update. The queue cannot catch every wrong suggestion.
