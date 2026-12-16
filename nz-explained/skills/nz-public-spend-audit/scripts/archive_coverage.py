"""Check recorded inclusive download windows, independent of notice dates.

Supply one CSV per dataset, filter and date basis. Record successfully saved
responses only. A verified empty export can cover a day. A failed query cannot.
"""
import argparse
from collections import defaultdict
import csv
from datetime import date
from hashlib import sha256
import io
import json
from pathlib import Path
import re


def ordinal(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(value).toordinal()


def check(text, start, end):
    first, last = ordinal(start), ordinal(end)
    if first > last:
        raise ValueError("Expected start <= end")
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, []) != ["source", "start", "end", "rows", "cap"]:
        raise ValueError("Expected header source,start,end,rows,cap")
    coverage = defaultdict(list)
    names, capped, unknown, outside = set(), [], [], []
    for n, row in enumerate(reader, 2):
        if len(row) != 5:
            raise ValueError(f"Expected five fields in record {n}")
        source, a, b, rows, cap = row
        a, b = ordinal(a), ordinal(b)
        if not source.strip() or source != source.strip() or source in names or a > b:
            raise ValueError(f"Check source ID and range in record {n}")
        names.add(source)
        if not re.fullmatch(r"[0-9]+", rows) or (cap and not re.fullmatch(r"[1-9][0-9]*", cap)):
            raise ValueError(f"Check row count or cap in record {n}")
        if a < first or b > last:
            outside.append(source)
        if max(first, a) > min(last, b):
            continue
        if not cap:
            unknown.append(source)
        elif int(rows) >= int(cap):
            capped.append(source)
        for day in range(max(first, a), min(last, b)+1):
            coverage[day].append(source)
    gaps, overlap = [], {}
    for day in range(first, last+1):
        stamp = date.fromordinal(day).isoformat()
        if day not in coverage:
            gaps.append(stamp)
        elif len(coverage[day]) > 1:
            overlap[stamp] = sorted(coverage[day])
    return dict(kind="declared_query_windows_only", start=start, end=end, files=len(names),
                expected_days=last-first+1, covered_days=len(coverage), missing=gaps, overlap=overlap,
                outside_range=sorted(outside), at_or_over_cap=sorted(capped), cap_unspecified=sorted(unknown))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("windows", type=Path)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args = parser.parse_args()
    try:
        raw = args.windows.read_bytes()
        result = check(raw.decode("utf-8-sig"), args.start, args.end)
        print(json.dumps(dict(input_sha256=sha256(raw).hexdigest(), **result), indent=2, ensure_ascii=False))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
