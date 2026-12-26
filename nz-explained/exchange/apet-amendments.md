# What can we say when a contract amendment is missing?

**NZ Explained · 26 December 2026 · AUD**  
[Todd’s questions in Australian Public Expense Tracker #4](https://github.com/auspublicexp/australian-public-expense-tracker/issues/4#issuecomment-7955155489) prompted these tests. The examples use full replacement contract values.

A1 shows $120,000 and A3 shows $150,000. With A2 missing, the observed increase is $30,000. **Even the direction of A3 is unknown.** In the second synthetic example, recovering A2 at $165,000 reveals a $45,000 increase followed by a $15,000 decrease. Attributing the whole increase to A3 would reverse its sign.

## Run the examples

[Download the latest toolkit](https://github.com/tom19880509-star/.skills/raw/refs/heads/nz-explained/nz-explained/NZ-Explained-Skills.zip), extract it and run from the NZ-Explained-Skills directory. Python 3.10+ with the standard library is enough. These commands read local files only.

```sh
d=skills/nz-public-spend-audit/scripts
python3 -B "$d/notice_history.py" examples/apet-amendments.csv --observed-on 2025-05-01 --captured-by 2025-05-01 --published-by 2025-05-01
python3 -B "$d/test_notice_history.py" -v
```

[Checker](../skills/nz-public-spend-audit/scripts/notice_history.py) · [Tests](../skills/nz-public-spend-audit/scripts/test_notice_history.py) · [Synthetic APET-style CSV](../examples/apet-amendments.csv) · [Expected JSON, selected fields](../examples/apet-amendments.expected.json)

## Five synthetic cases

The identifiers and file names here are illustrative. CN101 and CN102 show two versions of the same exercise. The CSV has 16 rows and produces 11 intervals. The table highlights the key comparisons.

| Case | Observed totals | Interval change | Change attributable to the later notice | What to check |
|---|---|---:|---:|---|
| CN101, A1 → A3 | 120,000 → 150,000 | +30,000 | `null` | A2 is missing. The contract stays in review. |
| CN101, A3 → A4 | 150,000 → 125,000 | −25,000 | −25,000 | These notices are consecutive despite the earlier gap. |
| CN102, A1 → A2 → A3 | 120,000 → 165,000 → 150,000 | +30,000 overall | +45,000 then −15,000 | A2 is present. Recompute the two steps. |
| CN103, original → A1 → A2 | 120,000 → 95,000 → 0 | −120,000 overall | −25,000 then −95,000 | Zero is an observed amount. |
| CN104, original → A2 | 120,000 → 95,000 | −25,000 | `null` | A1 is missing. |
| CN105, original → A2 | 120,000 → 120,000 | 0 | `null` | Changes may have offset one another. |

## Reporting safely

- In `observed_intervals`, `observed_change` is the signed difference between the two observed totals. The direction applies to that difference. When `status` is `gap`, `missing_count` counts skipped numbers and `amendment_change` is `null`. Never book that interval to the later notice’s date or quarter.
- A gap visible by the publication cutoff keeps `review` at `gap_or_order` and withholds `dated_value`. The original `observed_changes` series remains empty for chains under review. Where both series exist, use one. Adding them would double count.
- Check **both** `review` and `captured_gaps` before reporting a period as settled. The latter identifies missing number ranges anywhere in the archive available by the capture cutoff. Try CN101 with `--published-by 2025-03-31` and the other dates unchanged. A1 is the latest dated candidate at $120,000. The later A3 flags a missing A2. Its publication date could fall on either side of 31 March. No later value enters the March result.
- Missing originals, conflicting observations, undated amendments, tied publication dates or reversed order can prevent attribution. Keep the source files and check coverage independently. Consecutive numbering alone cannot reveal missing trailing records or entirely absent contracts.
- A lower notice value is compatible with partial cancellation. Confirm the reason from the amendment instrument or a buyer statement. Even a reduction to zero cannot establish termination, a refund, savings or actual spending.

## Checks run

All 13 notice-history tests passed. One covers 1,024 synthetic histories in both row orders. Each of five amendment positions can be absent, zero, $100,000 or $150,000 after a $100,000 original. We also compared all pre-existing fields against the previous checker for those 2,048 runs.

**Separate public control.** For [CN4119483](https://www.tenders.gov.au/Cn/Show/3103df24-d42e-4da0-b918-741ff92b993b) we used our archived AusTender OCDS values and [publication dates Todd confirmed from APET’s weekly files](https://github.com/auspublicexp/australian-public-expense-tracker/issues/4#issuecomment-7955155489). The checker returned $166,500 on 30 June and 2 July 2026, then $229,000 on 3 July. The two increases were $42,500 and $62,500. In a separate simulation we removed A1. The checker retained $105,000 across the gap and left A2’s individual change unknown. Both amendments are present in the public control.
