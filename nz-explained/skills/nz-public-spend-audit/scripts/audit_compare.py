"""Compare award bands and archived GETS releases. Local files only, no payment inference."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

from screen import currency_labels, read
from open_checks import suppliers


def distribution(rows):
    amounts = defaultdict(Decimal)
    labels = Counter()
    for row in rows:
        labels[row["supplier"]] += 1
        amounts[row["supplier"]] += row["amount"]
    total = sum(amounts.values(), Decimal(0))
    shares = [v / total for v in amounts.values()] if total else []
    return dict(rows=len(rows), distinct_refs=len({r["ref"] for r in rows}), labels=len(labels),
                rows_per_label=sorted(labels.values(), reverse=True), displayed_nzd=str(total),
                top_amount_share=round(float(max(shares)), 6) if shares else None,
                hhi=round(float(sum(x*x for x in shares)), 6) if shares else None)


def bands(path, suffix, limit=300000, width=5000, days=31):
    """The HHI unit is the published label, never an inferred parent or beneficial owner."""
    if not suffix.strip() or width <= 0 or limit < 2*width or days < 0:
        raise ValueError("Use a suffix, positive width, limit >= 2 x width and non-negative days")
    rows = list(read(path, "FY page ref description supplier NZD created".split()))
    cohort = [r for r in rows if r["ref"].upper().endswith(suffix.upper())]
    marked = currency_labels(cohort)["records_by_label"]
    fx = {n for k, ns in marked.items() if k != "NZD" for n in ns}
    skipped = defaultdict(list)
    by_fy = defaultdict(list)
    by_key = defaultdict(list)
    for r in cohort:
        d = r["day"]
        fy = d.year + int(d.month > 6)
        if int(r["FY"]) not in (fy, fy % 100):
            reason = "check_fy"
        elif r["record"] in fx:
            reason = "check_currency"
        elif r["amount"] <= 0:
            reason = "nonpositive"
        elif r["supplier"].strip().upper() in ("N/A", "NULL", "-", "UNKNOWN"):
            reason = "placeholder"
        else:
            by_fy[fy].append(r)
            by_key[r["supplier"], r["amount"]].append(r)
            continue
        skipped[reason].append(r["record"])

    def compare(group):
        return dict(all_rows=distribution(group), bands=[
            dict(start_inclusive=lo, end_exclusive=lo+width,
                 **distribution([r for r in group if lo <= r["amount"] < lo+width]))
            for lo in range(limit-2*width, limit+2*width, width)])

    pairs = []
    for group in by_key.values():
        group.sort(key=lambda r:(r["day"], r["record"]))
        for i, a in enumerate(group):
            for j in range(i+1, len(group)):
                b = group[j]
                gap = (b["day"]-a["day"]).days
                if gap > days:
                    break
                pairs.append(dict(records=[a["record"], b["record"]], refs=[a["ref"], b["ref"]],
                                  pages=[a["page"],b["page"]], dates=[a["created"],b["created"]],
                                  gap_days=gap, same_ref=a["ref"]==b["ref"],
                                  same_title=a["description"]==b["description"]))
    kept = [r for group in by_fy.values() for r in group]
    return dict(kind="displayed_award_rows_not_payments", sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                suffix=suffix, input_rows=len(rows), matched=len(cohort), skipped=skipped,
                pooled=compare(kept), by_june_fy={fy:compare(v) for fy,v in sorted(by_fy.items())},
                same_label_amount_window_days=days, candidate_pairs=pairs)


def valid_nzbn(value):
    return bool(re.fullmatch("94[0-9]{11}",value)) and sum(int(n)*(1 if i%2==0 else 3)
                                                          for i,n in enumerate(value))%10==0


def snapshots(manifest, cutoff):
    """Use archive capture UTC as a conservative observation bound, not a release time."""
    admitted, seen = [], set()
    with open(manifest,encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["capture_utc","file","sha256"]:
            raise ValueError("Expected capture_utc,file,sha256")
        for i,r in enumerate(reader,2):
            t = r["capture_utc"]
            if None in r or not re.fullmatch("[0-9]{14}",t or "") or t in seen:
                raise ValueError(f"Missing, ambiguous or invalid capture at row {i}")
            seen.add(t)
            captured = datetime.strptime(t,"%Y%m%d%H%M%S")
            if captured.date() <= cutoff:
                admitted.append((t,r["file"],r["sha256"]))
    if not admitted:
        raise ValueError("No captures by cutoff")
    releases, latest = [],{}
    for t, filename, digest in sorted(admitted):
        if not filename or not digest:
            raise ValueError(f"Missing file or hash at {t}")
        groups, meta = suppliers(Path(manifest).resolve().parent/filename, grouped=True)
        if meta["sha256"] != digest or meta["report"].replace("-","") > t[:8]:
            raise ValueError(f"Verify original bytes and report date at {t}")
        report = meta["report"]
        item = dict(capture_utc=t, report=report, sha256=digest, encoding=meta["encoding"],
                    rows=meta["rows"], ids=len(groups), multi_ids=meta["multiple_row_ids_excluded"])
        if report in latest:
            prev = latest[report][1]
            # Multisets preserve repeated rows. Order and byte differences alone are not field changes.
            changed, numeric_only, residual = [], [], 0
            exponent = re.compile(r"[+-]?[0-9]+(?:[.][0-9]+)?[Ee][+-]?[0-9]+")
            for k in sorted(groups.keys() & prev.keys()):
                x,y = (Counter(p for _,p in table[k]) for table in (prev,groups))
                if x == y:
                    continue
                changed.append(k)
                old,new = x-y,y-x
                residual += sum(old.values())
                if (old and new and all(exponent.fullmatch(p[1].strip()) for p in (*old,*new))
                    and Counter((p[0],*p[2:]) for p in old.elements()) ==
                        Counter((p[0],*p[2:]) for p in new.elements())):
                    numeric_only.append(k)
            item["same_report_control"] = dict(previous_capture=latest[report][0],
                removed_ids=len(prev.keys()-groups.keys()), added_ids=len(groups.keys()-prev.keys()),
                changed_shared_ids=len(changed), changed_rfx=changed, earlier_unmatched_rows_in_changed_ids=residual,
                exponent_label_only_rfx=numeric_only)
        latest[report] = (t,groups)
        releases.append(item)
    dates=sorted(latest)
    def compare_numbers(left,right):
        lt,a=latest[left]
        rt,b=latest[right]
        both=a.keys() & b.keys()
        unique=usable=0
        changed=[]
        for k in sorted(both):
            if len(a[k])!=1 or len(b[k])!=1:
                continue
            unique+=1
            (n,x),(m,y)=a[k][0],b[k][0]
            if not (valid_nzbn(x[0]) and valid_nzbn(y[0])):
                continue
            usable+=1
            if x[0]!=y[0]:
                changed.append(dict(rfx=k,records=[n,m]))
        return dict(reports=[left,right],captures=[lt,rt],shared_ids=len(both),
              earlier_only=len(a)-len(both),later_only=len(b)-len(both),single_pairs=unique,
              multi_excluded=len(both)-unique,number_unavailable=unique-usable,
              both_pass=usable,nzbn_changes=len(changed) if usable else None,changed=changed)
    comparable_dates = [d for d in dates if any(len(g)==1 and valid_nzbn(g[0][1][0]) for g in latest[d][1].values())]
    comparisons=[compare_numbers(a,b) for a,b in zip(dates,dates[1:])]
    # Explicitly bridge only gaps with no usable single-row identifier in the intermediate reports.
    bridges=[compare_numbers(a,b) for a,b in zip(comparable_dates,comparable_dates[1:])
             if dates.index(b)>dates.index(a)+1]
    return dict(kind="archived_supplier_observations_not_payees",as_of_utc=cutoff.isoformat(),
                captures=releases, distinct_reports=len(dates), latest_report=dates[-1],
                selected_capture=latest[dates[-1]][0], adjacent=comparisons, non_adjacent_number_checks=bridges)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode", required=True)
    a=modes.add_parser("bands",help="NZD award concentration and review pairs")
    a.add_argument("csv")
    a.add_argument("--suffix",required=True)
    for key,n in (("limit",300000),("width",5000),("days",31)):
        a.add_argument("--"+key,type=int,default=n)
    b=modes.add_parser("history",help="GETS supplier records observable by a UTC capture date")
    b.add_argument("manifest")
    b.add_argument("--as-of",type=date.fromisoformat,required=True)
    opt=parser.parse_args()
    try:
        result = (bands(opt.csv,opt.suffix,opt.limit,opt.width,opt.days) if opt.mode=="bands"
                  else snapshots(opt.manifest,opt.as_of))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(result,indent=2))
