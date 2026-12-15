---
name: gets-procurement-nz
description: "Read New Zealand GETS tenders, check RFx IDs, separate notice text from later outcomes and locate historical award data."
license: MIT
---

# GETS notices

Run from the extracted folder. Use the numeric ID on the [original notice](https://www.gets.govt.nz/QLDC/ExternalTenderDetails.htm?id=31321070).

~~~
g=skills/gets-procurement-nz/scripts/cli.py
python3 "$g" tender get 31321070 --json > notice.json
python3 skills/nz-public-spend-audit/scripts/screen.py --rfq notice.json
python3 "$g" awards --agency "Auckland Transport" --pages 3 --json
python3 "$g" tenders list --keyword wastewater --json
python3 "$g" datasets sources --json
~~~

Record the version and publication times. Use the overview for analysis of tender wording. Check amendments before assuming the page represents the original conditions. Limited results cover only the requested pages. A single named supplier provides no count of losing bidders. Remove contact information before sharing any raw response.
