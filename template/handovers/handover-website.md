---
project: website
next_no: 4
---

# Community garden website, handover

Read the index and stop. Then open only the rows you will work, with
`python tools/handover.py show website <no>`. Make every change with that tool.

## Resume here

The calendar page has its new heading. The dates are not in yet: start with row 1.
This is an example project. Delete this file and make your own with `create`.

## Index

<!-- INDEX:BEGIN (built from the tables below; do not edit by hand) -->

| No | Raised | From | State | Task |
|---|---|---|---|---|
| 1 | 2024-01-15 | website | ACTIVE | Add the spring planting dates to the calendar page |
| 3 | 2024-01-18 | newsletter | ACTIVE | Add a sign-up link for the newsletter to the page footer |
| 2 | 2024-01-16 | website | WAITING | Send contact form messages to the shared mailbox |

<!-- INDEX:END -->

## Work from website itself

| No | Raised | Task | Done when | Waits on | Detail |
|---|---|---|---|---|---|
| 1 | 2024-01-15 | Add the spring planting dates to the calendar page | the live page shows all six dates | - | Below |
| 2 | 2024-01-16 | Send contact form messages to the shared mailbox | a test message arrives there | the mailbox address from the committee | - |

## Work from newsletter

| No | Raised | Task | Done when | Waits on | Detail |
|---|---|---|---|---|---|
| 3 | 2024-01-18 | Add a sign-up link for the newsletter to the page footer | the link opens the sign-up page | - | - |

## Details

### 1

The dates are in planting-dates.txt in the site folder.
The calendar page is calendar.html. Copy the row markup already there.
