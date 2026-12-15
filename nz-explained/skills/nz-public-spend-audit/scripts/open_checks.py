"""Local, read-only checks for GETS exports and documented bid registers."""
import csv
import hashlib
import io
import json
import re
import subprocess
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from itertools import combinations
from pathlib import Path
from zoneinfo import ZoneInfo

CARDINAL = Path(__file__).resolve().parent / "cardinal"
QSV = Path(__file__).resolve().parent / "qsvlite"
NZ = ZoneInfo("Pacific/Auckland")


def gets_window(data):
    """Convert one public GETS detail, without consulting award or contact data."""
    if not isinstance(data,dict) or data.get("kind")!="tender" or data.get("source")!="GETS":
        raise ValueError("Use GETS tender get --json output, not search results")
    def local(key):
        raw = data.get(key) or ""
        try:
            d = datetime.strptime(raw,"%A, %d %B %Y %I:%M %p (Pacific/Auckland UTC%z)")
        except ValueError:
            return ""
        if d.astimezone(NZ).utcoffset()!=d.utcoffset() or d.strftime("%A")!=raw.split(",")[0]:
            return ""
        return d.strftime("%Y-%m-%d %H:%M")
    summary = (data.get("overview") or "").strip().lower()
    return {"RFx ID":str(data.get("rfx_id","")), "RFx Type":data.get("tender_type") or "", "GETS opening (NZ)":local("open_date"),
            "GETS close (NZ)":local("close_date"), "GETS export title":data.get("title"),
            "Original notice":data.get("source_url"), "Overview says OneDrive":str(int("onedrive" in summary)),
            "No Overview":str(int(summary in ("","no overview")))}


def award_comment_changes(before, after, *, qsv=False):
    """Compare the availability of comments, without outputting any free text."""
    def load(file):
        raw = Path(file).read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        reader = csv.reader(io.StringIO(raw.decode(_LEGACY_ENCODINGS.get(sha, "utf-8-sig")), newline=""))
        fields = next(reader, [])
        cols = ("RFx ID", "Award Type", "Comments", "Report Date")
        if not all(fields.count(k)==1 for k in cols):
            raise ValueError("Expected one original award report with RFx ID, Award Type, Comments, Report Date")
        keys = [fields.index(k) for k in cols]
        dates, entries, blanks = set(), {}, 0
        for n, cells in enumerate(reader, 2):
            if not any(cells):
                blanks += 1
                continue
            if len(cells) != len(fields):
                raise ValueError(f"Bad award width at record {n}")
            ref, status, comment, report = (cells[i] for i in keys)
            if (not re.fullmatch("[0-9]+",ref) or ref in entries or status not in ("Not Awarded","Awarded")
                    or not re.fullmatch("[0-9]{8}", report)):
                raise ValueError(f"Invalid or duplicate award at record {n}")
            dates.add(report)
            kind = "blank" if not comment.strip() else "NULL" if comment.strip()=="NULL" else "text"
            entries[ref] = (n,status,kind)
        if len(dates) != 1:
            raise ValueError("Require a single nonempty report date")
        day = datetime.strptime(dates.pop(),"%Y%m%d").date()
        if qsv:
            _check_key_column(raw, "RFx ID", Counter(entries.keys()), keys[0]+1)
        return dict(sha256=sha,records=len(entries),date=day.isoformat(),empty_records=blanks),entries
    a,old = load(before)
    b,new = load(after)
    if a["date"] >= b["date"]:
        raise ValueError("Require two different report dates, earlier first")
    shared = old.keys() & new.keys()
    cases, transitions, changed = [], Counter(), 0
    for ref in sorted(shared):
        i,st,x = old[ref]
        j,current,y = new[ref]
        if st != current:
            changed += 1
            continue
        transitions[f"{st} | {x} -> {y}"] += 1
        if x=="text" and y!="text":
            cases.append(dict(rfx=ref,earlier_record=i,later_record=j,status=st,later_kind=y))
    return dict(kind="award_comment_availability_only",before=a,after=b,shared=len(shared),
                earlier_only=len(old)-len(shared),later_only=len(new)-len(shared),status_changed=changed,
                qsv_ids=qsv,stable_status=transitions,missing_text=cases)


def award_notices(path, details=None, qsv=False):
    """Route inconsistencies to the original notices. Never infer a payee or sum."""
    from decimal import Decimal
    raw = Path(path).read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    header = reader.fieldnames or []
    needed = {"RFx ID", "RFx Type", "Overview", "Posting Agency", "Awarded Amount", "Award Type", "Comments", "Report Date"}
    if not needed.issubset(header) or len(header) != len(set(header)):
        raise ValueError("Expected one MBIE award snapshot with an Awarded Amount column")
    notices = {}
    if details:
        data = json.loads(Path(details).read_bytes())
        for item in data if isinstance(data, list) else [data]:
            ref = gets_window(item)["RFx ID"]
            if not re.fullmatch("[0-9]+", ref) or ref in notices or not isinstance(item.get("outcome"), str):
                raise ValueError("Need a unique GETS tender ID and outcome per notice")
            notices[ref] = item["outcome"].strip()
    flags, states, seen, dates, review = Counter(), Counter(), set(), set(), []
    # Only a single literal amount can be compared. Do not interpret scales or ranges.
    money = re.compile(r"\$\s*((?:[0-9]{1,3}(?:,[ \t]*[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?)(?![\w]|[.,]\s*\d|\s*(?:[-–—/]|\b(?:k|m|b|thousand|million|billion|to)\b))", re.I)
    award = re.compile(r"\bawarded to\s+\w", re.I)
    negative = re.compile(r"\b(?:no|not|never|unsuccessful|recommend\w*|may|would|will|if|intend\w*|propos\w*|could|should|cancel\w*)\b[^.!?]*\bawarded to\b", re.I)
    # Other wording belongs in separate review buckets, not automatic supplier attribution.
    wording = re.compile(r"^(?:contract\s*(?:\([0-9]+\)\s*)?award to |award to |awarded\s*[-–]\s*(?!award\b|responses?\b)\w|the winning supplier is as below\b)", re.I)
    overview_match = re.compile(r"\b(?:successful supplier\s*:|supplier\s*=|accepted the tender (?:from|of)\b|(?:was |has been )awarded to\b)", re.I)
    for n, row in enumerate(reader, 2):
        ref, state, value = row["RFx ID"], row["Award Type"], row["Awarded Amount"]
        if (None in row or None in row.values() or not re.fullmatch("[0-9]+", ref)
                or ref in seen or not row["Report Date"].strip() or state not in ("Awarded", "Not Awarded")
                or not re.fullmatch(r"\d+(?:\.\d+)?", value)):
            raise ValueError(f"Invalid, repeated or incomplete award record {n}")
        seen.add(ref)
        dates.add(row["Report Date"])
        states[state] += 1
        amount, comment = Decimal(value), row["Comments"]
        reason = []
        if state == "Not Awarded":
            if row["RFx Type"] == "Award Notice":
                reason.append("award_notice_not_awarded")
                if re.search(r"\$\s*\d", row["Overview"]):
                    reason.append("notice_overview_dollar_text")
                if overview_match.search(row["Overview"]):
                    reason.append("check_notice_supplier_text")
            if amount:
                reason.append("positive_not_awarded")
            outcome = re.sub(r"^No Winner\b", "", notices.get(ref, ""), flags=re.I).strip()
            if award.search(outcome) and not negative.search(outcome):
                reason.append("award_wording_on_not_awarded")
            elif (wording.search(outcome)
                  or re.search(r"(?:^|[.!?]\s+)the winner of this tender is\s*:\s*(?!none\b|not\b|unknown\b|tbc\b)\w", outcome, re.I)
                  or ("each supplier has been awarded" in outcome.lower() and "the suppliers" in outcome.lower())):
                reason.append("check_other_award_wording")
        elif not amount:
            states["Awarded_zero_field"] += 1
            if re.search(r"\$\s*\d", comment):
                reason.append("zero_with_dollar_text")
        elif (comment.count("$") == 1 and award.search(comment) and not negative.search(comment)
              and not re.search(r"~|\b(?:approximately|approx|estimated|about|up to|circa)\b", comment, re.I)
              and (m := money.search(comment))
              and abs(amount - Decimal(re.sub(r"[, \t]", "", m[1]))) > Decimal(".50")):
            reason.append("check_text_value_or_scope")
        if re.search(r"technical issue|could not be loaded|outside (?:the )?GETS", comment+" "+notices.get(ref, ""), re.I):
            reason.append("check_submission_channel")
        if reason:
            flags.update(reason)
            review.append(dict(record=n, rfx=ref, agency=row["Posting Agency"], status=state, field=value,
                               detail_checked=ref in notices, reasons=reason))
    if len(dates) != 1:
        raise ValueError("Require one report date")
    if qsv:
        _check_key_column(raw, "RFx ID", Counter(seen), header.index("RFx ID")+1)
    return dict(kind="award_disclosure_review_only", sha256=hashlib.sha256(raw).hexdigest(),
                report_date=dates.pop(), records=len(seen), states=states, qsv_ids=qsv,
                matched_details=len(seen.intersection(notices)), unmatched_details=sorted(notices.keys()-seen),
                counts=flags, review=review)


def nz_time(text):
    """GETS local dates reconciled against the public notices only."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", text):
        raise ValueError("Expected local YYYY-MM-DD HH:MM")
    local = datetime.fromisoformat(text)
    instant = local.replace(tzinfo=NZ)
    if instant.utcoffset() != instant.replace(fold=1).utcoffset():
        raise ValueError("Ambiguous or missing NZ daylight saving hour")
    return instant.astimezone(timezone.utc)


def rfq(path):
    """Compare the same IDs in a direct calculation and in the installed Cardinal."""
    fields = {"RFx ID", "GETS opening (NZ)", "GETS close (NZ)"}
    good, excluded, payload, seen = [], [], [], set()
    with open(path, encoding="utf-8-sig", newline="") as f:
        if str(path).lower().endswith(".json"):
            data = json.load(f)
            reader = map(gets_window, data if isinstance(data,list) else [data])
            first = 1
        else:
            reader = csv.DictReader(f)
            if not fields.issubset(reader.fieldnames or []):
                raise ValueError("Supply reconciled GETS notice times: " + ", ".join(sorted(fields)))
            first = 2
        for n, row in enumerate(reader, first):
            ref = (row["RFx ID"] or "").strip()
            if not re.fullmatch("[0-9]+", ref) or ref in seen or None in row or None in row.values():
                raise ValueError(f"Bad record or repeated ID at CSV record {n}. Reconcile versions.")
            seen.add(ref)
            kind = (row.get("RFx Type") or "").strip().lower()
            if kind.startswith(("award notice", "notice of information", "advance notice")) or kind in {"an", "noi"}:
                excluded.append(dict(record=n, rfx=ref, reason="Award or advance notice, not a tender window"))
                continue
            try:
                start = nz_time(row["GETS opening (NZ)"])
                end = nz_time(row["GETS close (NZ)"])
                if end <= start:
                    raise ValueError("Non-positive window")
            except ValueError as err:
                excluded.append(dict(record=n, rfx=ref, reason=str(err)))
                continue
            period = {"startDate":start.isoformat(), "endDate":end.isoformat()}
            payload.append(json.dumps({"ocid":ref, "tender":{"tenderPeriod":period}}))
            one = row.get("Overview says OneDrive")
            mention = None if row.get("No Overview")=="1" or one not in ("0","1") else one=="1"
            good.append(dict(record=n, rfx=ref, title=row.get("GETS export title"),
                             url=row.get("Original notice"), elapsed_minutes=int((end-start).total_seconds()/60),
                             published_window_under_15_days=end-start < timedelta(days=15),
                             separate_onedrive_mention=mention))
    if not seen:
        raise ValueError("No records")
    selected = {x["rfx"] for x in good if x["published_window_under_15_days"]}
    crosscheck = bool(payload) and (CARDINAL/"ocdscardinal").is_file()
    if crosscheck:
        result = subprocess.run([CARDINAL/"ocdscardinal", "indicators", "--no-meta", "-s",
                                 CARDINAL/"r003.ini", "-"], input="\n".join(payload)+"\n",
                                text=True, capture_output=True, check=True, timeout=90)
        flags = json.loads(result.stdout).get("OCID", {})
        if selected != {k for k,v in flags.items() if v.get("R003")==1}:
            raise ValueError("Cardinal R003 and independent elapsed-time results disagree")
    return dict(kind="R003_notice_window_proxy_not_compliance", threshold_elapsed_days=15,
                input_rows=len(seen), checked=len(good), excluded=excluded,
                under_threshold=len(selected), cardinal_crosscheck=crosscheck,
                additional_mention=[r["rfx"] for r in good if r["rfx"] in selected and r["separate_onedrive_mention"]],
                missing_mention_data=[r["rfx"] for r in good if r["separate_onedrive_mention"] is None],
                next_check="Actual invitation, document access, amendments, exceptions and project grouping",
                rows=sorted(good,key=lambda r:r["elapsed_minutes"]))


# Confirmed against the same RFx names in adjacent UTF-8 publications.
_LEGACY_ENCODINGS = {
    "b913933aa799fe26ffa89c89e194c61fa8a1abe81cd8bc15eb045e15bfd53727": "mac_roman",
    "ef380f61e3dcfe6fa801f2a8d5448646fce610a0f91d160d8403ad44cdef879c": "mac_roman",
    "412cd7cd3f8069e639cb6f369ca3d20497ed0d52e1c9f7661c80434bd843a675": "cp1252",
}


def _check_key_column(raw, column, counts, position=1):
    """Parse raw CSV again using qsv. Compare key frequencies before any grouping."""
    with tempfile.TemporaryDirectory() as folder:
        try:
            run = subprocess.run([QSV, "select", str(position)], input=raw, cwd=folder,
                                 env={"QSV_NO_UPDATE":"1", "QSV_DOTENV_PATH":"<NONE>"},
                                 capture_output=True, check=True, timeout=90)
        except subprocess.SubprocessError as exc:
            raise ValueError(f"qsv input check failed: {exc}") from exc
    rows = csv.reader(io.StringIO(run.stdout.decode("utf-8-sig"), newline=""))
    if next(rows, None) != [column] or Counter(row[0] for row in rows if row and row[0]) != counts:
        raise ValueError("qsv and Python disagree on raw IDs or their frequencies")


def suppliers(path, *, grouped=False, qsv=False):
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    encoding = _LEGACY_ENCODINGS.get(digest, "utf-8-sig")
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError as exc:
        raise ValueError("Unverified non-UTF-8 snapshot. Confirm encoding against another original before comparing") from exc
    reader = csv.reader(io.StringIO(text, newline=""))
    if next(reader,None) != ["RFx ID","Supplier NZBN","Business Name","Full Address","Country","Website","Report Date"]:
        raise ValueError("Expected original MBIE GETS supplier CSV, not an award table or an HTML page")
    by_id, dates = defaultdict(list),set()
    precision = []
    for n,r in enumerate(reader,2):
        if not any(r):
            continue
        if len(r)!=7 or not r[0].isdigit() or not re.fullmatch("[0-9]{8}",r[6]):
            raise ValueError(f"Check supplier CSV record {n}")
        dates.add(r[6])
        by_id[r[0]].append((n,tuple(r[1:6])))
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?[Ee][+]?[0-9]+",r[1].strip()):
            precision.append(n)
    if len(dates)!=1:
        raise ValueError("Use one non-empty publication per file")
    report = datetime.strptime(dates.pop(),"%Y%m%d").date()
    if qsv:
        _check_key_column(raw, "RFx ID", {k:len(v) for k,v in by_id.items()})
    single = {k:v[0] for k,v in by_id.items() if len(v)==1}
    return (by_id if grouped else single),dict(report=report.isoformat(),sha256=digest,encoding=encoding,
                       rows=sum(map(len,by_id.values())),distinct_ids=len(by_id),single_ids=len(single),
                       multiple_row_ids_excluded=len(by_id)-len(single),scientific_nzbn_rows=len(precision))


def _usable_label(value):
    value = value.strip().upper()
    return value not in ("", "NULL", "N/A", "-") and not re.fullmatch(r"[+-]?[0-9][0-9., ]*(?:E[+-]?[0-9]+)?", value)


def _profile_contrasts(index, later):
    """Group by old export fields only. A later name is a label, never a payee."""
    by_nzbn = defaultdict(list)
    counts = Counter()
    for profile, pairs in index.items():
        nzbn, name = profile[:2]
        if len(pairs) < 2 or not _usable_label(name) or not re.fullmatch(r"94[0-9]{11}", nzbn):
            continue
        if sum(int(d) * (1, 3)[i % 2] for i, d in enumerate(nzbn)) % 10:
            continue
        # Never silently drop missing, multiple-supplier or invalid rows from a group.
        labels = set()
        for ref, _ in pairs:
            if ref not in later or not _usable_label(later[ref][1][1]):
                kind = "unavailable"
                break
            labels.add(later[ref][1][1].strip().upper())
        else:
            kind = "mixed" if len(labels) > 1 else (
                "unchanged" if name.strip().upper() in labels else "one_new_label")
        counts[kind] += 1
        by_nzbn[nzbn].append((kind, name, pairs))

    examples = []
    comparable = 0
    for nzbn, groups in sorted(by_nzbn.items()):
        kinds = {kind for kind, _, _ in groups}
        if len(groups) < 2 or "unavailable" in kinds:
            continue
        comparable += 1
        if not {"unchanged", "one_new_label"} <= kinds:
            continue
        # Include both sides of a contrast, without printing addresses or URLs from profiles.
        details = []
        for kind, name, pairs in groups:
            records = [dict(rfx=ref, before_record=n, after_record=later[ref][0],
                            after_label=later[ref][1][1]) for ref, n in pairs]
            details.append(dict(status=kind, before_label=name, records=records))
        examples.append(dict(before_nzbn=nzbn, groups=details))
    return dict(repeated_profiles=sum(counts.values()),
                groups={k: counts[k] for k in ("unchanged", "one_new_label", "mixed", "unavailable")},
                comparable_multi_profile_nzbns=comparable, contrasts=len(examples), examples=examples)


def _qsv_check(a, b, common, changes):
    """Two indexed snapshots, comparing only common keys and a single projected value."""
    if not common:
        raise ValueError("No shared keys for qsv")
    # JSON keeps field boundaries explicit, including multiline labels and compound keys.
    def encode(value):
        return json.dumps(value, ensure_ascii=False)
    with tempfile.TemporaryDirectory() as folder:
        for filename, records in (("before.csv", a), ("after.csv", b)):
            with (Path(folder) / filename).open("w", newline="", encoding="utf-8") as out:
                writer = csv.writer(out)
                writer.writerow(["key", "value"])
                writer.writerows((encode(k), encode(v)) for k, v in records.items() if k in common)
        try:
            run = subprocess.run([QSV, "diff", "-k", "0", "before.csv", "after.csv"],
                                 cwd=folder, env={"QSV_NO_UPDATE":"1", "QSV_DOTENV_PATH":"<NONE>"},
                                 capture_output=True, check=True, timeout=90)
        except subprocess.SubprocessError as exc:
            raise ValueError(f"qsv cross-check failed: {exc}") from exc
    rows = csv.reader(io.StringIO(run.stdout.decode("utf-8"), newline=""))
    expected = Counter((sign, encode(k), encode(v)) for k, old, new in changes
                       for sign, v in (("-", old), ("+", new)))
    if next(rows, None) != ["diffresult", "key", "value"] or Counter(map(tuple, rows)) != expected:
        raise ValueError("qsv and Python disagree on IDs or before/after values")
    return True


def _compare_groups(a, b, *, qsv):
    """One unique key per list of (record, value). Never zip unmatched or repeated rows."""
    common = a.keys() & b.keys()
    left = {k for k in a if len(a[k]) == 1}
    right = {k for k in b if len(b[k]) == 1}
    single = left & right
    coverage = dict(earlier_keys=len(a), later_keys=len(b), shared=len(common),
                    earlier_overlap=len(common)/len(a) if a else None,
                    later_overlap=len(common)/len(b) if b else None,
                    one_to_many=len((left & common)-right), many_to_one=len((right & common)-left),
                    old_single_absent=len(left-b.keys()), new_single_absent=len(right-a.keys()),
                    earlier_absent_from_later=len(a)-len(common), later_absent_from_earlier=len(b)-len(common))
    def projected(table):
        return {k: sorted(v for _, v in records) for k, records in table.items() if k in common}
    x, y = projected(a), projected(b)
    changed = [(k, x[k], y[k]) for k in sorted(common) if x[k] != y[k]]
    singles, groups = [], []
    for k, old, new in changed:
        if k in single:
            singles.append((k, old[0], new[0]))
            continue
        detail = dict(before_records=[i for i, _ in a[k]], after_records=[i for i, _ in b[k]],
                      same_distinct_values=set(old)==set(new),
                      earlier_values_retained=not (Counter(old)-Counter(new)))
        if isinstance(k, tuple):
            detail.update(ref=k[0], supplier=k[1], before_values=old, after_values=new)
        else:
            detail["rfx"] = k  # original row numbers only, no contact fields
        groups.append(detail)
    check = None
    if qsv:
        _qsv_check(x, y, common, changed)
        check = dict(matched=True, compared=len(single), changed=len(singles),
                     earlier_single_only=len(left-single), later_single_only=len(right-single),
                     all_groups_compared=len(common), all_groups_changed=len(changed))
    multiple = dict(common=len(common)-len(single), changed=len(groups),
                    count_only=sum(r["same_distinct_values"] for r in groups),
                    additions_only=sum(r["earlier_values_retained"] for r in groups), rows=groups)
    return singles, multiple, coverage, check


def _at_text_review(early, late):
    """Look for alternative readings of the same five columns, never merge entities."""
    if not early or not late:
        return None
    def candidate_key(row):
        ref, supplier, value, title, day = (s.replace("\u2010", "-") for s in row)
        return ref, re.sub(r" L$", " LIMITED", supplier), value, title, day
    prior, current = Counter(early.values()), Counter(late.values())
    removed = prior-current
    added = current-prior
    left, right = defaultdict(list), defaultdict(list)
    for source, delta, out in ((early, removed, left), (late, added, right)):
        for i, row in source.items():
            if row in delta:
                out[candidate_key(row)].append(i)
    hints = []
    for k in sorted(left.keys() & right.keys()):
        hints.append(dict(earlier_records=left[k], later_records=right[k],
                          candidate_only=True))
    return dict(earlier_unmatched_occurrences=sum(removed.values()),
                unresolved_after_text_probe=sum((Counter(map(candidate_key, early.values())) -
                                                  Counter(map(candidate_key, late.values()))).values()),
                candidate_groups=hints)


def at_values(before, after):
    """Separate one-to-one AT values from group-level changes on repeated keys."""
    def read(path):
        raw = Path(path).read_bytes()
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        headers = next(reader, [])
        fields = ["Contract Number", "Successful Supplier", "Contract Award Value (NZD as displayed)"]
        if len(set(headers)) != len(headers) or any(f not in headers for f in fields):
            raise ValueError("Expected AT full-fields CSV with contract, supplier and displayed NZD")
        records = defaultdict(list)
        printed = {}
        first_values = Counter()
        for i, values in enumerate(reader, 2):
            if not any(values):
                continue
            row = dict(zip(headers, values))
            if len(values) != len(headers) or any(not (row.get(f) or "").strip() for f in fields):
                raise ValueError(f"Check AT record {i}")
            first_values[row["Contract Number"]] += 1
            ref, supplier, value = (row[f].strip() for f in fields)
            # Only translate AT's PDF hyphens in a complete, recognised identifier.
            canonical = ref.replace("\u2010", "-")
            if re.fullmatch(r"[0-9]{3}-[0-9]{2}-[0-9]{3,4}-[A-Z][A-Z0-9]{1,4}(?:-[0-9]+)?", canonical):
                ref = canonical
            key = (ref, supplier)
            records[key].append((i, value))
            title, day = (row.get(k) or "" for k in ("Contract Description", "Contract Create Date"))
            if title.strip() and day.strip():
                printed[i] = (ref, supplier, value, title, day)
        _check_key_column(raw, "Contract Number", first_values, headers.index("Contract Number")+1)
        return records, hashlib.sha256(raw).hexdigest(), printed if len(printed)==sum(map(len,records.values())) else None
    a, old_sha, old_print = read(before)
    b, new_sha, new_print = read(after)
    changes, multiple, coverage, check = _compare_groups(a, b, qsv=True)
    return dict(kind="displayed_at_values_not_payments", before_sha256=old_sha, after_sha256=new_sha,
                qsv_value_check=check, multiple=multiple, coverage=coverage,
                text_review=_at_text_review(old_print, new_print),
                unmatched_earlier_records=sorted(i for k in a.keys()-b.keys() for i, _ in a[k]),
                unmatched_later_records=sorted(i for k in b.keys()-a.keys() for i, _ in b[k]),
                rows=[dict(ref=k[0], supplier=k[1], before_record=a[k][0][0], after_record=b[k][0][0],
                           before_value=x, after_value=y) for k, x, y in changes])


def supplier_versions(before, after, *, qsv=False):
    earlier, old = suppliers(before, grouped=True, qsv=qsv)
    later, new = suppliers(after, grouped=True, qsv=qsv)
    a = {k:v[0] for k,v in earlier.items() if len(v)==1}
    b = {k:v[0] for k,v in later.items() if len(v)==1}
    if old["report"] > new["report"]:
        raise ValueError("Put earlier file after --suppliers-before")
    index = defaultdict(list)
    for ref,(n,profile) in a.items():
        index[profile].append((ref,n))
    changes = []
    pool = a.keys() & b.keys()
    blank = 0
    for ref in sorted(pool):
        n,p = a[ref]
        m,q = b[ref]
        x,y = p[1].strip().upper(), q[1].strip().upper()
        blank += not x and not y
        if x == y:
            continue
        # Exact string tuples, including blank cells. No company addresses in output.
        hits = index.get(q,[]) if y not in ("","NULL") else []
        changes.append(dict(rfx=ref, before_record=n, after_record=m, before_label=p[1], after_label=q[1],
                            usable_names=_usable_label(x) and _usable_label(y),
                            other_fields_equal=p[:1] + p[2:] == q[:1] + q[2:],
                            previous_profile_matches=len(hits), example_rfx_record=hits[0] if hits else None,
                            notice=f"https://www.gets.govt.nz/ExternalTenderDetails.htm?id={ref}"))
    usable = sum(row["usable_names"] for row in changes)
    result = dict(kind="published_label_drift_not_payees",before=old,after=new,comparable_ids=len(pool),
                usable_name_changes=usable, excluded_name_changes=len(changes)-usable,
                placeholder_changes=sum(any(row[k].strip().upper() in {"N/A", "-"}
                                            for k in ("before_label", "after_label")) for row in changes),
                profile_controls=_profile_contrasts(index, b),
                both_empty=blank,changed=len(changes),same_five_fields_elsewhere=sum(bool(r["previous_profile_matches"]) for r in changes),
                next_check="Read original RFx Outcome, agency notice and dated entity filings",rows=changes)
    def labels(table):
        return {k: [(i, p[1].strip().upper()) for i, p in rows] for k, rows in table.items()}
    singles, multiple, coverage, check = _compare_groups(labels(earlier), labels(later), qsv=qsv)
    if singles != [(r["rfx"], r["before_label"].strip().upper(), r["after_label"].strip().upper())
                   for r in changes]:
        raise ValueError("Single-row and grouped RFx results disagree")
    result.update(coverage=coverage, multiple=multiple, same_report_date=old["report"]==new["report"])
    if qsv:
        result["qsv_label_check"] = check
    return result


def bids(path):
    """One row per bidder and lot. No inference from an award-only export."""
    fields = "year market category rfx lot date bidder_id won bidder_count complete".split()
    lots = defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError("Complete bid register including losing bidders required: " + ",".join(fields))
        for n,r in enumerate(reader,2):
            if None in r or any(not (r[k] or "").strip() for k in fields):
                raise ValueError(f"Missing bid data in CSV record {n}")
            row = {k:r[k].strip() for k in fields}
            if row["complete"]!="1" or row["won"] not in ("0","1"):
                raise ValueError(f"Incomplete roster or unknown outcome at CSV record {n}")
            lots[row["rfx"],row["lot"]].append((n,row))
    if not lots:
        raise ValueError("No complete bid register")
    groups = defaultdict(list)
    for key, lst in lots.items():
        rows = [r for n,r in lst]
        if len({tuple(r[k] for k in ("year","market","category","date","bidder_count")) for r in rows})!=1:
            raise ValueError(f"Mixed lot metadata: {key}")
        first = rows[0]
        when = date.fromisoformat(first["date"])
        members = {r["bidder_id"] for r in rows}
        winners = [r["bidder_id"] for r in rows if r["won"]=="1"]
        if str(when.year)!=first["year"] or len(members)!=len(rows) or len(rows)!=int(first["bidder_count"]) or len(winners)!=1:
            raise ValueError(f"Reconcile date, distinct bidder count or single winner for {key}")
        groups[first["year"],first["market"],first["category"]].append(
            (when,key,members,winners[0],[n for n,_ in lst]))
    pairs, singles = [], []
    for group, items in sorted(groups.items()):
        counts, together = Counter(), defaultdict(list)
        for when,(ref,lot),members,winner,records in sorted(items):
            counts.update(members)
            event = dict(date=when.isoformat(),rfx=ref,lot=lot,winner=winner,records=records)
            if len(members)==1:
                singles.append(event)
            for pair in combinations(sorted(members),2):
                together[pair].append(event)
        for (a,b), events in sorted(together.items()):
            if len(events)<2:
                continue
            union = counts[a]+counts[b]-len(events)
            pairs.append(dict(year=group[0],market=group[1],category=group[2],firms=[a,b],market_lots=len(items),
                              shared_lots=len(events),distinct_procurements=len({v["rfx"] for v in events}),
                              union_lots=union,jaccard=round(len(events)/union,6),
                              wins=dict(Counter(e["winner"] for e in events)),events=events))
    return dict(kind="descriptive_only_not_collusion",lots=len(lots),single_bid_lots=singles,
                repeated_pairs=pairs,next_check="Compare panel rules, local supply, related lots, prices and bid documents")


def clauses(path):
    """Index exact 12-token runs within a page. Suppress supplied template language."""
    index, boilerplate, seen = defaultdict(dict), set(), set()
    missing, documents = [], set()
    with open(path, encoding="utf-8-sig",newline="") as f:
        reader = csv.DictReader(f)
        if not {"doc","page","text","role"}.issubset(reader.fieldnames or []):
            raise ValueError("Need doc,page,text,role. Use role=source or template.")
        for n,row in enumerate(reader,2):
            key = (row["doc"],row["page"])
            if (None in row or None in row.values() or not all(key) or key in seen
                    or row["role"] not in ("source","template")):
                raise ValueError(f"Repeated or invalid page at record {n}")
            seen.add(key)
            if row["role"]=="source":
                documents.add(key[0])
            words = re.findall(r"[^\W_]+",row["text"].casefold())
            if len(words)<12:
                missing.append(n)
            for start in range(len(words)-11):
                group = tuple(words[start:start+12])
                if row["role"]=="template":
                    boilerplate.add(group)
                else:
                    index[group].setdefault(key[0],(n,key[1],start+1))
    if len(documents)<2:
        raise ValueError("At least two distinct documents required")
    pairs = {}
    for group,refs in index.items():
        if group in boilerplate or len(refs)!=2:
            continue
        a,b = sorted(refs)
        match = pairs.setdefault((a,b), dict(documents=[a,b],unique_shared_runs=0,
                     first_locations=[refs[a],refs[b]],example=" ".join(group)))
        match["unique_shared_runs"]+=1
    return dict(kind="exact_12_tokens_only_not_plagiarism",pages=len(seen),source_documents=len(documents),
                short_or_empty_records=missing,template_runs=len(boilerplate),pairs=list(pairs.values()),
                next_check="Check version, OCR, official templates and shared work packages in the original documents")


def ocds(path):
    if not (CARDINAL/"ocdscardinal").is_file():
        raise ValueError("OCDS mode requires Cardinal. See README.md.")
    # The native engine expects one compiled release per process, not amendment histories.
    ids, currencies = set(),set()
    with open(path,encoding="utf-8-sig") as f:
        for n,line in enumerate(f,1):
            r = json.loads(line)
            ref = r.get("ocid") if isinstance(r,dict) else None
            if not isinstance(ref,str) or not ref.strip() or ref in ids or "releases" in r:
                raise ValueError(f"Missing/duplicate ocid or uncompiled data at line {n}")
            ids.add(ref)
            tender = r.get("tender") or {}
            if not isinstance(tender,dict):
                raise ValueError(f"Invalid tender object at line {n}")
            for bid in (r.get("bids") or {}).get("details") or []:
                price = bid.get("value") or {}
                if price.get("amount") is not None:
                    if not re.fullmatch("[A-Z]{3}",price.get("currency") or ""):
                        raise ValueError(f"Missing or invalid bid currency at line {n}")
                    currencies.add(price["currency"])
            count = tender.get("numberOfTenderers")
            if count is not None and (type(count) is not int or count<0):
                raise ValueError(f"Check numberOfTenderers at line {n}")
            period = tender.get("tenderPeriod") or {}
            if period.get("startDate") and period.get("endDate"):
                a,b = [datetime.fromisoformat(period[k].replace("Z","+00:00")) for k in ("startDate","endDate")]
                if not a.tzinfo or not b.tzinfo or b<=a:
                    raise ValueError(f"Check timestamp or timezone at line {n}")
    if len(currencies)>1:
        raise ValueError("Separate bid currencies before price comparisons")
    if not ids:
        raise ValueError("Empty OCDS file")
    def run(*args):
        raw = subprocess.run([CARDINAL/"ocdscardinal",*args,str(Path(path).resolve())],
                             stdout=subprocess.PIPE,check=True)
        return json.loads(raw.stdout)
    return dict(kind="OCDS_compiled_only_missing_fields_do_not_clear_cases",records=len(ids),
                bid_currencies=sorted(currencies),coverage=run("coverage"), results=run("indicators","-s",CARDINAL/"indicators.ini"))
