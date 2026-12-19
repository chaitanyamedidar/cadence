"""Write five days of MADE-UP history (one day in the week is left empty) for the demo patient, so flags and the report have something
to show. Every record is marked synthetic. Safe to rerun: it replaces its own files, and it
puts the demo care plan back (overwriting a plan saved from the Setup page).

    uv run python scripts/seed_demo.py
    uv run python scripts/seed_demo.py --archive-calls   (also moves your own test calls into records_archive/)
"""
from __future__ import annotations

import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import store  # noqa: E402
from app.schemas import CallState, ItemState, Turn  # noqa: E402

# days ago -> item id -> (status, numbers, quote). Day 4 is left out on purpose: "no record".
# The story: steady for two days, then weight creeps up with swelling, then breathlessness lying flat.
HISTORY = {
    6: {"breathlessness": ("no", [], "no, breathing is fine"), "breathless_lying": ("no", [], "slept fine"),
        "ankle_swelling": ("no", [], "no swelling"), "weight": ("yes", [64.0], "sixty four kilos"),
        "blood_pressure": ("yes", [132, 84], "one thirty two over eighty four"), "medicines": ("yes", [], "yes, took them")},
    5: {"breathlessness": ("no", [], "nothing today"), "breathless_lying": ("no", [], "no"),
        "ankle_swelling": ("no", [], "feet are fine"), "weight": ("yes", [64.2], "sixty four point two"),
        "blood_pressure": ("yes", [138, 86], "one thirty eight over eighty six"), "medicines": ("yes", [], "taken after breakfast")},
    3: {"breathlessness": ("no", [], "no, I am okay"), "breathless_lying": ("no", [], "no"),
        "ankle_swelling": ("unclear", [], "maybe a little, not sure"), "weight": ("yes", [64.9], "sixty four point nine"),
        "blood_pressure": ("yes", [144, 90], "one forty four over ninety"), "medicines": ("no", [], "I forgot the morning ones")},
    2: {"breathlessness": ("yes", [], "got breathless on the stairs"), "breathless_lying": ("no", [], "no, only on the stairs"),
        "ankle_swelling": ("yes", [], "my sandals feel tight"), "weight": ("yes", [65.6], "sixty five point six"),
        "blood_pressure": ("yes", [152, 94], "one fifty two over ninety four"), "medicines": ("no", [], "the strip was finished")},
    1: {"breathlessness": ("yes", [], "had to stop twice on the stairs"), "breathless_lying": ("yes", [], "I needed two pillows to sleep"),
        "ankle_swelling": ("yes", [], "both feet are puffy"), "weight": ("yes", [66.3], "sixty six point three"),
        "blood_pressure": ("no", [], "did not check today"), "medicines": ("yes", [], "my son brought them, I took them")},
}
OTHER = {2: ["I did not sleep well"], 1: ["I feel tired all day"]}


def main() -> None:
    plan = store.demo_plan()
    store.save_plan(plan)   # reset to the demo plan, so the history below lines up with its item ids
    today = date.today()
    records = store.DATA_DIR / "patients" / "demo" / "records"
    records.mkdir(parents=True, exist_ok=True)
    for old in records.glob("*_seed*.json"):      # this script's own earlier made-up days, whatever their dates
        old.unlink()
    if "--archive-calls" in sys.argv:             # move real test calls aside (not deleted) for a clean demo
        archive = records.parent / "records_archive"
        archive.mkdir(exist_ok=True)
        moved = [f.rename(archive / f.name) for f in records.glob("*.json")]
        print(f"moved {len(moved)} earlier call records to {archive}")
    for ago, answers in HISTORY.items():
        day = today - timedelta(days=ago)
        state = CallState(
            call_id=f"seed{ago:02d}", patient_id="demo", date=day.isoformat(),
            started_at=datetime.combine(day, time(9, 0)).isoformat(timespec="seconds"),
            language="en-IN", engine="seed", synthetic=True, complete=True, ended_reason="all_covered",
            turns=len(answers), other_mentions=OTHER.get(ago, []),
            transcript=[Turn(role="agent", text="(synthetic demo record: no real conversation took place)")],
            items=[ItemState(id=i.id, label=i.label, kind=i.kind, status=answers[i.id][0],
                             numbers=answers[i.id][1], quote=answers[i.id][2]) for i in plan.items],
        )
        path = store.save_record(state)
        print(f"wrote {path}")
    print(f"{len(HISTORY)} synthetic days written; {today - timedelta(days=4)} left empty on purpose")


if __name__ == "__main__":
    main()
