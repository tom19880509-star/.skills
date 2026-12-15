---
name: nz-public-spend-audit
description: "Identify reproducible follow-up questions from NZ public procurement records, supplier revisions, tender windows, bid lists, contract periods and reconciled payments."
---

# Trace public expenditure

Run from the extracted toolkit folder. For each lead, preserve the source URL, download date, edition, primary key and original page or row. Record exclusions and controls. Separate public records, allegations and formal findings. Keep missing fields unknown.

1. Identify the actual payee and dated ownership evidence, including any verified subcontractors.
2. Separate selection, changes, acceptance and payment approvals. Check decision-specific recusals.
3. Specify the location, quantity, work package, deliverable and dates.
4. Compare prices on the same specification, location, quantity, period, currency and tax basis.
5. Check delivery against independent logs, signed acceptance, versions and use.
6. Assess demand, feasible alternatives and outcomes. Record what would disprove the concern.

## Run one mode per input

~~~
s=skills/nz-public-spend-audit/scripts/screen.py
python3 "$s" --rfq QLDC-83.csv
python3 "$s" --suppliers-before earlier.csv later.csv
python3 "$s" --award-comments-before earlier-awards.csv later-awards.csv
python3 "$s" --award-notices later-awards.csv
python3 "$s" --suffix TPS --limit 300000 --width 5000 awards.csv
~~~

Use the QLDC notice table in the first example and the original MBIE supplier snapshots in the second. Use plain decimal NZD amounts and ISO dates. Preserve source labels. Award, period and settlement modes count data rows from one. The other CSV modes count the header as row one.

| Mode | Input | Interpretation |
|---|---|---|
| --rfq | RFx ID,GETS opening (NZ),GETS close (NZ) with local YYYY-MM-DD HH:MM or GETS detail JSON | Less than 360 elapsed hours by UTC. Verify applicable working days, actual invitations, access and exceptions separately. Optional Overview says OneDrive and No Overview use 1 or 0. |
| --suppliers-before | Earlier and later CSVs with RFx ID,Supplier NZBN,Business Name,Full Address,Country,Website,Report Date in order | Separate one-to-one changes from grouped changes. Check labels against the original outcome. Use the supplier history skill to inspect NZBN changes. |
| --award-comments-before | Two original MBIE award notice CSVs, earlier first | Compare the comments on records with unchanged status. Check the live GETS outcome before inferring removal. |
| --award-notices | One MBIE award CSV, optionally add --gets-details with GETS detail JSON | Compare the award status, value and descriptive text. Check dates, cancellations and replaced notices. |
| --at-before | Two date-ordered AT CSVs with Contract Number, Successful Supplier, Contract Award Value (NZD as displayed) | Requires qsvlite. Compare single entries separately from totals for repeated keys. |
| Default | FY,page,ref,description,supplier,NZD,created | FY is the numeric June year-end. Check the governing delegation and route before interpreting a threshold pattern. |
| --periods | contract,supplier,description,NZD,start,expiry | One row per contract. Published periods can overlap without overlapping work. |
| --settled | posting,supplier,invoice,unit,NZD | Use unique signed allocation IDs, atomic units and all credits. Multiple positive claims need invoice review. |
| --bids | year,market,category,rfx,lot,date,bidder_id,won,bidder_count,complete | Require verified full rosters, one winner per lot, won 0 or 1 and complete 1. Repeated pairs may reflect a small local market. |
| --clauses | doc,page,text,role | Use source or template for role. Check 12-word matches against originals and shared templates. |
| --ocds | One compiled OCDS process per JSONL line with unique ocid | Requires the [optional engine](../../README.md). Check missing fields, procurement method and currency before using results. |

An award or limit does not prove payment. Reconcile orders, amendments, invoices, reversals and bank or ledger records before inferring duplication. Preserve benign explanations and list the specific evidence still needed. See the [indicator index](references/ocp-2024-12.csv) and the [licence and sources](../../README.md).

## Supplier concentration, equal values and historical visibility

Use [the worked examples](../../METHODS.md) to compare amounts in adjacent bands with HHI, inspect same-supplier pairs over 31 days or reproduce which GETS exports were available by a UTC cutoff. Input files, assumptions and expected values are included.

~~~sh
python3 skills/nz-public-spend-audit/scripts/audit_compare.py bands examples/awards.csv --suffix TPS
python3 skills/nz-public-spend-audit/scripts/audit_compare.py history examples/captures.csv --as-of 2025-04-30
~~~
