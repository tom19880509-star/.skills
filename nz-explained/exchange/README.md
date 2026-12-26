# Procurement test cases for Australia and Lithuania

NZ Explained · Independent volunteer project · Synthetic data · AI-assisted

These two examples let teams compare results without sharing live procurement records. Each JSON file contains the inputs and expected outputs. To check by hand, follow the tables below. To run both examples offline, save [check.py](check.py), [australian-notices.json](australian-notices.json) and [lithuanian-estimates.json](lithuanian-estimates.json) together. Run `python3 check.py` with Python 3.10 or later. No packages or accounts are required. The script checks every expected field and repeats the calculations with the input rows reversed.

## Australia

[Missing revisions and decreases](apet-amendments.md) covers Todd’s follow-up questions with an APET-style CSV, a runnable checker and expected results.

**Can a later, undated amendment change the apparent value of an earlier quarter?** This example is for [Australian Public Expense Tracker #4](https://github.com/auspublicexp/australian-public-expense-tracker/issues/4). [Open the four observations and five checks](australian-notices.json).

The example maps two sources into a hypothetical common schema. It makes no assumption about the coverage of the live AusTender API. Each amount is a replacement contract value in whole AUD. Payment data is absent. Both cutoffs are inclusive calendar dates.

| Observation | Original publication | Amendment publication | First captured | AUD |
|---|---|---|---|---:|
| XLSX CN001 | 20 Jun 2025 | — | 24 Jun | 100,000 |
| API CN001 | 20 Jun 2025 | — | 25 Jun | 100,000 |
| API CN001-A1 | 20 Jun 2025 | 2 Jul | 3 Jul | 120,000 |
| API CN001-A2 | 20 Jun 2025 | unknown | 3 Jul | 130,000 |

First select what the archive had captured. Keep both sources for the original notice and count its value once. For each amendment, require its own publication date to place it in history. Retain unknown dates in a separate list. Compare the latest dated version with the result from a deliberately different rule.

| Published by | Captured by | Latest dated value | Unknown date among captures | Using original date as fallback |
|---|---|---:|---|---:|
| 30 Jun | 30 Jun | 100,000 | — | 100,000 |
| 30 Jun | 3 Jul | 100,000 | A2 | 130,000 |
| 2 Jul | 2 Jul | 100,000 | — | 100,000 |
| 2 Jul | 3 Jul | 120,000 | A2 | 120,000 |
| 3 Jul | 3 Jul | 120,000 | A2 | 120,000 |

The second row shows the trap. Reusing 20 June for A2 and breaking the tie by notice ID places the undated revision in June. Rows three and four show why a reconstruction made later may differ from what an analyst had in hand on 2 July. A2 remains unresolved. The latest dated amount alone cannot establish the current contract value.

The control borrows the [date fallback and sorting idea from the XLSX chart logic](https://github.com/auspublicexp/australian-public-expense-tracker/blob/27c6c617bbd9465e6bf475cc10997465b8d58999/scripts/austender/generate_austender_quarterly_charts.py#L364-L403) and applies it to invented, mixed-source inputs. This tests one possible mapping for future integration. It supplies no evidence of an error in any historical APET chart. A useful counterexample would identify a source field that reliably dates A2.

## Lithuania

**Can joining contracts create an apparent cluster below a boundary?** This is an input check for [Viešpirkiai #79](https://github.com/Viespirkiu-grupe/viespirkiai/issues/79), specifically [the buyer-level LT-PRO-07 concept](https://github.com/Viespirkiu-grupe/viespirkiai/blob/d445130107984313e67e317edae58301596bce5f/docs/indicators-story/indicators-canonical.md#L189-L195). [Open the nine procurements and three linked contracts](lithuanian-estimates.json).

Assume one comparable period, category and value basis. The boundary of €100 and width of €5 are arbitrary test parameters. No legal threshold, production formula, severity or fraud finding is implied. Each row is a procurement keyed by `(saltinis, pirkimoNumeris)`. Amounts are decimal strings in euros. The contract links are stipulated for this exercise. A real crosswalk would require verification.

1. Buyer A (`jarKodas`) has eight rows. For this estimate-based check, report the one `cvpp` row separately because of [source coverage](https://github.com/Viespirkiu-grupe/viespirkiai/blob/d445130107984313e67e317edae58301596bce5f/docs/indicators-story/domain-model.md#L435-L446). Buyer B is outside this cohort.
2. Six of A’s seven `cvpis` rows have an estimate (`numatomaVerteEUR`). Leave the missing estimate in the coverage denominator. Among the six observations, €95 and €99.99 are below, €100 and €104.99 are at or above the boundary, and €94.99 and €105 fall outside the two bands.
3. Procurement 103 has two contracts. Procurement 107 has no estimate but has a signed value of €99. Keep signed values separate from estimates.

| Calculation | [95, 100) | [100, 105) | Procurement numbers in lower band |
|---|---:|---:|---|
| One estimate per procurement | 2 | 2 | 102, 103 |
| Count rows after a left join to contracts | 3 | 2 | 102, 103, 103 |
| Fill missing estimate with the signed amount only | 3 | 2 | 102, 103, 107 |
| Combine both errors | 4 | 2 | 102, 103, 103, 107 |

The two 3-to-2 results have different causes. Preserving the contributing keys tells them apart. For a real implementation, agree on the amount field, applicable procedures, decision date, threshold version and data coverage before interpreting any distribution. This example stops at counts.

## Comparing results

A short reply with an invented input, the relevant date or key, and your expected result is enough. Please leave out private records. The two cases are independent of both projects’ production pipelines. They supplement the [NZ Explained field guide](../FIELD-GUIDE.md) and are available separately from the seven-skill ZIP.
