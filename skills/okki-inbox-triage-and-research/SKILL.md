---
name: okki-inbox-triage-and-research
description: Use when Codex must process or resume a user-specified OKKI inbox time window in the logged-in Chrome browser, including industrial-inquiry classification, duplicate handling, public customer research, PDF reports, OKKI label writeback, D/E/N deletion, and audited reconciliation.
---

# OKKI Inbox Triage and Research

## Overview

Process OKKI mail through an immutable Stage 0 ID set. Capture once, analyze offline, research every valid primary at full depth, write browser mutations by exact mail ID, create individual and merged PDFs, and finish only after browser evidence and arithmetic reconciliation agree.

## Required tools and references

- **REQUIRED SUB-SKILL:** Use `chrome:control-chrome` for the authenticated OKKI browser. Do not use an OKKI API, connector, packet capture, cookies, local storage, backend access, or desktop visual control during a normal run.
- **REQUIRED SUB-SKILL:** Use `superpowers:dispatching-parallel-agents` in Stage 2 when at least two primary customers require research. Run at most three research subagents concurrently.
- **REQUIRED SUB-SKILL:** Use `pdf:pdf` for report creation and rendered-page verification.
- Read [references/browser-workflow.md](references/browser-workflow.md) before OKKI browser action.
- Read [references/business-rules.md](references/business-rules.md) before classification, research, or reporting.
- Read [references/data-contract.md](references/data-contract.md) before creating/resuming a run or declaring completion.

## Inputs

Require:

- Beijing date and half-open interval `Start <= received_at < End`.
- Explicit 24-hour meaning. If either boundary is 1–12 without 上午/下午/凌晨/晚上 or AM/PM, ask before starting.
- A logged-in OKKI Chrome tab.
- A project directory containing the persistent SQLite registry.

Freeze the user-provided interval. Do not replace “today,” “yesterday,” or End after the run starts.

## Continuous-execution contract

After inputs are clear, execute Stage 0 through Stage 4, PDF generation, PDF merging, validation, and final reconciliation continuously. 不中途暂停，不在 Stage 2 展示结果后等待“继续”，也不设置人工检查点。Only a real blocker or a platform-mandated action-time confirmation may interrupt; once cleared, resume from the ledger and continue to the final gate without restarting the window.

Normal runs must not invoke desktop visual control. Reserve that tool for a separately requested manual inspection or Skill-optimization session.

## Workflow

### Stage 0 — freeze and capture only

1. Enter `邮件 → 收件箱`; do not use Advanced Search.
2. Read the structural list, total/page indicators, date groups, and all row times. Prove completeness by row count and by crossing the requested lower boundary.
3. Select rows with `Start <= received_at < End`, newest first. Freeze only after two settled index snapshots contain the same unique IDs.
4. Persist `frozen_mail_ids`; never add IDs after freezing. Ignore later arrivals until a future run.
5. Query the registry. Skip only `completed` IDs; resume every non-terminal ID from its saved stage.
6. Open the newest frozen mail. Extract exact mail ID, time, subject, complete body, customer-provided contact fields, and safe attachment metadata.
7. Reuse the cached Next selector, wait at least 0.5 seconds, verify the next ID, and continue until every frozen ID is captured.

Stage 0 performs no classification, deletion, labeling, research, or reporting.

### Stage 1 — offline classification and deduplication

1. Classify every captured mail as `valid`, `C1`, `D`, `E`, or `N` from the complete body. C1 是介于垃圾邮件和非垃圾邮件之间的待核验邮件：只有在证据不足以安全判定为有效或 D/E/N 时使用；不得把明确类别降为 C1。
2. Apply D/E/N precedence before duplicate grouping; garbage duplicates remain garbage.
3. For valid mail, require strong shared identity and normalized body similarity strictly greater than 95%.
4. Keep the first valid mail as primary. Mark later copies `duplicate`; research only the primary.
5. A valid duplicate receives only `重复邮件`, is not deleted, and receives no grade/country/product label.
6. C1 is not a valid-customer grade: keep it in Inbox, do not research or report it, and apply only `C1类待核验`. Mark it completed after browser verification so ordinary later runs do not repeat it; revisit only in an explicit review task.

### Stage 2 — parallel deep research and PDF reports

1. Build one independent research job per valid primary; never rank one customer by another customer's quality.
2. Dispatch research in 波次, with at most three subagents per wave. Give each subagent only its assigned customer evidence and the complete research contract.
3. Keep per-customer depth invariant: parallelism only reduces elapsed time and must not reduce sources, cross-checking, risk searches, scoring detail, citations, or unanswered-question coverage.
4. Require every subagent to return constrained JSON keyed by `mail_id`; subagents do not create final PDFs and do not mutate OKKI. The JSON must include `customer_questions`: normally 3–4 concise, prioritized questions written from professional equipment-technical, project-execution and procurement-advancement perspectives. Questions must match the inquiry type, cover only decision-critical gaps not already answered by the customer, and avoid generic padding.
5. Apply the same main-agent quality gate to every result. Reject and deepen any result with weak identity binding, unsupported conclusions, missing access dates, unseparated fact/inference, insufficient risk checks, or incomplete email translation.
6. Grade only valid customers under the strict order in `references/business-rules.md`: first apply the unconditional valid cement-plant/lime-plant `AA` override, then use the separate core/non-core hard gates, and assign every remaining valid customer `C`. C1 不进入 AA/A/B/C 客户价值分级. Preserve the valid-customer grade exactly in OKKI: `AA → AA类客户`, `A → A类客户`, `B → B类客户`, `C → C类客户`.
7. Generate one external-sales PDF per valid primary with `scripts/build_customer_report_pdf.py`. Keep the full customer email only in the private ledger/research JSON; hide every email address and remove the email field from the external-sales PDF. Preserve the approved top card geometry and use two aligned handwriting rows with four blank cells: `业务员签字`、`财务审核`、`审批结果`、`领导签字`. Do not render a Part 1 banner. In the original/translation table, display only the message content after `Message/留言`; omit name, email, country, source-page and other form metadata. Follow it with exactly two compact rows: `需求分析与要点速览` and `跟进与回复建议`. Keep the overview keyword-led and brief, and keep reply guidance direct and short. Inside the second row, render the heading `需询问客户的问题` followed by the 3–4 professional questions from `customer_questions`; do not create a third action-table row. Historical payloads without this field use the renderer's inquiry-type fallback. Then render the grade plus star-score dashboard and a refined `销售寄语` card with a narrow orange left accent, pale gray-blue fill, thin border and left-aligned larger text. Put one brief motivation sentence in every footer. Insert an explicit page break, then build Part 2 as a scan-friendly GPT-style brief headed `公司名称 公司背景调查（国家）`. Use the fixed ten-section sequence `公司基本信息 → 公司定位 → 主要产品及范围 → 行业能力分析 → 股东及管理团队信息 → 区域市场价值分析 → 风险分析 → 合作价值评估分析 → 建议下一步动作 → 公开信息来源`. Use bold large headings, 1–3-line blocks, at most 3–6 bullets per section, strong emphasis on decision words, and only small two-column tables where they improve scanning. The Part 2 text unit is one fact, judgment, or action per line. First remove repeated background and process wording, then retain only the core decision facts. Target ordinary visible lines at no more than 56 display-width units (about 28 Chinese characters). Explicit line breaks may occur only after punctuation such as `、，；：。！？`; never hard-cut a word, phrase or sentence at a fixed character width. If one unpunctuated phrase exceeds the target, preserve it intact. Use frequent semantic line breaks and generous white space. Present the core fact without a mechanical truncation ellipsis; supporting detail remains in the research JSON. Use the restrained markers `★` for fit/ratings, `✅` for verified facts, `⚠` for risks and `◎` for actions; do not decorate ordinary bullets. Section eight contains the compact star-rating table. Do not render a standalone final judgment. Section ten follows section nine without a forced page break and is the final numbered/content item; natural table pagination is allowed. Keep detailed source claims in research JSON instead of repeating them in the PDF. Do not render the legacy Part 2 audit banner, dense score-basis table, label section, evidence matrix, source cards, risk cards, or repeated score-basis prose. Use only accepted research fields and cited evidence; missing optional narrative fields use deterministic historical-payload fallbacks and never justify invented company products, staff, revenue, customers or projects. Derive a fully redacted purchasing/supply-chain payload with `scripts/redact_customer_report.py`, render the matching supply-chain PDF through the same two-part layout code, and run its fast text-layer/metadata privacy check. Research each customer only once. Do not create or retain HTML as a report deliverable.
8. Order accepted customer PDFs by recommended follow-up order, with frozen capture order as the tie-breaker. This order never changes the customer's grade or OKKI label.
9. Concatenate each audience's PDFs independently with `scripts/merge_customer_reports.py`; keep both individual sets and both merged PDFs. Use identical order. With one primary, still create one-source merged PDFs. With zero primaries, record both merged paths as `null` and do not create blank PDFs.

If the subagent facility is temporarily unavailable, complete the same jobs sequentially in the main agent, preserve the full quality contract, and disclose `research_mode=serial_fallback`; never skip or shorten research.

### Stage 3 — valid labels, duplicates, and deletion

1. Re-enter Inbox and open the newest frozen target from the list; never navigate by a copied detail URL.
2. Before each mutation, verify the detail mail ID equals the ledger ID.
3. For a valid primary, apply grade, country, and all supported product labels. Omit country/product only when evidence is absent.
4. Prefer existing labels. For an existing required label, first confirm it is not already applied, then click it exactly once. If a required country/product/duplicate label is missing, create it by name only and ignore color. 新建成功即自动应用到当前邮件；等待至少 0.5 秒，新建后核验当前邮件 ID 和标签可见，再更新本地目录。不得再次点击同名标签，因为重复点击会取消标签。
5. For a valid duplicate, apply only `重复邮件`.
6. For C1, apply only `C1类待核验`; do not delete and do not add grade/country/product labels.
7. For D/E/N, record the ID and delete the current mail. Deletion advances to the next mail.
8. Treat every Tag, Delete, and Next click as asynchronous: wait at least 0.5 seconds and re-read ID/state.

### Stage 4 — label deleted mail last

1. Enter `已删除邮件` only after Stage 3 deletions finish.
2. Reopen each deleted target from the list, verify its original ID, and apply exactly one of `D类疑似垃圾`, `E类营销邮件`, or `N类通知邮件`.
3. Never label D/E/N before deletion. Never delete after applying the deleted-folder class label.

## Completion gate

Run:

```powershell
python scripts/validate_run.py --run-dir <run-dir>
```

Declare completion only when:

```text
processed = valid_primary + duplicate + C1 + D + E + N
valid_primary = AA + A + B + C
deleted = D + E + N
frozen IDs = ledger IDs = browser-verified final IDs
individual PDF reports = valid_primary
merged PDF source count = valid_primary (when valid_primary > 0)
merged PDF pages = sum(individual PDF pages)
supply-chain individual PDF reports = valid_primary
supply-chain privacy checks passed = valid_primary
supply-chain merged PDF source count = valid_primary (when valid_primary > 0)
supply-chain merged PDF pages = sum(supply-chain individual PDF pages)
pending mutations = pending deleted labels = 0
```

Report the frozen window, processed count, AA/A/B/C counts, duplicate count, C1 count, D/E/N counts, both audiences' individual/merged PDF paths, historical skips, research mode, and every failed gate. Internal ledger consistency alone is not proof of a complete list or browser writeback.

## Quick reference

| Situation | Required action |
|---|---|
| Ambiguous “1点到3点” | Ask 凌晨 or 下午 before starting |
| Mail appears after freeze | Ignore it for this run |
| Same valid body >95% + same identity | Research first; later copies get only `重复邮件` |
| Garbage mail is duplicated | Delete every copy; label D/E/N in Deleted Mail |
| Customer country conflicts with company country | Use customer-provided country |
| Customer grade | Apply the exact one-to-one label: AA/A/B/C → AA类/A类/B类/C类客户 |
| Valid cement/lime plant customer | Grade AA immediately; do not add website, scale, or completeness conditions |
| Valid customer misses every AA/A/B hard gate | Grade C |
| Between garbage and non-garbage; evidence is insufficient | Keep in Inbox; apply only `C1类待核验`; no research/report/customer grade |
| Required label missing | Create by name only; creation auto-applies it; verify ID/visibility and never click it again |
| Two or more research jobs | Run up to three subagents per wave with identical depth |
| Research result misses a quality gate | Deepen/re-run that customer; do not dilute the report |
| External-sales PDF contains a customer email | Remove the email field and replace every visible address with `[邮箱已隐藏]` before rendering |
| Report reaches background research | Insert a page break; Part 2 must start on a new page |
| Selector count is not exactly one | Re-read DOM; do not guess or use desktop control |
| Browser control remains blocked | Save the ledger and report the real blocker |

## Common mistakes

- Treating the viewport as the whole list.
- Classifying during Stage 0 or adding a delayed mail after freeze.
- Researching duplicates or deleting a valid duplicate.
- Merging `AA` and `A` into the same `A类客户` label.
- Treating parallel output as exempt from per-customer evidence standards.
- Allowing a subagent to author the final PDF or touch OKKI.
- Pausing after research instead of completing the requested run.
- Producing HTML instead of individual and merged PDFs.
- Clicking Tag/Next/Delete before the prior state settles.
- Clicking a newly created label a second time and thereby removing it from the current mail.
- Labeling D/E/N before deletion.
- Declaring PASS while a browser, report, merge, or arithmetic gate is missing.
