"""The code that checks the plan builder's draft, and the confirm endpoint. No model calls."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import obs, store
from app.main import app
from app.plan_builder import to_plan_items
from app.schemas import DraftItem, PlanDraft


@pytest.fixture(autouse=True)
def tmp_dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(obs, "LOG_DIR", tmp_path / "logs")


def d(label, kind="symptom", flag_kind="none", limits=(), days=1, missing="none", clarify=""):
    return DraftItem(label=label, kind=kind, flag_kind=flag_kind, limits=list(limits), days=days, source_phrase="x",
                     question=f"How is your {label} today?", missing=missing, clarify=clarify)


def test_draft_becomes_items_with_unique_ids_and_rules():
    items, notes, questions = to_plan_items(PlanDraft(unclear=[], items=[
        d("Ankle swelling", flag_kind="if_yes"), d("Ankle swelling"),
        d("Blood pressure", "measurement", "above", [150, 95]), d("Medicines", "medicine", "if_no_days", days=2)]))
    assert [i.id for i in items] == ["ankle_swelling", "ankle_swelling_2", "blood_pressure", "medicines"]
    assert items[0].flag.kind == "if_yes" and items[1].flag is None
    assert items[2].flag.limits == [150, 95] and items[3].flag.days == 2 and notes == [] and questions == []


def test_missing_pieces_become_questions_and_are_never_guessed():
    items, notes, questions = to_plan_items(PlanDraft(unclear=["weight: no target"], items=[
        d("Blood sugar", "measurement", "above"),                                    # model forgot to say what is missing
        d("Medicines", "medicine", "if_no_days", missing="days", clarify="After how many missed days?"),
        d("Dizziness", missing="when_to_alert", clarify="Alert you when he is dizzy?"),
        d("Blood pressure", "measurement", "above", [150, 95], missing="limit")]))   # model wrongly says a number is missing
    assert items[0].flag is None and items[1].flag.days == 1 and items[2].flag is None
    assert [(q["item_id"], q["missing"]) for q in questions] == [
        ("blood_sugar", "limit"), ("medicines", "days"), ("dizziness", "when_to_alert")]
    assert "Blood sugar" in questions[0]["ask"] and questions[1]["ask"] == "After how many missed days?"
    assert notes == ["weight: no target"]


def test_rise_rule_keeps_amount_and_window_or_asks_for_the_amount():
    items, _, questions = to_plan_items(PlanDraft(unclear=[], items=[
        d("Weight", "measurement", "rise", [2], days=7), d("Waist", "measurement", "rise", days=7)]))
    assert items[0].flag.kind == "rise" and items[0].flag.limits == [2] and items[0].flag.days == 7
    assert items[1].flag is None and questions[0]["missing"] == "limit" and questions[0]["alert"] == "rise"


def test_confirm_saves_plan_and_rejects_bad_ones():
    client = TestClient(app)
    plan = {"patient_id": "x", "patient_name": "Ravi", "language": "hi-IN", "items": [
        {"id": "dizziness", "label": "Dizziness", "kind": "symptom", "flag": {"kind": "if_yes"}}]}
    ok = client.post("/api/plan/confirm", json=plan)
    assert ok.status_code == 200 and ok.json()["confirmed"] is True
    saved = store.load_plan("demo")
    assert saved.patient_name == "Ravi" and saved.language == "hi-IN" and saved.items[0].id == "dizziness"

    assert client.post("/api/plan/confirm", json={**plan, "items": []}).status_code == 422
    no_number = {**plan, "items": [{"id": "bp", "label": "BP", "kind": "measurement", "flag": {"kind": "above", "limits": []}}]}
    assert client.post("/api/plan/confirm", json=no_number).status_code == 422


def test_question_is_carried_into_the_plan_and_the_call_instructions():
    from app import live, plan_builder
    from app.schemas import CarePlan
    items, _, _ = plan_builder.to_plan_items(PlanDraft(items=[d("weight", kind="measurement")], unclear=[]))
    assert items[0].question == "How is your weight today?"
    text = live.system_text(CarePlan(patient_id="t", patient_name="A", items=items), "hi-IN")
    assert 'in the language of the call: "How is your weight today?"' in text


def test_document_reader_rejects_other_file_types_before_any_model_call():
    from app import plan_builder
    from app.llm import LLMError
    with pytest.raises(LLMError) as e:
        plan_builder.read_document("x" * 200, "application/zip")
    assert e.value.kind == "bad_file_type"


def test_saving_a_plan_again_keeps_the_id_of_an_item_whose_label_is_unchanged(tmp_path, monkeypatch):
    from app import store
    from app.schemas import CallState, CarePlan, ItemState, PlanItem
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    store.save_plan(CarePlan(patient_id="demo", patient_name="A", items=[PlanItem(id="weight", label="Morning weight", kind="measurement")]))
    store.save_record(CallState(call_id="c1", patient_id="demo", date="2026-12-18", started_at="2026-12-18T09:00:00", language="en-IN",
                                items=[ItemState(id="bp", label="Blood pressure", kind="measurement")]))
    new = CarePlan(patient_id="demo", patient_name="A", items=[
        PlanItem(id="morning_weight", label="morning  Weight", kind="measurement"),    # same label, new id -> old id from the plan
        PlanItem(id="blood_pressure", label="Blood pressure", kind="measurement"),     # label only known from a past record
        PlanItem(id="swelling_in_feet", label="Swelling in feet", kind="symptom")])    # reworded: a new item, nothing guessed
    assert store.keep_ids(new) == 2 and [i.id for i in new.items] == ["weight", "bp", "swelling_in_feet"]
