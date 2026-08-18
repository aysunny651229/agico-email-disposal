# Business rules

## Contents

1. Initial classification
2. Duplicate policy
3. Customer grading
4. Country and product labels
5. Research quality contract
6. PDF reports

## 1. Initial classification

- `valid`: plausible real customer with industrial product, equipment, spare-parts, production-line, retrofit, engineering, quotation, catalog, or procurement need.
- `D`: suspicious spam, phishing, fraud, automated form spam, or mail without a genuine business need.
- `E`: marketing, SEO, web development, supplier promotion, advertising, or generalized sales outreach without a purchase need.
- `N`: system notices, platform alerts, newsletters, spam summaries, and automated notifications.

Read the full body. Subject/snippet is insufficient. The website form source and From address of a site notification belong to the company system, not the customer.

## 2. Duplicate policy

- Apply D/E/N before duplicate detection.
- Require strong identity plus normalized body similarity strictly greater than 95%.
- Strong identity is customer email, explicit phone, or customer-name-plus-company; never use the company website form sender.
- Research the first valid primary only. Apply only `重复邮件` to later valid copies and do not delete them.
- Delete all D/E/N copies even when mutually identical.

## 3. Customer grading

Grade every valid primary independently. Apply the following rules literally as an initial sales-screening grade; do not invent stricter conditions or optimize the leadership thresholds.

### Decision order

1. Complete initial classification first. 只有有效客户进入 AA/A/B/C 分级; C1/D/E/N never enter customer grading. C1 是介于垃圾邮件和非垃圾邮件之间的待核验邮件；仅在无法安全确认有效或 D/E/N 时使用。C1 保留在收件箱，只打 `C1类待核验`，不背调、不出报告、不添加客户等级/国家/产品标签。
2. Apply the cement/lime override: 真实水泥厂或石灰厂相关的有效客户直接评为 `AA`，无其他条件，即使邮件内容不完整. Do not require a website, employee count, revenue, complete parameters, or the ordinary A hard gate.
3. For every other valid customer, identify the applicable core or non-core business scope before applying that scope's thresholds. Do not mix thresholds between scopes.
4. Within the applicable scope, test the highest eligible grade first and move downward.
5. 其余未满足 AA/A/B 标准的有效客户统一评为 `C`. C1 不进入 AA/A/B/C 客户价值分级.

### Ordinary AA outside the cement/lime override

Require all core-business A hard gates first. Then require public evidence that the customer is a manufacturing terminal owner or actual operator in cement, concrete, aggregates, steel, or the calcium/magnesium chain. The mail must explicitly request equipment, spare parts, a production line, retrofit, or an engineering project. Engineering companies, intermediaries, traders, agents, service providers, and generalized cooperation requests cannot be AA.

### Core-business scope

Core business covers 水泥、混凝土、骨料、钢铁、钙镁产业链, including GCC、PCC、CCM、DBM and comparable real industrial manufacturing operations.

#### Core-business A

Require all of the following:

- a legitimate official website;
- public research confirming a real company;
- 员工人数不少于 50 人，或年销售收入不少于 2,000 万美元;
- a real industrial manufacturing business within the core scope;
- an explicit mail request for equipment, spare parts, a production line, retrofit, or an engineering project.

工程公司、中间商、贸易商、代理、服务商或泛泛合作需求不得评为核心主业 A/B. A core customer that meets A but lacks the additional public terminal-owner/operator evidence required for ordinary AA remains A.

#### Core-business B

Require all of the following:

- public research confirming a real company;
- 员工人数不少于 10 人，或年销售收入为 500 万至 2,000 万美元;
- a real industrial manufacturing business within the core scope;
- an explicit mail request for equipment, spare parts, a production line, retrofit, or an engineering project.

Do not require an official website for core B. Apply the written employee/revenue alternatives and revenue interval literally. The same core-role and generalized-cooperation exclusion applies.

### Non-core-business scope

非核心主业 A 范围 covers biomass or coal carbonization, activation, regeneration, gasification, solid-waste treatment, combined heat and power, externally heated kilns, 石膏板、加气砖（AAC）.

非核心主业 B 范围 covers biomass or coal carbonization, activation, regeneration, gasification, solid-waste treatment, combined heat and power, and externally heated kilns. Gypsum board and AAC appear only in the written non-core A scope; do not add them to B.

#### Non-core-business A

Require all of the following:

- a legitimate official website;
- public research confirming a real company;
- 员工人数不少于 30 人，或年销售收入不少于 1,000 万美元;
- business within the non-core A scope;
- an explicit mail request for equipment, spare parts, a production line, retrofit, or an engineering project.

#### Non-core-business B

Require all of the following:

- public research confirming a real company;
- 员工人数不少于 10 人，或年销售收入不少于 300 万美元;
- business within the non-core B scope;
- an explicit mail request for equipment, spare parts, a production line, retrofit, or an engineering project.

Do not require an official website for non-core B. 制造商、工程公司、中间商、贸易商、代理或服务商均可参与非核心主业 A/B 评级. 泛泛合作需求不得评为非核心主业 A 或 B.

### Grade use and labels

The AA/A/B/C result is an initial grade for salesperson follow-up, not an irrevocable final judgment. 100 分综合权重不决定 AA/A/B/C 等级; if retained, it may affect recommended follow-up order only and cannot override the hard rules above.

OKKI mapping is strictly one-to-one: `AA → AA类客户`, `A → A类客户`, `B → B类客户`, `C → C类客户`. Never downgrade or merge an AA grade into the A label.

## 4. Country and product labels

- Customer-provided country/project location overrides researched registration country when they conflict.
- Apply every clearly requested product; multiple product labels are allowed.
- Prefer existing labels. If missing, create by name only and ignore color. Creation from an open mail automatically applies the new label to that mail; verify it after at least 0.5 seconds, update the local catalog, and never click the same label again because the second click removes it.
- Omit unsupported country/product and record the evidence gap. Never infer product from the company website hosting the form.

## 5. Research quality contract

Create one isolated job per valid primary. When two or more jobs exist, run them in parallel waves of 最多 3 个 research subagents. Parallelism changes elapsed time only; it不得降低单个客户的调研深度和质量.

每个客户都必须达到相同的最低研究深度：

- bind the sender/contact to the legal or operating entity, with mismatch analysis;
- verify website, registration, real operations, terminal-owner/operator or intermediary role;
- extract explicit demand, products, project location, scale, procurement stage, urgency, and missing parameters;
- check sanctions, litigation, fraud/identity, payment, and other publicly verifiable risks proportionate to the case;
- prefer official/primary sources and independently corroborate consequential claims when possible;
- attach URL, source title, supported claim, access date, and reliability for every evidence item;
- separate fact, inference, risk, and unknown; never fill gaps with invented data;
- retain complete original mail and complete Chinese translation;
- produce concise demand keywords and a direct AI reply strategy tied to the actual demand; merge only the highest-value clarification questions into that short reply block;
- produce one short positive motivation sentence for the salesperson/team and one shorter footer motivation sentence; keep both evidence-aware and never promise a sale or invent customer intent;
- collect public evidence for official website, company reality, employee count, annual revenue, industry scope, customer role, terminal-owner/operator status, and explicit demand; apply the hard AA/A/B/C decision order above;
- produce practical follow-up questions tied to the actual evidence gaps.

Each subagent returns constrained JSON keyed by `mail_id`. It may not mutate OKKI or compose the final PDF. The main agent applies a per-customer质量门: verify exact mail-ID binding, source sufficiency, identity reasoning, contradiction handling, risk coverage, grade consistency, complete translation, and citation fields. Reject, deepen, or rerun any failed result; do not average quality across customers or accept a shallow report because other agents are still running.

## 6. PDF reports

Generate two deterministic A4 PDFs per valid primary from one accepted research JSON: an external-sales version and a purchasing/supply-chain version. Concatenate each audience independently without deleting or overwriting individual files. Both audiences use identical conclusions, two-part structure and merge order.

Use the approved “建机新客户跟进卡” baseline:

- red AA/A/B/C badge; title `国家-公司-项目`;
- purpose/report number, exact mail ID/received time, and customer basics;
- deep-blue section bars, light-blue field cells, thin borders;
- top card: preserve the approved fields and geometry, then use two aligned rows containing four blank handwriting cells: `业务员签字`、`财务审核`、`审批结果`、`领导签字`; never print placeholder values in those cells;
- Part 1 email table: omit a separate Part banner and place the original/translation table directly below the top card. Each language cell displays only the content after `Message/留言`; omit name, email, phone, country, source-page and other form metadata from the displayed table while retaining the complete private source record;
- Part 1 action table: render exactly two bordered rows, `需求分析与要点速览` and `跟进与回复建议`. The first combines a short demand summary with no more than five keywords. The second uses direct, concise action/reply guidance and contains `需询问客户的问题` with normally 3–4 inquiry-specific professional questions; do not add a third bordered row;
- Part 1 motivation: after the grade/total/star dashboard, render a refined `销售寄语` card with a narrow orange left accent, pale gray-blue fill, thin border and left-aligned larger positive sentence;
- Part 1 scoring: convert each existing `score_breakdown` ratio to 1–5 stars; retain grade and total score, but move the long research conclusion, hard-gate prose and detailed scoring basis out of Part 1;
- Part 2: start on a new page with `公司名称 公司背景调查（国家）` and use the fixed ten-section sequence `公司基本信息 → 公司定位 → 主要产品及范围 → 行业能力分析 → 股东及管理团队信息 → 区域市场价值分析 → 风险分析 → 合作价值评估分析 → 建议下一步动作 → 公开信息来源`. Use bold large headings, short information lines, no more than 3–6 bullets per section, strong emphasis on key roles/risks/actions, and only small two-column tables. One visible line carries one fact, judgment or action. Ordinary lines target no more than 56 display-width units (about 28 Chinese characters); split at punctuation, retain the complete core clause, add line breaks and white space, and leave supporting detail in research JSON rather than adding a truncation ellipsis. Use `★` for fit/ratings, `✅` for verified facts, `⚠` for risks and `◎` for actions; markers remain sparse. Section eight contains the compact star-rating table. Do not render a standalone final judgment. Section ten follows section nine without a forced page break and remains the final numbered/content item; natural table pagination is allowed. Detailed source claims remain in research JSON;
- Part 2 evidence boundary: use only accepted research JSON and cited public evidence. Never convert the inquiry product into a claimed company product or invent staff, turnover, customers, shareholders, factories or projects to imitate an example report. Optional narrative fields improve specificity; historical payloads use deterministic fallbacks;
- footer: show one short positive sentence on every page, above the internal-use marker and page number;
- A4 portrait, dense readable Chinese typography, page numbers, clickable public sources.

The external-sales PDF must not display a customer email address anywhere. Preserve the original address only in the private ledger/research JSON. Remove the company-info email label/value row and replace every email pattern in all visible PDF text and metadata with `[邮箱已隐藏]`. Historical research JSON may omit `demand_keywords`, `ai_reply_suggestion`, `motivation_message`, or `footer_motivation`; the deterministic renderer supplies safe product/demand-based and grade-based fallbacks without changing the stored research result.

Keep content JSON separate from deterministic layout. Research agents supply evidence JSON; code owns PDF composition, escaping, pagination, metadata, merge order, hashing, and validation. Do not create HTML report deliverables.

The supply-chain version is fully redacted and displays report purpose as `供应链版`. Replace the company/customer identity with the initials of at most the first three name words. Remove every other personal or sensitive field as a complete label/value item; do not render `已脱敏`, `--`, empty cells, or placeholder rows. Remove emails, phones, identity URLs/domains, complete address, registration/tax identifiers and their appearances in free text and metadata. Reflow the remaining fields into compact tables: the follow-up card keeps project/date and customer-code/country rows; company information keeps customer-code/country and legal-form/industry rows. Its evidence matrix retains claim, neutral source type, access date and reliability but omits identifying titles, URLs and hyperlinks. Validate each individual supply-chain PDF by its text layer and metadata only; do not add OCR or routine visual review. Merge only individually passed supply-chain PDFs, then validate source count, order, pages and hashes without rescanning the merged content.
