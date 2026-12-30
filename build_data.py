#!/usr/bin/env python3
"""Build the app's data files from the nebraska-budget-data repository.

    python3 build_data.py ../CityBudgets

Writes data/index.json (search list), data/places/<slug>.json (one per city,
village and county) and data/counties/<slug>.json (every government filed in
that county). Stops if a place is missing or its spending does not add up.
Standard library only.
"""

import csv
import json
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

FY = "2025-2026"
CITY, COUNTY = "Cities and Villages", "Counties"
TYPE_ALIASES = {"Municipalities": CITY}
PEERS = 10

INCOME = {
    CITY: [
        ("Property tax", "Property tax"),
        ("Local: sales tax", "Local sales tax"),
        ("Local: motor vehicle tax", "Motor vehicle tax"),
        ("Local: in lieu of tax", "Payments in lieu of taxes"),
        ("Local: nameplate capacity tax", "Wind and solar (nameplate capacity) tax"),
        ("Local: other", "Other local income"),
        ("State: highway allocation", "State highway money"),
        ("State: municipal equalization aid", "State equalization aid"),
        ("State: motor vehicle fee", "State motor vehicle fee"),
        ("State: motor vehicle pro-rate", "State motor vehicle pro-rate"),
        ("State: aid", "State aid"),
        ("State: property tax credit", "State property tax credit"),
        ("State: other", "Other state money"),
        ("Federal receipts", "Federal money"),
        ("Separate utility budgets", "Utilities with their own budget"),
    ],
    COUNTY: [
        ("Property tax", "Property tax"),
        ("Local", "Other local income"),
        ("State", "State money"),
        ("Federal", "Federal money"),
        ("Federal, state and local combined", "Federal, state and local money, combined on the form"),
        ("Other Intergovernmental", "Other intergovernmental money"),
    ],
}
NOT_INCOME = {
    CITY: {"Net cash balance", "Investments", "County treasurer's balance",
           "Beginning balance, separate utility budgets",
           "Subtotal of beginning balances", "Transfers in, other",
           "Transfers in of surplus fees", "Total resources available",
           "Total disbursements and transfers", "Balance forward / cash reserve"},
    COUNTY: {"Beginning balance", "Transfers in", "Total resources available",
             "Balance forward"},
}
PURPOSE_LABELS = {
    "Public safety, other": "Other public safety",
    "Public works, other": "Other public works",
    "Public safety, law enforcement": "Law enforcement",
    "Separate utility budgets": "Utilities with their own budget",
    "Other business-type": "Other business-type services",
    "Wastewater": "Sewer",
    "Solid waste": "Trash and solid waste",
}
CITY_TYPES = [("operating", "Day-to-day operations"),
              ("improvements", "Construction and improvements"),
              ("other_capital", "Equipment and other capital"),
              ("debt_service", "Debt payments"),
              ("other", "Other, including utilities with their own budget")]
COMPARE = {
    CITY: ["Police", "Fire", "Streets", "Culture and recreation",
           "General government", "Water", "Wastewater"],
    COUNTY: ["Public safety, law enforcement", "Highways and roads",
             "General government", "Public health and social services"],
}
RULES = {
    "zero_or_blank_between_values": "is zero or blank between years that have values",
    "unusual_implied_levy": "gives an unusual tax rate for this place",
    "spike_and_return": "jumps or drops for one year, then returns",
    "spends_more_than_available": "shows more spending than money available",
    "newest_year_jump": "changed sharply in the newest year",
    "duplicate_record": "looks like a copy of another record",
    "parts_do_not_sum": "has parts that do not add up",
}
FIELDS = {
    "total_property_tax": "Property tax", "valuation": "Taxable value",
    "total_property_tax/valuation": "Property tax against taxable value",
    "total_resources_available": "Money available",
    "total_disbursements": "Budgeted spending",
}
# Names the state's data spells differently from the place itself
DISPLAY = {"LaVista": "La Vista", "ONeill": "O'Neill", "St Edward": "St. Edward",
           "St Helena": "St. Helena", "St Paul": "St. Paul"}
# Filed a waiver instead of a budget form, so there is nothing to itemize.
WAIVERS = {"anoka"}
# Known oddities in single filings, from the data repository's READMEs.
NOTES = {
    "blair": ["Past years' debt: the state recorded the same amount, $41,334,933.86, for 2022-23 and 2024-25, with $56.9 million in between. Both match the city's own cover pages, so the city may have carried an old figure forward. Ask before using it."],
    "springfield": ["The form lists $28,063,000 in sales tax for 2024-25, against $1.1 million the year before. That is what the page says. Ask the city before using it."],
    "auburn": ["The city raised Water spending by $220,000 but left the old reserve on its utility page, so that page does not add up."],
    "smithfield": ["Balances do not carry from one year to the next on the village's own form."],
    "south-bend": ["The village board had not approved this budget when it was filed, according to the auditor's letter in the same PDF."],
    "omaha": ["Omaha budgets by calendar year. Its 2026 budget appears here as 2025-26."],
    "lincoln": ["Lincoln files a two-year budget, so its past figures are a year older than most cities'."],
    "la-vista": ["La Vista files a two-year budget, so its past figures are a year older than most cities'."],
    "fremont": ["Fremont files a two-year budget. Only the first year is shown."],
    "nenzel": ["Nenzel files a two-year budget. Only the first year is shown."],
    "douglas-county": ["Property tax is $219,335,634 on the cover of the filing and $245,257,865 in its summary. The headline figure uses the cover; the income table uses the summary."],
    "dodge-county": ["Operating spending is $27,988,296 on one page of the filing and $35,555,228 on another."],
    "blaine-county": ["Property tax is $812,152.96 on the cover of the filing and $821,652.96 in its summary."],
    "clay-county": ["The form shows a negative transfer in of $9,551,869.67 for 2024-25."],
    "seward-county": ["The county's own 2024-25 figures are $10,000 off, so that column does not add up."],
    "platte-county": ["An overview page in the filing puts the assessor's and election office's figures on the wrong lines. The figures here come from the departments' own pages."],
}


def num(v: str) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def whole(v: Optional[float]) -> Optional[int]:
    return None if v is None else int(round(v))


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower().replace("'", "")).strip("-")


def read(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    src = Path(sys.argv[1])
    out = Path(__file__).resolve().parent / "data"

    budgets = read(src / "nebraska_budgets_checked.csv")
    history, in_county = defaultdict(dict), defaultdict(list)
    for r in budgets:
        kind = TYPE_ALIASES.get(r["subdivision_type"], r["subdivision_type"])
        history[(kind, r["county_name"], r["subdivision_name"])][r["fiscal_year"]] = r
        if r["fiscal_year"] == FY:
            in_county[r["county_name"]].append(r)

    detail = defaultdict(list)
    for kind, name in ((CITY, "city_detail"), (COUNTY, "county_detail")):
        for r in read(src / name / (name + ".csv")):
            if r["filing_year"] == FY:
                detail[(kind, r["county_name"], r["subdivision_name"])].append(r)
    links, entered = {}, {}
    for r in read(src / "city_detail/filings.csv"):
        if r["filing_year"] == FY:
            key = (CITY, r["county_name"], r["subdivision_name"])
            links[key], entered[key] = r["report_link"], int(r["cells_entered_by_claude"] or 0)
    for r in read(src / "county_detail/filings.csv"):
        key = (COUNTY, r["county_name"], r["county_name"])
        links[key], entered[key] = r["report_link"], int(r["cells_entered_by_claude"] or 0)
    departments = defaultdict(list)
    for r in read(src / "county_detail/department_totals.csv"):
        departments[r["county_name"]].append(r)
    fixes, flags = defaultdict(list), defaultdict(list)
    for name, store in (("corrections.csv", fixes), ("flags.csv", flags)):
        for r in read(src / "validation" / name):
            kind = TYPE_ALIASES.get(r["subdivision_type"], r["subdivision_type"])
            store[(kind, r["county_name"], r["subdivision_name"])].append(r)

    people = [r for r in read(src / "population/population.csv")
              if r["filed_2025_26_budget"] == "yes"]
    places, problems = {}, []
    for p in people:
        kind = p["subdivision_type"]
        key = (kind, p["county_name"], p["subdivision_name"])
        name = DISPLAY.get(p["subdivision_name"], p["subdivision_name"])
        slug = slugify(name)
        if slug in places:
            raise SystemExit(f"Two places share the address {slug}")
        if (key not in detail and slug not in WAIVERS) or key not in links:
            raise SystemExit(f"No filing detail for {key}")
        places[slug] = build_place(key, name, slug, p, history[key], detail[key],
                                   links[key], fixes[key], flags[key],
                                   departments[p["county_name"]], problems)
        places[slug]["entered"] = entered[key]
    if len(places) != 617:
        raise SystemExit(f"Expected 617 places, found {len(places)}")
    for slug in NOTES:
        if slug not in places:
            raise SystemExit(f"A note names an unknown place: {slug}")
    if problems:
        raise SystemExit("Figures that do not add up:\n" + "\n".join(problems))
    compare(places)

    for folder in ("places", "counties"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    for slug, place in places.items():
        place.pop("_rates")
        write(out / "places" / f"{slug}.json", place)
    for county, rows in in_county.items():
        write(out / "counties" / f"{slugify(county)}.json", [
            {"name": r["subdivision_name"], "type": r["subdivision_type"],
             "tax": whole(num(r["total_property_tax"])),
             "spending": whole(num(r["total_disbursements"])),
             "debt": whole(num(r["outstanding_debt_total"])),
             "status": r["filing_status"], "pdf": r["report_link"]}
            for r in sorted(rows, key=lambda r: (r["subdivision_type"], r["subdivision_name"]))])
    write(out / "index.json", [
        {"slug": s, "name": p["name"], "kind": p["kind"], "county": p["county"],
         "population": p["population"]}
        for s, p in sorted(places.items())])
    keep = {f"places/{s}.json" for s in places} | {f"counties/{slugify(c)}.json" for c in in_county}
    for old in out.glob("*/*.json"):
        if f"{old.parent.name}/{old.name}" not in keep:
            old.unlink()
    print(f"{len(places)} places, {len(in_county)} county lists, "
          f"{sum(len(v) for v in in_county.values())} governments")


def write(path: Path, data) -> None:
    """Write a file only if its contents changed."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")


def history_rows(history) -> list:
    return [[y] + [whole(num(history[y][f])) for f in (
        "total_property_tax", "valuation", "outstanding_debt_total",
        "total_resources_available", "total_disbursements")] for y in sorted(history)]


def waiver_place(slug, name, county, pop, history, link) -> dict:
    return {"slug": slug, "name": name, "kind": "city", "county": county,
            "countySlug": slugify(county), "population": int(pop["population_2025"]),
            "pdf": link, "waiver": True, "history": history_rows(history),
            "notes": [f"{name} filed a waiver for 2025-26 instead of a budget form, so there is no income or spending to show."],
            "corrections": [], "flags": [], "_rates": {}}


def build_place(key, name, slug, pop, history, rows, link, fixes, flags, departments, problems):
    kind, county, _ = key
    if slug in WAIVERS:
        return waiver_place(slug, name, county, pop, history, link)
    years = sorted({(r["budget_year"], r["column"]) for r in rows})
    # Forms report two past years and the budget. Saunders County adds a third.
    years = years[-3:]
    order = [y for y, _ in years]
    if len(order) != 3 or order[-1] != FY:
        problems.append(f"{name}: unexpected years {years}")
        return {"_rates": {}}
    val, pages, suspect = {}, defaultdict(dict), set()
    for r in rows:
        k = (r["table"], r["item"], r["category"], r["budget_year"])
        val[k] = val.get(k, 0) + float(r["amount"])
        pages[r["table"]].setdefault(r["budget_year"], r["pdf_page"])
        if r["totals_agree"] != "yes":
            suspect.add((r["table"], r["budget_year"]))

    def line(table, item, cat=""):
        return [val.get((table, item, cat, y)) for y in order]

    def rounded(vals):
        return [whole(v) for v in vals]

    # Income, leaving out starting balances and transfers between own funds
    items = {r["item"] for r in rows if r["table"] == "receipts"}
    known = {i for i, _ in INCOME[kind]} | NOT_INCOME[kind]
    if items - known:
        problems.append(f"{name}: unknown income lines {items - known}")
    income = [{"label": label, "v": rounded(line("receipts", i))}
              for i, label in INCOME[kind] if i in items]
    income_total = [sum(val.get(("receipts", i, "", y), 0) for i, _ in INCOME[kind]) for y in order]

    # Spending by purpose, leaving out transfers
    purposes = []
    names = []
    for r in rows:
        if r["table"] == "spending" and r["item"] != "Total" and r["item"] not in names:
            names.append(r["item"])
    if kind == CITY:
        total = line("spending", "Total", "total")
        moved = [v or 0 for v in line("spending", "Total", "transfers_out")]
        for i in names:
            t, m = line("spending", i, "total"), line("spending", i, "transfers_out")
            net = [None if a is None else a - (b or 0) for a, b in zip(t, m)]
            purposes.append({"label": PURPOSE_LABELS.get(i, i), "v": rounded(net),
                             "operating": rounded(line("spending", i, "operating"))})
        kinds = [{"label": label, "v": rounded(line("spending", "Total", c))}
                 for c, label in CITY_TYPES]
        reserve = line("receipts", "Balance forward / cash reserve")
    else:
        total = line("spending_by_type", "Total")
        moved = [v or 0 for v in line("spending_by_type", "Transfers out")]
        for i in names:
            t, o = val.get(("spending", i, "total", FY)), val.get(("spending", i, "other", FY), 0)
            purposes.append({"label": PURPOSE_LABELS.get(i, i),
                             "v": [None, None, whole(None if t is None else t - o)],
                             "operating": [None, None, whole(val.get(("spending", i, "operating", FY)))]})
        rest = val.get(("spending", "Total", "other", FY), 0) - moved[2]
        if rest > 1:
            purposes.append({"label": "Listed as “other” on the form",
                             "v": [None, None, whole(rest)], "operating": [None] * 3})
        kinds = []
        for r in rows:
            i = r["item"]
            if r["table"] == "spending_by_type" and i not in ("Total", "Transfers out") \
                    and i not in [k["_i"] for k in kinds]:
                kinds.append({"_i": i, "label": {"Operating expenses": "Day-to-day operations",
                              "Capital outlay": "Construction and equipment",
                              "Debt service": "Debt payments"}.get(i, i),
                              "v": rounded(line("spending_by_type", i))})
        for k in kinds:
            k.pop("_i")
        reserve = line("receipts", "Balance forward")
    spending = [None if t is None else t - m for t, m in zip(total, moved)]
    for n, y in enumerate(order):
        for what, group in (("purpose", purposes), ("type", kinds)):
            if kind == COUNTY and what == "purpose" and n < 2:
                continue
            table = "spending" if kind == CITY or what == "purpose" else "spending_by_type"
            got = sum(g["v"][n] or 0 for g in group)
            if spending[n] is not None and abs(got - spending[n]) > 15 and (table, y) not in suspect:
                problems.append(f"{name} {y}: {what} adds to {got:,.0f}, not {spending[n]:,.0f}")
    purposes = [p for p in purposes if any(p["v"])]
    kinds = [k for k in kinds if any(k["v"])]
    income = [i for i in income if any(i["v"])]
    purposes.sort(key=lambda p: -(p["v"][2] or 0))
    income.sort(key=lambda p: -(p["v"][2] or 0))

    now = history.get(FY)
    hist = history_rows(history)
    # The five villages the state lists without totals
    missing = now is None or not num(now["total_disbursements"])

    utilities = []
    for i in dict.fromkeys(r["item"] for r in rows if r["table"] == "utilities"):
        utilities.append({"label": PURPOSE_LABELS.get(i, i),
                          **{c: whole(val.get(("utilities", i, c, FY)))
                             for c in ("beginning_balance", "receipts", "spending", "reserve")}})

    notes = list(NOTES.get(slug, []))
    if missing:
        notes.insert(0, "The state's data has no totals for this village's 2025-26 budget. The income and spending figures come from the filing itself.")
    else:
        gap = abs((total[2] or 0) - num(now["total_disbursements"]))
        if gap > 15:
            problems.append(f"{name}: filing and checked data differ by {gap:,.0f}")

    people = int(pop["population_2025"])
    place = {
        "slug": slug, "name": name,
        "kind": "county" if kind == COUNTY else "city", "county": county,
        "countySlug": slugify(county), "population": people,
        "pdf": link, "years": [{"y": y, "col": c} for y, c in years],
        "stateMissing": missing,
        "debt": None if missing else {
            "principal": whole(num(now["outstanding_debt_principal"])),
            "interest": whole(num(now["outstanding_debt_interest"])),
            "total": whole(num(now["outstanding_debt_total"]))},
        "history": hist,
        "income": income, "incomeTotal": rounded(income_total),
        "purposes": purposes, "kinds": kinds, "spending": rounded(spending),
        "transfers": rounded(moved), "reserve": rounded(reserve),
        "utilities": utilities,
        "pages": {t: [pages[t].get(y) for y in order] for t in pages if t != "cover"},
        "notes": notes,
        "corrections": [{"year": f["fiscal_year"], "field": FIELDS.get(f["field"], f["field"]),
                         "from": f["original_value"], "to": f["corrected_value"],
                         "page": f["pdf_page"], "why": f["evidence"]} for f in fixes],
        "flags": [{"year": f["fiscal_year"], "field": FIELDS.get(f["field"], f["field"]),
                   "why": RULES[f["rule"]]} for f in flags],
    }
    if kind == COUNTY:
        place["taxFunds"] = sorted(
            ({"label": r["item"].title() if r["item"].isupper() else r["item"],
              "v": whole(float(r["amount"]))} for r in rows
             if r["table"] == "property_tax_by_fund" and r["category"] == "total"
             and r["item"] != "Total" and float(r["amount"])), key=lambda r: -r["v"])
        for level in ("department", "fund"):
            got = defaultdict(lambda: [None] * 3)
            page = {}
            for r in departments:
                if r["level"] != level or r["budget_year"] not in order:
                    continue
                n = order.index(r["budget_year"])
                # one fund code can cover two funds; the name on the form tells them apart
                k = (r["fund_code"], r["department_code"]) if level == "department" \
                    else (r["fund_code"], r["name_on_form"] if sum(
                        x["fund_code"] == r["fund_code"] and x["level"] == "fund"
                        and x["budget_year"] == r["budget_year"] for x in departments) > 1 else "")
                got[k][n] = (got[k][n] or 0) + float(r["amount"])
                page[k] = (r["department"] or r["name_on_form"], r["pdf_page"])
            place[level + "s"] = sorted(
                ({"label": page[k][0].title() if page[k][0].isupper() else page[k][0],
                  "page": page[k][1], "v": rounded(v)} for k, v in got.items() if any(v)),
                key=lambda d: -(d["v"][2] or 0))
    # Per-resident figures used to compare similar places
    rates = {}
    if not missing:
        rates["Property tax"] = num(now["total_property_tax"]) / people
        rates["Debt, with interest"] = num(now["outstanding_debt_total"]) / people
    for i in COMPARE[kind]:
        v = val.get(("spending", i, "operating", FY))
        if v:
            rates[i] = v / people
    place["_rates"] = rates
    return place


def compare(places: dict) -> None:
    """Median per-resident figures for the places closest in population."""
    for kind, group in (("city", CITY), ("county", COUNTY)):
        same = [p for p in places.values() if p["kind"] == kind]
        for p in same:
            near = sorted((q for q in same if q is not p), key=lambda q: (
                max(q["population"], p["population"]) / min(q["population"], p["population"]),
                q["slug"]))[:PEERS]
            table = []
            for item in ["Property tax", "Debt, with interest"] + COMPARE[group]:
                theirs = [q["_rates"][item] for q in near if item in q["_rates"]]
                if item in p["_rates"] and len(theirs) >= 5:
                    table.append({"label": PURPOSE_LABELS.get(item, item),
                                  "operating": item in COMPARE[group],
                                  "here": round(p["_rates"][item], 2),
                                  "median": round(statistics.median(theirs), 2),
                                  "n": len(theirs)})
            p["compare"] = table
            p["peers"] = [{"slug": q["slug"], "name": q["name"], "population": q["population"]}
                          for q in sorted(near, key=lambda q: -q["population"])]


if __name__ == "__main__":
    main()
