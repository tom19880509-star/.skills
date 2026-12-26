"""Reconstruct dated AusTender notice histories from a single AUD archive.

Accept normalised JSON or an APET master CSV. Dates are inclusive calendar
days in a single reporting convention. Keep original files for review.
observed_intervals separates the signed difference between two totals
from the part attributable to a single numbered amendment.
"""
import argparse
import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
import re

COLUMNS = ("CN ID", "Parent CN ID", "Publish Date", "Amendment Publish Date", "Value", "Source File")


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"Expected YYYY-MM-DD, got {value!r}")
    return date.fromisoformat(value).isoformat()


def master(text, observed_on):
    stamp = day(observed_on)
    rows = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    if not set(COLUMNS) <= set(rows.fieldnames or ()) or len(set(rows.fieldnames)) != len(rows.fieldnames):
        raise ValueError("Expected distinct columns in APET austender_master.csv, including " + ", ".join(COLUMNS))
    for i, row in enumerate(rows, 2):
        if None in row or None in row.values():
            raise ValueError(f"Malformed master record {i}")
        notice, parent, original, amendment, value, source = (row[k] for k in COLUMNS)
        yield dict(notice=notice, parent=parent or None, original_published=original,
                   amendment_published=amendment or None, captured=stamp, source=source, whole_value=value)


def read(path, observed_on=None):
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8-sig")
    if Path(path).suffix.lower() == ".csv":
        rows = list(master(text, observed_on))
    else:
        if observed_on is not None:
            raise ValueError("Use per-observation capture dates in JSON")
        data = json.loads(text, parse_float=Decimal)
        if not isinstance(data, dict) or data.get("currency") != "AUD":
            raise ValueError("Expected one AUD archive")
        rows = data.get("observations")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of observations")
    return rows, sha256(raw).hexdigest()


def normalise(row):
    if not isinstance(row, dict) or row.get("currency", "AUD") != "AUD":
        raise ValueError("Expected an AUD observation")
    notice, parent, source = row["notice"], row["parent"], row["source"]
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Source required")
    if not isinstance(notice, str) or not re.fullmatch(r"CN[0-9]+(?:-A[1-9][0-9]*)?", notice):
        raise ValueError(f"Unsupported CN ID {notice!r}")
    root, _, number = notice.partition("-A")
    if parent != (root if number else None):
        raise ValueError(f"Check Parent CN ID for {notice}")
    original = day(row["original_published"])
    amendment = row["amendment_published"]
    if not number and amendment is not None:
        raise ValueError(f"Unexpected amendment date on {notice}")
    published = day(amendment) if amendment is not None else (None if number else original)
    if original > row["captured"] or (published and not original <= published <= row["captured"]):
        raise ValueError(f"Inconsistent chronology for {notice}")
    value = str(row["whole_value"])
    if not re.fullmatch(r"[0-9]{1,18}(?:[.][0-9]{1,2})?", value):
        raise ValueError(f"Check whole AUD amount for {notice}")
    return root, notice, (original, published, Decimal(value))


def sequence(notice):
    return int(notice.partition("-A")[2] or "0")


def captured_gaps(root, group):
    """Number gaps in the captured archive, independent of publication cutoff.

    Count an undated notice as present. Report compact ranges, never dates
    or amounts for missing notices. Missing originals have a separate flag.
    """
    numbers = sorted({0} | {sequence(key) for key in group})
    return [dict(first_missing=f"{root}-A{a+1}", last_missing=f"{root}-A{b-1}",
                 missing_count=b-a-1)
            for a, b in zip(numbers, numbers[1:]) if b > a+1]


def intervals(versions, later, issues):
    """Only a forward numbering gap is safe to describe by its endpoints."""
    if issues - {"gap_or_order"} or len(versions) < 2:
        return []
    numbers = [sequence(v["notice"]) for v in versions]
    if numbers[0] != 0 or any(a >= b for a, b in zip(numbers, numbers[1:])):
        return []
    # A skipped number actually dated after our last endpoint contradicts
    # numeric order. Never use a later amount to fill an earlier period.
    if any(sequence(v["notice"]) <= numbers[-1] for v in later):
        return []
    result = []
    for i, (prev, cur) in enumerate(zip(versions, versions[1:]), 1):
        missing = numbers[i] - numbers[i-1] - 1
        delta = Decimal(cur["value"]) - Decimal(prev["value"])
        change = f"{delta:.2f}"
        result.append(dict(previous=prev["notice"], notice=cur["notice"],
                           from_published=prev["published"], published=cur["published"],
                           status="gap" if missing else "consecutive", missing_count=missing,
                           observed_change=change, amendment_change=None if missing else change,
                           direction="increase" if delta > 0 else "decrease" if delta < 0 else "unchanged"))
    return result


def history(root, group, cutoff):
    issues, versions, undated, later = set(), [], [], []
    for notice, variants in sorted(group.items()):
        if len(variants) != 1:
            issues.add("conflicting_observations")
        for (original, published, value), evidence in variants.items():
            item = dict(notice=notice, original_published=original, published=published,
                        value=f"{value:.2f}", evidence=sorted(evidence, key=lambda x: (x["captured"], x["source"], x["record"])))
            if not published:
                undated.append(item)
            elif published > cutoff:
                later.append(item)
            else:
                versions.append(item)
    versions.sort(key=lambda x: (x["published"], x["notice"]))  # Display order only.
    if root not in group:
        issues.add("missing_original")
    if len({v["original_published"] for v in versions + later + undated}) != 1:
        issues.add("inconsistent_original_dates")
    if len({v["published"] for v in versions}) != len(versions):
        issues.add("same_day_versions")
    for n, item in enumerate(versions):
        if item["notice"] != (root if n == 0 else f"{root}-A{n}"):
            issues.add("gap_or_order")
    latest = versions[-1] if versions and not issues else None
    if undated:
        issues.add("undated_amendment")
    steps = intervals(versions, later, issues)
    # Preserve the original all-or-nothing series for existing consumers.
    deltas = [] if issues else [
        dict(previous=s["previous"], notice=s["notice"], published=s["published"],
             change=s["amendment_change"], direction=s["direction"]) for s in steps
    ]
    return dict(root=root, review=sorted(issues), latest_dated=latest["notice"] if latest else None,
                dated_value=latest["value"] if latest else None, dated_versions=versions,
                undated=undated, published_later=later, observed_changes=deltas,
                observed_intervals=steps, captured_gaps=captured_gaps(root, group))


def analyse(rows, published_by, captured_by, first_record=1):
    cutoff, capture = day(published_by), day(captured_by)
    groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    excluded = 0
    for i, row in enumerate(rows, first_record):
        try:
            if day(row["captured"]) > capture:
                excluded += 1
                continue
            root, notice, key = normalise(row)
            groups[root][notice][key].append(dict(record=i, captured=row["captured"], source=row["source"]))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Record {i}: {error}") from error
    return dict(kind="AUD_notice_values_not_payments", published_by=cutoff, captured_by=capture,
                capture_cutoff_before_publication_cutoff=capture < cutoff, observations=len(rows),
                excluded_later_captures=excluded,
                contracts=[history(root, group, cutoff) for root, group in sorted(groups.items())])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--published-by", required=True)
    parser.add_argument("--captured-by", required=True)
    parser.add_argument("--observed-on", help="Required for CSV. Date this master snapshot was obtained.")
    args = parser.parse_args()
    try:
        rows, digest = read(args.input, args.observed_on)
        out = analyse(rows, args.published_by, args.captured_by, 2 if args.observed_on else 1)
        print(json.dumps(dict(input_sha256=digest, **out), indent=2, ensure_ascii=False))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
