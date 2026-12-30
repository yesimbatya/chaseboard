# Verification report

These are observed software tests on fictional data. Independent review here means other AI agents designed test cases and drove the browser separately. No human field trial has taken place.

## Register and routing

The register contains 42 items. On the Settings date of 29 December 2026 there are 24 open, past-due items. Project totals are Alder 11, Cedar 5, Birch 3, Dogwood 3 and Elm 2. Seventeen people owe those items. The rest of the workbook has nine items due today or later, seven received, one cancelled and one without a due date.

Four of the 24 have been reminded too recently. OI-032 has a requested date after its due date. These five stay out of reminders. The remaining 19 split into eight friendly, seven firm and four escalating items. Grouping at the highest stage produces 14 emails. Felix has no usable address. Omar and Wesley lack an escalation contact. These three holds account for four items, leaving 11 routable groups and 15 items. Avery’s group has two requesters, so bulk drafting covers ten groups and requires a separate selection for Avery.

## What ran

The unit count, registration checks and reply studies refer to this version. The saved browser, guided and Qwen logs linked here are reference runs from the preceding Review release, preserved for comparison. They are not the new recording. The new release was also exercised separately. See the independent review package for its raw logs. Generation and retry counts can vary.

| Run | Result | Evidence |
|---|---|---|
| Engine, validation, workbook, HTTP, guided writing and replies | 129 tests passed | `python -m unittest discover -v` |
| Independent guided-mode browser flows | 35 main checks, 16 edge checks, eight review interactions and 18 desktop and touch checks passed | [77 observed checks](browser-checks.txt) |
| Guided browser run | 12 checks passed using the local classifier and guided writer | [Guided browser results](browser-guided.json) |
| Generative browser run | 12 checks passed, including Excel import/export, stage comparison, approval, receipt, routing and a missing CC | [Browser results](browser-results.json) |
| All routable groups with Qwen | 11 drafts passed the source checks. Seven passed on first generation and four needed a second attempt | [Actual drafts and rejected text](actual-model-evidence.jsonl) |
| Guided writing on the same groups | 11 drafts passed the source checks | [Actual guided drafts](guided-drafts.jsonl) |
| Guided title classifier | 25 of 28 independent synthetic labels matched. Three used a general request | [Method and limitations](localwriter.md) |
| Reply classifier and checks | 24/80 labels correct, versus 51/80 for keyword rules. 4/4 suggestions correct. 76 deferred, including 56 missed actionable updates. | [Methods and errors](reply-eval.md) |
| Matching statements to documents | 12 fictional replies with 30 statements. The app assigned 16 of 26 identifiable statements to the correct item, made no wrong assignments, and deferred 14 | [Diagnostic results](attribution.md) |
| Separate register calculation | Recomputed all 42 rows, decisions and routing at seven and ten days, checked 22 archived subjects and bodies and 18 freshly prepared guided emails | `python tools/qa/register_oracle.py` |

The test sets overlap in the features exercised. A browser check is an observation about one step in a workflow. It is not a separate user trial.

**Following a blocker.** The overview groups open rows with matching project and Blocking values. Project Alder’s site plan resubmission has four overdue rows across three people. The browser tests trace them to their sources, confirm receipt of just OI-002, then restore the original draft and four inputs with Undo. These groups describe recorded dependencies. They do not estimate schedule impact or prove which project is on the critical path.

**Review controls.** On a fresh workbook, ten days between reminders changes OI-005, OI-007, OI-021 and OI-033 to waiting. There are still 24 overdue items. The forecast and applied policy agree on 15 eligible items and seven routable groups. The rollback restores the prior decisions. When OI-007 and OI-002 have already been received, only three of these rows move. A separate browser test checks both recipients after undoing an approval. It also checks the full editable email against its read-only preview at three widths.

**What was caught.** In one live run Qwen asked what was holding up both a geotechnical report addendum and a foundation permit. Only the report was owed. The source check rejected the extra request. The model regenerated the opening using only the item. The outgoing fact line kept the permit as the dependency. Avery, Bianca and Liam also required a retry. The archived run includes every rejected opening. Exact wording can vary between model runtimes and even with prior session history.

## What the checks establish

The approved draft must match an assembly the server can reproduce. Register fields, current group, sender, exact item coverage, subject, stage, allowed wording and an explicit request are checked again at approval. The review sheet records who supplied the opening and which wording choices changed. The manager remains responsible for accuracy, tone and permission to copy the contact. “Register matched” refers to consistency with the working workbook. That workbook can include corrections entered by the manager.

In a directed guided test, Impact accepted 25 of 44 unsafe proposals. The preceding Review release and this version accepted none. All three accepted 12 supported controls. Three of six additional harmless changes now pass. Use **Edit wording** for sign-offs such as “Warm regards,”. The other three are still rejected. A separate enumeration checked 2,232 guided combinations across 12 sender and group selections. Twelve underwent approval, export and undo. For Wesley after correction of a missing CC, the actual local Qwen opening with an extra article was accepted. Fourteen changes to protected facts or order, 24 additions and eight payload changes were refused. Manually deleting the article was refused too.

The preceding API could approve an existing draft when the body, revision or sender was omitted, among other malformed requests. Six of 20 such requests passed before and none passed here. The server now requires the current integer revision, group key, sender and proposed body. Excel distinguishes issued drafts from approved text and also carries session history. Unapproved edits made only in the browser and the manual-review list stay out. Item and routing changes invalidate affected approvals.

The generated sentence is also screened as a whole. Injected test outputs that reversed the document and dependency, or claimed the document was ready, were rejected. The injection tests are separate from the recorded Qwen run. A different runtime or different source title can yield a generation failure even for a harmless paraphrase. There is no silent substitution when the model fails twice.

Independent Chromium checks covered desktop, emulated touch and a reduced viewport. A 581-character correction is retained in full for manual review. The exposed reversal “The revised grading plan is delayed no longer.” now defers. The list also retains deferred messages after closing the reply dialog, across this tab only. Repeated occurrences within a message remain visible. There is no estimate of time saved. An unknown project can still produce a wrong suggestion outside the manual list. For example, “The revised grading plan is delayed for Project Maple.” was assigned to Project Alder. Review every proposed match against the full text.

In the standard workbook, changing from seven to ten days changes Settings B3 and the corresponding instructions C7, C8 and C9. Independent checks of nine server exports and eight downloads across desktop and touch found agreement in all 17 observations. They exercise overlapping behavior. Only recognized instruction columns are maintained. An arbitrary note elsewhere can still contain outdated text.

**Simulation.** All projects, people, correspondence and changes are fictional. The browser drove the app and the generative run used real local model weights. No email or mailbox connection exists. A manual verification checkbox records the operator’s assertion. Several named unit tests inject failures or pause the writer to exercise race conditions. No live model quality conclusion is drawn from those fixtures.

## Reproduce

These reruns used an existing Linux environment with Python 3.12, openpyxl, Playwright, Chromium and the optional local GGUF runtime already present. The first-install paths, macOS, Ollama, physical phones and other browser engines were not retested here. Test commands assume dependencies are available. Use the project root. The scripts start local test servers. Run them sequentially.

```sh
python -m unittest discover -v
python test_localwriter.py --evaluate
python test_replies.py
python benchmark.py
python benchmark.py --development
python replay_holdout.py
python replay_holdout.py --prior
python tools/qa/attribution.py
python tools/qa/register_oracle.py
PATRY_AI_BACKEND=guided python evaluate_drafts.py
python tools/qa/run.py
python tools/qa/studio.py
python tools/qa/impact.py
python test_ui.py
PATRY_AI_BACKEND=guided python test_e2e.py
```

For the real generative path set `PATRY_AI_BACKEND=llama` and `PATRY_MODEL_PATH` to your existing Qwen GGUF, then run `python evaluate_drafts.py` and `python test_e2e.py`. Examine every `checks_ok` field. The draft evaluation records failures without failing the process. Set `PATRY_CHROMIUM` to your existing browser executable if needed.

Private reviewer diagnostics, including full before/after logs, are separate from the app. The 129 unit tests, 77 app browser checks, both end-to-end scripts, guided and generative results, official-workbook oracle and reply replays listed here can be reproduced with the supplied app and dependencies.

To record, run `python tools/record.py ../capture` in the generative environment, then `python tools/render.py ../capture ../walkthrough.mp4` with FFmpeg and libass. The script drives the live controls, adds a pointer, asserts the retry occurred, downloads the workbook and reopens it. Rendering adds captions and labels shortened waits. Results and timing can vary.
