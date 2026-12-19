"""Files on disk: one plan per patient, one record per call. Looked up by date, no search."""
from __future__ import annotations

from pathlib import Path

from app.config import DATA_DIR
from app.schemas import CallState, CarePlan, FamilySettings, FlagRule, PlanItem


def _patient_dir(patient_id: str) -> Path:
    if not patient_id.isidentifier():
        raise ValueError(f"bad patient id: {patient_id!r}")
    return DATA_DIR / "patients" / patient_id


def demo_plan() -> CarePlan:
    """A made-up heart failure profile: the daily checks a discharge plan usually asks for.
    The numbers are examples of what a doctor might set, not advice."""
    return CarePlan(
        patient_id="demo", patient_name="Asha", language="en-IN", confirmed=True,
        background="61, home two weeks after a hospital stay for heart failure. Lives with her son, who works during the day.",
        items=[
            PlanItem(id="breathlessness", label="Breathlessness", kind="symptom",
                     question="Did you feel short of breath today?", flag=FlagRule(kind="if_yes")),
            PlanItem(id="breathless_lying", label="Breathlessness lying flat", kind="symptom",
                     question="Did you feel short of breath when lying down last night?", flag=FlagRule(kind="if_yes")),
            PlanItem(id="ankle_swelling", label="Swelling in ankles or feet", kind="symptom",
                     question="Did you notice any swelling in your ankles or feet today?", flag=FlagRule(kind="if_yes")),
            PlanItem(id="weight", label="Morning weight", kind="measurement",
                     question="What did you weigh this morning?", flag=FlagRule(kind="rise", limits=[2], days=7)),
            PlanItem(id="blood_pressure", label="Blood pressure reading today", kind="measurement",
                     question="What was your blood pressure reading today?",
                     flag=FlagRule(kind="above", limits=[150, 95])),
            PlanItem(id="medicines", label="Today's medicines taken", kind="medicine",
                     question="Did you take all of today's medicines?",
                     flag=FlagRule(kind="if_no_days", days=2)),
        ],
    )


def load_plan(patient_id: str) -> CarePlan:
    path = _patient_dir(patient_id) / "plan.json"
    if not path.exists():
        if patient_id != "demo":
            raise FileNotFoundError(f"no plan for patient {patient_id!r}")
        save_plan(demo_plan())
    return CarePlan.model_validate_json(path.read_text(encoding="utf-8"))


def save_plan(plan: CarePlan) -> None:
    d = _patient_dir(plan.patient_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")


def save_record(state: CallState) -> Path:
    d = _patient_dir(state.patient_id) / "records"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{state.date}_{state.call_id}.json"
    path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_records(patient_id: str) -> list[CallState]:
    d = _patient_dir(patient_id) / "records"
    if not d.exists():
        return []
    return [CallState.model_validate_json(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))]


def load_settings(patient_id: str) -> FamilySettings:
    path = _patient_dir(patient_id) / "settings.json"
    return FamilySettings.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else FamilySettings()


def save_settings(patient_id: str, settings: FamilySettings) -> None:
    d = _patient_dir(patient_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "settings.json").write_text(settings.model_dump_json(indent=2), encoding="utf-8")


def keep_ids(plan: CarePlan) -> int:
    """History is matched to the plan by item id. When a plan is saved again, an item whose label is
    unchanged keeps the id it already has in the old plan or in past records, so its history (and its
    chart) stays attached. A reworded label is a new item: nothing is guessed. Returns how many ids were kept."""
    known: dict[str, str] = {}
    norm = lambda label: " ".join(label.lower().split())
    old = _patient_dir(plan.patient_id) / "plan.json"
    if old.exists():
        known.update({norm(i.label): i.id for i in CarePlan.model_validate_json(old.read_text(encoding="utf-8")).items})
    for rec in load_records(plan.patient_id):            # records win over the old plan: they are the history to keep
        known.update({norm(i.label): i.id for i in rec.items})
    kept, taken = 0, {i.id for i in plan.items}
    for item in plan.items:
        want = known.get(norm(item.label))
        if want and want != item.id and want not in taken:
            taken.discard(item.id); taken.add(want)
            item.id, kept = want, kept + 1
    return kept
