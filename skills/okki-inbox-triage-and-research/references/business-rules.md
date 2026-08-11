# Business rules

## Contents

1. Initial classification
2. Duplicate policy
3. Customer grading
4. Country and product labels
5. Research evidence
6. Reports

## 1. Initial classification

- `valid`: a plausible real customer with an industrial product, equipment, spare-parts, production-line, retrofit, engineering, quotation, catalog, or procurement need.
- `D`: suspicious spam, phishing, fraud, automated form spam, or mail without a genuine business need.
- `E`: marketing, SEO, web development, supplier promotion, advertising, or generalized sales outreach without a purchase need.
- `N`: system notices, platform alerts, newsletters, spam summaries, and automated notifications.

Read the full body. A subject or snippet is insufficient. The website form source and the From address of a site notification belong to the company system, not the customer.

Stage 1 classification may be revised before mutation when research establishes stronger evidence. A generic price sentence with strong cross-site automated-spam evidence belongs in D, not C.

## 2. Duplicate policy

- Apply duplicate detection after D/E/N classification.
- Require both a strong identity match and normalized body similarity strictly greater than 95%.
- Strong identity is customer email, explicit phone, or customer-name-plus-company; do not use the company website form sender.
- Research the first valid primary only.
- Apply normal labels to the primary.
- Apply only `重复邮件` to later valid copies; do not delete them.
- Delete all D/E/N copies even when mutually identical.

## 3. Customer grading

Grade each primary independently.

### AA

Require public evidence that the buyer is a manufacturing terminal owner or actual operator, including cement, concrete, aggregates, steel, calcium/magnesium chains, or another real industrial manufacturer. The email must explicitly request equipment, spare parts, a production line, retrofit, or engineering project. Engineering firms, intermediaries, traders, agents, service firms, and generalized cooperation cannot be AA.

### A

Use for a strong, verified customer that passes the same real-demand principle but is less exceptional than AA. Prefer terminal owners/operators with credible scale, clear demand, and strong follow-up value. Map A to `A类客户`.

### B

Score independently out of 100:

- demand authenticity 25;
- project value 20;
- business fit 20;
- procurement stage and urgency 15;
- parameter completeness 10;
- background credibility and risk 10.

Use B for credible, followable industrial demand below A. “Priority” changes only report follow-up order, never the B label.

### C

Use for a real but weaker opportunity below B. Product, project, identity, authority, or follow-up evidence may be incomplete. Do not use C to protect mail that public evidence shows is automated spam.

OKKI grade mapping: `AA → A类客户`, `A → A类客户`, `B → B类客户`, `C → C类客户`.

## 4. Country and product labels

- Use customer-provided country/project location before researched company-registration country when they conflict.
- Apply every clearly requested product label; multiple products are allowed.
- Prefer existing labels.
- If a required label is absent, create it by name only and ignore color.
- Update the local label catalog after creating and verifying it.
- If country or product is not supported by evidence, omit it and record why. Never infer product from the company website that hosted the form.

## 5. Research evidence

For every valid primary, record:

- legal/company identity and matching rationale;
- website and operating evidence;
- terminal-owner/operator versus engineering/intermediary status;
- country evidence and customer-provided location;
- explicit demand and products;
- project scale, procurement stage, urgency, and missing parameters;
- sanctions, litigation, fraud, payment, and identity risks when publicly verifiable;
- facts versus inferences;
- source URL and access date for each public fact.

Do not invent industrial parameters, company scale, project status, or legal conclusions.

## 6. Reports

Generate one UTF-8 HTML report per valid primary. Include:

- mail ID and original received time;
- customer/company identity;
- grade and score rationale;
- country and requested products;
- complete business-relevant email text;
- research summary, evidence links, facts/inferences, risks, and gaps;
- recommended follow-up and clarification questions.

Use the bundled report template. Keep report data separate from layout so later template revisions do not change classification or ledger logic.
