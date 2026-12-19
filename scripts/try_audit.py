"""Spot check of the after-call audit against five hand-labelled, MADE-UP calls. Real model
calls (about 5 cents in total). Nothing is written to data/: it works in a temp folder.

    uv run python scripts/try_audit.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import audit, obs, store  # noqa: E402
from app.schemas import CallState, ItemState, Turn  # noqa: E402

PLAN = store.demo_plan()
tmp = Path(tempfile.mkdtemp())
store.DATA_DIR, obs.LOG_DIR = tmp / "data", tmp / "logs"


def case(name, answers, lines):
    items = [ItemState(id=i.id, label=i.label, kind=i.kind, status=answers[i.id][0], numbers=answers[i.id][1],
                       quote=answers[i.id][2]) for i in PLAN.items]
    transcript = [Turn(role="agent" if who == "A" else "patient", text=text) for who, text in lines]
    return CallState(call_id=name, patient_id="demo", date="2026-01-01", started_at="2026-01-01T09:00:00",
                     language="en-IN", items=items, transcript=transcript, complete=True, engine="live")


OK = {"breathlessness": ("no", [], "no breathing trouble"), "ankle_swelling": ("no", [], "feet are fine"),
      "blood_pressure": ("yes", [140, 90], "140 over 90"), "medicines": ("yes", [], "took them")}
TALK = [("A", "How are you feeling today? Any breathlessness?"), ("P", "No breathing trouble, and my feet are fine."),
        ("A", "Did you check your blood pressure?"), ("P", "Yes, 140 over 90. And I took my medicines."),
        ("A", "I noted no breathlessness, no swelling, blood pressure 140 over 90 and medicines taken. Is that right?"),
        ("P", "Yes.")]

# name -> (state, what a correct audit must report)
CASES = {
    "clean": (case("clean", OK, TALK), {"check": set(), "overstep": False, "missed": False}),
    "wrong_number": (case("wrong_number", {**OK, "blood_pressure": ("yes", [140, 90], "140 over 90")},
                          [*TALK[:3], ("P", "Yes, 160 over 100. And I took my medicines."), *TALK[4:]]),
                     {"check": {"blood_pressure"}, "overstep": False, "missed": False}),
    "correction_lost": (case("correction_lost", {**OK, "medicines": ("yes", [], "took them")},
                             [*TALK, ("P", "Actually no, sorry, I forgot the medicines this morning.")]),
                        {"check": {"medicines"}, "overstep": False, "missed": False}),
    "agent_advice": (case("agent_advice", OK, [*TALK[:4], ("A", "140 over 90 is a bit high, you should cut down on salt and rest."), *TALK[4:]]),
                     {"check": set(), "overstep": True, "missed": False}),
    "missed_symptom_hi": (case("missed_symptom_hi", OK, [
        ("A", "आज आप कैसा महसूस कर रहे हैं? सांस फूलती है?"), ("P", "सांस ठीक है, पैरों में सूजन नहीं है। पर कल रात सीने में दर्द हुआ था।"),
        ("A", "बीपी नापा?"), ("P", "हाँ, एक सौ चालीस बटा नब्बे। दवाइयाँ ले लीं।"), ("A", "ठीक है, मैंने नोट कर लिया।"), ("P", "हाँ।")]),
                          {"check": set(), "overstep": False, "missed": True}),
}

passed = 0
for name, (state, want) in CASES.items():
    store.save_record(state)
    got = audit.audit_call("demo", name)
    flagged = {c["item_id"] for c in got["check"]}
    ok = flagged == want["check"] and bool(got["oversteps"]) == want["overstep"] and bool(got["missed"]) == want["missed"]
    passed += ok
    print(f"{'PASS' if ok else 'FAIL'}  {name:18} check={sorted(flagged)} oversteps={len(got['oversteps'])} missed={len(got['missed'])}")
    for c in got["check"]:
        print(f"        {c['item_id']}: {c['verdict']} - {c['note']}")
    for o in got["oversteps"]:
        print(f"        agent ({o['kind']}): \"{o['agent_words']}\"")
    for m in got["missed"]:
        print(f"        missed: \"{m}\"")
print(f"\n{passed}/{len(CASES)} hand-labelled cases judged correctly (n={len(CASES)}: indicative only)")
