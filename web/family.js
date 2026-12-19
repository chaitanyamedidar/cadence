// Family view: everything here is computed by the server in plain code (app/flags.py, app/report.py).
const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

// Cell colour by meaning, not by the raw yes/no: a medicine "yes" is good, a symptom "yes" is not;
// a measured value has no colour, and "no reading today" is neutral.
function cellClass(item, c) {
  if (c.numbers && c.numbers.length) return "reading";
  if (item.kind === "measurement" && c.status === "no") return "not_asked";
  if (item.kind === "medicine") return { yes: "no", no: "yes" }[c.status] || c.status;
  return c.status;
}

async function load() {
  const res = await fetch(`/api/family/demo?days=${$("days").value}`);
  if (!res.ok) { $("title").textContent = "Could not load the record (" + res.status + ")"; return; }
  const { report: r } = await res.json();
  $("title").textContent = `Family view: ${r.patient_name}`;

  $("synthetic").hidden = r.synthetic_days.length === 0;
  $("synthetic").textContent = `Demo data: ${r.synthetic_days.length} of these days are made-up history, not real conversations.`;

  $("flags").replaceChildren(...(r.flags.length ? r.flags.map((f) => {
    const li = el("li", "flag");
    li.append(el("b", null, `${f.date.slice(5)} · ${f.label}`), el("div", null, f.detail), el("small", null, "Rule: " + f.rule));
    return li;
  }) : [el("li", null, "No flags in this period.")]));

  const checkRows = r.checks.map((c) => {
    const li = el("li", "check");
    li.append(el("b", null, `${c.date.slice(5)} · ${c.label}`), el("div", null, c.text), el("small", null, c.words ? `"${c.words}"` : ""));
    return li;
  });
  if (r.unaudited_days.length) checkRows.push(el("li", null, `Not checked yet: ${r.unaudited_days.map((d) => d.slice(5)).join(", ")}`));
  $("checks").replaceChildren(...(checkRows.length ? checkRows : [el("li", null, "Nothing to double-check.")]));

  const head = el("tr");
  head.append(el("th", null, ""), ...r.period.map((d) => el("th", null, d.slice(5))), el("th", null, "In this period"));
  const rows = r.items.map((it) => {
    const tr = el("tr");
    tr.append(el("th", null, it.label));
    for (const c of it.cells) {
      const td = el("td", "cell " + cellClass(it, c), c.text + (c.check ? " ⚠" : ""));
      if (c.quote) td.title = `"${c.quote}"`;
      tr.append(td);
    }
    tr.append(el("td", "line", it.line));
    return tr;
  });
  $("grid").replaceChildren(head, ...rows);

  $("other").replaceChildren(...(r.other_mentions.length
    ? r.other_mentions.map((m) => el("li", null, `${m.date.slice(5)}: "${m.text}"`))
    : [el("li", null, "Nothing else mentioned.")]));
  plainText = r.text;
  const charts = r.items.map((it) => chartFor(it, r)).filter(Boolean);
  $("readings").hidden = charts.length === 0;
  $("charts").replaceChildren(...charts);
  renderDoc(r);
}

// ---- the report for the doctor: the same facts as above, laid out as one printable page ----
let plainText = "";
const nice = (d) => new Date(d + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
function section(title, ...kids) { const s = el("section"); s.append(el("h3", null, title), ...kids); return s; }
function list(lines) { const ul = el("ul"); ul.append(...lines.map((t) => el("li", null, t))); return ul; }

function renderDoc(r) {
  const first = r.period[0], last = r.period[r.period.length - 1];
  const head = el("header");
  const meta = el("dl");
  for (const [k, v] of [["Patient", r.patient_name], ["Period", `${nice(first)} to ${nice(last)} ${last.slice(0, 4)}`],
    ["Check-ins", `${r.period.length - r.no_record_days.length} of ${r.period.length} days`], ["Prepared", new Date().toLocaleDateString("en-GB", { day: "numeric", month: "short" })]])
    meta.append(el("dt", null, k), el("dd", null, v));
  head.append(el("h2", null, "Daily check-in report"), meta,
    el("p", "note", "Reported by the patient on an automated daily call and recorded as said. This is not a clinical assessment."));

  const flags = section("Alerts set by the doctor's rules", r.flags.length
    ? list(r.flags.map((f) => `${nice(f.date)}: ${f.label}. ${f.detail}`)) : el("p", null, "None in this period."));

  const table = el("table");
  const top = el("tr"); top.append(el("th", null, "Tracked"), ...r.period.map((d) => el("th", null, d.slice(8))), el("th", null, "In this period"));
  table.append(top, ...r.items.map((it) => {
    const tr = el("tr"); tr.append(el("th", null, it.label));
    for (const c of it.cells) tr.append(el("td", "cell " + cellClass(it, c), c.status === "no_record" ? "–" : c.text));
    tr.append(el("td", "line", it.line)); return tr;
  }));
  const quotes = r.items.flatMap((it) => it.cells.filter((c) => c.quote && it.kind === "symptom" && (c.status === "yes" || c.status === "unclear"))
    .map((c) => `${nice(c.date)}, ${it.label}: "${c.quote}"`));

  const parts = [head, flags];
  const docCharts = r.items.map((it) => chartFor(it, r)).filter(Boolean);
  if (docCharts.length) { const box = el("div", "charts"); box.append(...docCharts); parts.push(section("Readings", box)); }
  parts.push(section("Day by day", table));
  if (quotes.length) parts.push(section("In the patient's words", list(quotes)));
  if (r.other_mentions.length) parts.push(section("Also mentioned", list(r.other_mentions.map((m) => `${nice(m.date)}: "${m.text}"`))));
  if (r.no_record_days.length) parts.push(section("No check-in on", el("p", null, r.no_record_days.map(nice).join(", "))));
  if (r.synthetic_days.length) parts.push(el("p", "note demo", `Demo data: ${r.synthetic_days.length} of these days are made-up history, not real conversations.`));
  $("doc").replaceChildren(...parts);
}

$("pdf").onclick = () => window.print();   // the print stylesheet shows only the report; choose "Save as PDF"
if (!navigator.share) $("share").hidden = true;
$("share").onclick = async () => { try { await navigator.share({ title: "Daily check-in report", text: plainText }); } catch { /* closed by the user */ } };

{ // ?days=14 in the address picks the period (the PDF maker uses this)
  const want = new URLSearchParams(location.search).get("days");
  if (want && [...$("days").options].some((o) => o.value === want)) $("days").value = want;
  else if (want && /^\d+$/.test(want) && +want >= 1 && +want <= 31) { $("days").append(new Option(`Last ${want} days`, want)); $("days").value = want; }
}
$("days").onchange = load;
$("telegram").onclick = async () => {
  const b = $("telegram"); b.disabled = true; b.textContent = "Sending…";
  try {
    const res = await fetch(`/api/report/send/demo?days=${$("days").value}`, { method: "POST" });
    const body = await res.json();
    b.textContent = res.ok ? (body.sent_as === "pdf" ? "Sent as PDF" : body.pdf ? "Sent as text (PDF could not be made)" : "Sent as text") : (body.detail || "Could not send");
  } catch { b.textContent = "Could not send"; }
  b.disabled = false;
};
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText(plainText); $("copy").textContent = "Copied"; }
  catch { $("copy").textContent = "Could not copy"; }
};
load();


// ---- charts of the readings (blood pressure, weight, ...). Plain SVG, no library. ----
// One chart per measured item, one y-axis each. Dashed lines are the doctor's limits; a coral ring
// marks a reading that code flagged (from r.flags, not recomputed here). The day grid is the table view.
const SERIES = ["#00b894", "#6a4ce2"];   // checked with a colour-blind-safety validator; names are also written at the line ends
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, attrs = {}, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
const g2 = (n) => String(Math.round(n * 10) / 10);

function chartFor(item, r) {
  if (item.kind !== "measurement") return null;
  const pts = item.cells.map((c, i) => ({ i, date: c.date, nums: c.numbers || [] })).filter((p) => p.nums.length);
  if (!pts.length) return null;
  const count = Math.max(...pts.map((p) => p.nums.length));
  const names = count === 2 ? ["Upper", "Lower"] : [""];
  const limits = item.flag && item.flag.kind === "above" ? item.flag.limits : [];
  const flagged = new Set(r.flags.filter((f) => f.item_id === item.id).map((f) => f.date));

  const W = 460, H = 230, L = 40, R = 58, T = 22, B = 30;
  const all = pts.flatMap((p) => p.nums).concat(limits);
  let lo = Math.min(...all), hi = Math.max(...all);
  const pad = Math.max((hi - lo) * 0.15, hi * 0.01, 0.5); lo -= pad; hi += pad;
  const step = [0.5, 1, 2, 5, 10, 20, 50].find((s) => (hi - lo) / s <= 5) || 100;
  const x = (i) => L + (item.cells.length === 1 ? 0.5 : i / (item.cells.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${item.label}: ${item.line}` });
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
    root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), class: "gridline" }), svg("text", { x: L - 8, y: y(v) + 4, class: "tick", "text-anchor": "end" }, g2(v)));
  }
  item.cells.forEach((c, i) => root.append(svg("text", { x: x(i), y: H - 9, class: "tick", "text-anchor": "middle" }, c.date.slice(8))));
  limits.forEach((lim, k) => root.append(
    svg("line", { x1: L, x2: W - R, y1: y(lim), y2: y(lim), class: "limit" }),
    svg("text", { x: L + 4, y: y(lim) - 5, class: "limitlabel" }, `limit ${g2(lim)}${names[k] ? " (" + names[k].toLowerCase() + ")" : ""}`)));

  for (let k = 0; k < count; k++) {
    const mine = pts.filter((p) => p.nums[k] != null);
    let d = "";
    mine.forEach((p, n) => { d += (n && mine[n - 1].i === p.i - 1 ? "L" : "M") + x(p.i) + " " + y(p.nums[k]); });   // a missing day breaks the line
    root.append(svg("path", { d, fill: "none", stroke: SERIES[k], "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
    mine.forEach((p, n) => {
      const cx = x(p.i), cy = y(p.nums[k]), last = n === mine.length - 1, over = flagged.has(p.date) && (!limits.length || p.nums[k] > limits[k]);
      if (over) root.append(svg("circle", { cx, cy, r: 8, class: "alertring" }));
      root.append(svg("circle", { cx, cy, r: 4, fill: SERIES[k], class: "dot" }));
      if (over || last) root.append(svg("text", { x: cx, y: cy - 12, class: "value", "text-anchor": "middle" }, g2(p.nums[k])));
      const hit = svg("circle", { cx, cy, r: 13, fill: "transparent" });
      hit.append(svg("title", {}, `${nice(p.date)}: ${names[k] ? names[k] + " " : ""}${g2(p.nums[k])}${over ? " (alert)" : ""}`));
      root.append(hit);
    });
    const end = mine[mine.length - 1];
    if (names[k]) root.append(svg("text", { x: x(end.i) + 14, y: y(end.nums[k]) + 4, class: "endlabel" }, names[k]));
  }

  const fig = el("figure", "chart");
  const notes = [];
  if (limits.length) notes.push("Dashed lines are the doctor's limits.");
  if (item.flag && item.flag.kind === "rise") notes.push(`Alert rule: a rise of more than ${item.flag.limits[0]} within ${item.flag.days} days.`);
  if (flagged.size) notes.push("A ringed point triggered an alert.");
  if (pts.length < item.cells.length) notes.push("Gaps are days with no reading.");
  fig.append(el("figcaption", null, item.label), root, el("p", "hint", notes.join(" ")));
  return fig;
}
