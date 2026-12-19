"""Send doctor's notes to the plan builder and print the draft. Real model call, a few cents.

    uv run python scripts/try_plan.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import plan_builder  # noqa: E402

NOTES = {
    "clear": "Watch for breathlessness and ankle swelling, flag either. Flag BP above 150/95. "
             "Tell me if she misses her medicines two days in a row.",
    "ambiguous": "Keep an eye on his sugar, let me know if it gets high. Also any dizziness. Track his weight.",
}

for name, note in NOTES.items():
    out = plan_builder.draft_plan(note, "Asha", "en-IN")
    print(f"=== {name}: {note}")
    for i in out["plan"]["items"]:
        f = i["flag"]
        rule = "no alert" if not f else f"{f['kind']} limits={f['limits']} days={f['days']}"
        print(f"  {i['id']:22} {i['kind']:12} {rule:38} <- \"{out['sources'][i['id']]}\"")
    for q in out["questions"]:
        print(f"  ASK ({q['missing']}, {q['item_id']}): {q['ask']}")
    for u in out["unclear"]:
        print(f"  UNCLEAR: {u}")
    print()
