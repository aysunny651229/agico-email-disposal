# Data and audit contract

## 1. Storage layout

```text
project/
  data/okki_mail.sqlite
  runs/<run-id>/
    run_manifest.json
    mail_ledger.json
    label_catalog.json
    research/<mail-id>.json
    reports/customer_<mail-id>.pdf
    reports/有效客户背调合并报告_<run-id>.pdf
    reports/supply_chain/customer_<mail-id>_supply-chain.pdf
    reports/supply_chain/有效客户背调合并报告_供应链版_<run-id>.pdf
    merged_report_manifest.json
    supply_chain_merged_report_manifest.json
    final_summary.json
```

Do not store browser credentials, cookies, tokens, or full customer data in general logs. Preserve bodies only in the private run ledger/database.

## 2. Registry

Use `mail_id` as the global primary key. Only `completed` may be skipped. Resume `indexed`, `captured`, `classified`, `researched`, `reported`, or `mutating`; never recapture completed mail because row order changed.

## 3. Run artifacts

`run_manifest.json` contains run ID, timezone, Start inclusive, End exclusive, two index snapshot hashes/ID arrays, immutable `frozen_mail_ids`, historical completed IDs, browser completeness evidence, `research_mode`, `individual_report_paths`, `merged_report_order`, `merged_report_path`, `merged_report_manifest_path`, `supply_chain_individual_report_paths`, `supply_chain_merged_report_path`, and `supply_chain_merged_report_manifest_path`.

`mail_ledger.json` has one row per frozen ID with capture, classification, duplicate, research, PDF report, mutation, folder, labels, and verification states.

Each accepted valid-primary research payload retains the private full email/body evidence and may include `demand_keywords`, `ai_reply_suggestion`, `motivation_message`, and `footer_motivation`. New research payloads must include `customer_questions` as a list of normally 3–4 concise, prioritized questions derived from the actual inquiry. Questions cover only missing decision-critical technical, site, scope, schedule or procurement information; already answered or irrelevant generic questions are excluded. Historical payloads without the field use a deterministic inquiry-type fallback. `company_profile` may additionally provide `registration_area`, `established_at`, `company_nature`, `main_business`, and `employee_scale`. GPT-style Part 2 research may additionally provide `company_positioning` (string or list), `business_scope` (list), `shareholders` (list), `management_team` (list), `industry_relevance` (string), `regional_value` (string or list), `cooperation_recommendation` (string or list), and `next_actions` (list). These optional fields must contain accepted research conclusions or publicly supported facts, not newly invented facts.

The PDF renderer, not the research record, owns message-only display extraction, external-sales email masking, four blank sign-off cells, the two-row demand/action table, star conversion, the sales-message card, Part 2 pagination and concise GPT-style composition. It renders the fixed ten-section sequence `公司基本信息 → 公司定位 → 主要产品及范围 → 行业能力分析 → 股东及管理团队信息 → 区域市场价值分析 → 风险分析 → 合作价值评估分析 → 建议下一步动作 → 公开信息来源`, converts accepted research prose into one-fact-per-line core clauses, removes repeated background/process wording, targets ordinary lines at no more than 56 display-width units, caps visible bullets, and uses sparse `★/✅/⚠/◎` markers. Explicit renderer line breaks may occur only after semantic punctuation such as `、，；：。！？`; fixed-width splitting must never cut a word, phrase or sentence, and an over-target unpunctuated phrase stays intact. It does not render a standalone final judgment. The compact source list follows section nine without a forced page break and is the final numbered/content item. The renderer may omit explanatory clauses from the visible PDF but must not rewrite, delete or weaken the private research record. The PDF source list contains short clickable title, access date and reliability; the full `claim` and URL remain in the private research JSON for audit and regeneration. Historical payloads without the optional Part 2 narrative fields remain valid through deterministic fallbacks from `company_profile`, `research_summary`, `identity_summary`, `identity_points`, `score_breakdown`, `risk_notes`, `follow_up`, and `evidence`.

`label_catalog.json` stores label name/category, existing/created status, platform tag ID when visible, creation run, and verification time.

`merged_report_manifest.json` records ordered source paths, each SHA-256 and page range, merged path/hash, source count, and total pages. The order follows `final_summary.json.recommended_follow_up_order`; tie by frozen capture order. Order never changes grade.

## 4. State machine

```text
indexed → captured → classified → researched → reported → mutating → completed
```

D/E/N and C1 skip research/reporting. A valid duplicate references primary research but gets no customer PDF or primary labels. C1 stays in Inbox, has only `C1类待核验`, and has no customer grade. Mark completed only after final browser state is verified. A normal later run skips completed C1; reopen it only in an explicit review task.

## 5. Completion equations

Let `P` be frozen processed IDs; `V` valid primaries; `R` valid duplicates; `Q` C1 pending-review mail.

```text
P = V + R + Q + D + E + N
V = AA + A + B + C
deleted = D + E + N
C1 retained in Inbox = Q
C1 exact-label verifications = Q
individual PDF reports = V
external-sales PDF email-pattern checks passed = V
external-sales Part 2 new-page checks passed = V
if V > 0: merged source count = V
if V > 0: merged pages = sum(individual pages)
supply-chain individual PDF reports = V
supply-chain individual privacy checks passed = V
if V > 0: supply-chain merged source count = V
if V > 0: supply-chain merged pages = sum(supply-chain individual pages)
verified mutation IDs = frozen IDs
pending mutation queue = 0
pending trash-label queue = 0
```

If `V = 0`, require both audience merged paths to be `null` and no merged PDF. The validator fails closed. Do not mark registry rows completed before browser evidence and both report gates exist.

## 6. Post-freeze arrivals

Newly visible mail never changes the current denominator. Ignore it; the next run's full Stage 0 scan and registry comparison will process it if it belongs to that run's window.
