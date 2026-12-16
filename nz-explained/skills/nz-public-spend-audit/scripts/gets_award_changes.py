"""Compare two original UTF-8 GETS award notices CSVs, earlier report first.

Record numbers include the header and empty records. Only matching Awarded rows
with the same five notice fields enter totals. Zero is a displayed field and
may mean an amount was undisclosed. Changes do not establish spending or the
publication date of a correction. No network access or third-party dependencies.
"""
import argparse
from collections import Counter
import csv
from datetime import date
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
import re

IDENTITY = ("Posting Agency", "Title", "Reference Number", "Open Date", "Close Date")
REQUIRED = (*IDENTITY, "RFx ID", "Award Type", "Awarded Date", "Awarded Amount", "Report Date")


def day(raw):
    """Accept fixed-width year-first dates only. Never infer slash order."""
    if not raw.strip():
        return None, "blank"
    if "/" in raw:
        return None, "unverified_slash"
    if re.fullmatch(r"[0-9]{8}|[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        s = raw.replace("-", "")
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:])), None
        except ValueError:
            pass
    return None, "invalid"


def load(path):
    raw = Path(path).read_bytes()
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    names = [s.strip() for s in next(reader, [])]  # MBIE's 'Awarded Date ' has a trailing space.
    if len(set(names)) != len(names) or not set(REQUIRED) <= set(names):
        raise ValueError("Check missing or duplicate GETS award headers")
    rows, reports, statuses, blanks = {}, set(), Counter(), 0
    for n, cells in enumerate(reader, 2):
        if not any(cells):
            blanks += 1
            continue
        if len(cells) != len(names):
            raise ValueError(f"Wrong field count at record {n}")
        row = dict(zip(names, cells))
        ref, status = row["RFx ID"], row["Award Type"]
        if not re.fullmatch("[0-9]+", ref) or status not in ("Awarded", "Not Awarded"):
            raise ValueError(f"Invalid RFx ID or award status at record {n}")
        if ref in rows:
            raise ValueError(f"Duplicate RFx ID {ref} at records {rows[ref]['record']} and {n}")
        stamp, error = day(row["Report Date"])
        if error:
            raise ValueError(f"Report Date {error} at record {n}")
        reports.add(stamp)
        statuses[status] += 1
        rows[ref] = dict(record=n, **{k: row[k] for k in REQUIRED})
    if len(reports) != 1:
        raise ValueError("Require a single nonempty Report Date per file")
    return rows, dict(report=reports.pop().isoformat(), sha256=sha256(raw).hexdigest(),
                      rows=len(rows), empty_records=blanks, statuses=statuses)


def quarter(d):
    return f"{d.year:04}-Q{(d.month - 1) // 3 + 1}"


def totals(deltas):
    return dict(compared=len(deltas), changed=len(deltas)-deltas.count(0),
                increased=sum(d > 0 for d in deltas),
                decreased=sum(d < 0 for d in deltas), unchanged=deltas.count(0),
                net=str(sum(deltas)) if deltas else None,
                absolute=str(sum(map(abs, deltas))) if deltas else None)


def compare(before, after):
    a, old = load(before)
    b, new = load(after)
    if old["report"] >= new["report"]:
        raise ValueError("Require distinct report dates, earlier first")
    shared = a.keys() & b.keys()
    matched = both = dates = moved = crossed = 0
    changes, review, flips, conflicts = [], [], [], []
    problems, deltas, positive = Counter(), [], []
    for ref in sorted(shared):
        pair = a[ref], b[ref]
        statuses = [r["Award Type"] for r in pair]
        where = dict(rfx=ref, records=[r["record"] for r in pair])
        if statuses[0] != statuses[1]:
            flips.append(dict(**where, statuses=statuses))
            continue
        if statuses[0] != "Awarded":
            continue
        both += 1
        different = [k for k in IDENTITY if a[ref][k] != b[ref][k]]
        missing = [k for k in IDENTITY if k != "Reference Number" and any(not r[k].strip() for r in pair)]
        if different or missing:
            conflicts.append(dict(**where, changed_fields=different, missing_fields=missing,
                                  before=a[ref], after=b[ref]))
            continue
        matched += 1
        ds, amounts, issues = [], [], []
        for side, r in zip(("before", "after"), pair):
            d, error = day(r["Awarded Date"])
            if d and d > day(r["Report Date"])[0]:
                d, error = None, "after_report"
            if error:
                issues.append(f"{side}_date_{error}")
            ds.append(d)
            raw = r["Awarded Amount"]
            if re.fullmatch(r"[0-9]{1,18}(?:[.][0-9]{1,2})?", raw):
                amounts.append(Decimal(raw))
            else:
                issues.append(side + ("_amount_invalid" if raw.strip() else "_amount_blank"))
        problems.update(issues)
        delta = date_changed = cross = None
        if None not in ds:
            dates += 1
            date_changed = ds[0] != ds[1]
            cross = quarter(ds[0]) != quarter(ds[1])
            moved += date_changed
            crossed += cross
        if len(amounts) == 2:
            delta = amounts[1] - amounts[0]
            deltas.append(delta)
            if min(amounts) > 0:
                positive.append(delta)
        if issues or date_changed or delta:
            item = dict(**where, before=a[ref], after=b[ref], issues=issues,
                        quarters=[quarter(d) if d else None for d in ds],
                        date_changed=date_changed, cross_calendar_quarter=cross,
                        delta=str(delta) if delta is not None else None)
            (changes if date_changed or delta else review).append(item)
    return dict(kind="GETS_award_fields_not_payments", before=old, after=new,
                shared=len(shared), earlier_only=len(a)-len(shared), later_only=len(b)-len(shared),
                status_changes=flips, both_awarded=both, both_not_awarded=len(shared)-len(flips)-both,
                identity_review=conflicts, matched=matched,
                date_pairs=dates, date_unavailable=matched-dates, date_changes=moved,
                cross_calendar_quarter=crossed, amount_unavailable=matched-len(deltas),
                displayed_amount_deltas=totals(deltas), both_positive_deltas=totals(positive),
                zero_in_either=len(deltas)-len(positive), issue_counts=problems,
                changes=changes, review_without_confirmed_change=review)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.before, args.after), indent=2, ensure_ascii=False))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
