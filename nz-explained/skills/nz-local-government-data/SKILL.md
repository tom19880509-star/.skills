---
name: nz-local-government-data
description: "Compare NZ council metrics by name across the September 2026 MCERT CSV and workbook, retaining source cells and disputed values."
license: MIT
---

# Reproduce the council comparison

From [MCERT's council performance release](https://www.mcert.govt.nz/our-work/local-government/council-performance/), save the [CSV](https://www.mcert.govt.nz/assets/Uploads/Local-government-documents/Council-measurement/Data-table-for-council-profile-2026-release.csv) and [workbook](https://www.mcert.govt.nz/assets/Uploads/Local-government-documents/Council-measurement/Council-profile-2026-release.xlsx) in a folder named profiles. Keep the original filenames. Run from the extracted toolkit folder.

~~~
l=skills/nz-local-government-data/scripts/cli.py
python3 "$l" --profile-dir profiles performance-metrics --limit 78 --json
python3 "$l" --profile-dir profiles compare --metric population --councils "Queenstown Lakes District Council" --json
~~~

Omit --profile-dir to fetch the release online. Inspect checks.sha256 before comparing versions. Check the source columns again if the layout changes. Each record includes _comparison with paired cells and _withheld with fields excluded from comparison. A rounded value can reflect display precision. A withheld value must remain unknown.

Across the original 936 comparisons there were 15 conflicts in five councils. An additional council had inconsistent population measures within the CSV. Exclude disputed denominators before calculating per-resident amounts. Both formats have one publisher. Verify the correct values separately. Keep forecasts and actuals distinct and observe the $000 units.
