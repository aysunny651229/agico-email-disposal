# Browser workflow contract

## Contents

1. Browser boundary
2. List completeness
3. Cached selectors
4. Safe traversal
5. Mutation verification
6. Recovery

## 1. Browser boundary

Use only the authenticated OKKI Chrome页面结构 and browser control. Do not call an OKKI API, connector, backend endpoint, cookie store, local storage, packet capture, or desktop visual-control tool during an operational run. Start from `邮件 → 收件箱`; do not assume the initial page.

## 2. List completeness

Read all structural rows, not only the viewport. Record folder/account, current and total pages, page row count, date headings, every row time, newest/oldest rows, and proof that the scan crossed the requested lower boundary.

OKKI commonly renders 100 `li.plain-list-item` rows on a full page. Treat this as an observation, not a constant. Match structural rows to the current page state. Take two settled snapshots at least 0.5 seconds apart and freeze only if unique ID sets match.

## 3. Cached selectors

Resolve once after opening the first detail and reuse:

| Element | Primary selector |
|---|---|
| Mail ID | `a.mail-detail-fixed-header--opts__left--item[href*='mail_id=']` |
| Subject | `h1.mail-detail-fixed-header--title` |
| Next | `.mail-toolbar-wrapper.open-detail .mail-paging.tool-bar-paging .right-btn button` |
| Tag | `.mail-toolbar-wrapper.open-detail .mail-toolbar-btn-item-tag button` |
| Delete | `.mail-toolbar-wrapper.open-detail .mail-toolbar-btn-item-delete button` |
| List row | `li.plain-list-item` |

On first use, require exactly one Next, Tag, and Delete control. Do not rediscover them per mail. Re-read the DOM only when count changes, expected ID does not load, folder changes, or verification fails. In tag menus, click the interactive child such as `.mm-tree-node-content` when the outer item is accessibility-disabled.

## 4. Safe traversal

- Start at the newest frozen mail and use Next repeatedly.
- After every click, wait 至少0.5秒.
- Verify 邮件 ID before reading or mutating.
- Delete means delete current mail plus advance; verify the loaded ID.
- Do not construct or paste mail detail URLs.

## 5. Mutation verification

Before mutation, record expected ID/action. Verify afterward:

- existing required label: inspect its applied state first; click exactly once only when absent;
- missing required label: create it from the open mail. 新建成功即自动应用到当前邮件. Wait at least 0.5 seconds, then 新建后核验当前邮件 ID 和标签可见 and update the local catalog. 不得再次点击同名标签；重复点击会取消标签;

- valid primary: exact grade/country/product labels;
- valid duplicate: only `重复邮件` among workflow labels;
- C1: retained in Inbox with only `C1类待核验`, no grade/country/product labels, and no report;
- D/E/N: absent from Inbox after deletion;
- Stage 4: exact D/E/N label visible in Deleted Mail;
- every action: observed ID equals planned ID.

Use batches of at most five exact IDs. If a count or ID differs, retry single-mail; never broaden selection.

## 6. Recovery

On reset, reacquire the authenticated Chrome tab, re-read folder and DOM, and resume from the first non-terminal ledger ID. Do not restart the frozen window. Ignore mail first appearing after freeze.

If DOM/browser control stays unavailable after one refresh/reconnection, persist the ledger and surface a real blocker. Do not switch to desktop visual control inside the operational run; use that only in a separately requested manual Skill-inspection session.
