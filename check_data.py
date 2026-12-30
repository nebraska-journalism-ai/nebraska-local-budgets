#!/usr/bin/env python3
"""Check the app's data against nebraska-budget-data, without using build_data.py.

    python3 check_data.py ../CityBudgets
"""
import csv
import json
import sys
from pathlib import Path

SRC, DATA = Path(sys.argv[1]), Path(__file__).resolve().parent / "data"


def plain(s):
    return "".join(c for c in s.lower() if c.isalnum())


def rows(name):
    with open(SRC / name, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


places = {}
for f in (DATA / "places").glob("*.json"):
    p = json.loads(f.read_text(encoding="utf-8"))
    places[(p["kind"], p["county"], plain(p["name"]))] = p
kinds = {"Counties": "county", "Cities and Villages": "city", "Municipalities": "city"}
bad, checked = [], 0
# Seward's own 2024-25 form is $10,000 off, and Douglas's pages differ by $3
KNOWN = {"Seward County 2024-2025 kinds", "Douglas County 2025-2026 total"}


def same(where, ours, source):
    global checked
    checked += 1
    if ours is None or abs(ours - float(source)) > 1:
        bad.append(f"{where}: app {ours}, source {source}")


# 1. Every year of every headline figure
for r in rows("nebraska_budgets_checked.csv"):
    p = places.get((kinds.get(r["subdivision_type"]), r["county_name"], plain(r["subdivision_name"])))
    if p is None:
        continue
    h = [x for x in p["history"] if x[0] == r["fiscal_year"]]
    if len(h) != 1:
        bad.append(f"{p['name']} {r['fiscal_year']}: {len(h)} rows")
        continue
    for i, f in enumerate(("total_property_tax", "valuation", "outstanding_debt_total",
                           "total_resources_available", "total_disbursements"), 1):
        if r[f] not in ("", "NA", "N/A"):
            same(f"{p['name']} {r['fiscal_year']} {f}", h[0][i], r[f])

# 2. Income, transfers and reserves must account for the whole budget on the form
for name in ("city_detail", "county_detail"):
    for r in rows(f"{name}/{name}.csv"):
        if r["filing_year"] != "2025-2026" or r["totals_agree"] != "yes":
            continue
        p = places[("city" if name[1] == "i" else "county", r["county_name"], plain(r["subdivision_name"]))]
        n = [i for i, y in enumerate(p["years"]) if y["y"] == r["budget_year"]]
        if not n:
            continue
        n = n[0]
        key = (r["table"], r["item"], r["category"])
        if key in (("spending", "Total", "total"), ("spending_by_type", "Total", "")):
            same(f"{p['name']} {r['budget_year']} total", p["spending"][n] + p["transfers"][n]
                 if key[0] == "spending_by_type" or name == "city_detail" or n == 2 else None, r["amount"])
        elif key in (("receipts", "Property tax", ""),):
            line = [i for i in p["income"] if i["label"] == "Property tax"]
            if float(r["amount"]):
                same(f"{p['name']} {r['budget_year']} property tax", line and line[0]["v"][n], r["amount"])

# 3. Rows shown must add to the total shown
for p in places.values():
    if p.get("waiver"):
        continue
    for n in range(3):
        for part, total in (("income", "incomeTotal"), ("kinds", "spending"), ("purposes", "spending")):
            if part == "purposes" and p["kind"] == "county" and n < 2:
                continue
            if p[total][n] is not None:
                got = sum(x["v"][n] or 0 for x in p[part])
                checked += 1
                if abs(got - p[total][n]) > 20:
                    bad.append(f"{p['name']} {p['years'][n]['y']} {part}: rows {got:,}, total {p[total][n]:,}")
bad = [b for b in bad if b.split(":")[0] not in KNOWN]
print(f"{len(places)} places, {checked:,} figures checked, {len(bad)} problems")
print("\n".join(bad[:40]))
sys.exit(bool(bad))
