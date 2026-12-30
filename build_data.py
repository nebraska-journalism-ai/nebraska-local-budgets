#!/usr/bin/env python3
"""Build the app's data files from the nebraska-budget-data repository.

    python3 build_data.py ../CityBudgets

Writes data/index.json (search list), data/places/<slug>.json (one per city,
village, county, school district, multi-county district, sanitary and improvement district, fire
district, township, airport authority, agricultural society, cemetery district, Omaha or Lincoln
agency, and hospital, public health or other special district) and data/counties/<slug>.json
(every government filed in that county, and the multi-county districts that tax or serve it). Stops if a place is missing or its spending does not add up.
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
CITY, COUNTY, SCHOOL = "Cities and Villages", "Counties", "School Districts"
# Districts that cross county lines. Together, each type covers the whole state.
DISTRICTS = {"Natural Resources Districts": "nrd", "Community Colleges": "college", "ESUs": "esu"}
SID = "Sanitary Improvement Districts"
FIRE = "Fire Districts"
# Small local governments that share a page layout, with the word each page uses and how many filed
LOCAL = {"Townships": ("township", "township", 330), "Airport Authorities": ("airport", "authority", 48),
         "Agricultural Societies": ("fair", "society", 82), "Cemetery Districts": ("cemetery", "district", 84)}
CEMETERY = "Cemetery Districts"
# The state lists Farnam under "Multiple Counties". It files its budget with Lincoln County
HOME = {"Farnam Cemetery District": "Lincoln County"}
# Past taxable values that match the form but can't be right, so no tax rate is calculated
WRONG_VALUE = {"Ash Hollow Cemetery District 3": "2014-2015", "Forest Lawn Rural Cemetery District": "2012-2013",
               "West Garden Cemetery District 1": "2019-2020"}
MULTIPLE = "Multiple Counties"
TYPE_ALIASES = {"Municipalities": CITY}
# The five largest "Miscellaneous Districts," as the state lists them, with words people may search for
MISC = "Miscellaneous Districts"
AGENCIES = {
    "Regional Metropolitan Transit Authority of Omaha": {
        "name": "Regional Metropolitan Transit Authority of Omaha", "type": "transit", "also": "Metro bus, ORBT, Omaha Transit Authority",
        "badValue": ["2006-2007"]},  # the state's taxable value that year looks like it lost a digit
    "Omaha Douglas Public Building Commission": {
        "name": "Omaha-Douglas Public Building Commission", "type": "building", "also": "Omaha Douglas County Public Building Commission"},
    "Lincoln Lancaster Public Building Commission": {
        "name": "Lincoln-Lancaster Public Building Commission", "type": "building", "also": "Lincoln Lancaster County Public Building Commission"},
    "Lancaster County Railroad Transportation Safety Di": {
        "name": "Lancaster County Railroad Transportation Safety District", "type": "railroad", "also": "RTSD, Lincoln railroad crossings"},
    # It taxes two areas at different rates, so one tax rate would be wrong. From page 13 of the 2025-26 filing.
    "Lancaster County Correctional Facility Joint Publi": {
        "name": "Lancaster County Correctional Facility Joint Public Agency", "type": "jail", "also": "Jail agency, Lincoln",
        "twoRates": {"page": 13, "county": {"tax": 2000000, "value": 47129281782}, "city": {"tax": 2430000, "value": 38482346192}}},
}
# The rest: hospital, public health, history, redevelopment, road, drainage and other districts.
# (state's type, how many filed budgets rather than waivers)
SPECIAL = {MISC: 11, "Health Care Facilities": 27, "Historical Societies": 21, "Community Redevelopment Author": 6,
           "Road Improvement Districts": 4, "Water Districts": 7}
SPECIAL_TYPES = {"Historical Societies": "history", "Community Redevelopment Author": "cra",
                 "Road Improvement Districts": "road", "Water Districts": "drainage"}
MISC_TYPES = {"Belvidere Community Building District": "hall", "Byron Community Building District": "hall", "Hubbell Community Hall": "hall",
              "Cedar Bluffs Recreational Facilities Joint Public": "jparec", "Lancaster County Fairgrounds Joint Public Agency": "jpafair",
              "Pathways 2 Tomorrow": "jpacareer", "Loup Basin Reclamation District": "reclamation", "Twin Loups Reclamation District": "reclamation",
              "Madison County Railroad Transportation Safety Dist": "safety", "Saline County Crete Railroad Transportation Safety": "safety",
              "Sanitary District of Norfolk": "sanitary"}
# What each page calls the place in its notes
SPECIAL_WORDS = {"hospital": "district", "health": "department", "history": "society", "cra": "authority",
                 "jparec": "agency", "jpafair": "agency", "jpacareer": "agency"}
# Counties each health department serves. From Table 1 of the departments' 2026 report to the Legislature
HEALTH_REPORT = "https://nebraskalegislature.gov/FloorDocs/109/PDF/Agencies/Health_and_Human_Services__Department_of/127_20261130-102522.pdf"
SERVES = {
    "Central District Health Department": "Hall, Hamilton, Merrick",
    "East Central District Health Department": "Boone, Colfax, Nance, Platte",
    "Elkhorn Logan Valley Public Health Department": "Burt, Cuming, Madison, Stanton",
    "Four Corners Health Department": "Butler, Polk, Seward, York",
    "Loup Basin Public Health Department": "Blaine, Custer, Garfield, Greeley, Howard, Loup, Sherman, Valley, Wheeler",
    "North Central District Health Department": "Antelope, Boyd, Brown, Cherry, Holt, Keya Paha, Knox, Pierce, Rock",
    "Northeast Nebraska Public Health Department": "Cedar, Dixon, Thurston, Wayne",
    "Panhandle Public Health Department": "Banner, Box Butte, Cheyenne, Dawes, Deuel, Garden, Grant, Kimball, Morrill, Scotts Bluff, Sheridan, Sioux",
    "Public Health Solutions": "Fillmore, Gage, Jefferson, Saline, Thayer",
    "Sarpy-Cass Health Department": "Cass, Sarpy",
    "South Heartland District Health Department": "Adams, Clay, Nuckolls, Webster",
    "Southeast District Health Department": "Johnson, Nemaha, Otoe, Pawnee, Richardson",
    "Southwest Nebraska Public Health Department": "Chase, Dundy, Frontier, Furnas, Hayes, Hitchcock, Keith, Perkins, Red Willow",
    "Three Rivers Public Health Department": "Dodge, Saunders, Washington",
    "Two Rivers Public Health Department": "Buffalo, Dawson, Franklin, Gosper, Harlan, Kearney, Phelps",
    "West Central District Health Department": "Arthur, Hooker, Lincoln, Logan, McPherson, Thomas"}
# Taxable values that can't be right, so no tax rate is calculated. Bell Creek's and Arapahoe's match the
# form; the filings for Gothenburg, Norfolk and Beaver City aren't online; Gordon's form is blank
SPECIAL_WRONG_VALUE = {
    "Arapahoe CRA": ["2017-2018"], "Beaver City CRA": ["2006-2007", "2008-2009", "2009-2010"],
    "Bell Creek Drainage District": ["2020-2021", "2023-2024", "2024-2025", "2025-2026"], "Gothenburg Hospital District": ["2010-2011"],
    "Sanitary District of Norfolk": ["2000-2001"], "Gordon Memorial Hospital District": ["2013-2014"]}
ALSO = {"Lancaster County Fairgrounds Joint Public Agency": "Sandhills Global Event Center, Lancaster Event Center", "Pathways 2 Tomorrow": "P2T career academy, West Point",
        "Washington County Historical Association": "Washington County Historical Society",
        "Cheyenne County Historical Association": "Cheyenne County Historical Society",
        "Warren Memorial Hospital": "Friend hospital", "Public Health Solutions": "Public Health Solutions health department"}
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
# Written-in worksheet lines that hold room to spend, not a purpose
NOT_PLANS = re.compile(r"headroom|reserves|budget auth?ority|budget athority", re.I)
SCHOOL_FUNDS = {
    "General": "General Fund", "Bond": "Bond payments", "Special Building": "Special building",
    "School Nutrition": "School meals (nutrition)", "Employee Benefit": "Employee benefits",
    "Student Fee": "Student fees", "Qualified Capital Purpose Undertaking": "Qualified capital purpose",
    "CICF": "“CICF,” as labeled on the form"}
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
    "outstanding_debt_principal": "Bond debt before interest",
    "outstanding_debt_interest": "Interest on bond debt", "outstanding_debt_total": "Bond debt",
    "property_tax_bonds": "Property tax for bonds", "property_tax_other": "Property tax for everything but bonds",
    "total_property_tax": "Property tax", "valuation": "Taxable value",
    "total_property_tax/valuation": "Property tax against taxable value",
    "total_resources_available": "Money available",
    "total_disbursements": "Budgeted spending",
}
# Names the state's data spells differently from the place itself
DISPLAY = {"Cedar Bluffs Recreational Facilities Joint Public": "Cedar Bluffs Recreational Facilities Joint Public Agency",
           "Madison County Railroad Transportation Safety Dist": "Madison County Railroad Transportation Safety District",
           "Saline County Crete Railroad Transportation Safety": "Saline County-Crete Railroad Transportation Safety District",
           "Platte Valley Drainage District Colfax County": "Platte Valley Drainage District, Colfax County",
           "J Precinct Mt Pleasant Cemetery District": "J Precinct (Mt. Pleasant) Cemetery District",
           "Union Lincoln Precinct Cemetery District": "Union (Lincoln Precinct) Cemetery District",
           "Mt Hope Hewitt Cemetery District 5": "Mt. Hope Hewitt Cemetery District 5",
           "LaVista": "La Vista", "ONeill": "O'Neill", "St Edward": "St. Edward",
           "St Helena": "St. Helena", "St Paul": "St. Paul",
           "ONeill Rural Fire District 3": "O'Neill Rural Fire District 3",
           "St Edward Fire Protection District 3": "St. Edward Fire Protection District 3",
           "St Paul Rural Fire District": "St. Paul Rural Fire District",
           "Eastern Sarpy County Suburban Fire Protection Dist": "Eastern Sarpy County Suburban Fire Protection District",
           "McCool Junction Area Rural Fire Protection Distric": "McCool Junction Area Rural Fire Protection District",
           "ONeill Airport Authority": "O'Neill Airport Authority",
           "Norfolk Regional Airport - Karl Stefan Memorial Fi": "Norfolk Regional Airport - Karl Stefan Memorial Field",
           "ONeill Public Schools": "O'Neill Public Schools",
           "St Edward Public Schools": "St. Edward Public Schools",
           "St Paul Public School": "St. Paul Public School",
           "TriCounty Public School": "Tri County Public School",
           "UMO N HO N Nation Public School": "Umonhon Nation Public School",
           "Lewis and Clark NRD": "Lewis & Clark NRD",
           "Papio Missouri River NRD": "Papio-Missouri River NRD",
           "Upper Niobrara White NRD": "Upper Niobrara-White NRD",
           "Mid Plains Community College": "Mid-Plains Community College",
           "Western Community College": "Western Nebraska Community College"}
# Listed with school districts, but it is a body that works across 11 of them
LEARNING_COMMUNITY = "learning-community-of-douglas-and-sarpy-counties"
# The interest on these forms is too small to be all the interest still to come
PARTIAL_INTEREST = {"papio-missouri-river-natural-resources-district",
                    "upper-republican-natural-resources-district"}
# Filed a waiver instead of a budget form, so there is nothing to itemize.
WAIVERS = {"anoka"}
# Known oddities in single filings, from the data repository's READMEs.
NOTES = {
    "plains-historical-society": ["The filing opens with a January 2026 letter from the state auditor's office. It says the society's debit card was used in 2024 for purchases that appeared to be personal, and that a full audit wasn't needed at that time. The letter recommends changes and is on pages 1 to 9."],
    "york-county-historical-society": ["The filing has two budgets. The one we use (pages 2 and 3) requests $4,337.34 in property tax, which agrees with Department of Revenue records. Pages 8 and 9 have another that requests $35,700, with a notice marked “In Violation.” Ask the society or county what happened."],
    "callaway-hospital-district": ["Property tax fell from $311,100 in 2024-25 to $40,800 in 2025-26. The filing and Department of Revenue records both show $40,800. All of the drop is the tax for repaying bonds, which went from $270,300 to $0. The rest of the tax stayed at $40,800. The district still reports $440,000 in bond principal, so ask how it plans to pay that."],
    "sheridan-county-historical-society": ["The 2024-25 form budgets $625,000, far more than the years before and after. We checked it, and the state's figure matches the form. Ask the society what it was for."],
    "saline-county-historical-society": ["The 2016-17 filing has two budgets. The first requests $22,563.89 in property tax. The amended one (pages 14 and 15) requests $82,563.89, and that is the amount the state has."],
    "bell-creek-drainage-district": ["The $1,253 may not be a property tax. The district's 2024-25 form lists a similar amount and says it is \"actually a special assessment - NOT a property tax levy.\" The 2025-26 form lists it as property tax without that note, and the Department of Revenue doesn't list the district.", "The charge may not have been collected. The board voted in July 2025 for \"no levy in 2026\" (2025-26 filing, page 10), but the form still lists $1,253.02. Ask the district.", "The 1,211 on the form's taxable value line isn't dollars of property value. A letter with the 2024-25 filing says the county assessor doesn't certify a value because the district uses \"units of benefit.\" So we don't show a tax rate. The two years before list the same number."],
    "byron-community-building-district": ["The 2025-26 form leaves taxable value blank. The Department of Revenue lists $178,099,633, which would make the tax rate about $0.002 per $100.", "On the cover of the 2018-19 form, $4,130 in property tax is crossed out and $4,212.60 is written in. The hearing notice says $4,130. We show the state's figure, $4,130."],
    "arapahoe-community-redevelopment-authority": ["Past years' debt: the 2020-21 form lists $45,000 before interest. The years around it suggest $450,000, with a digit missing. Ask the authority before using it."],
    "southwest-nebraska-public-health-department": ["On the form, the typed budget total is crossed out and replaced with one that is $600,000 higher. We use the replacement, as the state does."],
    "cotterell-diking-and-drainage-district": ["The district requests no property tax. It charges a special assessment instead, and the 2025-26 form lists $3,300."],
    "north-bend-drainage-district": ["The district requests no property tax. It charges a special assessment instead, and the 2025-26 form lists $65,000."],
    "madison-county-railroad-transportation-safety-district": ["The Department of Revenue also lists this district with no property tax in 2025."],
    "farnam-cemetery-district": ["The state lists this district under “Multiple Counties”. We show it under Lincoln County because it files its budget there."],
    "union-lincoln-precinct-cemetery-district": ["The waiver is on the 2024-25 form, but it was stamped received in August 2025 and the state lists it under 2025-26."],
    "ash-hollow-cemetery-district-3": ["Past years' taxable value: the 2014-15 form lists $34,932,793, which is only the Keith County part. Garden County's part is missing."],
    "forest-lawn-rural-cemetery-district": ["Past years' taxable value: the 2012-13 form lists $961,704,417, but the county certificates in the same filing (pages 10 and 11) add up to $281,070,417."],
    "west-garden-cemetery-district-1": ["Past years' taxable value: the 2019-20 form lists $1,187,249,317, but the county certificates in the same filing (pages 13 and 14) add up to $187,249,317. The form appears to have an extra 1."],
    "trenton-cemetery-district": ["The 2016-17 form requests $89,420 in property tax and budgets $181,024. The years just before and after request $3,260 and $3,539. The state's figures match the form, so ask the district what happened."],
    "arlington-township-7-washington-county": ["The township requests $90,000 in property tax, but the Department of Revenue lists $104,190.41 as levied. State law gives Arlington, Kennard and Washington half of what the township's tax collects inside those villages. By our calculation, that is about $14,188, which accounts for the difference. The rate owners pay is about $0.017 per $100, not the $0.015 shown here."],
    "hooper-township-dodge-county": ["The township requests $118,914 in property tax, but the Department of Revenue lists $137,088.54 as levied. State law gives the city of Hooper half of what the township's tax collects inside the city. By our calculation, that is about $19,900, which is close to the difference but not an exact match. The rate owners pay is about $0.054 per $100, not the $0.047 shown here."],
    "niobrara-township-knox-county": ["The debt box on the form shows a spreadsheet error, “#NAME?”, instead of a number. The state recorded $0. Ask the township before using it."],
    "aurora-airport-authority": ["The Department of Revenue lists a higher taxable value for this airport, $588,640,777, and a higher property tax, $107,015.01. Both are about 5% higher than on the form, so the tax rate comes out the same."],
    "hebron-airport-authority": ["The authority requests $40,646 in property tax for bonds, but reports no bond debt. Minutes from its September 2025 hearing (page 13 of the filing) say the tax is for bonds to be issued for a hangar project."],
    "pender-airport-authority": ["The authority requests no property tax this year, and the form leaves taxable value blank. Someone relabeled three lines of the form by hand to show insurance, engineering and fuel costs, so the auditor's printed line names don't fit those amounts."],
    "genoa-airport-authority": ["The authority requests no property tax this year."],
    "antelope-county-agricultural-society": ["A letter in the filing (page 13) says the society paid for a building project with bank loans and donations. The 2024-25 budget year's spending was $1.7 million, mostly for that project."],
    "imperial-airport-authority": ["Past years' debt: the 2015-16 form lists $28,223, between years of $318,353 and $332,425. It may show one year of payments and not the total owed. Ask the authority before using it."],
    "valley-county-airport-authority": ["Past years' debt: the 2022-23 form lists $217,575 in interest on $218,575 of bonds. That looks like a mistake on the form, and it nearly doubles that year's debt. The state has the same total for 2021-22, which we haven't checked. Ask the authority before using either year."],
    "gordon-municipal-airport-authority": ["Past years' debt: the 2021-22 form lists only interest, $11,785, and leaves the amount borrowed blank. So that year's debt is too low."],
    "brown-county-rural-fire-protection-district": ["The district's budget requests $376,745 in property tax, but the Department of Revenue lists only $291,424 as levied. Ask the district or county why."],
    "diller-rural-fire-district": ["The district's budget requests $114,996 in property tax, but the Department of Revenue lists only $100,927 as levied. Ask the district or county why."],
    "crawford-rural-fire-protection-district-4": ["The form's taxable value leaves out about $88 million in Sioux County, so the tax rate shown here is too high. Counting both counties, it would be about $0.047 per $100."],
    "cairo-rural-fire-district-5": ["The form's taxable value leaves out about $32 million in Howard County, so the tax rate shown here is too high. Counting both counties, it would be about $0.024 per $100."],
    "table-rock-fire-district": ["The form's taxable value includes $13.7 million for the village of Table Rock. The Department of Revenue doesn't count the village in this district, and lists a smaller tax: $28,648, not $31,047."],
    "avoca-rural-fire-district": ["The 2024-25 form counts only Otoe County's taxable value and leaves out about $140 million in Cass County. So that year's taxable value is too low and its tax rate is too high."],
    "bellwood-fire-district-5": ["The Department of Revenue lists a lower 2025 tax rate in Butler County ($0.031 per $100) than in Platte and Polk counties ($0.035). Ask the counties why."],
    "campbell-rural-fire-district": ["The Department of Revenue lists a lower 2025 tax rate in Kearney County ($0.029 per $100) than in Franklin and Webster counties ($0.046). Ask the counties why."],
    "eagle-alvo-rural-fire-district-9": ["The budget jumped to $5.3 million because it includes $5,050,000 for buildings or other property improvements. The form counts on $5,008,645 in other local income to pay for it. Ask the district about the project."],
    "blair": ["Past years' debt: the state recorded the same amount, $41,334,933.86, for 2022-23 and 2024-25, with $56.9 million in between. Both match the city's own cover pages, so the city may have carried an old figure forward. Ask before using it."],
    "springfield": ["The form lists $28,063,000 in sales tax for 2024-25, against $1.1 million the year before. That is what the page says. Ask the city before using it."],
    "loup-city-public-schools": ["The state's count of preschoolers went from 53 to 138 in 2025-26, a third of all students. We have not confirmed why. It lowers the 2025-26 per-student figures."],
    "northeast-community-college": ["The college reports no bond debt, but its budget includes $1,788,738 in bond payments, and it paid similar amounts in the past two years. The $0 debt figure may leave something out. Ask the college before using it."],
    "south-platte-natural-resources-district": ["The district reports no bond debt, but its budget includes $29,000 in bond payments. The $0 debt figure may leave something out. Ask the district before using it."],
    "papio-missouri-river-natural-resources-district": ["The filing lists $113,552 in interest on $66.5 million of bonds. That is too little to be all the interest still to come, so the full cost of this debt is probably higher. Ask the district."],
    "upper-republican-natural-resources-district": ["The filing lists $23,341 in interest on $26.5 million of bonds. That is too little to be all the interest still to come, so the full cost of this debt is probably higher. Ask the district."],
    "central-community-college": ["Nuckolls County set this college's 2025 tax rate at 20 cents per $100 by mistake, instead of 2 cents. The county found and fixed the error, according to a state audit. The Department of Revenue's list still shows the wrong rate, which makes its total about $2.6 million too high. The figures here are the college's request, so the mistake doesn't affect them."],
    "douglas-county-sid-177": ["The district reports no debt, but its budget includes $120,000 in bond payments. The $0 debt figure may leave something out. Ask the district before using it."],
    "knox-county-sid-1": ["The district reports no debt, but its budget includes $45,000 in bond payments. The $0 debt figure may leave something out. Ask the district before using it."],
    "douglas-county-sid-258": ["The district requests $4,513.02 in property tax for bonds, but lists no debt or bond payments. Ask the district why."],
    "sarpy-county-sid-353": ["The district reports no debt at the start of the year, but budgets $438,751 for debt payments other than bonds. Ask the district what it is repaying."],
    "stanton-county-sid-1": ["The district reports no debt at the start of the year, but budgets $211,098 for debt payments other than bonds. Ask the district what it is repaying."],
    "douglas-county-sid-135": ["The district reports no debt at the start of the year, but budgets $184,750 for debt payments other than bonds. Ask the district what it is repaying."],
    "hall-county-sid-2": ["The district reports no debt at the start of the year, but budgets $151,493 for debt payments other than bonds. Ask the district what it is repaying."],
    "sarpy-county-sid-232": ["Sarpy County's SID lookup says Papillion annexed this district. It still filed a 2025-26 budget. Ask the city or county where that stands."],
    "sarpy-county-sid-191": ["Sarpy County's SID lookup cites a Papillion ordinance, #2082, beside this district's name. The lookup says the same ordinance annexed SID 232. Ask the city or county whether this district is being annexed too."],
    "cass-county-sid-9": ["Part of this district is in Saunders County. The figures here cover all of it."],
    "saunders-county-sid-3": ["Part of this district is in Cass County. The figures here cover all of it."],
    "regional-metropolitan-transit-authority-of-omaha": ["Metro budgets by calendar year. Its 2026 budget appears here as 2025-26."],
    "omaha-douglas-public-building-commission": ["Past years' debt: the forms for 2021-22 and 2022-23 list the same amount, $220,992,847, so one of them may be out of date. The 2014-15 form lists $4,419,405, between years of $38.9 million and $47.6 million, so it may show one year of payments and not the total owed. The state's data matches all three forms. Ask the commission before using them."],
    "lincoln-lancaster-public-building-commission": ["Past years' debt: the 2021-22 form lists $3,659,224, between years of $35.1 million and $27.8 million. That is the same amount as its property tax for bonds that year, so it looks like one year of payments and not the total owed. The $2.5 million for 2000-01 may be the same mistake, but that form isn't online."],
    "lancaster-county-correctional-facility-joint-public-agency": ["Past years' debt: the $99.9 million for 2018-19 is on the agency's form, but debt was $42.5 million a year later. The agency's budget officer said debt would fall to about that amount once the first bond was paid off, according to minutes in the 2018-19 filing. So that year appears to count both old and new bonds."],
    "educational-service-unit-coordinating-council": ["This council coordinates the work of the state's 17 educational service units. It doesn't collect property tax."],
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
    LEARNING_COMMUNITY: ["This is not a school district. The Learning Community runs programs across the 11 school districts in Douglas and Sarpy counties, and requests its own, smaller property tax in addition to theirs.", "The filing opens with a letter from the state auditor's office saying the budget it first received had numerous errors. The spending figures here come from the corrected pages."],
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
    school_rows = defaultdict(list)
    for r in read(src / "school_detail/school_detail.csv"):
        school_rows[(r["county_name"], r["subdivision_name"])].append(r)
    typed = {(r["county_name"], r["subdivision_name"]): int(r["cells_entered_by_claude"])
             for r in read(src / "school_detail/filings.csv")}
    school_income = defaultdict(list)
    for r in read(src / "school_income/actual_income.csv"):
        school_income[r["subdivision_name"]].append(r)
    income_budget = {r["subdivision_name"]: r for r in read(src / "school_income/budget_2025_26.csv")}
    enrolled = defaultdict(dict)
    for r in read(src / "enrollment/enrollment.csv"):
        enrolled[(r["county_name"], r["subdivision_name"])][r["school_year"]] = r
    schools = {}
    for key in history:
        if key[0] == SCHOOL and FY in history[key]:
            school = build_school(key, history[key], fixes[key], flags[key])
            school.update(school_spending(school["name"], school_rows[key[1:]], history[key][FY], problems))
            school["entered"] = typed[key[1:]]
            if key[2] in income_budget:
                b = income_budget[key[2]]
                school.update(school_money_in(school_income[key[2]], b))
                if b["entered_by_claude"] == "yes":
                    school["entered"] += sum(b[k] != "" for k in ("state_aid", "motor_vehicle_taxes"))
                add_students(school, enrolled[key[1:]])
            if school["slug"] in places or school["slug"] in schools:
                raise SystemExit(f"Two places share the address {school['slug']}")
            schools[school["slug"]] = school
    reach = defaultdict(list)
    for r in read(src / "district_counties/district_counties.csv"):
        reach[(r["subdivision_type"], r["subdivision_name"])].append(r)
    districts = {}
    for key in history:
        if key[0] in DISTRICTS and FY in history[key]:
            d = build_district(key, history[key], fixes[key], flags[key], reach[(key[0], key[2])])
            if d["slug"] in places or d["slug"] in schools or d["slug"] in districts:
                raise SystemExit(f"Two places share the address {d['slug']}")
            districts[d["slug"]] = d
    if len(districts) != 47:
        raise SystemExit(f"Expected 47 multi-county districts, built {len(districts)}")
    nicknames = {(r["county_name"], r["subdivision_name"]): r["county_description"]
                 for r in read(src / "sid_names/sarpy_sid_names.csv")}
    gaps = {(r["subdivision_name"], r["fiscal_year"]): (r["outcome"], r["note"])
            for r in read(src / "validation/reviewed.csv") if r["field"] == "outstanding_debt_total"}
    sids = {}
    for key in history:
        if key[0] == SID and FY in history[key]:
            d = build_sid(key, history[key], fixes[key], flags[key], nicknames.get(key[1:], ""), gaps)
            if any(d["slug"] in group for group in (places, schools, districts, sids)):
                raise SystemExit(f"Two places share the address {d['slug']}")
            sids[d["slug"]] = d
    if len(sids) != 370 or sum(bool(d["nickname"]) for d in sids.values()) != len(nicknames):
        raise SystemExit(f"Expected 370 sanitary and improvement districts, built {len(sids)}")
    agencies = {}
    for key in history:
        if key[0] == MISC and key[2] in AGENCIES and FY in history[key]:
            d = build_agency(key, history[key], fixes[key], flags[key])
            if any(d["slug"] in group for group in (places, schools, districts, sids, agencies)):
                raise SystemExit(f"Two places share the address {d['slug']}")
            agencies[d["slug"]] = d
    if len(agencies) != len(AGENCIES):
        raise SystemExit(f"Expected {len(AGENCIES)} Omaha and Lincoln agencies, built {len(agencies)}")
    filings = {r["subdivision_name"]: r for r in read(src / "validation/fire_filings_2025_check.csv")}
    revenue = {r["auditor_name"]: r for r in read(src / "validation/revenue_comparison.csv")
               if r["tax_year"] == "2025" and r["subdivision_type"] == FIRE}
    fires = {}
    for key in history:
        if key[0] == FIRE and FY in history[key]:
            d = build_fire(key, history[key], fixes[key], flags[key], reach[(FIRE, key[2])],
                           filings[key[2]], revenue[key[2]])
            if any(d["slug"] in group for group in (places, schools, districts, sids, agencies, fires)):
                raise SystemExit(f"Two places share the address {d['slug']}")
            fires[d["slug"]] = d
    if len(fires) != 410 or len(filings) != 410:
        raise SystemExit(f"Expected 410 fire districts, built {len(fires)}")
    filings = {(r["subdivision_type"], r["subdivision_name"]): r
               for r in read(src / "validation/township_airport_fair_filings_2025_check.csv")}
    filings.update({(CEMETERY, r["subdivision_name"]): r for r in read(src / "validation/cemetery_filings_2025_check.csv")})
    # Past years when a cemetery district's form left taxable value blank; the state's 0 means missing
    no_value = defaultdict(set)
    for r in read(src / "validation/reviewed.csv"):
        if r["outcome"] == "not_on_filing" and r["field"] == "valuation" and "Cemetery District" in r["subdivision_name"]:
            no_value[r["subdivision_name"]].add(r["fiscal_year"])
    revenue = {(r["subdivision_type"], r["auditor_name"]): r for r in read(src / "validation/revenue_comparison.csv")
               if r["tax_year"] == "2025"}
    values = {(r["subdivision_type"], r["county_name"], r["subdivision_name"]): num(r["valuation"]) or 0
              for rows in in_county.values() for r in rows if TYPE_ALIASES.get(r["subdivision_type"], r["subdivision_type"]) in (CITY, COUNTY)}
    locals_, counts = {}, defaultdict(int)
    for key in history:
        if key[0] in LOCAL and FY in history[key]:
            d = build_local(key, history[key], fixes[key], flags[key], filings.pop((key[0], key[2])),
                            revenue[key[0], key[2]], values, gaps,
                            reach[key[0], key[2]], no_value[key[2]] if key[0] == CEMETERY else ())
            if any(d["slug"] in group for group in (places, schools, districts, sids, agencies, fires, locals_)):
                raise SystemExit(f"Two places share the address {d['slug']}")
            locals_[d["slug"]] = d
            counts[key[0]] += 1
    if filings or any(counts[t] != n for t, (_, _, n) in LOCAL.items()):
        raise SystemExit(f"Wrong number of townships, airports, agricultural societies or cemetery districts: {dict(counts)}")
    filings = {(r["subdivision_type"], r["subdivision_name"]): r for r in read(src / "validation/special_filings_2025_check.csv")}
    blank_forms = defaultdict(set)
    for r in read(src / "validation/reviewed.csv"):
        if r["outcome"] == "not_on_filing" and r["field"] == "valuation":
            blank_forms[r["subdivision_name"]].add(r["fiscal_year"])
    specials, counts = {}, defaultdict(int)
    for key in history:
        if key[0] in SPECIAL and key[2] not in AGENCIES and FY in history[key] and history[key][FY]["filing_status"] != "no_data":
            d = build_special(key, history[key], fixes[key], flags[key], filings.pop((key[0], key[2])),
                              revenue[key[0], key[2]], values, gaps, reach[key[0], key[2]], blank_forms[key[2]])
            if any(d["slug"] in group for group in (places, schools, districts, sids, agencies, fires, locals_, specials)):
                raise SystemExit(f"Two places share the address {d['slug']}")
            specials[d["slug"]] = d
            counts[key[0]] += 1
    if counts != SPECIAL or any(r["budget_filing"] for r in filings.values()):
        raise SystemExit(f"Wrong number of hospital, health and other special districts: {dict(counts)}")
    listed = sum(r["subdivision_type"] == SCHOOL for rows in in_county.values() for r in rows)
    if not schools or len(schools) != listed:
        raise SystemExit(f"Expected {listed} school districts, built {len(schools)}")
    for slug in NOTES:
        if not any(slug in group for group in (places, schools, districts, sids, agencies, fires, locals_, specials)):
            raise SystemExit(f"A note names an unknown place: {slug}")
    if problems:
        raise SystemExit("Figures that do not add up:\n" + "\n".join(problems))
    compare(places)
    compare_schools(schools)
    places.update(schools)
    places.update(districts)
    places.update(sids)
    places.update(agencies)
    places.update(fires)
    places.update(locals_)
    places.update(specials)
    paged = {(d["group"], d.get("filedUnder", d["county"]), d["listedAs"]): d for group in (fires, locals_, specials) for d in group.values()}

    for folder in ("places", "counties"):
        (out / folder).mkdir(parents=True, exist_ok=True)
    for slug, place in places.items():
        place.pop("_rates", None)
        write(out / "places" / f"{slug}.json", {k: v for k, v in place.items() if k != "group"})
    for county, rows in in_county.items():
        write(out / "counties" / f"{slugify(county)}.json", [
            {"name": r["subdivision_name"], "type": r["subdivision_type"],
             **({"name": AGENCIES[r["subdivision_name"]]["name"], "page": slugify(AGENCIES[r["subdivision_name"]]["name"])}
                if r["subdivision_type"] == MISC and r["subdivision_name"] in AGENCIES else {}),
             **({"name": paged[r["subdivision_type"], county, r["subdivision_name"]]["name"], "page": paged[r["subdivision_type"], county, r["subdivision_name"]]["slug"]}
                if (r["subdivision_type"], county, r["subdivision_name"]) in paged else {}),
             "tax": whole(num(r["total_property_tax"])),
             "spending": whole(num(r["total_disbursements"])),
             "debt": whole(num(r["outstanding_debt_total"])),
             "status": r["filing_status"], "pdf": r["report_link"]}
            for r in sorted(rows, key=lambda r: (r["subdivision_type"], r["subdivision_name"]))] + [
            # Districts that tax property here, or serve this county, but are listed under another county or "Multiple Counties"
            {"name": d["name"], "type": d["group"], "page": d["slug"],
             **({"spans": len(d.get("counties") or d["serves"])} if d["county"] == MULTIPLE else {"home": d["county"]} if d["county"] != county else {}),
             "tax": d["history"][-1][1], "spending": d["history"][-1][5], "debt": d["history"][-1][3],
             "status": "reported", "pdf": d["pdf"]}
            for d in sorted(fires.values(), key=lambda d: d["name"]) + sorted((d for group in (locals_, specials) for d in group.values()), key=lambda d: d["name"])
            if d.get("filedUnder", d["county"]) != county and any(c["name"] == county for c in d.get("counties") or d.get("serves", []))] + [
            {"name": d["name"], "type": d["type"], "slug": d["slug"], "share": c["share"], "counties": len(d["counties"]),
             "tax": d["history"][-1][1], "spending": d["history"][-1][5], "pdf": d["pdf"]}
            for d in sorted(districts.values(), key=lambda d: (list(DISTRICTS.values()).index(d["type"]), d["name"]))
            for c in d["counties"] if c["name"] == county])
    write(out / "index.json", [
        {"slug": s, "name": p["name"], "kind": p["kind"], "county": p["county"],
         "population": p.get("population", 0),
         **({"also": p["also"], "counties": [c["name"] for c in p["counties"]]} if p["kind"] == "district" else {}),
         **({"also": p["also"]} if p["kind"] in ("agency", "fair") or p["kind"] == "fire" and p["also"] else {}),
         **({"counties": [c["name"] for c in p["counties"]]} if p["kind"] in ("fire", "cemetery") and len(p["counties"]) > 1 else {}),
         **({"type": p["type"], **({"also": p["also"]} if p.get("also") else {}),
             **({"counties": [c["name"] for c in p.get("serves") or p["counties"]]} if len(p.get("serves") or p["counties"]) > 1 else {})} if p["kind"] == "special" else {}),
         **({"nickname": p["nickname"], "number": p["number"]} if p["kind"] == "sid" else {})}
        for s, p in sorted(places.items())])
    keep = {f"places/{s}.json" for s in places} | {f"counties/{slugify(c)}.json" for c in in_county}
    for old in out.glob("*/*.json"):
        # Leave files this script couldn't have made, such as a synced "name 2.json" copy
        if f"{old.parent.name}/{old.name}" not in keep and re.fullmatch(r"[a-z0-9-]+\.json", old.name):
            old.unlink()
    print(f"{len(places)} places, {len(in_county)} county lists, "
          f"{sum(len(v) for v in in_county.values())} governments")


def write(path: Path, data) -> None:
    """Write a file only if its contents changed."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")


def history_rows(history) -> list:
    """One row a year. Years the state's data skips are kept, with no values."""
    first, last = int(min(history)[:4]), int(max(history)[:4])
    return [[y] + [whole(num(history.get(y, {}).get(f))) for f in (
        "total_property_tax", "valuation", "outstanding_debt_total",
        "total_resources_available", "total_disbursements")]
            for y in (f"{n}-{n + 1}" for n in range(first, last + 1))]


def fixes_and_flags(fixes, flags) -> dict:
    return {
        "corrections": [{"year": f["fiscal_year"], "field": FIELDS.get(f["field"], f["field"]),
                         "from": f["original_value"], "to": f["corrected_value"],
                         "page": f["pdf_page"], "why": f["evidence"]} for f in fixes],
        "flags": [{"year": f["fiscal_year"], "field": FIELDS.get(f["field"], f["field"]),
                   "why": RULES[f["rule"]]} for f in flags]}


def short_year(y: str) -> str:
    return f"{y[:4]}-{y[7:]}"


def build_school(key, history, fixes, flags) -> dict:
    """A school district: totals, history and notes. The 2025-26 warnings below rely on
    validation/school_filings_2025_check.csv in the data repo; recheck them each year."""
    _, county, listed_as = key
    name = DISPLAY.get(listed_as, listed_as)
    slug, now, rows = slugify(name), history[FY], history_rows(history)
    notes = list(NOTES.get(slug, []))

    # Years when the state's tax figure is missing the Omaha area's shared levy
    withheld = sorted(f["fiscal_year"] for f in flags if f["rule"] == "common_levy_missing")
    if withheld:
        for r in rows:
            if r[0] in withheld:
                r[1] = None
        notes.append(f"Property tax and tax rate are left out for {short_year(withheld[0])} through {short_year(withheld[-1])}. In those years 11 Omaha-area districts shared a common property tax, and the state's figures for each district leave it out.")
    flags = [f for f in flags if not (f["fiscal_year"] in withheld and "property_tax" in f["field"])]

    skipped = [r[0] for r in rows if r[0] not in history]
    if skipped:
        notes.append(f"The state's data has no record under this name for {short_year(skipped[0])} through {short_year(skipped[-1])}.")
    if rows[0][0] != "1999-2000" and slug != LEARNING_COMMUNITY:
        notes.append(f"The state's data lists this district under this name starting in {short_year(rows[0][0])}. Budgets filed under earlier names, or by districts that merged into it, are not included.")
    if len(rows) > 1:
        for what, i in (("Total budget", 5), ("Bond debt", 3)):
            a, b = rows[-2][i], rows[-1][i]
            if a and b and abs(b - a) >= 1e6 and not 0.5 < b / a < 2:
                notes.append(f"{what} went from ${a:,} in {short_year(rows[-2][0])} to ${b:,} in {short_year(FY)}. The {short_year(FY)} figure matches the filing. We have not checked the earlier one or why it changed.")
    return {"slug": slug, "name": name, "kind": "school", "county": county,
            "countySlug": slugify(county), "pdf": now["report_link"], "history": rows,
            "withheld": withheld, "learningCommunity": slug == LEARNING_COMMUNITY,
            "debt": {"principal": whole(num(now["outstanding_debt_principal"])),
                     "interest": whole(num(now["outstanding_debt_interest"])),
                     "total": whole(num(now["outstanding_debt_total"]))},
            "notes": notes, **fixes_and_flags(fixes, flags)}


def build_district(key, history, fixes, flags, reach) -> dict:
    """A natural resources district, community college or educational service unit: totals,
    history and the counties it taxes. The 2025-26 warnings rely on
    validation/district_filings_2025_check.csv in the data repo; recheck them each year."""
    kind, _, listed_as = key
    name = DISPLAY.get(listed_as, listed_as).replace(" NRD", " Natural Resources District")
    slug, now = slugify(name), history[FY]
    # Explained on the page: a 2023 law ended most of the colleges' property tax
    flags = [f for f in flags if not (kind == "Community Colleges" and f["rule"] == "unusual_implied_levy"
                                      and f["fiscal_year"] >= "2024-2025")]
    counties = taxed_counties(reach)
    if bool(counties) != bool(num(now["total_property_tax"])):
        raise SystemExit(f"{name}: property tax and county list do not agree")
    return {"slug": slug, "name": name, "listedAs": listed_as, "kind": "district", "type": DISTRICTS[kind],
            "also": listed_as.replace("Educational Service Unit", "ESU"),
            "county": now["county_name"], "counties": counties, "pdf": now["report_link"],
            "history": history_rows(history),
            "debt": {"principal": whole(num(now["outstanding_debt_principal"])),
                     "interest": whole(num(now["outstanding_debt_interest"])),
                     "total": whole(num(now["outstanding_debt_total"])),
                     **({"partialInterest": True} if slug in PARTIAL_INTEREST else {})},
            "notes": list(NOTES.get(slug, [])), **fixes_and_flags(fixes, flags)}


def school_spending(name, rows, now, problems) -> dict:
    """Spending by fund for three years, and by purpose where the filing lists it."""
    basis = {r["budget_year"]: r["column"] for r in rows}
    order = [f"{int(FY[:4]) - n}-{int(FY[:4]) - n + 1}" for n in (2, 1, 0)]
    basis = {**dict(zip(order, ("actual", "actual_or_estimated", "adopted_budget"))), **basis}
    val, pages = {}, defaultdict(lambda: [None] * 3)
    for r in rows:
        n = order.index(r["budget_year"])
        val.setdefault((r["table"], r["item"], r["category"]), [None] * 3)[n] = whole(float(r["amount"]))
        pages["funds" if r["table"] == "funds" else "purposes"][n] = r["pdf_page"]

    def line(item, cat, table="funds"):
        return val.get((table, item, cat), [None] * 3)

    items = [i for i in dict.fromkeys(r["item"] for r in rows if r["table"] == "funds") if i != "Total"]
    funds = [{"label": SCHOOL_FUNDS.get(i, i), "v": line(i, "spending")} for i in items if any(line(i, "spending"))]
    purposes = [{"label": i, "v": line(i, "", "general_fund")}
                for i in dict.fromkeys(r["item"] for r in rows if r["table"] == "general_fund")]
    for part in (funds, purposes):
        part.sort(key=lambda p: (bool(NOT_PLANS.search(p["label"])), -(p["v"][2] or 0), -(p["v"][0] or 0)))
    total, general = line("Total", "spending"), line("General", "spending")
    for what, part, want in (("funds", funds, total), ("purposes", purposes, general)):
        for n in range(3):
            got = sum(p["v"][n] or 0 for p in part)
            if part and abs(got - (want[n] or 0)) > 15:
                problems.append(f"{name} {order[n]}: {what} add to {got:,}, not {want[n]}")
    if total[2] is None or abs(total[2] - num(now["total_disbursements"])) > 2:
        problems.append(f"{name}: filing and checked data differ on the 2025-26 budget")
    left = [a if a is not None else b for a, b in zip(line("Total", "ending_balance"), line("Total", "cash_reserve"))]
    left = [0 if v is None and t is not None else v for v, t in zip(left, total)]
    return {"years": [{"y": y, "col": basis[y]} for y in order], "funds": funds, "spending": total,
            "general": general, "special": line("General", "spending_special_education"),
            "purposes": purposes, "reserve": left, "pages": dict(pages)}


def add_students(school, enrolled) -> None:
    """Enrollment by year, as a seventh history column. Before 2006-07 many districts had only
    high schools, or none of the elementary districts later merged into them, so it starts there."""
    now, last = enrolled[FY], enrolled.get(INCOME_YEARS[1])
    school["students"] = {"total": int(now["students"]), "preschool": int(now["prekindergarten"]),
                          "incomeYear": int(last["students"]) if last else None}
    for row in school["history"]:
        r = enrolled.get(row[0])
        row.append(int(r["students"]) if r and row[0] >= "2006-2007" else None)


INCOME_YEARS = ("2023-2024", "2024-2025")
INCOME_LABELS = {"State aid": "State aid (the main school formula)", "Property tax credits": "Property tax credits paid by the state",
                 "Homestead exemption": "Homestead exemption, repaid by the state"}


def school_money_in(rows, budget) -> dict:
    """General Fund income: two actual years from the state, and what the filing names for 2025-26."""
    val, groups = defaultdict(lambda: [None, None]), []
    for r in rows:
        v, n = val[(r["source"], r["line"])], INCOME_YEARS.index(r["budget_year"])
        v[n] = (v[n] or 0) + int(r["amount"])
    have = [any(r["budget_year"] == y for r in rows) for y in INCOME_YEARS]
    for source in ("Local", "State", "Federal", "Other"):
        lines = [{"label": INCOME_LABELS.get(k[1], k[1]), "v": v} for k, v in val.items() if k[0] == source and any(v)]
        lines.sort(key=lambda p: (p["label"].startswith("Other "), -(p["v"][1] or 0), -(p["v"][0] or 0)))
        if lines:
            groups.append({"source": source, "lines": lines, "total": [
                sum(p["v"][n] or 0 for p in lines) if have[n] else None for n in (0, 1)]})
    # Credits are about a third of property tax plus credits in most districts. Far less suggests
    # the district reported them as property tax.
    tax, credits = val[("Local", "Property tax")][1] or 0, val[("State", "Property tax credits")][1] or 0
    return {"districtId": budget["state_district_id"], "lowCredits": tax > 1e6 and credits < 0.15 * (tax + credits),
            "moneyIn": {"years": list(INCOME_YEARS), "groups": groups, "total": [
                sum(g["total"][n] for g in groups) if have[n] else None for n in (0, 1)]},
            "budgetIn": {"tax": whole(num(budget["property_tax"])), "aid": whole(num(budget["state_aid"])),
                         "vehicles": whole(num(budget["motor_vehicle_taxes"])),
                         "official": whole(num(budget["official_state_aid_to_be_paid"])),
                         "calculated": whole(num(budget["official_state_aid_calculated"])), "page": budget["pdf_page"]}}


def taxed_counties(reach) -> list:
    """The counties a district taxes, largest share of its taxable value first."""
    total = sum(int(r["taxable_value_2025"]) for r in reach)
    return [{"name": r["county_name"], "slug": slugify(r["county_name"]), "value": int(r["taxable_value_2025"]),
             "share": round(int(r["taxable_value_2025"]) / total, 5)}
            for r in sorted(reach, key=lambda r: -int(r["taxable_value_2025"]))]


def build_fire(key, history, fixes, flags, reach, filing, revenue) -> dict:
    """A rural or suburban fire district: totals, history and the counties it taxes. The 2025-26
    notes rely on validation/fire_filings_2025_check.csv in the data repo; recheck them each year."""
    _, county, listed_as = key
    name = DISPLAY.get(listed_as, listed_as)
    slug, now, rows = slugify(name), history[FY], history_rows(history)
    for r in rows:  # a year with no figures is not a $0 budget
        if r[0] in history and history[r[0]]["filing_status"] == "no_data":
            r[1:] = [None] * 5
    notes = list(NOTES.get(slug, []))
    owes = re.search(r"Reports \$0 bond debt but budgets (\$[\d,.]*\d) in ([a-z ]+)", filing["note"])
    if owes and owes[2] == "bond payments":
        notes.append(f"The district reports no bond debt, but its budget includes {owes[1]} in bond payments. The $0 debt figure may leave something out. Ask the district before using it.")
    elif owes:
        notes.append(f"The district reports no bond debt, but its budget includes {owes[1]} in {owes[2]}. The form doesn't say how much it owes. Ask the district.")
    if filing["valuation_agrees"] == "blank on form":
        notes.append("The cover of the budget form leaves taxable value blank. The figure here comes from the state's data and closely agrees with Department of Revenue records.")
    if rows[0][0] > "2000-2001":
        notes.append(f"The state's data lists this district under this name starting in {short_year(rows[0][0])}. It may have budgeted under another name before that.")
    zero = [b[0] for a, b, c in zip(rows, rows[1:], rows[2:]) if a[3] and b[3] == 0 and c[3]]
    if zero:
        when = " and ".join(filter(None, (", ".join(map(short_year, zero[:-1])), short_year(zero[-1]))))
        notes.append(f"Debt is $0 in {when}, between years with debt. We haven't checked {'that year against the filing' if len(zero) == 1 else 'those years against the filings'}.")
    counties = taxed_counties(reach)
    if county not in [c["name"] for c in counties]:
        raise SystemExit(f"{name}: home county is not one it taxes")
    debt = {k: whole(num(now["outstanding_debt_" + k])) for k in ("principal", "interest", "total")}
    if debt["principal"] and debt["interest"] < 0.03 * debt["principal"]:
        debt["partialInterest"] = True
    return {"slug": slug, "name": name, "listedAs": listed_as, "kind": "fire", "group": FIRE, "county": county,
            "countySlug": slugify(county), "counties": counties, "pdf": now["report_link"], "history": rows,
            # Two districts have a different name in the Department of Revenue's list
            "also": revenue["revenue_name"].split(" / ")[-1].title() + " fire" if revenue["matched_on"] == "valuation" else "",
            **({"valueBlank": True} if filing["valuation_agrees"] == "blank on form" else {}),
            "agrees": revenue["finding"] == "agrees", "debt": debt, "notes": notes, **fixes_and_flags(fixes, flags)}


def build_local(key, history, fixes, flags, filing, revenue, values, reviewed, reach, no_value) -> dict:
    """A township, airport authority, county agricultural society or cemetery district: totals, history
    and where its tax falls. The 2025-26 notes rely on township_airport_fair_filings_2025_check.csv and
    cemetery_filings_2025_check.csv in the data repo's validation folder; recheck them each year."""
    group, county, listed_as = key
    kind, word, _ = LOCAL[group]
    name = DISPLAY.get(listed_as, re.sub(r"^St ", "St. ", listed_as))
    if kind == "township":
        name = re.sub(f" {county}$", f", {county}", name)
    filed_under, county = county, HOME.get(listed_as, county)
    slug, now, rows = slugify(name), history[FY], history_rows(history)
    waiver = now["filing_status"] == "no_data"
    for r in rows:  # a year with no figures is not a $0 budget
        if r[0] in history and history[r[0]]["filing_status"] == "no_data":
            r[1:] = [None] * 5
        if r[0] in no_value:
            r[2] = None
    notes = list(NOTES.get(slug, []))
    if no_value:
        blank_years = [short_year(y) for y in sorted(no_value)]
        notes.append(f"The {' and '.join(blank_years)} form{'s leave' if len(blank_years) > 1 else ' leaves'} taxable value blank, and we found no county certificate in the filing. So there is no taxable value or tax rate for {'those years' if len(blank_years) > 1 else 'that year'}.")
    if waiver:
        notes.append(f"This {word} filed a one-page waiver for 2025-26 instead of a budget, so there are no 2025-26 figures to show.")
    paid = {k: num(filing[k + "_payments"]) or 0 for k in ("bond", "airport_loan", "bank_loan", "other_debt")}
    said = [f"${v:,.2f}".replace(".00", "") + text for v, text in (
        (paid["bond"], " in bond payments"), (paid["airport_loan"], " to repay interest-free airport loans"),
        (paid["bank_loan"], " in payments on bank loans or similar"), (paid["other_debt"], " in other debt payments")) if v]
    if said:
        notes.append(f"The {word} reports no bond debt, but its 2025-26 budget includes {' and '.join(said)}. " + (
            f"The $0 debt figure may leave something out. Ask the {word} before using it." if paid["bond"]
            else f"The form doesn't say how much it still owes. Ask the {word}."))
    blank = filing["valuation_agrees"] == "blank on form" and (num(now["valuation"]) or 0) > 0
    if blank:
        notes.append("The cover of the budget form leaves taxable value blank. The figure here comes from the state's data and closely agrees with Department of Revenue records.")
    if rows[0][0] > "2000-2001":
        notes.append(f"The state's data lists this {word} under this name starting in {short_year(rows[0][0])}. We don't know whether it had a budget, or another name, before that.")
    for a, b, c in zip(rows, rows[1:], rows[2:]):
        if a[3] and b[3] == 0 and c[3]:
            notes.append(f"Debt is $0 in {short_year(b[0])}, between years with debt. " + (
                f"The form for that year says $0 too. Ask the {word} what happened." if reviewed.get((listed_as, b[0]), ("",))[0] == "state_value_confirmed"
                else "The filing isn't online, so we couldn't check it." if b[0] < "2012-2013" else "We haven't checked that year against the filing."))
    # Cities and villages get half of the township tax collected inside them, so more can be levied than requested
    asked, levied = num(now["total_property_tax"]) or 0, num(revenue["revenue_tax_levied"]) or 0
    more = kind == "township" and levied > 1.01 * asked
    if more and slug not in NOTES:
        shown, actual = (f"${100 * t / num(v):.3f}" for t, v in ((asked, now["valuation"]), (levied, revenue["revenue_valuation"])))
        rates = f"The rate owners pay is about {actual} per $100, not the {shown} shown here." if actual != shown else "The gap is too small to change the rate shown here."
        notes.append(f"The township requests ${asked:,.0f} in property tax, but the Department of Revenue lists ${levied:,.0f} as levied. One likely reason is a state law that gives cities and villages half of the township tax collected inside them. {rates}")
    counties = taxed_counties(reach) if kind == "cemetery" else []
    cents = 100 * asked / num(now["valuation"]) if kind == "cemetery" and asked else 0
    if cents > 0.017:
        notes.append(f"By our calculation, the tax rate is about {100 * cents:.2f} cents per $100. State law sets a limit of 1.7 cents for cemetery upkeep, and another 1.7 cents to buy cemetery land. The county board or voters can allow more. We found no explanation in the filing. Ask the district and the county before calling the rate a violation.")
    if kind == "cemetery" and bool(counties) == waiver or counties and county not in [c["name"] for c in counties]:
        raise SystemExit(f"{name}: wrong counties")
    # Whose property it taxes: the taxable value on an airport's form is its city's or its county's
    area = {"township": "township", "fair": "county", "airport": "", "cemetery": ""}[kind]
    value, city = num(now["valuation"]) or 0, ""
    if kind == "airport" and now["total_property_tax"] not in ("", "0.00"):
        near = [(abs(value / v - 1), t, n) for (t, c, n), v in values.items() if c == county and v and abs(value / v - 1) < 0.006]
        if not near:
            raise SystemExit(f"{name}: can't tell which property it taxes")
        _, t, n = min(near)
        area, city = ("county", "") if t == COUNTY else ("city", DISPLAY.get(n, n))
    if kind == "fair" and value and abs(value / values[COUNTY, county, county] - 1) > 0.006:
        raise SystemExit(f"{name}: taxable value is not the county's")
    found = revenue["finding"]
    if found not in ("agrees", "levied_through_city", "tax_differs", "valuation_differs", "auditor_only_no_tax") \
            and not (waiver and found == "auditor_missing_valuation"):
        raise SystemExit(f"{name}: no wording for the Revenue finding {found}")
    debt = {k: whole(num(now["outstanding_debt_" + k])) for k in ("principal", "interest", "total")}
    if debt["principal"] and debt["interest"] < 0.03 * debt["principal"]:
        debt["partialInterest"] = True
    return {"slug": slug, "name": name, "listedAs": listed_as, "kind": kind, "group": group, "county": county,
            "countySlug": slugify(county), "pdf": now["report_link"], "history": rows,
            **({"also": f"{county} Fair"} if kind == "fair" else {}),
            **({"filedUnder": filed_under} if filed_under != county else {}), **({"counties": counties} if kind == "cemetery" else {}),
            **({"badValue": [WRONG_VALUE[listed_as]]} if listed_as in WRONG_VALUE else {}),
            **({"area": area} if area else {}), **({"city": city, "citySlug": slugify(city)} if city else {}),
            **({"valueBlank": True} if blank else {}), **({"waiver": True} if waiver else {"debt": debt}),
            **({"levied": levied} if more else {}), "revenue": found, "notes": notes, **fixes_and_flags(fixes, flags)}


def build_special(key, history, fixes, flags, filing, revenue, values, reviewed, reach, no_value) -> dict:
    """A hospital, public health, history, redevelopment, road, drainage or other special district: totals,
    history and where its tax falls. The 2025-26 notes rely on special_filings_2025_check.csv in the data
    repo's validation folder; recheck them each year."""
    group, county, listed_as = key
    kind = SPECIAL_TYPES.get(group) or MISC_TYPES.get(listed_as) or ("health" if listed_as in SERVES else "hospital")
    name = DISPLAY.get(listed_as, re.sub(r" CRA$", " Community Redevelopment Authority", listed_as))
    word = SPECIAL_WORDS.get(kind, "district")
    slug, now, rows = slugify(name), history[FY], history_rows(history)
    health = kind == "health"
    if health != (filing["valuation_agrees"] == "not on form"):
        raise SystemExit(f"{name}: not on the form expected")
    for r in rows:  # a year with no figures is not a $0 budget, and no district has $0 in taxable value
        if r[0] in history and history[r[0]]["filing_status"] == "no_data":
            r[1:] = [None] * 5
        r[2] = r[2] or None
        if health:  # the form has no place for property tax, taxable value or debt
            if r[1] or r[3]:
                raise SystemExit(f"{name}: property tax or debt in {r[0]}")
            r[1:4] = [None] * 3
    notes = list(NOTES.get(slug, []))
    asked, value = num(now["total_property_tax"]) or 0, num(now["valuation"]) or 0
    blank_years = [short_year(y) for y in sorted(no_value) if y != FY and num(history[y]["total_property_tax"]) and not num(history[y]["valuation"])]
    if blank_years:
        notes.append(f"The {' and '.join(blank_years)} form{'s leave' if len(blank_years) > 1 else ' leaves'} taxable value blank, and we found no county certificate in the filing. So there is no taxable value or tax rate for {'those years' if len(blank_years) > 1 else 'that year'}.")
    owed = num(now["outstanding_debt_total"]) or 0
    bond, other = num(filing["bond_payments"]) or 0, num(filing["other_debt_payments"]) or 0
    said = lambda v: f"${v:,.2f}".replace(".00", "")
    if health and other:
        notes.append(f"The 2025-26 budget includes {said(other)} in debt payments, but the form has no place to say how much is owed. Ask the {word}.")
    elif bond and not owed:
        notes.append(f"The {word} reports no bond debt, but its 2025-26 budget includes {said(bond)} in bond payments. The $0 debt figure may leave something out. Ask the {word} before using it.")
    elif other and not owed:
        notes.append(f"The {word} reports no bond debt, but its 2025-26 budget includes {said(other)} in other debt payments. The form doesn't say how much it still owes. Ask the {word}.")
    elif other > 1000:
        notes.append(f"The debt shown here is only bonds. The 2025-26 budget also includes {said(other)} in other debt payments, and the form doesn't say how much is still owed on that debt. Ask the {word}.")
    if rows[0][0] > "2004-2005" or rows[0][0] > "2000-2001" and not health:
        notes.append(f"The state's data lists this {word} under this name starting in {short_year(rows[0][0])}. We don't know whether it had a budget, or another name, before that.")
    for a, b, c in zip(rows, rows[1:], rows[2:]):
        if a[3] and b[3] == 0 and c[3]:
            notes.append(f"Debt is $0 in {short_year(b[0])}, between years with debt. " + (
                f"The form for that year says $0 too. Ask the {word} what happened." if reviewed.get((listed_as, b[0]), ("",))[0] == "state_value_confirmed"
                else "The filing isn't online, so we couldn't check it." if b[0] < "2012-2013" else "We haven't checked that year against the filing."))
    if kind == "history" and value and 100 * asked / value > 0.00301:
        notes.append(f"By our calculation, the tax rate is about {10000 * asked / value:.3f} cents per $100. State law sets a limit of 0.3 cents for county historical societies. The county board or voters can allow more. We found no explanation in the filing. Ask the society and the county before calling the rate a violation.")
    counties = taxed_counties(reach)
    found = revenue["finding"]
    if bool(counties) != bool(asked and found in ("agrees", "auditor_missing_valuation")) or counties and county != MULTIPLE and county not in [c["name"] for c in counties]:
        raise SystemExit(f"{name}: wrong counties")
    if found not in ("agrees", "auditor_missing_valuation", "levied_through_city", "auditor_only_no_tax", "auditor_only_with_tax"):
        raise SystemExit(f"{name}: no wording for the Revenue finding {found}")
    # Whose property it taxes, when the taxable value on the form shows it is the whole city or county
    area, city = "", listed_as[:-4] if kind == "cra" else ""
    if kind == "cra" and asked:
        area = "city"
        if abs(value / values[CITY, county, city] - 1) > 0.006:
            raise SystemExit(f"{name}: taxable value is not the city's")
    if kind in ("history", "jpafair", "safety"):
        area = "county"
        if abs(value / values[COUNTY, county, county] - 1) > 0.006:
            raise SystemExit(f"{name}: taxable value is not the county's")
    debt = {k: whole(num(now["outstanding_debt_" + k])) for k in ("principal", "interest", "total")}
    if debt["principal"] and debt["interest"] < 0.03 * debt["principal"]:
        debt["partialInterest"] = True
    also = [listed_as] if kind == "cra" else [ALSO[listed_as]] if listed_as in ALSO else []
    bad = SPECIAL_WRONG_VALUE.get(listed_as)
    if bad and any(not num(history[y]["valuation"]) for y in bad):
        raise SystemExit(f"{name}: a taxable value listed as wrong is already blank")
    return {"slug": slug, "name": name, "listedAs": listed_as, "kind": "special", "type": kind, "group": group,
            "county": county, "countySlug": slugify(county), "pdf": now["report_link"], "history": rows,
            **({"also": also[0]} if also else {}), "counties": counties,
            **({"serves": [{"name": f"{c} County", "slug": slugify(f"{c} County")} for c in SERVES[listed_as].split(", ")], "servesSource": HEALTH_REPORT} if health else {}),
            **({"badValue": bad} if bad else {}), **({"area": area} if area else {}),
            **({"city": city, "citySlug": slugify(city)} if city else {}),
            **({} if health else {"debt": debt}), "revenue": found, "notes": notes, **fixes_and_flags(fixes, flags)}


def build_sid(key, history, fixes, flags, nickname, gaps) -> dict:
    """A sanitary and improvement district: totals and history. The 2025-26 notes rely on
    validation/sid_filings_2025_check.csv in the data repo; recheck them each year."""
    _, county, name = key
    slug, now, rows = slugify(name), history[FY], history_rows(history)
    waiver = now["filing_status"] == "no_data"
    for r in rows:  # the state records zeros for a year with no figures; that is not a $0 budget
        if r[0] in history and history[r[0]]["filing_status"] == "no_data":
            r[1:] = [None] * 5
    notes = list(NOTES.get(slug, []))
    if waiver:
        notes.append("This district filed a one-page waiver for 2025-26 instead of a budget. It collects no property tax this year, so there are no 2025-26 figures to show.")
    said = {"state_value_confirmed": "The filing gives no debt figure or says $0 too. Ask the district what happened.",
            "no_filing_online": "The filing isn't online, so we couldn't check it.",
            None: "We haven't checked those years against the filings."}
    owed = [i for i, r in enumerate(rows) if r[3]]
    for a, b in zip(owed, owed[1:]):
        zero = [r[0] for r in rows[a + 1:b] if r[3] == 0]
        if zero:
            when = short_year(zero[0]) + (f" through {short_year(zero[-1])}" if len(zero) > 1 else "")
            outcome, wrote = gaps.get((name, zero[0]), (None, "")) if len(zero) == 1 else (None, "")
            text = said[outcome] if len(zero) > 1 or outcome else "We haven't checked that year against the filing."
            if "Handwritten" in wrote:
                text = wrote + "."
            notes.append(f"Debt is $0 in {when}, between years with debt. {text}")
    own = fixes_and_flags(fixes, flags)
    for item in own["corrections"] + own["flags"]:  # this form counts warrants as well as bonds
        item["field"] = item["field"].replace("Bond debt", "Debt").replace("bond debt", "debt")
    return {"slug": slug, "name": name, "kind": "sid", "county": county, "countySlug": slugify(county),
            "nickname": re.sub(r"\s*\(.*$", "", nickname), "number": name.split("SID ")[1],
            "pdf": now["report_link"], "history": rows, "notes": notes, **own,
            **({"waiver": True} if waiver else {
                "debt": {"principal": whole(num(now["outstanding_debt_principal"])),
                         "interest": whole(num(now["outstanding_debt_interest"])),
                         "total": whole(num(now["outstanding_debt_total"]))}})}


def build_agency(key, history, fixes, flags) -> dict:
    """One of five Omaha and Lincoln agencies: totals and history. The notes rely on
    validation/agency_filings_2025_check.csv in the data repo; recheck them each year."""
    _, county, listed_as = key
    about, now = AGENCIES[listed_as], history[FY]
    if "twoRates" in about:  # its taxable value changes meaning from year to year; the page says so
        if abs(sum(about["twoRates"][k]["tax"] for k in ("county", "city")) - num(now["total_property_tax"])) > 1:
            raise SystemExit(f"{about['name']}: the two parts of its tax no longer add up; read the new filing")
        flags = [f for f in flags if "valuation" not in f["field"]]
    return {"slug": slugify(about["name"]), "listedAs": listed_as, "kind": "agency", "county": county,
            "countySlug": slugify(county), **about, "pdf": now["report_link"], "history": history_rows(history),
            "debt": {"principal": whole(num(now["outstanding_debt_principal"])),
                     "interest": whole(num(now["outstanding_debt_interest"])),
                     "total": whole(num(now["outstanding_debt_total"]))},
            "notes": list(NOTES.get(slugify(about["name"]), [])), **fixes_and_flags(fixes, flags)}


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
        **fixes_and_flags(fixes, flags),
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


def compare_schools(schools: dict) -> None:
    """Median per-student figures for the districts closest in enrollment. Each amount is
    divided by the enrollment of its own year."""
    same = [p for p in schools.values() if "students" in p]
    for p in same:
        now, last = p["students"]["total"], p["students"]["incomeYear"]
        h, rates = p["history"][-1], {}
        if h[1]:
            rates["Property tax requested", FY] = h[1] / now
        if last:
            income = {(g["source"], x["label"]): x["v"][1] for g in p["moneyIn"]["groups"] for x in g["lines"]}
            federal = [g["total"][1] for g in p["moneyIn"]["groups"] if g["source"] == "Federal"]
            if p["general"][1]:
                rates["General Fund spending, actual or estimated, with transfers", INCOME_YEARS[1]] = p["general"][1] / last
            rates["State aid received (the main school formula)", INCOME_YEARS[1]] = (income.get(("State", INCOME_LABELS["State aid"])) or 0) / last
            rates["Federal money received", INCOME_YEARS[1]] = ((federal or [0])[0] or 0) / last
        if h[3]:
            rates["Bond debt, with interest", FY] = h[3] / now
        p["_rates"] = rates
    for p in same:
        size = p["students"]["total"]
        near = sorted((q for q in same if q is not p), key=lambda q: (
            max(q["students"]["total"], size) / min(q["students"]["total"], size), q["slug"]))[:PEERS]
        p["compare"] = []
        for k, here in p["_rates"].items():
            theirs = [q["_rates"][k] for q in near if k in q["_rates"]]
            if len(theirs) >= 5:
                p["compare"].append({"label": k[0], "year": k[1], "here": round(here, 2),
                                     "median": round(statistics.median(theirs), 2), "n": len(theirs)})
        p["peers"] = [{"slug": q["slug"], "name": q["name"], "students": q["students"]["total"]}
                      for q in sorted(near, key=lambda q: -q["students"]["total"])]


if __name__ == "__main__":
    main()
