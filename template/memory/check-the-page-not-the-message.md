---
name: check-the-page-not-the-message
description: An upload that reports success may still serve the old page. Open the live page before saying it is done.
---

What happened: the upload tool printed "uploaded" and the task was closed. The site was still
serving the old opening hours from its cache.

What to do: after an upload, open the live page and look for the text that changed. Put that in
`--result` when you close the row.

(This is an example. Replace it with your first real lesson.)
