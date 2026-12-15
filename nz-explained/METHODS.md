# How to reproduce the procurement checks

Use the examples to see how a rule behaves when a match is tempting but inconclusive. Every example in the toolkit uses invented records. The historical checks described in the field guide require separately downloaded public files.

## Are awards clustered just below a threshold?

Run this from the extracted folder.

~~~sh
s=skills/nz-public-spend-audit/scripts/audit_compare.py
python3 "$s" bands examples/awards.csv --suffix TPS --limit 300000 --width 5000 --days 31
~~~

The input is a CSV with headers `FY,page,ref,description,supplier,NZD,created`. Use one agency, one publication per financial year, one currency, one consistent tax basis and comparable work. Use the June financial year end, ISO creation dates and plain NZD decimals. Keep full references and printed labels as text. The reader expects one row per disclosure. Resolve page repeats and duplicate exports before pooling.

The example has five rows. Four references end in TPS, including two written with a space. Three amounts fall in the half-open band from $295,000 up to $300,000. Exactly $300,000 falls in the next band. The PWP row stays out. You can check the arithmetic in [DuckDB SQL](examples/check.sql) using the same CSV.

**Read the output**

- Each band gives row count, distinct references, supplier label count, top share by value and the Herfindahl–Hirschman Index (HHI) on a 0–1 scale. For each supplier label, divide the total displayed amount by the band total. Square each share and sum the squares. Two equal-sized rows for one supplier and one for a second give (2/3)² + (1/3)² = 0.555556. No observations give null. Very small samples naturally produce high values.
- Compare the four neighbouring bands, the fiscal years and the pooled result. The script lists nonpositive amounts, obvious placeholders, recognised foreign currency markers and fiscal year mismatches separately. It cannot check tax, scope or authorisation. Treat truncated or variant supplier labels as distinct until registration evidence supports a link.
- `candidate_pairs` compares exact published labels and exact amounts over the inclusive day window, without merging or deleting rows. Record numbers start at one after the header. The fixture returns rows 1 and 2, exactly 31 days apart. They have different references and titles. Check alternative sites, separate orders, credits, retention and invoices. A register creation date is not a payment date.
- The limit is a research parameter. Look up the applicable delegations, panel conditions, exemptions and amendment rules on the decision date before attributing significance to it.

## What was visible by a particular date?

~~~sh
s=skills/nz-public-spend-audit/scripts/audit_compare.py
python3 "$s" history examples/captures.csv --as-of 2025-04-30
python3 "$s" history examples/captures.csv --as-of 2025-01-31
~~~

The first run includes two invented reports. Look for six single-row matches, five usable number pairs and one NZBN change. The earlier cutoff includes just one report and no comparison.

Supply a CSV headed `capture_utc,file,sha256`. Use the archive timestamp in YYYYMMDDhhmmss UTC, a path relative to the manifest and the original file's SHA-256. Check source and archive dates separately. An archive proves what a capture contained. It cannot establish when a change first became public.

For each report date, the tool uses the latest capture on or before the UTC cutoff. It keeps a separate control for repeated captures, retaining row multiplicity but disregarding order. It flags numeric-looking changes in the Business Name field separately. Never reconstruct business numbers from rounded values. If two files share a timestamp, resolve their provenance before running the comparison.

An unavailable number comparison is null. If intervening reports have no usable numbers on single-row tenders, `non_adjacent_number_checks` compares the two eligible endpoints and identifies the dates explicitly. An endpoint difference cannot date the event. Do not add these counts to adjacent comparisons. The tool accepts UTF-8 and specific verified legacy file hashes. Other encodings require independent validation.

## What other teams contributed to the method

| Public reference | What to take from it | Limit in this toolkit |
|---|---|---|
| [BetaNYC Checkbook NYC](https://github.com/BetaNYC/nyc-checkbook-mcp/blob/main/DATA-SOURCES.json) | Document each tool’s source, coverage, use and correction route | The [NZ index](DATA-SOURCES.json) uses its own simple format. No remote server is required. |
| [NL Ledger, Canada](https://github.com/nlledger/nl-ledger/blob/main/docs/award-review.md) | Keep both original references when values coincide. Examine all candidates within 31 days | Its example uses award dates. Our AT test uses register creation dates. |
| [Government of Canada Spending](https://govcanadacontracts.ca/methodology/) | Separate replacement totals, amendment amounts and estimated annual allocations | No amendment accounting is inferred from a supplier file. |
| [Australian Public Expense Tracker](https://github.com/auspublicexp/australian-public-expense-tracker/blob/main/docs/austender-methodology.md) | Resolve the latest observable version at a historical cutoff | GETS report dates and capture times are separate. We do not import Australian contract semantics. |
| [Transparency International UK, methodology](https://www.transparency.org.uk/sites/default/files/2024-11/Behind%20the%20Masks%20Report%20Final_0.pdf#page=63) | Verify possible duplicate publications using multiple fields and original notices | An apparent repeat is not automatically a second payment. |
| [Open Ownership](https://github.com/openownership/bodsanalysis) | Distinguish missing identifiers, legal ownership and declared beneficial interests | Its queries target an older BODS schema. NZ registration alone cannot show effective control. |
| [Hlídač státu, Czechia](https://texty.hlidacstatu.cz/k-index-index-klicovych-rizik-metodika/) | Compare concentration near a threshold with broader purchases | Our amount-weighted HHI is a simple diagnostic. It does not reproduce the Czech K-Index. |
| [Viešpirkiai, Lithuania](https://github.com/Viespirkiu-grupe/viespirkiai/issues/79) | Document unit, minimum fields, interpretation and counterexamples for indicators | The issue sets out proposed work. This project has no affiliation with its authors. |
| [Rigour, OpenSanctions](https://github.com/opensanctions/rigour) | Compare legal suffix variants as a secondary check | We found names that collided across different NZBNs after normalisation. Keep the raw label. No entity merge or sanctions data lookup runs here. |

These are sources of ideas for NZ Explained’s implementation. External project licences, data rights and maintenance responsibilities remain separate.
