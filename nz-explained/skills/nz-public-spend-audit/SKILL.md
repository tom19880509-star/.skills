---
name: nz-public-spend-audit
description: "Identify reproducible follow-up questions from NZ public procurement records, supplier and GETS award revisions, AusTender amendment histories, tender windows, bid lists, contract periods and reconciled payments."
---

# Trace public expenditure

Run from the extracted toolkit folder. For each lead, preserve the source URL, download date, edition, primary key and original page or row. Record exclusions and controls. Separate public records, allegations and formal findings. Keep missing fields unknown.

1. Identify the actual payee and dated ownership evidence, including any verified subcontractors.
2. Separate selection, changes, acceptance and payment approvals. Check decision-specific recusals.
3. Specify the location, quantity, work package, deliverable and dates.
4. Compare prices on the same specification, location, quantity, period, currency and tax basis.
5. Check delivery against independent logs, signed acceptance, versions and use.
6. Assess demand, feasible alternatives and outcomes. Record what would disprove the concern.

## Contract history

Choose the check that matches the records. An Australian notice chain has explicit parent links. A New Zealand GETS award table can overwrite fields between exports. Treat these as two different kinds of evidence. All three checks use Python 3.10+ with the standard library, read local files and print JSON. Keep the original inputs. The results describe published fields. They cannot establish a payment, a loss or misconduct.

### Check download coverage first

~~~sh
python3 skills/nz-public-spend-audit/scripts/archive_coverage.py examples/windows.csv --start 2025-06-28 --end 2025-07-02
~~~

[archive_coverage.py](scripts/archive_coverage.py) reads a [five-column log](../../examples/windows.csv) of successful downloads. Use one dataset, filter, time zone and date basis at a time. Supply a distinct source label, inclusive start and end dates, the number of data rows and the publisher's row limit if known. Leave the limit blank if uncertain. Record a verified empty response as zero. Omit failed requests. Specify the expected period independently to catch missing days at either end.

The example has four of five days covered. Two windows include 29 June, no window includes 30 June and the third file reaches its synthetic limit of 100 rows. Recheck overlaps by ID and retry capped windows in smaller slices where available. A cap warning is a reason to check for truncation. This test only checks declared coverage. Verify the files, filter semantics and row counts separately.

### Australia — what changed after each notice?

Run these commands from the extracted toolkit folder. [The CSV](../../examples/austender_master.csv) contains six invented rows. [The JSON](../../exchange/australian-notices.json) is the four-observation example from the exchange with APET.

~~~sh
python3 skills/nz-public-spend-audit/scripts/notice_history.py examples/austender_master.csv --observed-on 2025-07-03 --captured-by 2025-07-03 --published-by 2025-07-03
python3 skills/nz-public-spend-audit/scripts/notice_history.py exchange/australian-notices.json --captured-by 2025-07-03 --published-by 2025-06-30
~~~

| Test | Expected result in AUD |
|---|---|
| CSV, CN001 | 100,000 → 120,000 → 130,000. Two observations support the original. Changes are +20,000 and +10,000. |
| CSV, CN002 | A separate contract starts at 100,000. Its undated 119,000 amendment stays in review. |
| JSON, June close | 100,000. A1 belongs to July. A2 has no verified publication date. |
| JSON, change only the publication cutoff to 2 July | Latest dated value 120,000. A2 remains unresolved and no change series is reported. |

[notice_history.py](scripts/notice_history.py) compares replacement totals with the preceding observed version in each unambiguous chain. Use full values on a consistent AUD and tax basis. Retain the original publication date for cohort reporting and group only individually attributable changes by their publication date. Never add the replacement totals together.

- **[Missing and downward amendments](../../exchange/apet-amendments.md)** use `observed_intervals`. A forward gap preserves the signed `observed_change` across its endpoints but leaves `amendment_change` null. A consecutive pair can still show an individual decrease. Use only one change series. A lower value alone cannot establish cancellation or a refund.
- **Archive gaps** appear in `captured_gaps` even when a later notice first exposes a skip after the publication cutoff. Check this field alongside `review`. Verify missing publication dates before relying on the candidate total.
- **Cutoffs** are inclusive, in one agreed calendar and time zone. Set `--published-by` to the reporting date and `--captured-by` to the latest allowed observation date. A later observation can help reconstruct the past. It does not prove what was in a local archive then. The early-capture flag indicates a potentially partial period. No flag guarantees complete coverage.
- **CSV** uses the APET master layout. Required columns are `CN ID`, `Parent CN ID`, `Publish Date`, `Amendment Publish Date`, `Value` and `Source File`. Set `--observed-on` to the date this whole snapshot was obtained. The tool ignores derived `Record Date`. A current-only file cannot recover lost versions. Test on a small extract first. The bundled CSV is synthetic.
- **JSON** supports distinct capture dates. Specify `currency` as `AUD` and follow the example fields exactly. Use a verified amendment publication date or null. Preserve the raw API response separately. An API release timestamp or a search window alone is insufficient evidence for the amendment date.
- **Supported subset** uses `CN` plus digits, with numbered `-A1`, `-A2` suffixes and explicit links to the original. Use YYYY-MM-DD and unsigned plain decimal totals of up to 18 integer digits and two decimal places. Unsupported formats stop the run. Check the source before converting. CSV record numbers include the header and skip empty lines. JSON observation numbers start at one.
- **Review** includes gaps, conflicting observations of the same ID, missing originals, out-of-order or same-day versions and inconsistent original dates. The tool withholds ambiguous selections and keeps the legacy `observed_changes` series empty on affected chains. With an undated amendment alone, `dated_value` identifies the latest dated candidate. Keep it out of definitive totals pending verification. Equal values on different IDs stay separate. Matching observations preserve their evidence locators. Check other fields in the originals before calling two rows identical.

### New Zealand — did an award move quarters?

~~~sh
python3 skills/nz-public-spend-audit/scripts/gets_award_changes.py examples/gets-earlier.csv examples/gets-later.csv
~~~

[gets_award_changes.py](scripts/gets_award_changes.py) takes two original UTF-8 GETS award notice CSVs in report-date order. Each file needs one report date and one row per RFx ID. Preserve leading zeros. A multi-supplier or multi-lot register needs a different key. The output includes SHA-256 hashes, record numbers including the header, status changes and unmatched counts.

The [earlier](../../examples/gets-earlier.csv) and [later](../../examples/gets-later.csv) examples contain four fictional IDs. RFx 101 moves from calendar Q1 to Q2. Among pairs with two positive amounts, +10 and −10 give a net change of 0 and an absolute change of 20. RFx 103 changes from 0 to 40. The displayed-field total includes this change, while the positive-only total excludes it. A zero may represent an undisclosed amount. RFx 104 changes agency label and goes to identity review.

Match only rows marked Awarded in both files with identical agency, title, reference, opening and closing fields. Two empty references are allowed. Inspect exclusions before drawing conclusions. Report and award dates must use YYYYMMDD or YYYY-MM-DD. Ambiguous award dates, including slash formats, are flagged without discarding independent amount comparisons. Inconsistent report dates or duplicate IDs stop the run. Check currency and tax basis before comparing amounts. Report dates do not identify when a revision first appeared.

### Reproduction and credit

~~~sh
python3 -B skills/nz-public-spend-audit/scripts/test_archive_coverage.py -v
python3 -B skills/nz-public-spend-audit/scripts/test_notice_history.py -v
python3 -B skills/nz-public-spend-audit/scripts/test_gets_award_changes.py -v
~~~

NZ Explained independently implemented these checks after [exchanging examples with Australian Public Expense Tracker](https://github.com/auspublicexp/australian-public-expense-tracker/issues/4). APET's [proposal for successive amendments](https://github.com/auspublicexp/australian-public-expense-tracker/blob/27c6c617bbd9465e6bf475cc10997465b8d58999/docs/austender-weekly-export-validation-2026-07.md#possible-future-amendment-analysis), [separation of historical and current files](https://github.com/auspublicexp/australian-public-expense-tracker/blob/27c6c617bbd9465e6bf475cc10997465b8d58999/scripts/austender/combine_austender_files.py#L118-L203) and [absolute reconciliation differences](https://github.com/auspublicexp/australian-public-expense-tracker/blob/27c6c617bbd9465e6bf475cc10997465b8d58999/scripts/pbs/validate_pbs_date_of_supply.py#L34-L62) informed the design. For live archives, check [coverage and overlaps](https://github.com/auspublicexp/australian-public-expense-tracker/blob/27c6c617bbd9465e6bf475cc10997465b8d58999/scripts/grantconnect/reconcile_grantconnect_archive.py#L59-L99) against an independent download log. Neither tool can detect a completely absent contract.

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
