"""The insight report and the short memory for the next call. Counting only: every number here
can be traced to a day and to the patient's own words."""
from __future__ import annotations

from datetime import date, timedelta

from app.config import RECENT_DAYS
from app.flags import Flag, _item, by_day, evaluate
from app.schemas import CallState, CarePlan

# How a yes / no reads for each kind of item.
WORDS = {
    "symptom": {"yes": "felt", "no": "not felt"},
    "medicine": {"yes": "taken", "no": "missed"},
    "measurement": {"yes": "reading given", "no": "no reading"},
}


def word(kind: str, status: str) -> str:
    return WORDS.get(kind, {}).get(status, status.replace("_", " "))


def _fmt(numbers: list[float]) -> str:
    return "/".join(f"{n:g}" for n in numbers)


def build_report(plan: CarePlan, records: list[CallState], end: date, days: int = 7) -> dict:
    period = [(end - timedelta(days=n)).isoformat() for n in range(days - 1, -1, -1)]
    per_day = by_day(records)
    items = []
    for item in plan.items:
        cells, counts = [], {"yes": 0, "no": 0, "unclear": 0, "not_asked": 0, "no_record": 0}
        for day in period:
            rec = per_day.get(day)
            st = _item(rec, item.id) if rec else None
            if st is None:
                counts["no_record"] += 1
                cells.append({"date": day, "status": "no_record", "text": "no record"})
                continue
            counts[st.status] += 1
            cells.append({
                "date": day, "status": st.status, "text": _fmt(st.numbers) if st.numbers else word(item.kind, st.status),
                "numbers": st.numbers, "quote": st.quote, "call_id": rec.call_id,
            })
        yes_days = [c["date"] for c in cells if c["status"] == "yes"]
        no_days = [c["date"] for c in cells if c["status"] == "no"]
        recorded = days - counts["no_record"]
        if item.kind == "measurement":
            readings = [f'{c["date"][5:]}: {c["text"]}' for c in cells if c.get("numbers")]
            line = f"{len(readings)} readings in {recorded} recorded days" + (f" ({'; '.join(readings)})" if readings else "")
        elif item.kind == "medicine":
            line = f"missed on {len(no_days)} of {recorded} recorded days" + (f" ({', '.join(d[5:] for d in no_days)})" if no_days else "")
        else:
            line = f"felt on {len(yes_days)} of {recorded} recorded days" + (f" ({', '.join(d[5:] for d in yes_days)})" if yes_days else "")
        items.append({"id": item.id, "label": item.label, "kind": item.kind, "cells": cells, "counts": counts, "line": line,
                      "flag": item.flag.model_dump() if item.flag else None})

    in_period = [per_day[d] for d in period if d in per_day]
    checks = []   # from the after-call audit: things a person should look at again
    for r in in_period:
        a = r.audit or {}
        checks += [{"date": r.date, "kind": "record", "label": c["label"], "item_id": c["item_id"],
                    "text": c["note"] or c["verdict"].replace("_", " "), "words": c["patient_words"]} for c in a.get("check", [])]
        checks += [{"date": r.date, "kind": "agent", "label": "The agent said", "text": o["kind"].replace("_", " "),
                    "words": o["agent_words"]} for o in a.get("oversteps", [])]
        checks += [{"date": r.date, "kind": "missed", "label": "Not in the record", "text": "", "words": m} for m in a.get("missed", [])]
    marked = {(c["date"], c["item_id"]) for c in checks if c["kind"] == "record"}
    for it in items:
        for c in it["cells"]:
            c["check"] = (c["date"], it["id"]) in marked
    flags =[f for f in evaluate(plan, records) if f.date in period]
    return {
        "patient_name": plan.patient_name, "period": period, "items": items,
        "flags": [f.model_dump() for f in flags],
        "checks": checks,
        "unaudited_days": [r.date for r in in_period if r.audit is None and not r.synthetic],
        "no_record_days": [d for d in period if d not in per_day],
        "incomplete_days": [r.date for r in in_period if not r.complete],
        "emergency_days": [r.date for r in in_period if r.emergency],
        "other_mentions": [{"date": r.date, "text": m, "call_id": r.call_id} for r in in_period for m in r.other_mentions],
        "synthetic_days": [r.date for r in in_period if r.synthetic],
        "text": _as_text(plan, period, items, flags, in_period, [d for d in period if d not in per_day]),
    }


def _as_text(plan: CarePlan, period: list[str], items: list[dict], flags: list[Flag],
             in_period: list[CallState], missing: list[str]) -> str:
    """Plain text the family can paste to the clinic. Facts only, no interpretation."""
    out = [f"Check-in summary for {plan.patient_name}, {period[0]} to {period[-1]}",
           "Patient-reported, recorded by an automated daily check-in. Not a clinical assessment.", ""]
    for it in items:
        out.append(f"- {it['label']}: {it['line']}")
        for c in it["cells"]:
            if c.get("quote") and c["status"] in ("yes", "unclear") and it["kind"] == "symptom":
                out.append(f'    {c["date"][5:]}: "{c["quote"]}"')
    others = [(r.date, m) for r in in_period for m in r.other_mentions]
    if others:
        out += ["", "Also mentioned by the patient:"] + [f'- {d[5:]}: "{m}"' for d, m in others]
    if flags:
        out += ["", "Flags (rules set at setup):"] + [f"- {f.date[5:]} {f.label}: {f.detail} ({f.rule})" for f in flags]
    if missing:
        out += ["", f"No check-in recorded on: {', '.join(d[5:] for d in missing)}"]
    return "\n".join(out)


def recent_summary(plan: CarePlan, records: list[CallState], today: date) -> str:
    """About one line per recent day, only what was notable. Goes into the next call's prompt."""
    per_day = by_day(records)
    lines = []
    for n in range(RECENT_DAYS, 0, -1):
        day = (today - timedelta(days=n)).isoformat()
        rec = per_day.get(day)
        if rec is None:
            lines.append(f"{day}: no check-in")
            continue
        notable = []
        for item in plan.items:
            st = _item(rec, item.id)
            if st is None:
                continue
            if st.numbers:
                notable.append(f"{item.label} {_fmt(st.numbers)}")
            elif st.status == "unclear" or (st.status == "yes" and item.kind == "symptom") or (st.status == "no" and item.kind == "medicine"):
                notable.append(f"{item.label}: {word(item.kind, st.status)}")
        notable += [f'also said "{m}"' for m in rec.other_mentions[:2]]
        lines.append(f"{day}: " + ("; ".join(notable) if notable else "nothing notable"))
    return "\n".join(lines)


def due_status(records: list[CallState], every_days: int, today: date) -> dict:
    """When is the next check-in due? There is no dialler, so this is only shown to the family."""
    days = sorted({r.date for r in records})
    if not days:
        return {"last": None, "next": today.isoformat(), "state": "due", "text": "No check-in yet. One is due today."}
    last = date.fromisoformat(days[-1])
    nxt = last + timedelta(days=every_days)
    if nxt > today:
        return {"last": last.isoformat(), "next": nxt.isoformat(), "state": "not_due",
                "text": f"Last check-in {last.isoformat()}. Next one is due {nxt.isoformat()}."}
    late = (today - nxt).days
    return {"last": last.isoformat(), "next": nxt.isoformat(), "state": "overdue" if late else "due",
            "text": f"Last check-in {last.isoformat()}. " + (f"The next one is {late} day{'s' if late > 1 else ''} overdue." if late else "One is due today.")}
