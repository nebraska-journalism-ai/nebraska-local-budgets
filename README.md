# Nebraska local budgets

What do your local governments do with your taxes? An app that shows 2025-26 budgets for Nebraska's counties, cities, villages, school districts, and fire, hospital, cemetery and other local districts that filed one.

**Use it:** https://nebraska-journalism-ai.github.io/nebraska-local-budgets/
**Data:** [nebraska-budget-data](https://github.com/nebraska-journalism-ai/nebraska-budget-data)

## What it shows

For each of 93 counties and 524 cities and villages:

- Property tax, tax rate, the most it can spend, and debt
- Each year since 2000-01, as a chart and a table
- Where the money comes from and what it is spent on: two past years and the 2025-26 budget
- Dollars per resident next to the 10 places closest in population
- Every other local government filed in the same county, with a link to each PDF
- Where we differ from the state's data, unusual figures to check, and a CSV download

For each of 245 school districts (244 districts and the Learning Community of Douglas and Sarpy Counties): property tax, tax rate, total budget, debt and history since 1999-2000. Spending by fund and special education's share cover three years; spending by purpose appears for the 28 districts where we found it in the filing. General Fund income by source comes from the Nebraska Department of Education for 2023-24 and 2024-25, along with the property tax, state aid and motor vehicle taxes named on the 2025-26 form. Enrollment goes back to 2006-07, and dollars per student appear next to the 10 districts closest in enrollment. The Learning Community has no income by source or enrollment.

For each of 47 districts that cross county lines (23 natural resources districts, 6 community colleges, 17 educational service units and their coordinating council): property tax, tax rate, total budget, debt, history since 2000-01 and the counties it taxes. County lists include the ones that tax property there. Their 2025-26 budgets and debt match the filings. There are no income or spending details yet.

For each of 370 sanitary and improvement districts (SIDs): property tax, tax rate, total budget, bonds and warrants owed, and history since 2000-01. All 2025-26 figures were compared with the filings, and seven districts were corrected. Seven others filed waivers and have no 2025-26 figures. Sarpy County pages can be found by subdivision name. There are no income or spending details yet.

For each of 410 rural and suburban fire districts: property tax, tax rate, total budget, bond debt, history since 2000-01 and the counties it taxes. County lists include every fire district that taxes property there; 171 districts cross county lines. All 2025-26 figures were compared with the filings, and 14 districts have corrections. There are no income or spending details yet.

For each of 330 townships, 48 airport authorities and 82 county agricultural societies, which run county fairs: property tax, tax rate, total budget, bond debt, history since 2000-01 and whose property it taxes. All 2025-26 figures were compared with the filings, and nine places have corrections. Six others filed waivers and have no 2025-26 figures. Some others have no 2025-26 record in the state's data, so they have no page. They include 15 Harlan County townships that levied no tax and the Omaha, Beatrice, Crete, Gothenburg and Sargent airports. There are no income or spending details yet.

For each of 84 cemetery districts: property tax, tax rate, total budget, bond debt, history since 2000-01 and the counties it taxes. All 2025-26 figures were compared with the filings, and seven districts have corrections. Two others filed waivers and have no 2025-26 figures. There are no income or spending details yet.

For each of 76 other special districts: property tax, tax rate, total budget, bond debt, history since 2000-01 and whose property it taxes. They are 11 hospital districts, 16 public health departments, 21 county historical societies, 6 community redevelopment authorities, 7 drainage districts, 4 road improvement districts and 11 others, such as reclamation districts and joint public agencies. All 2025-26 figures were compared with the filings, and two places have corrections. Another 63 filed waivers instead of budgets and have no page. Health department forms have no line for property tax, taxable value or debt, so those pages show the counties served and the total budget. There are no income or spending details yet.

For five Omaha and Lincoln agencies (Omaha's transit authority, the Omaha-Douglas and Lincoln-Lancaster public building commissions, and Lancaster County's railroad safety district and jail agency): property tax, tax rate, total budget, debt, history and what each one does. Their 2025-26 figures were compared with the filings, and one was corrected. The jail agency has two tax rates, so its page shows both and leaves out past rates. Nine past taxable values were corrected because the state had counted Lincoln twice or recorded zero.

Each place has its own address, such as `?place=blair` or `?place=washington-county`.

## How it works

Plain HTML, CSS and JavaScript with no build step for the page. `build_data.py` turns the data repo's files into small JSON files under `data/`. Both scripts need only Python.

```bash
python3 build_data.py ../nebraska-budget-data
python3 check_data.py ../nebraska-budget-data
python3 -m http.server
```

`build_data.py` stops if a place is missing or its spending doesn't add up. `check_data.py` compares the result with the source files separately, about 326,000 figures. `.github/workflows/refresh-data.yml` runs both when started by hand from the Actions tab, and commits only what changed.

## Notes on the data

- **490 figures are waiting for a person to check them.** Claude, an AI model, typed them from page images that software couldn't read. They are in 39 places, and each of those pages says so.
- **Transfers are left out of spending and income,** except in "Total budget" and the lists of departments and funds. Utilities with their own budget are one total on the form, which can include transfers we can't separate. "Total budget" matches the state's figure, apart from our listed corrections.
- **Similar places** are the 10 closest in population, by ratio. The comparison uses the median of those that list the item, and an item is hidden if fewer than five do.
- **Tax rate** is property tax requested divided by taxable value. It is not an official levy.
- **School tax and taxable value** for 2025-26 closely agree with Department of Revenue records in all 244 districts (within 5% for value and 10% for tax). Total budgets and debt were compared with all 245 filings, mostly by software, and three figures were corrected. Earlier years have not been checked.
- **Per-student figures** divide each amount by the same year's fall enrollment, including preschool. They are not the state's official per-pupil cost. Enrollment before 2006-07 is left out because the state then had hundreds of elementary-only districts.
- **Omaha-area school taxes** are left out for 2009-10 through 2016-17 in 11 districts, because the state's figures are missing a shared levy.
- **School taxable values** start in 2009-10 in the state's data, so tax rates do too.
- **Five villages** (Burton, Gandy, Lorton, South Bend, Stockham) have no 2025-26 totals in the state's data. Their income and spending come from the filings.
- **Anoka** filed a waiver instead of a budget, so only its history is shown.
- **Huntley, Lamar, Santee and Winslow** have no 2025-26 budget and are not in the app.
- Notes about single places, such as Blair's debt, are in `NOTES` in `build_data.py`. Review them each year.

Part of the [Nebraska Journalism AI Workshop](https://nebraska-journalism-ai.github.io/).
