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
        for r in csv.DictReader(f):
            # An unquoted comma would cut off the text on the page
            if None in r or None in r.values():
                sys.exit(f"{name}: a row has the wrong number of columns: {list(r.values())[:4]}")
            yield r


places = {}
for f in (DATA / "places").glob("*.json"):
    p = json.loads(f.read_text(encoding="utf-8"))
    places[(p["kind"], p.get("filedUnder") or p["county"], plain(p.get("listedAs") or p["name"]))] = p
kinds = {"Counties": "county", "Cities and Villages": "city", "Municipalities": "city",
         "School Districts": "school", "Natural Resources Districts": "district",
         "Community Colleges": "district", "ESUs": "district",
         "Sanitary Improvement Districts": "sid", "Miscellaneous Districts": "agency",
         "Fire Districts": "fire", "Townships": "township", "Airport Authorities": "airport",
         "Agricultural Societies": "fair", "Cemetery Districts": "cemetery"}
SPECIAL = {"Miscellaneous Districts", "Health Care Facilities", "Historical Societies",
           "Community Redevelopment Author", "Road Improvement Districts", "Water Districts"}
# School taxes the state's data gets wrong, which the app must leave out
withheld = {(r["county_name"], r["subdivision_name"], r["fiscal_year"])
            for r in rows("validation/flags.csv") if r["rule"] == "common_levy_missing"}
# Cemetery districts' past forms that leave taxable value blank, where the state's 0 means missing
no_value = {(r["subdivision_name"], r["fiscal_year"]) for r in rows("validation/reviewed.csv")
            if r["outcome"] == "not_on_filing" and r["field"] == "valuation"}
schools = set()
bad, checked = [], 0
# Seward's own 2024-25 form is $10,000 off, and Douglas's pages differ by $3.
# The state lists Hardy's 2001-02 budget twice, once with blanks; the app uses the full one.
KNOWN = {"Seward County 2024-2025 kinds", "Douglas County 2025-2026 total",
         "Hardy 2001-2002 total_resources_available", "Hardy 2001-2002 total_disbursements"}


def same(where, ours, source):
    global checked
    checked += 1
    if ours is None or abs(ours - float(source)) > 1:
        bad.append(f"{where}: app {ours}, source {source}")


# 1. Every year of every headline figure
for r in rows("nebraska_budgets_checked.csv"):
    p = places.get((kinds.get(r["subdivision_type"]), r["county_name"], plain(r["subdivision_name"])))
    if p is None and r["subdivision_type"] in SPECIAL:
        p = places.get(("special", r["county_name"], plain(r["subdivision_name"])))
        if p is None and r["fiscal_year"] == "2025-2026" and r["filing_status"] != "no_data":
            bad.append(f"{r['subdivision_name']}: no page")
        if p is None:
            continue
    if p is None:
        if r["subdivision_type"] in kinds and kinds[r["subdivision_type"]] in ("school", "district", "sid", "fire", "township", "airport", "fair", "cemetery") and r["fiscal_year"] == "2025-2026":
            bad.append(f"{r['subdivision_name']}: no page")
        continue
    if p["kind"] == "school":
        schools.add(p["slug"])
    h = [x for x in p["history"] if x[0] == r["fiscal_year"]]
    if len(h) != 1:
        bad.append(f"{p['name']} {r['fiscal_year']}: {len(h)} rows")
        continue
    if p["kind"] in ("sid", "fire", "township", "airport", "fair", "cemetery", "special") and r["filing_status"] == "no_data":
        checked += 1
        if h[0][1:] != [None] * 5:
            bad.append(f"{p['name']} {r['fiscal_year']}: shows figures for a year with none")
        continue
    for i, f in enumerate(("total_property_tax", "valuation", "outstanding_debt_total",
                           "total_resources_available", "total_disbursements"), 1):
        if i == 1 and (r["county_name"], r["subdivision_name"], r["fiscal_year"]) in withheld:
            checked += 1
            if h[0][1] is not None:
                bad.append(f"{p['name']} {r['fiscal_year']}: shows a tax figure known to be wrong")
        elif p["kind"] == "special" and (f == "valuation" or p["type"] == "health") and not float(r[f] or 0):
            # A $0 taxable value means missing, and health departments' forms have no place for tax, value or debt
            checked += 1
            if h[0][i] is not None and not (p["type"] == "health" and i > 3 and h[0][i] == 0):
                bad.append(f"{p['name']} {r['fiscal_year']} {f}: app {h[0][i]}, source has none")
        elif p["kind"] == "special" and p["type"] == "health" and i < 4:
            # South Heartland's 2004-05 record has a stray taxable value; the page leaves it out
            checked += 1
            if h[0][i] is not None or (p["slug"], r["fiscal_year"], f) != ("south-heartland-district-health-department", "2004-2005", "valuation"):
                bad.append(f"{p['name']} {r['fiscal_year']} {f}: health department figure not expected")
        elif p["kind"] == "cemetery" and f == "valuation" and (r["subdivision_name"], r["fiscal_year"]) in no_value:
            checked += 1
            if h[0][2] is not None or not any("taxable value blank" in n and f"{r['fiscal_year'][:5]}{r['fiscal_year'][7:]}" in n for n in p["notes"]):
                bad.append(f"{p['name']} {r['fiscal_year']}: missing taxable value not explained")
        elif r[f] not in ("", "NA", "N/A"):
            same(f"{p['name']} {r['fiscal_year']} {f}", h[0][i], r[f])

        elif h[0][i] is not None:
            bad.append(f"{p['name']} {r['fiscal_year']} {f}: app {h[0][i]}, source blank")
if len(schools) != sum(p["kind"] == "school" for p in places.values()):
    bad.append("A school page has no record in the source")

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
    if p.get("waiver") or p["kind"] in ("school", "district", "sid", "agency", "fire", "township", "airport", "fair", "cemetery", "special"):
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

# 4. Every school spending figure in the source must appear on that school's page, and nothing else
LABELS = {"General": "General Fund", "Bond": "Bond payments", "Special Building": "Special building",
          "School Nutrition": "School meals (nutrition)", "Employee Benefit": "Employee benefits",
          "Student Fee": "Student fees", "Qualified Capital Purpose Undertaking": "Qualified capital purpose",
          "CICF": "“CICF,” as labeled on the form"}
expected = {}
for r in rows("school_detail/school_detail.csv"):
    p = places[("school", r["county_name"], plain(r["subdivision_name"]))]
    n = [y["y"] for y in p["years"]].index(r["budget_year"])
    if p["years"][n]["col"] != r["column"]:
        bad.append(f"{p['name']} {r['budget_year']}: wrong basis")
    where = f"{p['name']} {r['budget_year']} {r['item']} {r['category']}"
    if r["table"] == "general_fund" or (r["category"] == "spending" and r["item"] != "Total"):
        part = "purposes" if r["table"] == "general_fund" else "funds"
        label = r["item"] if part == "purposes" else LABELS.get(r["item"], r["item"])
        hit = [x["v"][n] for x in p[part] if x["label"] == label]
        same(where, hit[0] if len(hit) == 1 else None, r["amount"])
        expected[(p["slug"], part)] = expected.get((p["slug"], part), 0) + 1
        if r["item"] == "General":
            same(where, p["general"][n], r["amount"])
    elif r["category"] == "spending":
        same(where, p["spending"][n], r["amount"])
    elif r["item"] == "Total" and r["category"] in ("ending_balance", "cash_reserve"):
        same(where, p["reserve"][n], r["amount"])
    elif r["category"] == "spending_special_education":
        same(where, p["special"][n], r["amount"])
        expected[(p["slug"], "special")] = expected.get((p["slug"], "special"), 0) + 1
for p in places.values():
    if p["kind"] != "school":
        continue
    for part in ("funds", "purposes"):
        shown = sum(v is not None for x in p[part] for v in x["v"])
        if shown != expected.get((p["slug"], part), 0):
            bad.append(f"{p['name']} {part}: {shown} figures shown, {expected.get((p['slug'], part), 0)} in the source")
    if sum(v is not None for v in p["special"]) != expected.get((p["slug"], "special"), 0):
        bad.append(f"{p['name']} special education: figures do not match the source")

# 5. School income: group the source's accounts again and compare with each page
GROUP = {"Local": "Local", "State": "State", "Federal": "Federal", "Other": "Other"}
RENAMED = {"State aid": "State aid (the main school formula)", "Property tax credits": "Property tax credits paid by the state",
           "Homestead exemption": "Homestead exemption, repaid by the state"}
school = {plain(r["subdivision_name"]): r for r in rows("school_income/budget_2025_26.csv")}
want, sums = {}, {}
for r in rows("school_income/actual_income.csv"):
    if r["subdivision_name"]:
        k = plain(r["subdivision_name"]), r["budget_year"], GROUP[r["source"]], RENAMED.get(r["line"], r["line"])
        want[k] = want.get(k, 0) + int(r["amount"])
for r in rows("school_income/state_totals.csv"):
    if r["subdivision_name"]:
        k = plain(r["subdivision_name"]), r["budget_year"]
        sums[k] = sums.get(k, 0) + int(r["total_receipts"])
used = 0
for p in places.values():
    if p["kind"] != "school" or p["learningCommunity"]:
        continue
    who = [k for k, r in school.items() if r["report_link"] == p["pdf"]]
    if len(who) != 1:
        bad.append(f"{p['name']}: no single income record")
        continue
    who, m = who[0], p["moneyIn"]
    for n, y in enumerate(m["years"]):
        shown = {(who, y, g["source"], x["label"]): x["v"][n] for g in m["groups"] for x in g["lines"] if x["v"][n]}
        real = {k: v for k, v in want.items() if k[:2] == (who, y) and v}
        used += len(real)
        checked += len(real) + 1
        if shown != real:
            bad.append(f"{p['name']} {y} income: lines differ from the source")
        if abs((m["total"][n] or 0) - sums.get((who, y), 0)) > 5:
            bad.append(f"{p['name']} {y} income: total differs from the state's own total")
    r, b = school[who], p["budgetIn"]
    for col, key in (("property_tax", "tax"), ("state_aid", "aid"), ("motor_vehicle_taxes", "vehicles"),
                     ("official_state_aid_to_be_paid", "official"), ("official_state_aid_calculated", "calculated")):
        checked += 1
        if (b[key] is None) != (r[col] == "") or (r[col] and abs(b[key] - float(r[col])) > 1):
            bad.append(f"{p['name']} 2025-26 income: {col} differs from the source")
if used != sum(1 for v in want.values() if v):
    bad.append("Some school income in the source is not on any page")

# 6. Enrollment, and per-student figures worked out again from the source files
pupils, state = {}, 0
for r in rows("enrollment/enrollment.csv"):
    pupils.setdefault((r["county_name"], plain(r["subdivision_name"])), {})[r["school_year"]] = r
    state += int(r["students"]) if r["school_year"] == "2025-2026" else 0
listed, shown = {}, 0
for k, r in school.items():
    p = next(q for q in places.values() if q["kind"] == "school" and q["pdf"] == r["report_link"])
    e = pupils[(r["county_name"], k)]
    listed[p["slug"]] = e, k, p
    shown += p["students"]["total"]
    same(f"{p['name']} preschool", p["students"]["preschool"], e["2025-2026"]["prekindergarten"])
    same(f"{p['name']} students in 2024-25", p["students"]["incomeYear"], e["2024-2025"]["students"])
    for h in p["history"]:
        checked += 1
        real = int(e[h[0]]["students"]) if h[0] in e and h[0] >= "2006" else None
        if h[6] != real:
            bad.append(f"{p['name']} {h[0]} students: app {h[6]}, source {real}")
if shown != state or len(listed) != 244:
    bad.append(f"Students on {len(listed)} pages add to {shown:,}, not {state:,}")


def per_student(slug, label):
    e, k, p = listed[slug]
    if label.startswith(("Property", "Bond")):
        return p["history"][-1][1 if label[0] == "P" else 3] / int(e["2025-2026"]["students"])
    if label.startswith("General"):
        top = p["general"][1]
    elif label.startswith("State aid"):
        top = want.get((k, "2024-2025", "State", RENAMED["State aid"]), 0)
    else:
        top = sum(v for x, v in want.items() if x[:3] == (k, "2024-2025", "Federal"))
    return top / int(e["2024-2025"]["students"])


for slug, (e, k, p) in listed.items():
    size = int(e["2025-2026"]["students"])
    gap = {s: max(size, n) / min(size, n) for s, (x, _, _) in listed.items() if s != slug
           for n in [int(x["2025-2026"]["students"])]}
    if sorted(gap[q["slug"]] for q in p["peers"]) != sorted(gap.values())[:10]:
        bad.append(f"{p['name']}: similar districts are not the closest in enrollment")
    if len(p["compare"]) < 4:
        bad.append(f"{p['name']}: only {len(p['compare'])} comparisons")
    for c in p["compare"]:
        same(f"{p['name']} {c['label']} per student", c["here"], per_student(slug, c["label"]))
        theirs = sorted(v for v in (per_student(q["slug"], c["label"]) for q in p["peers"]
                        if listed[q["slug"]][2]["general"][1] or not c["label"].startswith("General"))
                        if v or c["label"].startswith(("State", "Federal")))
        half = len(theirs) // 2
        same(f"{p['name']} {c['label']} middle", c["median"], (theirs[half] + theirs[-half - 1]) / 2)
        if len(theirs) != c["n"]:
            bad.append(f"{p['name']} {c['label']}: compared with {c['n']}, expected {len(theirs)}")

# 7. Districts that cross county lines, read again from the Department of Revenue's own list
sys.path.insert(0, str(SRC))
from compare_revenue import read_xlsx  # noqa: E402

KIND = {"NAT. RESOURCE DIST.": "nrd", "COMMUNITY COLLEGE": "college", "ED. SERV. UNIT": "esu"}
real, whole_county = {}, {}
for r in next(iter(read_xlsx(SRC / "revenue/taxsubdiv_allcnty_compvtr_2024-2025.xlsx").values())).values():
    if r.get("O") in KIND:
        name = plain(r["P"].replace("ESU", "").replace("&", "and"))
        real.setdefault((KIND[r["O"]], name), {})[plain(r["N"])] = float(r["U"])
    elif r.get("O") == "COUNTY":
        whole_county[plain(r["N"])] = float(r["U"])
districts = [p for p in places.values() if p["kind"] == "district"]
if len(districts) != 47 or len(real) != 46:
    bad.append(f"{len(districts)} district pages and {len(real)} districts in the source")
matched = set()
for p in districts:
    core = plain(p["listedAs"])
    for word in ("nrd", "communitycollege", "educationalserviceunit"):
        core = core.replace(word, "")
    source = real.get((p["type"], core), {})
    matched.add((p["type"], core))
    shown = {plain(c["name"][:-len(" County")]): c for c in p["counties"]}
    if set(shown) != set(source) or (not source and p["history"][-1][1]):
        bad.append(f"{p['name']}: counties differ from the source")
    for name, value in source.items():
        if name not in shown:
            continue
        same(f"{p['name']} in {name}", shown[name]["value"], value)
        if abs(shown[name]["share"] - value / sum(source.values())) > 0.0001:
            bad.append(f"{p['name']} in {name}: wrong share")
        listed_there = [x for x in json.loads((DATA / "counties" / f"{shown[name]['slug']}.json").read_text(encoding="utf-8")) if x.get("slug") == p["slug"]]
        if len(listed_there) != 1 or listed_there[0]["tax"] != p["history"][-1][1] or listed_there[0]["share"] != shown[name]["share"]:
            bad.append(f"{p['name']}: missing or wrong on the {name} county list")
if set(real) - matched:
    bad.append(f"Districts with no page: {sorted(set(real) - matched)}")
for name, value in whole_county.items():
    for kind in KIND.values():
        checked += 1
        got = sum(v.get(name, 0) for (k, _), v in real.items() if k == kind)
        if abs(got / value - 1) > 0.001:
            bad.append(f"{name}: {kind} districts cover {got / value:.1%} of its taxable value")
for f in (DATA / "counties").glob("*.json"):
    for x in json.loads(f.read_text(encoding="utf-8")):
        if x.get("slug") and plain(f.stem.replace("-county", "")) not in {plain(c["name"][:-7]) for p in districts if p["slug"] == x["slug"] for c in p["counties"]}:
            bad.append(f"{x['name']}: listed in {f.stem} but does not tax it")

# 8. Sanitary and improvement districts, against what the filings say
sids = {p["name"]: p for p in places.values() if p["kind"] == "sid"}
filings = list(rows("validation/sid_filings_2025_check.csv"))
names = {r["subdivision_name"]: r["county_description"] for r in rows("sid_names/sarpy_sid_names.csv")}
if len(sids) != 370 or {r["subdivision_name"] for r in filings} != set(sids):
    bad.append(f"{len(sids)} SID pages and {len(filings)} SID filings")
for r in filings:
    p = sids[r["subdivision_name"]]
    if bool(p.get("waiver")) != (r["budget_filing"] == "") or bool(p.get("debt")) == bool(p.get("waiver")):
        bad.append(f"{p['name']}: waiver shown wrong")
    if not p.get("waiver"):
        for i, f in enumerate(("property_tax", "valuation", "debt", "resources", "budget"), 1):
            same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"])
        same(f"{p['name']} debt parts", p["debt"]["principal"] + p["debt"]["interest"], r["debt_filing"])
        same(f"{p['name']} debt total", p["debt"]["total"], r["debt_filing"])
    checked += 1
    if bool(p["nickname"]) != (p["name"] in names) or not names.get(p["name"], "").startswith(p["nickname"]):
        bad.append(f"{p['name']}: wrong subdivision name")
# 9. Five Omaha and Lincoln agencies, against what the filings say
agencies = {p["listedAs"]: p for p in places.values() if p["kind"] == "agency"}
filings = {r["subdivision_name"]: r for r in rows("validation/agency_filings_2025_check.csv")}
if len(agencies) != 5 or set(filings) != set(agencies):
    bad.append(f"{len(agencies)} agency pages and {len(filings)} agency filings")
values = {r["subdivision_name"]: float(r["valuation"]) for r in rows("nebraska_budgets_checked.csv")
          if r["fiscal_year"] == "2025-2026" and r["subdivision_type"] in ("Counties", "Cities and Villages", "Municipalities") and r["valuation"]}
for name, p in agencies.items():
    r = filings[name]
    for i, f in enumerate(("property_tax", "valuation", "debt", "resources", "budget"), 1):
        same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"])
    same(f"{p['name']} debt parts", p["debt"]["principal"] + p["debt"]["interest"], r["debt_filing"])
    same(f"{p['name']} debt total", p["debt"]["total"], r["debt_filing"])
    # The pages say which property each one taxes; the taxable values must agree
    same(f"{p['name']} area taxed", values["Omaha" if p["type"] == "transit" else p["county"]], r["valuation_filing"])
    if p.get("twoRates"):
        same(f"{p['name']} county value", p["twoRates"]["county"]["value"], values[p["county"]])
        same(f"{p['name']} city value", p["twoRates"]["city"]["value"], values["Lincoln"])
        same(f"{p['name']} two taxes", p["twoRates"]["county"]["tax"] + p["twoRates"]["city"]["tax"], r["property_tax_filing"])
    there = [x for x in json.loads((DATA / "counties" / f"{p['countySlug']}.json").read_text(encoding="utf-8")) if x.get("page") == p["slug"]]
    if len(there) != 1 or there[0]["tax"] != p["history"][-1][1]:
        bad.append(f"{p['name']}: missing or wrong on its county's list")
# 10. Fire districts, against what the filings say and the Department of Revenue's own list
fires = {p["listedAs"]: p for p in places.values() if p["kind"] == "fire"}
filings = {r["subdivision_name"]: r for r in rows("validation/fire_filings_2025_check.csv")}
if len(fires) != 410 or set(filings) != set(fires):
    bad.append(f"{len(fires)} fire district pages and {len(filings)} filings")
fixed = {(r["subdivision_name"], r["field"]) for r in rows("validation/corrections.csv")
         if r["subdivision_type"] == "Fire Districts" and r["fiscal_year"] == "2025-2026"}
revenue = {r["auditor_name"]: r for r in rows("validation/revenue_comparison.csv")
           if r["tax_year"] == "2025" and r["subdivision_type"] == "Fire Districts"}
# Revenue's rows, by the name each county uses: {name: [(county, value)]}
listed, seen, per_county = {}, set(), {}
for r in next(iter(read_xlsx(SRC / "revenue/taxsubdiv_allcnty_compvtr_2024-2025.xlsx").values())).values():
    if r.get("O") == "FIRE DIST.":
        listed.setdefault(" ".join(r["P"].split()), []).append((plain(r["N"]), round(float(r["U"]))))
for name, p in fires.items():
    r = filings[name]
    for i, f in enumerate(("property_tax", "valuation", "debt", "resources", "budget"), 1):
        same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"] or r[f + "_state"])
    for f, field in (("property_tax", "total_property_tax"), ("valuation", "valuation"), ("debt", "outstanding_debt_total"),
                     ("resources", "total_resources_available"), ("budget", "total_disbursements")):
        if (r[f + "_agrees"] == "no") != ((name, field) in fixed):
            bad.append(f"{p['name']} {f}: check file and corrections disagree")
    same(f"{p['name']} debt parts", p["debt"]["principal"] + p["debt"]["interest"], r["debt_filing"])
    same(f"{p['name']} debt total", p["debt"]["total"], r["debt_filing"])
    if bool(p.get("valueBlank")) != (r["valuation_filing"] == "") or p.get("valueBlank") and not any("taxable value blank" in n for n in p["notes"]):
        bad.append(f"{p['name']}: blank taxable value not explained")
    if ("but budgets $" in r["note"]) != any("reports no bond debt" in n for n in p["notes"]):
        bad.append(f"{p['name']}: debt note missing or extra")
    joined = f" / {revenue[name]['revenue_name']} / "  # some names contain a slash too
    named = [n for n in listed if f" / {n} / " in joined]
    shown = {plain(x["name"][:-len(" County")]): x for x in p["counties"]}
    for county, x in shown.items():
        hits = [(n, county, v) for n in named for c, v in listed.get(n, []) if c == county and v == x["value"]]
        checked += 1
        if len(hits) != 1 or hits[0] in seen:
            bad.append(f"{p['name']} in {county}: not matched to one row in the source")
        seen.update(hits)
        if abs(x["share"] - x["value"] / sum(y["value"] for y in shown.values())) > 0.0001:
            bad.append(f"{p['name']} in {county}: wrong share")
        per_county.setdefault(x["slug"], set()).add(p["slug"])
    same(f"{p['name']} all counties", sum(x["value"] for x in shown.values()), revenue[name]["revenue_valuation"])
if len(seen) != sum(len(v) for v in listed.values()):
    bad.append(f"{len(seen)} county shares shown, {sum(len(v) for v in listed.values())} in the source")
for f in (DATA / "counties").glob("*.json"):
    there = [x for x in json.loads(f.read_text(encoding="utf-8")) if x["type"] == "Fire Districts"]
    if sorted(x["page"] for x in there) != sorted(per_county.get(f.stem, ())):
        bad.append(f"{f.stem}: fire districts listed do not match those that tax property there")
    for x in there:
        p = next(q for q in fires.values() if q["slug"] == x["page"])
        checked += 1
        if (x["tax"], x["spending"], x["debt"]) != tuple(p["history"][-1][i] for i in (1, 5, 3)) or x.get("home", p["county"]) != p["county"] or ("home" in x) == (p["countySlug"] == f.stem):
            bad.append(f"{p['name']}: wrong on the {f.stem} list")
# 11. Townships, airports and agricultural societies, against what the filings say
GROUPS = {"Townships": ("township", 330), "Airport Authorities": ("airport", 48), "Agricultural Societies": ("fair", 82)}
small = {(p["kind"], p["listedAs"]): p for p in places.values() if p["kind"] in ("township", "airport", "fair")}
filings = {(GROUPS[r["subdivision_type"]][0], r["subdivision_name"]): r for r in rows("validation/township_airport_fair_filings_2025_check.csv")}
if set(filings) != set(small) or any(sum(k == kind for k, _ in small) != n for kind, n in GROUPS.values()):
    bad.append(f"{len(small)} township, airport and fair pages and {len(filings)} filings")
fixed = {(GROUPS[r["subdivision_type"]][0], r["subdivision_name"], r["field"]) for r in rows("validation/corrections.csv")
         if r["subdivision_type"] in GROUPS and r["fiscal_year"] == "2025-2026"}
revenue = {(GROUPS[r["subdivision_type"]][0], r["auditor_name"]): r for r in rows("validation/revenue_comparison.csv")
           if r["tax_year"] == "2025" and r["subdivision_type"] in GROUPS}
on_lists = {}
for f in (DATA / "counties").glob("*.json"):
    for x in json.loads(f.read_text(encoding="utf-8")):
        if x["type"] in GROUPS:
            on_lists.setdefault(x["page"], []).append((f.stem, x))
if set(on_lists) != {p["slug"] for p in small.values()}:
    bad.append("township, airport and fair county lists do not match the pages")
for key, p in small.items():
    r = filings[key]
    there = on_lists.get(p["slug"], [])
    checked += 1
    if len(there) != 1 or there[0][0] != p["countySlug"] or (there[0][1]["name"], there[0][1]["pdf"]) != (p["name"], p["pdf"]):
        bad.append(f"{p['name']}: missing or wrong on its county's list")
    if bool(p.get("waiver")) != (r["budget_filing"] == "") or bool(p.get("waiver")) == bool(p.get("debt")):
        bad.append(f"{p['name']}: waiver shown wrong")
    if p.get("waiver"):
        if there and there[0][1]["status"] != "no_data" or not any("waiver" in n for n in p["notes"]):
            bad.append(f"{p['name']}: waiver not explained")
        continue
    if there and (there[0][1]["tax"], there[0][1]["spending"], there[0][1]["debt"]) != tuple(p["history"][-1][i] for i in (1, 5, 3)):
        bad.append(f"{p['name']}: wrong figures on its county's list")
    for i, (f, field) in enumerate((("property_tax", "total_property_tax"), ("valuation", "valuation"), ("debt", "outstanding_debt_total"),
                                    ("resources", "total_resources_available"), ("budget", "total_disbursements")), 1):
        same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"] or r[f + "_state"])
        if (r[f + "_agrees"] == "no") != (key + (field,) in fixed):
            bad.append(f"{p['name']} {f}: check file and corrections disagree")
    same(f"{p['name']} debt parts", p["debt"]["principal"] + p["debt"]["interest"], r["debt_filing"])
    same(f"{p['name']} debt total", p["debt"]["total"], r["debt_filing"])
    owes = [n for n in p["notes"] if "budget includes" in n]
    paid = [float(r[k]) for k in ("bond_payments", "airport_loan_payments", "bank_loan_payments", "other_debt_payments") if r[k] and float(r[k])]
    checked += 1
    if len(owes) != bool(paid) or any(f"${v:,.2f}".replace(".00", "") not in owes[0] for v in paid) or paid and owes[0].count("$") != len(paid) + ("The $0" in owes[0]):
        bad.append(f"{p['name']}: debt payments missing or wrong in its note")
    blank = r["valuation_agrees"] == "blank on form" and float(r["valuation_state"]) > 0
    if bool(p.get("valueBlank")) != blank or blank and not any("taxable value blank" in n for n in p["notes"]):
        bad.append(f"{p['name']}: blank taxable value not explained")
    if p["revenue"] != revenue[key]["finding"] or p["revenue"] in ("tax_differs", "valuation_differs") and not any("Department of Revenue lists" in n for n in p["notes"]):
        bad.append(f"{p['name']}: Department of Revenue comparison shown wrong")
    v = revenue[key]
    more = p["kind"] == "township" and float(v["revenue_tax_levied"] or 0) > 1.01 * float(v["auditor_tax_requested"] or 0)
    if more:
        paid, shown = f"{100 * float(v['revenue_tax_levied']) / float(v['revenue_valuation']):.3f}", f"{100 * float(r['property_tax_filing']) / p['history'][-1][2]:.3f}"
        wanted = "too small to change the rate" if paid == shown else f"about ${paid} per $100, not the ${shown}"
    if bool(p.get("levied")) != more or more and not any(wanted in n for n in p["notes"]):
        bad.append(f"{p['name']}: higher levied rate not explained")
    # The pages say whose property is taxed, so the taxable values must agree (within 0.6%)
    if p["kind"] != "township" and p["history"][-1][1]:
        whose = p["county"] if p["area"] == "county" else p["city"].replace("'", "")
        checked += 1
        if abs(p["history"][-1][2] / values[whose] - 1) > 0.006:
            bad.append(f"{p['name']}: taxable value is not {whose}'s")
# 12. Cemetery districts, against what the filings say and the Department of Revenue's own list
cems = {p["listedAs"]: p for p in places.values() if p["kind"] == "cemetery"}
filings = {r["subdivision_name"]: r for r in rows("validation/cemetery_filings_2025_check.csv")}
if len(cems) != 84 or set(filings) != set(cems):
    bad.append(f"{len(cems)} cemetery district pages and {len(filings)} filings")
fixed = {(r["subdivision_name"], r["field"]) for r in rows("validation/corrections.csv")
         if r["subdivision_type"] == "Cemetery Districts" and r["fiscal_year"] == "2025-2026"}
revenue = {r["auditor_name"]: r for r in rows("validation/revenue_comparison.csv")
           if r["tax_year"] == "2025" and r["subdivision_type"] == "Cemetery Districts"}
listed, seen, per_county = {}, set(), {}
for r in next(iter(read_xlsx(SRC / "revenue/taxsubdiv_allcnty_compvtr_2024-2025.xlsx").values())).values():
    if r.get("O") == "MISC. DIST." and r["P"].startswith("CEMETERY") and float(r["V"]):
        listed.setdefault(" ".join(r["P"].split()), []).append((plain(r["N"]), round(float(r["U"]))))
for name, p in cems.items():
    r = filings[name]
    checked += 1
    waiver = r["budget_filing"] == ""
    if bool(p.get("waiver")) != waiver or bool(p.get("debt")) == waiver or bool(p["counties"]) == waiver or waiver and not any("filed a one-page waiver" in n for n in p["notes"]):
        bad.append(f"{p['name']}: waiver shown wrong")
    if waiver:
        per_county.setdefault(p["countySlug"], set()).add(p["slug"])
        continue
    for i, (f, field) in enumerate((("property_tax", "total_property_tax"), ("valuation", "valuation"), ("debt", "outstanding_debt_total"),
                                    ("resources", "total_resources_available"), ("budget", "total_disbursements")), 1):
        same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"])
        if (r[f + "_agrees"] == "no") != ((name, field) in fixed):
            bad.append(f"{p['name']} {f}: check file and corrections disagree")
    if (float(r["property_tax_filing"]) > 0.00017 * float(r["valuation_filing"])) != any("before calling the rate a violation" in n for n in p["notes"]):
        bad.append(f"{p['name']}: tax rate above the usual limit not explained")
    if p["revenue"] != "agrees" or revenue[name]["finding"] != "agrees":
        bad.append(f"{p['name']}: Department of Revenue comparison shown wrong")
    named = revenue[name]["revenue_name"].split(" / ")
    for x in p["counties"]:
        county = plain(x["name"][:-len(" County")])
        hits = [(n, c, v) for n in named for c, v in listed.get(n, []) if c == county and v == x["value"]]
        checked += 1
        if len(hits) != 1 or hits[0] in seen:
            bad.append(f"{p['name']} in {county}: not matched to one row in the source")
        seen.update(hits)
        if abs(x["share"] - x["value"] / sum(y["value"] for y in p["counties"])) > 0.0001:
            bad.append(f"{p['name']} in {county}: wrong share")
        per_county.setdefault(x["slug"], set()).add(p["slug"])
    same(f"{p['name']} all counties", sum(x["value"] for x in p["counties"]), revenue[name]["revenue_valuation"])
if len(seen) != sum(len(v) for v in listed.values()):
    bad.append(f"{len(seen)} cemetery district county shares shown, {sum(len(v) for v in listed.values())} in the source")
for f in (DATA / "counties").glob("*.json"):
    there = [x for x in json.loads(f.read_text(encoding="utf-8")) if x["type"] == "Cemetery Districts"]
    if f.stem != "multiple-counties" and sorted(x["page"] for x in there) != sorted(per_county.get(f.stem, ())):
        bad.append(f"{f.stem}: cemetery districts listed do not match those that tax property there")
    for x in there:
        p = next(q for q in cems.values() if q["slug"] == x["page"])
        checked += 1
        figures = tuple(p["history"][-1][i] for i in (1, 5, 3))
        if (x["name"], x["pdf"]) != (p["name"], p["pdf"]) or not p.get("waiver") and (x["tax"], x["spending"], x["debt"]) != figures or (x["status"] == "no_data") != bool(p.get("waiver")):
            bad.append(f"{p['name']}: wrong on the {f.stem} list")
        if f.stem != "multiple-counties" and x.get("home", p["county"]) != p["county"] or f.stem != "multiple-counties" and ("home" in x) == (p["countySlug"] == f.stem):
            bad.append(f"{p['name']}: wrong home county on the {f.stem} list")
# 13. Hospital, public health and other special districts, against what the filings say, the Department
# of Revenue's own list and the counties each health department says it serves
specials = {p["listedAs"]: p for p in places.values() if p["kind"] == "special"}
filings = {r["subdivision_name"]: r for r in rows("validation/special_filings_2025_check.csv")}
if len(specials) != 76 or {n for n, r in filings.items() if r["budget_filing"]} != set(specials):
    bad.append(f"{len(specials)} special district pages and {len(filings)} filings")
fixed = {(r["subdivision_name"], r["field"]) for r in rows("validation/corrections.csv")
         if r["subdivision_type"] in SPECIAL and r["fiscal_year"] == "2025-2026"}
revenue = {r["auditor_name"]: r for r in rows("validation/revenue_comparison.csv")
           if r["tax_year"] == "2025" and r["subdivision_type"] in SPECIAL}
listed, per_county = {}, {}
for r in next(iter(read_xlsx(SRC / "revenue/taxsubdiv_allcnty_compvtr_2024-2025.xlsx").values())).values():
    if r.get("O") == "MISC. DIST.":
        listed.setdefault(" ".join(r["P"].split()), []).append((plain(r["N"]), round(float(r["U"])), float(r["V"])))
county_slugs = {p["slug"] for p in places.values() if p["kind"] == "county"}
WHAT = {"Health Care Facilities": ("hospital", "health"), "Historical Societies": ("history",), "Community Redevelopment Author": ("cra",),
        "Road Improvement Districts": ("road",), "Water Districts": ("drainage",),
        "Miscellaneous Districts": ("hall", "jparec", "jpafair", "jpacareer", "reclamation", "safety", "sanitary")}
for name, p in specials.items():
    r, v = filings[name], revenue[name]
    health = r["valuation_agrees"] == "not on form"
    checked += 1
    if p["type"] not in WHAT[r["subdivision_type"]] or (p["type"] == "health") != health or bool(p.get("serves")) != health or bool(p.get("debt")) == health:
        bad.append(f"{p['name']}: wrong type")
    for i, (f, field) in enumerate((("property_tax", "total_property_tax"), ("valuation", "valuation"), ("debt", "outstanding_debt_total"),
                                    ("resources", "total_resources_available"), ("budget", "total_disbursements")), 1):
        if r[f + "_agrees"] in ("not on form", "blank on form"):
            checked += 1
            if p["history"][-1][i] is not None:
                bad.append(f"{p['name']} {f}: shown, but the form has none")
        else:
            same(f"{p['name']} filing {f}", p["history"][-1][i], r[f + "_filing"])
        if (r[f + "_agrees"] == "no") != ((name, field) in fixed):
            bad.append(f"{p['name']} {f}: check file and corrections disagree")
    # Debt payments the $0, or bond-only, debt figure leaves out
    bond, other, owed = float(r["bond_payments"]), float(r["other_debt_payments"]), float(r["debt_filing"] or 0)
    want = [x for x, y in ((bond, not owed), (other, not owed or other > 1000)) if x and y]
    owes = [n for n in p["notes"] if "in debt payments" in n or "in bond payments" in n or "in other debt payments" in n]
    checked += 1
    if len(owes) != bool(want) or any(f"${x:,.2f}".replace(".00", "") not in owes[0] for x in want):
        bad.append(f"{p['name']}: debt payments missing or wrong in its note")
    if p["revenue"] != v["finding"]:
        bad.append(f"{p['name']}: Department of Revenue comparison shown wrong")
    for y in p.get("badValue", ()):
        if not next(h[2] for h in p["history"] if h[0] == y):
            bad.append(f"{p['name']}: {y} has no taxable value to call wrong")
    # A rate far from this place's usual one must be left out or carry a flag or note
    rates = {h[0]: h[1] / h[2] for h in p["history"] if h[1] and h[2] and h[0] not in p.get("badValue", ())}
    checked += 1
    if rates and max(rates.values()) > 0.002:
        bad.append(f"{p['name']}: tax rate of ${100 * max(rates.values()):.2f} per $100 can't be right")
    if p["type"] == "history" and (p["history"][-1][1] / p["history"][-1][2] > 0.0000301) != any("before calling the rate a violation" in n for n in p["notes"]):
        bad.append(f"{p['name']}: tax rate above the usual limit not explained")
    # The pages say whose property is taxed, so the taxable values must agree (within 0.6%)
    if p.get("area"):
        whose = (p["city"] if p["area"] == "city" else p["county"])
        checked += 1
        if abs(p["history"][-1][2] / values[whose] - 1) > 0.006:
            bad.append(f"{p['name']}: taxable value is not {whose}'s")
    where = p.get("serves") or p["counties"]
    if any(x["slug"] not in county_slugs for x in where) or len({x["slug"] for x in where}) != len(where):
        bad.append(f"{p['name']}: unknown or repeated county")
    if p["counties"]:
        found = [(c, n) for n in v["revenue_name"].split(" / ") for c, n, tax in listed.get(n, []) if tax]
        for x in p["counties"]:
            checked += 1
            if (plain(x["name"][:-len(" County")]), x["value"]) not in found:
                bad.append(f"{p['name']} in {x['name']}: not matched to one row in the source")
            if abs(x["share"] - x["value"] / sum(y["value"] for y in p["counties"])) > 0.0001:
                bad.append(f"{p['name']} in {x['name']}: wrong share")
        if abs(sum(x["value"] for x in p["counties"]) - float(v["revenue_valuation"])) > len(p["counties"]):
            bad.append(f"{p['name']}: counties do not add to the Department of Revenue's total")
    elif p["history"][-1][1] and v["finding"] not in ("levied_through_city", "auditor_only_with_tax"):
        bad.append(f"{p['name']}: no county listed")
    for slug in {x["slug"] for x in where} | {p["countySlug"]}:
        per_county.setdefault(slug, set()).add(p["slug"])
served = [x["slug"] for p in specials.values() for x in p.get("serves", ())]
# Every county but the three served by departments with no page here (2026 report, table 1)
if county_slugs - set(served) != {"dakota-county", "douglas-county", "lancaster-county"} or len(served) != len(set(served)):
    bad.append(f"Health departments serve {len(set(served))} counties, listed {len(served)} times")
for f in (DATA / "counties").glob("*.json"):
    there = [x for x in json.loads(f.read_text(encoding="utf-8")) if x["type"] in SPECIAL and x.get("page")]
    there = [x for x in there if any(q["slug"] == x["page"] for q in specials.values())]
    if sorted(x["page"] for x in there) != sorted(per_county.get(f.stem, ())):
        bad.append(f"{f.stem}: special districts listed do not match those that tax property or serve people there")
    for x in there:
        p = next(q for q in specials.values() if q["slug"] == x["page"])
        checked += 1
        if (x["name"], x["pdf"], x["type"]) != (p["name"], p["pdf"], filings[p["listedAs"]]["subdivision_type"]) or x["spending"] != p["history"][-1][5] or (x["tax"] or 0) != (p["history"][-1][1] or 0):
            bad.append(f"{p['name']}: wrong on the {f.stem} list")
        away = f.stem != "multiple-counties" and p["countySlug"] != f.stem
        if ("home" in x or "spans" in x) != away or "spans" in x and (p["county"] != "Multiple Counties" or x["spans"] != len(p.get("serves") or p["counties"])) or "home" in x and x["home"] != p["county"]:
            bad.append(f"{p['name']}: wrong home on the {f.stem} list")
for x in json.loads((DATA / "index.json").read_text(encoding="utf-8")):
    if x["kind"] == "special":
        p = next(q for q in specials.values() if q["slug"] == x["slug"])
        where = [c["name"] for c in p.get("serves") or p["counties"]]
        checked += 1
        if x.get("counties", where) != where or len(where) > 1 and "counties" not in x or x["type"] != p["type"]:
            bad.append(f"{p['name']}: wrong counties in the search list")
bad = [b for b in bad if b.split(":")[0] not in KNOWN]
print(f"{len(places)} places, {checked:,} figures checked, {len(bad)} problems")
print("\n".join(bad[:40]))
sys.exit(bool(bad))
