"""Run one typed check-in against the real model, no microphone needed.

    uv run python scripts/scripted_call.py en
    uv run python scripts/scripted_call.py hi

All patient lines below are made up. Costs well under one US cent per run.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from app import call  # noqa: E402

SCRIPTS = {
    "en": ("en-IN", [
        "I'm okay, a bit tired. I got breathless climbing the stairs this morning.",
        "No, my feet look normal.",
        "It was one forty over ninety when my son checked.",
        "Yes, I took all of them after breakfast.",
    ]),
    "hi": ("hi-IN", [
        "ठीक हूँ, बस थोड़ी थकान है। सुबह सीढ़ी चढ़ते समय सांस फूल रही थी।",
        "नहीं, पैरों में सूजन नहीं है।",
        "मेरा बीपी एक सौ चालीस बटा नब्बे था",
        "हाँ, नाश्ते के बाद सारी दवाइयाँ ले लीं।",
    ]),
}


def main() -> None:
    key = sys.argv[1] if len(sys.argv) > 1 else "en"
    lang, lines = SCRIPTS[key]
    state = call.start_call("demo", lang)
    print(f"AGENT:   {state.transcript[0].text}")
    resp = None
    for line in lines:
        print(f"PATIENT: {line}")
        resp = call.handle_turn(state.call_id, line, None)
        print(f"AGENT:   {resp['reply']}")
        if resp["done"]:
            break
    print("\n--- record ---")
    for i in resp["items"]:
        nums = f" {i['numbers']}" if i["numbers"] else ""
        print(f"{i['id']:16} {i['status']:10}{nums}  \"{i['quote']}\"")
    print(f"other mentions: {resp['other_mentions']}")
    print(f"ended: {resp['ended_reason']}  turns: {state.turns}")


if __name__ == "__main__":
    main()
