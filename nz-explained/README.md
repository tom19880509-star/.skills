# NZ Explained | New Zealand public spending and procurement checks

**Find a tool by the question you want to answer.** These seven skills help journalists, civic technologists, researchers and residents trace a New Zealand tender, compare historical records and decide what evidence to request next. Each skill includes English instructions and a Python command. The local examples work without an AI subscription.

[Download all seven skills](https://github.com/tom19880509-star/.skills/raw/refs/heads/nz-explained/nz-explained/NZ-Explained-Skills.zip) · [Field guide](FIELD-GUIDE.md) · [Methods and international sources](METHODS.md) · [Machine-readable index](DATA-SOURCES.json)

Edition 2026-12-26.1 · Independent volunteer project · AI-assisted code and documentation

| Start with a question | Tool | Input | Access |
|---|---|---|---|
| Did the NZBN or name on an old tender change? | [gets-supplier-history-nz](skills/gets-supplier-history-nz/SKILL.md) | Two original seven-column GETS supplier downloads | Offline |
| Why does GETS say No Winner for an AT award? | [auckland-transport-award-references](skills/auckland-transport-award-references/SKILL.md) | AT register transcription, MBIE award CSV, optional verified notice outcomes | Offline |
| Are awards clustered below a threshold? | [nz-public-spend-audit](skills/nz-public-spend-audit/SKILL.md) | Local award rows, supplier captures, notices, bid lists or reconciled allocations, depending on mode | Offline |
| What does the original tender outcome say? | [gets-procurement-nz](skills/gets-procurement-nz/SKILL.md) | One tender ID or a targeted public search | Live |
| Did the company exist on the award date? | [companies-office-nz](skills/companies-office-nz/SKILL.md) | Company number or NZBN plus a dated public decision | Live |
| Which registered entity does this number identify? | [nzbn-register](skills/nzbn-register/SKILL.md) | Full NZ business number or a search term | Live |
| Do council figures match across the CSV and workbook? | [nz-local-government-data](skills/nz-local-government-data/SKILL.md) | September 2026 release of the council CSV and workbook | Local or live |

## Contract history for Australia and New Zealand

[Run the three offline checks](skills/nz-public-spend-audit/SKILL.md#contract-history). Check export coverage, compare successive full values in an AusTender notice chain or match two editions of the New Zealand GETS award table. Try the synthetic CSVs first. The examples include an overlapping export, an undated amendment, a quarter change and two revisions that cancel out in the total.

[Test missing and downward amendments](exchange/apet-amendments.md). Five synthetic APET-style examples show when a net increase can hide a decrease in the latest amendment. The checker reports missing numbers, preserves known differences and leaves individual changes unknown across gaps.

## International test cases

[Compare two synthetic procurement examples](https://github.com/tom19880509-star/.skills/tree/nz-explained/nz-explained/exchange) for Australia and Lithuania. Test whether an undated contract amendment changes a historical total or a one-to-many join creates a false cluster below a threshold. The examples include JSON, expected results and a standalone Python check. Both examples are included in the download.

## Start in one minute

Open a terminal in the extracted folder. Keep the folders together. With Python 3.10 or later, try either command on the invented records. The examples read local files and print JSON. There is no need to configure accounts.

~~~sh
s=skills/nz-public-spend-audit/scripts/audit_compare.py
python3 "$s" bands examples/awards.csv --suffix TPS
python3 "$s" history examples/captures.csv --as-of 2025-04-30
~~~

- **Award concentration** — the second band has three rows and two supplier labels. Its amount-weighted HHI is 0.555556. The two records with the same value and supplier have different titles. The script keeps both.
- **Historical records** — six tender IDs appear once in each release. Five pairs have usable NZ business numbers and one number differs. Re-run with `--as-of 2025-01-31`. The later release disappears from the comparison.
- **No coding required** — open the [field guide](FIELD-GUIDE.md). It explains what to compare by hand, where to find the source and which documents could resolve a discrepancy.

## What changed in this edition

The public spending skill now includes three Python tools for download coverage, notice history and award revisions, with instructions, attribution and offline tests. The ZIP also includes the international test cases. No live records are needed for these checks.

## Earlier additions

The previous edition added comparison bands on both sides of a threshold, all same-label and amount pairs within a chosen date window, a historical cutoff for supplier exports and a check for different captures of the same report. It included a [DuckDB calculation](examples/check.sql), test cases, alternative explanations and searchable documentation. Existing commands remain available.

## How to share a reproducible result

Include the edition, the exact question, source URL, report and retrieval dates, counts before and after exclusions, one locator and a plausible alternative explanation. Record what evidence would change the result. Leave out addresses, personal contact details, credentials, correspondence and unpublished records. A gap in an export cannot establish intent, the ultimate payee or a loss.

For a correction, include a small invented input with the expected and observed results. [The Colab issues](https://github.com/thecolab-ai/.skills/issues) are for its upstream tools. For this independent bundle, use the NZ Explained discussion in The Colab’s For Good group. The submission links below identify the contributions made to the upstream projects. This collection also includes community tools and independent local adaptations.

## Where to find the public code

Two NZ Explained contributions are available in The Colab’s shared NZ Skills repository. The first checks whether a supplier entry changes between two downloads. The second compares an Auckland Transport contract reference with the corresponding tender notices.

- [GETS supplier history](https://github.com/thecolab-ai/.skills/tree/main/skills/gets-supplier-history-nz) · [contribution](https://github.com/thecolab-ai/.skills/pull/489)
- [Auckland Transport award references](https://github.com/thecolab-ai/.skills/tree/main/skills/auckland-transport-award-references) · [reference fix](https://github.com/thecolab-ai/.skills/pull/497)
- [Council data comparison submitted to The For Good Project](https://github.com/thecolab-ai/the-for-good-project/pull/955)

Start with the two small examples below. They use fictional records and require no network access. The same commands work with your own files in the documented formats. For a real case, keep the original files and compare the period each file reports, as archive dates may differ.

## Run the two upstream examples

Use Python 3.10 or newer with the Pacific/Auckland time zone available. There are no Python package dependencies on systems with an IANA time-zone database. If your system lacks that database, install the Python tzdata package. Keep the lib and skills folders together. Run commands from the extracted folder.

~~~
g=skills/gets-supplier-history-nz
python3 "$g/scripts/cli.py" compare "$g/tests/fixtures/before.csv" "$g/tests/fixtures/after.csv" --json
d=skills/auckland-transport-award-references/tests/fixtures
python3 skills/auckland-transport-award-references/scripts/cli.py --register "$d/register.csv" --awards "$d/awards.csv" --notices "$d/notices.csv" --json
~~~

## Check the installation

~~~
python3 test_source_parsers.py -v
python3 skills/nz-public-spend-audit/scripts/test_audit_compare.py -v
python3 skills/companies-office-nz/scripts/test_award_history.py -v
python3 skills/gets-supplier-history-nz/scripts/smoke_test.py
python3 skills/auckland-transport-award-references/scripts/smoke_test.py
python3 skills/nz-public-spend-audit/scripts/test_open_checks.py -v
python3 skills/nz-public-spend-audit/scripts/screen.py --help
~~~

Tests that require the optional Cardinal or qsvlite executables will be skipped if those tools are absent. The tests cover exact threshold boundaries, reversals, a changed supplier label, incomplete bidder lists, repeated text and invalid local times.

The live lookups use read-only HTTP helpers. Run them with official sources only. Live results may change. Keep contact details from raw notices private. The audit script processes local files. This standalone edition does not require access to any account.

The [documentation contribution](https://github.com/thecolab-ai/.skills/pull/508) adds practical questions and worked examples to the two upstream skills. This edition includes those notes.

## Repeating a historical check

Use the [MBIE procurement data page](https://www.mbie.govt.nz/cross-government-functions/new-zealand-government-procurement-and-property/open-data) and retained editions of the same file. A current download alone cannot reproduce a historical comparison. For the January 2022 and October 2024 supplier comparison, match each tender reference (RFx ID) once per file. Require a complete, valid NZ business number on both sides. For changed numbers, look up the later company using the Companies Register skill and compare incorporation with the date on the original award notice. Keep other entity types separate. Check whether a profile edit or a changed legal entity could explain the difference. Only a payment record can confirm the payee.

## Optional independent check with qsv

[Download qsv 30.0.0](https://github.com/dathere/qsv/releases/tag/30.0.0) for your platform. Place the trusted qsvlite executable next to skills/nz-public-spend-audit/scripts/screen.py. The --at-before mode requires it. Add --qsv to --suppliers-before, --award-comments-before or --award-notices for an independent check. Both optional tools are distributed separately by their maintainers.

## Optional independent check with Cardinal

Download [Open Contracting Partnership's Cardinal 0.0.9](https://github.com/open-contracting/cardinal-rs/releases/tag/0.0.9) for a compatible platform. No binary is bundled. Put the trusted executable at skills/nz-public-spend-audit/scripts/cardinal/ocdscardinal. For reference, the macOS ARM release archive used in testing had SHA-256 1e9abb27bbb459c00fc0849bbf95e6afb226a08a2a9f5efcb95420f864ee9390. Other builds will have different hashes.

Repeat the tests above, then run the following to compare the engine against 11 upstream indicator examples.

~~~
python3 check_fixtures.py
~~~

With the executable present, the RFQ calculation requires an exact match between the Python screen and Cardinal R003. Without it, the output shows cardinal_crosscheck=false. The OCDS mode requires Cardinal.

## Attribution and reuse

- This is an independent compilation by NZ Explained. The two linked contributions, NZBN Register and their supporting library files are from [TheColabAI .skills](https://github.com/thecolab-ai/.skills/tree/61ddd1e9d810321638d4f116499ad10c63f52916). See [upstream MIT licence](LICENSE-TheColabAI). The NZBN helper was renamed to colab_nzfetch.py and its import adjusted to keep the two fetch helpers separate.
- NZ Explained added the spending screen, chronology checks, English instructions and portable examples. The standalone contract tests explicitly skip the repository-wide runner check when that runner is absent. For redistribution, keep the individual third-party notices. Contributions and independent checks are welcome.
- Three source CLIs are adaptations of [TheColabAI .skills](https://github.com/thecolab-ai/.skills/tree/ac5816109af5607020eed68143f6c65ee2003317). Each carries the upstream MIT licence. This standalone export has its own helper and guides. It does not replace the upstream repository.
- The Cardinal settings and [test examples](https://github.com/open-contracting/cardinal-rs/tree/0.0.9/tests/fixtures/indicators) carry Open Contracting Partnership's MIT notices in the cardinal and fixtures folders.
- The [bilingual index](skills/nz-public-spend-audit/references/ocp-2024-12.csv) adapts the English headings from Open Contracting Partnership's [December 2024 guide, pp. 24–96](https://www.open-contracting.org/wp-content/uploads/2024/12/OCP2024-RedFlagProcurement-1.pdf#page=24). NZ Explained added Chinese search labels, links and implementation notes. The index retains [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). In column four, 是 means supported by Cardinal 0.0.9 and 否 means manual review. Eleven of the 73 indicators have implementations in that release. Check data coverage before interpreting results.
