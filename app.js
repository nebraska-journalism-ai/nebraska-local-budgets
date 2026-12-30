/* Nebraska local budgets. Reads data/index.json for the search list, then
   data/places/<slug>.json and data/counties/<slug>.json for one place.
   Each place has its own address: ?place=blair */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const flat = (s) => s.toLowerCase().replace(/^saint /, "st ").replace(/[^a-z0-9]/g, "");
  const fy = (y) => `${y.slice(0, 4)}–${y.slice(7)}`;
  const count = (n) => n.toLocaleString("en-US");
  const counties = (n) => `${n} ${n === 1 ? "county" : "counties"}`;
  const home = document.title;
  const MULTIPLE = "Multiple Counties"; // how the state files places with no home county
  let index = [], ticket = 0, redraw = null;

  // ---------- numbers ----------
  function full(v) { return v == null ? "–" : `${v < 0 ? "−" : ""}$${count(Math.abs(Math.round(v)))}`; }
  function short(v) {
    if (v == null) return "–";
    const a = Math.abs(v), s = v < 0 ? "−" : "";
    if (a >= 999.5e6) return `${s}$${(a / 1e9).toFixed(2)}B`;
    if (a >= 999500) return `${s}$${(a / 1e6).toFixed(a >= 99.95e6 ? 0 : 1)}M`;
    if (a >= 1e4) return `${s}$${Math.round(a / 1e3)}K`;
    return full(v);
  }
  function words(v) {
    const a = Math.abs(v), s = v < 0 ? "−" : "";
    if (a >= 999.95e6) return `${s}$${(a / 1e9).toFixed(2)} billion`;
    if (a >= 999950) return `${s}$${(a / 1e6).toFixed(1)} million`;
    return full(v);
  }
  const both = (v) => (v == null ? "–" : `<span class="full">${full(v)}</span><span class="short">${short(v)}</span>`);
  const rate = (v) => (v == null ? "–" : `$${v.toFixed(3)}`);
  const link = (p) => `<a href="?place=${p.slug}" data-place="${p.slug}">${esc(p.name)}</a>`;

  // ---------- search ----------
  // "SID 264", "Sarpy SID 264", "Sarpy County SID #264" or just "264"
  function findSid(q) {
    const m = q.trim().toLowerCase().match(/^(?:(.*?)\s*(?:county\s+)?(?:s\.?i\.?d\.?|sanitary (?:and |& )?improvement district)\s*(?:no\.?|#)?\s*|#?)(\d+(?:-?a)?)$/);
    if (!m) return null;
    const hits = index.filter((p) => p.kind === "sid" && flat(p.number).startsWith(flat(m[2])) && flat(p.county).startsWith(flat(m[1] || "")));
    const exact = (p) => (flat(p.number) === flat(m[2]) ? 0 : 1);
    return hits.length ? hits.sort((a, b) => exact(a) - exact(b) || byName(a, b)).slice(0, Math.max(8, hits.filter((p) => !exact(p)).length)) : null;
  }
  const byName = (a, b) => a.name.localeCompare(b.name, "en", { numeric: true });
  const called = (p) => (p.nickname ? `${p.name} (${p.nickname})` : p.name);
  function find(q) {
    const k = flat(q);
    if (!k) return [];
    const byNumber = findSid(q);
    if (byNumber) return byNumber;
    // "Blair fire" finds Blair Rural Fire District
    const said = q.toLowerCase().replace(/[^a-z0-9 ]/g, "").split(/\s+/).filter((w) => w && w !== "and"), asksFire = said.some((w) => w.length > 2 && "fire".startsWith(w));
    // "Logan township Gage" and "Western Nebraska airport" work the same way
    const asks = { fire: asksFire, township: said.some((w) => w.length > 3 && "townships".startsWith(w)), airport: said.some((w) => w.length > 3 && "airports".startsWith(w)), fair: said.some((w) => w === "fair" || w === "ag" || (w.length > 3 && "agricultural".startsWith(w))), cemetery: said.some((w) => w.length > 3 && ("cemetery".startsWith(w) || w === "cemeteries")),
      special: said.some((w) => w.length > 2 && (["hospital", "health", "historical", "drainage", "road", "redevelopment", "reclamation", "railroad", "fairgrounds"].some((k) => k.startsWith(w)) || w === "history" || w === "cra")) };
    const words = (p) => `${p.name} ${p.also || ""}`.toLowerCase().replace(/[^a-z0-9 -]/g, "").split(/[ -]/);
    const byKind = (p) => (asks[p.kind] && said.map((w) => ({ cemeteries: "cemetery", history: "histor" }[w] || w)).every((w) => words(p).some((n) => n.startsWith(w))) ? 1 : 9);
    // So SIDs, fire districts and townships don't crowd out other places
    const late = (x) => (x.s === 0 || asks[x.p.kind] ? 0 : x.p.kind === "sid" ? 2 : x.p.kind === "fire" || localOf(x.p) ? 1 : 0);
    const score = (n) => (n === k ? 0 : n.startsWith(k) ? 1 : n.includes(k) ? 2 : 9);
    return index.map((p) => ({ p, s: Math.min(score(flat(p.name)), p.also || p.nickname ? score(flat(p.also || p.nickname)) : 9, byKind(p)) })).filter((x) => x.s < 9)
      .sort((a, b) => late(a) - late(b) || a.s - b.s || b.p.population - a.p.population || byName(a.p, b.p)).slice(0, 8).map((x) => x.p);
  }
  function showMatches() {
    const q = $("search").value, hits = find(q);
    $("matches").hidden = !flat(q);
    $("matches").innerHTML = hits.length
      ? hits.map((p) => `<li><a href="?place=${p.slug}" data-place="${p.slug}">${esc(p.nickname || p.name)} <span>${p.nickname ? esc(p.name) : p.kind === "county" ? "County" : p.kind === "township" ? "Township" : p.kind === "district" ? (p.counties.length ? counties(p.counties.length) : "Statewide") : p.county === MULTIPLE ? counties(p.counties.length) : esc(p.county)}</span></a></li>`).join("")
      : `<li class="none">No local government here by that name. Try its county instead.</li>`;
    $("found").textContent = flat(q) ? `${hits.length} match${hits.length === 1 ? "" : "es"}` : "";
  }
  function closeMatches() { $("matches").hidden = true; }

  // ---------- history chart ----------
  // A history row is [year, property tax, taxable value, debt, resources, total budget],
  // plus students for school districts.
  const yearList = (ys) => ys.map(fy).join(", ").replace(/, ([^,]*)$/, " and $1");
  const MEASURES = {
    tax: { label: "Property tax", get: (h) => h[1] || null, flags: ["Property tax", "Property tax against taxable value"], tip: words, axis: short, end: short,
      note: "The amount requested each year, not adjusted for inflation." },
    rate: { label: "Tax rate", get: (h, p) => (h[1] && h[2] && !(p.badValue || []).includes(h[0]) ? (h[1] / h[2]) * 100 : null), flags: ["Property tax against taxable value", "Taxable value", "Property tax"], tip: (v) => `${rate(v)} per $100`, axis: (v, step) => `$${v.toFixed([2, 3].find((d) => Math.abs(step * 10 ** d - Math.round(step * 10 ** d)) < 1e-6) || 4)}`, end: rate,
      note: "Property tax divided by taxable value: what an owner pays per $100 of taxable value." },
    value: { label: "Taxable value", get: (h) => h[2] || null, flags: ["Taxable value"], tip: words, axis: short, end: short,
      note: "The value of all taxable property, not adjusted for inflation." },
    spending: { label: "Total budget", get: (h) => h[5] || null, flags: ["Budgeted spending"], tip: words, axis: short, end: short,
      note: "The most it could spend each year, including transfers between its own funds. Not adjusted for inflation." },
    debt: { label: "Debt", get: (h) => h[3], flags: [], tip: words, axis: short, end: short,
      sidNote: "Bonds and warrants owed at the start of each year, with the interest listed on each form. The 2014–15 forms we checked asked only about bonds; forms since at least 2016–17 also count warrants, so some jumps may come from the form. $0 can mean debt wasn't reported. Not adjusted for inflation.",
      note: "Bonds owed at the start of each year, with future interest. Not adjusted for inflation." },
    students: { label: "Students", get: (h) => h[6] || null, flags: [], tip: (v) => `${count(v)} students`, axis: count, end: count, zero: "0",
      note: "Students enrolled each fall, including preschool. A sudden change can mean districts merged." },
  };

  function niceStep(max) {
    const raw = max / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    return [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw * 0.999);
  }
  function drawChart(p, key) {
    const el = $("chart"), m = MEASURES[key];
    const all = p.history.map((h) => ({ y: h[0], v: m.get(h, p), flag: p.flags.some((f) => f.year === h[0] && m.flags.includes(f.field)) }));
    // School charts start at the first year with a figure; the state has no school values before 2009-10
    const start = p.kind === "school" ? Math.max(0, all.findIndex((d) => d.v != null)) : 0, pts = all.slice(start);
    const hides = (key === "tax" || key === "rate") && p.withheld && p.withheld.length;
    const top = Math.max(...pts.map((d) => d.v || 0)), n = pts.length - 1;
    $("chart-note").textContent = (key === "debt" && p.kind === "sid" ? m.sidNote : key === "debt" && p.debt && p.debt.partialInterest ? m.note.replace("future interest", "the interest listed on each form") : m.note) +
      (key === "students" && pts[0].y === "2006-2007" ? " Starts in 2006–07, after Nebraska merged its elementary-only districts into others. Earlier counts can't be compared." :
        key === "students" && start ? ` Starts when the state began counting this district separately under its current ID.${REASONS[p.slug] ? ` ${REASONS[p.slug]}` : ""}` :
        start && !hides ? ` Starts with the first year in the state's data.` : "") +
      (hides ? ` ${fy(p.withheld[0])} through ${fy(p.withheld[p.withheld.length - 1])} are left out because the state's figures are incomplete.` : "") +
      (key === "rate" && p.badValue ? ` ${yearList(p.badValue)} ${p.badValue.length > 1 ? "are" : "is"} left out because the taxable value ${p.kind === "cemetery" ? "on that year's form" : `in the state's data for ${p.badValue.length > 1 ? "those years" : "that year"}`} looks wrong.` : "") +
      (pts.some((d) => d.v == null && !(hides && p.withheld.includes(d.y)) && !(key === "rate" && (p.badValue || []).includes(d.y))) ? " Gaps are years with zero or nothing in the state's data." : "") +
      (pts.some((d) => d.flag && d.v != null) ? " Hollow circles are figures our checks found unusual." : "");
    if (!top) { el.innerHTML = `<p class="note">${key === "debt" ? "No debt reported in any year." : "Nothing reported in any year."}</p>`; return; }

    const W = Math.max(300, el.clientWidth), H = W < 560 ? 240 : 300, L = 56, R = 16, T = 26, B = 28;
    const step = niceStep(top), max = Math.ceil(top / step - 1e-9) * step;
    const x = (i) => L + (i / Math.max(1, n)) * (W - L - R), y = (v) => T + (1 - v / max) * (H - T - B);
    let grid = "", text = "", path = "", dots = "", pen = false;
    for (let v = 0; v <= max * 1.001; v += step) {
      grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="${v ? "" : "zero"}"/>`;
      text += `<text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v ? m.axis(v, step) : m.zero || "$0"}</text>`;
    }
    const every = W < 560 ? 8 : 5;
    pts.forEach((d, i) => {
      if ((n - i) % every === 0) text += `<text x="${i === n ? W - R : x(i)}" y="${H - 6}" text-anchor="${i === n ? "end" : "middle"}">${fy(d.y)}</text>`;
      if (d.v == null) { pen = false; return; }
      path += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(d.v).toFixed(1)}`; pen = true;
      const alone = (i === 0 || pts[i - 1].v == null) && (i === n || pts[i + 1].v == null);
      if (d.flag) dots += `<circle class="flagged" cx="${x(i)}" cy="${y(d.v)}" r="5"/>`;
      else if (alone || i === n) dots += `<circle class="dot" cx="${x(i)}" cy="${y(d.v)}" r="5"/>`;
    });
    const last = pts[n];
    if (last.v != null) text += `<text class="end" x="${W - R}" y="${y(last.v) + (n && pts[n - 1].v > last.v && y(last.v) < H - B - 24 ? 20 : -11)}" text-anchor="end">${m.end(last.v)}</text>`;
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" tabindex="0" role="img" aria-label="${esc(m.label)} in ${esc(p.name)}, ${fy(pts[0].y)} to ${fy(last.y)}. Arrow keys read each year; the table below has every value."><g class="grid">${grid}</g>${text}<path d="${path}"/>${dots}<g class="hover"></g></svg><div class="tip" role="status" hidden></div>`;

    const svg = el.querySelector("svg"), tip = el.querySelector(".tip"), hover = el.querySelector(".hover");
    let at = n;
    function show(i) {
      at = Math.max(0, Math.min(n, i));
      const d = pts[at], px = x(at);
      hover.innerHTML = `<line class="cross" x1="${px}" x2="${px}" y1="${T}" y2="${H - B}"/>${d.v == null ? "" : `<circle class="dot" cx="${px}" cy="${y(d.v)}" r="5"/>`}`;
      tip.innerHTML = `${fy(d.y)}<b>${d.v == null ? "Zero or not reported" : m.tip(d.v)}</b>${d.flag ? "Unusual figure; check the filing" : ""}`;
      tip.hidden = false;
      const w = tip.offsetWidth;
      tip.style.left = `${px + w + 14 > W ? Math.max(0, px - w - 10) : px + 10}px`;
    }
    function hide() { tip.hidden = true; hover.innerHTML = ""; }
    function point(e) {
      const b = svg.getBoundingClientRect(), sx = ((e.clientX - b.left) * W) / b.width;
      show(Math.round(((sx - L) / (W - L - R)) * n));
    }
    svg.addEventListener("pointermove", point);
    svg.addEventListener("pointerdown", point);
    svg.addEventListener("pointerleave", hide);
    svg.addEventListener("focus", () => { if (svg.matches(":focus-visible")) show(at); });
    svg.addEventListener("blur", hide);
    svg.addEventListener("keydown", (e) => {
      const to = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: n }[e.key];
      if (to != null) { e.preventDefault(); show(to); } else if (e.key === "Escape") hide();
    });
  }

  // ---------- tables ----------
  const BASIS = { actual: "actual", actual_or_estimated: "actual or estimated", adopted_budget: "budget" };
  const th = (label, cls) => `<th scope="col"${cls ? ` class="${cls}"` : ""}>${label}</th>`;
  const table = (head, body, cls, caption) => `<div class="table-wrap"><table${cls ? ` class="${cls}"` : ""}>${caption ? `<caption>${esc(caption)}</caption>` : ""}<thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;

  function money(p, rows, o) {
    const cols = o.budgetOnly ? [2] : [0, 1, 2];
    const top = Math.max(1, ...rows.map((r) => r.v[2] || 0));
    const cls = (i) => (i === 1 ? "n mid" : "n");
    const head = th(o.first) + cols.map((i) => th(`${fy(p.years[i].y)}<br>${BASIS[p.years[i].col]}`, cls(i))).join("") + (o.noPeople ? "" : th(`Per resident,<br>${fy(p.years[2].y)}`, "n"));
    const cells = (v) => cols.map((i) => `<td class="${cls(i)}">${both(v[i])}</td>`).join("") + (o.noPeople ? "" : `<td class="n">${v[2] == null ? "–" : full(v[2] / p.population)}</td>`);
    const row = (r, kind) => `<tr${kind ? ` class="${kind}"` : ""}><th scope="row">${esc(r.label)}${kind ? "" : `<span class="meter" style="width:${Math.max(0, ((r.v[2] || 0) / top) * 100).toFixed(1)}%" aria-hidden="true"></span>`}</th>${cells(r.v)}</tr>`;
    const body = rows.map((r) => row(r)).join("") + (o.total ? row({ label: "Total", v: o.total }, "total") : "") + (o.aside || []).map((r) => row(r, "aside")).join("");
    return table(head, body, "money", `${o.caption} Bars show ${fy(p.years[2].y)}.`);
  }
  function pages(p, name) {
    const list = [...new Set((p.pages[name] || []).filter(Boolean))].sort((a, b) => a - b);
    return list.length ? `<p class="note">From the filing, ${list.map((n) => `<a href="${esc(p.pdf)}#page=${esc(n)}">page ${esc(n)}</a>`).join(", ")}.</p>` : "";
  }

  // ---------- sections ----------
  function tiles(p) {
    const now = p.history[p.history.length - 1], before = p.history[p.history.length - 2] || [], out = [], isSchool = p.kind === "school", isDistrict = p.kind === "district", isSid = p.kind === "sid", isAgency = p.kind === "agency", isFire = p.kind === "fire", local = localOf(p), basic = isDistrict || isSid || isAgency || isFire || !!local;
    if (p.serves) out.push(["None", "Property tax", "The state's budget form for health departments has no line for it."]);
    else if ((isSid || local) && !p.waiver && !now[1]) out.push(["$0", "Property tax", "It requested no property tax this year."]);
    if (now[0] === "2025-2026" && now[1] && !p.stateMissing) {
      let change = "";
      if (before[1]) {
        const pct = ((now[1] - before[1]) / before[1]) * 100;
        change = Math.abs(pct) < 0.05 ? " About the same as the year before." : ` ${pct > 0 ? "Up" : "Down"} ${Math.abs(pct).toFixed(1)}% from the year before.`;
      }
      out.push([words(now[1]), "Property tax", `${basic ? "" : isSchool ? (p.students ? `${full(now[1] / p.students.total)} per student.` : "") : `${full(now[1] / p.population)} per resident.`}${change}`.trim()]);
      if (p.twoRates) {
        const [a, b] = twoRates(p);
        out.push([rate(a + b), "Tax rate per $100 in Lincoln", `${rate(a)} in the rest of the county. About ${full((a + b) * 2500)} a year in Lincoln, or ${full(a * 2500)} elsewhere, on $250,000 of taxable value.`]);
      } else if (now[2] && MEASURES.rate.get(now, p)) {
        const r = MEASURES.rate.get(now, p);
        out.push([rate(r), "Tax rate per $100 of value", `Our calculation, not the official levy. About ${full(r * 2500)} a year to the ${isSid ? "SID" : isFire ? "fire district" : local ? local.short : isAgency ? AGENCY[p.type].short : isDistrict ? DISTRICT[p.type].short : isSchool ? (p.learningCommunity ? "Learning Community" : "school district") : p.kind === "county" ? "county" : "city or village"} alone on $250,000 of taxable value.`]);
      }
    }
    if (isSchool || basic) {
      if (now[5]) out.push([words(now[5]), "Total budget", "The most it can spend, including transfers between its own funds."]);
    } else if (!p.waiver && p.spending[2] != null) {
      const past = p.spending[0] == null ? "" : ` It spent ${words(p.spending[0])} in ${fy(p.years[0].y)}.`;
      out.push([words(p.spending[2]), "Most it can spend", `Not counting transfers between its own funds.${past}`]);
    }
    if (p.debt && isSid) {
      out.push(p.debt.total ? [words(p.debt.total), "Bonds and warrants owed", `${words(p.debt.principal || 0)} still owed${p.debt.interest ? `, plus ${words(p.debt.interest)} in interest listed on the form` : ". The form lists no interest"}.`]
        : ["$0", "Bonds and warrants owed", "No debt reported on the budget form."]);
    } else if (p.debt) {
      out.push(p.debt.total ? [words(p.debt.total), "Bond debt", `${words(p.debt.principal || 0)} still owed plus ${words(p.debt.interest || 0)} in ${p.debt.partialInterest ? "interest listed on the form" : "future interest"}.`]
        : ["$0", "Bond debt", isFire || local ? "No bond debt reported on the budget form. It doesn't ask about other loans." : isDistrict || isAgency ? "No bond debt reported on the budget form." : "No bonds reported on the budget form."]);
    }
    return `<div class="stats">${out.map(([n, l, d]) => `<div class="stat"><div class="num">${n}</div><div class="label"><strong>${l}</strong>${d}</div></div>`).join("")}</div>`;
  }

  // ---------- districts that cross county lines ----------
  const DISTRICT = {
    nrd: { name: "Natural resources district", short: "district", does: "Natural resources districts manage groundwater, flood control and soil conservation. Many also run parks and trails. Nebraska has 23, and together they cover the whole state." },
    college: { name: "Community college", short: "college", does: "Nebraska has six community college areas, and together they cover the whole state. Property owners pay the tax for their area whether or not they live near a campus.",
      law: `<strong>Why property tax fell in 2024–25.</strong> A 2023 law, <a href="https://www.nebraskalegislature.gov/bills/view_bill.php?DocumentID=50310">LB243</a>, replaced most of the colleges' property tax with state money. They can still collect up to 2 cents per $100, plus more if needed to repay certain bonds, for <a href="https://www.nebraskalegislature.gov/laws/statutes.php?statute=85-1517">construction and bond payments</a>. They can collect more only if the state money falls short.` },
    esu: { name: "Educational service unit", short: "service unit", does: "Educational service units provide services that school districts share, such as special education, staff training and technology support. Their property tax is separate from the school district's." },
  };
  function district(p) {
    const d = DISTRICT[p.type], n = p.counties.length;
    const rows = p.counties.map((c) => `<tr><th scope="row">${link(c)}<span class="meter" style="width:${(c.share / p.counties[0].share * 100).toFixed(1)}%" aria-hidden="true"></span></th><td class="n">${both(c.value)}</td><td class="n">${share(c.share)}</td></tr>`).join("");
    return `<section aria-labelledby="do-h"><h2 id="do-h">What it does</h2><p>${d.does}</p>${d.law ? `<p>${d.law}</p>` : ""}</section>
      ${n ? `<section aria-labelledby="in-h"><h2 id="in-h">Where its property tax comes from</h2>
        <p>It taxes property in ${n === 1 ? `one county, and may not cover all of it` : `${n} counties, though it may cover only part of some`}. ${n > 1 ? `The rate is meant to be the same throughout, so each county's share of the taxable value shows about how much of the tax it pays.` : ""}</p>
        ${table(th("County") + th("Taxable value<br>in this district", "n") + th("Share", "n"), rows, "money")}
        <p class="note">From the Nebraska Department of Revenue's 2025 list of taxing subdivisions. To find out which district an address is in, check its property tax statement or ask the county assessor.</p></section>` : ""}
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>${n ? "Property tax and taxable value for 2025–26 were compared with Nebraska Department of Revenue records, and " + (p.slug === "central-community-college" ? "taxable value closely agrees. The tax differs because of <a href=\"https://auditors.nebraska.gov/APA_Reports/2026/CO65-12022026-July_1_2025_through_June_30_2026_Audit_Report_and_Management_Letter.pdf\">an error in Nuckolls County, described in a state audit</a> (management letter, page 3)." : "they closely agree.") : "It has no property tax or taxable value to check."} We ${n ? "also " : ""}compared the 2025–26 total budget and debt with the filing, and they match. ${p.corrections.length ? "Any corrections to earlier years are listed below. " : ""}Other figures from earlier years come straight from the state auditor's data.</p>
        <p>We haven't pulled income or spending details for this type of district. <a href="${esc(p.pdf)}">Open the filing</a> to see them.</p></section>`;
  }
  // ---------- sanitary and improvement districts ----------
  const law = (n, text) => `<a href="https://nebraskalegislature.gov/laws/statutes.php?statute=${n}">${text}</a>`;
  function sid(p) {
    const d = p.debt, thin = d && d.principal && d.interest < d.principal * 0.03;
    const lookup = { "Sarpy County": `The subdivision name comes from Sarpy County's <a href="https://apps.sarpy.gov/sidslookup/">SID lookup</a>.`,
      "Douglas County": `To find out which SID an address is in, use Douglas County's <a href="https://www.votedouglascounty-ne.gov/sid.aspx">address search</a>.` }[p.county] || "To find out which SID an address is in, check its property tax statement or ask the county assessor.";
    return `<section aria-labelledby="do-h"><h2 id="do-h">What it does</h2>
        <p>A sanitary and improvement district, or SID, is a small local government formed by property owners. It can build and pay for ${law("31-727", "things a neighborhood or business area needs")}, such as sewers, water, streets and parks. Its ${law("31-735", "elected trustees")} set a property tax to ${law("31-739", "run the district and repay its bonds")}. That tax is on top of county, school and other property taxes.</p>
        <p>If a city or village annexes the whole district, ${law("31-763", "the city or village takes over its property and debts")}.</p>
        <p>${lookup}</p></section>
      ${p.waiver ? "" : `<section aria-labelledby="read-h"><h2 id="read-h">Before you use these numbers</h2>
        <ul class="sources"><li><strong>Debt is more than bonds.</strong> It includes warrants, which are IOUs a district can use to pay for work before it sells bonds.</li>
        ${thin ? `<li><strong>The interest may be incomplete.</strong> The form lists ${d.interest ? `${full(d.interest)} in interest on ${full(d.principal)} owed` : `no interest on the ${full(d.principal)} owed`}. That may not be all the interest still to come, so the full cost could be higher.</li>` : ""}
        <li><strong>The budget may count some money twice.</strong> If a district pays a bill with a warrant and repays the warrant in the same year, both can appear in its budget. Check the filing before calling it spending.</li></ul></section>`}
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>${p.waiver ? "" : "We compared 2025–26 property tax, taxable value, total budget and debt with the filing. Claude, an AI model, and software did the reading; no person has checked it. Any corrections are listed below. "}${p.history.length > 1 ? `Figures from ${p.waiver ? "past" : "earlier"} years come from the state auditor's data, and most have not been checked.` : p.waiver ? "The state's data has no budget figures for this district in any year." : ""}</p>
        <p>We haven't pulled income or spending details for SIDs. <a href="${esc(p.pdf)}">Open the filing</a> to see ${p.waiver ? "the waiver" : "them"}.</p></section>`;
  }
  // ---------- fire districts ----------
  // Each county's share of a district that taxes property in several
  function countyShares(p) {
    const rows = p.counties.map((c) => `<tr><th scope="row">${link(c)}<span class="meter" style="width:${(c.share / p.counties[0].share * 100).toFixed(1)}%" aria-hidden="true"></span></th><td class="n">${both(c.value)}</td><td class="n">${share(c.share)}</td></tr>`).join("");
    return `<p>It taxes property in ${p.counties.length} counties, though it may cover only part of each. Each county's share of the taxable value shows about how much of the tax it pays.</p>
        ${table(th("County") + th("Taxable value<br>in this district", "n") + th("Share", "n"), rows, "money")}`;
  }
  function fireDistrict(p) {
    const n = p.counties.length, d = p.debt;
    return `<section aria-labelledby="do-h"><h2 id="do-h">What it does</h2>
        <p>Rural and suburban fire districts provide ${law("35-508", "fire protection and rescue")}. They can buy trucks and equipment, and run a volunteer or paid department. They can also ${law("35-514.02", "run an ambulance service or contract with a city")} or another fire district. ${law("35-517", "State law")} says all land outside cities and villages must be in a fire district. Some districts include a city or village too.</p></section>
      <section aria-labelledby="in-h"><h2 id="in-h">Where its property tax comes from</h2>
        ${n === 1 ? `<p>It taxes property only in ${link(p.counties[0])}. It may not cover all of the county.</p>` : countyShares(p)}
        <p class="note">From the Nebraska Department of Revenue's 2025 list of taxing subdivisions.${p.also ? ` That list calls this district “${esc(p.also.replace(/ fire$/, ""))}.”` : ""} To find out which fire district an address is in, check its property tax statement or ask the county assessor.</p></section>
      <section aria-labelledby="read-h"><h2 id="read-h">Before you use these numbers</h2>
        <ul class="sources"><li><strong>Debt here means bonds.</strong> The form doesn't ask how much a district owes on bank loans, such as for a truck.</li>
        ${d.partialInterest ? `<li><strong>The interest may be incomplete.</strong> The form lists ${d.interest ? `${full(d.interest)} in interest on ${full(d.principal)} owed` : `no interest on the ${full(d.principal)} owed`}. That can be right for bonds that are nearly paid off, but it may not be all the interest still to come.</li>` : ""}
        <li><strong>The budget can include savings.</strong> A district can budget money it has set aside for a truck or building, even if it doesn't spend it this year. The filing shows what it spent in the past two years.</li></ul></section>
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>We compared 2025–26 property tax, ${p.valueBlank ? "" : "taxable value, "}total budget, resources and debt with the filing. Claude, an AI model, and software did the reading; no person has checked it. ${p.corrections.some((c) => c.year === "2025-2026") ? "We corrected what didn't match, as listed below. " : ""}${p.agrees ? "Property tax and taxable value also closely agree with Department of Revenue records. " : "Property tax or taxable value differs from Department of Revenue records, as noted above. "}Figures from earlier years come from the state auditor's data, and most have not been checked.</p>
        <p>We haven't pulled income or spending details for fire districts. <a href="${esc(p.pdf)}">Open the filing</a> to see them.</p></section>`;
  }
  // ---------- townships, airports and agricultural societies ----------
  function local(p) {
    const l = localOf(p), d = p.debt, now = p.history[p.history.length - 1];
    const agrees = { agrees: `Property tax and taxable value also closely agree with Department of Revenue records.`,
      levied_through_city: `Taxable value closely agrees with the city's in Department of Revenue records. That department counts this ${l.short}'s property tax with the city's, so we couldn't compare the tax.`,
      tax_differs: "Taxable value closely agrees with Department of Revenue records. Property tax differs, as noted above.",
      valuation_differs: "Property tax and taxable value differ from Department of Revenue records, as noted above.",
      auditor_missing_valuation: "Property tax also closely agrees with Department of Revenue records. The form leaves taxable value blank.",
      auditor_only_with_tax: "The Department of Revenue doesn't list this district, so we couldn't compare it with their records.",
      auditor_only_no_tax: "The Department of Revenue doesn't list it, because it collects no property tax this year." }[p.levied ? "tax_differs" : p.revenue];
    const years = !p.history.some((h) => h.slice(1).some((v) => v != null)) ? `The state's data has no budget figures for this ${l.short} in any year.` : p.history.length > 1 ? `Figures from ${p.waiver ? "past" : "earlier"} years come from the state auditor's data, and most have not been checked.` : "";
    return `<section aria-labelledby="do-h"><h2 id="do-h">What it does</h2>${l.does(p)}</section>
      ${now[1] ? `<section aria-labelledby="in-h"><h2 id="in-h">Where its property tax comes from</h2>${l.taxes(p)}</section>` : ""}
      ${p.waiver ? "" : `<section aria-labelledby="read-h"><h2 id="read-h">Before you use these numbers</h2>
        <ul class="sources">${d ? `<li><strong>Debt here means bonds.</strong> The form doesn't ask how much is owed on other loans${p.kind === "township" ? ", such as for a road grader" : ""}.</li>` : `<li><strong>We can't show debt.</strong> The state's budget form for health departments doesn't ask what they owe.</li>`}
        ${d && d.partialInterest ? `<li><strong>The interest may be incomplete.</strong> The form lists ${d.interest ? `${full(d.interest)} in interest on ${full(d.principal)} owed` : `no interest on the ${full(d.principal)} owed`}. That can be right for some debt, but it may not be all the interest still to come.</li>` : ""}
        ${typeof l.budget === "function" ? l.budget(p) : l.budget}</ul></section>`}
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>${p.waiver ? "" : `We compared 2025–26 ${d ? `property tax, ${now[2] && !p.valueBlank ? "taxable value, " : ""}total budget, resources and debt` : "total budget and resources"} with the filing. Claude, an AI model, and software did the reading; no person has checked it. ${p.corrections.some((c) => c.year === "2025-2026") ? "We corrected what didn't match, as listed below. " : ""}${agrees} `}${years}${p.corrections.some((c) => c.year !== "2025-2026") ? " We corrected the ones listed below." : ""}</p>
        ${l.more ? l.more(p) : ""}<p>We haven't pulled income or spending details for ${l.plural}. <a href="${esc(p.pdf)}">Open the filing</a> to see ${p.waiver ? "the waiver" : "them"}.</p></section>`;
  }
  const LOCAL = {
    township: { name: "Township", short: "township", plural: "townships",
      does: () => `<p>Townships mostly look after rural roads. The ${law("39-1520", "township board oversees road and culvert work")}. At a yearly town meeting, voters can ${law("23-224", "direct the township to raise property tax")} for roads and some other purposes, if the county board approves.</p>
        <p>Most Nebraska counties don't have townships. ${law("23-201", "Voters in each county")} decide. In 2025–26, 330 townships in 21 counties filed budgets.</p>`,
      taxes: (p) => `<p>It taxes property in the township, which can include cities and villages. If it does, the township doesn't keep all of the money: ${law("39-1522", "half of what the tax collects inside a city or village")} goes to that city or village for its streets. So the rate owners pay can be higher than the one shown here. Taxes for a township library or cemetery are not split.</p>`,
      budget: `<li><strong>The budget can include savings.</strong> A township can budget money it has set aside for equipment or roads, even if it doesn't spend it this year. The filing shows what it spent in the past two years.</li>` },
    airport: { name: "Airport authority", short: "airport authority", plural: "airport authorities",
      does: (p) => (p.area === "county" ? `<p>An airport authority runs a public airport and has its own board and budget. This one's property tax falls on the whole county.</p>` : `<p>An airport authority runs a public airport and has its own board and budget. ${law("3-502", "Any city can create one")}. It can ${law("3-504", "charge rents and fees, sell bonds and ask for property tax")}.</p>`),
      taxes: (p) => (p.area === "county" ? `<p>The taxable value on its form is the same as ${link({ slug: p.countySlug, name: p.county })}'s, so its tax falls on property across the county.</p>`
        : `<p>Its tax falls on property inside ${link({ slug: p.citySlug, name: p.city })}, not all of ${esc(p.county)}. The taxable value on its form closely matches the city's.</p>`),
      budget: `<li><strong>One project can swing the budget.</strong> An airport can budget a whole construction project, and the grants it hopes will pay for it, in one year. The filing shows what it spent in the past two years.</li>` },
    fair: { name: "County agricultural society", short: "agricultural society", plural: "agricultural societies",
      does: (p) => `<p>County agricultural societies run county fairs. State law says they must ${law("2-251", "award prizes each year and work to improve agriculture, industry, homes and communities")}. Property tax can pay for ${law("2-258", "prizes, supplies, labor, fairground improvements and other costs of the fair")}.</p>`,
      taxes: (p) => `<p>Its tax falls on ${law("2-257", "all taxable property in the county")}, inside and outside cities and villages. The county board levies it.</p>`,
      budget: `<li><strong>Property tax is only part of the money.</strong> Fairs can also bring in ticket sales, rent and donations. The filing shows income and what the society spent in the past two years.</li>` },
    cemetery: { name: "Cemetery district", short: "cemetery district", plural: "cemetery districts",
      does: () => `<p>Cemetery districts ${law("12-909", "equip and maintain cemeteries")}. An ${law("12-913", "elected board of trustees")} runs each one, and its officers serve without pay. Many cemeteries aren't run by a district like this. Some belong to a city, township, church or private group.</p>`,
      taxes: (p) => `${p.counties.length === 1 ? `<p>It taxes property only in ${link(p.counties[0])}. It may not cover all of the county.</p>` : countyShares(p)}
        <p>State law sets a tax rate limit of ${law("12-914", "1.7 cents per $100 of taxable value")} for cemetery upkeep, and ${law("12-923", "another 1.7 cents")} to buy cemetery land. The ${law("77-3443", "county board")} or ${law("77-3444", "voters")} can allow more.</p>
        <p class="note">Counties come from the Nebraska Department of Revenue's 2025 list of taxing subdivisions. To find out whether an address is in this district, check its property tax statement or ask the county assessor.</p>`,
      budget: (p) => { const now = p.history[p.history.length - 1]; return now[4] - now[5] > 1 ? `<li><strong>The budget isn't all the money it has.</strong> The form lists ${full(now[4])} available for the year, including savings and expected income. The district plans to spend up to ${full(now[5])} of it.</li>` : ""; } },
  };
  // ---------- hospital, public health and other special districts ----------
  const names = (list) => (list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}` : list[0]);
  const assess = "Ask the county assessor whether an address is in this district, or check its property tax statement.";
  const taxedHere = (p) => (!p.counties.length ? `<p>${assess}</p>` : `${p.counties.length === 1 ? `<p>It taxes property only in ${link(p.counties[0])}. It may not cover all of the county.</p>` : countyShares(p)}
        <p class="note">Counties come from the Nebraska Department of Revenue's 2025 list of taxing subdivisions. ${assess}</p>`);
  const wholeCounty = (p) => `<p>Its tax falls on all taxable property in ${link({ slug: p.countySlug, name: p.county })}, inside and outside cities and villages. The taxable value on its form closely matches the county's.</p>`;
  const savings = (p) => { const now = p.history[p.history.length - 1]; return now[4] - now[5] > 1 ? `<li><strong>The budget isn't all the money it has.</strong> The form lists ${full(now[4])} available for the year, including savings and expected income. The plan is to spend up to ${full(now[5])} of it.</li>` : ""; };
  const more = `The ${law("77-3443", "county board")} or ${law("77-3444", "voters")} can allow more.`;
  const jpa = (text) => `This is a ${law("13-2504", "joint public agency")}, created by agreement between governments. ${text}`;
  const jpaTax = `<p>${law("13-2507", "State law")} lets a joint public agency collect property tax only if the agreement that created it says so.</p>`;
  const SPECIAL = {
    hospital: { name: "Hospital district", short: "hospital district", plural: "hospital districts",
      does: () => `<p>Hospital districts are ${law("23-3529", "local governments created to support public health")}. They can ${law("23-3554", "sell bonds to buy, build and equip hospitals and nursing homes")}. An ${law("23-3534", "elected board")} runs each one.</p>`,
      taxes: (p) => `${taxedHere(p)}<p>State law sets a tax rate limit of ${law("23-3552", "3.5 cents per $100 of taxable value")}, plus another 3.5 cents if voters approve it. Taxes to repay bonds ${law("23-3554", "are separate")}. ${more}</p>`,
      budget: (p) => { const now = p.history[p.history.length - 1], part = now[1] / now[4]; return part < 0.05 ? `<li><strong>Property tax is a small part of the money.</strong> It is about ${(part * 100).toFixed(1)}% of what the form says is available for the year. Not counting savings, most of the money is on the form's “other local receipts” line, which has no breakdown. Ask how much comes from patients and insurers.</li>` : savings(p); } },
    health: { name: "Public health department", short: "health department", plural: "public health departments",
      does: (p) => `<p>Local public health departments ${law("71-1628.04", "track and investigate health problems, teach people about health, and enforce public health rules")}. They aren't hospitals. ${law("71-1628", "County boards")} set them up, and one department can cover several counties.</p>
        <p>This one serves ${names(p.serves.map((c) => link({ slug: c.slug, name: c.name })))}. (<a href="${esc(p.servesSource)}">2026 report to the Legislature</a>, table 1)</p>
        <p>The state's budget form for health departments has lines for federal, state and local money, but not for property tax.</p>`,
      taxes: () => "", budget: savings },
    history: { name: "County historical society", short: "historical society", plural: "historical societies",
      does: () => `<p>This is a nonprofit, not a government. But ${law("23-355.01", "state law lets a county collect property tax for its historical society")}, to pay for exhibits, equipment and buildings. So it files a public budget with the state.</p>`,
      taxes: (p) => `${wholeCounty(p)}<p>State law sets a tax rate limit of ${law("23-355.01", "0.3 cents per $100 of taxable value")}. ${more}</p>`, budget: savings },
    cra: { name: "Community redevelopment authority", short: "authority", plural: "community redevelopment authorities",
      does: (p) => `<p>Cities and villages can ${law("18-2102.01", "create a redevelopment authority")} to help rebuild run-down areas. This one works in ${link({ slug: p.citySlug, name: p.city })}. It can ${law("18-2107", "buy and clear property, borrow money and pay for improvements")}.</p>
        <p>One of its tools is tax increment financing, or TIF. In a project area, ${law("18-2147", "the property tax collected on new value goes to pay for the project")} for a set number of years, instead of to schools and other governments. TIF money isn't part of the property tax shown here.</p>`,
      taxes: (p) => { const r = MEASURES.rate.get(p.history[p.history.length - 1], p); return `<p>Its tax falls on property inside ${link({ slug: p.citySlug, name: p.city })}, not all of ${esc(p.county)}. The taxable value on its form closely matches the city's.</p>
        <p>State law sets a tax rate limit of ${law("18-2107", "2.6 cents per $100 of taxable value")}.${r > 0.02599 ? " <strong>The authority's 2025–26 request is at that limit,</strong> by our calculation." : ""}</p>`; }, budget: savings },
    road: { name: "Road improvement district", short: "road district", plural: "road improvement districts",
      does: () => `<p>Landowners outside cities and villages can ${law("39-1601", "ask for a vote to create a road improvement district")}. Property owners in it then pay an extra tax for their roads.</p>`,
      taxes: (p) => `${taxedHere(p)}<p>State law sets a tax rate limit of ${law("39-1621", "3.5 cents per $100 of taxable value")} for upkeep and operating costs. ${more}</p>`, budget: savings },
    drainage: { name: "Drainage district", short: "drainage district", plural: "drainage districts",
      does: (p) => `<p>Drainage districts ${law("31-401", "build and maintain ditches, dikes and levees")} to drain wet land or keep water off it.</p>
        <p>These districts can also divide costs among landowners by ${law("31-411", "how much each piece of land benefits")}. That is a special assessment, not a property tax${p.slug === "bell-creek-drainage-district" ? ", though this district's forms list it as one" : ", so it isn't in the property tax shown here"}.</p>`,
      taxes: taxedHere, budget: savings },
    reclamation: { name: "Reclamation district", short: "reclamation district", plural: "reclamation districts",
      does: (p) => `<p>Reclamation districts ${law("46-515", "conserve and develop water")} for irrigation, homes, businesses and power. ${p.slug === "twin-loups-reclamation-district" ? `This one was formed to run a <a href="https://www.usbr.gov/projects/index.php?id=367">federal irrigation project</a> that includes Calamus and Davis Creek reservoirs.` : `This one has agreements with the Farwell and Sargent irrigation districts. (<a href="${esc(p.pdf)}#page=9">Filing page 9</a>)`}</p>`,
      taxes: (p) => `${taxedHere(p)}<p>State law sets a tax rate limit of ${law("46-543", "3.5 cents per $100 of taxable value")} before a district's project delivers water, and 7 cents after.</p>`, budget: savings },
    safety: { name: "Railroad transportation safety district", short: "safety district", plural: "railroad transportation safety districts",
      does: (p) => `<p>${law("74-1302", "Railroad transportation safety districts")} work to make railroad crossings safer, by building bridges over the tracks or moving the tracks, for example.${p.history[p.history.length - 1][1] ? "" : ` This one covers ${esc(p.county)} and can ask for property tax, but didn't this year.`}</p>`,
      taxes: (p) => `${wholeCounty(p)}<p>${law("74-1306", "State law")} caps the rate at 2.6 cents per $100 of taxable value.</p>`, budget: savings },
    hall: { name: "Community building district", short: "district", plural: "community building districts",
      does: (p) => `<p>Its name says it pays for a community building or hall in ${esc(p.name.split(" ")[0])}. The filing doesn't say more about what it does, and we haven't found a state law that describes this kind of district. Ask the district.</p>`,
      taxes: taxedHere, budget: savings },
    sanitary: { name: "Sanitary drainage district", short: "sanitary district", plural: "sanitary drainage districts",
      does: () => `<p>${law("31-501", "Sanitary drainage districts")} protect towns near streams that flood or drain poorly. They can ${law("31-507", "build and maintain channels to carry away drainage and sewage")}. This is not a sanitary and improvement district, or SID.</p>`,
      taxes: (p) => `${taxedHere(p)}<p>State law sets a tax rate limit of ${law("31-513", "3.5 cents per $100 of taxable value")}. ${more}</p>`, budget: savings },
    jparec: { name: "Joint public agency", short: "agency", plural: "joint public agencies",
      does: (p) => `<p>${jpa(`Cedar Bluffs Public School and the village of Cedar Bluffs formed this one (<a href="${esc(p.pdf)}#page=8">filing page 8</a>). Its name says it is for recreational facilities.`)}</p>`,
      taxes: (p) => `${taxedHere(p)}${jpaTax}`, budget: savings },
    jpafair: { name: "Joint public agency", short: "agency", plural: "joint public agencies",
      does: () => `<p>${jpa("It pays for the Lancaster County fairgrounds, now called the Sandhills Global Event Center. Nearly all of its 2025–26 budget is bond payments: $689,000 of $702,510.")}</p>`,
      taxes: (p) => `${wholeCounty(p)}${jpaTax}`, budget: savings },
    jpacareer: { name: "Joint public agency", short: "agency", plural: "joint public agencies",
      does: () => `<p>${jpa(`Pathways 2 Tomorrow is a group of school districts that offers <a href="https://northeast.edu/News/Article.aspx?ID=2486">career and technical education in West Point</a>, with colleges and other partners.`)}</p>`,
      taxes: (p) => `${taxedHere(p)}${jpaTax}`, budget: savings },
  };
  const localOf = (p) => (p.kind === "special" ? SPECIAL[p.type] : LOCAL[p.kind]);
  // ---------- five Omaha and Lincoln agencies ----------
  const twoRates = (p) => [p.twoRates.county, p.twoRates.city].map((x) => (x.tax / x.value) * 100);
  const AGENCY = {
    transit: { name: "Transit authority, known as Metro", short: "transit authority",
      text: (p) => { const then = p.history.find((h) => h[0] === "2021-2022"), now = p.history[p.history.length - 1]; return `<p>Metro runs Omaha's public buses, including the ORBT rapid transit line. Its property tax falls on property inside Omaha, not all of Douglas County: the taxable value on its form is the same as the city's.</p>
        <p><strong>Its tax rate is at the legal limit.</strong> Metro requested ${words(now[1])} in the budget listed as 2025–26, up from ${words(then[1])} in the one listed as 2021–22. By our calculation, the rate went from ${rate(MEASURES.rate.get(then, p))} to ${rate(MEASURES.rate.get(now, p))} per $100 of taxable value. ${law("18-822", "State law")} caps it at 10 cents.</p>`; } },
    building: { name: "Public building commission", short: "commission",
      text: (p) => { const city = p.county === "Douglas County" ? "Omaha" : "Lincoln"; return `<p>${law("13-1303", "Public building commissions")} build and run buildings that a city and county use together. This one serves ${city} and ${esc(p.county)}. Two of its five members are county board members and two are city council members. Those four choose the fifth.</p>
        <p>Its property tax falls on all taxable property in ${esc(p.county)}, inside and outside ${city}. ${law("13-1304", "State law")} caps the rate at 1.7 cents per $100 of taxable value.${MEASURES.rate.get(p.history[p.history.length - 1], p) > 0.016999 ? ` <strong>The commission's 2025–26 request is at that limit,</strong> by our calculation.` : ""}</p>`; } },
    railroad: { name: "Railroad transportation safety district", short: "safety district",
      text: () => `<p>${law("74-1302", "Railroad transportation safety districts")} work to make railroad crossings safer, by building bridges over the tracks or moving the tracks, for example. This one taxes all taxable property in Lancaster County. ${law("74-1306", "State law")} caps the rate at 2.6 cents per $100 of taxable value.</p>
        <p><strong>Its budget is far more than it has been spending.</strong> The 2025–26 budget has $55.2 million for construction, but the form lists total spending of $630,565 in 2023–24 and $694,334 in 2024–25. The district started 2025–26 with $46.1 million on hand. Minutes in the filing discuss a project at 33rd Street and Cornhusker Highway in Lincoln. Ask the district how much of the money is for that, and when it will be spent.</p>` },
    jail: { name: "Joint public agency", short: "agency",
      text: (p) => { const [a, b] = twoRates(p); return `<p>This is a ${law("13-2504", "joint public agency")}, created by agreement between governments, that pays off the bonds for the Lancaster County jail. Its whole 2025–26 budget is bond payments.</p>
        <p><strong>It has two tax rates.</strong> ${full(p.twoRates.county.tax)} of its property tax comes from the whole county, at $${a.toFixed(6)} per $100 of taxable value. Another ${full(p.twoRates.city.tax)} comes from property in Lincoln only, at $${b.toFixed(6)}. Lincoln owners pay both, about $${(a + b).toFixed(4)} in all. (<a href="${esc(p.pdf)}#page=${p.twoRates.page}">Filing page ${p.twoRates.page}</a>)</p>
        <p>We don't show past tax rates, because one rate would be wrong for owners in Lincoln, who pay both. For past taxable value, we use the whole county's. The state had counted Lincoln twice in eight years and recorded $0 in another, so we corrected those from county certificates in the filings. The 2009–10 figure in the download still appears to count Lincoln twice, and that filing isn't online.</p>`; } },
  };
  function agency(p) {
    return `<section aria-labelledby="do-h"><h2 id="do-h">What it does</h2>${AGENCY[p.type].text(p)}</section>
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>We compared 2025–26 property tax, taxable value, total budget, resources and debt with the filing. Claude, an AI model, did the reading; no person has checked it. ${p.corrections.some((c) => c.year === "2025-2026") ? "We corrected what didn't match, as listed below. " : "They all match. "}Property tax and taxable value also closely agree with Nebraska Department of Revenue records. Figures from earlier years come from the state auditor's data, and most have not been checked.${p.corrections.some((c) => c.year !== "2025-2026") ? " We corrected the ones listed below." : ""}</p>
        <p>We haven't pulled full income or spending details for this agency. <a href="${esc(p.pdf)}">Open the filing</a> to see them.</p></section>`;
  }
  const share = (v) => (v > 0 && v < 0.001 ? "Under 0.1%" : `${(v * 100).toFixed(1)}%`);

  function warnings(p) {
    const list = p.notes.slice();
    if (p.students && p.students.total < 150) list.push(`With ${p.students.total} students, a small change can swing the per-student figures. Compare with care.`);
    if (p.kind !== "school" && p.kind !== "sid" && p.kind !== "agency" && p.kind !== "fire" && !localOf(p) && p.population < 500 && !p.waiver) list.push(`With ${p.population} residents, one project can swing the per-resident figures. Compare with care.`);
    return list.length ? `<div class="warn">${list.map((n) => `<p>${esc(n)}</p>`).join("")}</div>` : "";
  }

  // City forms set aside about 1% of the tax request for the county treasurer
  function commission(p) {
    const asked = p.history[p.history.length - 1][1], line = p.income.find((i) => i.label === "Property tax");
    const share = asked && line && line.v[2] ? 1 - line.v[2] / asked : 0;
    return p.kind === "city" && share > 0.001 && share < 0.021;
  }

  // Share of an earlier budget that was used, transfers included on both sides
  function usedShare(p) {
    const h = p.history.find((r) => r[0] === p.years[0].y);
    if (!h || !h[5] || p.spending[0] == null) return "";
    const share = ((p.spending[0] + ((p.transfers || [])[0] || 0)) / h[5]) * 100;
    if (share > 100.5) return ` In ${fy(h[0])} the filing shows more spent than the state's budget figure for that year. Check for an amended budget before reporting that.`;
    return ` In ${fy(h[0])} it used ${share.toFixed(0)}% of its budget, counting transfers.`;
  }

  function comparison(p) {
    if (!p.compare.length) return "";
    const body = p.compare.map((c) => `<tr><th scope="row">${esc(c.label)}${c.operating ? ", day-to-day" : ""}</th><td class="n">${full(c.here)}</td><td class="n">${full(c.median)}</td><td class="n mid">${c.n} of 10</td></tr>`).join("");
    return `<section aria-labelledby="cmp-h"><h2 id="cmp-h">How it compares</h2>
      <p>Budgeted dollars per resident, next to the middle figure for the 10 ${p.kind === "county" ? "counties" : "cities and villages"} closest in population. A gap is a question to ask, not a finding: places put different costs on the same line, and some contract for services.</p>
      ${table(th("Per resident, 2025–26") + th(esc(p.name), "n") + th("Similar places,<br>middle figure", "n") + th("Places<br>that list it", "n mid"), body)}
      <p class="note">Similar places: ${p.peers.map((q) => `${link(q)} (${count(q.population)})`).join(", ")}.</p></section>`;
  }

  function schoolComparison(p) {
    if (!p.students || !p.compare.length) return "";
    const body = p.compare.map((c) => `<tr><th scope="row">${esc(c.label)}, ${fy(c.year)}</th><td class="n">${full(c.here)}</td><td class="n">${full(c.median)}</td><td class="n mid">${c.n} of 10</td></tr>`).join("");
    return `<section aria-labelledby="cmp-h"><h2 id="cmp-h">How it compares</h2>
      <p>Dollars per student, next to the middle figure for the 10 districts closest in enrollment. A gap is a question to ask, not a finding. Rural districts often have a lot of farmland to tax and few students. Every district gets some state aid, but in 2025–26 only about 50 get the extra aid meant for districts whose needs are greater than their local resources.</p>
      ${table(th("Per student") + th(esc(p.name), "n") + th("Similar districts,<br>middle figure", "n") + th("Districts<br>counted", "n mid"), body)}
      ${p.compare.some((c) => /debt/.test(c.label)) ? `<p class="note">Districts with no bond debt are left out of the middle figure for debt.</p>` : ""}
      <p class="note">These are our calculations, using each year's fall enrollment, including preschool. They won't match the state's official <a href="https://www.education.ne.gov/fos/annual-financial-report-school-district/statewide-information/per-pupil-costs/">per-pupil cost</a>, which leaves out some spending, such as preschool, and counts students differently. Some students attend a district they don't live in, so property tax per student isn't tax per local child.</p>
      <p class="note">Similar districts: ${p.peers.map((q) => `${link(q)} (${count(q.students)})`).join(", ")}.</p></section>`;
  }

  function taxFunds(p) {
    if (!p.taxFunds || p.taxFunds.length < 2) return "";
    return `<h3>Which funds the property tax goes to</h3>${table(th("Fund, as named on the form") + th("2025–26", "n"), p.taxFunds.map((f) => `<tr><th scope="row">${esc(f.label)}</th><td class="n">${full(f.v)}</td></tr>`).join(""))}`;
  }
  function offices(p) {
    if (p.kind !== "county") return "";
    const part = (rows, title, caption) => (rows.length ? `<details><summary>${title}</summary>${money(p, rows, { caption, first: "Name" })}</details>` : "");
    const got = part(p.departments, "Every general-fund department", "General fund only, including any transfers to other funds. A sheriff or road department may also be paid from other funds.") +
      part(p.funds, "Every fund", "Includes transfers between funds, so these add to more than the total above.");
    return `<h3>Offices and funds</h3>${got ? `${got}<p class="note">A year is shown only if its figures add up to the county's own total. A dash means that year didn't, or nothing was listed.</p>`
      : `<p class="note">We could not read this county's department pages reliably, or they did not add up. <a href="${esc(p.pdf)}">Open the filing</a> to see its offices.</p>`}`;
  }
  function utilities(p) {
    if (!p.utilities.length) return "";
    const keys = ["beginning_balance", "receipts", "spending", "reserve"];
    return `<h3>Utilities with their own budget</h3>${table(th("2025–26 budget") + ["Start of year", "Money in", "Money out", "Left over"].map((l) => th(l, "n")).join(""),
      p.utilities.map((u) => `<tr><th scope="row">${esc(u.label)}</th>${keys.map((k) => `<td class="n">${both(u[k])}</td>`).join("")}</tr>`).join(""))}`;
  }
  function historyTable(p) {
    if (p.serves) return `<details><summary>Every year in a table</summary>${table(th("Budget year") + th("Total budget,<br>with transfers", "n") + th("Resources<br>available", "n"), p.history.slice().reverse().map((h) => `<tr><th scope="row">${fy(h[0])}</th><td class="n">${full(h[5])}</td><td class="n">${full(h[4])}</td></tr>`).join(""))}</details>`;
    const hide = (cells) => (p.twoRates ? "" : cells);
    const head = th("Budget year") + ["Property tax", ...(p.twoRates ? [] : ["Taxable value", "Rate per $100"]), "Total budget,<br>with transfers", p.kind === "sid" ? "Bonds and<br>warrants owed" : "Bond debt,<br>with interest"].concat(p.students ? ["Students"] : []).map((l) => th(l, "n")).join("");
    const body = p.history.slice().reverse().map((h) => `<tr><th scope="row">${fy(h[0])}</th><td class="n">${full(h[1])}</td>${hide(`<td class="n">${full(h[2])}</td><td class="n">${rate(MEASURES.rate.get(h, p))}</td>`)}<td class="n">${full(h[5])}</td><td class="n">${full(h[3])}</td>${p.students ? `<td class="n">${h[6] == null ? "–" : count(h[6])}</td>` : ""}</tr>`).join("");
    return `<details><summary>Every year in a table</summary>${table(head, body)}${p.badValue ? `<p class="note">The ${yearList(p.badValue)} taxable value ${p.kind === "cemetery" ? "looks wrong on the form, as noted above" : p.kind === "special" ? "looks wrong in the state's data" : "looks wrong in the state's data. It may be missing a digit"}, so we didn't calculate a rate.</p>` : ""}</details>`;
  }
  function sources(p) {
    const said = (v) => (v === "" ? "nothing" : full(Number(v)));
    const fixes = p.corrections.map((c) => `<li>${fy(c.year)} ${esc(c.field.toLowerCase())}: we use ${said(c.to)}; the state's data has ${said(c.from)}. ${esc(c.why)}.${c.page ? ` (Filing page${/-/.test(c.page) ? "s" : ""} ${esc(c.page.replace("-", "–"))})` : ""}</li>`).join("");
    const flags = p.flags.map((f) => `<li>${fy(f.year)}: ${esc(f.field.toLowerCase())} ${esc(f.why)}.</li>`).join("");
    return `<section aria-labelledby="src-h"><h2 id="src-h">Check it yourself</h2>
      <ul class="sources"><li><a href="${esc(p.pdf)}">The 2025–26 filing (PDF)</a>, from the state auditor</li>
      ${p.entered ? `<li>Claude, an AI model, ${p.kind === "school" ? "entered" : "typed"} ${p.entered === 1 ? "one figure" : `${p.entered} figures`} from this filing${p.kind === "school" ? "" : "'s page images because software couldn't read them"}. Check this place's ${p.kind === "school" && !p.moneyIn ? "" : "income and "}spending against the PDF.</li>` : ""}
      <li><button type="button" class="link" id="dl">Download this place's figures (CSV)</button></li></ul>
      ${fixes ? `<h3>Where we differ from the state's data</h3><ul class="sources">${fixes}</ul>` : ""}
      ${flags ? `<h3>Unusual figures to check</h3><ul class="sources">${flags}</ul>` : ""}</section>`;
  }

  async function neighbors(p, mine) {
    let rows;
    try { rows = await getJSON(`data/counties/${p.countySlug}.json`); }
    catch (e) { if (mine === ticket) $("neighbors").innerHTML = `<p class="note">That list didn't load. Reload the page to try again.</p>`; return; }
    if (mine !== ticket) return;
    const wide = rows.filter((r) => r.slug);
    rows = rows.filter((r) => !r.slug);
    const known = Object.fromEntries(index.map((q) => [`${q.kind}|${q.county}|${flat(q.name)}`, q.slug]));
    const groups = {}, first = ["Counties", "School Districts", "Cities and Villages"];
    rows.forEach((r) => { (groups[r.type] = groups[r.type] || []).push(r); });
    const place = (t) => (first.includes(t) ? first.indexOf(t) : 9);
    $("neighbors").innerHTML = Object.keys(groups).sort((a, b) => place(a) - place(b) || a.localeCompare(b)).map((t) => {
      const kind = { Counties: "county", "Cities and Villages": "city", "School Districts": "school", "Sanitary Improvement Districts": "sid" }[t];
      const body = groups[t].sort((a, b) => (b.tax || 0) - (a.tax || 0) || byName(a, b)).map((r) => {
        const slug = r.page || (kind && known[`${kind}|${p.county}|${flat(r.name)}`]);
        const amount = (v) => (r.status === "no_data" ? "–" : both(v));
        return `<tr><th scope="row">${slug && slug !== p.slug ? link({ slug, name: called(index.find((q) => q.slug === slug)) }) : esc(r.name)}${r.home ? ` (based in ${esc(r.home)})` : r.spans ? ` (${index.find((q) => q.slug === slug)?.type === "health" ? "serves" : "covers parts of"} ${counties(r.spans)})` : ""}</th><td class="n">${amount(r.tax)}</td><td class="n">${amount(r.spending)}</td><td>${r.pdf ? `<a href="${esc(r.pdf)}" aria-label="${esc(r.name)} filing, PDF">PDF</a>` : "–"}</td></tr>`;
      }).join("");
      return `<details${first.includes(t) ? " open" : ""}><summary>${esc(t.replace(/Author$/, "Authorities"))} (${groups[t].length})</summary>${t !== "Fire Districts" && groups[t].some((r) => r.home || r.spans) ? `<p class="note">Dollar amounts are for the whole district, not just this county.</p>` : ""}${t === "Fire Districts" ? `<p class="note">Every fire district that taxes property in ${esc(p.county)}. Dollar amounts are for the whole district, not just this county.</p>` : ""}${table(th("Name") + th("Property tax", "n") + th("Total budget,<br>with transfers", "n") + th("Filing"), body)}</details>`;
    }).join("") + `<h3>Districts that cross county lines</h3>
      <p>Each of these taxes property in at least part of ${esc(p.county)}. <strong>Dollar amounts are for the whole district,</strong> not just this county.</p>
      ${table(th("Name") + th("Property tax,<br>whole district", "n") + th("Total budget,<br>whole district", "n") + th("Share of its taxable<br>value in this county", "n") + th("Filing"),
        wide.map((r) => `<tr><th scope="row">${link(r)}</th><td class="n">${both(r.tax)}</td><td class="n">${both(r.spending)}</td><td class="n">${share(r.share)}</td><td><a href="${esc(r.pdf)}" aria-label="${esc(r.name)} filing, PDF">PDF</a></td></tr>`).join(""))}`;
  }

  // ---------- school spending ----------
  const FUNDS = {
    "Depreciation": "savings for big purchases such as buses",
    "Special building": "land, construction and major building work",
    "Qualified capital purpose": "projects such as removing building hazards and improving access",
    "Cooperative": "programs shared with other districts",
    "Activities": "sports, clubs and other student activities",
  };
  // Where a year is blank on the form for a known reason
  const REASONS = {
    "exeter-milligan-friend-public-schools": "Exeter-Milligan and Friend were separate districts until 2025–26.",
    "lawrence-nelson-public-schools": "It reported with Sandy Creek as one unified district until mid-2024.",
    "sandy-creek-schools": "It reported with Lawrence-Nelson as one unified district until mid-2024.",
  };
  const MONEY_IN = { Local: "Local sources", State: "State of Nebraska", Federal: "Federal government", Other: "Loans, transfers, sales and other" };
  function schoolIncome(p) {
    const m = p.moneyIn, b = p.budgetIn;
    if (!m) return "";
    const part = (s) => { const g = m.groups.find((x) => x.source === s); return g ? Math.round((g.total[1] / m.total[1]) * 100) : 0; };
    const top = Math.max(1, ...m.groups.flatMap((g) => g.lines.map((l) => l.v[1] || 0)));
    const pupils = p.students.incomeYear;
    const cells = (v) => v.map((x) => `<td class="n">${both(x)}</td>`).join("") + `<td class="n">${v[1] == null || !pupils ? "–" : full(v[1] / pupils)}</td>`;
    const body = m.groups.map((g) => `<tr class="group"><th scope="row">${MONEY_IN[g.source]}</th>${cells(g.total)}</tr>` + (g.source === "Other" ? "" : g.lines.map((l) =>
      `<tr><th scope="row">${esc(l.label)}<span class="meter" style="width:${Math.max(0, ((l.v[1] || 0) / top) * 100).toFixed(1)}%" aria-hidden="true"></span></th>${cells(l.v)}</tr>`).join(""))).join("") +
      `<tr class="total"><th scope="row">Total</th>${cells(m.total)}</tr>`;
    const credits = m.groups.some((g) => g.lines.some((l) => /tax credits/.test(l.label) && l.v[1]));
    const merged = p.slug === "exeter-milligan-friend-public-schools";
    const off = Math.abs(b.aid - b.official) > 1000;
    const line = (label, v) => `<tr><th scope="row">${label}</th><td class="n">${full(v)}</td><td class="n">${v == null ? "–" : full(v / p.students.total)}</td></tr>`;
    return `<section aria-labelledby="in-h"><h2 id="in-h">Where the money comes from</h2>
        <p>In ${fy(m.years[1])}, ${part("Local")}% of General Fund income came from local sources, ${part("State")}% from the state and ${part("Federal")}% from the federal government.${part("Other") >= 5 ? ` Another ${part("Other")}% was loans, transfers, sales and other money, which can include cash left by districts that merged or dissolved.` : ""} The General Fund pays for day-to-day costs. Bonds, buildings and school meals have their own funds and aren't in this table.</p>
        ${table(th("Source") + m.years.map((y) => th(`${fy(y)}<br>actual`, "n")).join("") + th(`Per student,<br>${fy(m.years[1])}`, "n"), body, "money", `General Fund only, without starting balances. Bars show ${fy(m.years[1])}.`)}
        ${p.lowCredits ? `<p class="note"><strong>Check the local and state shares.</strong> The district reported ${credits ? "far less in" : "no"} property tax credits from the state for 2024–25, unlike most districts. The credits may be counted in its property tax line instead, which would make the local share look too high.</p>` : credits ? `<p class="note"><strong>Compare property tax with care.</strong> The state pays part of property tax bills through credits, and a 2024 law made those credits much larger. So property tax can fall and state money can rise in 2024–25 without the district asking for less.</p>` : ""}
        ${m.total[0] == null ? `<p class="note">2023–24 is blank. ${REASONS[p.slug]}</p>` : merged ? `<p class="note">${REASONS[p.slug]} We added their figures together.</p>` : ""}
        <p class="note">From the districts' yearly financial reports to the <a href="https://sfos.education.ne.gov/">Nebraska Department of Education</a>, not from the budget filing. The department can revise them.</p>
        <h3>What the 2025–26 budget counts on</h3>
        <p>The budget form names only three General Fund sources.</p>
        ${table(th("Source") + th("2025–26<br>budget", "n") + th("Per student", "n"), line("Property tax", b.tax) + line("State aid (the main school formula)", b.aid) + line("Motor vehicle taxes", b.vehicles))}
        ${off ? Math.abs(b.aid - b.calculated) <= 1 ? `<p class="note">The form uses the ${full(b.aid)} in state aid the state calculated. After adjustments, the official amount to be paid is ${full(b.official)}.</p>` : `<p class="note">The state's official list shows ${full(b.official)} in state aid, not the ${full(b.aid)} on the form. Ask the district why.</p>` : ""}
        ${!b.vehicles ? `<p class="note">The form lists no motor vehicle taxes. The district received ${full(m.groups.flatMap((g) => g.lines).find((l) => l.label === "Motor vehicle taxes").v[1])} in 2024–25.</p>` : ""}
        <p class="note">Don't compare this property tax figure with the actual years above. The budget counts all of it as property tax, including what the state will pay through credits.</p>
        <p class="note">From the filing, <a href="${esc(p.pdf)}#page=${esc(b.page)}">page ${esc(b.page)}</a>.</p></section>`;
  }
  function schoolSpending(p) {
    const said = p.funds.filter((f) => FUNDS[f.label]).map((f) => `<strong>${esc(f.label)}</strong>: ${FUNDS[f.label]}`).join("; ");
    const blank = p.years.filter((y, i) => p.spending[i] == null).map((y) => fy(y.y));
    const share = (i) => (p.special[i] && p.general[i] ? `${((p.special[i] / p.general[i]) * 100).toFixed(1)}%` : null);
    const special = p.special.some((v) => v) ? `<h3>Special education</h3>
        <p>${share(2) ? `Special education is ${share(2)} of the 2025–26 General Fund budget.` : "The filing doesn't give a usable figure for 2025–26."}${share(0) ? ` It was ${share(0)} of General Fund spending in ${fy(p.years[0].y)}.` : ""}</p>
        ${money(p, [{ label: "Special education", v: p.special }, { label: "Everything else in the General Fund", v: p.general.map((g, i) => (p.special[i] == null || g == null ? null : g - p.special[i])) }], { total: p.general, noPeople: true, caption: "General Fund only.", first: "General Fund" })}
        ${p.special.some((v, i) => v == null && p.general[i] != null) ? `<p class="note">A dash means the filing has no usable split for that year.</p>` : ""}` : "";
    const unspent = p.purposes.some((r) => /headroom|reserves|budget auth?ority|budget athority/i.test(r.label));
    const purpose = p.purposes.length ? `<h3>General Fund spending by purpose</h3>
        ${money(p, p.purposes, { total: p.general, noPeople: true, caption: "General Fund only, including transfers to other funds.", first: "Purpose" })}
        ${unspent ? `<p class="note">Lines such as “Headroom,” “Reserves” or “Budget Authority” are room to spend, not a planned use.</p>` : ""}
        ${pages(p, "purposes")}` : p.learningCommunity ? "" : `<p class="note">We found no breakdown by purpose, such as teaching or busing, in this filing. We found one in 28 of the 244 districts' filings. Ask the district for its own.</p>`;
    return `<section aria-labelledby="out-h"><h2 id="out-h">What it spends money on</h2>
        <p>${p.learningCommunity ? "The Learning Community keeps its" : "Schools keep"} money in separate funds. A budget is the most ${p.learningCommunity ? "it" : "a district"} can spend, so it usually runs well above what gets spent.${usedShare(p)}</p>
        ${money(p, p.funds, { total: p.spending, noPeople: true, caption: "Includes transfers between funds, so some dollars count twice.", first: "Fund", aside: [{ label: "Left at the end of the year (for 2025–26, the planned reserve)", v: p.reserve }] })}
        ${said ? `<p class="note">${said}.</p>` : ""}
        ${blank.length ? `<p class="note">The district left ${blank.join(" and ")} blank on its form.${REASONS[p.slug] ? ` ${REASONS[p.slug]}` : ""}</p>` : ""}
        ${pages(p, "funds")}${special}${purpose}</section>`;
  }

  // ---------- download ----------
  function download(p) {
    const out = [["place", "county", "section", "item", "budget_year", "basis", "amount"]];
    const add = (section, item, year, basis, v) => { if (v != null) out.push([p.name, p.county, section, item, year, basis, v]); };
    const lines = (section, rows) => (rows || []).forEach((r) => r.v.forEach((v, i) => add(section, r.label, p.years[i].y, BASIS[p.years[i].col], v)));
    p.history.forEach((h) => ["Property tax requested", p.twoRates ? "Taxable value of the whole county (2009-10 appears to count Lincoln twice)" : "Taxable value", p.kind === "sid" ? "Bonds and warrants owed, with interest listed" : "Bond debt with interest", "Total resources available", "Total budget with transfers"].forEach((l, i) => add("history", l, h[0], "budget", h[i + 1])));
    if (p.students) p.history.forEach((h) => add("history", "Students, including preschool (a count, not dollars)", h[0], "fall enrollment, reported to the state", h[6]));
    (p.counties || []).forEach((c) => add("taxable value by county", c.name, "2025-2026", "Department of Revenue, 2025 tax year", c.value));
    (p.serves || []).forEach((c) => out.push([p.name, c.name, "counties served", c.name, "2025-2026", "health departments' 2026 report to the Legislature", ""]));
    if (!p.waiver && p.kind !== "school" && p.kind !== "district" && p.kind !== "sid" && p.kind !== "agency" && p.kind !== "fire" && !localOf(p)) {
      lines("income", p.income);
      lines("spending by purpose, without transfers", p.purposes);
      lines("spending by type, without transfers", p.kinds);
      lines("totals", [{ label: "Income, without balances or transfers", v: p.incomeTotal }, { label: "Spending, without transfers", v: p.spending }, { label: "Transfers between own funds", v: p.transfers }, { label: "Left at the end of the year", v: p.reserve }]);
      p.utilities.forEach((u) => ["beginning_balance", "receipts", "spending", "reserve"].forEach((k) => add("utilities", `${u.label}: ${k.replace("_", " ")}`, "2025-2026", "budget", u[k])));
      (p.taxFunds || []).forEach((f) => add("property tax by fund", f.label, "2025-2026", "budget", f.v));
      lines("general-fund departments, with transfers", p.departments);
      lines("funds, with transfers", p.funds);
    }
    if (p.kind === "school") {
      if (p.moneyIn) {
        p.moneyIn.groups.forEach((g) => g.lines.forEach((l) => l.v.forEach((v, i) => add(`general fund income, ${g.source.toLowerCase()}`, l.label, p.moneyIn.years[i], "actual, reported to the state", v))));
        [["Property tax", p.budgetIn.tax], ["State aid", p.budgetIn.aid], ["Motor vehicle taxes", p.budgetIn.vehicles]].forEach(([l, v]) => add("general fund income named on the form", l, "2025-2026", "budget", v));
      }
      lines("spending by fund, with transfers", p.funds);
      lines("general fund", [{ label: "Special education", v: p.special }, { label: "Total", v: p.general }]);
      lines("general fund by purpose, with transfers", p.purposes);
      lines("totals", [{ label: "Spending, with transfers", v: p.spending }, { label: "Left at the end of the year", v: p.reserve }]);
    }
    const cell = (v) => (/[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : v);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([out.map((r) => r.map(cell).join(",")).join("\n") + "\n"], { type: "text/csv" }));
    a.download = `${p.slug}-budget.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  // ---------- one place ----------
  function render(p, mine) {
    const el = $("place"), isCounty = p.kind === "county", isSchool = p.kind === "school", isDistrict = p.kind === "district", isSid = p.kind === "sid", isAgency = p.kind === "agency", isFire = p.kind === "fire", spread = p.county === MULTIPLE;
    const people = localOf(p) ? `${localOf(p).name}${p.serves ? ` · Serves ${counties(p.serves.length)}` : p.counties && p.counties.length > 1 ? ` · Taxes property in ${counties(p.counties.length)}` : ""}` : isFire ? `Fire district${p.counties.length > 1 ? ` · Taxes property in ${counties(p.counties.length)}` : ""}` : isAgency ? AGENCY[p.type].name : isSid ? `Sanitary and improvement district${p.nickname ? ` · ${esc(p.nickname)}` : ""}` : isDistrict ? "" : isSchool ? (p.learningCommunity ? "Education agency" : `School district · ${count(p.students.total)} students${p.students.preschool ? `, ${count(p.students.preschool)} of them in preschool` : ""}`) : `${count(p.population)} residents`;
    const detail = localOf(p) ? local(p) : isFire ? fireDistrict(p) : isAgency ? agency(p) : isSid ? sid(p) : isDistrict ? district(p) : isSchool ? `${schoolIncome(p)}${schoolSpending(p)}
      <section aria-labelledby="more-h"><h2 id="more-h">What we know, and don't</h2>
        <p>${p.learningCommunity ? "" : "Property tax and taxable value for 2025–26 were compared with Nebraska Department of Revenue records, and they closely agree. "}${p.learningCommunity ? "We compared its 2025–26 total budget with the filing, and it matches. The form has no place to report debt." : "We also compared the 2025–26 total budget and debt with the filing. Any corrections are listed below."} Earlier years come straight from the state auditor's data, and most have not been checked.</p>
        <p>Spending comes from the filing, and every fund adds up to its total. ${p.moneyIn ? "Income by source comes from the state, and every line adds up to the state's own totals." : "We haven't pulled its income details."} <a href="${esc(p.pdf)}">Open the filing</a> to see more. School budgets run from September through August.</p></section>${schoolComparison(p)}` : p.waiver ? "" : `
      <section aria-labelledby="in-h"><h2 id="in-h">Where the money comes from</h2>
        <p>New money each year. A government also starts the year with savings, and some spending comes from those.</p>
        ${money(p, p.income, { total: p.incomeTotal, caption: "Without starting balances or transfers.", first: "Source" })}
        ${p.income.some((i) => i.label === "Other local income") ? `<p class="note">“Other local income” is one line on the form, with no breakdown. Ask the clerk about a big change.</p>` : ""}
        ${commission(p) ? `<p class="note">The property tax line is a little under the amount requested above. The difference is the county treasurer's commission for collecting it.</p>` : ""}
        ${p.income.some((i) => i.label === "Utilities with their own budget") ? `<p class="note">The form gives one total for utilities with their own budget. It can include transfers to or from other funds, which we can't separate, here or under spending.</p>` : ""}
        ${pages(p, "receipts")}${taxFunds(p)}</section>
      <section aria-labelledby="out-h"><h2 id="out-h">What it spends money on</h2>
        <p>A budget is the most a government can spend, so it usually runs well above what gets spent.${usedShare(p)}</p>
        ${money(p, p.purposes, { total: p.spending, budgetOnly: isCounty, caption: isCounty ? "Without transfers. The county form gives purposes for the budget year only." : "Without transfers.", first: "Purpose" })}
        ${pages(p, "spending")}
        <h3>What kind of spending</h3>
        ${money(p, p.kinds, { total: p.spending, caption: "Without transfers.", first: "Kind", aside: [{ label: "Transfers between its own funds, not counted above", v: p.transfers }, { label: "Left at the end of the year", v: p.reserve }] })}
        ${utilities(p)}${offices(p)}</section>
      ${comparison(p)}`;
    const any = p.history.some((h) => h.slice(1).some((v) => v != null));
    el.innerHTML = `<h1>${esc(p.name)}</h1>
      <p class="where">${isDistrict ? `${DISTRICT[p.type].name}${p.counties.length ? ` · Taxes property in ${counties(p.counties.length)}` : " council · Collects no property tax"}` : isCounty || spread ? people : `${people} · ${link({ slug: p.countySlug, name: p.county })}`}</p>
      ${tiles(p)}${warnings(p)}
      ${any ? `<section aria-labelledby="hist-h"><h2 id="hist-h">Since ${fy(p.history[0][0])}</h2>
        <div class="range" role="group" aria-label="What to chart">${Object.entries(MEASURES).filter(([k]) => (k !== "students" || p.students) && !(p.twoRates && (k === "rate" || k === "value")) && !(p.serves && k !== "spending")).map(([k, m]) => `<button type="button" data-measure="${k}">${m.label}</button>`).join("")}</div>
        <div class="chart" id="chart"></div><p class="note" id="chart-note"></p>${historyTable(p)}</section>` : ""}
      ${detail}
      ${isDistrict || spread ? "" : `<section aria-labelledby="nb-h"><h2 id="nb-h">Governments that budget in ${esc(p.county)}</h2>
        <p>These are the local governments the state lists under ${esc(p.county)} for 2025–26, then the natural resources, community college and educational service districts that tax property here. A tax bill includes only the ones that cover that address. Fire, cemetery, hospital and similar districts are listed in every county where they tax property. Public health departments are listed in every county they serve. School districts are listed only in their home county, even if they reach into others.</p>
        <div id="neighbors"><p class="note">Loading…</p></div></section>`}
      ${sources(p)}`;
    el.hidden = false;
    function choose(key) {
      el.querySelectorAll("[data-measure]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.measure === key)));
      redraw = () => drawChart(p, key);
      redraw();
    }
    el.querySelectorAll("[data-measure]").forEach((b) => b.addEventListener("click", () => choose(b.dataset.measure)));
    if (any) choose(p.history.some((h) => h[1]) ? "tax" : "spending");
    $("dl").addEventListener("click", () => download(p));
    if (!isDistrict && !spread) neighbors(p, mine);
  }

  async function getJSON(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return r.json();
  }
  async function route(focus) {
    const mine = ++ticket, slug = new URLSearchParams(location.search).get("place"), el = $("place");
    closeMatches();
    $("search").value = "";
    redraw = null;
    $("intro").hidden = $("browse").hidden = !!slug;
    if (!slug) { el.hidden = true; el.innerHTML = ""; document.title = home; return; }
    const hit = index.find((p) => p.slug === slug);
    try {
      if (!hit) throw new Error("unknown place");
      const p = await getJSON(`data/places/${slug}.json`);
      if (mine !== ticket) return;
      document.title = `${p.name} budget | ${home}`;
      render(p, mine);
    } catch (e) {
      if (mine !== ticket) return;
      if (hit) console.error(e);
      document.title = home;
      el.hidden = $("browse").hidden = false;
      el.innerHTML = hit ? `<h1>${esc(hit.name)}</h1><p>This budget didn't load. Reload the page to try again.</p>`
        : `<h1>We don't have that place</h1><p>Search above, or pick a county below.</p>`;
    }
    if (focus) { window.scrollTo(0, 0); el.focus({ preventScroll: true }); }
  }
  function go(slug) { history.pushState(null, "", `?place=${slug}`); route(true); }

  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[data-place]");
    if (a && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey) { e.preventDefault(); go(a.dataset.place); }
    else if (!e.target.closest("#finder")) closeMatches();
  });
  window.addEventListener("popstate", () => route(false));
  let width = window.innerWidth;
  window.addEventListener("resize", () => { if (redraw && window.innerWidth !== width) { width = window.innerWidth; redraw(); } });
  $("search").addEventListener("input", showMatches);
  $("search").addEventListener("focus", () => { if ($("search").value) showMatches(); });
  $("finder").addEventListener("submit", (e) => { e.preventDefault(); const hit = find($("search").value)[0]; if (hit) go(hit.slug); });
  $("finder").addEventListener("keydown", (e) => {
    const stops = [$("search"), ...$("matches").querySelectorAll("a")], i = stops.indexOf(document.activeElement);
    if (e.key === "ArrowDown" && stops[i + 1]) { e.preventDefault(); stops[i + 1].focus(); }
    else if (e.key === "ArrowUp" && i > 0) { e.preventDefault(); stops[i - 1].focus(); }
    else if (e.key === "Escape") { $("search").focus(); closeMatches(); }
  });
  $("county").addEventListener("change", () => {
    const rank = (p) => ["county", "city", "school", "agency", "airport", "fair", "special", "district", "township", "fire", "cemetery", "sid"].indexOf(p.kind);
    const all = index.filter((p) => p.county === $("county").value || (p.counties || []).includes($("county").value))
      .sort((a, b) => rank(a) - rank(b) || byName(a, b)), few = ["special", "township", "fire", "cemetery", "sid"];
    const group = (kind, title) => { const some = all.filter((p) => p.kind === kind); return some.length ? `<details><summary>${title} (${some.length})</summary><ul class="plain-list">${some.map((p) => `<li>${link({ slug: p.slug, name: called(p) })}</li>`).join("")}</ul></details>` : ""; };
    $("county-places").innerHTML = all.filter((p) => !few.includes(p.kind)).map((p) => `<li>${link(p)}</li>`).join("");
    $("county-more").innerHTML = group("special", "Hospital, health, history and other districts") + group("township", "Townships") + group("fire", "Fire districts") + group("cemetery", "Cemetery districts") + group("sid", "Sanitary and improvement districts");
  });

  getJSON("data/index.json").then((d) => {
    index = d;
    $("county").insertAdjacentHTML("beforeend", d.filter((p) => p.kind === "county").map((p) => `<option>${esc(p.name)}</option>`).join(""));
    route(false);
  }).catch((e) => {
    console.error(e);
    $("place").hidden = false;
    $("place").innerHTML = "<p>The list of places didn't load. Reload the page to try again.</p>";
  });
})();
