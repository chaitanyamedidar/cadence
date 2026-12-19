"""Flags and the report are pure code, so they are checked against hand-built records."""
from __future__ import annotations

from datetime import date, timedelta

from app import flags, report, store
from app.schemas import CallState, ItemState

from conftest import four_item_plan  # noqa: E402

PLAN = four_item_plan()
END = date(2026, 12, 18)


def rec(days_ago: int, call_id: str | None = None, hour: int = 9, **answers) -> CallState:
    """answers: item_id=("status", [numbers]) ; anything left out stays not_asked."""
    day = END - timedelta(days=days_ago)
    items = []
    for i in PLAN.items:
        status, numbers = answers.get(i.id, ("not_asked", []))
        items.append(ItemState(id=i.id, label=i.label, kind=i.kind, status=status, numbers=numbers, quote=f"{i.id} said"))
    return CallState(call_id=call_id or f"c{days_ago}", patient_id="demo", date=day.isoformat(),
                     started_at=f"{day.isoformat()}T{hour:02d}:00:00", language="en-IN", items=items, complete=True)


def kinds(found):
    return {(f.date[-2:], f.item_id) for f in found}


def test_bp_flag_fires_above_either_limit_only():
    found = flags.evaluate(PLAN, [
        rec(2, blood_pressure=("yes", [130, 85])),     # under both
        rec(1, blood_pressure=("yes", [160, 100])),    # over both
        rec(0, blood_pressure=("yes", [140, 96])),     # diastolic only
    ])
    assert kinds(found) == {("17", "blood_pressure"), ("18", "blood_pressure")}
    assert found[0].detail == "reading 140/96" and found[0].rule == "flag above 150/95"


def test_bp_at_the_limit_does_not_flag():
    assert flags.evaluate(PLAN, [rec(0, blood_pressure=("yes", [150, 95]))]) == []


def test_symptom_flags_when_felt_and_not_when_unclear():
    found = flags.evaluate(PLAN, [rec(1, breathlessness=("yes", [])), rec(0, breathlessness=("unclear", []))])
    assert kinds(found) == {("17", "breathlessness")}


def test_medicine_flags_only_after_two_days_running():
    one_day = flags.evaluate(PLAN, [rec(0, medicines=("no", []))])
    assert one_day == []
    two_days = flags.evaluate(PLAN, [rec(1, medicines=("no", [])), rec(0, medicines=("no", []))])
    assert kinds(two_days) == {("18", "medicines")} and "2 days running" in two_days[0].detail


def test_a_day_without_a_record_breaks_the_medicine_streak():
    found = flags.evaluate(PLAN, [rec(2, medicines=("no", [])), rec(0, medicines=("no", []))])
    assert found == []


def test_latest_answered_call_of_the_day_wins():
    morning = rec(0, "am", 9, medicines=("no", []))
    evening = rec(0, "pm", 19, medicines=("yes", []))
    empty_later = rec(0, "late", 21)                     # opened but nothing answered
    assert flags.by_day([morning, empty_later, evening])["2026-12-18"].call_id == "pm"


def test_report_counts_match_the_records_and_missing_days_say_no_record():
    records = [rec(3, breathlessness=("yes", []), medicines=("yes", [])),
               rec(1, breathlessness=("yes", []), medicines=("no", []), blood_pressure=("yes", [152, 94])),
               rec(0, breathlessness=("no", []), medicines=("no", []))]
    r = report.build_report(PLAN, records, END, days=7)
    assert len(r["period"]) == 7 and r["period"][-1] == "2026-12-18"
    assert r["no_record_days"] == ["2026-12-12", "2026-12-13", "2026-12-14", "2026-12-16"]
    breath = next(i for i in r["items"] if i["id"] == "breathlessness")
    assert breath["counts"] == {"yes": 2, "no": 1, "unclear": 0, "not_asked": 0, "no_record": 4}
    assert breath["line"] == "felt on 2 of 3 recorded days (12-15, 12-17)"
    meds = next(i for i in r["items"] if i["id"] == "medicines")
    assert meds["line"] == "missed on 2 of 3 recorded days (12-17, 12-18)"
    bp = next(i for i in r["items"] if i["id"] == "blood_pressure")
    assert bp["cells"][5]["text"] == "152/94" and bp["cells"][0]["text"] == "no record"
    assert "No check-in recorded on: 12-12, 12-13, 12-14, 12-16" in r["text"]
    assert all(c.get("call_id") for i in r["items"] for c in i["cells"] if c["status"] != "no_record")  # traceable


def test_recent_summary_keeps_only_what_was_notable():
    records = [rec(2, breathlessness=("no", []), medicines=("yes", [])),
               rec(1, breathlessness=("yes", []), medicines=("no", []), blood_pressure=("yes", [152, 94]))]
    text = report.recent_summary(PLAN, records, END)
    assert text.splitlines() == [
        "2026-12-15: no check-in",
        "2026-12-16: nothing notable",
        "2026-12-17: Breathlessness: felt; Blood pressure reading today 152/94; Today's medicines taken: missed",
    ]


def test_weight_rise_fires_only_on_a_gain_over_the_amount_within_the_window():
    from app.schemas import CarePlan, FlagRule, PlanItem
    plan = CarePlan(patient_id="demo", patient_name="A", items=[
        PlanItem(id="weight", label="Morning weight", kind="measurement", flag=FlagRule(kind="rise", limits=[2], days=7))])

    def day(ago, kg):
        d = END - timedelta(days=ago)
        return CallState(call_id=f"w{ago}", patient_id="demo", date=d.isoformat(), started_at=f"{d.isoformat()}T09:00:00",
                         language="en-IN", complete=True,
                         items=[ItemState(id="weight", label="Morning weight", kind="measurement",
                                          status="yes" if kg else "no", numbers=[kg] if kg else [], quote="w")])

    found = flags.evaluate(plan, [day(6, 64.0), day(5, 64.2), day(3, 64.9), day(2, 66.0), day(1, 66.3), day(0, None)])
    assert [(f.date[-2:], f.detail) for f in found] == [("17", "reading 66.3, up 2.3 from 64 on 12-12")]   # 66.0 is exactly +2: no flag
    assert "more than 2 within 7 days" in found[0].rule
    assert flags.evaluate(plan, [day(9, 64.0), day(0, 66.5)]) == []          # the low reading is outside the 7-day window
    assert flags.evaluate(plan, [day(0, 70.0)]) == []                        # nothing to compare with
    assert flags.evaluate(plan, [day(3, 66.5), day(0, 64.0)]) == []          # a fall is not a rise
