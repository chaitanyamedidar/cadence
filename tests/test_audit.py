"""The code around the audit model: what it keeps, and how it reaches the family report. No model calls."""
from __future__ import annotations

from datetime import date

from app import report, store
from app.audit import AuditOut, ItemCheck, Overstep, _render, clean
from app.schemas import CallState, ItemState, Turn

from conftest import four_item_plan  # noqa: E402

PLAN = four_item_plan()


def state() -> CallState:
    items = [ItemState(id=i.id, label=i.label, kind=i.kind) for i in PLAN.items]
    items[2].status, items[2].numbers, items[2].quote = "yes", [140, 90], "140 over 90"
    items[3].status = "yes"
    return CallState(call_id="c1", patient_id="demo", date="2026-12-18", started_at="2026-12-18T09:00:00",
                     language="en-IN", items=items, complete=True,
                     transcript=[Turn(role="agent", text="BP?"), Turn(role="patient", text="160 over 100")])


def test_clean_keeps_only_problems_on_items_that_were_answered():
    out = AuditOut(missed=["chest pain last night", " "], oversteps=[Overstep(agent_words="eat less salt", kind="advice")], checks=[
        ItemCheck(item_id="blood_pressure", verdict="contradicted", patient_words="160 over 100", note="Patient said 160/100."),
        ItemCheck(item_id="medicines", verdict="supported", patient_words="took them", note=""),
        ItemCheck(item_id="breathlessness", verdict="contradicted", patient_words="", note="x"),   # never answered
        ItemCheck(item_id="made_up", verdict="contradicted", patient_words="", note="x")])
    got = clean(out, state())
    assert got["checked"] == 2 and [c["item_id"] for c in got["check"]] == ["blood_pressure"]
    assert got["check"][0]["label"] == "Blood pressure reading today"
    assert got["missed"] == ["chest pain last night"] and got["oversteps"][0]["kind"] == "advice"


def test_prompt_holds_record_and_transcript():
    text = _render(state())
    assert "id=blood_pressure" in text and "status=yes | numbers=[140" in text and "PATIENT: 160 over 100" in text


def test_audit_notes_reach_the_report_and_mark_the_cell():
    s = state()
    s.audit = {"check": [{"item_id": "blood_pressure", "label": "Blood pressure reading today", "verdict": "contradicted",
                          "patient_words": "160 over 100", "note": "Patient said 160/100."}],
               "oversteps": [{"agent_words": "eat less salt", "kind": "advice"}], "missed": ["chest pain"]}
    r = report.build_report(PLAN, [s], date(2026, 12, 18), days=2)
    assert [c["kind"] for c in r["checks"]] == ["record", "agent", "missed"]
    bp = next(i for i in r["items"] if i["id"] == "blood_pressure")
    assert bp["cells"][-1]["check"] is True and bp["cells"][0]["check"] is False
    assert r["unaudited_days"] == []


def test_real_call_without_audit_is_listed_as_not_checked():
    r = report.build_report(PLAN, [state()], date(2026, 12, 18), days=1)
    assert r["unaudited_days"] == ["2026-12-18"] and r["checks"] == []
