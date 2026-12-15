---
name: companies-office-nz
description: "Check NZ Companies Register identities, director dates, registered holdings and filing links against a procurement decision."
license: MIT
---

# Companies Register

Run from the extracted folder. The CLI reads public pages of the [Companies Register](https://companies-register.companiesoffice.govt.nz/).

~~~
c=skills/companies-office-nz/scripts/cli.py
python3 "$c" entity --nzbn 9429050763061 --award-date 2019-07-23
python3 "$c" directors 1570276 --as-at 2025-03-25
python3 "$c" shareholders 1570276
python3 "$c" documents 1570276 --limit 20
~~~

Confirm the company number and full NZBN before linking entities. Rounded identifiers and similar names cannot establish identity. The example number illustrates the query only.

Check appointment and removal dates against the underlying filings. Treat same-day changes and gaps as unresolved. Use --as-at for director terms. Use --award-date with entity for an incorporation and name history check. A later incorporation date raises a question about the displayed identifier. Check the contemporaneous award and subsequent changes before attributing a contract to a company. Historical shareholding needs dated filings. Count joint holdings once. A registered position alone cannot establish participation in a decision, beneficial control or subcontracting.
