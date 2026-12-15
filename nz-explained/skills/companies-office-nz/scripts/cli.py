#!/usr/bin/env python3
"""Public Companies Register CLI. Local audit edition, no contact details."""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from html import unescape
import pathlib
import re
import sys
import urllib.parse
from zoneinfo import ZoneInfo

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://app.companiesoffice.govt.nz/companies/app"
UI = BASE + "/ui/pages/companies"

def die(msg, code=1):
    print("companies-office-nz: " + msg, file=sys.stderr)
    raise SystemExit(code)


def get_html(url: str, timeout: int = 25) -> str:
    try:
        return nzfetch.fetch_text(
            url,
            timeout=timeout,
            accept="text/html,*/*",
        )
    except nzfetch.Blocked as e:
        die(f"network error: {e}")
    except nzfetch.FetchError as e:
        die(str(e))


# ---------------------------------------------------------------------------
# The public HTML pages carry the entity number. Never auto-pick a name match.
def search_company(query: str, limit: int = 10, start: int = 0) -> dict:
    params = urllib.parse.urlencode({"q":query, "start":start, "limit":limit, "mode":"standard"},
                                    quote_via=urllib.parse.quote)
    url = f"{UI}/search?{params}"
    page = get_html(url)
    count = re.search(r'Displaying[\s\d,–-]+of\s+([\d,]+)\s+result', page, re.I)
    matches = re.findall(r'<span class="entityName">(.*?)</span>\s*<span class="entityInfo">\((\d+)\)(.*?)(?:<span|</span>)',page,re.S)
    rows = []
    for raw, number, info in matches:
        nzbn = re.search(r'NZBN:\s*(\d{13})', info)
        rows.append(dict(company_number=number, name=_strip_html(raw), nzbn=nzbn[1] if nzbn else None,
                         url=f"{UI}/{number}"))
    if not rows:
        die(f"No parseable matches, check public page manually: {url}")
    return dict(query=query, source_url=url, total_matches=int(count[1].replace(",","")) if count else None,
                returned=len(rows), results=rows)


def resolve_company_id(identifier: str) -> str:
    if not re.fullmatch(r"[0-9]{13}", identifier):
        die("--nzbn requires 13 literal digits, never rounded notation")
    matches = [x["company_number"] for x in search_company(identifier)["results"]
               if str(x.get("nzbn")) == identifier and x.get("company_number")]
    if len(matches) != 1:
        die("No unique exact NZBN match. Check the Companies Register.")
    return str(matches[0])


def registered_name(page, company_id):
    h = re.search(r'<h1[^>]*>(.*?)<span class="entityIdentifier">\((\d+)\)',page,re.S)
    if not h or h[2] != str(company_id):
        die("Entity number missing or different. Check the page.")
    return _strip_html(h[1])


def fetch_entity(company_id: str, *, history=False) -> dict:
    url = f"{UI}/{company_id}"
    page = get_html(url)
    def field(key):
        m = re.search(r'for="' + key + r'">[^<]+</label>(.*?)</div>', page, re.S)
        return _strip_html(m[1]) if m else None
    entity = dict(company_number=company_id, name=registered_name(page,company_id),
                nzbn=field("nzbn"), status=field("companyStatus"), entity_type=field("entityType"),
                incorporation_date=field("incorporationDate"), url=url)
    if history:
        block = re.search(r'<div class="previousNames">(.*?)</div>', page, re.S)
        labels = re.findall(r'<label[^>]*>(.*?)</label>', block[1], re.S) if block else []
        entity["previous_names"] = [_strip_html(x) for x in labels] or None
    return entity


def registry_record(identifier):
    """One public NZBN lookup. Keep only evidence needed for a company date check."""
    if not re.fullmatch(r"94[0-9]{11}", identifier) or sum(
            int(d) * (1, 3)[i % 2] for i, d in enumerate(identifier)) % 10:
        die("Award check needs an exact 13-digit NZBN with a valid check digit.")
    url = "https://www.nzbn.govt.nz/api/business/nzbn?" + urllib.parse.urlencode({"u": "entities/" + identifier})
    try:
        raw = nzfetch.fetch_json(url, accept="application/json")
    except nzfetch.FetchError as exc:
        die(f"NZBN unavailable, check manually: {exc}")
    if not isinstance(raw, dict) or str(raw.get("nzbn")) != identifier:
        die("NZBN response missing or mismatched.")
    fields = ("nzbn", "entityName", "sourceRegister", "sourceRegisterUniqueIdentifier",
              "entityTypeCode", "registrationDate", "entityStatusDescription")
    return dict({k: raw.get(k) for k in fields}, url=url,
                observed=datetime.now(ZoneInfo("Pacific/Auckland")).isoformat(timespec="seconds"))


def award_review(identifier, award, reg, company):
    """Dated evidence only. No inference about a payee, award validity or wrongdoing."""
    result = dict(award_day=award.isoformat(), comparison="TBC", days_after_award=None,
                  historical_name_candidates=[], boundary_names=[], unparsed_names=[])
    if reg.get("sourceRegister") != "COMPANY" or reg.get("entityTypeCode") != "LTD":
        return dict(result, reason="outside_nz_limited_company_scope")
    number = str(reg.get("sourceRegisterUniqueIdentifier"))
    if not (re.fullmatch(r"[0-9]{1,12}", number) and company and
            str(reg.get("nzbn")) == identifier == company.get("nzbn") and
            number == company.get("company_number") and company.get("entity_type") == "NZ Limited Company"):
        return dict(result, reason="register_link_unverified")
    try:
        stamp = datetime.fromisoformat(reg["registrationDate"].replace("Z", "+00:00"))
        day = datetime.strptime(company["incorporation_date"], "%d %b %Y").date()
        if stamp.tzinfo is None or stamp.astimezone(ZoneInfo("Pacific/Auckland")).date() != day:
            return dict(result, reason="dates_disagree_or_timezone_missing")
    except (ValueError, TypeError, AttributeError, KeyError):
        return dict(result, reason="missing_or_unparsed_dates")
    delta = (day - award).days
    result.update(days_after_award=delta, incorporation_day=day.isoformat(),
                  comparison="incorporated_later" if delta > 0 else
                  "same_day_review" if delta == 0 else "incorporated_earlier")
    for label in company.get("previous_names") or []:
        m = re.fullmatch(r"(.+) \(from (.+) to (.+)\)", label)
        try:
            if not m:
                raise ValueError
            a, b = [datetime.strptime(d, "%d %b %Y").date() for d in (m[2], m[3])]
            if a < day or b < a:
                raise ValueError
        except ValueError:
            result["unparsed_names"].append(label)
            continue
        if award in (a, b):
            result["boundary_names"].append(label)
        elif a < award < b:
            result["historical_name_candidates"].append(label)
    return result


def _strip_html(html: str) -> str:
    """Remove HTML tags and collapse whitespace."""
    text = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def fetch_directors(company_id: str, at=None) -> dict:
    html = get_html(f"{UI}/{company_id}/directors")

    # Each director is in a <div class="allocationDetail"> or <td class="director"> block
    directors: list[dict] = []

    # Parse the directorsPanel section
    panel_match = re.search(r'id="directorsPanel"[^>]*>([\s\S]*?)(?:<div class="secondaryPanel|Generated on)', html)
    if not panel_match:
        # Fallback: look for director table cells
        panel_match = re.search(r'directorsPanel([\s\S]{0,50000})', html)
    panel = panel_match.group(1) if panel_match else html

    # Split into individual director blocks by <td class="director">
    td_blocks = re.split(r'<(?:td|div)\b[^>]*\bclass="director"[^>]*>', panel, flags=re.I)
    if len(td_blocks) < 2:
        # Alternative: split by director div structure
        td_blocks = re.split(r'(?=<div class="row"><label[^>]*>\s*Full legal name)', panel)

    for block in td_blocks[1:]:
        # Extract name
        name_match = re.search(
            r'Full legal name:\s*</label>\s*([\s\S]*?)(?:</div>|<div)',
            block,
        )
        name = _strip_html(name_match.group(1)) if name_match else None

        # Extract appointment date
        appt_match = re.search(r'Appointment Date:\s*</label>\s*([0-9][^<\n]{3,30}?)(?:\s*</div>|\s*<)', block, re.I)
        appt = appt_match.group(1).strip() if appt_match else None

        # Extract ceased/resignation date if present
        ceased_match = re.search(r'(?:Ceased|Resignation)\s+Date:\s*</label>\s*([0-9][^<\n]{3,30}?)(?:\s*</div>|\s*<)', block, re.I)
        ceased = ceased_match.group(1).strip() if ceased_match else None

        if name:
            directors.append({
                "name": name,
                "appointment_date": appt,
                "ceased_date": ceased,
            })

    if not directors:
        die("No parseable directors. Check the register, do not infer a zero count.")
    if len(directors) != len(re.findall(r'for="appointmentDate"', panel, re.I)):
        die("Unparsed director entry. Check historical register manually.")
    if sum(bool(d["ceased_date"]) for d in directors) != len(re.findall(r'for="ceasedDate"', panel, re.I)):
        die("Incomplete historic dates. Check the original register.")
    count = re.search(r'id="directorsTab".*?Directors \((\d+)\)', html, re.S)
    if count and int(count[1]) != sum(not d["ceased_date"] for d in directors):
        die("Director count differs from register heading.")
    if at:
        for d in directors:
            # A registration day alone cannot resolve the time of a decision.
            start, end = d["appointment_date"], d["ceased_date"]
            try:
                first = datetime.strptime(start, "%d %b %Y").date()
                last = datetime.strptime(end, "%d %b %Y").date() if end else None
            except (ValueError, TypeError):
                d["at_date"] = "unknown"
                continue
            if at in (first, last) or (last and last < first):
                d["at_date"] = "boundary_or_unknown"
            elif at < first or (last and at > last):
                d["at_date"] = "outside"
            else:
                d["at_date"] = "in_recorded_period"
    return dict(company_name=registered_name(html,company_id), directors=directors,
                source_url=f"{UI}/{company_id}/directors", as_at=at.isoformat() if at else None)


def fetch_shareholders(company_id: str) -> dict:
    html = get_html(f"{UI}/{company_id}/shareholdings")

    # Extract from shareholdersPanel to Generated on (don't stop at inner <div id=>)
    idx_start = html.find('id="shareholdersPanel"')
    idx_end = html.find("Generated on", idx_start if idx_start >= 0 else 0)
    if idx_start >= 0:
        panel = html[idx_start: idx_end if idx_end > idx_start else idx_start + 30000]
    else:
        panel = html
    panel_match = re.search(r'id="shareholdersPanel"[^>]*>([\s\S]*)', panel)
    panel = panel_match.group(1) if panel_match else html

    # Total shares
    total_match = re.search(r'Total Number of Shares:\s*</label><span>([0-9,]+)</span>', panel)
    total_shares = int(total_match.group(1).replace(",", "")) if total_match else None

    extensive = bool(re.search(r'Extensive Shareholding[^<]*<[^>]*class="yesLabel"', panel))

    note_match = re.search(r'<div class="captionText">([\s\S]*?)</div>', panel)
    note = _strip_html(note_match.group(1)) if note_match else None

    # Parse individual allocations
    allocations: list[dict] = []
    alloc_blocks = re.split(r'<div class="allocationDetail">', panel)
    for block in alloc_blocks[1:]:
        # Shares and percentage
        shares_match = re.search(r"name='shares'\s+value='([0-9]+)'", block)
        shares = int(shares_match.group(1)) if shares_match else None

        pct_match = re.search(r"\(([0-9.]+)%\)", block)
        pct = float(pct_match.group(1)) if pct_match else None

        # Holder names - may be multiple. Each holder group is separated by
        # <div class="clear">. The first labelValue col2 in each group is the
        # holder name; the second is the address (which we skip here).
        holder_names: list[str] = []
        # Split by clear divs to isolate each holder group
        holder_blocks = re.split(r'<div class="clear"[^>]*>', block)
        for hb in holder_blocks:
            # Company link
            company_link = re.search(
                r'<a href="/companies/app/ui/pages/companies/([0-9]+)"[^>]*>([^<]+)</a>', hb
            )
            if company_link:
                holder_names.append(f"{company_link.group(2).strip()} ({company_link.group(1)})")
                continue
            # Plain name in a multi-line labelValue div (name rows have whitespace/newlines
            # before the closing tag, unlike compact address rows)
            name_m = re.search(
                r'<div class="labelValue col2">\s*\n([\s\S]*?)\n\s*</div>', hb
            )
            if name_m:
                txt = _strip_html(name_m.group(1))
                if txt and len(txt) < 150:
                    holder_names.append(txt)

        if shares is not None:
            allocations.append({
                "allocation": len(allocations) + 1,
                "shares": shares,
                "percentage": pct,
                "holders": holder_names,
            })

    if not allocations and not extensive:
        die("Unparsed shareholder allocations. Check register.")
    return {
        "company_name": registered_name(html,company_id),
        "source_url": f"{UI}/{company_id}/shareholdings",
        "basis": "current_only",
        "complete_quantity": bool(total_shares and not extensive and sum(x["shares"] for x in allocations)==total_shares),
        "total_shares": total_shares,
        "extensive_shareholding": extensive,
        "note": note,
        "allocations": allocations,
    }


def fetch_documents(company_id, limit=20, start=0):
    url = f"{UI}/{company_id}/documents"
    page = get_html(url)
    docs = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.I | re.S):
        link = re.search(r'showDocumentDetails\((\d+)\)[^>]*>(.*?)</a>', row, re.S)
        if not link:
            continue
        first = re.search(r"<td[^>]*>(.*?)</td>", row, re.S)
        docs.append(dict(id=link[1], date=_strip_html(first[1]) if first else None,
                         type=_strip_html(link[2]), url=f"{UI}/{company_id}/{link[1]}/entityFilingRequirement"))
    if not docs:
        die(f"No parseable filing entries, check {url}")
    return dict(company_name=registered_name(page,company_id), visible_entries=len(docs),
                documents=docs[start:start+limit], source_url=url)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("search", "entity", "directors", "shareholders", "documents", "full"):
        p = sub.add_parser(cmd)
        p.add_argument("--json", action="store_true", help="JSON is the default")
        if cmd == "search":
            p.add_argument("query")
        elif cmd == "entity":
            p.add_argument("company_number", nargs="?")
            p.add_argument("--nzbn")
            p.add_argument("--award-date", type=date.fromisoformat, help="GETS Award Date in NZ (YYYY-MM-DD), requires --nzbn")
        else:
            p.add_argument("company_number")
        if cmd in ("directors","full"):
            p.add_argument("--as-at",type=date.fromisoformat)
        if cmd in ("search","documents","full"):
            p.add_argument("--limit", type=int, default=15)
            p.add_argument("--start", type=int, default=0)
    a = parser.parse_args()
    if getattr(a,"start",0)<0 or getattr(a,"limit",15)<1:
        parser.error("Use --start >= 0 and --limit > 0")
    if a.command == "entity" and a.award_date:
        if not a.nzbn or a.company_number:
            parser.error("--award-date requires --nzbn only")
        reg = registry_record(a.nzbn)
        number = str(reg["sourceRegisterUniqueIdentifier"])
        company = None
        if (reg["sourceRegister"] == "COMPANY" and reg["entityTypeCode"] == "LTD"
                and re.fullmatch(r"[0-9]{1,12}", number)):
            company = fetch_entity(number, history=True)
            if company["nzbn"] != a.nzbn:
                die("Companies Register NZBN mismatch.")
        result = dict(nzbn_record=reg, company=company,
                      review=award_review(a.nzbn, a.award_date, reg, company))
    elif a.command == "search":
        result = search_company(a.query, a.limit, a.start)
    else:
        if getattr(a,"nzbn",None) and a.company_number:
            parser.error("Provide one identifier")
        c = resolve_company_id(a.nzbn) if getattr(a,"nzbn",None) else a.company_number
        if not c or not re.fullmatch("[0-9]{1,12}",c):
            parser.error("Supply the company number or use entity --nzbn")
        methods = {"entity": lambda:fetch_entity(c), "directors":lambda:fetch_directors(c,a.as_at),
                   "shareholders":lambda:fetch_shareholders(c),
                   "documents":lambda:fetch_documents(c,a.limit,a.start)}
        result = {k:f() for k,f in methods.items()} if a.command=="full" else methods[a.command]()
        result["company_number"] = c
        if getattr(a,"nzbn",None) and result.get("nzbn") != a.nzbn:
            die("NZBN differs from company page.")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
