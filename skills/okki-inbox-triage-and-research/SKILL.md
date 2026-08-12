---
name: okki-inbox-triage-and-research
description: Use when Codex must process a user-specified OKKI inbox time window in the logged-in browser, classify industrial inquiry mail, deduplicate customers, perform public-background research, create HTML customer reports, write OKKI labels, delete D/E/N mail, or reconcile a resumable audited run.
---

# OKKI Inbox Triage and Research

## Overview

Process OKKI mail through an immutable Stage 0 ID set. Capture once, analyze offline, research valid primary customers, mutate by exact mail ID, and finish only after browser evidence and arithmetic reconciliation agree.

## Required tools and references

- **REQUIRED SUB-SKILL:** Use `chrome:control-chrome` for the authenticated OKKI browser. Do not use an OKKI API, connector, packet capture, cookies, local storage, or backend access.
- **CONDITIONAL SUB-SKILL:** Use `computer-use:computer-use` only when Chrome page-structure reading or browser-controlled interaction is blocked. Keep the operation inside the visible OKKI UI, then return to DOM-based mail-ID and state verification whenever possible.
- **REQUIRED SUB-SKILL:** Use `superpowers:dispatching-parallel-agents` for Stage 2 when at least two independent primary customers require research. Run at most three research agents concurrently.
- Read [references/browser-workflow.md](references/browser-workflow.md) before any OKKI browser action.
- Read [references/business-rules.md](references/business-rules.md) before classification, research, or label planning.
- Read [references/data-contract.md](references/data-contract.md) before creating/resuming a run or declaring completion.

## Inputs

Require:

- Beijing date and half-open time window `Start <= received_at < End`.
- Explicit 24-hour meaning. If either boundary is 1–12 without 上午/下午/凌晨/晚上 or AM/PM, ask before browser mutation.
- A logged-in OKKI browser tab.
- A project directory containing the persistent SQLite registry.

Default to the user-provided interval. Do not substitute “today,” “yesterday,” or a new end time after the run starts.

## Workflow

### Stage 0 — freeze and capture only

1. Enter `邮件 → 收件箱`; do not use Advanced Search.
2. Read the structural list, total/page indicators, date groups, and all row times. Prove the current page is complete by row count and by crossing the requested lower boundary.
3. Select rows with `Start <= received_at < End`, newest first. Take a second index snapshot; freeze only when the two snapshots contain the same unique IDs.
4. Persist `frozen_mail_ids` before opening the first mail. Never add IDs to this run after freezing.
5. If a mail appears after freezing, ignore it for the current run and do not rewrite the frozen set. The next run's normal Stage 0 list scan and registry comparison will pick it up when it is inside that run's requested window.
6. Query the project registry. Skip only `completed` IDs; resume non-terminal IDs from their saved stage.
7. Open the newest frozen mail. Extract exact mail ID, received time, subject, complete body, customer-provided contact fields, and safe attachment metadata.
8. Use the cached Next selector, wait at least 0.5 seconds, verify the next exact ID, and continue until every frozen ID is captured.

Stage 0 performs no classification, deletion, labeling, research, or reporting.

### Stage 1 — offline classification and deduplication

1. Classify every captured mail as `valid`, `D`, `E`, or `N` using the complete body.
2. Apply D/E/N precedence before duplicate grouping. Garbage duplicates remain garbage and will be deleted.
3. For valid mail, require strong shared identity and normalized body similarity strictly greater than 95%.
4. Keep the first valid mail as primary. Mark later copies `duplicate`; research only the primary.
5. A valid duplicate receives only `重复邮件`, is not deleted, and receives no customer grade/country/product labels.

### Stage 2 — research and HTML reports

1. Research every valid primary customer independently; do not rank customers against one another.
2. Use public evidence and preserve source URLs, access date, facts, inferences, risks, and evidence gaps.
3. Grade `AA/A/B/C`; map both AA and A to OKKI label `A类客户`.
4. Generate exactly one HTML report per valid primary with `scripts/build_customer_report.py` and [assets/customer-report-template.html](assets/customer-report-template.html).
5. Pause after Stage 2 and present grade, country, products, reports, and evidence gaps to the user. Do not mutate OKKI until the user continues.

### Stage 3 — valid labels, duplicates, and deletion

1. Re-enter Inbox and open the newest frozen target from the list; never navigate directly by a copied detail URL.
2. Before each mutation, verify the detail mail ID equals the ledger ID.
3. For a valid primary, apply grade, country, and all supported product labels. Country/product may be omitted only when evidence is genuinely absent.
4. Prefer existing custom labels. If a required country/product/duplicate label is missing, create it by name only, ignore color, update the local label catalog, then apply it.
5. For a valid duplicate, apply only `重复邮件`.
6. For D/E/N, record the mail ID and delete the current mail. Deletion advances to the next mail.
7. Treat every Tag, Delete, and Next click as asynchronous: wait at least 0.5 seconds and re-read ID/state.

### Stage 4 — label deleted mail last

1. Enter `已删除邮件` only after all Stage 3 deletions finish.
2. Reopen each deleted target from the list, verify its original mail ID, and apply exactly one of `D类疑似垃圾`, `E类营销邮件`, or `N类通知邮件`.
3. Never label D/E/N before deletion. Never delete after applying the deleted-folder class label.

## Completion gate

Run:

```powershell
python scripts/validate_run.py --run-dir <run-dir>
```

Declare completion only when all checks pass:

```text
processed = valid_primary + duplicate + D + E + N
valid_primary = AA + A + B + C
deleted = D + E + N
frozen IDs = ledger IDs = browser-verified final IDs
reports = valid_primary
pending mutations = pending deleted labels = 0
```

Report the frozen window, processed count, grade counts, duplicate count, D/E/N counts, reports, historical completed skips, and every failed gate. Internal ledger consistency alone is not proof of a complete Stage 0 index.

## Quick reference

| Situation | Required action |
|---|---|
| Ambiguous “1点到3点” | Ask 凌晨 or 下午 before mutation |
| Mail appears after freeze | Ignore it for this run; keep current IDs immutable |
| Same valid body >95% + same identity | Research first; later copies get only `重复邮件` |
| Garbage mail is duplicated | Delete every copy; label D/E/N in Deleted Mail |
| Customer country conflicts with company country | Use customer-provided country |
| Required label missing | Create by name only; update local catalog |
| Country/product unknown | Omit that label; record the evidence gap |
| Selector count is not exactly one | Stop mutation and re-read the DOM |
| DOM/control remains blocked after one refresh | Use Computer Use as a guarded visual fallback |

## Common mistakes

- Treating the visible viewport as the whole list instead of counting all structural rows.
- Reclassifying during Stage 0 and slowing capture.
- Adding a delayed UI arrival to an already frozen run.
- Assuming a website form source or From address is the customer identity.
- Researching every duplicate or deleting a valid duplicate.
- Clicking Tag/Next/Delete again before the page has loaded.
- Using Computer Use as the default path when Chrome DOM control is healthy.
- Labeling D/E/N before deletion.
- Declaring `PASS` because database equations balance while a queue or browser verification is missing.
