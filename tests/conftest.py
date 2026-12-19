import pytest

from app import notify, store
from app.schemas import CarePlan, FlagRule, PlanItem


def four_item_plan() -> CarePlan:
    """A fixed plan for tests, so they do not change when the demo profile does."""
    return CarePlan(patient_id="demo", patient_name="Asha", language="en-IN", confirmed=True, items=[
        PlanItem(id="breathlessness", label="Breathlessness", kind="symptom", flag=FlagRule(kind="if_yes")),
        PlanItem(id="ankle_swelling", label="Swelling in ankles or feet", kind="symptom", flag=FlagRule(kind="if_yes")),
        PlanItem(id="blood_pressure", label="Blood pressure reading today", kind="measurement",
                 flag=FlagRule(kind="above", limits=[150, 95])),
        PlanItem(id="medicines", label="Today's medicines taken", kind="medicine", flag=FlagRule(kind="if_no_days", days=2)),
    ])


@pytest.fixture(autouse=True)
def fixed_plan(monkeypatch):
    monkeypatch.setattr(store, "demo_plan", four_item_plan)
    monkeypatch.setattr(notify, "post_document", lambda *a, **k: pytest.fail("a test tried to send a real Telegram file"))
    monkeypatch.setattr(notify, "BACKGROUND", False)

@pytest.fixture(autouse=True)
def no_real_alerts(monkeypatch):
    """No test may ever message a real Telegram chat, whatever is in .env."""
    monkeypatch.setattr(notify, "settings", lambda: (None, None))
    monkeypatch.setattr(notify, "post", lambda *a, **k: pytest.fail("a test tried to send a real Telegram message"))
