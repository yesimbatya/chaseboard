# Specification — Outstanding Items Chaser

A construction project manager loads Patry’s sample workbook, sees exactly which tasks are late and eligible for reminders, reviews one contextual AI-written email per recipient, approves or skips it, and marks a delivered item received. The app never sends an email.

| Requirement | Given / When | Observable outcome |
|---|---|---|
| R1 Import | Official 42-row Excel is loaded | 42 rows counted; as-of date comes from Settings (Dec 29, 2026); missing/malformed rows remain visible with reasons |
| R2 Overdue | Open item due before as-of date | Visible in project and person queues; due today, received and cancelled are not overdue; invalid chronology flagged and excluded from draft |
| R3 Stages | 0 prior reminders; 1 with enough interval; 2+ with enough interval; insufficient interval | Friendly / firm / escalation / wait respectively, exactly 7 days qualifies by workbook settings; no date or invalid identity held |
| R4 Consolidate | Same recipient across projects and stages | One email, highest eligible stage, exact item titles/dates/IDs; no waiting or invalid records; missing escalation prevents approval (no invented CC); mixed requesters require explicit choice |
| R5 AI | Generate for an eligible group | Guided classifiers select phrases or local Qwen writes an opening. The server screens the wording, retries once on rejection and stops on repeated failure. Code renders register lines directly. A manager checks meaning. |
| R6 Review | Manager edits, approves or skips | Verify the current server-held draft and requester. Require exact reconstruction from issued wording and permitted alternatives, including a stage-appropriate request. Block free prose, even harmless text outside the choices. Track manager changes. No email or count increment. |
| R7 Receive | Mark an open item received | Status/date stored in current session, item removed from overdue and relevant group; stale draft/approval invalidated; updated Excel export |
| R8 Demonstrate hard case | Avery mixed stage/mixed sender; Omar/Wesley missing escalation; invalid date; 7-day boundary | Correct stage and exception reasons; explicit selection or hold. |
| R9 Change policy | Manager changes days between reminders | Recalculate the queue and clear stale approvals. Export active numbers and matching written rules in recognized Settings columns. Round-trip 7 to 10 to 7. |
| R10 Security | Local synthetic workbook, model and UI | No network send, no external action, fake data only by design; no account info in repo. |
| R11 Preview | Prepare two stages, verify long drafts and edit text | The pair generates just the missing drafts, the preview mirrors the current edit, and checks re-run before approval. |
| R12 Undo | A manager records a decision in error | Undo restores the affected state and records the reversal. A second tab with stale data has to refresh. |
| R13 Project dependencies | Several open rows share a project and a Blocking value | The list names all affected owners and items. Each email retains the eligible items across projects. Receipt removes only the verified item. |
| R14 Correct a flag | Manager supplies a contact or date correction | Show affected rows and hold contradictory name and address combinations. Rebuild groups, invalidate affected drafts, export and allow undo. A correction is a manager assertion. |
| R15 Review a reply | Manager pastes a fictional reply | Match each quote to an open item and suggest a meaning or defer. Keep complete deferred messages in a temporary tab list. Retain the original on analysis failure. More than 500 characters or four updates requires manual review. Preserve repeated source occurrences. Dismissing a message changes no row. Flag delivery as a sender claim. Require manual confirmation before recording a receipt through this flow. Analysis itself changes no row. |
| R16 Verify a draft | Writer confuses a dependency with an item or invents a status | Screen for neutral wording tied to the source. Show rejected text when a retry succeeds. Keep the dependency in the item line. Report check scope and opening source to the reviewer. |

## Reversible design decisions
- `24` late by literal due/status rule includes one invalid date-order row. `19` stage eligible includes Felix's unusable email and two groups with missing escalation; show these separately from `11` ready groups. One person may have more than one requester; the selector starts empty for mixed requesters; reviewer explicitly selects one.
- Working list is local, in-memory session; export updated workbook to retain edits. No account, inbox, database, cloud service or real reminders.
- Model text must not decide eligibility, recipients, CC, item IDs, due dates or approval. Use deterministic evidence and human review; semantic validation is imperfect, not proof of universal factuality.
- Test local model via llama.cpp, with local Ollama compatible setup for Mac. No charges or hosted API calls. The guided mode uses learned classifications and a fixed set of phrases.
