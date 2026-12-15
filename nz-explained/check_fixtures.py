"""Offline tests for the selected Cardinal 0.0.9 examples. See README.md."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent
exe = root / "skills/nz-public-spend-audit/scripts/cardinal/ocdscardinal"
if not exe.is_file():
    raise SystemExit("Install the optional Cardinal executable first. See README.md.")
examples = sorted((root / "fixtures").glob("R*.jsonl"))
if len(examples) != 11:
    raise SystemExit("Expected eleven examples")
with TemporaryDirectory() as temp:
    settings = Path(temp) / "example.ini"
    for example in examples:
        indicator = example.name[:4]
        settings.write_text(
            "no_price_comparison_procurement_methods = NPC\n"
            "[exclusions]\nprocurement_method_details = EXC\n"
            f"[{indicator}]\n" +
            ("minimum_contracting_processes = 1\n" if indicator == "R048" else ""),
            encoding="utf-8",
        )
        results = subprocess.check_output(
            [exe, "indicators", "-s", settings, "--no-meta", example], timeout=90
        )
        if json.loads(results) != json.loads(example.with_suffix(".expected").read_text(encoding="utf-8")):
            raise SystemExit(f"{indicator} differs from its expected result")
        print(indicator, "OK")
