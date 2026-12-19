// Setup: the doctor's note becomes a draft, the family edits it, and only "Save" makes it the plan.
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const KINDS = { symptom: "symptom (felt)", measurement: "measurement (a number)", medicine: "medicine taken" };
const ALERTS = { none: "no alert", if_yes: "alert when reported", above: "alert above a number", rise: "alert on a rise within N days", if_no_days: "alert when 'no' for N days" };

let draft = null, sources = {};

function status(kind, text) { const s = $("status"); s.hidden = false; s.className = "state " + kind; s.textContent = text; }

function select(options, value) {
  return el("select", {}, ...Object.entries(options).map(([v, t]) => el("option", { value: v, textContent: t, selected: v === value })));
}

// One editable row. Each field uses an input that fits its type: numbers are number boxes,
// choices are pickers, so a wrong kind of value cannot be typed.
function row(item) {
  const flag = item.flag || { kind: "none", limits: [], days: 1 };
  const num = (value, placeholder, title) => el("input", { type: "number", min: 0, step: "any", value: value ?? "", placeholder, title, className: "num" });
  // text boxes that wrap, so the whole label and question can be read without scrolling
  const label = el("textarea", { value: item.label, rows: 2 });
  const question = el("textarea", { value: item.question || "", rows: 2, className: "wide", placeholder: "How should it be asked?" });
  const kind = select(KINDS, item.kind);
  const alert = select(ALERTS, flag.kind);
  const lim1 = num(flag.limits[0], "number", "The limit, or how much it may rise");
  const lim2 = num(flag.limits[1], "2nd (BP)", "Only for blood pressure: the lower number");
  const days = el("input", { type: "number", min: 1, step: 1, value: flag.days, className: "num", title: "Days in a row" });
  const daysWord = el("span", { textContent: " days" });
  const within = el("span", { textContent: " within " });
  const tr = el("tr", {},
    el("td", {}, label, el("small", { className: "from", textContent: sources[item.id] ? `From: "${sources[item.id]}"` : "" })), el("td", {}, question), el("td", {}, kind), el("td", { className: "rulecell" }, alert, " ", lim1, lim2, within, days, daysWord),
    el("td", {}, el("button", { textContent: "Remove", onclick: () => { tr.remove(); document.querySelector(`[data-q="${item.id}"]`)?.remove(); } })));
  const sync = () => {
    const a = alert.value;
    lim1.hidden = a !== "above" && a !== "rise"; lim2.hidden = a !== "above"; within.hidden = a !== "rise";
    days.hidden = daysWord.hidden = a !== "if_no_days" && a !== "rise";
    tr.classList.toggle("needs", (a === "above" || a === "rise") && !lim1.value);   // an alert that cannot work yet
  };
  alert.onchange = sync; lim1.oninput = sync; sync();
  tr.dataset.id = item.id;
  tr.set = (v) => {                                    // used by the clarifying questions above the table
    if (v.alert) alert.value = v.alert;
    if (v.limits) { lim1.value = v.limits[0] ?? ""; lim2.value = v.limits[1] ?? ""; }
    if (v.days) days.value = v.days;
    sync();
  };
  tr.read = () => ({
    id: item.id, label: label.value.trim(), question: question.value.trim(), kind: kind.value,
    flag: alert.value === "none" ? null : {
      kind: alert.value, days: Math.max(1, Math.round(Number(days.value)) || 1),
      limits: alert.value === "above" ? [lim1.value, lim2.value].filter((x) => x !== "").map(Number).filter((n) => n > 0)
        : alert.value === "rise" ? [Number(lim1.value)].filter((n) => n > 0) : [],
    },
  });
  return tr;
}

// A clarifying question: the answer is typed into an input of the right kind and goes straight
// into that item's row below. No second model call, and an unanswered question leaves no alert.
function ask(q) {
  const target = () => document.querySelector(`tr[data-id="${q.item_id}"]`);
  const box = el("span", { className: "answer" });
  if (q.missing === "limit" && q.alert === "rise") {
    const a = el("input", { type: "number", min: 0, step: "any", placeholder: "amount", className: "num" });
    a.oninput = () => target()?.set({ alert: a.value ? "rise" : "none", limits: [a.value] });
    box.append("Alert when it rises by more than ", a, " (the days are in the row below)");
  } else if (q.missing === "limit") {
    const a = el("input", { type: "number", min: 0, step: "any", placeholder: "number", className: "num" });
    const b = el("input", { type: "number", min: 0, step: "any", placeholder: "2nd (BP)", className: "num", title: "Only for blood pressure: the lower number" });
    a.oninput = b.oninput = () => target()?.set({ alert: a.value ? "above" : "none", limits: [a.value, b.value].filter((x) => x !== "") });
    box.append("Alert above ", a, " / ", b);
  } else if (q.missing === "days") {
    const d = el("input", { type: "number", min: 1, step: 1, placeholder: "days", className: "num" });
    d.oninput = () => d.value && target()?.set({ alert: "if_no_days", days: d.value });
    box.append("Alert after ", d, " days in a row");
  } else {
    const options = q.kind === "symptom" ? { none: "No, just record it", if_yes: "Yes, whenever it is reported" }
      : q.kind === "medicine" ? { none: "No, just record it", if_no_days: "Yes, when missed (set the days below)" }
      : { none: "No, just record it", above: "Yes, above a number (set it below)" };
    const sel = select(options, "none");
    sel.onchange = () => target()?.set({ alert: sel.value });
    box.append(sel);
  }
  const li = el("li", { className: "check" }, el("b", { textContent: q.label }), el("div", { textContent: q.ask }), box);
  li.dataset.q = q.item_id;
  return li;
}

function render(unclear, questions = []) {
  $("review").hidden = false;
  $("asks").hidden = questions.length === 0;
  $("questions").replaceChildren(...questions.map(ask));
  $("unclear").replaceChildren(...unclear.map((u) => el("li", { className: "flag", textContent: "Please check: " + u })));
  $("items").replaceChildren(
    el("tr", {}, ...["What to track", "Question the agent asks", "Kind", "Alert the family", ""].map((h) => el("th", { textContent: h }))),
    ...draft.items.map(row));
}

$("build").onclick = async () => {
  const note = $("note").value.trim();
  if (note.length < 3) return status("error", "Type what the doctor said first.");
  status("thinking", "Reading the note…"); $("review").hidden = true;
  const res = await fetch("/api/plan/draft", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ doctor_text: note, patient_name: $("name").value, language: $("lang").value, background: $("background").value }),
  });
  const body = await res.json();
  if (!res.ok) return status("error", body.detail || "Could not read the note. Nothing was saved.");
  draft = body.plan; sources = body.sources;
  render(body.unclear, body.questions);
  status("idle", body.questions.length
    ? `Nothing is saved yet. The note left ${body.questions.length} thing${body.questions.length > 1 ? "s" : ""} open: answer below, check each line, then save.`
    : "Nothing is saved yet. Check each line, fix anything wrong, then save.");
};

$("add").onclick = () => {
  const id = "item_" + Date.now().toString(36);
  $("items").append(row({ id, label: "", kind: "symptom", flag: null }));
};

$("confirm").onclick = async () => {
  const items = [...$("items").querySelectorAll("tr")].filter((tr) => tr.read).map((tr) => tr.read());
  if (!items.length) return status("error", "A plan needs at least one item.");
  if (items.some((i) => !i.label)) return status("error", "Every item needs a name.");
  const open = items.find((i) => i.flag && (i.flag.kind === "above" || i.flag.kind === "rise") && !i.flag.limits.length);
  if (open) return status("error", `"${open.label}" has an alert that needs a number, but none is filled in.`);
  const plan = { ...draft, patient_name: $("name").value.trim() || "Patient", language: $("lang").value, background: $("background").value.trim(), items };
  const res = await fetch("/api/plan/confirm", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(plan) });
  const body = await res.json();
  if (!res.ok) return status("error", typeof body.detail === "string" ? body.detail : "The plan could not be saved. Check the numbers.");
  status("listening", `Saved. The next call will ask about ${body.items.length} things.`);
  showPlan(body);
};

// ---- the plan in use, as cards ----
function ruleText(flag) {
  if (!flag) return "Recorded, no alert";
  if (flag.kind === "if_yes") return "Alert the family when reported";
  if (flag.kind === "above") return "Alert above " + flag.limits.join("/");
  if (flag.kind === "rise") return `Alert on a rise of more than ${flag.limits[0]} within ${flag.days} days`;
  return `Alert after ${flag.days} day${flag.days > 1 ? "s" : ""} of "no"`;
}
let current = null;
function showPlan(plan) {
  current = plan;
  $("current").hidden = false;
  $("cards").replaceChildren(...plan.items.map((i) => el("div", { className: "card" },
    el("span", { className: "kind", textContent: i.kind }), el("b", { textContent: i.label }),
    el("q", { textContent: i.question || "The agent words this itself" }),
    el("span", { className: "rule" + (i.flag ? " alert" : ""), textContent: ruleText(i.flag) }))));
}
$("edit").onclick = () => {          // change the plan in use field by field, without a new note
  draft = structuredClone(current); sources = {};
  $("name").value = draft.patient_name; $("lang").value = draft.language; $("background").value = draft.background || "";
  render([]);
  status("idle", "Editing the plan in use. Nothing changes until you save.");
  $("review").scrollIntoView({ behavior: "smooth" });
};
fetch("/api/plan/demo").then((r) => r.ok && r.json().then(showPlan));

// ---- dictation: Chrome's built-in speech recognition, text goes into the box for the family to fix ----
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let rec = null;
document.querySelectorAll(".mic").forEach((btn) => {
  if (!Recognition) { btn.disabled = true; btn.title = "Dictation needs Chrome"; return; }
  btn.onclick = () => {
    if (rec) { rec.stop(); return; }                      // a second press stops it
    const box = $(btn.dataset.for), before = box.value ? box.value.trimEnd() + " " : "";
    rec = new Recognition();
    rec.lang = $("dictlang").value; rec.continuous = true; rec.interimResults = true;
    rec.onresult = (e) => { box.value = before + [...e.results].map((r) => r[0].transcript).join(""); };
    rec.onerror = (e) => status("error", e.error === "not-allowed" ? "Allow the microphone to dictate." : "Dictation stopped (" + e.error + ").");
    rec.onend = () => { btn.classList.remove("on"); rec = null; };
    btn.classList.add("on"); status("listening", "Listening. Press the microphone again to stop.");
    rec.start();
  };
});

// ---- prescription: a file (photo, scan, PDF) or a camera snapshot is read into the note box ----
async function readDocument(blob) {
  if (blob.size > 8e6) return status("error", "That file is too large. Use one under 8 MB.");
  status("thinking", "Reading the document…");
  const data = await new Promise((done) => { const r = new FileReader(); r.onload = () => done(r.result.split(",")[1]); r.readAsDataURL(blob); });
  const res = await fetch("/api/plan/read", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ data, media_type: blob.type }) });
  const body = await res.json();
  if (!res.ok) return status("error", body.detail || "Could not read the document.");
  if (!body.text) return status("error", "Nothing useful could be read from that document.");
  $("note").value = ($("note").value.trim() ? $("note").value.trim() + "\n" : "") + body.text;
  status(body.unreadable.length ? "thinking" : "idle",
    (body.unreadable.length ? "Could not read for sure: " + body.unreadable.join(" ") + " " : "") +
    "Check the text against the paper, fix it, then press Read the note.");
}
$("pick").onclick = () => $("file").click();
$("file").onchange = () => { if ($("file").files[0]) readDocument($("file").files[0]); $("file").value = ""; };

let stream = null;
function stopCamera() { if (stream) stream.getTracks().forEach((t) => t.stop()); stream = null; $("scan").hidden = true; }
$("camera").onclick = async () => {
  try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment", width: { ideal: 1920 } } }); }
  catch { return status("error", "Allow the camera to scan, or choose a photo instead."); }
  $("video").srcObject = stream; $("scan").hidden = false;
};
$("cancelscan").onclick = stopCamera;
$("snap").onclick = () => {
  const v = $("video"), c = el("canvas", { width: v.videoWidth, height: v.videoHeight });
  c.getContext("2d").drawImage(v, 0, 0);
  stopCamera();
  c.toBlob((blob) => readDocument(blob), "image/jpeg", 0.9);   // the photo is sent once and not kept
};
