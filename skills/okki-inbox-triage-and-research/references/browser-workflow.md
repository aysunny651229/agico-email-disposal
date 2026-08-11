# Browser workflow contract

## Contents

1. Browser boundary
2. List completeness
3. Cached selectors
4. Safe traversal
5. Mutation verification
6. Recovery

## 1. Browser boundary

Use only the authenticated OKKI Chrome page structure. Do not call an OKKI API, connector, backend endpoint, cookie store, local storage, or packet capture. Start from `邮件 → 收件箱`; do not assume the initial page.

## 2. List completeness

Read all structural rows in the current page, not only the viewport. Record:

- folder and account;
- current page and total pages;
- page row count;
- date headings and heading counts;
- every row's received time;
- first/newest and last/oldest row;
- proof that traversal crossed the requested lower time boundary.

OKKI commonly renders 100 `li.plain-list-item` rows on a full page. Treat this only as an observation, not a universal constant. Match the structural row count to the page state each run.

Take two full index snapshots after at least 0.5 seconds of settled state. Freeze only if their unique ID sets match. Dynamic total counts are observational; the frozen ID list is the run contract.

## 3. Cached selectors

Resolve these once after opening the first detail and reuse them:

| Element | Primary selector |
|---|---|
| Mail ID | `a.mail-detail-fixed-header--opts__left--item[href*='mail_id=']` |
| Subject | `h1.mail-detail-fixed-header--title` |
| Next | `.mail-toolbar-wrapper.open-detail .mail-paging.tool-bar-paging .right-btn button` |
| Tag | `.mail-toolbar-wrapper.open-detail .mail-toolbar-btn-item-tag button` |
| Delete | `.mail-toolbar-wrapper.open-detail .mail-toolbar-btn-item-delete button` |
| List row | `li.plain-list-item` |

On first use, require exactly one matching Next, Tag, and Delete control in detail view. After that, do not rediscover them per mail. Re-read the DOM only when the selector count changes, the expected ID does not load, the folder changes, or an action fails verification.

For custom-tag menus, click the interactive child such as `.mm-tree-node-content` when the outer tree item is accessibility-disabled.

## 4. Safe traversal

- Start at the newest frozen mail because the list is reverse chronological.
- After opening it, use Next repeatedly in Stage 0.
- After every click, wait at least 0.5 seconds.
- Verify the mail ID before reading or mutating.
- Delete means delete current mail plus advance; verify the new ID after loading.
- Do not open detail pages by constructing or pasting mail URLs. Select the target from the OKKI list.

## 5. Mutation verification

Before a mutation, record expected ID and expected action. Afterward verify:

- valid primary: exact grade/country/product labels;
- valid duplicate: only `重复邮件` among workflow labels;
- D/E/N: absent from Inbox after deletion;
- Stage 4: exact D/E/N label visible in Deleted Mail;
- every action: observed ID equals planned ID.

Use batches of at most five exact IDs. If a batch count or ID differs, stop and retry single-mail; never broaden selection.

## 6. Recovery

On browser reset, reacquire the authenticated tab, re-read folder and DOM, and resume from the first non-terminal ledger ID. Do not restart the frozen window. Ignore mail that first appears after freeze; a later run will discover it through the normal Stage 0 scan.
