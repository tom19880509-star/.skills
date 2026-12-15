# Checking a lead against public records

Start with a question that a record could settle. A tool can flag a mismatch, but it cannot identify wrongdoing or calculate a loss on its own. These checks are practical starting points for an independent reader.

## Two checks you can reproduce

Download and save the two historic versions of each CSV before comparing them. The archive capture date and the report date inside each file differ. An archive may be unavailable. Keep the file named after its report date and reject HTML error pages. Preserve the original bytes, especially where a spreadsheet might round a business number.

- GETS suppliers from [10 January 2022](https://web.archive.org/web/20220217065928id_/https://www.mbie.govt.nz/assets/Data-Files/NZGPP-GETS-Open-Data/GETS-supplier-data.csv) and [8 October 2024](https://web.archive.org/web/20250217085941id_/https://www.mbie.govt.nz/assets/Data-Files/NZGPP-GETS-Open-Data/GETS-supplier-data.csv)
- GETS award notices from [10 April 2025](https://web.archive.org/web/20250819070848id_/https://www.mbie.govt.nz/assets/Data-Files/NZGPP-GETS-Open-Data/GETS-award-notices.csv) and [15 July 2026](https://web.archive.org/web/20260921200925id_/https://www.mbie.govt.nz/assets/Data-Files/NZGPP-GETS-Open-Data/gets-award-notices.csv)

Use these local filenames and run the commands from the extracted folder.

~~~
python3 skills/gets-supplier-history-nz/scripts/cli.py compare suppliers-20220110.csv suppliers-20241008.csv --detail changes --json
python3 skills/nz-public-spend-audit/scripts/screen.py --award-comments-before awards-20250410.csv awards-20260715.csv
~~~

For suppliers, the example files give 5,127 unique pairs, 1,566 pairs with two numbers passing the format and checksum tests, and 43 differences in those numbers. To go further, check each changed record against the dated award on GETS and the incorporation date on the Companies Register. The comparison alone does not perform this part. Keep the original contract, current register entry and payment separate.

For notices, look for the 2,323 entries with an unchanged “Not Awarded” status where text became NULL. Compare the status group that stayed “Awarded” and inspect the actual notices. A row can be missing text in one download even when the same text is still online.

| File | SHA-256 of the archived CSV used here |
|---|---|
| suppliers-20220110.csv | 9aec4416c38e6b7af384838805b1efed781472e53387cb6e5dfe6e84b6a2cb2e |
| suppliers-20241008.csv | 4432b70a1313f62201bfeabd6d73cc22762e9b65853366a845032c6a602a35fc |
| awards-20250410.csv | b913933aa799fe26ffa89c89e194c61fa8a1abe81cd8bc15eb045e15bfd53727 |
| awards-20260715.csv | a6528eaaec0ed549f6cc7b665f1051c3f827e72306ddcb3a5457ee8624912364 |

## What to check next

| What caught your eye | A check that could explain it |
|---|---|
| Several awards just below a threshold | Find the delegation in force on the decision date. Check tax, contract type, panel rules, exemptions, combined scope and amendments. Compare both sides of the threshold with adjacent bands and other years. |
| The same amount appears twice | Separate estimates, multi-supplier awards, ceilings and payments. Match invoice lines to unique work units and net off credits, reversals and retentions. |
| A supplier appears to change | Compare the original tender outcome, legal number, former names and effective dates of any transfer. Check for later account changes before inferring a different supplier. |
| A declared interest | Look for who prepared the shortlist, scored bids, approved changes and certified completion. Check minutes for actual absence, an alternate decision maker and the point of return. |
| A possible restriction on competition | Check when documents were available, any extension and which suppliers were invited. Verify the applicable working-day rule. A brief published window alone does not show a breach. |
| Similar bids or repeated winners | Verify the complete list of bidders for each lot. Compare similar trades and regions. Exclude shared templates and consistent subcontracting arrangements. |
| A price looks high | Match item, grade, quantity, unit, date, site access, traffic management, transport and tax. Separate design, supervision and physical work. Avoid using a national average as the local contract price. |
| Two contracts refer to the same road | Compare asset identifiers, chainage, drawing revisions, side of road and work dates. A second stage, neighbouring site or cancelled order can explain the match. |
| Unclear delivery | For consulting, check dated versions, acceptance and use. For works, check quantities, independent inspection and asset commissioning. Compare against scope changes. |
| Spending rises in June | Compare order, delivery, invoice, posting and payment dates. Check year-end accruals, seasonality and prior years. Test whether completed work met a documented need. |
| An audit item is closed | Match the audit year and exact recommendation. Seek the corrective action, evidence of retesting and the person who accepted closure. |

## Sharing a result

Keep the public URL, edition, page or row number, matching rule, denominator, exclusions, counterexample and the strongest plausible explanation. State which document could change your view. Leave out private contact details. Distinguish the agency’s own finding from your comparison and from an untested claim.

## Public reading behind these checks

The sources below are background examples. The status and scope of each case are specific to that source.

- [NZ Serious Fraud Office · Auckland Transport](https://www.sfo.govt.nz/counter-fraud/case-studies/red-flags-and-employee-tip-off-led-to-detection-of-fraud-at-auckland-transport)
- [NZ Serious Fraud Office · road maintenance](https://www.sfo.govt.nz/media-cases/media-releases/former-contract-manager-sentenced-in-road-maintenance-corruption-case)
- [NZ Serious Fraud Office · Oranga Tamariki](https://www.sfo.govt.nz/assets/Husband-and-wife-work-together-to-defraud-Oranga-Tamariki-of-over-2-million.pdf#page=2)
- [NSW ICAC · Operation Paragon](https://www.icac.nsw.gov.au/ArticleDocuments/986/Investigation_into_the_awarding_of_RTA_and_RM_contracts-Operation%20Paragon_7Mar23.pdf.aspx#page=26)
- [NSW ICAC · Operation Ember](https://www.icac.nsw.gov.au/ArticleDocuments/888/Investigation_into_the_awarding_of_contracts_by_employees_of_the_former_NSW_roads_and_maritime_services-Ember-May2022.pdf.aspx#page=33)
- [US Department of Transportation · Route 72](https://www.oig.dot.gov/library-item/28686)
- [US Department of Transportation · gravel quantities](https://www.oig.dot.gov/library-item/29304)
- [UK National Audit Office · electronic monitoring](https://www.nao.org.uk/wp-content/uploads/2013/11/10294-001-MoJ-Electronic-Monitoring_final.pdf#page=12)
- [OECD · competition data screening](https://www.oecd.org/content/dam/oecd/en/publications/reports/2022/10/data-screening-tools-for-competition-investigations_03cc9a27/4c5bbb9d-en.pdf#page=27)
