"""Run the two synthetic procurement examples offline with Python 3.10+."""
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path


def read(name):
    return json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))


def snapshot(rows, published_by, captured_by):
    """One root, replacement values, ISO calendar days, inclusive cutoffs."""
    publication, capture = map(date.fromisoformat, (published_by, captured_by))
    versions = {}
    sources = defaultdict(set)
    observed = [r for r in rows if date.fromisoformat(r["captured"]) <= capture]
    if len({r["parent"] or r["notice"] for r in observed}) > 1:
        raise ValueError("This example takes one root at a time")
    for row in observed:
        key = row["notice"]
        stamp = row["amendment_published"] if row["parent"] else row["original_published"]
        value = row["whole_value"]
        version = (date.fromisoformat(stamp) if stamp else None, value)
        if value is None or versions.setdefault(key, version) != version:
            raise ValueError(f"Missing value or conflicting sources for {key}")
        sources[key].add(row["source"])
    undated = sorted(k for k, (day, _) in versions.items() if day is None)
    dated = {k: day for k, (day, _) in versions.items() if day and day <= publication}
    latest = max(dated.values(), default=None)
    candidates = [k for k in dated if dated[k] == latest]
    if len(candidates) > 1:
        raise ValueError("Tied publication dates need verified version order")
    chosen = next(iter(candidates), None)
    return dict(observations=len(observed), dated_versions_in_scope=len(dated),
                latest_dated=chosen, value=versions[chosen][1] if chosen else None,
                sources=sorted(sources.get(chosen, ())), undated=undated)


def bands(data):
    """Compare estimates before any contract join. Show two deliberate errors."""
    threshold, width = map(Decimal, (data["boundary_eur"], data["width_eur"]))
    buyer = [r for r in data["procurements"] if r["jarKodas"] == data["buyer"]]
    scope = [r for r in buyer if r["saltinis"] == data["source"]]
    linked = defaultdict(list)
    for c in data["linked_contracts"]:
        linked[(c["saltinis"], c["pirkimoNumeris"])].append(Decimal(c["signed_eur"]))
    buckets = {"below": [], "at_or_above": [], "outside": []}
    seen = set()
    missing = join_extra = fill_extra = 0
    for r in scope:
        key = (r["saltinis"], r["pirkimoNumeris"])
        if key in seen:
            raise ValueError(f"Repeated procurement key {key}")
        seen.add(key)
        signed = linked[key]
        if r["numatomaVerteEUR"] is None:
            missing += 1
            # Bad shortcut 1: use a single signed value as an absent estimate.
            if len(signed) == 1 and threshold - width <= signed[0] < threshold:
                fill_extra += 1
            continue
        amount = Decimal(r["numatomaVerteEUR"])
        if threshold - width <= amount < threshold:
            bucket = "below"
            # Bad shortcut 2: count joined rows when there are several contracts.
            join_extra += max(0, len(signed) - 1)
        elif threshold <= amount < threshold + width:
            bucket = "at_or_above"
        else:
            bucket = "outside"
        buckets[bucket].append(key[1])
    for values in buckets.values():
        values.sort()
    return dict(buyer_rows=len(buyer), source_excluded=len(buyer)-len(scope),
                in_scope=len(scope), usable=len(scope)-missing, missing=missing,
                bad_join_below_count=len(buckets["below"])+join_extra,
                bad_fill_below_count=len(buckets["below"])+fill_extra,
                both_errors_below_count=len(buckets["below"])+join_extra+fill_extra, **buckets)


def fallback_control(rows, published_by, captured_by):
    """Deliberate counterexample. Fall back to the original day, then sort by ID."""
    dated = [(r["amendment_published"] or r["original_published"], r["notice"], r["whole_value"])
             for r in rows if r["captured"] <= captured_by]
    return max(v for v in dated if v[0] <= published_by)[2]


def check(actual, expected):
    if actual != expected:
        raise ValueError(f"Expected {expected}, got {actual}")


def main():
    au = read("australian-notices.json")
    for case in au["checks"]:
        dates = case["published_by"], case["captured_by"]
        actual = snapshot(au["observations"], *dates)
        check(actual, case["expected"])
        check(snapshot(au["observations"][::-1], *dates), actual)
        control = fallback_control(au["observations"], *dates)
        check(control, case["control_fallback_value"])
        print("AU", *dates, json.dumps(actual, sort_keys=True), "fallback", control)
    lt = read("lithuanian-estimates.json")
    actual = bands(lt)
    check(actual, lt["expected"])
    check(bands(dict(lt, procurements=lt["procurements"][::-1])), actual)
    print("LT", json.dumps(actual, sort_keys=True))
    print("PASS including reversed input order")


if __name__ == "__main__":
    main()
