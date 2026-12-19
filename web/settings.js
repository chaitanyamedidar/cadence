// Settings page: reads and saves the family's choices (app/main.py, /api/settings). Nothing is decided here.
const $ = (id) => document.getElementById(id);

function show(v) {
  $("every").value = v.settings.call_every_days;
  $("when").value = v.settings.report_when;
  $("format").value = v.settings.report_format;
  $("days").value = v.settings.report_days;
  $("due").textContent = v.due.text;
  $("telegram").textContent = v.telegram_linked
    ? "Telegram is linked: reports and alerts go to the family chat."
    : "Telegram is not linked yet, so nothing can be sent. See the README, step 6.";
  $("pdfnote").textContent = v.pdf_available
    ? "" : "No Edge or Chrome was found on this computer, so a PDF cannot be made here. The report will go as text instead.";
}

async function load() {
  const res = await fetch("/api/settings/demo");
  if (res.ok) show(await res.json()); else $("status").textContent = "Could not load the settings (" + res.status + ")";
}

$("save").onclick = async () => {
  const body = { call_every_days: +$("every").value, report_when: $("when").value, report_format: $("format").value, report_days: +$("days").value };
  const res = await fetch("/api/settings/demo", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (res.ok) { show(await res.json()); $("status").textContent = "Saved."; }
  else $("status").textContent = "Could not save (" + res.status + ")";
};
for (const id of ["every", "when", "format", "days"]) $(id).onchange = () => { $("status").textContent = "Not saved yet."; };
load();
