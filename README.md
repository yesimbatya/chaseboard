# Chaseboard

A construction project manager can start with a blocked milestone, see who owes the missing documents, and prepare one reviewable reminder per person across projects. The Excel register stays authoritative. Each receipt recorded by the manager updates both the overdue list and the work still blocked. All data in this project is fictional. There is no mail transport.

## Start

Use Python 3.10 or newer. The two commands below are alternatives. Run one in the extracted project folder on macOS or Linux.

| Command | What runs |
|---|---|
| `bash start.sh` | Guided AI. Small text classifiers fit on the supplied synthetic examples. No model service or keys. |
| `bash start.sh --demo` | The recording's generative option. Local Qwen2.5 1.5B Instruct Q4_K_M via llama-cpp-python. First run downloads extra packages and about 1.1 GB of weights. |

On a Mac, the included Start.command also launches guided mode when shell scripts are enabled. The launcher creates a virtual environment and opens [the workspace](http://127.0.0.1:8765). It requires internet on first install. Open that URL manually if needed. Use Ctrl+C to stop. If the model package requires native build tools on your platform, use the guided option or start Ollama and run `bash start.sh --ollama`. Ollama can produce different prose. The browser and model talk only to local processes. To use an existing GGUF, supply its absolute path in `PATRY_MODEL_PATH` with the demo command.

For a manual start, install `requirements.txt` into a Python virtual environment and run `python server.py`. The default writer is guided. To reproduce the generative run manually, install `llama-cpp-python==0.3.38`, set `PATRY_AI_BACKEND=llama` and set `PATRY_MODEL_PATH` to the weights. The source URL and expected digest for the demo model are in `start.sh`.

## Walk through the supplied workbook

1. Choose **Load supplied workbook** or import the original Project 1 Excel file. The included `data/sample.xlsx` is a byte-for-byte copy. The app reads the date and intervals from Settings.
2. Click a project or person in **Overview** to inspect overdue rows. Click the colored reminder label beside a name to review that person directly. The priority order puts actionable escalations first. On the unchanged sample there are 24 overdue items across five projects and 17 people. Four are waiting and one has inconsistent dates. The remaining 19 become 14 groups. Three groups covering four items lack a usable address or escalation route.
3. Open **Draft inbox**. Generate for Daniel Cho and Sofia Marchetti and choose **Compare drafts**. You can also start with **Compare drafts → Prepare comparison** for an automatic pair, which can include different recipients. A first reminder names the item and date. A second asks for a delivery date. For faster review, **Draft ready emails** processes groups with one requester, leaving mixed requesters for a decision.
4. Try adding “The client has signed off on the changes.” Approval stops. Choose **Reset edits**, then **Edit wording** and change Sofia’s sign-off to “Thank you,”. The editor accepts typed proposals. Approval allows only the issued wording and the listed alternatives. **Preview** shows the whole email, including unsaved edits. **Approve draft** reruns the checks. **Mark received** removes OI-007 from the overdue list and changes 24 to 23. An approval records a decision only. It never increases reminder counts.
5. From **Overview**, open **Site plan resubmission**. Four overdue items for Project Alder are spread across three contacts. Click **Review reminder** beside Avery Stone and choose Dana Kessler. Generate one escalation. Use **Preview** to check the CC, two items that block the site plan and two more for other projects. The extra items belong in the email because they are also due from Avery.
6. Select **Paste a reply** and try the fictional example below. Three suggested updates should appear. **Verify file** asks the reviewer to confirm the specific document. The prototype cannot open the file. For this simulation, confirm receipt of OI-002. Look again at the site plan. Three overdue inputs remain. Undo immediately to restore the fourth input and the previous draft.

   > I’ve attached the revised grading plan. The servicing brief is delayed. I’ll send the fee proposal on Friday.

7. Open Omar Haddad. A missing escalation contact blocks drafting. Add a fictional address ending in `.example` and check the routing. **Flagged rows** also supports corrections for missing addresses and selected date problems. Read the scope before applying any change. A contact correction can affect more than one item. Open Tomas Lindqvist in generative mode and inspect **Draft checks** to see whether a model retry was needed. Output can vary across runtimes.
8. Export the register. The new workbook includes the original tabs, corrections and a Chaseboard review sheet with current decisions and session history. Reimporting retains receipts, policy and contact changes, and starts a fresh approval queue. Unapproved browser edits remain local to that page and export requires confirmation if they exist.
9. Open **Reminder settings** in the sidebar on a fresh copy. Set the interval to ten days to preview the changes before applying them. The number overdue stays at 24, waiting rises to eight, eligible items fall to 15 and seven groups are routable. A policy change clears current approvals and stale drafts. Export and check Settings. B3 shows 10. C7 and C8 require 10 or more days. C9 holds items for less than 10 days. Reopen the export and switch back to seven to restore the seven-day rules.

## Review controls

- **Activity** shows the most recent 100 session actions, newest first. The top bar and Activity can undo the latest approval, receipt, skip, restore, contact correction or interval change. An undo also appears in the review history. A new decision replaces the undo, and generating a draft or loading a workbook clears it.
- Press **⌘K** or **Ctrl+K** to find a recipient, project or item. Try OI-004, press Return and choose **Review draft**. The register also filters by stage, outstanding data issues or upcoming deadlines.
- In the inbox use **J** and **K** to move, **G** for a first draft, **R** for a reply, and **?** for help. These shortcuts stay out of text fields. On a phone, **More** opens the sidebar.
- On an escalation, use **Preview** to read the requester, recipient, CC and all source lines together. A draft or preview never sends mail.

## How the decisions work

The workbook determines dates, eligible rows, sender choices, recipient, CC and stage. Open items due before the Settings date are late. A recent reminder holds the item until the full gap has elapsed. The highest eligible stage sets the tone across projects. A missing address, ambiguous identity or absent escalation contact prevents approval. Open the individual row to see its original facts and internal notes.

The contact check holds contradictory name and address combinations. A manager still needs to establish whether the listed contact can see all projects in the draft.

The generative writer receives a minimized item description and its blocker. It writes a contextual opening. The server checks the item, optional purpose and complete sentence against neutral follow-up forms. It also screens numbers, extra requests and dates. On a rejection, the model retries with the item alone. If both attempts fail, no draft is created. Item lines, project names, dates, blockers, subject, stage-specific closing and signatures are assembled from the register and policy. The guided writer instead learns document and dependency categories to select short requests from a fixed vocabulary. Neither mode copies private register notes into outgoing text.

The server keeps the original opening and the wording choices. It reconstructs the full proposed message and checks it again on approval. New prose, including harmless phrases outside the choices, requires a reset or replacement. A structural match cannot establish the truth of the register or the meaning of every sentence. The review sheet records the final text, opening source, fields changed by the manager and original opening.

The reply classifier proposes a meaning only when the current document and wording support it. Treat every result as an unverified claim. Try “The revised grading plan is delayed no longer.” for Avery. Open **Manual review** and read the complete message. **Reviewed · keep open** dismisses the entry without recording a receipt. No approval or workbook change happens on analysis. In the reply flow, receipt requires an explicit operator assertion. The ordinary register still allows a direct manual receipt.

The tab keeps checked messages with deferred parts, including long replies and analysis errors. Over 500 characters or too many updates go to a person. Each distinct text for a recipient stays in one entry, including repeated sentences. Identical rechecks reuse the entry. Reloading, closing the tab or importing another workbook clears the list. It is excluded from Excel. This is a temporary aid for reading, with no inbox or record of separate identical emails.

**Test reply AI** replays 80 fictional messages about a single request for comments. Four suggestions matched the labels, but 56 of 60 actionable updates were missed. A person still needs to read every message, including the suggested ones. Expand the other two views for 40 previously seen grading-plan cases and 80 earlier floor-plan cases. See the [multi-item diagnostic](docs/attribution.md), [measured results](docs/test-report.md), [guided drafting](docs/localwriter.md), [reply evaluation](docs/reply-eval.md) and [specification](docs/specification.md).

## Limitations

This is a single-user prototype for the supplied schema and small synthetic workbooks. All browser tabs share one in-memory session. Export before replacing a workbook, stopping the process or changing policy. Browser edits need approval before export to become saved text. There is no authentication, inbox, attachment viewer, send operation or automated follow-up. Text checks protect exact source lines and screen common risks. A person must still verify context, wording, requester and CC. For unsupported corrections, update the original workbook and reload it. Use only fictional data.

## Tools and components

Built with ChatGPT and Codex, including parallel coding and independent review agents. The author relayed Gemini reviews of a written handoff and interim counts. Its suggestions prompted local verification and changes. Gemini is outside the running application. The Python standard library serves the app, openpyxl handles Excel, and the browser uses original HTML, CSS, JavaScript and SVG. The construction drawings can be rebuilt with Node via `node tools/architecture.cjs`. The bundled Latin Inter variable typeface comes from @fontsource-variable/inter under the SIL Open Font License. Its attribution and terms in `static/Inter-OFL.txt` apply to the typeface only. The guided writer and reply classifier are implemented here in Python with original synthetic training examples. The optional generative route uses Qwen2.5-1.5B-Instruct-GGUF from Qwen via llama.cpp and llama-cpp-python. Ollama is an optional adapter. Prettier formatted the frontend. Playwright, headless Chromium and FFmpeg were used for browser tests and the captioned recording. The recording script adds a visible cursor and drives real controls. The render script adds captions. No model weights, browser binaries or external code bundles are included. The challenge workbook is supplied material for this event.
