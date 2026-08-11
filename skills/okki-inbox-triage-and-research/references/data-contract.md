# Data and audit contract

## Contents

1. Storage layout
2. Registry
3. Run artifacts
4. State machine
5. Completion equations
6. Post-freeze arrivals

## 1. Storage layout

```text
project/
  data/okki_mail.sqlite
  runs/<run-id>/
    run_manifest.json
    mail_ledger.json
    label_catalog.json
    reports/*.html
    final_summary.json
```

Do not store browser credentials, cookies, tokens, or full customer data in logs. Preserve email bodies only in the private run ledger/database.

## 2. Registry

Use `mail_id` as the global primary key. Recommended fields:

```sql
CREATE TABLE mail_processing_registry(
  mail_id TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  first_run_id TEXT NOT NULL,
  completed_run_id TEXT,
  first_seen_at TEXT NOT NULL,
  completed_at TEXT,
  updated_at TEXT NOT NULL
);
```

Only `completed` may be skipped. Resume `indexed`, `captured`, `classified`, `researched`, or `mutating`; never recapture completed mail merely because row order changed.

## 3. Run artifacts

`run_manifest.json` must contain:

- run ID, timezone, start inclusive, end exclusive;
- two index snapshot hashes or ID arrays;
- immutable `frozen_mail_ids`;
- historical completed IDs skipped;
- browser list completeness evidence.

`mail_ledger.json` contains one row per frozen ID with capture, classification, duplicate, research, report, mutation, folder, label, and verification states.

`label_catalog.json` stores label name, category, existing/created status, platform tag ID when visible, creation run, and verification time.

## 4. State machine

```text
indexed → captured → classified → researched → mutating → completed
```

D/E/N can skip research. A valid duplicate inherits the primary research reference but not the primary labels. Advance a mail to `completed` only after its final browser state is verified.

## 5. Completion equations

Let:

- `P` = frozen processed IDs;
- `V` = valid primary mail;
- `R` = valid duplicate mail;
- `D/E/N` = deleted classes;
- `AA/A/B/C` = primary grade counts.

Require:

```text
P = V + R + D + E + N
V = AA + A + B + C
deleted = D + E + N
reports = V
verified mutation IDs = frozen IDs
pending mutation queue = 0
pending trash-label queue = 0
```

The validator must fail closed. Do not mark global registry rows completed before all browser evidence exists.

## 6. Post-freeze arrivals

After Stage 0 freezes, a newly visible mail never changes the current denominator and requires no special queue. Ignore it for the current run. The next run performs the normal full Stage 0 list scan and registry comparison; an unseen mail is then processed if it belongs to that run's requested window.
