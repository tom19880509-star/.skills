"""Read a local NZD CSV. Emit review candidates with record numbers, never loss estimates."""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from itertools import combinations
import json
import re


def read(filename, fields, *, allow_unpriced=False):
    with open(filename, encoding="utf-8-sig", newline="") as f:
        src = csv.DictReader(f)
        if not set(fields).issubset(src.fieldnames or []):
            raise ValueError("Required columns: " + ", ".join(fields))
        for index, row in enumerate(src, 1):
            try:
                if None in row or any(row[k] is None or (not row[k].strip() and not
                                      (allow_unpriced and k == "NZD")) for k in fields):
                    raise ValueError("missing field or extra column")
                raw = row["NZD"].strip()
                amount = Decimal(raw.replace(",", "")) if raw else None
                if amount is not None and (not amount.is_finite() or amount != amount.quantize(Decimal("0.01"))):
                    raise ValueError("not cents")
                row.update(record=index, amount=amount)
                if "created" in fields:
                    row["day"] = date.fromisoformat(row["created"])
                    row["year"] = int(row["FY"]) % 100
            except (ValueError, ArithmeticError) as err:
                raise ValueError(f"Check CSV record {index}: {err}") from err
            yield row


def buckets(rows, columns):
    out = defaultdict(list)
    for r in rows:
        out[tuple(r[k] for k in columns)].append(r)
    return out


def numbers(rows):
    return [r["record"] for r in rows]


def amount(rows):
    return format(sum((r["amount"] for r in rows), Decimal(0)), ".2f")


def repeated(rows, key):
    return [numbers(g) for g in buckets(rows, key).values() if len(g) > 1]


def parallel_awards(rows):
    """Same supplier, creation day and value, with at least two distinct full references."""
    return [numbers(g) for g in buckets(rows, ["supplier", "day", "amount"]).values()
            if len({r["ref"] for r in g}) > 1]


def repeated_title_prices(rows, days):
    """Keep exact short titles, distinct references and different amounts. No inferred scope."""
    return [dict(records=numbers([a, b]), days=(b["day"] - a["day"]).days)
            for group in buckets(rows, ["supplier", "description"]).values()
            for a, b in combinations(sorted(group, key=lambda r: r["day"]), 2)
            if a["ref"] != b["ref"] and a["amount"] != b["amount"]
            and (b["day"] - a["day"]).days <= min(30, days)]


def consecutive_at_refs(rows):
    """Pairs only for the short ATnnn series. Sequence does not establish a shared scope."""
    short = (r for r in rows if re.fullmatch(r"AT[0-9]+", r["ref"]))
    return [numbers((a, b)) for g in buckets(short, ["supplier", "day"]).values()
            for a, b in combinations(g, 2) if abs(int(a["ref"][2:]) - int(b["ref"][2:])) == 1]


def currency_labels(rows):
    """Check the printed supplier labels only. They need not be the accounting currencies."""
    marks, groups = defaultdict(list), defaultdict(list)
    for r in rows:
        match = re.fullmatch(r"(.+?)\s*\((NZD|EUR|AUD|USD|GBP|JPY|CAD|CNY|SGD|HKD)\)",
                             r["supplier"].strip(), re.I)
        if match:
            label = match[2].upper()
            marks[label].append(r["record"])
            key = r["ref"], r["description"], match[1].strip().casefold()
            groups[key].append((label, r["record"]))
    return dict(records_by_label=dict(marks),
                changed_label_same_scope=[[i for _, i in g] for g in groups.values()
                                          if len({label for label, _ in g}) > 1])


def interior_gaps(dates):
    """Months with no observed creation date between first and last observed month."""
    seen = {d.year * 12 + d.month - 1 for d in dates}
    if not seen:
        return []
    return [f"{i // 12:04d}-{i % 12 + 1:02d}"
            for i in range(min(seen), max(seen) + 1) if i not in seen]


def awards(path, suffix, limit, width, days, searches):
    rows = list(read(path, "FY page ref description supplier NZD created".split()))
    # Keep the verbatim source labels, including truncated names. Never silently merge.
    key = ["ref", "description", "supplier", "amount"]
    cohort = [r for r in rows if r["ref"].upper().endswith(suffix.upper())]
    below = [r for r in cohort if limit-width <= r["amount"] < limit]
    above = [r for r in cohort if limit <= r["amount"] < limit+width]
    other = [r for r in rows if not r["ref"].upper().endswith(suffix.upper())]
    exact = [r for r in rows if r["amount"] == 250000]
    walking = [r for r in cohort if
               re.search(r"\b(WALKING|CYCLING|CYCLEWAY|SHARED PATH)\b", r["description"], re.I)
               and re.search(r"\b(DETAILED DESIGNS?|DD)\b", r["description"], re.I)]
    # Keep the original sample reproducible. Additional title hits need a scope check.
    expanded = [r for r in cohort if r not in walking
                and re.search(r"\b(WALKING|CYCLING|CYCLEWAYS?|SHARED PATHS?|CYCLE|FOOTPATHS?)\b",
                              r["description"], re.I)
                and re.search(r"\b(DETAIL(?:ED)? DESIGNS?|DD)\b", r["description"], re.I)]
    bad = [r for r in rows if (r["day"].year + int(r["day"].month > 6)) % 100 != r["year"]]
    bad_ids = set(numbers(bad))
    watch, watch_cohort = {}, {}
    for expression in searches:
        pattern = re.compile(expression, re.I)
        watch[expression] = numbers([r for r in rows if pattern.search(r["description"])])
        # Preserve non-hits as controls. A title match is not proof of the same scope.
        groups = []
        for (supplier,), group in buckets(cohort, ["supplier"]).items():
            hits = [r for r in group if pattern.search(r["description"])]
            groups.append(dict(supplier=supplier, cohort_n=len(group),
                               cohort_low=sum(limit-width <= r["amount"] < limit for r in group),
                               matches=numbers(hits),
                               low=numbers([r for r in hits if limit-width <= r["amount"] < limit]),
                               high=numbers([r for r in hits if limit <= r["amount"] < limit+width])))
        watch_cohort[expression] = groups
    near_pairs = []
    for a,b in combinations([r for r in cohort if limit-2*width <= r["amount"] < limit
                             and r["record"] not in bad_ids], 2):
        gap = abs((a["day"]-b["day"]).days)
        if a["ref"] != b["ref"] and a["supplier"] == b["supplier"] and gap <= min(14,days):
            near_pairs.append(dict(records=numbers([a,b]), days=gap))
    # Candidate related scopes: a shared contiguous phrase; re-check the site and phase.
    phrases = defaultdict(list)
    excluded = re.compile(r"\b(MASTER PO|MASTER SERVICES AGREEMENT)\b", re.I)
    for r in rows:
        if r["record"] in bad_ids or excluded.search(r["description"]):
            continue
        tokens = re.findall(r"\w+", r["description"].upper())
        for p in dict.fromkeys(zip(tokens, tokens[1:], tokens[2:], tokens[3:])):
            phrases[p].append(r)
    pairs = {}
    for phrase, group in phrases.items():
        for a, b in combinations(group, 2):
            if a["ref"] == b["ref"] or abs((a["day"] - b["day"]).days) > days:
                continue
            pair = a["record"], b["record"]
            if pair not in pairs:
                pairs[pair] = dict(records=pair, words=" ".join(phrase),
                                   same_supplier=a["supplier"] == b["supplier"],
                                   both_near=a in below and b in below)
    return dict(kind="award_rows_not_payments", records=len(rows), fy_end="June",
                check_supplier_currency_labels=currency_labels(rows),
                counts_by_fy=Counter(r["FY"] for r in rows),
                check_absent_months=interior_gaps(r["day"] for r in rows if r["record"] not in bad_ids),
                check_dates=numbers(bad), exact_four=repeated(rows, key),
                exact_five=repeated(rows, key + ["day"]),
                same_ref_value_changed_text=[
                    numbers(g) for g in buckets(rows, ["ref", "amount"]).values()
                    if len({(r["description"], r["supplier"]) for r in g}) > 1],
                same_day_value_distinct_refs=parallel_awards(r for r in rows if r["record"] not in bad_ids),
                same_title_other_price_30d=repeated_title_prices(
                    (r for r in rows if r["record"] not in bad_ids), days),
                consecutive_at_refs=consecutive_at_refs(r for r in rows if r["record"] not in bad_ids),
                same_day_title_different_supplier=[
                    numbers(g) for g in buckets((r for r in rows if r["record"] not in bad_ids),
                                                ["day", "description"]).values()
                    if len({r["supplier"] for r in g}) > 1 and len({r["ref"] for r in g}) > 1],
                exact_250000=numbers(exact),
                master_po_250000=numbers([r for r in exact if re.search(r"\bMASTER PO\b", r["description"], re.I)]),
                cohort_master_po_250000=numbers([r for r in exact if r in cohort and re.search(r"\bMASTER PO\b", r["description"], re.I)]),
                cohort=suffix, cohort_n=len(cohort), limit=limit, width=width,
                cohort_distinct_refs=len({r["ref"] for r in cohort}),
                cohort_ref_title_changes=[numbers(g) for g in buckets(cohort, ["ref"]).values()
                                          if len({r["description"] for r in g}) > 1],
                other_bands=[sum(limit-width <= r["amount"] < limit for r in other),
                             sum(limit <= r["amount"] < limit+width for r in other)],
                watch=watch, watch_cohort=watch_cohort, nearby_orders=near_pairs,
                low=numbers(below), low_nzd=amount(below), high=numbers(above),
                low_by_supplier=Counter(r["supplier"] for r in below),
                scope_keywords=numbers(walking), scope_nzd=amount(walking),
                scope_and_low=numbers([r for r in walking if r in below]),
                scope_extra=numbers(expanded), scope_extra_nzd=amount(expanded),
                scope_extra_and_low=numbers([r for r in expanded if r in below]),
                window_days=days, phrase_pairs=list(pairs.values()))


def contract_periods(path):
    """One row per distinct contract. Dates describe disclosures, not days worked."""
    fields = "contract supplier description NZD start expiry".split()
    rows = list(read(path, fields, allow_unpriced=True))
    if len({r["contract"].strip() for r in rows}) != len(rows):
        raise ValueError("Repeated contract ID: reconcile report versions before comparing periods")
    for r in rows:
        try:
            r["first"], r["last"] = date.fromisoformat(r["start"]), date.fromisoformat(r["expiry"])
            if r["last"] < r["first"]:
                raise ValueError("expiry before start")
        except ValueError as exc:
            raise ValueError(f"Check dates in CSV record {r['record']}") from exc
        r["words"] = tuple(re.findall(r"[^\W_]+", r["description"].casefold()))
        # The printed dollar sign alone cannot resolve currency. Keep flagged rows for review.
        r["check_fx"] = bool(re.search(r"\b(?:USD|AUD|EUR|GBP|JPY|CNY|CAD|CHF|SGD|HKD)\b|(?:US|AU)\$",
                                       r["description"], re.I))
        match = re.search(r"QUOTE\s*(?:NUMBER\s*|#\s*)?([A-Z]+-?\d+[A-Z0-9]*(?:\s*-\s*\d+[A-Z0-9]*)*)",
                          r["description"].upper())
        r["quote_key"] = re.sub(r"[^A-Z0-9]", "", match[1]) if match else None
    priced = [r for r in rows if not r["check_fx"] and r["amount"] is not None and r["amount"] > 0]
    quotes = [r for r in rows if r["quote_key"]]
    quote_hits = [dict(quote_key=g[0]["quote_key"], records=numbers(g),
                       contracts=[r["contract"] for r in g])
                  for g in buckets(quotes, ["supplier", "quote_key"]).values() if len(g) > 1]
    title_hits = [dict(records=numbers([a, b]), contracts=[a["contract"], b["contract"]])
                  for group in buckets(priced, ["supplier", "description"]).values()
                  for a, b in combinations(group, 2)
                  if a["amount"] != b["amount"] and max(a["first"], b["first"]) <= min(a["last"], b["last"])]
    pairs = []
    for group in buckets(priced, ["supplier", "amount"]).values():
        for a, b in combinations(sorted(group, key=lambda x: x["first"]), 2):
            days = (min(a["last"], b["last"]) - b["first"]).days + 1
            pairs.append(dict(records=numbers((a, b)), contracts=[a["contract"], b["contract"]],
                              start_gap_days=(b["first"] - a["first"]).days,
                              overlap_calendar_days=max(days, 0), same_expiry=a["last"] == b["last"],
                              same_title=a["description"] == b["description"],
                              same_tokens=bool(a["words"]) and a["words"] == b["words"]))
    return dict(kind="award_periods_not_performance", records=len(rows), priced_positive=len(priced),
                currency_review=numbers([r for r in rows if r["check_fx"]]),
                unpriced=numbers([r for r in rows if r["amount"] is None and not r["check_fx"]]),
                quote_records=numbers(quotes), supplier_quote_groups=quote_hits,
                same_title_other_price_overlap=title_hits,
                nonpositive=numbers([r for r in rows if r["amount"] is not None and r["amount"] <= 0]),
                supplier_amount_pairs=pairs)


def settlement(path):
    # Each row allocates one signed, settled movement to one invoice line and atomic unit.
    rows = list(read(path, "posting supplier invoice unit NZD".split()))
    if len(set(r["posting"] for r in rows)) != len(rows):
        raise ValueError("Duplicate allocation ID: reconcile overlapping extracts first")
    by_unit = defaultdict(list)
    for (unit, supplier, invoice), group in buckets(rows, ["unit", "supplier", "invoice"]).items():
        by_unit[unit].append(dict(net=amount(group), records=numbers(group)))
    return dict(kind="settled_allocations_only", records=len(rows), net_nzd=amount(rows),
                multiple_positive_claims=[g for g in by_unit.values()
                                          if sum(Decimal(v["net"]) > 0 for v in g) > 1],
                unresolved_credits=[v for g in by_unit.values() for v in g if Decimal(v["net"]) < 0],
                zero_net_groups=sum(Decimal(v["net"]) == 0 for g in by_unit.values() for v in g))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--settled", action="store_true")
    mode.add_argument("--periods", action="store_true", help="Compare distinct contracts by published date range")
    mode.add_argument("--award-comments-before", metavar="EARLIER_CSV", help="Compare comment availability for the same award status and RFx")
    mode.add_argument("--award-notices", action="store_true", help="Check one MBIE award table for possible disclosure inconsistencies")
    parser.add_argument("--gets-details", help="Optional public GETS tender JSON for --award-notices")
    mode.add_argument("--rfq", action="store_true", help="Cross-check verified GETS publication times with Cardinal R003")
    mode.add_argument("--suppliers-before", metavar="EARLIER_CSV", help="Compare two MBIE GETS supplier snapshots")
    mode.add_argument("--at-before", metavar="EARLIER_CSV", help="Compare AT amounts separately for single rows and repeated contract/supplier groups with qsvlite")
    parser.add_argument("--qsv", action="store_true", help="Cross-check --suppliers-before or either award mode IDs with local qsvlite")
    mode.add_argument("--bids", action="store_true", help="Complete bid rosters only, including losing bidders")
    mode.add_argument("--clauses", action="store_true", help="Find shared wording with document, page and template controls")
    mode.add_argument("--ocds", action="store_true", help="Cardinal coverage and indicators on compiled OCDS JSONL")
    parser.add_argument("--suffix", default="TPS")
    parser.add_argument("--limit", type=int, default=300000)
    parser.add_argument("--width", type=int, default=5000)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--match", action="append", default=[],
                        help="Additional title regex to watch across all rows. Repeat as needed.")
    opt = parser.parse_args()
    if opt.gets_details and not opt.award_notices:
        parser.error("--gets-details requires --award-notices")
    if opt.qsv and not (opt.award_notices or opt.award_comments_before or opt.suppliers_before):
        parser.error("--qsv requires --suppliers-before, --award-comments-before or --award-notices")
    if opt.width <= 0 or opt.limit <= 0 or opt.days < 0:
        parser.error("limit and width must be positive, days must be non-negative")
    if opt.award_comments_before or opt.award_notices or opt.rfq or opt.suppliers_before or opt.at_before or opt.bids or opt.ocds or opt.clauses:
        import open_checks
        try:
            if (opt.at_before or opt.qsv) and not open_checks.QSV.is_file():
                parser.error("Install optional qsvlite next to screen.py. See README.md.")
            if opt.award_comments_before:
                result = open_checks.award_comment_changes(opt.award_comments_before, opt.csv, qsv=opt.qsv)
            elif opt.award_notices:
                result = open_checks.award_notices(opt.csv, opt.gets_details, opt.qsv)
            elif opt.suppliers_before:
                result = open_checks.supplier_versions(opt.suppliers_before, opt.csv, qsv=opt.qsv)
            elif opt.at_before:
                result = open_checks.at_values(opt.at_before, opt.csv)
            elif opt.rfq:
                result = open_checks.rfq(opt.csv)
            elif opt.bids:
                result = open_checks.bids(opt.csv)
            elif opt.clauses:
                result = open_checks.clauses(opt.csv)
            else:
                result = open_checks.ocds(opt.csv)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
    elif opt.periods:
        result = contract_periods(opt.csv)
    elif opt.settled:
        result = settlement(opt.csv)
    else:
        result = awards(opt.csv, opt.suffix, opt.limit, opt.width, opt.days, opt.match)
    print(json.dumps(result, ensure_ascii=False, indent=2))

